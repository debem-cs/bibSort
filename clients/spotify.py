"""Async Spotify Web API client with PKCE OAuth, auto-refresh, read & write support."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
import time
import urllib.parse
from typing import Any, AsyncIterator

import aiohttp

from config import Credentials
from db import Database

REQUIRED_WRITE_SCOPES = (
    "user-library-read",
    "user-library-modify",
    "user-follow-read",
    "user-follow-modify",
    "playlist-read-private",
    "playlist-read-collaborative",
    "playlist-modify-public",
    "playlist-modify-private",
)


class SpotifyClient:
    BASE_URL = "https://api.spotify.com/v1"
    AUTH_URL = "https://accounts.spotify.com/authorize"
    TOKEN_URL = "https://accounts.spotify.com/api/token"

    def __init__(self, creds: Credentials, db: Database) -> None:
        self.creds = creds
        self.db = db
        self._refresh_lock = asyncio.Lock()
        self._sem = asyncio.Semaphore(4)
        self._session: aiohttp.ClientSession | None = None
        self._pkce_pending: dict[str, tuple[str, str]] = {}  # state -> (verifier, redirect_uri)

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=25)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                headers={"Accept-Encoding": "gzip, deflate"},
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------
    # OAuth PKCE & Token Management
    # ------------------------------------------------------------------
    def get_granted_scopes(self) -> list[str]:
        saved = self.db.get_sync_state("spotify_scopes", [])
        return list(saved) if isinstance(saved, list) else []

    def has_write_scopes(self) -> bool:
        granted = set(self.get_granted_scopes())
        return (
            "user-library-modify" in granted
            and "user-follow-modify" in granted
            and "playlist-modify-private" in granted
        )

    async def get_current_user_id(self) -> str | None:
        cached = self.db.get_sync_state("spotify_user_id")
        if cached:
            return str(cached)
        me = await self._get("/me")
        if me and me.get("id"):
            self.db.set_sync_state("spotify_user_id", me["id"])
            return str(me["id"])
        return None

    def build_pkce_auth_url(self, redirect_uri: str) -> str:
        verifier = secrets.token_urlsafe(64)[:96]
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        state = secrets.token_urlsafe(24)
        self._pkce_pending[state] = (verifier, redirect_uri)
        params = {
            "client_id": self.creds.spotify_client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": " ".join(REQUIRED_WRITE_SCOPES),
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "state": state,
            "show_dialog": "true",
        }
        return f"{self.AUTH_URL}?{urllib.parse.urlencode(params)}"

    async def exchange_pkce_code(self, code: str, state: str) -> tuple[bool, str]:
        pending = self._pkce_pending.pop(state, None)
        if not pending:
            return False, "Estado OAuth inválido ou expirado. Tente iniciar a autorização novamente."
        verifier, redirect_uri = pending
        session = await self._get_session()
        payload = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": self.creds.spotify_client_id,
            "code_verifier": verifier,
        }
        async with session.post(self.TOKEN_URL, data=payload) as resp:
            if resp.status != 200:
                text = await resp.text()
                return False, f"Erro ao trocar código OAuth ({resp.status}): {text[:200]}"
            data = await resp.json()
            access_token = data["access_token"]
            expires_at = int(time.time()) + int(data.get("expires_in", 3600))
            refresh_token = data.get("refresh_token")
            self.creds.update_spotify_tokens(access_token, expires_at, refresh_token)
            scopes = (data.get("scope") or "").split()
            self.db.set_sync_state("spotify_scopes", scopes)
            return True, "Permissões de escrita no Spotify autorizadas com sucesso!"

    async def ensure_token(self, force: bool = False) -> str:
        now = int(time.time())
        if not force and self.creds.spotify_access_token and (self.creds.spotify_expires_at - now) > 120:
            return self.creds.spotify_access_token

        async with self._refresh_lock:
            now = int(time.time())
            if not force and self.creds.spotify_access_token and (self.creds.spotify_expires_at - now) > 120:
                return self.creds.spotify_access_token

            session = await self._get_session()
            payload = {
                "grant_type": "refresh_token",
                "refresh_token": self.creds.spotify_refresh_token,
                "client_id": self.creds.spotify_client_id,
            }
            async with session.post(self.TOKEN_URL, data=payload) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    raise RuntimeError(f"Spotify token refresh failed ({resp.status}): {text[:250]}")
                data = await resp.json()
                access_token = data["access_token"]
                expires_at = int(time.time()) + int(data.get("expires_in", 3600))
                new_refresh = data.get("refresh_token")
                self.creds.update_spotify_tokens(access_token, expires_at, new_refresh)
                if data.get("scope"):
                    self.db.set_sync_state("spotify_scopes", data["scope"].split())
                return access_token

    async def _request(
        self,
        path_or_url: str,
        params: dict[str, Any] | None = None,
        method: str = "GET",
        json_body: Any = None,
    ) -> tuple[int, Any]:
        url = path_or_url if path_or_url.startswith("http") else f"{self.BASE_URL}{path_or_url}"
        session = await self._get_session()

        for attempt in range(4):
            token = await self.ensure_token(force=(attempt == 1))
            headers = {"Authorization": f"Bearer {token}"}
            async with self._sem:
                try:
                    async with session.request(method, url, params=params, json=json_body, headers=headers) as resp:
                        if resp.status in (200, 201, 204):
                            if resp.status == 204 or resp.content_length == 0:
                                return resp.status, {}
                            try:
                                return resp.status, await resp.json()
                            except Exception:
                                return resp.status, {}
                        if resp.status == 401 and attempt == 0:
                            await self.ensure_token(force=True)
                            continue
                        if resp.status == 429:
                            retry_after = float(resp.headers.get("Retry-After", "2"))
                            await asyncio.sleep(min(retry_after + 0.5, 30.0))
                            continue
                        if resp.status in (500, 502, 503, 504):
                            await asyncio.sleep(1.5 * (attempt + 1))
                            continue
                        txt = await resp.text()
                        return resp.status, txt[:300]
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    await asyncio.sleep(1.5 * (attempt + 1))
        return 0, "Request failed after retries"

    async def _get(self, path_or_url: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        st, data = await self._request(path_or_url, params=params, method="GET")
        return data if st == 200 and isinstance(data, dict) else None

    # ------------------------------------------------------------------
    # Read Endpoints
    # ------------------------------------------------------------------
    async def iter_saved_albums(self) -> AsyncIterator[tuple[dict[str, Any], int, int]]:
        """Yields (saved_album_item, current_index, total) with market=from_token for playability."""
        url: str | None = f"{self.BASE_URL}/me/albums?limit=50&offset=0&market=from_token"
        idx = 0
        while url:
            data = await self._get(url)
            if not data:
                break
            total = int(data.get("total") or 0)
            for item in data.get("items") or []:
                idx += 1
                yield item, idx, total
            url = data.get("next")

    async def iter_saved_tracks(self) -> AsyncIterator[tuple[dict[str, Any], int, int]]:
        """Yields (saved_track_item, current_index, total) with market=from_token."""
        url: str | None = f"{self.BASE_URL}/me/tracks?limit=50&offset=0&market=from_token"
        idx = 0
        while url:
            data = await self._get(url)
            if not data:
                break
            total = int(data.get("total") or 0)
            for item in data.get("items") or []:
                idx += 1
                yield item, idx, total
            url = data.get("next")

    async def iter_followed_artists(self) -> AsyncIterator[tuple[dict[str, Any], int, int]]:
        """Yields (artist_obj, current_index, total)."""
        url: str | None = f"{self.BASE_URL}/me/following?type=artist&limit=50"
        idx = 0
        while url:
            data = await self._get(url)
            if not data:
                break
            artists_obj = data.get("artists") or {}
            total = int(artists_obj.get("total") or 0)
            for art in artists_obj.get("items") or []:
                idx += 1
                yield art, idx, total
            url = artists_obj.get("next")

    async def get_artist(self, spotify_id: str) -> dict[str, Any] | None:
        cached = self.db.get_raw_cache("spotify", "artist", spotify_id, max_age_sec=86400 * 7)
        if cached:
            return cached
        data = await self._get(f"/artists/{spotify_id}")
        if data:
            self.db.set_raw_cache("spotify", "artist", spotify_id, data)
        return data

    async def get_album(self, spotify_id: str, bypass_cache: bool = False) -> dict[str, Any] | None:
        if not bypass_cache:
            cached = self.db.get_raw_cache("spotify", "album", spotify_id, max_age_sec=86400 * 30)
            if cached:
                return cached
        data = await self._get(f"/albums/{spotify_id}", params={"market": "from_token"})
        if data:
            self.db.set_raw_cache("spotify", "album", spotify_id, data)
        return data

    async def get_album_tracks_all(self, spotify_album_id: str) -> list[dict[str, Any]]:
        tracks: list[dict[str, Any]] = []
        url: str | None = f"{self.BASE_URL}/albums/{spotify_album_id}/tracks?limit=50&market=from_token"
        while url:
            data = await self._get(url)
            if not data:
                break
            tracks.extend(data.get("items") or [])
            url = data.get("next")
        return tracks

    async def get_artist_albums(self, spotify_artist_id: str, max_pages: int = 4) -> list[dict[str, Any]]:
        albums: list[dict[str, Any]] = []
        url: str | None = (
            f"{self.BASE_URL}/artists/{spotify_artist_id}/albums"
            "?include_groups=album,single,compilation&limit=50&market=from_token"
        )
        pages = 0
        while url and pages < max_pages:
            data = await self._get(url)
            if not data:
                break
            albums.extend(data.get("items") or [])
            url = data.get("next")
            pages += 1
        return albums

    async def get_track(self, spotify_track_id: str, bypass_cache: bool = False) -> dict[str, Any] | None:
        if not bypass_cache:
            cached = self.db.get_raw_cache("spotify", "track", spotify_track_id, max_age_sec=86400 * 30)
            if cached:
                return cached
        data = await self._get(f"/tracks/{spotify_track_id}", params={"market": "from_token"})
        if data:
            self.db.set_raw_cache("spotify", "track", spotify_track_id, data)
        return data

    async def search(self, query: str, types: str = "artist,album,track", limit: int = 10) -> dict[str, Any]:
        # Note: Spotify 2026 API rejects market=from_token on /search (403) and caps limit at 10 (400 if >10).
        params = {"q": query, "type": types, "limit": max(1, min(int(limit or 10), 10))}
        data = await self._get("/search", params=params)
        return data or {}

    async def search_track_by_isrc_or_name(
        self, title: str, artist: str, isrc: str | None = None
    ) -> dict[str, Any] | None:
        if isrc:
            res = await self.search(f"isrc:{isrc}", types="track", limit=3)
            items = (res.get("tracks") or {}).get("items") or []
            if items:
                return items[0]
        q = f'track:"{title}" artist:"{artist}"' if artist else f'track:"{title}"'
        res = await self.search(q, types="track", limit=5)
        items = (res.get("tracks") or {}).get("items") or []
        return items[0] if items else None

    # ------------------------------------------------------------------
    # Write Endpoints (2026 /me/library with legacy fallback)
    # ------------------------------------------------------------------
    async def modify_library(self, uris: list[str], action: str = "save") -> tuple[bool, str | None]:
        """Saves (PUT) or removes (DELETE) Spotify URIs (albums, tracks, artists)."""
        if not uris:
            return True, None
        method = "PUT" if action == "save" else "DELETE"

        # 1. Try 2026 unified /me/library endpoint in batches of 40
        for i in range(0, len(uris), 40):
            batch = uris[i : i + 40]
            st, body = await self._request("/me/library", params={"uris": ",".join(batch)}, method=method)
            if st in (200, 201, 204):
                continue
            if st == 403:
                return False, "Permissão de escrita necessária. Clique em 'Autorizar escrita no Spotify'."
            if st in (404, 405):
                # Fallback to entity-specific legacy endpoints
                ok, err = await self._modify_library_legacy(batch, method)
                if not ok:
                    return False, err
            else:
                return False, f"Spotify retornou HTTP {st}: {body}"
        return True, None

    async def _modify_library_legacy(self, uris: list[str], method: str) -> tuple[bool, str | None]:
        by_type: dict[str, list[str]] = {"album": [], "track": [], "artist": []}
        for u in uris:
            parts = u.split(":")
            if len(parts) == 3 and parts[1] in by_type:
                by_type[parts[1]].append(parts[2])

        if by_type["album"]:
            st, body = await self._request("/me/albums", params={"ids": ",".join(by_type["album"])}, method=method)
            if st not in (200, 201, 204):
                return False, f"Erro em /me/albums ({st}): {body}"
        if by_type["track"]:
            st, body = await self._request("/me/tracks", params={"ids": ",".join(by_type["track"])}, method=method)
            if st not in (200, 201, 204):
                return False, f"Erro em /me/tracks ({st}): {body}"
        if by_type["artist"]:
            st, body = await self._request(
                "/me/following",
                params={"type": "artist", "ids": ",".join(by_type["artist"])},
                method=method,
            )
            if st not in (200, 201, 204):
                return False, f"Erro em /me/following ({st}): {body}"
        return True, None

    # ------------------------------------------------------------------
    # Playlist Endpoints (2026 /me/playlists & /items with fallback)
    # ------------------------------------------------------------------
    async def iter_user_playlists(self) -> AsyncIterator[tuple[dict[str, Any], int, int]]:
        url: str | None = f"{self.BASE_URL}/me/playlists?limit=50&offset=0"
        idx = 0
        while url:
            data = await self._get(url)
            if not data:
                break
            total = int(data.get("total") or 0)
            for pl in data.get("items") or []:
                idx += 1
                yield pl, idx, total
            url = data.get("next")

    async def get_playlist_items(self, spotify_playlist_id: str) -> list[dict[str, Any]]:
        """Fetches all items of an owned/collaborative playlist (2026 /items with /tracks fallback)."""
        items: list[dict[str, Any]] = []
        url: str | None = f"{self.BASE_URL}/playlists/{spotify_playlist_id}/items?limit=100&market=from_token"
        first = True
        while url:
            st, data = await self._request(url, method="GET")
            if first and st in (404, 405):
                url = f"{self.BASE_URL}/playlists/{spotify_playlist_id}/tracks?limit=100&market=from_token"
                st, data = await self._request(url, method="GET")
            first = False
            if st != 200 or not isinstance(data, dict):
                break
            items.extend(data.get("items") or [])
            url = data.get("next")
        return items

    async def create_playlist(
        self, name: str, description: str = "", public: bool = False
    ) -> tuple[dict[str, Any] | None, str | None]:
        body = {"name": name, "description": description, "public": bool(public)}
        st, data = await self._request("/me/playlists", method="POST", json_body=body)
        if st in (404, 405):
            uid = await self.get_current_user_id()
            if uid:
                st, data = await self._request(f"/users/{uid}/playlists", method="POST", json_body=body)
        if st in (200, 201) and isinstance(data, dict):
            return data, None
        if st == 403:
            return None, "Permissão de playlist necessária. Clique em 'Autorizar escrita no Spotify'."
        return None, f"Erro ao criar playlist (HTTP {st}): {data}"

    async def add_playlist_items(self, spotify_playlist_id: str, uris: list[str]) -> tuple[bool, str | None]:
        if not uris:
            return True, None
        for i in range(0, len(uris), 100):
            batch = uris[i : i + 100]
            st, data = await self._request(
                f"/playlists/{spotify_playlist_id}/items",
                method="POST",
                json_body={"uris": batch},
            )
            if st in (404, 405):
                st, data = await self._request(
                    f"/playlists/{spotify_playlist_id}/tracks",
                    method="POST",
                    json_body={"uris": batch},
                )
            if st not in (200, 201):
                if st == 403:
                    return False, "Permissão de escrita em playlists necessária. Autorize no Spotify."
                return False, f"Erro ao adicionar faixas à playlist (HTTP {st}): {data}"
        return True, None

    async def remove_playlist_items(self, spotify_playlist_id: str, uris: list[str]) -> tuple[bool, str | None]:
        if not uris:
            return True, None
        for i in range(0, len(uris), 100):
            batch = [{"uri": u} for u in uris[i : i + 100]]
            st, data = await self._request(
                f"/playlists/{spotify_playlist_id}/items",
                method="DELETE",
                json_body={"items": batch},
            )
            if st in (400, 404, 405):
                st, data = await self._request(
                    f"/playlists/{spotify_playlist_id}/tracks",
                    method="DELETE",
                    json_body={"tracks": batch},
                )
            if st not in (200, 201):
                if st == 403:
                    return False, "Permissão de escrita em playlists necessária. Autorize no Spotify."
                return False, f"Erro ao remover faixas da playlist (HTTP {st}): {data}"
        return True, None
