"""Sync engine, cross-API matching pipeline, and on-demand enrichment."""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

from clients.discogs import DiscogsClient
from clients.musicbrainz import MusicBrainzClient
from clients.spotify import SpotifyClient
from db import Database, clean_track_title, extract_year, normalize_country_code, normalize_text

EDITION_SUFFIX_RE = re.compile(
    r"\s*(?:"
    r"[\(\[]\s*(?:"
    r"(?:19|20)\d{2}|"
    r"(?:feat\.?|ft\.?)\s+[^\)\]]+|"
    r"[^\)\]]*(?:"
    r"remaster(?:ed)?|deluxe|expanded|special\s+edition|collector'?s\s+edition|"
    r"anniversary|bonus|reissue|reloaded|rediscovered|supreme\s+edition|"
    r"indelible\s+edition|explicit|clean|mono|stereo|"
    r"ao\s+vivo|live(?:\s+at|\s+in|\s+from)?|"
    r"original\s+motion\s+picture\s+soundtrack|edition|version"
    r")[^\)\]]*"
    r")\s*[\)\]]|"
    r"\s*[\-–—]\s*(?:"
    r"(?:\d{4}\s+)?remaster(?:ed)?(?:\s+\d{4})?|"
    r"(?:super\s+)?deluxe(?:\s+edition|\s+version)?|"
    r"(?:the\s+)?(?:[\w']+\s+){0,3}(?:edition|version|remaster(?:ed)?)|"
    r"reloaded|reissue|bonus\s+track(?:s)?|ao\s+vivo"
    r")\s*"
    r")$",
    re.IGNORECASE,
)


def clean_album_title(title: str) -> str:
    t = title.strip()
    for _ in range(4):
        cleaned = EDITION_SUFFIX_RE.sub("", t).strip(" -–—")
        if cleaned == t or not cleaned:
            break
        t = cleaned
    return t or title.strip()


def clean_discogs_name(name: str) -> str:
    """Discogs disambiguates duplicate artist names with ' (2)', ' (3)', etc."""
    return re.sub(r"\s+\(\d+\)$", "", (name or "").strip())


def parse_platform_from_url(url: str) -> tuple[str, dict[str, Any]]:
    u = (url or "").lower()
    extra: dict[str, Any] = {}
    if "discogs.com" in u:
        m = re.search(r"discogs\.com/(artist|master|release|label)/(\d+)", u)
        if m:
            extra[f"discogs_{m.group(1)}_id"] = int(m.group(2))
        return "Discogs", extra
    if "open.spotify.com" in u:
        return "Spotify", extra
    if "wikipedia.org" in u:
        return "Wikipedia", extra
    if "wikidata.org" in u:
        return "Wikidata", extra
    if "bandcamp.com" in u:
        return "Bandcamp", extra
    if "allmusic.com" in u:
        return "AllMusic", extra
    if "rateyourmusic.com" in u:
        return "RateYourMusic", extra
    if "youtube.com" in u or "youtu.be" in u:
        return "YouTube", extra
    if "soundcloud.com" in u:
        return "SoundCloud", extra
    if "instagram.com" in u:
        return "Instagram", extra
    if "facebook.com" in u:
        return "Facebook", extra
    return "Website", extra


