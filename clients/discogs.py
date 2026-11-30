"""Async Discogs API client with 60 req/min rate limiting and raw caching."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import aiohttp

from config import Credentials
from db import Database


class DiscogsClient:
    BASE_URL = "https://api.discogs.com"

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
                "Authorization": f"Discogs token={self.creds.discogs_token}",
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
    ) -> dict[str, Any] | None:
        if cache_entity and cache_key:
            cached = self.db.get_raw_cache("discogs", cache_entity, cache_key)
            if cached is not None:
                return None if cached.get("_not_found") else cached

        url = f"{self.BASE_URL}{path}"
        session = await self._get_session()

        for attempt in range(4):
            async with self._lock:
                elapsed = time.monotonic() - self._last_req
                if elapsed < 1.08:
                    await asyncio.sleep(1.08 - elapsed)
                self._last_req = time.monotonic()

            try:
                async with session.get(url, params=params) as resp:
                    rem = resp.headers.get("X-Discogs-Ratelimit-Remaining")
                    if rem is not None and rem.isdigit() and int(rem) <= 2:
                        await asyncio.sleep(3.0)

                    if resp.status == 200:
                        data = await resp.json()
                        if cache_entity and cache_key:
                            self.db.set_raw_cache("discogs", cache_entity, cache_key, data)
                        return data
                    if resp.status == 404:
                        if cache_entity and cache_key:
                            self.db.set_raw_cache("discogs", cache_entity, cache_key, {"_not_found": True})
                        return None
                    if resp.status == 429:
                        await asyncio.sleep(5.0 * (attempt + 1))
                        continue
                    if resp.status in (500, 502, 503, 504):
                        await asyncio.sleep(2.0 * (attempt + 1))
                        continue
                    return None
            except (aiohttp.ClientError, asyncio.TimeoutError):
                await asyncio.sleep(2.0 * (attempt + 1))
        return None

    async def search_by_barcode(self, barcode: str) -> list[dict[str, Any]]:
        clean = "".join(ch for ch in (barcode or "") if ch.isdigit())
        if not clean:
            return []
        data = await self._request(
            "/database/search",
            params={"barcode": clean, "per_page": 5},
            cache_entity="search_barcode",
            cache_key=clean,
        )
        return (data or {}).get("results") or []

    async def search_master(self, artist: str, title: str) -> list[dict[str, Any]]:
        a = artist.strip()
        t = title.strip()
        if not t:
            return []
        params: dict[str, Any] = {"release_title": t, "type": "master", "per_page": 5}
        if a:
            params["artist"] = a
        data = await self._request(
            "/database/search",
            params=params,
            cache_entity="search_master",
            cache_key=f"{a.lower()}::{t.lower()}",
        )
        results = (data or {}).get("results") or []
        if not results:
            # Fallback to release search
            params["type"] = "release"
            data = await self._request(
                "/database/search",
                params=params,
                cache_entity="search_release",
                cache_key=f"{a.lower()}::{t.lower()}",
            )
            results = (data or {}).get("results") or []
        return results

    async def search_artist(self, name: str) -> list[dict[str, Any]]:
        n = name.strip()
        if not n:
            return []
        data = await self._request(
            "/database/search",
            params={"q": n, "type": "artist", "per_page": 5},
            cache_entity="search_artist",
            cache_key=n.lower(),
        )
        return (data or {}).get("results") or []

    async def get_master(self, master_id: int) -> dict[str, Any] | None:
        return await self._request(
            f"/masters/{master_id}",
            cache_entity="master",
            cache_key=str(master_id),
        )

    async def get_release(self, release_id: int) -> dict[str, Any] | None:
        return await self._request(
            f"/releases/{release_id}",
            cache_entity="release",
            cache_key=str(release_id),
        )

    async def get_artist(self, artist_id: int) -> dict[str, Any] | None:
        return await self._request(
            f"/artists/{artist_id}",
            cache_entity="artist",
            cache_key=str(artist_id),
        )

    async def get_artist_releases(
        self,
        artist_id: int,
        page: int = 1,
        per_page: int = 60,
    ) -> list[dict[str, Any]]:
        data = await self._request(
            f"/artists/{artist_id}/releases",
            params={"sort": "year", "sort_order": "desc", "page": page, "per_page": per_page},
            cache_entity="artist_releases",
            cache_key=f"{artist_id}:p{page}:n{per_page}",
        )
        return (data or {}).get("releases") or []

    async def get_label(self, label_id: int) -> dict[str, Any] | None:
        return await self._request(
            f"/labels/{label_id}",
            cache_entity="label",
            cache_key=str(label_id),
        )
