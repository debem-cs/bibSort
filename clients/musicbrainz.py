"""Async MusicBrainz WS/2 API client with strict 1 req/sec rate limiting and caching."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import aiohttp

from config import Credentials
from db import Database


class MusicBrainzClient:
    BASE_URL = "https://musicbrainz.org/ws/2"

    def __init__(self, creds: Credentials, db: Database) -> None:
        self.creds = creds
        self.db = db
        self._lock = asyncio.Lock()
        self._last_req = 0.0
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=25)
            headers = {
                "User-Agent": self.creds.mb_user_agent,
                "Accept": "application/json",
                "Accept-Encoding": "gzip, deflate",
            }
            self._session = aiohttp.ClientSession(timeout=timeout, headers=headers)
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def _request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        cache_entity: str | None = None,
        cache_key: str | None = None,
        interactive: bool = False,
    ) -> dict[str, Any] | None:
        """Executes a rate-limited MusicBrainz request with local cache.

        Bug note (2026-11): interactive on-demand lookups (e.g. track Work enrichment)
        previously inherited the batch timeout (25s) and 4 retries, causing 30-58s stalls
        on transient MB 503/timeouts under the global 1 req/s lock. Passing interactive=True
        caps timeout to 12s and retries to 2 without weakening background sync reliability.
        """
        if cache_entity and cache_key:
            cached = self.db.get_raw_cache("musicbrainz", cache_entity, cache_key)
            if cached is not None:
                return cached

        p = dict(params or {})
        p["fmt"] = "json"
        url = f"{self.BASE_URL}{path}"
        session = await self._get_session()
        max_attempts = 2 if interactive else 4
        req_timeout = aiohttp.ClientTimeout(total=12) if interactive else None

        for attempt in range(max_attempts):
            async with self._lock:
                elapsed = time.monotonic() - self._last_req
                if elapsed < 1.08:
                    await asyncio.sleep(1.08 - elapsed)
                self._last_req = time.monotonic()

            try:
                async with session.get(url, params=p, timeout=req_timeout) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if cache_entity and cache_key:
                            self.db.set_raw_cache("musicbrainz", cache_entity, cache_key, data)
                        return data
                    if resp.status == 404:
                        if cache_entity and cache_key:
                            self.db.set_raw_cache("musicbrainz", cache_entity, cache_key, {"_not_found": True})
                        return None
                    if resp.status in (429, 503):
                        if attempt + 1 < max_attempts:
                            await asyncio.sleep((1.5 if interactive else 2.5) * (attempt + 1))
                        continue
                    return None
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt + 1 < max_attempts:
                    await asyncio.sleep((1.2 if interactive else 2.0) * (attempt + 1))
        return None

    async def lookup_url(self, resource_url: str) -> dict[str, Any] | None:
        data = await self._request(
            "/url",
            params={"resource": resource_url, "inc": "artist-rels+release-rels+release-group-rels"},
            cache_entity="url",
            cache_key=resource_url,
        )
        if data and data.get("_not_found"):
            return None
        return data

    async def search_artist(self, name: str, limit: int = 5) -> list[dict[str, Any]]:
        safe = name.replace('"', "").strip()
        if not safe:
            return []
        data = await self._request(
            "/artist",
            params={"query": f'artist:"{safe}"', "limit": limit},
            cache_entity="search_artist",
            cache_key=safe.lower(),
        )
        return (data or {}).get("artists") or []

    async def lookup_artist(self, mbid: str) -> dict[str, Any] | None:
        data = await self._request(
            f"/artist/{mbid}",
            params={"inc": "tags+genres+ratings+url-rels+artist-rels+aliases"},
            cache_entity="artist",
            cache_key=mbid,
        )
        if data and data.get("_not_found"):
            return None
        return data

    async def search_release_by_barcode(self, barcode: str) -> list[dict[str, Any]]:
        clean = "".join(ch for ch in (barcode or "") if ch.isdigit())
        if not clean:
            return []
        data = await self._request(
            "/release",
            params={"query": f"barcode:{clean}", "limit": 5},
            cache_entity="search_barcode",
            cache_key=clean,
        )
        return (data or {}).get("releases") or []

    async def search_release_group(self, artist: str, title: str, limit: int = 5) -> list[dict[str, Any]]:
        a = artist.replace('"', "").strip()
        t = title.replace('"', "").strip()
        if not t:
            return []
        q = f'releasegroup:"{t}" AND artist:"{a}"' if a else f'releasegroup:"{t}"'
        data = await self._request(
            "/release-group",
            params={"query": q, "limit": limit},
            cache_entity="search_rg",
            cache_key=f"{a.lower()}::{t.lower()}",
        )
        return (data or {}).get("release-groups") or []

    async def lookup_release_group(self, rg_mbid: str) -> dict[str, Any] | None:
        data = await self._request(
            f"/release-group/{rg_mbid}",
            params={"inc": "tags+genres+ratings+url-rels+artist-rels+releases+artists"},
            cache_entity="release_group",
            cache_key=rg_mbid,
        )
        if data and data.get("_not_found"):
            return None
        return data

    async def lookup_release(self, release_mbid: str) -> dict[str, Any] | None:
        data = await self._request(
            f"/release/{release_mbid}",
            params={"inc": "release-groups+labels+artist-rels+place-rels+url-rels"},
            cache_entity="release",
            cache_key=release_mbid,
        )
        if data and data.get("_not_found"):
            return None
        return data

    async def search_recording_by_isrc(self, isrc: str, interactive: bool = False) -> list[dict[str, Any]]:
        clean = (isrc or "").strip().upper()
        if not clean:
            return []
        data = await self._request(
            "/recording",
            params={"query": f"isrc:{clean}", "limit": 5},
            cache_entity="search_isrc",
            cache_key=clean,
            interactive=interactive,
        )
        return (data or {}).get("recordings") or []

    async def search_recording(self, artist: str, title: str, interactive: bool = False) -> list[dict[str, Any]]:
        a = artist.replace('"', "").strip()
        t = title.replace('"', "").strip()
        q = f'recording:"{t}" AND artist:"{a}"' if a else f'recording:"{t}"'
        data = await self._request(
            "/recording",
            params={"query": q, "limit": 5},
            cache_entity="search_rec",
            cache_key=f"{a.lower()}::{t.lower()}",
            interactive=interactive,
        )
        return (data or {}).get("recordings") or []

    async def lookup_recording(self, rec_mbid: str, interactive: bool = False) -> dict[str, Any] | None:
        data = await self._request(
            f"/recording/{rec_mbid}",
            params={"inc": "artist-credits+artist-rels+work-rels+place-rels+tags+genres+ratings+isrcs"},
            cache_entity="recording",
            cache_key=rec_mbid,
            interactive=interactive,
        )
        if data and data.get("_not_found"):
            return None
        return data

    async def lookup_work(self, work_mbid: str, interactive: bool = False) -> dict[str, Any] | None:
        data = await self._request(
            f"/work/{work_mbid}",
            params={"inc": "artist-rels+recording-rels+tags"},
            cache_entity="work",
            cache_key=work_mbid,
            interactive=interactive,
        )
        if data and data.get("_not_found"):
            return None
        return data

    async def search_work(self, title: str, interactive: bool = False) -> list[dict[str, Any]]:
        t = title.replace('"', "").strip()
        if not t:
            return []
        data = await self._request(
            "/work",
            params={"query": f'work:"{t}"', "limit": 5},
            cache_entity="search_work",
            cache_key=t.lower(),
            interactive=interactive,
        )
        return (data or {}).get("works") or []
