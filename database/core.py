"""Core SQLite connection management, raw API cache, and entity upsert helpers."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from config import DB_PATH
from database.schema import SCHEMA_SQL
from database.utils import classify_role, extract_year, normalize_country_code, normalize_text


class DatabaseCore:
    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._connections: set[sqlite3.Connection] = set()
        self._conn_lock = threading.Lock()
        self.init_schema()

    def _new_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        with self._conn_lock:
            self._connections.add(conn)
        return conn

    def connect(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._new_connection()
            self._local.conn = conn
            self._local.depth = 0
        return conn

    def close(self) -> None:
        with self._conn_lock:
            conns = list(self._connections)
            self._connections.clear()
        for conn in conns:
            try:
                conn.close()
            except Exception:
                pass
        if hasattr(self._local, "conn"):
            self._local.conn = None
            self._local.depth = 0

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        depth = getattr(self._local, "depth", 0)
        self._local.depth = depth + 1
        try:
            yield conn
            if depth == 0:
                conn.commit()
        except Exception:
            if depth == 0:
                conn.rollback()
            raise
        finally:
            self._local.depth = depth

    def init_schema(self) -> None:
        with self.session() as conn:
            conn.executescript(SCHEMA_SQL)
            # Safe idempotent migrations for existing databases
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(tracks)").fetchall()}
            migrations = [
                ("is_playable", "ALTER TABLE tracks ADD COLUMN is_playable INTEGER DEFAULT 1"),
                ("restriction_reason", "ALTER TABLE tracks ADD COLUMN restriction_reason TEXT"),
                ("saved_track", "ALTER TABLE tracks ADD COLUMN saved_track INTEGER DEFAULT 0"),
                ("saved_at", "ALTER TABLE tracks ADD COLUMN saved_at TEXT"),
            ]
            for col, sql in migrations:
                if col not in cols:
                    conn.execute(sql)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tracks_saved ON tracks(saved_track)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tracks_playable ON tracks(is_playable)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_album_artists_artist ON album_artists(artist_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_track_artists_artist ON track_artists(artist_id)")

    # ------------------------------------------------------------------
    # Raw API Cache
    # ------------------------------------------------------------------
    def get_raw_cache(
        self, source: str, entity_type: str, external_id: str, max_age_sec: int | None = None
    ) -> Any | None:
        with self.session() as conn:
            row = conn.execute(
                "SELECT payload_json, fetched_at FROM raw_api_cache WHERE source=? AND entity_type=? AND external_id=?",
                (source, entity_type, str(external_id)),
            ).fetchone()
            if not row:
                return None
            if max_age_sec is not None and (time.time() - row["fetched_at"]) > max_age_sec:
                return None
            return json.loads(row["payload_json"])

    def set_raw_cache(self, source: str, entity_type: str, external_id: str, payload: Any) -> None:
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO raw_api_cache (source, entity_type, external_id, payload_json, fetched_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source, entity_type, external_id) DO UPDATE SET
                    payload_json=excluded.payload_json,
                    fetched_at=excluded.fetched_at
                """,
                (source, entity_type, str(external_id), json.dumps(payload, ensure_ascii=False), int(time.time())),
            )

    # ------------------------------------------------------------------
    # Upsert helpers
    # ------------------------------------------------------------------
    def upsert_artist_spotify(
        self,
        sp_artist: dict[str, Any],
        in_library: bool = False,
        followed: bool = False,
    ) -> int:
        now = int(time.time())
        sp_id = sp_artist["id"]
        name = sp_artist.get("name") or "Unknown Artist"
        images = sp_artist.get("images") or []
        img = images[0]["url"] if images else None
        sp_url = (sp_artist.get("external_urls") or {}).get("spotify")
        norm = normalize_text(name)
        sp_genres = [g.strip() for g in (sp_artist.get("genres") or []) if isinstance(g, str) and g.strip()]
        with self.session() as conn:
            row = conn.execute("SELECT id FROM artists WHERE spotify_id=?", (sp_id,)).fetchone()
            if not row and norm:
                row = conn.execute(
                    "SELECT id FROM artists WHERE spotify_id IS NULL AND name_norm=? LIMIT 1",
                    (norm,),
                ).fetchone()
            if row:
                aid = int(row["id"])
                conn.execute(
                    """
                    UPDATE artists SET
                        spotify_id=?,
                        name=?,
                        name_norm=?,
                        image_url=COALESCE(?, image_url),
                        spotify_url=COALESCE(?, spotify_url),
                        in_library=MAX(in_library, ?),
                        followed=MAX(followed, ?),
                        updated_at=?
                    WHERE id=?
                    """,
                    (sp_id, name, norm, img, sp_url, int(in_library), int(followed), now, aid),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO artists (spotify_id, name, name_norm, image_url, spotify_url, in_library, followed, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (sp_id, name, norm, img, sp_url, int(in_library), int(followed), now),
                )
                aid = int(cur.lastrowid)
            for g in sp_genres:
                self.add_tag(conn, "artist", aid, "spotify_genre", g, 1)
            return aid

    def upsert_artist_local(
        self,
        name: str,
        mbid: str | None = None,
        discogs_id: int | None = None,
    ) -> int:
        """Creates or updates a local artist page without requiring a Spotify profile."""
        now = int(time.time())
        clean_name = name.strip() or "Unknown Artist"
        norm = normalize_text(clean_name)
        dg_val = int(discogs_id) if discogs_id else None
        with self.session() as conn:
            row = None
            if mbid:
                row = conn.execute("SELECT id FROM artists WHERE mbid=?", (mbid,)).fetchone()
            if not row and dg_val:
                row = conn.execute("SELECT id FROM artists WHERE discogs_id=?", (dg_val,)).fetchone()
            if not row and norm:
                row = conn.execute("SELECT id FROM artists WHERE name_norm=? LIMIT 1", (norm,)).fetchone()
            if row:
                conn.execute(
                    """
                    UPDATE artists SET
                        mbid=COALESCE(mbid, ?),
                        discogs_id=COALESCE(discogs_id, ?),
                        updated_at=?
                    WHERE id=?
                    """,
                    (mbid, dg_val, now, row["id"]),
                )
                return int(row["id"])
            cur = conn.execute(
                """
                INSERT INTO artists (spotify_id, mbid, discogs_id, name, name_norm, in_library, followed, updated_at)
                VALUES (NULL, ?, ?, ?, ?, 0, 0, ?)
                """,
                (mbid, dg_val, clean_name, norm, now),
            )
            return int(cur.lastrowid)

    def upsert_album_spotify(
        self,
        sp_album: dict[str, Any],
        in_library: bool = False,
        added_at: str | None = None,
    ) -> int:
        now = int(time.time())
        sp_id = sp_album["id"]
        title = sp_album.get("name") or "Untitled"
        images = sp_album.get("images") or []
        cover = images[0]["url"] if images else None
        sp_url = (sp_album.get("external_urls") or {}).get("spotify")
        upc = (sp_album.get("external_ids") or {}).get("upc") or (sp_album.get("external_ids") or {}).get("ean")
        sp_date = sp_album.get("release_date")
        sp_year = extract_year(sp_date)
        atype_raw = (sp_album.get("album_type") or "album").lower()
        primary_type = {"album": "Album", "single": "Single", "compilation": "Album"}.get(atype_raw, "Album")
        sec_types = ["Compilation"] if atype_raw == "compilation" else []
        total_tracks = sp_album.get("total_tracks") or len((sp_album.get("tracks") or {}).get("items") or [])
        tracks_items = (sp_album.get("tracks") or {}).get("items") or []
        duration_ms = sum(t.get("duration_ms") or 0 for t in tracks_items)
        copyrights = [c.get("text") for c in (sp_album.get("copyrights") or []) if c.get("text")]

        with self.session() as conn:
            row = conn.execute("SELECT id, original_release_date, original_year FROM albums WHERE spotify_id=?", (sp_id,)).fetchone()
            if row:
                album_id = int(row["id"])
                conn.execute(
                    """
                    UPDATE albums SET
                        title=?,
                        title_norm=?,
                        cover_url=COALESCE(?, cover_url),
                        spotify_url=COALESCE(?, spotify_url),
                        upc=COALESCE(?, upc),
                        spotify_release_date=COALESCE(?, spotify_release_date),
                        spotify_year=COALESCE(?, spotify_year),
                        original_release_date=COALESCE(original_release_date, ?),
                        original_year=COALESCE(original_year, ?),
                        total_tracks=CASE WHEN ? > 0 THEN ? ELSE total_tracks END,
                        duration_ms=CASE WHEN ? > 0 THEN ? ELSE duration_ms END,
                        copyrights_json=CASE WHEN ? != '[]' THEN ? ELSE copyrights_json END,
                        in_library=MAX(in_library, ?),
                        added_at=COALESCE(?, added_at),
                        updated_at=?
                    WHERE id=?
                    """,
                    (
                        title,
                        normalize_text(title),
                        cover,
                        sp_url,
                        upc,
                        sp_date,
                        sp_year,
                        sp_date,
                        sp_year,
                        total_tracks,
                        total_tracks,
                        duration_ms,
                        duration_ms,
                        json.dumps(copyrights),
                        json.dumps(copyrights),
                        int(in_library),
                        added_at,
                        now,
                        album_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO albums (
                        spotify_id, title, title_norm, cover_url, spotify_url, upc,
                        original_release_date, original_year, spotify_release_date, spotify_year,
                        primary_type, secondary_types_json, total_tracks, duration_ms,
                        copyrights_json, in_library, added_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sp_id,
                        title,
                        normalize_text(title),
                        cover,
                        sp_url,
                        upc,
                        sp_date,
                        sp_year,
                        sp_date,
                        sp_year,
                        primary_type,
                        json.dumps(sec_types),
                        total_tracks,
                        duration_ms,
                        json.dumps(copyrights),
                        int(in_library),
                        added_at,
                        now,
                    ),
                )
                album_id = int(cur.lastrowid)

        # Link album artists
        for pos, art in enumerate(sp_album.get("artists") or []):
            if not art.get("id"):
                continue
            aid = self.upsert_artist_spotify(art, in_library=in_library)
            with self.session() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO album_artists (album_id, artist_id, position) VALUES (?, ?, ?)",
                    (album_id, aid, pos),
                )

        # Upsert tracks if included
        if tracks_items:
            self.upsert_tracks_spotify(album_id, tracks_items)

        return album_id

    def upsert_tracks_spotify(
        self,
        album_id: int,
        tracks: list[dict[str, Any]],
        saved_track: bool | None = None,
        saved_at: str | None = None,
    ) -> None:
        now = int(time.time())
        total_dur = 0
        with self.session() as conn:
            for t in tracks:
                tid = t.get("id")
                if not tid:
                    continue
                title = t.get("name") or "Untitled"
                dur = int(t.get("duration_ms") or 0)
                total_dur += dur
                sp_url = (t.get("external_urls") or {}).get("spotify")
                isrc = (t.get("external_ids") or {}).get("isrc")
                is_playable = None if "is_playable" not in t else int(bool(t.get("is_playable")))
                restriction_reason = (t.get("restrictions") or {}).get("reason")
                row = conn.execute("SELECT id FROM tracks WHERE spotify_id=?", (tid,)).fetchone()
                if row:
                    track_db_id = int(row["id"])
                    conn.execute(
                        """
                        UPDATE tracks SET
                            album_id=?, disc_number=?, track_number=?, title=?, title_norm=?,
                            duration_ms=?, explicit=?, spotify_url=COALESCE(?, spotify_url),
                            isrc=COALESCE(?, isrc),
                            is_playable=COALESCE(?, is_playable),
                            restriction_reason=CASE WHEN ? IS NOT NULL THEN ? ELSE restriction_reason END,
                            saved_track=CASE WHEN ? IS NOT NULL THEN MAX(saved_track, ?) ELSE saved_track END,
                            saved_at=COALESCE(?, saved_at),
                            updated_at=?
                        WHERE id=?
                        """,
                        (
                            album_id,
                            int(t.get("disc_number") or 1),
                            int(t.get("track_number") or 1),
                            title,
                            normalize_text(title),
                            dur,
                            int(bool(t.get("explicit"))),
                            sp_url,
                            isrc,
                            is_playable,
                            is_playable,
                            restriction_reason,
                            None if saved_track is None else int(saved_track),
                            0 if saved_track is None else int(saved_track),
                            saved_at,
                            now,
                            track_db_id,
                        ),
                    )
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO tracks (
                            spotify_id, album_id, disc_number, track_number, title, title_norm,
                            duration_ms, explicit, spotify_url, isrc, is_playable, restriction_reason,
                            saved_track, saved_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tid,
                            album_id,
                            int(t.get("disc_number") or 1),
                            int(t.get("track_number") or 1),
                            title,
                            normalize_text(title),
                            dur,
                            int(bool(t.get("explicit"))),
                            sp_url,
                            isrc,
                            1 if is_playable is None else is_playable,
                            restriction_reason,
                            1 if saved_track else 0,
                            saved_at,
                            now,
                        ),
                    )
                    track_db_id = int(cur.lastrowid)

                for pos, art in enumerate(t.get("artists") or []):
                    if not art.get("id"):
                        continue
                    arow = conn.execute("SELECT id FROM artists WHERE spotify_id=?", (art["id"],)).fetchone()
                    if arow:
                        aid = int(arow["id"])
                    else:
                        acur = conn.execute(
                            """
                            INSERT INTO artists (spotify_id, name, name_norm, spotify_url, updated_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                art["id"],
                                art.get("name") or "Unknown",
                                normalize_text(art.get("name")),
                                (art.get("external_urls") or {}).get("spotify"),
                                now,
                            ),
                        )
                        aid = int(acur.lastrowid)
                    conn.execute(
                        "INSERT OR IGNORE INTO track_artists (track_id, artist_id, position) VALUES (?, ?, ?)",
                        (track_db_id, aid, pos),
                    )
            if total_dur > 0 and saved_track is None:
                conn.execute("UPDATE albums SET duration_ms=? WHERE id=?", (total_dur, album_id))

    def upsert_saved_track_spotify(self, saved_item: dict[str, Any]) -> None:
        tr = saved_item.get("track")
        if not tr or not tr.get("id") or tr.get("is_local"):
            return
        alb = tr.get("album")
        if not alb or not alb.get("id"):
            return
        album_id = self.upsert_album_spotify(alb, in_library=False)
        self.upsert_tracks_spotify(album_id, [tr], saved_track=True, saved_at=saved_item.get("added_at"))

    def upsert_person(
        self,
        conn: sqlite3.Connection,
        name: str,
        mbid: str | None = None,
        discogs_id: int | None = None,
        spotify_artist_id: str | None = None,
    ) -> int:
        norm = normalize_text(name)
        if not norm:
            norm = "unknown"
        row = conn.execute("SELECT id FROM people WHERE name_norm=?", (norm,)).fetchone()
        if row:
            conn.execute(
                """
                UPDATE people SET
                    mbid=COALESCE(mbid, ?),
                    discogs_id=COALESCE(discogs_id, ?),
                    spotify_artist_id=COALESCE(spotify_artist_id, ?)
                WHERE id=?
                """,
                (mbid, discogs_id, spotify_artist_id, row["id"]),
            )
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO people (name, name_norm, mbid, discogs_id, spotify_artist_id) VALUES (?, ?, ?, ?, ?)",
            (name.strip(), norm, mbid, discogs_id, spotify_artist_id),
        )
        return int(cur.lastrowid)

    def add_credit(
        self,
        conn: sqlite3.Connection,
        person_name: str,
        entity_type: str,
        entity_id: int | str,
        role: str,
        source: str,
        detail: str = "",
        mbid: str | None = None,
        discogs_id: int | None = None,
    ) -> None:
        if not person_name or not role:
            return
        pid = self.upsert_person(conn, person_name, mbid=mbid, discogs_id=discogs_id)
        cat = classify_role(role)
        conn.execute(
            """
            INSERT OR IGNORE INTO credits (person_id, entity_type, entity_id, role, role_category, detail, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (pid, entity_type, str(entity_id), role.strip(), cat, (detail or "").strip(), source),
        )

    def upsert_label(
        self,
        conn: sqlite3.Connection,
        name: str,
        mbid: str | None = None,
        discogs_id: int | None = None,
        country: str | None = None,
        profile: str | None = None,
    ) -> int:
        norm = normalize_text(name)
        row = conn.execute("SELECT id FROM labels WHERE name_norm=?", (norm,)).fetchone()
        if row:
            conn.execute(
                """
                UPDATE labels SET
                    mbid=COALESCE(mbid, ?),
                    discogs_id=COALESCE(discogs_id, ?),
                    country=COALESCE(country, ?),
                    profile=COALESCE(profile, ?)
                WHERE id=?
                """,
                (mbid, discogs_id, country, profile, row["id"]),
            )
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO labels (name, name_norm, mbid, discogs_id, country, profile) VALUES (?, ?, ?, ?, ?, ?)",
            (name.strip(), norm, mbid, discogs_id, country, profile),
        )
        return int(cur.lastrowid)

    def add_tag(
        self,
        conn: sqlite3.Connection,
        entity_type: str,
        entity_id: int,
        source: str,
        name: str,
        vote_count: int = 1,
    ) -> None:
        if not name or not name.strip():
            return
        norm = normalize_text(name)
        conn.execute(
            """
            INSERT INTO tags_genres (entity_type, entity_id, source, name, name_norm, vote_count)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(entity_type, entity_id, source, name_norm) DO UPDATE SET
                vote_count=MAX(vote_count, excluded.vote_count)
            """,
            (entity_type, entity_id, source, name.strip(), norm, max(1, int(vote_count or 1))),
        )

    def add_link(
        self, conn: sqlite3.Connection, entity_type: str, entity_id: int, platform: str, url: str
    ) -> None:
        if not url:
            return
        conn.execute(
            "INSERT OR IGNORE INTO external_links (entity_type, entity_id, platform, url) VALUES (?, ?, ?, ?)",
            (entity_type, entity_id, platform, url),
        )

    def set_sync_state(self, key: str, value: Any) -> None:
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO sync_state (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), int(time.time())),
            )

    def get_sync_state(self, key: str, default: Any = None) -> Any:
        with self.session() as conn:
            row = conn.execute("SELECT value FROM sync_state WHERE key=?", (key,)).fetchone()
            return json.loads(row["value"]) if row else default

    # ------------------------------------------------------------------
    # Stats & Facets
    # ------------------------------------------------------------------
    def get_stats(self) -> dict[str, Any]:
        with self.session() as conn:
            return {
                "albums_library": conn.execute("SELECT COUNT(*) FROM albums WHERE in_library=1").fetchone()[0],
                "albums_total": conn.execute("SELECT COUNT(*) FROM albums").fetchone()[0],
                "albums_enriched_mb": conn.execute("SELECT COUNT(*) FROM albums WHERE in_library=1 AND enriched_mb=1").fetchone()[0],
                "albums_enriched_dg": conn.execute("SELECT COUNT(*) FROM albums WHERE in_library=1 AND enriched_dg=1").fetchone()[0],
                "artists_followed": conn.execute("SELECT COUNT(*) FROM artists WHERE followed=1").fetchone()[0],
                "artists_library": conn.execute("SELECT COUNT(*) FROM artists WHERE in_library=1 OR followed=1").fetchone()[0],
                "artists_total": conn.execute("SELECT COUNT(*) FROM artists").fetchone()[0],
                "artists_enriched_mb": conn.execute("SELECT COUNT(*) FROM artists WHERE (in_library=1 OR followed=1) AND enriched_mb=1").fetchone()[0],
                "artists_enriched_dg": conn.execute("SELECT COUNT(*) FROM artists WHERE (in_library=1 OR followed=1) AND enriched_dg=1").fetchone()[0],
                "tracks_total": conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0],
                "tracks_saved": conn.execute("SELECT COUNT(*) FROM tracks WHERE saved_track=1").fetchone()[0],
                "tracks_unplayable": conn.execute("SELECT COUNT(*) FROM tracks WHERE is_playable=0").fetchone()[0],
                "tracks_enriched_mb": conn.execute("SELECT COUNT(*) FROM tracks WHERE enriched_mb=1").fetchone()[0],
                "playlists_total": conn.execute("SELECT COUNT(*) FROM playlists").fetchone()[0],
                "labels_total": conn.execute("SELECT COUNT(*) FROM labels").fetchone()[0],
                "people_total": conn.execute("SELECT COUNT(*) FROM people").fetchone()[0],
            }