class SyncEngine:
    def __init__(
        self,
        db: Database,
        spotify: SpotifyClient,
        mb: MusicBrainzClient,
        discogs: DiscogsClient,
    ) -> None:
        self.db = db
        self.spotify = spotify
        self.mb = mb
        self.discogs = discogs

        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.status: dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "mode": "idle",
            "message": "Pronto para sincronizar",
            "started_at": None,
            "sp_albums_done": 0,
            "sp_albums_total": 0,
            "sp_artists_done": 0,
            "sp_artists_total": 0,
            "sp_tracks_done": 0,
            "sp_tracks_total": 0,
            "sp_playlists_done": 0,
            "sp_playlists_total": 0,
            "mb_done": 0,
            "mb_total": 0,
            "mb_current": "",
            "mb_errors": 0,
            "dg_done": 0,
            "dg_total": 0,
            "dg_current": "",
            "dg_errors": 0,
            "last_error": None,
            "logs": [],
        }
        self._subscribers: list[asyncio.Queue[dict[str, Any]]] = []

    def _log(self, source: str, text: str, level: str = "info") -> None:
        logs = self.status.setdefault("logs", [])
        logs.append({"ts": int(time.time()), "source": source, "level": level, "text": text})
        if len(logs) > 80:
            del logs[:-80]

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=50)
        self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        if q in self._subscribers:
            self._subscribers.remove(q)

    def _emit(self, **updates: Any) -> None:
        self.status.update(updates)
        payload = {**self.status, "stats": self.db.get_stats()}
        for q in list(self._subscribers):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(payload)
            except Exception:
                pass

    def start_sync(
        self,
        spotify_only: bool = False,
        include_saved_tracks: bool = False,
        include_playlists: bool = False,
        enrich_only: bool = False,
    ) -> bool:
        if self._task and not self._task.done():
            return False
        self._stop_event.clear()
        self._task = asyncio.create_task(
            self._run_full_sync(
                spotify_only=spotify_only,
                include_saved_tracks=include_saved_tracks,
                include_playlists=include_playlists,
                enrich_only=enrich_only,
            )
        )
        return True

    def stop_sync(self) -> None:
        self._stop_event.set()
        self._log("Sistema", "Solicitada pausa da sincronização.")
        self._emit(message="Pausando sincronização...")

    async def _run_full_sync(
        self,
        spotify_only: bool = False,
        include_saved_tracks: bool = False,
        include_playlists: bool = False,
        enrich_only: bool = False,
    ) -> None:
        mode = "enrich" if enrich_only else ("spotify" if spotify_only else "full")
        self._log(
            "Sistema",
            "Iniciando enriquecimento direto da base (MB + Discogs)..."
            if enrich_only
            else ("Iniciando sincronização só Spotify..." if spotify_only else "Iniciando sincronização completa..."),
        )
        self._emit(
            running=True,
            phase="enrich" if enrich_only else "spotify",
            mode=mode,
            started_at=int(time.time()),
            last_error=None,
            mb_done=0,
            mb_total=0,
            mb_current="",
            mb_errors=0,
            dg_done=0,
            dg_total=0,
            dg_current="",
            dg_errors=0,
            message="Enriquecendo base local (MusicBrainz e Discogs)..."
            if enrich_only
            else "Sincronizando biblioteca do Spotify...",
        )
        try:
            if not enrich_only:
                await self.sync_spotify_library(
                    include_saved_tracks=include_saved_tracks,
                    include_playlists=include_playlists,
                )
                self._log("Spotify", "Sincronização do Spotify concluída.")
                if self._stop_event.is_set() or spotify_only:
                    self._emit(
                        running=False,
                        phase="done" if spotify_only and not self._stop_event.is_set() else "paused",
                        message="Sincronização do Spotify concluída!" if spotify_only else "Sincronização pausada.",
                    )
                    return

            self._emit(phase="enrich", message="Enriquecendo artistas e álbuns no MusicBrainz e Discogs...")
            await asyncio.gather(
                self._run_mb_enrichment_loop(),
                self._run_dg_enrichment_loop(),
            )
            done_msg = "Sincronização concluída!" if not self._stop_event.is_set() else "Sincronização pausada (retomável)."
            self._log("Sistema", done_msg)
            self._emit(
                running=False,
                phase="done" if not self._stop_event.is_set() else "paused",
                mb_current="",
                dg_current="",
                message=done_msg,
            )
        except Exception as exc:
            self._log("Sistema", f"Erro na sincronização: {exc}", level="error")
            self._emit(running=False, phase="error", last_error=str(exc), message=f"Erro na sincronização: {exc}")

    # ------------------------------------------------------------------
    # Phase 1: Spotify Library Sync (Albums + Followed + Saved Tracks + Playlists)
    # ------------------------------------------------------------------
    async def sync_spotify_library(
        self, include_saved_tracks: bool = False, include_playlists: bool = False
    ) -> None:
        # 1. Saved albums (with market=from_token for playability)
        seen_album_ids: set[str] = set()
        async for item, idx, total in self.spotify.iter_saved_albums():
            if self._stop_event.is_set():
                return
            alb = item.get("album")
            if alb and alb.get("id"):
                seen_album_ids.add(alb["id"])
                self.db.upsert_album_spotify(alb, in_library=True, added_at=item.get("added_at"))
            if idx % 25 == 0 or idx == total:
                self._emit(
                    sp_albums_done=idx,
                    sp_albums_total=total,
                    message=f"Spotify: verificando álbuns salvos e faixas tocáveis ({idx}/{total})...",
                )
        if seen_album_ids:
            with self.db.session() as conn:
                existing = conn.execute("SELECT id, spotify_id FROM albums WHERE in_library=1").fetchall()
                for row in existing:
                    if row["spotify_id"] not in seen_album_ids:
                        conn.execute("UPDATE albums SET in_library=0 WHERE id=?", (row["id"],))
            self.db.set_sync_state("last_availability_scan", int(time.time()))

        # 2. Followed artists
        seen_artist_ids: set[str] = set()
        async for art, idx, total in self.spotify.iter_followed_artists():
            if self._stop_event.is_set():
                return
            if art and art.get("id"):
                seen_artist_ids.add(art["id"])
                self.db.upsert_artist_spotify(art, in_library=True, followed=True)
            if idx % 25 == 0 or idx == total:
                self._emit(
                    sp_artists_done=idx,
                    sp_artists_total=total,
                    message=f"Spotify: importando artistas seguidos ({idx}/{total})...",
                )
        if seen_artist_ids:
            with self.db.session() as conn:
                existing = conn.execute("SELECT id, spotify_id FROM artists WHERE followed=1").fetchall()
                for row in existing:
                    if row["spotify_id"] not in seen_artist_ids:
                        conn.execute("UPDATE artists SET followed=0 WHERE id=?", (row["id"],))

        # 3. Saved/Liked tracks (optional, used by Hygiene album/track selector)
        if include_saved_tracks:
            await self.sync_saved_tracks()

        # 4. User playlists (incremental via snapshot_id)
        if include_playlists:
            await self.sync_playlists()

        self.db.set_sync_state("last_spotify_sync", int(time.time()))

    async def sync_playlists(self) -> int:
        user_id = await self.spotify.get_current_user_id()
        seen_sp_ids: set[str] = set()
        count = 0
        async for pl, idx, total in self.spotify.iter_user_playlists():
            if self._stop_event.is_set():
                return count
            if not pl or not pl.get("id"):
                continue
            seen_sp_ids.add(pl["id"])
            pl_id, changed = self.db.upsert_playlist_spotify(pl, current_user_id=user_id)
            owner_id = (pl.get("owner") or {}).get("id")
            can_read_items = bool((user_id and owner_id == user_id) or pl.get("collaborative"))
            if can_read_items and changed:
                raw_items = await self.spotify.get_playlist_items(pl["id"])
                if raw_items is not None:
                    self.db.replace_playlist_tracks(pl_id, raw_items)
            count += 1
            self._emit(
                sp_playlists_done=idx,
                sp_playlists_total=total,
                message=f"Spotify: sincronizando playlists ({idx}/{total})...",
            )
        if seen_sp_ids:
            with self.db.session() as conn:
                existing = conn.execute("SELECT id, spotify_id FROM playlists").fetchall()
                for row in existing:
                    if row["spotify_id"] not in seen_sp_ids:
                        conn.execute("DELETE FROM playlists WHERE id=?", (row["id"],))
        self.db.set_sync_state("last_playlists_sync", int(time.time()))
        return count

    async def sync_saved_tracks(self) -> None:
        seen_track_ids: set[str] = set()
        async for item, idx, total in self.spotify.iter_saved_tracks():
            if self._stop_event.is_set():
                return
            tr = item.get("track")
            if tr and tr.get("id") and not tr.get("is_local"):
                seen_track_ids.add(tr["id"])
                self.db.upsert_saved_track_spotify(item)
            if idx % 50 == 0 or idx == total:
                self._emit(
                    sp_tracks_done=idx,
                    sp_tracks_total=total,
                    message=f"Spotify: importando músicas curtidas ({idx}/{total})...",
                )
        if seen_track_ids:
            with self.db.session() as conn:
                existing = conn.execute("SELECT id, spotify_id FROM tracks WHERE saved_track=1").fetchall()
                for row in existing:
                    if row["spotify_id"] not in seen_track_ids:
                        conn.execute("UPDATE tracks SET saved_track=0 WHERE id=?", (row["id"],))
        self.db.set_sync_state("last_saved_tracks_sync", int(time.time()))

    # ------------------------------------------------------------------
    # Phase 2: Parallel MusicBrainz & Discogs Enrichment Loops
    # ------------------------------------------------------------------
    async def _run_mb_enrichment_loop(self) -> None:
        with self.db.session() as conn:
            albums = [
                ("album", int(r["id"]), r["title"])
                for r in conn.execute(
                    "SELECT id, title FROM albums WHERE in_library=1 AND enriched_mb=0 ORDER BY added_at DESC"
                ).fetchall()
            ]
            artists_with_id = [
                ("artist", int(r["id"]), r["name"])
                for r in conn.execute(
                    "SELECT id, name FROM artists WHERE (in_library=1 OR followed=1) AND enriched_mb=0 AND mbid IS NOT NULL ORDER BY followed DESC, id ASC"
                ).fetchall()
            ]
            artists_without_id = [
                ("artist", int(r["id"]), r["name"])
                for r in conn.execute(
                    "SELECT id, name FROM artists WHERE (in_library=1 OR followed=1) AND enriched_mb=0 AND mbid IS NULL ORDER BY followed DESC, id ASC"
                ).fetchall()
            ]

        # Prioritize artists that already have an MBID (1 fast lookup each), then interleave remaining artists & albums
        queue: list[tuple[str, int, str]] = list(artists_with_id)
        max_len = max(len(albums), len(artists_without_id))
        for i in range(max_len):
            if i < len(artists_without_id):
                queue.append(artists_without_id[i])
            if i < len(albums):
                queue.append(albums[i])

        total = len(queue)
        done = 0
        self._log(
            "MB",
            f"Fila MusicBrainz: {len(artists_with_id)} artistas com MBID prioritários, {len(artists_without_id)} artistas e {len(albums)} álbuns intercalados.",
        )
        self._emit(mb_done=0, mb_total=total, mb_current="")

        for kind, eid, label in queue:
            if self._stop_event.is_set():
                return
            prefix = "Álbum" if kind == "album" else "Artista"
            self._emit(mb_current=f"{prefix}: {label}")
            try:
                if kind == "album":
                    await self.enrich_album_mb(eid)
                else:
                    await self.enrich_artist_mb(eid)
                self._log("MB", f"{prefix}: {label}")
            except Exception as exc:
                self.status["mb_errors"] = int(self.status.get("mb_errors") or 0) + 1
                self._log("MB", f"Erro {prefix.lower()} {label}: {exc}", level="error")
            done += 1
            self._emit(
                mb_done=done,
                mb_total=total,
                message=f"Enriquecendo... MB {done}/{total} | DG {self.status['dg_done']}/{self.status['dg_total']}",
            )

    async def _run_dg_enrichment_loop(self) -> None:
        with self.db.session() as conn:
            albums = [
                ("album", int(r["id"]), r["title"])
                for r in conn.execute(
                    "SELECT id, title FROM albums WHERE in_library=1 AND enriched_dg=0 ORDER BY added_at DESC"
                ).fetchall()
            ]
            artists = [
                ("artist", int(r["id"]), r["name"])
                for r in conn.execute(
                    "SELECT id, name FROM artists WHERE (in_library=1 OR followed=1) AND enriched_dg=0 ORDER BY (discogs_id IS NOT NULL) DESC, followed DESC, id ASC"
                ).fetchall()
            ]

        queue: list[tuple[str, int, str]] = []
        max_len = max(len(albums), len(artists))
        for i in range(max_len):
            if i < len(artists):
                queue.append(artists[i])
            if i < len(albums):
                queue.append(albums[i])

        total = len(queue)
        done = 0
        self._log("Discogs", f"Fila Discogs: {len(artists)} artistas e {len(albums)} álbuns intercalados.")
        self._emit(dg_done=0, dg_total=total, dg_current="")

        for kind, eid, label in queue:
            if self._stop_event.is_set():
                return
            prefix = "Álbum" if kind == "album" else "Artista"
            self._emit(dg_current=f"{prefix}: {label}")
            try:
                if kind == "album":
                    await self.enrich_album_dg(eid)
                else:
                    await self.enrich_artist_dg(eid)
                self._log("Discogs", f"{prefix}: {label}")
            except Exception as exc:
                self.status["dg_errors"] = int(self.status.get("dg_errors") or 0) + 1
                self._log("Discogs", f"Erro {prefix.lower()} {label}: {exc}", level="error")
            done += 1
            self._emit(
                dg_done=done,
                dg_total=total,
                message=f"Enriquecendo... MB {self.status['mb_done']}/{self.status['mb_total']} | DG {done}/{total}",
            )

    # ------------------------------------------------------------------
    # Single-Entity Enrichment: Artist
    # ------------------------------------------------------------------
    async def enrich_artist_mb(self, artist_id: int, force: bool = False) -> None:
        with self.db.session() as conn:
            row = conn.execute("SELECT * FROM artists WHERE id=?", (artist_id,)).fetchone()
            if not row or (row["enriched_mb"] and not force):
                return
            artist = dict(row)
            has_sp_genres = conn.execute(
                "SELECT 1 FROM tags_genres WHERE entity_type='artist' AND entity_id=? AND source='spotify_genre' LIMIT 1",
                (artist_id,),
            ).fetchone()

        if artist.get("spotify_id") and not has_sp_genres:
            try:
                sp_art = await self.spotify.get_artist(artist["spotify_id"])
                if sp_art and sp_art.get("genres"):
                    with self.db.session() as conn:
                        for g in sp_art["genres"]:
                            if isinstance(g, str) and g.strip():
                                self.db.add_tag(conn, "artist", artist_id, "spotify_genre", g.strip(), 1)
            except Exception:
                pass

        mbid = artist.get("mbid")
        if not mbid and artist.get("spotify_url"):
            url_data = await self.mb.lookup_url(artist["spotify_url"])
            for rel in (url_data or {}).get("relations") or []:
                if rel.get("artist") and rel["artist"].get("id"):
                    mbid = rel["artist"]["id"]
                    break

        if not mbid:
            candidates = await self.mb.search_artist(artist["name"])
            target_norm = normalize_text(artist["name"])
            for c in candidates:
                if normalize_text(c.get("name")) == target_norm:
                    mbid = c.get("id")
                    break
            if not mbid and candidates and int(candidates[0].get("score") or 0) >= 90:
                mbid = candidates[0].get("id")

        if not mbid:
            with self.db.session() as conn:
                conn.execute("UPDATE artists SET enriched_mb=1, updated_at=? WHERE id=?", (int(time.time()), artist_id))
            return

        data = await self.mb.lookup_artist(mbid)
        if not data:
            with self.db.session() as conn:
                conn.execute("UPDATE artists SET mbid=?, enriched_mb=1, updated_at=? WHERE id=?", (mbid, int(time.time()), artist_id))
            return

        life = data.get("life-span") or {}
        area = (data.get("area") or {}).get("name")
        begin_area = (data.get("begin-area") or {}).get("name")
        end_area = (data.get("end-area") or {}).get("name")
        rating = data.get("rating") or {}
        discogs_id = artist.get("discogs_id")

        with self.db.session() as conn:
            for rel in data.get("relations") or []:
                if rel.get("url") and rel["url"].get("resource"):
                    u = rel["url"]["resource"]
                    plat, extra = parse_platform_from_url(u)
                    self.db.add_link(conn, "artist", artist_id, plat, u)
                    if not discogs_id and extra.get("discogs_artist_id"):
                        discogs_id = extra["discogs_artist_id"]
                elif rel.get("artist") and rel.get("type") in (
                    "member of band",
                    "subgroup",
                    "collaboration",
                    "founder",
                ):
                    target = rel["artist"]
                    t_mbid = target.get("id")
                    t_name = target.get("name") or ""
                    direction = rel.get("direction") or "forward"
                    if rel["type"] == "member of band":
                        rel_type = "member" if direction == "backward" else "member_of"
                    else:
                        rel_type = rel["type"].replace(" ", "_")
                    attrs = ", ".join(rel.get("attributes") or [])
                    t_row = conn.execute("SELECT id FROM artists WHERE mbid=?", (t_mbid,)).fetchone()
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO artist_relations
                        (source_artist_id, target_artist_id, target_name, target_mbid, relation_type, instruments, begin_date, end_date, active, source)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'musicbrainz')
                        """,
                        (
                            artist_id,
                            t_row["id"] if t_row else None,
                            t_name,
                            t_mbid,
                            rel_type,
                            attrs,
                            rel.get("begin"),
                            rel.get("end"),
                            0 if rel.get("ended") else 1,
                        ),
                    )

            for g in data.get("genres") or []:
                self.db.add_tag(conn, "artist", artist_id, "mb_genre", g.get("name"), g.get("count", 1))
            for t in data.get("tags") or []:
                if int(t.get("count") or 0) > 0:
                    self.db.add_tag(conn, "artist", artist_id, "mb_tag", t.get("name"), t.get("count", 1))

            self.db.add_link(conn, "artist", artist_id, "MusicBrainz", f"https://musicbrainz.org/artist/{mbid}")
            conn.execute(
                """
                UPDATE artists SET
                    mbid=?,
                    discogs_id=COALESCE(discogs_id, ?),
                    sort_name=COALESCE(?, sort_name),
                    disambiguation=COALESCE(?, disambiguation),
                    artist_type=COALESCE(?, artist_type),
                    gender=COALESCE(?, gender),
                    country=COALESCE(?, country),
                    area=COALESCE(?, area),
                    begin_area=COALESCE(?, begin_area),
                    end_area=COALESCE(?, end_area),
                    begin_date=COALESCE(?, begin_date),
                    end_date=COALESCE(?, end_date),
                    ended=?,
                    mb_rating=?,
                    mb_rating_count=?,
                    enriched_mb=1,
                    updated_at=?
                WHERE id=?
                """,
                (
                    mbid,
                    discogs_id,
                    data.get("sort-name"),
                    data.get("disambiguation") or None,
                    data.get("type"),
                    data.get("gender"),
                    data.get("country"),
                    area,
                    begin_area,
                    end_area,
                    life.get("begin"),
                    life.get("end"),
                    1 if life.get("ended") else 0,
                    rating.get("value"),
                    int(rating.get("votes-count") or 0),
                    int(time.time()),
                    artist_id,
                ),
            )

    async def enrich_artist_dg(self, artist_id: int, force: bool = False) -> None:
        with self.db.session() as conn:
            row = conn.execute("SELECT * FROM artists WHERE id=?", (artist_id,)).fetchone()
            if not row or (row["enriched_dg"] and not force):
                return
            artist = dict(row)

        dg_id = artist.get("discogs_id")
        if not dg_id:
            results = await self.discogs.search_artist(artist["name"])
            target_norm = normalize_text(artist["name"])
            for r in results:
                if normalize_text(clean_discogs_name(r.get("title") or "")) == target_norm:
                    dg_id = r.get("id")
                    break
            if not dg_id and results:
                dg_id = results[0].get("id")

        if not dg_id:
            with self.db.session() as conn:
                conn.execute("UPDATE artists SET enriched_dg=1, updated_at=? WHERE id=?", (int(time.time()), artist_id))
            return

        data = await self.discogs.get_artist(int(dg_id))
        if not data:
            with self.db.session() as conn:
                conn.execute("UPDATE artists SET discogs_id=?, enriched_dg=1, updated_at=? WHERE id=?", (dg_id, int(time.time()), artist_id))
            return

        profile = (data.get("profile") or "").strip() or None
        with self.db.session() as conn:
            self.db.add_link(conn, "artist", artist_id, "Discogs", f"https://www.discogs.com/artist/{dg_id}")
            for u in data.get("urls") or []:
                if u:
                    plat, _ = parse_platform_from_url(u)
                    self.db.add_link(conn, "artist", artist_id, plat, u)

            for m in data.get("members") or []:
                m_name = clean_discogs_name(m.get("name") or "")
                if not m_name:
                    continue
                t_row = conn.execute("SELECT id FROM artists WHERE discogs_id=? OR name_norm=?", (m.get("id"), normalize_text(m_name))).fetchone()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO artist_relations
                    (source_artist_id, target_artist_id, target_name, target_discogs_id, relation_type, active, source)
                    VALUES (?, ?, ?, ?, 'member', ?, 'discogs')
                    """,
                    (artist_id, t_row["id"] if t_row else None, m_name, m.get("id"), 1 if m.get("active") else 0),
                )

            for g in data.get("groups") or []:
                g_name = clean_discogs_name(g.get("name") or "")
                if not g_name:
                    continue
                t_row = conn.execute("SELECT id FROM artists WHERE discogs_id=? OR name_norm=?", (g.get("id"), normalize_text(g_name))).fetchone()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO artist_relations
                    (source_artist_id, target_artist_id, target_name, target_discogs_id, relation_type, active, source)
                    VALUES (?, ?, ?, ?, 'member_of', ?, 'discogs')
                    """,
                    (artist_id, t_row["id"] if t_row else None, g_name, g.get("id"), 1 if g.get("active") else 0),
                )

            for al_item in data.get("aliases") or []:
                a_name = clean_discogs_name(al_item.get("name") or "")
                if not a_name or normalize_text(a_name) == normalize_text(artist["name"]):
                    continue
                t_row = conn.execute(
                    "SELECT id FROM artists WHERE discogs_id=? OR name_norm=?",
                    (al_item.get("id"), normalize_text(a_name)),
                ).fetchone()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO artist_relations
                    (source_artist_id, target_artist_id, target_name, target_discogs_id, relation_type, active, source)
                    VALUES (?, ?, ?, ?, 'alias', 1, 'discogs')
                    """,
                    (artist_id, t_row["id"] if t_row else None, a_name, al_item.get("id")),
                )

            conn.execute(
                """
                UPDATE artists SET
                    discogs_id=?,
                    bio=COALESCE(?, bio),
                    enriched_dg=1,
                    updated_at=?
                WHERE id=?
                """,
                (int(dg_id), profile, int(time.time()), artist_id),
            )

    # ------------------------------------------------------------------
    # Single-Entity Enrichment: Album
    # ------------------------------------------------------------------
    async def enrich_album_mb(self, album_id: int, force: bool = False) -> None:
        with self.db.session() as conn:
            row = conn.execute("SELECT * FROM albums WHERE id=?", (album_id,)).fetchone()
            if not row or (row["enriched_mb"] and not force):
                return
            al = dict(row)
            ar_row = conn.execute(
                "SELECT ar.id, ar.name, ar.mbid FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=? ORDER BY aa.position LIMIT 1",
                (album_id,),
            ).fetchone()
            primary_artist = dict(ar_row) if ar_row else None

        rg_mbid = al.get("mb_release_group_id")
        rel_mbid = al.get("mb_release_id")
        cleaned_title = clean_album_title(al["title"])

        # 1. Exact UPC/barcode match
        if not rg_mbid and al.get("upc"):
            rels = await self.mb.search_release_by_barcode(al["upc"])
            if rels:
                rel_mbid = rels[0].get("id")
                rg_mbid = (rels[0].get("release-group") or {}).get("id")

        # 2. Fallback: Release Group search
        if not rg_mbid:
            aname = primary_artist["name"] if primary_artist else ""
            cands = await self.mb.search_release_group(aname, cleaned_title)
            tnorm = normalize_text(cleaned_title)
            for c in cands:
                if normalize_text(c.get("title")) == tnorm:
                    rg_mbid = c.get("id")
                    break
            if not rg_mbid and cands and int(cands[0].get("score") or 0) >= 85:
                rg_mbid = cands[0].get("id")

        if not rg_mbid:
            with self.db.session() as conn:
                conn.execute("UPDATE albums SET enriched_mb=1, updated_at=? WHERE id=?", (int(time.time()), album_id))
            return

        rg = await self.mb.lookup_release_group(rg_mbid)
        if not rg:
            with self.db.session() as conn:
                conn.execute("UPDATE albums SET mb_release_group_id=?, enriched_mb=1, updated_at=? WHERE id=?", (rg_mbid, int(time.time()), album_id))
            return

        if not rel_mbid and rg.get("releases"):
            # Pick earliest official release
            official = [r for r in rg["releases"] if (r.get("status") or "").lower() == "official"] or rg["releases"]
            official.sort(key=lambda r: r.get("date") or "9999")
            rel_mbid = official[0].get("id")

        rel_data = await self.mb.lookup_release(rel_mbid) if rel_mbid else None
        first_date = rg.get("first-release-date") or (rel_data or {}).get("date")
        first_year = extract_year(first_date)
        primary_type = rg.get("primary-type") or al.get("primary_type") or "Album"
        sec_types = rg.get("secondary-types") or []
        rating = rg.get("rating") or {}
        country = (rel_data or {}).get("country") or al.get("country")

        dg_master_id = al.get("discogs_master_id")
        dg_release_id = al.get("discogs_release_id")

        with self.db.session() as conn:
            # Propagate artist MBID only when the MB artist-credit name matches the local artist
            ac = rg.get("artist-credit") or []
            if ac:
                alb_arts = conn.execute(
                    "SELECT ar.id, ar.name, ar.mbid FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=?",
                    (album_id,),
                ).fetchall()
                for local_ar in alb_arts:
                    if local_ar["mbid"]:
                        continue
                    local_norm = normalize_text(local_ar["name"])
                    if not local_norm:
                        continue
                    for credit in ac:
                        if not isinstance(credit, dict) or not credit.get("artist"):
                            continue
                        mb_art = credit["artist"]
                        mb_names = {normalize_text(mb_art.get("name")), normalize_text(credit.get("name"))}
                        if local_norm in mb_names and mb_art.get("id"):
                            conn.execute(
                                "UPDATE artists SET mbid=COALESCE(mbid, ?) WHERE id=?",
                                (mb_art["id"], local_ar["id"]),
                            )
                            break

            for g in rg.get("genres") or []:
                self.db.add_tag(conn, "album", album_id, "mb_genre", g.get("name"), g.get("count", 1))
            for t in rg.get("tags") or []:
                if int(t.get("count") or 0) > 0:
                    self.db.add_tag(conn, "album", album_id, "mb_tag", t.get("name"), t.get("count", 1))

            self.db.add_link(conn, "album", album_id, "MusicBrainz", f"https://musicbrainz.org/release-group/{rg_mbid}")

            # Relations from RG & Release
            for src_obj in (rg, rel_data or {}):
                for rel in src_obj.get("relations") or []:
                    if rel.get("url") and rel["url"].get("resource"):
                        u = rel["url"]["resource"]
                        plat, extra = parse_platform_from_url(u)
                        self.db.add_link(conn, "album", album_id, plat, u)
                        if not dg_master_id and extra.get("discogs_master_id"):
                            dg_master_id = extra["discogs_master_id"]
                        if not dg_release_id and extra.get("discogs_release_id"):
                            dg_release_id = extra["discogs_release_id"]
                    elif rel.get("artist"):
                        self.db.add_credit(
                            conn,
                            rel["artist"].get("name") or "",
                            "album",
                            album_id,
                            rel.get("type") or "Contributor",
                            "musicbrainz",
                            detail=", ".join(rel.get("attributes") or []),
                            mbid=rel["artist"].get("id"),
                        )
                    elif rel.get("place"):
                        self.db.add_credit(
                            conn,
                            rel["place"].get("name") or "",
                            "album",
                            album_id,
                            rel.get("type") or "Studio",
                            "musicbrainz",
                        )

            # Labels from Release
            for li in (rel_data or {}).get("label-info") or []:
                lab = li.get("label")
                if lab and lab.get("name"):
                    lid = self.db.upsert_label(conn, lab["name"], mbid=lab.get("id"))
                    conn.execute(
                        "INSERT OR IGNORE INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, ?, 'musicbrainz')",
                        (album_id, lid, li.get("catalog-number") or ""),
                    )

            sp_yr = al.get("spotify_year")
            if first_year and sp_yr and int(first_year) > int(sp_yr):
                first_year = int(sp_yr)
                first_date = al.get("spotify_release_date") or str(sp_yr)
            norm_country = normalize_country_code(country)

            conn.execute(
                """
                UPDATE albums SET
                    mb_release_group_id=?,
                    mb_release_id=?,
                    discogs_master_id=COALESCE(discogs_master_id, ?),
                    discogs_release_id=COALESCE(discogs_release_id, ?),
                    original_release_date=COALESCE(?, original_release_date),
                    original_year=COALESCE(?, original_year),
                    primary_type=?,
                    secondary_types_json=?,
                    country=COALESCE(?, country),
                    mb_rating=?,
                    mb_rating_count=?,
                    enriched_mb=1,
                    updated_at=?
                WHERE id=?
                """,
                (
                    rg_mbid,
                    rel_mbid,
                    dg_master_id,
                    dg_release_id,
                    first_date,
                    first_year,
                    primary_type,
                    json.dumps(sec_types),
                    norm_country,
                    rating.get("value"),
                    int(rating.get("votes-count") or 0),
                    int(time.time()),
                    album_id,
                ),
            )

    async def enrich_album_dg(self, album_id: int, force: bool = False) -> None:
        with self.db.session() as conn:
            row = conn.execute("SELECT * FROM albums WHERE id=?", (album_id,)).fetchone()
            if not row or (row["enriched_dg"] and not force):
                return
            al = dict(row)
            ar_row = conn.execute(
                "SELECT ar.id, ar.name FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=? ORDER BY aa.position LIMIT 1",
                (album_id,),
            ).fetchone()
            primary_artist = dict(ar_row) if ar_row else None
            track_rows = conn.execute("SELECT id, title_norm, track_number FROM tracks WHERE album_id=?", (album_id,)).fetchall()
            tracks_by_norm = {r["title_norm"]: r["id"] for r in track_rows}

        master_id = al.get("discogs_master_id")
        release_id = al.get("discogs_release_id")
        cleaned_title = clean_album_title(al["title"])

        if not master_id and not release_id and al.get("upc"):
            res = await self.discogs.search_by_barcode(al["upc"])
            if res:
                master_id = res[0].get("master_id") or (res[0].get("id") if res[0].get("type") == "master" else None)
                release_id = res[0].get("id") if res[0].get("type") == "release" else None

        if not master_id and not release_id:
            aname = primary_artist["name"] if primary_artist else ""
            res = await self.discogs.search_master(aname, cleaned_title)
            if res:
                first = res[0]
                if first.get("type") == "master":
                    master_id = first.get("id")
                else:
                    release_id = first.get("id")
                    master_id = first.get("master_id") or None

        if not master_id and not release_id:
            with self.db.session() as conn:
                conn.execute("UPDATE albums SET enriched_dg=1, updated_at=? WHERE id=?", (int(time.time()), album_id))
            return

        master_data = await self.discogs.get_master(int(master_id)) if master_id else None
        if master_data and not release_id:
            release_id = master_data.get("main_release")
        release_data = await self.discogs.get_release(int(release_id)) if release_id else None
        if not master_data and release_data and release_data.get("master_id"):
            master_id = release_data["master_id"]
            master_data = await self.discogs.get_master(int(master_id))

        genres = (master_data or {}).get("genres") or (release_data or {}).get("genres") or []
        styles = (master_data or {}).get("styles") or (release_data or {}).get("styles") or []
        dg_year = (master_data or {}).get("year") or (release_data or {}).get("year")
        if dg_year and (int(dg_year) < 1850 or int(dg_year) > 2100):
            dg_year = None
        notes = ((release_data or {}).get("notes") or (master_data or {}).get("notes") or "").strip() or None
        country = (release_data or {}).get("country") or None
        comm = (release_data or {}).get("community") or {}
        rating_obj = comm.get("rating") or {}

        with self.db.session() as conn:
            for g in genres:
                self.db.add_tag(conn, "album", album_id, "discogs_genre", g, 10)
            for s in styles:
                self.db.add_tag(conn, "album", album_id, "discogs_style", s, 10)

            if master_id:
                self.db.add_link(conn, "album", album_id, "Discogs", f"https://www.discogs.com/master/{master_id}")
            elif release_id:
                self.db.add_link(conn, "album", album_id, "Discogs", f"https://www.discogs.com/release/{release_id}")

            # Labels
            for lab in (release_data or {}).get("labels") or []:
                lname = clean_discogs_name(lab.get("name") or "")
                if not lname:
                    continue
                lid = self.db.upsert_label(conn, lname, discogs_id=lab.get("id"))
                conn.execute(
                    "INSERT OR IGNORE INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, ?, 'discogs')",
                    (album_id, lid, lab.get("catno") or ""),
                )

            # Album-level credits (extraartists) & studios (companies)
            for ex in (release_data or {}).get("extraartists") or []:
                pname = clean_discogs_name(ex.get("name") or "")
                role = (ex.get("role") or "Contributor").strip()
                if pname:
                    self.db.add_credit(conn, pname, "album", album_id, role, "discogs", detail=ex.get("tracks") or "", discogs_id=ex.get("id"))

            for comp in (release_data or {}).get("companies") or []:
                cname = clean_discogs_name(comp.get("name") or "")
                etype = (comp.get("entity_type_name") or "Company").strip()
                if cname and any(k in etype.lower() for k in ("record", "mix", "master", "studio", "publish")):
                    self.db.add_credit(conn, cname, "album", album_id, etype, "discogs", discogs_id=comp.get("id"))

            # Track-level credits from Discogs tracklist
            tl = (release_data or {}).get("tracklist") or (master_data or {}).get("tracklist") or []
            for item in tl:
                ex_list = item.get("extraartists") or []
                if not ex_list:
                    continue
                tnorm = normalize_text(item.get("title"))
                tid = tracks_by_norm.get(tnorm)
                if not tid:
                    continue
                for ex in ex_list:
                    pname = clean_discogs_name(ex.get("name") or "")
                    role = (ex.get("role") or "Contributor").strip()
                    if pname:
                        self.db.add_credit(conn, pname, "track", tid, role, "discogs", discogs_id=ex.get("id"))

            # Use Discogs year if we don't have an earlier original_year (and never newer than spotify_year)
            sp_yr = al.get("spotify_year")
            cur_year = al.get("original_year")
            use_year = cur_year
            use_date = al.get("original_release_date")
            if dg_year and (not sp_yr or int(dg_year) <= int(sp_yr)) and (not cur_year or int(dg_year) < int(cur_year)):
                use_year = int(dg_year)
                use_date = str(dg_year)
            norm_country = normalize_country_code(country)

            conn.execute(
                """
                UPDATE albums SET
                    discogs_master_id=?,
                    discogs_release_id=?,
                    original_year=COALESCE(?, original_year),
                    original_release_date=COALESCE(?, original_release_date),
                    country=COALESCE(country, ?),
                    notes=COALESCE(?, notes),
                    discogs_rating=?,
                    discogs_rating_count=?,
                    discogs_have=?,
                    discogs_want=?,
                    enriched_dg=1,
                    updated_at=?
                WHERE id=?
                """,
                (
                    master_id,
                    release_id,
                    use_year,
                    use_date,
                    norm_country,
                    notes,
                    rating_obj.get("average"),
                    int(rating_obj.get("count") or 0),
                    int(comm.get("have") or 0),
                    int(comm.get("want") or 0),
                    int(time.time()),
                    album_id,
                ),
            )

    # ------------------------------------------------------------------
    # Phase 3: On-Demand Deep Track Enrichment (ISRC -> Recording -> Work)
    # ------------------------------------------------------------------
    async def enrich_track_deep(self, track_id: int) -> None:
        with self.db.session() as conn:
            row = conn.execute("SELECT * FROM tracks WHERE id=?", (track_id,)).fetchone()
            if not row or row["enriched_mb"]:
                return
            tr = dict(row)
            ar_row = conn.execute(
                "SELECT ar.name FROM track_artists ta JOIN artists ar ON ar.id=ta.artist_id WHERE ta.track_id=? ORDER BY ta.position LIMIT 1",
                (track_id,),
            ).fetchone()
            artist_name = ar_row["name"] if ar_row else ""

        isrc = tr.get("isrc")
        if not isrc:
            sp_tr = await self.spotify.get_track(tr["spotify_id"])
            isrc = ((sp_tr or {}).get("external_ids") or {}).get("isrc")

        # Bug note (2026-11): Track enrichment runs interactively under MB's global 1 req/s lock.
        # Previously, checking up to 3 + 3 + 3 candidates with 25s x 4 retries caused 10-58s stalls.
        # Bound cascade to 2 primary recordings + 1 cleaned-title fallback + 2 works, reuse matched
        # work_data, and use interactive=True (12s timeout, max 2 attempts).
        cleaned_title = clean_track_title(tr["title"])
        raw_title_lower = (tr["title"] or "").strip().lower()
        searched_cleaned_title = False
        rec_mbid = tr.get("mb_recording_id")
        candidate_rec_ids: list[str] = []
        if rec_mbid:
            candidate_rec_ids.append(rec_mbid)
        if not candidate_rec_ids and isrc:
            recs = await self.mb.search_recording_by_isrc(isrc, interactive=True)
            for r in recs[:2]:
                if r.get("id") and r["id"] not in candidate_rec_ids:
                    candidate_rec_ids.append(r["id"])
        if not candidate_rec_ids:
            recs = await self.mb.search_recording(artist_name, tr["title"], interactive=True)
            if cleaned_title and cleaned_title.lower() == raw_title_lower:
                searched_cleaned_title = True
            for r in recs[:2]:
                if int(r.get("score") or 0) >= 85 and r.get("id") and r["id"] not in candidate_rec_ids:
                    candidate_rec_ids.append(r["id"])
        if not candidate_rec_ids and cleaned_title and cleaned_title.lower() != raw_title_lower:
            searched_cleaned_title = True
            recs = await self.mb.search_recording(artist_name, cleaned_title, interactive=True)
            for r in recs[:2]:
                if int(r.get("score") or 0) >= 80 and r.get("id") and r["id"] not in candidate_rec_ids:
                    candidate_rec_ids.append(r["id"])

        rec = None
        work_mbid = None
        work_data = None
        for cid in candidate_rec_ids:
            cand_rec = await self.mb.lookup_recording(cid, interactive=True)
            if not cand_rec:
                continue
            if rec is None:
                rec = cand_rec
                rec_mbid = cid
            for rel in cand_rec.get("relations") or []:
                if rel.get("work") and rel["work"].get("id"):
                    work_mbid = rel["work"]["id"]
                    rec = cand_rec
                    rec_mbid = cid
                    break
            if work_mbid:
                break

        # If primary recording had no Work link, try at most 1 extra cleaned-title recording
        if not work_mbid and cleaned_title and not searched_cleaned_title:
            recs_clean = await self.mb.search_recording(artist_name, cleaned_title, interactive=True)
            extra_checked = 0
            for r in recs_clean[:3]:
                cid = r.get("id")
                if not cid or cid in candidate_rec_ids or int(r.get("score") or 0) < 80:
                    continue
                extra_checked += 1
                cand_rec = await self.mb.lookup_recording(cid, interactive=True)
                if not cand_rec:
                    if extra_checked >= 1:
                        break
                    continue
                if rec is None:
                    rec = cand_rec
                    rec_mbid = cid
                for rel in cand_rec.get("relations") or []:
                    if rel.get("work") and rel["work"].get("id"):
                        work_mbid = rel["work"]["id"]
                        rec = cand_rec
                        rec_mbid = cid
                        break
                if work_mbid or extra_checked >= 1:
                    break

        # Direct Work search fallback if recording had no linked Work (common on older/live Brazilian recordings)
        if not work_mbid and cleaned_title and len(normalize_text(cleaned_title)) >= 4:
            target_wnorm = normalize_text(cleaned_title)
            works_found = await self.mb.search_work(cleaned_title, interactive=True)
            exact_works = [
                w for w in works_found
                if w.get("id") and int(w.get("score") or 0) >= 95 and normalize_text(w.get("title")) == target_wnorm
            ]
            if len(exact_works) == 1:
                work_mbid = exact_works[0]["id"]
            elif exact_works:
                ar_norm = normalize_text(artist_name)
                for w in exact_works[:2]:
                    wd = await self.mb.lookup_work(w["id"], interactive=True)
                    if not wd:
                        continue
                    # Match if any artist relation or recording mentions our artist
                    rel_artists = [
                        normalize_text((r.get("artist") or {}).get("name"))
                        for r in (wd.get("relations") or [])
                        if r.get("artist")
                    ]
                    if ar_norm and any(ar_norm in rn or rn in ar_norm for rn in rel_artists if rn):
                        work_mbid = w["id"]
                        work_data = wd
                        break

        if not rec_mbid and not work_mbid:
            with self.db.session() as conn:
                conn.execute("UPDATE tracks SET isrc=COALESCE(?, isrc), enriched_mb=1, updated_at=? WHERE id=?", (isrc, int(time.time()), track_id))
            return

        if work_mbid and work_data is None:
            work_data = await self.mb.lookup_work(work_mbid, interactive=True)
        rating = (rec or {}).get("rating") or {}

        with self.db.session() as conn:
            if work_data and work_mbid:
                langs = work_data.get("languages") or []
                lang = work_data.get("language") or (langs[0] if langs else None)
                conn.execute(
                    """
                    INSERT INTO works (mb_work_id, title, language, disambiguation, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(mb_work_id) DO UPDATE SET
                        title=excluded.title, language=COALESCE(excluded.language, works.language),
                        disambiguation=COALESCE(excluded.disambiguation, works.disambiguation), updated_at=excluded.updated_at
                    """,
                    (work_mbid, work_data.get("title") or tr["title"], lang, work_data.get("disambiguation") or None, int(time.time())),
                )
                for rel in work_data.get("relations") or []:
                    if rel.get("artist"):
                        self.db.add_credit(
                            conn,
                            rel["artist"].get("name") or "",
                            "work",
                            work_mbid,
                            rel.get("type") or "Composer",
                            "musicbrainz",
                            detail=", ".join(rel.get("attributes") or []),
                            mbid=rel["artist"].get("id"),
                        )
                # On-demand: link other local tracks whose MB recording ID or cleaned title matches this Work
                work_title_norm = normalize_text(clean_track_title(work_data.get("title") or tr["title"]))
                work_rec_ids = [
                    rel["recording"]["id"]
                    for rel in (work_data.get("relations") or [])
                    if rel.get("recording") and rel["recording"].get("id")
                ]
                if work_rec_ids:
                    ph = ",".join("?" for _ in work_rec_ids)
                    conn.execute(
                        f"UPDATE tracks SET mb_work_id=? WHERE mb_work_id IS NULL AND mb_recording_id IN ({ph})",
                        [work_mbid] + work_rec_ids,
                    )
                if work_title_norm and len(work_title_norm) >= 3:
                    cand_local = conn.execute(
                        "SELECT id, title FROM tracks WHERE mb_work_id IS NULL AND (title_norm = ? OR title_norm LIKE ?) LIMIT 80",
                        (work_title_norm, f"{work_title_norm} %"),
                    ).fetchall()
                    for cl in cand_local:
                        if normalize_text(clean_track_title(cl["title"])) == work_title_norm:
                            conn.execute("UPDATE tracks SET mb_work_id=? WHERE id=?", (work_mbid, cl["id"]))

            for rel in (rec or {}).get("relations") or []:
                if rel.get("artist"):
                    self.db.add_credit(
                        conn,
                        rel["artist"].get("name") or "",
                        "track",
                        track_id,
                        rel.get("type") or "Performer",
                        "musicbrainz",
                        detail=", ".join(rel.get("attributes") or []),
                        mbid=rel["artist"].get("id"),
                    )
                elif rel.get("place"):
                    self.db.add_credit(
                        conn,
                        rel["place"].get("name") or "",
                        "track",
                        track_id,
                        rel.get("type") or "Studio",
                        "musicbrainz",
                    )

            for g in (rec or {}).get("genres") or []:
                self.db.add_tag(conn, "track", track_id, "mb_genre", g.get("name"), g.get("count", 1))
            for t in (rec or {}).get("tags") or []:
                if int(t.get("count") or 0) > 0:
                    self.db.add_tag(conn, "track", track_id, "mb_tag", t.get("name"), t.get("count", 1))

            conn.execute(
                """
                UPDATE tracks SET
                    isrc=COALESCE(?, isrc),
                    mb_recording_id=?,
                    mb_work_id=?,
                    mb_rating=?,
                    mb_rating_count=?,
                    enriched_mb=1,
                    updated_at=?
                WHERE id=?
                """,
                (
                    isrc,
                    rec_mbid,
                    work_mbid,
                    rating.get("value"),
                    int(rating.get("votes-count") or 0),
                    int(time.time()),
                    track_id,
                ),
            )

    async def find_work_covers_on_spotify(self, track_id: int, limit: int = 12) -> list[dict[str, Any]]:
        """Finds other recordings of the same MB Work + same-title versions on Spotify (cached & deduplicated)."""
        await self.enrich_track_deep(track_id)
        with self.db.session() as conn:
            row = conn.execute(
                "SELECT spotify_id, title, mb_work_id, mb_recording_id FROM tracks WHERE id=?",
                (track_id,),
            ).fetchone()
            if not row:
                return []
            self_sp_id = row["spotify_id"]
            track_title = row["title"] or ""
            work_mbid = row["mb_work_id"]
            self_rec = row["mb_recording_id"]
            cleaned_title = clean_track_title(track_title)
            base_norm = normalize_text(cleaned_title)
            cache_key = work_mbid or (f"title:{base_norm}" if base_norm else None)
            if not cache_key:
                return []

            # Clean up any legacy corrupted cache rows where multiple MB recordings pointed to the same Spotify track
            conn.execute(
                """
                DELETE FROM work_covers_cache
                WHERE mb_work_id=? AND spotify_track_id IN (
                    SELECT spotify_track_id FROM work_covers_cache
                    WHERE mb_work_id=? AND spotify_track_id IS NOT NULL
                    GROUP BY spotify_track_id
                    HAVING COUNT(*) > 1
                )
                """,
                (cache_key, cache_key),
            )
            seen_sp_ids: set[str] = {
                r["spotify_track_id"]
                for r in conn.execute(
                    "SELECT spotify_track_id FROM work_covers_cache WHERE mb_work_id=? AND spotify_track_id IS NOT NULL",
                    (cache_key,),
                ).fetchall()
            }
            seen_artists: set[str] = {
                normalize_text(r["artist_name"])
                for r in conn.execute(
                    "SELECT artist_name FROM work_covers_cache WHERE mb_work_id=? AND spotify_track_id IS NOT NULL",
                    (cache_key,),
                ).fetchall()
                if r["artist_name"]
            }
            if self_sp_id:
                seen_sp_ids.add(self_sp_id)

        # 1. MusicBrainz Work recordings (confirmed same composition)
        if work_mbid:
            work_data = await self.mb.lookup_work(work_mbid)
            checked = 0
            for rel in (work_data or {}).get("relations") or []:
                rec = rel.get("recording")
                if not rec or not rec.get("id") or rec["id"] == self_rec:
                    continue
                rmbid = rec["id"]
                with self.db.session() as conn:
                    exists = conn.execute(
                        "SELECT 1 FROM work_covers_cache WHERE mb_work_id=? AND mb_recording_id=?",
                        (cache_key, rmbid),
                    ).fetchone()
                if exists:
                    continue
                if checked >= limit:
                    break
                checked += 1

                # Extract artist credit & ISRC; /work recording-rels omit them so lookup the recording
                ac = rec.get("artist-credit") or []
                isrcs = rec.get("isrcs") or []
                if not ac and not isrcs:
                    full_rec = await self.mb.lookup_recording(rmbid)
                    if full_rec:
                        ac = full_rec.get("artist-credit") or []
                        isrcs = full_rec.get("isrcs") or []
                        if not rec.get("title") and full_rec.get("title"):
                            rec = full_rec

                artist_name = "".join(
                    (
                        (c.get("name") or (c.get("artist") or {}).get("name") or "") + (c.get("joinphrase") or "")
                        if isinstance(c, dict)
                        else str(c)
                    )
                    for c in ac
                ).strip()
                isrc = isrcs[0] if isrcs else None
                title = rec.get("title") or (work_data or {}).get("title") or track_title

                # Never search Spotify by title alone here — wait for title fallback step below
                sp_hit = None
                if isrc or artist_name:
                    candidate = await self.spotify.search_track_by_isrc_or_name(title, artist_name, isrc=isrc)
                    if candidate and candidate.get("id"):
                        if isrc:
                            sp_hit = candidate
                        else:
                            cand_artists = [normalize_text(a.get("name")) for a in (candidate.get("artists") or [])]
                            want_norm = normalize_text(artist_name)
                            if want_norm and any(
                                ca == want_norm or want_norm in ca or ca in want_norm for ca in cand_artists if ca
                            ):
                                sp_hit = candidate

                with self.db.session() as conn:
                    if sp_hit and sp_hit.get("id") not in seen_sp_ids:
                        seen_sp_ids.add(sp_hit["id"])
                        alb = sp_hit.get("album") or {}
                        imgs = alb.get("images") or []
                        art_names = ", ".join(a.get("name", "") for a in (sp_hit.get("artists") or []))
                        primary_norm = normalize_text((sp_hit.get("artists") or [{}])[0].get("name"))
                        if primary_norm:
                            seen_artists.add(primary_norm)
                        if art_names:
                            seen_artists.add(normalize_text(art_names))
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO work_covers_cache
                            (mb_work_id, mb_recording_id, title, artist_name, spotify_track_id, spotify_album_id, spotify_album_name, spotify_cover_url, spotify_url, checked_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                cache_key,
                                rmbid,
                                sp_hit.get("name") or title,
                                art_names or artist_name,
                                sp_hit.get("id"),
                                alb.get("id"),
                                alb.get("name"),
                                imgs[0]["url"] if imgs else None,
                                (sp_hit.get("external_urls") or {}).get("spotify"),
                                int(time.time()),
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO work_covers_cache
                            (mb_work_id, mb_recording_id, title, artist_name, spotify_track_id, checked_at)
                            VALUES (?, ?, ?, ?, NULL, ?)
                            """,
                            (cache_key, rmbid, title, artist_name, int(time.time())),
                        )

        # 2. Complement with direct Spotify title search (deduplicated per primary artist)
        if base_norm and len(base_norm) >= 3:
            try:
                sp_res = await self.spotify.search(f'track:"{cleaned_title}"', types="track", limit=20)
                sp_items = (sp_res.get("tracks") or {}).get("items") or []
            except Exception:
                sp_items = []
            with self.db.session() as conn:
                for it in sp_items:
                    sp_id = it.get("id")
                    if not sp_id or sp_id in seen_sp_ids:
                        continue
                    it_title = it.get("name") or ""
                    it_norm = normalize_text(clean_track_title(it_title))
                    if not it_norm:
                        continue
                    # Match exact cleaned title or medleys/versions starting with the cleaned title
                    if it_norm != base_norm and not it_norm.startswith(base_norm + " "):
                        continue
                    artists_list = it.get("artists") or []
                    art_names = ", ".join(a.get("name", "") for a in artists_list if a.get("name"))
                    primary_norm = normalize_text(artists_list[0].get("name") if artists_list else "")
                    if not art_names or not primary_norm or primary_norm in seen_artists:
                        continue
                    seen_sp_ids.add(sp_id)
                    seen_artists.add(primary_norm)
                    alb = it.get("album") or {}
                    imgs = alb.get("images") or []
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO work_covers_cache
                        (mb_work_id, mb_recording_id, title, artist_name, spotify_track_id, spotify_album_id, spotify_album_name, spotify_cover_url, spotify_url, checked_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cache_key,
                            f"sp_title:{sp_id}",
                            it_title,
                            art_names,
                            sp_id,
                            alb.get("id"),
                            alb.get("name"),
                            imgs[0]["url"] if imgs else None,
                            (it.get("external_urls") or {}).get("spotify"),
                            int(time.time()),
                        ),
                    )

        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT * FROM work_covers_cache
                WHERE mb_work_id=? AND spotify_track_id IS NOT NULL AND spotify_track_id != ?
                GROUP BY spotify_track_id
                ORDER BY (CASE WHEN mb_recording_id LIKE 'sp_title:%' THEN 1 ELSE 0 END) ASC, artist_name ASC
                """,
                (cache_key, self_sp_id or ""),
            ).fetchall()
            return [
                {**dict(r), "match_source": "title" if str(r["mb_recording_id"]).startswith("sp_title:") else "work"}
                for r in rows
            ]

    # ------------------------------------------------------------------
    # On-Demand External Artist & Discography Loader
    # ------------------------------------------------------------------
    async def open_spotify_artist_on_demand(self, spotify_artist_id: str, load_discography: bool = True) -> int | None:
        sp_artist = await self.spotify.get_artist(spotify_artist_id)
        if not sp_artist:
            return None
        artist_id = self.db.upsert_artist_spotify(sp_artist, in_library=False, followed=False)
        if load_discography:
            await self.load_artist_discography(artist_id)
        # Kick off enrichment in background so UI responds fast
        asyncio.create_task(self._enrich_artist_both(artist_id))
        return artist_id

    async def _enrich_artist_both(self, artist_id: int) -> None:
        try:
            await self.enrich_artist_mb(artist_id)
        except Exception:
            pass
        try:
            await self.enrich_artist_dg(artist_id)
        except Exception:
            pass

    async def load_artist_discography(self, artist_id: int) -> int:
        with self.db.session() as conn:
            row = conn.execute("SELECT spotify_id FROM artists WHERE id=?", (artist_id,)).fetchone()
            if not row or not row["spotify_id"]:
                return 0
            sp_id = row["spotify_id"]

        sp_albums = await self.spotify.get_artist_albums(sp_id)
        count = 0
        for alb in sp_albums:
            if alb and alb.get("id"):
                self.db.upsert_album_spotify(alb, in_library=False)
                count += 1
        with self.db.session() as conn:
            conn.execute("UPDATE artists SET discography_loaded=1, updated_at=? WHERE id=?", (int(time.time()), artist_id))
        return count

    async def find_artist_external_credits_on_spotify(
        self,
        artist_id: int,
        limit: int = 15,
    ) -> list[dict[str, Any]]:
        """Finds albums by OTHER artists where this artist is credited on Discogs, verified on Spotify."""
        with self.db.session() as conn:
            row = conn.execute("SELECT id, name, name_norm, discogs_id FROM artists WHERE id=?", (artist_id,)).fetchone()
            if not row:
                return []
            artist = dict(row)

        dg_id = artist.get("discogs_id")
        if not dg_id:
            await self.enrich_artist_dg(artist_id, force=True)
            with self.db.session() as conn:
                row = conn.execute("SELECT discogs_id FROM artists WHERE id=?", (artist_id,)).fetchone()
                dg_id = row["discogs_id"] if row else None
        if not dg_id:
            return []

        releases = await self.discogs.get_artist_releases(int(dg_id), page=1, per_page=60)
        if not releases:
            return []

        artist_norm = artist["name_norm"]
        with self.db.session() as conn:
            local_album_norms = {
                r["title_norm"]
                for r in conn.execute(
                    """
                    SELECT DISTINCT al.title_norm FROM albums al
                    JOIN album_artists aa ON aa.album_id=al.id
                    WHERE aa.artist_id=?
                    """,
                    (artist_id,),
                ).fetchall()
            }

        seen_candidates: set[tuple[str, str]] = set()
        seen_sp_albums: set[str] = set()
        verified: list[dict[str, Any]] = []
        checked = 0

        for rel in releases:
            role = (rel.get("role") or "").strip()
            if not role or role.lower() == "main":
                continue
            r_title = (rel.get("title") or "").strip()
            r_artist = clean_discogs_name(rel.get("artist") or "")
            if not r_title or not r_artist:
                continue
            r_artist_norm = normalize_text(r_artist)
            r_title_norm = normalize_text(clean_album_title(r_title))
            if not r_title_norm or r_artist_norm == artist_norm or r_artist_norm == "various":
                continue
            if r_title_norm in local_album_norms:
                continue
            cand_key = (r_artist_norm, r_title_norm)
            if cand_key in seen_candidates:
                continue
            seen_candidates.add(cand_key)

            if checked >= 25 or len(verified) >= limit:
                break
            checked += 1

            try:
                raw = await self.spotify.search(f'album:"{clean_album_title(r_title)}" artist:"{r_artist}"', types="album", limit=3)
                items = (raw.get("albums") or {}).get("items") or []
            except Exception:
                items = []

            sp_match = None
            for it in items:
                sp_aid = it.get("id")
                if not sp_aid or sp_aid in seen_sp_albums:
                    continue
                sp_tnorm = normalize_text(clean_album_title(it.get("name") or ""))
                if sp_tnorm == r_title_norm or r_title_norm in sp_tnorm or sp_tnorm in r_title_norm:
                    sp_match = it
                    break

            if not sp_match:
                continue

            sp_aid = sp_match["id"]
            seen_sp_albums.add(sp_aid)
            imgs = sp_match.get("images") or []
            sp_artists = ", ".join(a.get("name", "") for a in (sp_match.get("artists") or []) if a.get("name"))
            verified.append(
                {
                    "spotify_album_id": sp_aid,
                    "title": sp_match.get("name") or r_title,
                    "artist_name": sp_artists or r_artist,
                    "year": rel.get("year") or extract_year(sp_match.get("release_date")),
                    "role": role,
                    "cover_url": imgs[0]["url"] if imgs else None,
                    "spotify_url": (sp_match.get("external_urls") or {}).get("spotify"),
                }
            )

        return verified

    async def ensure_album_full_and_enrich(self, album_id: int) -> None:
        with self.db.session() as conn:
            row = conn.execute("SELECT spotify_id, enriched_mb, enriched_dg FROM albums WHERE id=?", (album_id,)).fetchone()
            if not row:
                return
            sp_id = row["spotify_id"]
            tr_count = conn.execute("SELECT COUNT(*) FROM tracks WHERE album_id=?", (album_id,)).fetchone()[0]

        if tr_count == 0:
            full_alb = await self.spotify.get_album(sp_id)
            if full_alb:
                self.db.upsert_album_spotify(full_alb, in_library=False)
                tracks = await self.spotify.get_album_tracks_all(sp_id)
                if tracks:
                    self.db.upsert_tracks_spotify(album_id, tracks)

        if not row["enriched_mb"]:
            await self.enrich_album_mb(album_id)
        if not row["enriched_dg"]:
            await self.enrich_album_dg(album_id)

    # ------------------------------------------------------------------
    # Related Artist On-Demand, Manual Match Override & Priority Enrich
    # ------------------------------------------------------------------
    async def open_related_artist_on_demand(
        self,
        name: str,
        mbid: str | None = None,
        discogs_id: int | None = None,
    ) -> int | None:
        """Resolves a related artist locally, links Spotify if an exact match exists, or creates a local MB/Discogs artist page."""
        clean_name = name.strip()
        if not clean_name:
            return None
        norm = normalize_text(clean_name)
        with self.db.session() as conn:
            row = None
            if mbid:
                row = conn.execute("SELECT id FROM artists WHERE mbid=?", (mbid,)).fetchone()
            if not row and discogs_id:
                row = conn.execute("SELECT id FROM artists WHERE discogs_id=?", (int(discogs_id),)).fetchone()
            if not row and norm:
                row = conn.execute("SELECT id FROM artists WHERE name_norm=? LIMIT 1", (norm,)).fetchone()
            if row:
                return int(row["id"])

        best_sp = None
        try:
            raw = await self.spotify.search(clean_name, types="artist", limit=5)
            items = (raw.get("artists") or {}).get("items") or []
            best_sp = next((a for a in items if normalize_text(a.get("name")) == norm), None)
        except Exception:
            best_sp = None

        if best_sp and best_sp.get("id"):
            aid = await self.open_spotify_artist_on_demand(best_sp["id"], load_discography=False)
            if aid and (mbid or discogs_id):
                self.db.set_manual_match("artist", aid, mbid=mbid, discogs_id=discogs_id)
                asyncio.create_task(self._enrich_artist_both(aid))
            if aid:
                self.db.reconcile_entity_links()
                return aid

        aid = self.db.upsert_artist_local(clean_name, mbid=mbid, discogs_id=discogs_id)
        self.db.reconcile_entity_links()
        asyncio.create_task(self._enrich_artist_both(aid))
        return aid

    @staticmethod
    def parse_manual_match_input(
        mb_input: str | None = None,
        discogs_input: str | None = None,
    ) -> tuple[str | None, int | None, str]:
        """Parses raw IDs or full MusicBrainz/Discogs URLs into (mbid, discogs_id, discogs_kind)."""
        mbid: str | None = None
        if mb_input is not None:
            s = mb_input.strip()
            if s:
                m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", s, re.IGNORECASE)
                if not m:
                    raise ValueError("MBID inválido. Informe um UUID ou URL do MusicBrainz.")
                mbid = m.group(1).lower()
            else:
                mbid = ""

        dg_id: int | None = None
        dg_kind = "master"
        if discogs_input is not None:
            s = discogs_input.strip()
            if s:
                m_url = re.search(r"discogs\.com/(artist|master|release)/(\d+)", s, re.IGNORECASE)
                if m_url:
                    dg_kind = m_url.group(1).lower()
                    dg_id = int(m_url.group(2))
                elif s.isdigit():
                    dg_id = int(s)
                else:
                    raise ValueError("ID/URL do Discogs inválido. Informe um número ou URL do Discogs.")
            else:
                dg_id = 0
        return mbid, dg_id, dg_kind

    async def apply_manual_match_and_enrich(
        self,
        entity_type: str,
        entity_id: int,
        mb_input: str | None = None,
        discogs_input: str | None = None,
    ) -> bool:
        mbid, dg_id, dg_kind = self.parse_manual_match_input(mb_input, discogs_input)
        ok = self.db.set_manual_match(entity_type, entity_id, mbid=mbid, discogs_id=dg_id, discogs_kind=dg_kind)
        if not ok:
            return False
        tasks = []
        if entity_type == "artist":
            if mbid:
                tasks.append(self.enrich_artist_mb(entity_id, force=True))
            if dg_id:
                tasks.append(self.enrich_artist_dg(entity_id, force=True))
        elif entity_type == "album":
            if mbid:
                tasks.append(self.enrich_album_mb(entity_id, force=True))
            if dg_id:
                tasks.append(self.enrich_album_dg(entity_id, force=True))
        if tasks:
            await asyncio.gather(*tasks)
        return True

    def start_priority_enrich(self, scope_type: str, entity_id: int | None = None, label: str = "") -> bool:
        """Enriches albums belonging to a playlist or saved_tracks in priority mode."""
        if self._task and not self._task.done():
            return False
        album_ids = self.db.get_album_ids_for_scope(scope_type, entity_id)
        if not album_ids:
            return False
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_priority_enrich(album_ids, label or scope_type))
        return True

    async def _run_priority_enrich(self, album_ids: list[int], label: str) -> None:
        with self.db.session() as conn:
            ph = ",".join("?" for _ in album_ids)
            mb_pending = [
                int(r["id"])
                for r in conn.execute(
                    f"SELECT id FROM albums WHERE id IN ({ph}) AND enriched_mb=0", album_ids
                ).fetchall()
            ]
            dg_pending = [
                int(r["id"])
                for r in conn.execute(
                    f"SELECT id FROM albums WHERE id IN ({ph}) AND enriched_dg=0", album_ids
                ).fetchall()
            ]
        total_mb, total_dg = len(mb_pending), len(dg_pending)
        self._emit(
            running=True,
            phase="enrich",
            last_error=None,
            mb_done=0,
            mb_total=total_mb,
            dg_done=0,
            dg_total=total_dg,
            message=f"Enriquecimento prioritário ({label}): {total_mb} MB • {total_dg} Discogs...",
        )

        async def _mb_loop() -> None:
            done = 0
            for aid in mb_pending:
                if self._stop_event.is_set():
                    break
                try:
                    await self.enrich_album_mb(aid)
                except Exception:
                    pass
                done += 1
                self._emit(mb_done=done, message=f"Prioritário ({label}): MB {done}/{total_mb}")

        async def _dg_loop() -> None:
            done = 0
            for aid in dg_pending:
                if self._stop_event.is_set():
                    break
                try:
                    await self.enrich_album_dg(aid)
                except Exception:
                    pass
                done += 1
                self._emit(dg_done=done, message=f"Prioritário ({label}): Discogs {done}/{total_dg}")

        try:
            await asyncio.gather(_mb_loop(), _dg_loop())
            self._emit(
                running=False,
                phase="done" if not self._stop_event.is_set() else "paused",
                message=f"Enriquecimento prioritário ({label}) concluído!"
                if not self._stop_event.is_set()
                else "Enriquecimento prioritário pausado.",
            )
        except Exception as exc:
            self._emit(running=False, phase="error", last_error=str(exc), message=f"Erro no enriquecimento: {exc}")
