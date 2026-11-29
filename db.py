"""SQLite database schema, cache, upsert helpers, and smart-filter queries."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from config import DB_PATH


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    s = unicodedata.normalize("NFKD", value)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


COUNTRY_NAME_TO_ISO: dict[str, str] = {
    "brazil": "BR",
    "brasil": "BR",
    "us": "US",
    "usa": "US",
    "united states": "US",
    "uk": "GB",
    "united kingdom": "GB",
    "great britain": "GB",
    "england": "GB",
    "germany": "DE",
    "france": "FR",
    "italy": "IT",
    "spain": "ES",
    "portugal": "PT",
    "japan": "JP",
    "canada": "CA",
    "australia": "AU",
    "new zealand": "NZ",
    "argentina": "AR",
    "chile": "CL",
    "colombia": "CO",
    "peru": "PE",
    "uruguay": "UY",
    "mexico": "MX",
    "cuba": "CU",
    "jamaica": "JM",
    "netherlands": "NL",
    "belgium": "BE",
    "switzerland": "CH",
    "austria": "AT",
    "sweden": "SE",
    "norway": "NO",
    "denmark": "DK",
    "finland": "FI",
    "iceland": "IS",
    "ireland": "IE",
    "poland": "PL",
    "czech republic": "CZ",
    "hungary": "HU",
    "greece": "GR",
    "russia": "RU",
    "ussr": "RU",
    "ukraine": "UA",
    "turkey": "TR",
    "israel": "IL",
    "south africa": "ZA",
    "nigeria": "NG",
    "india": "IN",
    "south korea": "KR",
    "china": "CN",
}


def normalize_country_code(value: str | None) -> str | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    low = normalize_text(raw)
    if low in COUNTRY_NAME_TO_ISO:
        return COUNTRY_NAME_TO_ISO[low]
    if len(raw) == 2 and raw.isalpha():
        return raw.upper()
    return raw


def extract_year(date_str: str | None) -> int | None:
    if not date_str:
        return None
    m = re.match(r"(\d{4})", str(date_str).strip())
    if m:
        yr = int(m.group(1))
        if 1850 <= yr <= 2100:
            return yr
    return None


def classify_role(role: str | None) -> str:
    r = (role or "").lower()
    if any(k in r for k in ("produc", "executive")):
        return "Production"
    if any(k in r for k in ("mix", "master", "engineer", "record", "sound", "tech", "edit")):
        return "Engineering"
    if any(k in r for k in ("compos", "lyric", "written", "writer", "arrang", "author")):
        return "Composition"
    if any(k in r for k in ("art", "design", "photo", "cover", "sleeve", "illustrat", "layout")):
        return "Artwork"
    if any(k in r for k in ("studio", "recorded at", "mixed at", "mastered at", "company", "published")):
        return "Studio"
    if any(
        k in r
        for k in (
            "vocal",
            "guitar",
            "bass",
            "drum",
            "piano",
            "key",
            "synth",
            "sax",
            "trumpet",
            "violin",
            "cello",
            "percussion",
            "flute",
            "instrument",
            "perform",
            "feat",
            "choir",
            "orchestra",
            "organ",
            "horn",
            "string",
            "harp",
            "banjo",
            "harmonica",
        )
    ):
        return "Musician"
    return "Other"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS raw_api_cache (
    source TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    external_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    fetched_at INTEGER NOT NULL,
    PRIMARY KEY (source, entity_type, external_id)
);

CREATE TABLE IF NOT EXISTS artists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    spotify_id TEXT UNIQUE,
    mbid TEXT,
    discogs_id INTEGER,
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    sort_name TEXT,
    image_url TEXT,
    spotify_url TEXT,
    disambiguation TEXT,
    artist_type TEXT,
    gender TEXT,
    country TEXT,
    area TEXT,
    begin_area TEXT,
    end_area TEXT,
    begin_date TEXT,
    end_date TEXT,
    ended INTEGER DEFAULT 0,
    bio TEXT,
    mb_rating REAL,
    mb_rating_count INTEGER DEFAULT 0,
    in_library INTEGER DEFAULT 0,
    followed INTEGER DEFAULT 0,
    discography_loaded INTEGER DEFAULT 0,
    enriched_mb INTEGER DEFAULT 0,
    enriched_dg INTEGER DEFAULT 0,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS albums (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    spotify_id TEXT UNIQUE NOT NULL,
    mb_release_group_id TEXT,
    mb_release_id TEXT,
    discogs_master_id INTEGER,
    discogs_release_id INTEGER,
    title TEXT NOT NULL,
    title_norm TEXT NOT NULL,
    cover_url TEXT,
    spotify_url TEXT,
    upc TEXT,
    original_release_date TEXT,
    original_year INTEGER,
    spotify_release_date TEXT,
    spotify_year INTEGER,
    primary_type TEXT DEFAULT 'Album',
    secondary_types_json TEXT DEFAULT '[]',
    country TEXT,
    total_tracks INTEGER DEFAULT 0,
    duration_ms INTEGER DEFAULT 0,
    notes TEXT,
    copyrights_json TEXT DEFAULT '[]',
    discogs_rating REAL,
    discogs_rating_count INTEGER DEFAULT 0,
    discogs_have INTEGER DEFAULT 0,
    discogs_want INTEGER DEFAULT 0,
    mb_rating REAL,
    mb_rating_count INTEGER DEFAULT 0,
    in_library INTEGER DEFAULT 0,
    added_at TEXT,
    enriched_mb INTEGER DEFAULT 0,
    enriched_dg INTEGER DEFAULT 0,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS album_artists (
    album_id INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
    artist_id INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    position INTEGER DEFAULT 0,
    PRIMARY KEY (album_id, artist_id)
);

CREATE TABLE IF NOT EXISTS works (
    mb_work_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    language TEXT,
    disambiguation TEXT,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    spotify_id TEXT UNIQUE NOT NULL,
    album_id INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
    disc_number INTEGER DEFAULT 1,
    track_number INTEGER DEFAULT 1,
    title TEXT NOT NULL,
    title_norm TEXT NOT NULL,
    duration_ms INTEGER DEFAULT 0,
    explicit INTEGER DEFAULT 0,
    spotify_url TEXT,
    isrc TEXT,
    mb_recording_id TEXT,
    mb_work_id TEXT REFERENCES works(mb_work_id),
    mb_rating REAL,
    mb_rating_count INTEGER DEFAULT 0,
    is_playable INTEGER DEFAULT 1,
    restriction_reason TEXT,
    saved_track INTEGER DEFAULT 0,
    saved_at TEXT,
    enriched_mb INTEGER DEFAULT 0,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS track_artists (
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    artist_id INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    position INTEGER DEFAULT 0,
    PRIMARY KEY (track_id, artist_id)
);

CREATE TABLE IF NOT EXISTS work_covers_cache (
    mb_work_id TEXT NOT NULL,
    mb_recording_id TEXT NOT NULL,
    title TEXT,
    artist_name TEXT,
    spotify_track_id TEXT,
    spotify_album_id TEXT,
    spotify_album_name TEXT,
    spotify_cover_url TEXT,
    spotify_url TEXT,
    checked_at INTEGER NOT NULL,
    PRIMARY KEY (mb_work_id, mb_recording_id)
);

CREATE TABLE IF NOT EXISTS artist_relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_artist_id INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    target_artist_id INTEGER REFERENCES artists(id) ON DELETE SET NULL,
    target_name TEXT NOT NULL,
    target_mbid TEXT,
    target_discogs_id INTEGER,
    relation_type TEXT NOT NULL,
    instruments TEXT DEFAULT '',
    begin_date TEXT,
    end_date TEXT,
    active INTEGER,
    source TEXT NOT NULL,
    UNIQUE (source_artist_id, target_name, relation_type, source)
);

CREATE TABLE IF NOT EXISTS people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_norm TEXT UNIQUE NOT NULL,
    mbid TEXT,
    discogs_id INTEGER,
    spotify_artist_id TEXT
);

CREATE TABLE IF NOT EXISTS credits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_id INTEGER NOT NULL REFERENCES people(id) ON DELETE CASCADE,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    role TEXT NOT NULL,
    role_category TEXT NOT NULL,
    detail TEXT DEFAULT '',
    source TEXT NOT NULL,
    UNIQUE (person_id, entity_type, entity_id, role, detail)
);

CREATE TABLE IF NOT EXISTS labels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_norm TEXT UNIQUE NOT NULL,
    mbid TEXT,
    discogs_id INTEGER,
    country TEXT,
    profile TEXT
);

CREATE TABLE IF NOT EXISTS album_labels (
    album_id INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
    label_id INTEGER NOT NULL REFERENCES labels(id) ON DELETE CASCADE,
    catno TEXT DEFAULT '',
    source TEXT NOT NULL,
    PRIMARY KEY (album_id, label_id, catno)
);

CREATE TABLE IF NOT EXISTS tags_genres (
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    vote_count INTEGER DEFAULT 1,
    PRIMARY KEY (entity_type, entity_id, source, name_norm)
);

CREATE TABLE IF NOT EXISTS external_links (
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    url TEXT NOT NULL,
    PRIMARY KEY (entity_type, entity_id, platform, url)
);

CREATE TABLE IF NOT EXISTS sync_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS hygiene_ignored (
    category TEXT NOT NULL,
    item_key TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (category, item_key)
);

CREATE TABLE IF NOT EXISTS playlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    spotify_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    description TEXT,
    cover_url TEXT,
    owner_id TEXT,
    owner_name TEXT,
    is_owner INTEGER DEFAULT 0,
    collaborative INTEGER DEFAULT 0,
    is_public INTEGER DEFAULT 0,
    snapshot_id TEXT,
    total_items INTEGER DEFAULT 0,
    items_synced INTEGER DEFAULT 0,
    spotify_url TEXT,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS playlist_tracks (
    playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    added_at TEXT,
    added_by TEXT,
    is_playable INTEGER DEFAULT 1,
    restriction_reason TEXT,
    PRIMARY KEY (playlist_id, position)
);

CREATE INDEX IF NOT EXISTS idx_pl_tracks_track ON playlist_tracks(track_id);
CREATE INDEX IF NOT EXISTS idx_pl_tracks_pl ON playlist_tracks(playlist_id);

CREATE INDEX IF NOT EXISTS idx_artists_mbid ON artists(mbid);
CREATE INDEX IF NOT EXISTS idx_artists_discogs ON artists(discogs_id);
CREATE INDEX IF NOT EXISTS idx_artists_country ON artists(country);
CREATE INDEX IF NOT EXISTS idx_artists_lib ON artists(in_library, followed);
CREATE INDEX IF NOT EXISTS idx_albums_year ON albums(original_year, spotify_year);
CREATE INDEX IF NOT EXISTS idx_albums_lib ON albums(in_library, added_at);
CREATE INDEX IF NOT EXISTS idx_albums_mb_rg ON albums(mb_release_group_id);
CREATE INDEX IF NOT EXISTS idx_albums_dg_master ON albums(discogs_master_id);
CREATE INDEX IF NOT EXISTS idx_tracks_album ON tracks(album_id);
CREATE INDEX IF NOT EXISTS idx_tracks_isrc ON tracks(isrc);
CREATE INDEX IF NOT EXISTS idx_tracks_work ON tracks(mb_work_id);
CREATE INDEX IF NOT EXISTS idx_tags_lookup ON tags_genres(entity_type, source, name_norm);
CREATE INDEX IF NOT EXISTS idx_tags_entity ON tags_genres(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_credits_entity ON credits(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_credits_person ON credits(person_id);
CREATE INDEX IF NOT EXISTS idx_album_labels_label ON album_labels(label_id);
"""


class Database:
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
        with self.session() as conn:
            row = conn.execute("SELECT id FROM artists WHERE spotify_id=?", (sp_id,)).fetchone()
            if row:
                conn.execute(
                    """
                    UPDATE artists SET
                        name=?,
                        name_norm=?,
                        image_url=COALESCE(?, image_url),
                        spotify_url=COALESCE(?, spotify_url),
                        in_library=MAX(in_library, ?),
                        followed=MAX(followed, ?),
                        updated_at=?
                    WHERE id=?
                    """,
                    (name, normalize_text(name), img, sp_url, int(in_library), int(followed), now, row["id"]),
                )
                return int(row["id"])
            cur = conn.execute(
                """
                INSERT INTO artists (spotify_id, name, name_norm, image_url, spotify_url, in_library, followed, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sp_id, name, normalize_text(name), img, sp_url, int(in_library), int(followed), now),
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

    def get_facets(self, scope: str = "library") -> dict[str, Any]:
        alb_filter = "al.in_library = 1" if scope == "library" else "1=1"
        art_filter = "(ar.in_library = 1 OR ar.followed = 1)" if scope == "library" else "1=1"
        with self.session() as conn:
            genres = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT t.name, t.name_norm, COUNT(DISTINCT t.entity_id) AS count
                    FROM tags_genres t
                    JOIN albums al ON t.entity_type='album' AND t.entity_id=al.id
                    WHERE {alb_filter} AND t.source='discogs_genre'
                    GROUP BY t.name_norm ORDER BY count DESC LIMIT 80
                    """
                ).fetchall()
            ]
            styles = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT t.name, t.name_norm, COUNT(DISTINCT t.entity_id) AS count
                    FROM tags_genres t
                    JOIN albums al ON t.entity_type='album' AND t.entity_id=al.id
                    WHERE {alb_filter} AND t.source='discogs_style'
                    GROUP BY t.name_norm ORDER BY count DESC LIMIT 150
                    """
                ).fetchall()
            ]
            mb_tags = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT t.name, t.name_norm, COUNT(DISTINCT t.entity_id) AS count
                    FROM tags_genres t
                    JOIN albums al ON t.entity_type='album' AND t.entity_id=al.id
                    WHERE {alb_filter} AND t.source IN ('mb_genre','mb_tag')
                    GROUP BY t.name_norm ORDER BY count DESC LIMIT 120
                    """
                ).fetchall()
            ]
            countries = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT ar.country AS code, COUNT(DISTINCT ar.id) AS count
                    FROM artists ar
                    WHERE {art_filter} AND ar.country IS NOT NULL AND ar.country != ''
                    GROUP BY ar.country ORDER BY count DESC LIMIT 100
                    """
                ).fetchall()
            ]
            areas = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT ar.begin_area AS name, ar.country, COUNT(DISTINCT ar.id) AS count
                    FROM artists ar
                    WHERE {art_filter} AND ar.begin_area IS NOT NULL AND ar.begin_area != ''
                    GROUP BY ar.begin_area, ar.country ORDER BY count DESC LIMIT 100
                    """
                ).fetchall()
            ]
            labels = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT l.id, l.name, COUNT(DISTINCT al.id) AS count
                    FROM labels l
                    JOIN album_labels abl ON abl.label_id = l.id
                    JOIN albums al ON al.id = abl.album_id
                    WHERE {alb_filter}
                    GROUP BY l.id ORDER BY count DESC LIMIT 100
                    """
                ).fetchall()
            ]
            year_row = conn.execute(
                f"SELECT MIN(COALESCE(al.original_year, al.spotify_year)) AS min_year, MAX(COALESCE(al.original_year, al.spotify_year)) AS max_year FROM albums al WHERE {alb_filter}"
            ).fetchone()
            return {
                "genres": genres,
                "styles": styles,
                "mb_tags": mb_tags,
                "countries": countries,
                "areas": areas,
                "labels": labels,
                "min_year": year_row["min_year"] if year_row and year_row["min_year"] else 1950,
                "max_year": year_row["max_year"] if year_row and year_row["max_year"] else 2026,
            }

    # ------------------------------------------------------------------
    # Smart Filter Queries
    # ------------------------------------------------------------------
    def query_albums(self, params: dict[str, Any]) -> dict[str, Any]:
        where = ["1=1"]
        args: list[Any] = []

        scope = params.get("scope", "library")
        if scope == "library":
            where.append("al.in_library = 1")

        q = (params.get("q") or "").strip()
        if q:
            qn = f"%{normalize_text(q)}%"
            where.append(
                "(al.title_norm LIKE ? OR EXISTS (SELECT 1 FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=al.id AND ar.name_norm LIKE ?))"
            )
            args.extend([qn, qn])

        year_min = params.get("year_min")
        if year_min:
            where.append("COALESCE(al.original_year, al.spotify_year) >= ?")
            args.append(int(year_min))
        year_max = params.get("year_max")
        if year_max:
            where.append("COALESCE(al.original_year, al.spotify_year) <= ?")
            args.append(int(year_max))

        primary_types = params.get("primary_types") or []
        if primary_types:
            ph = ",".join("?" for _ in primary_types)
            where.append(f"al.primary_type IN ({ph})")
            args.extend(primary_types)

        exclude_sec = params.get("exclude_secondary") or []
        for sec in exclude_sec:
            where.append("al.secondary_types_json NOT LIKE ?")
            args.append(f'%"{sec}"%')

        include_sec = params.get("include_secondary") or []
        if include_sec:
            sec_clauses = []
            for sec in include_sec:
                sec_clauses.append("al.secondary_types_json LIKE ?")
                args.append(f'%"{sec}"%')
            where.append("(" + " OR ".join(sec_clauses) + ")")

        countries = params.get("countries") or []
        if countries:
            ph = ",".join("?" for _ in countries)
            where.append(
                f"EXISTS (SELECT 1 FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=al.id AND ar.country IN ({ph}))"
            )
            args.extend(countries)

        area = (params.get("area") or "").strip()
        if area:
            where.append(
                "EXISTS (SELECT 1 FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=al.id AND (ar.begin_area LIKE ? OR ar.area LIKE ?))"
            )
            args.extend([f"%{area}%", f"%{area}%"])

        artist_type = (params.get("artist_type") or "").strip()
        if artist_type:
            where.append(
                "EXISTS (SELECT 1 FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=al.id AND ar.artist_type = ?)"
            )
            args.append(artist_type)

        active_only = params.get("active_status")
        if active_only == "active":
            where.append(
                "EXISTS (SELECT 1 FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=al.id AND ar.ended = 0 AND ar.enriched_mb = 1)"
            )
        elif active_only == "ended":
            where.append(
                "EXISTS (SELECT 1 FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=al.id AND ar.ended = 1)"
            )

        label_id = params.get("label_id")
        if label_id:
            where.append("EXISTS (SELECT 1 FROM album_labels abl WHERE abl.album_id=al.id AND abl.label_id=?)")
            args.append(int(label_id))

        person_id = params.get("person_id")
        if person_id:
            where.append(
                "(EXISTS (SELECT 1 FROM credits c WHERE c.entity_type='album' AND c.entity_id=CAST(al.id AS TEXT) AND c.person_id=?) "
                "OR EXISTS (SELECT 1 FROM tracks tr JOIN credits c ON c.entity_type='track' AND c.entity_id=CAST(tr.id AS TEXT) WHERE tr.album_id=al.id AND c.person_id=?))"
            )
            args.extend([int(person_id), int(person_id)])

        # Multi-tag filtering (genres, styles, mb_tags) with AND/OR mode
        tag_mode = (params.get("tag_mode") or "OR").upper()
        for field, sources in (
            ("genres", ("discogs_genre",)),
            ("styles", ("discogs_style",)),
            ("mb_tags", ("mb_genre", "mb_tag")),
        ):
            vals = [normalize_text(v) for v in (params.get(field) or []) if v]
            if not vals:
                continue
            src_ph = ",".join("?" for _ in sources)
            if tag_mode == "AND":
                for v in vals:
                    where.append(
                        f"EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='album' AND tg.entity_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm=?)"
                    )
                    args.extend(list(sources) + [v])
            else:
                val_ph = ",".join("?" for _ in vals)
                where.append(
                    f"EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='album' AND tg.entity_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm IN ({val_ph}))"
                )
                args.extend(list(sources) + vals)

        sort_map = {
            "added_desc": "al.added_at DESC, al.id DESC",
            "year_desc": "COALESCE(al.original_year, al.spotify_year, 0) DESC, al.title_norm ASC",
            "year_asc": "COALESCE(al.original_year, al.spotify_year, 9999) ASC, al.title_norm ASC",
            "rating_desc": "COALESCE(al.discogs_rating, al.mb_rating, 0) DESC, al.discogs_rating_count DESC",
            "want_desc": "COALESCE(al.discogs_want, 0) DESC",
            "have_desc": "COALESCE(al.discogs_have, 0) DESC",
            "title_asc": "al.title_norm ASC",
        }
        order_by = sort_map.get(params.get("sort") or "added_desc", sort_map["added_desc"])
        limit = min(int(params.get("limit") or 60), 200)
        offset = max(int(params.get("offset") or 0), 0)

        where_sql = " AND ".join(where)
        with self.session() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM albums al WHERE {where_sql}", args).fetchone()[0]
            rows = conn.execute(
                f"SELECT al.* FROM albums al WHERE {where_sql} ORDER BY {order_by} LIMIT ? OFFSET ?",
                args + [limit, offset],
            ).fetchall()
            items = [self._hydrate_album_summary(conn, dict(r)) for r in rows]
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    def query_artists(self, params: dict[str, Any]) -> dict[str, Any]:
        where = ["1=1"]
        args: list[Any] = []
        scope = params.get("scope", "library")
        if scope == "followed":
            where.append("ar.followed = 1")
        elif scope == "library":
            where.append("(ar.in_library = 1 OR ar.followed = 1)")

        q = (params.get("q") or "").strip()
        if q:
            where.append("ar.name_norm LIKE ?")
            args.append(f"%{normalize_text(q)}%")

        countries = params.get("countries") or []
        if countries:
            ph = ",".join("?" for _ in countries)
            where.append(f"ar.country IN ({ph})")
            args.extend(countries)

        area = (params.get("area") or "").strip()
        if area:
            like = f"%{area}%"
            where.append("(ar.area LIKE ? OR ar.begin_area LIKE ?)")
            args.extend([like, like])

        year_min = params.get("year_min")
        if year_min not in (None, ""):
            ym = int(year_min)
            where.append(
                "(CAST(SUBSTR(ar.begin_date, 1, 4) AS INTEGER) >= ? OR "
                "(ar.begin_date IS NULL AND EXISTS (SELECT 1 FROM album_artists aa JOIN albums al ON al.id=aa.album_id "
                "WHERE aa.artist_id=ar.id AND COALESCE(al.original_year, al.spotify_year) >= ?)))"
            )
            args.extend([ym, ym])

        year_max = params.get("year_max")
        if year_max not in (None, ""):
            yx = int(year_max)
            where.append(
                "((ar.begin_date IS NOT NULL AND CAST(SUBSTR(ar.begin_date, 1, 4) AS INTEGER) BETWEEN 1850 AND ?) OR "
                "(ar.begin_date IS NULL AND EXISTS (SELECT 1 FROM album_artists aa JOIN albums al ON al.id=aa.album_id "
                "WHERE aa.artist_id=ar.id AND COALESCE(al.original_year, al.spotify_year) <= ?)))"
            )
            args.extend([yx, yx])

        artist_type = (params.get("artist_type") or "").strip()
        if artist_type:
            where.append("ar.artist_type = ?")
            args.append(artist_type)

        active_status = params.get("active_status")
        if active_status == "active":
            where.append("ar.ended = 0 AND ar.enriched_mb = 1")
        elif active_status == "ended":
            where.append("ar.ended = 1")

        label_id = params.get("label_id")
        if label_id not in (None, ""):
            where.append(
                "EXISTS (SELECT 1 FROM album_artists aa JOIN album_labels abl ON abl.album_id=aa.album_id "
                "WHERE aa.artist_id=ar.id AND abl.label_id=?)"
            )
            args.append(int(label_id))

        tag_mode = (params.get("tag_mode") or "OR").upper()
        genres = [normalize_text(v) for v in (params.get("genres") or []) if v]
        styles = [normalize_text(v) for v in (params.get("styles") or []) if v]
        mb_tags = [normalize_text(v) for v in (params.get("mb_tags") or []) if v]

        def _apply_artist_tags(vals: list[str], sources: tuple[str, ...]) -> None:
            if not vals:
                return
            sph = ",".join("?" for _ in sources)
            if tag_mode == "AND":
                for v in vals:
                    where.append(
                        f"""(
                            EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='artist' AND tg.entity_id=ar.id AND tg.source IN ({sph}) AND tg.name_norm=?)
                            OR EXISTS (SELECT 1 FROM album_artists aa JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=aa.album_id WHERE aa.artist_id=ar.id AND tg.source IN ({sph}) AND tg.name_norm=?)
                        )"""
                    )
                    args.extend([*sources, v, *sources, v])
            else:
                vph = ",".join("?" for _ in vals)
                where.append(
                    f"""(
                        EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='artist' AND tg.entity_id=ar.id AND tg.source IN ({sph}) AND tg.name_norm IN ({vph}))
                        OR EXISTS (SELECT 1 FROM album_artists aa JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=aa.album_id WHERE aa.artist_id=ar.id AND tg.source IN ({sph}) AND tg.name_norm IN ({vph}))
                    )"""
                )
                args.extend([*sources, *vals, *sources, *vals])

        _apply_artist_tags(genres, ("discogs_genre",))
        _apply_artist_tags(styles, ("discogs_style",))
        _apply_artist_tags(mb_tags, ("mb_tag", "mb_genre"))

        sort_map = {
            "name_asc": "ar.name_norm ASC",
            "albums_desc": "album_count DESC, ar.name_norm ASC",
            "begin_asc": "COALESCE(NULLIF(ar.begin_date, ''), '9999') ASC, ar.name_norm ASC",
            "begin_desc": "COALESCE(NULLIF(ar.begin_date, ''), '0000') DESC, ar.name_norm ASC",
            "rating_desc": "COALESCE(ar.mb_rating, 0) DESC, ar.mb_rating_count DESC, ar.name_norm ASC",
        }
        order_by = sort_map.get(params.get("sort") or "name_asc", sort_map["name_asc"])
        limit = min(int(params.get("limit") or 60), 200)
        offset = max(int(params.get("offset") or 0), 0)

        where_sql = " AND ".join(where)
        with self.session() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM artists ar WHERE {where_sql}", args).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT ar.*,
                    (SELECT COUNT(*) FROM album_artists aa JOIN albums al ON al.id=aa.album_id WHERE aa.artist_id=ar.id AND al.in_library=1) AS album_count
                FROM artists ar
                WHERE {where_sql}
                ORDER BY {order_by}
                LIMIT ? OFFSET ?
                """,
                args + [limit, offset],
            ).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                d["tags"] = [
                    t["name"]
                    for t in conn.execute(
                        """
                        SELECT name, MAX(vote_count) AS v FROM (
                            SELECT name, vote_count FROM tags_genres WHERE entity_type='artist' AND entity_id=?
                            UNION ALL
                            SELECT tg.name, tg.vote_count FROM album_artists aa
                            JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=aa.album_id AND tg.source='discogs_style'
                            WHERE aa.artist_id=?
                        ) GROUP BY name ORDER BY v DESC LIMIT 4
                        """,
                        (d["id"], d["id"]),
                    ).fetchall()
                ]
                items.append(d)
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    def _hydrate_album_summary(self, conn: sqlite3.Connection, al: dict[str, Any]) -> dict[str, Any]:
        al["secondary_types"] = json.loads(al.get("secondary_types_json") or "[]")
        al["artists"] = [
            dict(r)
            for r in conn.execute(
                """
                SELECT ar.id, ar.spotify_id, ar.name, ar.country, ar.image_url
                FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id
                WHERE aa.album_id=? ORDER BY aa.position ASC
                """,
                (al["id"],),
            ).fetchall()
        ]
        tags = conn.execute(
            "SELECT source, name, vote_count FROM tags_genres WHERE entity_type='album' AND entity_id=? ORDER BY vote_count DESC",
            (al["id"],),
        ).fetchall()
        al["genres"] = [t["name"] for t in tags if t["source"] == "discogs_genre"]
        al["styles"] = [t["name"] for t in tags if t["source"] == "discogs_style"]
        al["mb_tags"] = [t["name"] for t in tags if t["source"] in ("mb_genre", "mb_tag")][:6]
        return al

    # ------------------------------------------------------------------
    # Full Page Queries
    # ------------------------------------------------------------------
    def get_artist_detail(self, artist_id: int) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM artists WHERE id=?", (artist_id,)).fetchone()
            if not row:
                return None
            artist = dict(row)
            artist["tags"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT source, name, vote_count FROM tags_genres WHERE entity_type='artist' AND entity_id=? ORDER BY vote_count DESC LIMIT 25",
                    (artist_id,),
                ).fetchall()
            ]
            # Also aggregate styles from artist's albums
            artist["album_styles"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT tg.name, COUNT(DISTINCT tg.entity_id) AS count
                    FROM album_artists aa
                    JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=aa.album_id AND tg.source IN ('discogs_style','discogs_genre')
                    WHERE aa.artist_id=?
                    GROUP BY tg.name_norm ORDER BY count DESC LIMIT 15
                    """,
                    (artist_id,),
                ).fetchall()
            ]
            artist["relations"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT rel.*, t.spotify_id AS target_spotify_id, t.image_url AS target_image_url
                    FROM artist_relations rel
                    LEFT JOIN artists t ON t.id = rel.target_artist_id
                    WHERE rel.source_artist_id=?
                    ORDER BY rel.active DESC, rel.begin_date ASC, rel.target_name ASC
                    """,
                    (artist_id,),
                ).fetchall()
            ]
            artist["links"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT platform, url FROM external_links WHERE entity_type='artist' AND entity_id=? ORDER BY platform",
                    (artist_id,),
                ).fetchall()
            ]
            alb_rows = conn.execute(
                """
                SELECT al.* FROM albums al
                JOIN album_artists aa ON aa.album_id=al.id
                WHERE aa.artist_id=?
                ORDER BY COALESCE(al.original_year, al.spotify_year, 0) DESC, al.title_norm ASC
                """,
                (artist_id,),
            ).fetchall()
            artist["albums"] = [self._hydrate_album_summary(conn, dict(r)) for r in alb_rows]
            return artist

    def get_album_detail(self, album_id: int) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM albums WHERE id=?", (album_id,)).fetchone()
            if not row:
                return None
            al = self._hydrate_album_summary(conn, dict(row))
            al["copyrights"] = json.loads(al.get("copyrights_json") or "[]")
            al["labels"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT l.id, l.name, abl.catno, l.country
                    FROM album_labels abl JOIN labels l ON l.id=abl.label_id
                    WHERE abl.album_id=?
                    """,
                    (album_id,),
                ).fetchall()
            ]
            al["credits"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT p.id AS person_id, p.name, p.spotify_artist_id, c.role, c.role_category, c.detail, c.source
                    FROM credits c JOIN people p ON p.id=c.person_id
                    WHERE c.entity_type='album' AND c.entity_id=?
                    ORDER BY c.role_category, c.role, p.name
                    """,
                    (str(album_id),),
                ).fetchall()
            ]
            al["links"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT platform, url FROM external_links WHERE entity_type='album' AND entity_id=? ORDER BY platform",
                    (album_id,),
                ).fetchall()
            ]
            tr_rows = conn.execute(
                "SELECT * FROM tracks WHERE album_id=? ORDER BY disc_number ASC, track_number ASC",
                (album_id,),
            ).fetchall()
            tracks = []
            for tr in tr_rows:
                td = dict(tr)
                td["artists"] = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT ar.id, ar.spotify_id, ar.name FROM track_artists ta JOIN artists ar ON ar.id=ta.artist_id WHERE ta.track_id=? ORDER BY ta.position",
                        (td["id"],),
                    ).fetchall()
                ]
                tracks.append(td)
            al["tracks"] = tracks
            return al

    def get_track_detail(self, track_id: int) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM tracks WHERE id=?", (track_id,)).fetchone()
            if not row:
                return None
            tr = dict(row)
            al = conn.execute("SELECT id, spotify_id, title, cover_url, original_year, spotify_year FROM albums WHERE id=?", (tr["album_id"],)).fetchone()
            tr["album"] = dict(al) if al else None
            tr["artists"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT ar.id, ar.spotify_id, ar.name, ar.image_url FROM track_artists ta JOIN artists ar ON ar.id=ta.artist_id WHERE ta.track_id=? ORDER BY ta.position",
                    (track_id,),
                ).fetchall()
            ]
            tr["credits"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT p.id AS person_id, p.name, p.spotify_artist_id, c.role, c.role_category, c.detail, c.source
                    FROM credits c JOIN people p ON p.id=c.person_id
                    WHERE c.entity_type='track' AND c.entity_id=?
                    ORDER BY c.role_category, c.role, p.name
                    """,
                    (str(track_id),),
                ).fetchall()
            ]
            tr["tags"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT source, name, vote_count FROM tags_genres WHERE entity_type='track' AND entity_id=? ORDER BY vote_count DESC",
                    (track_id,),
                ).fetchall()
            ]
            tr["work"] = None
            tr["work_credits"] = []
            tr["library_covers"] = []
            tr["external_covers"] = []
            if tr.get("mb_work_id"):
                w = conn.execute("SELECT * FROM works WHERE mb_work_id=?", (tr["mb_work_id"],)).fetchone()
                if w:
                    tr["work"] = dict(w)
                    tr["work_credits"] = [
                        dict(r)
                        for r in conn.execute(
                            """
                            SELECT p.id AS person_id, p.name, c.role, c.role_category, c.detail
                            FROM credits c JOIN people p ON p.id=c.person_id
                            WHERE c.entity_type='work' AND c.entity_id=?
                            ORDER BY c.role, p.name
                            """,
                            (tr["mb_work_id"],),
                        ).fetchall()
                    ]
                # Other tracks in local DB sharing the same work
                cov_rows = conn.execute(
                    """
                    SELECT t.id, t.spotify_id, t.title, t.duration_ms, t.spotify_url,
                           al.id AS album_id, al.title AS album_title, al.cover_url, al.original_year,
                           GROUP_CONCAT(ar.name, ', ') AS artist_names
                    FROM tracks t
                    JOIN albums al ON al.id = t.album_id
                    LEFT JOIN track_artists ta ON ta.track_id = t.id
                    LEFT JOIN artists ar ON ar.id = ta.artist_id
                    WHERE t.mb_work_id = ? AND t.id != ?
                    GROUP BY t.id
                    """,
                    (tr["mb_work_id"], track_id),
                ).fetchall()
                tr["library_covers"] = [{**dict(r), "match_source": "work"} for r in cov_rows]
                ext_rows = conn.execute(
                    """
                    SELECT * FROM work_covers_cache
                    WHERE mb_work_id=? AND spotify_track_id IS NOT NULL
                    ORDER BY artist_name
                    """,
                    (tr["mb_work_id"],),
                ).fetchall()
                tr["external_covers"] = [dict(r) for r in ext_rows]

            # Fallback: same normalized title by other artists in local library
            existing_cov_ids = {c["id"] for c in tr["library_covers"]}
            existing_cov_ids.add(track_id)
            own_artist_ids = {a["id"] for a in tr.get("artists", [])}
            if tr.get("title_norm") and len(tr["title_norm"]) >= 3:
                title_rows = conn.execute(
                    """
                    SELECT t.id, t.spotify_id, t.title, t.duration_ms, t.spotify_url,
                           al.id AS album_id, al.title AS album_title, al.cover_url,
                           COALESCE(al.original_year, al.spotify_year) AS original_year,
                           GROUP_CONCAT(ar.name, ', ') AS artist_names,
                           GROUP_CONCAT(ar.id, ',') AS artist_ids_csv
                    FROM tracks t
                    JOIN albums al ON al.id = t.album_id
                    LEFT JOIN track_artists ta ON ta.track_id = t.id
                    LEFT JOIN artists ar ON ar.id = ta.artist_id
                    WHERE t.title_norm = ? AND t.id != ?
                    GROUP BY t.id
                    LIMIT 40
                    """,
                    (tr["title_norm"], track_id),
                ).fetchall()
                for r in title_rows:
                    d = dict(r)
                    if d["id"] in existing_cov_ids:
                        continue
                    row_aids = {int(x) for x in (d.pop("artist_ids_csv", None) or "").split(",") if x.isdigit()}
                    if own_artist_ids and row_aids and row_aids == own_artist_ids:
                        continue
                    d["match_source"] = "title"
                    tr["library_covers"].append(d)
                    existing_cov_ids.add(d["id"])

            # Same recording on other albums in local DB
            tr["same_recording_albums"] = []
            if tr.get("mb_recording_id") or tr.get("isrc"):
                same_rows = conn.execute(
                    """
                    SELECT DISTINCT al.id, al.title, al.cover_url, al.original_year, al.primary_type
                    FROM tracks t JOIN albums al ON al.id=t.album_id
                    WHERE t.id != ? AND (
                        (t.mb_recording_id IS NOT NULL AND t.mb_recording_id = ?) OR
                        (t.isrc IS NOT NULL AND t.isrc = ?)
                    )
                    """,
                    (track_id, tr.get("mb_recording_id") or "", tr.get("isrc") or ""),
                ).fetchall()
                tr["same_recording_albums"] = [dict(r) for r in same_rows]
            return tr

    def get_label_detail(self, label_id: int) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM labels WHERE id=?", (label_id,)).fetchone()
            if not row:
                return None
            lab = dict(row)
            alb_rows = conn.execute(
                """
                SELECT al.*,
                       GROUP_CONCAT(DISTINCT NULLIF(NULLIF(NULLIF(abl.catno, ''), 'none'), '[none]')) AS catno
                FROM album_labels abl JOIN albums al ON al.id=abl.album_id
                WHERE abl.label_id=?
                GROUP BY al.id
                ORDER BY COALESCE(al.original_year, al.spotify_year, 0) DESC, al.title_norm ASC
                """,
                (label_id,),
            ).fetchall()
            lab["albums"] = [self._hydrate_album_summary(conn, dict(r)) for r in alb_rows]
            return lab

    def get_person_detail(self, person_id: int) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM people WHERE id=?", (person_id,)).fetchone()
            if not row:
                return None
            person = dict(row)
            alb_credits = conn.execute(
                """
                SELECT al.*, GROUP_CONCAT(DISTINCT c.role) AS roles
                FROM credits c
                JOIN albums al ON c.entity_type='album' AND c.entity_id=CAST(al.id AS TEXT)
                WHERE c.person_id=?
                GROUP BY al.id
                ORDER BY COALESCE(al.original_year, al.spotify_year, 0) DESC
                """,
                (person_id,),
            ).fetchall()
            person["albums"] = [self._hydrate_album_summary(conn, dict(r)) for r in alb_credits]
            tr_credits = conn.execute(
                """
                SELECT t.id, t.title, t.duration_ms, t.spotify_url, al.id AS album_id, al.title AS album_title, al.cover_url,
                       GROUP_CONCAT(DISTINCT c.role) AS roles
                FROM credits c
                JOIN tracks t ON c.entity_type='track' AND c.entity_id=CAST(t.id AS TEXT)
                JOIN albums al ON al.id=t.album_id
                WHERE c.person_id=?
                GROUP BY t.id
                ORDER BY al.original_year DESC
                LIMIT 100
                """,
                (person_id,),
            ).fetchall()
            person["tracks"] = [dict(r) for r in tr_credits]
            return person

    def list_labels(self, q: str = "", limit: int = 100, offset: int = 0) -> dict[str, Any]:
        with self.session() as conn:
            where = "1=1"
            args: list[Any] = []
            if q:
                where = "l.name_norm LIKE ?"
                args.append(f"%{normalize_text(q)}%")
            total = conn.execute(f"SELECT COUNT(*) FROM labels l WHERE {where}", args).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT l.*, COUNT(DISTINCT abl.album_id) AS album_count
                FROM labels l
                LEFT JOIN album_labels abl ON abl.label_id=l.id
                WHERE {where}
                GROUP BY l.id
                ORDER BY album_count DESC, l.name_norm ASC
                LIMIT ? OFFSET ?
                """,
                args + [limit, offset],
            ).fetchall()
            return {"total": total, "items": [dict(r) for r in rows]}

    def list_people(self, q: str = "", role_category: str = "", limit: int = 100, offset: int = 0) -> dict[str, Any]:
        with self.session() as conn:
            where = ["1=1"]
            args: list[Any] = []
            if q:
                where.append("p.name_norm LIKE ?")
                args.append(f"%{normalize_text(q)}%")
            if role_category:
                where.append("c.role_category = ?")
                args.append(role_category)
            wsql = " AND ".join(where)
            rows = conn.execute(
                f"""
                SELECT p.*, COUNT(DISTINCT c.entity_type || ':' || c.entity_id) AS credit_count,
                       GROUP_CONCAT(DISTINCT c.role_category) AS categories
                FROM people p
                JOIN credits c ON c.person_id=p.id
                WHERE {wsql}
                GROUP BY p.id
                ORDER BY credit_count DESC, p.name_norm ASC
                LIMIT ? OFFSET ?
                """,
                args + [limit, offset],
            ).fetchall()
            total = conn.execute(
                f"SELECT COUNT(DISTINCT p.id) FROM people p JOIN credits c ON c.person_id=p.id WHERE {wsql}",
                args,
            ).fetchone()[0]
            return {"total": total, "items": [dict(r) for r in rows]}

    def search_local(self, q: str, limit: int = 12) -> dict[str, Any]:
        qn = f"%{normalize_text(q)}%"
        with self.session() as conn:
            artists = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, spotify_id, name, image_url, country, artist_type, in_library, followed FROM artists WHERE name_norm LIKE ? ORDER BY (in_library+followed) DESC, name_norm ASC LIMIT ?",
                    (qn, limit),
                ).fetchall()
            ]
            albums = [
                self._hydrate_album_summary(conn, dict(r))
                for r in conn.execute(
                    "SELECT * FROM albums WHERE title_norm LIKE ? ORDER BY in_library DESC, COALESCE(original_year, spotify_year, 0) DESC LIMIT ?",
                    (qn, limit),
                ).fetchall()
            ]
            tracks = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT t.id, t.spotify_id, t.title, t.duration_ms, al.id AS album_id, al.title AS album_title, al.cover_url
                    FROM tracks t JOIN albums al ON al.id=t.album_id
                    WHERE t.title_norm LIKE ? LIMIT ?
                    """,
                    (qn, limit),
                ).fetchall()
            ]
            labels = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, name FROM labels WHERE name_norm LIKE ? LIMIT ?",
                    (qn, 8),
                ).fetchall()
            ]
            people = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, name FROM people WHERE name_norm LIKE ? LIMIT ?",
                    (qn, 8),
                ).fetchall()
            ]
            return {
                "artists": artists,
                "albums": albums,
                "tracks": tracks,
                "labels": labels,
                "people": people,
            }

    # ------------------------------------------------------------------
    # Playlists & Smart Playlist Track Collector
    # ------------------------------------------------------------------
    def upsert_playlist_spotify(self, sp_pl: dict[str, Any], current_user_id: str | None = None) -> tuple[int, bool]:
        """Upserts playlist metadata. Returns (playlist_id, snapshot_changed)."""
        now = int(time.time())
        sp_id = sp_pl["id"]
        name = sp_pl.get("name") or "Sem nome"
        desc = sp_pl.get("description") or ""
        imgs = sp_pl.get("images") or []
        cover = imgs[0]["url"] if imgs else None
        owner = sp_pl.get("owner") or {}
        owner_id = owner.get("id")
        owner_name = owner.get("display_name") or owner_id or ""
        is_owner = 1 if (current_user_id and owner_id == current_user_id) else 0
        collab = 1 if sp_pl.get("collaborative") else 0
        is_pub = 1 if sp_pl.get("public") else 0
        snapshot_id = sp_pl.get("snapshot_id") or ""
        items_meta = sp_pl.get("items") or sp_pl.get("tracks") or {}
        total_items = int(items_meta.get("total") or 0) if isinstance(items_meta, dict) else 0
        sp_url = (sp_pl.get("external_urls") or {}).get("spotify")

        with self.session() as conn:
            row = conn.execute("SELECT id, snapshot_id, items_synced FROM playlists WHERE spotify_id=?", (sp_id,)).fetchone()
            if row:
                changed = (row["snapshot_id"] != snapshot_id) or not row["items_synced"]
                conn.execute(
                    """
                    UPDATE playlists SET
                        name=?, name_norm=?, description=?, cover_url=COALESCE(?, cover_url),
                        owner_id=?, owner_name=?, is_owner=?, collaborative=?, is_public=?,
                        snapshot_id=?, total_items=?, spotify_url=COALESCE(?, spotify_url), updated_at=?
                    WHERE id=?
                    """,
                    (
                        name, normalize_text(name), desc, cover,
                        owner_id, owner_name, is_owner, collab, is_pub,
                        snapshot_id, total_items, sp_url, now, row["id"],
                    ),
                )
                return int(row["id"]), changed
            cur = conn.execute(
                """
                INSERT INTO playlists (
                    spotify_id, name, name_norm, description, cover_url,
                    owner_id, owner_name, is_owner, collaborative, is_public,
                    snapshot_id, total_items, spotify_url, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sp_id, name, normalize_text(name), desc, cover,
                    owner_id, owner_name, is_owner, collab, is_pub,
                    snapshot_id, total_items, sp_url, now,
                ),
            )
            return int(cur.lastrowid), True

    def replace_playlist_tracks(self, playlist_id: int, raw_items: list[dict[str, Any]]) -> int:
        """Replaces playlist_tracks cleanly without marking albums/tracks as saved in library."""
        entries: list[tuple[int, int, str | None, str | None, int, str | None]] = []
        pos = 0
        for entry in raw_items:
            tr = entry.get("item") or entry.get("track")
            if not tr or not tr.get("id") or tr.get("is_local") or tr.get("type") == "episode":
                continue
            alb = tr.get("album")
            if not alb or not alb.get("id"):
                continue
            album_id = self.upsert_album_spotify(alb, in_library=False)
            self.upsert_tracks_spotify(album_id, [tr], saved_track=None)
            with self.session() as conn:
                trow = conn.execute("SELECT id FROM tracks WHERE spotify_id=?", (tr["id"],)).fetchone()
            if not trow:
                continue
            pos += 1
            is_playable = 1 if tr.get("is_playable", True) else 0
            reason = (tr.get("restrictions") or {}).get("reason")
            added_by = (entry.get("added_by") or {}).get("id")
            entries.append((pos, int(trow["id"]), entry.get("added_at"), added_by, is_playable, reason))

        with self.session() as conn:
            conn.execute("DELETE FROM playlist_tracks WHERE playlist_id=?", (playlist_id,))
            conn.executemany(
                """
                INSERT INTO playlist_tracks (playlist_id, position, track_id, added_at, added_by, is_playable, restriction_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [(playlist_id, p, tid, aat, aby, play, rsn) for (p, tid, aat, aby, play, rsn) in entries],
            )
            conn.execute(
                "UPDATE playlists SET total_items=?, items_synced=1, updated_at=? WHERE id=?",
                (len(entries), int(time.time()), playlist_id),
            )
        return len(entries)

    def list_playlists(self) -> list[dict[str, Any]]:
        with self.session() as conn:
            rows = conn.execute(
                """
                SELECT pl.*,
                       (SELECT COUNT(*) FROM playlist_tracks pt WHERE pt.playlist_id=pl.id AND pt.is_playable=0) AS unplayable_count,
                       (SELECT COUNT(*) - COUNT(DISTINCT pt.track_id) FROM playlist_tracks pt WHERE pt.playlist_id=pl.id) AS duplicate_count
                FROM playlists pl
                ORDER BY pl.is_owner DESC, pl.collaborative DESC, pl.name_norm ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_playlist_detail(self, playlist_id: int) -> dict[str, Any] | None:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM playlists WHERE id=?", (playlist_id,)).fetchone()
            if not row:
                return None
            pl = dict(row)
            tr_rows = conn.execute(
                """
                SELECT pt.position, pt.added_at, pt.is_playable, pt.restriction_reason,
                       t.id, t.spotify_id, t.title, t.duration_ms, t.explicit, t.spotify_url, t.saved_track,
                       al.id AS album_id, al.title AS album_title, al.cover_url,
                       al.in_library AS album_in_library,
                       COALESCE(al.original_year, al.spotify_year) AS year,
                       GROUP_CONCAT(ar.name, ', ') AS artist_names,
                       MIN(ar.id) AS primary_artist_id
                FROM playlist_tracks pt
                JOIN tracks t ON t.id = pt.track_id
                JOIN albums al ON al.id = t.album_id
                LEFT JOIN track_artists ta ON ta.track_id = t.id
                LEFT JOIN artists ar ON ar.id = ta.artist_id
                WHERE pt.playlist_id = ?
                GROUP BY pt.position
                ORDER BY pt.position ASC
                """,
                (playlist_id,),
            ).fetchall()
            tracks = [dict(r) for r in tr_rows]
            self._attach_track_filter_meta(conn, tracks)
            pl["tracks"] = tracks
            pl["duration_ms"] = sum(t.get("duration_ms") or 0 for t in tracks)
            pl["saved_album_tracks"] = sum(1 for t in tracks if t.get("album_in_library"))
            pl["orphan_tracks"] = len(tracks) - pl["saved_album_tracks"]

            # Raio-X Inteligente (styles, decades, countries, labels)
            styles = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT tg.name, COUNT(DISTINCT pt.position) AS count
                    FROM playlist_tracks pt
                    JOIN tracks t ON t.id = pt.track_id
                    JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=t.album_id AND tg.source IN ('discogs_style','discogs_genre')
                    WHERE pt.playlist_id=?
                    GROUP BY tg.name_norm ORDER BY count DESC LIMIT 10
                    """,
                    (playlist_id,),
                ).fetchall()
            ]
            decades = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT (COALESCE(al.original_year, al.spotify_year) / 10) * 10 AS decade, COUNT(*) AS count
                    FROM playlist_tracks pt
                    JOIN tracks t ON t.id = pt.track_id
                    JOIN albums al ON al.id = t.album_id
                    WHERE pt.playlist_id=? AND COALESCE(al.original_year, al.spotify_year) IS NOT NULL
                    GROUP BY decade ORDER BY decade ASC
                    """,
                    (playlist_id,),
                ).fetchall()
            ]
            countries = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ar.country AS code, COUNT(DISTINCT pt.position) AS count
                    FROM playlist_tracks pt
                    JOIN track_artists ta ON ta.track_id = pt.track_id
                    JOIN artists ar ON ar.id = ta.artist_id
                    WHERE pt.playlist_id=? AND ar.country IS NOT NULL AND ar.country != ''
                    GROUP BY ar.country ORDER BY count DESC LIMIT 8
                    """,
                    (playlist_id,),
                ).fetchall()
            ]
            labels = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT l.id, l.name, COUNT(DISTINCT pt.position) AS count
                    FROM playlist_tracks pt
                    JOIN tracks t ON t.id = pt.track_id
                    JOIN album_labels abl ON abl.album_id = t.album_id
                    JOIN labels l ON l.id = abl.label_id
                    WHERE pt.playlist_id=?
                    GROUP BY l.id ORDER BY count DESC LIMIT 8
                    """,
                    (playlist_id,),
                ).fetchall()
            ]
            pl["xray"] = {"styles": styles, "decades": decades, "countries": countries, "labels": labels}
            return pl

    def get_saved_tracks_summary(self) -> dict[str, Any]:
        with self.session() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN is_playable = 0 THEN 1 ELSE 0 END) AS unplayable_count,
                       SUM(COALESCE(duration_ms, 0)) AS duration_ms
                FROM tracks
                WHERE saved_track = 1
                """
            ).fetchone()
            cover_row = conn.execute(
                """
                SELECT al.cover_url
                FROM tracks t
                JOIN albums al ON al.id = t.album_id
                WHERE t.saved_track = 1 AND al.cover_url IS NOT NULL AND al.cover_url != ''
                ORDER BY t.saved_at DESC, t.id DESC
                LIMIT 1
                """
            ).fetchone()
        return {
            "total_items": int((row["total"] if row else 0) or 0),
            "unplayable_count": int((row["unplayable_count"] if row else 0) or 0),
            "duration_ms": int((row["duration_ms"] if row else 0) or 0),
            "cover_url": cover_row["cover_url"] if cover_row else None,
            "last_synced": self.get_sync_state("last_saved_tracks_sync"),
        }

    def get_saved_tracks_detail(
        self,
        q: str = "",
        only_unplayable: bool = False,
        sort: str = "saved_desc",
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit or 1000), 5000))
        offset = max(0, int(offset or 0))

        order_map = {
            "saved_desc": "t.saved_at DESC, t.id DESC",
            "saved_asc": "t.saved_at ASC, t.id ASC",
            "title_asc": "t.title_norm ASC, t.id ASC",
            "year_desc": "COALESCE(al.original_year, al.spotify_year, 0) DESC, t.title_norm ASC",
            "year_asc": "COALESCE(al.original_year, al.spotify_year, 9999) ASC, t.title_norm ASC",
            "artist_asc": "artist_names ASC, t.title_norm ASC",
        }
        order_sql = order_map.get(sort, order_map["saved_desc"])

        where = ["t.saved_track = 1"]
        args: list[Any] = []
        if only_unplayable:
            where.append("t.is_playable = 0")
        if q.strip():
            qn = f"%{normalize_text(q)}%"
            where.append(
                "(t.title_norm LIKE ? OR al.title_norm LIKE ? OR EXISTS ("
                "SELECT 1 FROM track_artists ta2 JOIN artists ar2 ON ar2.id = ta2.artist_id "
                "WHERE ta2.track_id = t.id AND ar2.name_norm LIKE ?))"
            )
            args.extend([qn, qn, qn])
        wsql = " AND ".join(where)

        with self.session() as conn:
            summary_row = conn.execute(
                """
                SELECT COUNT(*) AS total_all,
                       SUM(CASE WHEN is_playable = 0 THEN 1 ELSE 0 END) AS unplayable_count,
                       SUM(COALESCE(duration_ms, 0)) AS duration_ms
                FROM tracks
                WHERE saved_track = 1
                """
            ).fetchone()

            filtered_total = conn.execute(
                f"SELECT COUNT(*) FROM tracks t JOIN albums al ON al.id = t.album_id WHERE {wsql}",
                args,
            ).fetchone()[0]

            tr_rows = conn.execute(
                f"""
                SELECT t.id, t.spotify_id, t.title, t.duration_ms, t.explicit,
                       t.spotify_url, t.saved_track, t.saved_at, t.is_playable, t.restriction_reason,
                       al.id AS album_id, al.title AS album_title, al.cover_url,
                       al.in_library AS album_in_library,
                       COALESCE(al.original_year, al.spotify_year) AS year,
                       COALESCE((
                           SELECT GROUP_CONCAT(ar.name, ', ')
                           FROM track_artists ta
                           JOIN artists ar ON ar.id = ta.artist_id
                           WHERE ta.track_id = t.id
                       ), '') AS artist_names
                FROM tracks t
                JOIN albums al ON al.id = t.album_id
                WHERE {wsql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                args + [limit, offset],
            ).fetchall()
            tracks = [dict(r) for r in tr_rows]
            self._attach_track_filter_meta(conn, tracks)

            styles = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT tg.name, COUNT(DISTINCT t.id) AS count
                    FROM tracks t
                    JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=t.album_id
                         AND tg.source IN ('discogs_style','discogs_genre')
                    WHERE t.saved_track = 1
                    GROUP BY tg.name_norm ORDER BY count DESC LIMIT 10
                    """
                ).fetchall()
            ]
            decades = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT (COALESCE(al.original_year, al.spotify_year) / 10) * 10 AS decade, COUNT(*) AS count
                    FROM tracks t
                    JOIN albums al ON al.id = t.album_id
                    WHERE t.saved_track = 1 AND COALESCE(al.original_year, al.spotify_year) IS NOT NULL
                    GROUP BY decade ORDER BY decade ASC
                    """
                ).fetchall()
            ]
            countries = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ar.country AS code, COUNT(DISTINCT t.id) AS count
                    FROM tracks t
                    JOIN track_artists ta ON ta.track_id = t.id
                    JOIN artists ar ON ar.id = ta.artist_id
                    WHERE t.saved_track = 1 AND ar.country IS NOT NULL AND ar.country != ''
                    GROUP BY ar.country ORDER BY count DESC LIMIT 8
                    """
                ).fetchall()
            ]
            labels = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT l.id, l.name, COUNT(DISTINCT t.id) AS count
                    FROM tracks t
                    JOIN album_labels abl ON abl.album_id = t.album_id
                    JOIN labels l ON l.id = abl.label_id
                    WHERE t.saved_track = 1
                    GROUP BY l.id ORDER BY count DESC LIMIT 8
                    """
                ).fetchall()
            ]

        return {
            "total": int(filtered_total or 0),
            "total_all": int((summary_row["total_all"] if summary_row else 0) or 0),
            "unplayable_count": int((summary_row["unplayable_count"] if summary_row else 0) or 0),
            "duration_ms": int((summary_row["duration_ms"] if summary_row else 0) or 0),
            "last_synced": self.get_sync_state("last_saved_tracks_sync"),
            "limit": limit,
            "offset": offset,
            "saved_album_tracks": sum(1 for t in tracks if t.get("album_in_library")),
            "orphan_tracks": sum(1 for t in tracks if not t.get("album_in_library")),
            "tracks": tracks,
            "xray": {"styles": styles, "decades": decades, "countries": countries, "labels": labels},
        }

    def collect_tracks_for_smart_playlist(
        self,
        source_type: str,
        filters: dict[str, Any] | None = None,
        entity_id: int | None = None,
        strategy: str = "all",
        per_album: int = 2,
        shuffle: bool = False,
        max_tracks: int = 100,
        track_spotify_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        import random

        if source_type == "explicit_tracks" and track_spotify_ids:
            clean_ids = [str(x).strip() for x in track_spotify_ids if str(x).strip()]
            seen: set[str] = set()
            deduped = [x for x in clean_ids if not (x in seen or seen.add(x))]
            rows: list[dict[str, Any]] = []
            with self.session() as conn:
                for sid in deduped:
                    r = conn.execute(
                        "SELECT id, spotify_id, title, duration_ms, saved_track FROM tracks WHERE spotify_id=?",
                        (sid,),
                    ).fetchone()
                    if r:
                        rows.append(dict(r))
                    else:
                        rows.append({"id": None, "spotify_id": sid, "title": sid, "duration_ms": 0, "saved_track": 0})
            if shuffle:
                random.shuffle(rows)
            if max_tracks and max_tracks > 0:
                rows = rows[: int(max_tracks)]
            return rows

        if source_type == "saved_tracks":
            with self.session() as conn:
                rows = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT id, spotify_id, title, duration_ms, saved_track
                        FROM tracks
                        WHERE saved_track = 1 AND is_playable = 1
                        ORDER BY saved_at DESC, id DESC
                        """
                    ).fetchall()
                ]
            if shuffle:
                random.shuffle(rows)
            if max_tracks and max_tracks > 0:
                rows = rows[: int(max_tracks)]
            return rows

        album_ids: list[int] = []
        if source_type == "filters":
            f = dict(filters or {})
            f["limit"] = 500
            f["offset"] = 0
            res = self.query_albums(f)
            album_ids = [a["id"] for a in res["items"]]
        elif source_type == "label" and entity_id:
            lab = self.get_label_detail(int(entity_id))
            album_ids = [a["id"] for a in (lab or {}).get("albums", [])]
        elif source_type == "person" and entity_id:
            per = self.get_person_detail(int(entity_id))
            album_ids = [a["id"] for a in (per or {}).get("albums", [])]
        elif source_type == "artist" and entity_id:
            ar = self.get_artist_detail(int(entity_id))
            album_ids = [a["id"] for a in (ar or {}).get("albums", [])]

        if not album_ids:
            return []

        collected: list[dict[str, Any]] = []
        seen_sp: set[str] = set()
        with self.session() as conn:
            for aid in album_ids:
                sql = "SELECT id, spotify_id, title, duration_ms, saved_track FROM tracks WHERE album_id=? AND is_playable=1"
                if strategy == "saved_only":
                    sql += " AND saved_track=1"
                sql += " ORDER BY disc_number ASC, track_number ASC"
                rows = [dict(r) for r in conn.execute(sql, (aid,)).fetchall()]
                if strategy == "sample_per_album" and len(rows) > per_album:
                    rows = random.sample(rows, per_album) if shuffle else rows[:per_album]
                for r in rows:
                    if r["spotify_id"] not in seen_sp:
                        seen_sp.add(r["spotify_id"])
                        collected.append(r)

        if shuffle:
            random.shuffle(collected)
        if max_tracks and max_tracks > 0:
            collected = collected[: int(max_tracks)]
        return collected

    # ------------------------------------------------------------------
    # Track Filter Meta, Playlist Comparison, Similar Artists & Insights
    # ------------------------------------------------------------------
    def _attach_track_filter_meta(self, conn: sqlite3.Connection, tracks: list[dict[str, Any]]) -> None:
        """Attaches styles, countries, label_ids, and decade to tracks for instant Raio-X filtering."""
        if not tracks:
            return
        album_ids = sorted({int(t["album_id"]) for t in tracks if t.get("album_id")})
        track_ids = sorted({int(t["id"]) for t in tracks if t.get("id")})

        styles_by_alb: dict[int, list[str]] = {}
        labels_by_alb: dict[int, list[int]] = {}
        countries_by_tr: dict[int, list[str]] = {}

        if album_ids:
            ph = ",".join("?" for _ in album_ids)
            for r in conn.execute(
                f"SELECT entity_id, name FROM tags_genres "
                f"WHERE entity_type='album' AND source IN ('discogs_style','discogs_genre') AND entity_id IN ({ph})",
                album_ids,
            ).fetchall():
                styles_by_alb.setdefault(int(r["entity_id"]), []).append(r["name"])
            for r in conn.execute(
                f"SELECT album_id, label_id FROM album_labels WHERE album_id IN ({ph})",
                album_ids,
            ).fetchall():
                labels_by_alb.setdefault(int(r["album_id"]), []).append(int(r["label_id"]))

        if track_ids:
            ph = ",".join("?" for _ in track_ids)
            for r in conn.execute(
                f"SELECT ta.track_id, ar.country FROM track_artists ta "
                f"JOIN artists ar ON ar.id = ta.artist_id "
                f"WHERE ta.track_id IN ({ph}) AND ar.country IS NOT NULL AND ar.country != ''",
                track_ids,
            ).fetchall():
                lst = countries_by_tr.setdefault(int(r["track_id"]), [])
                if r["country"] not in lst:
                    lst.append(r["country"])

        for t in tracks:
            aid = int(t["album_id"]) if t.get("album_id") else 0
            tid = int(t["id"]) if t.get("id") else 0
            yr = t.get("year")
            t["decade"] = (int(yr) // 10) * 10 if yr else None
            t["styles"] = styles_by_alb.get(aid, [])
            t["label_ids"] = labels_by_alb.get(aid, [])
            t["countries"] = countries_by_tr.get(tid, [])

    def _load_track_collection(self, ref: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        if ref == "saved":
            detail = self.get_saved_tracks_detail(limit=5000, offset=0)
            meta = {"ref": "saved", "name": "Músicas Salvas", "total": detail["total_all"]}
            return meta, detail["tracks"]
        try:
            pid = int(ref)
        except ValueError:
            return None, []
        detail = self.get_playlist_detail(pid)
        if not detail:
            return None, []
        meta = {"ref": str(pid), "id": pid, "name": detail["name"], "total": len(detail["tracks"])}
        return meta, detail["tracks"]

    def compare_playlists(self, left_ref: str, right_ref: str) -> dict[str, Any] | None:
        left_meta, left_tracks = self._load_track_collection(left_ref)
        right_meta, right_tracks = self._load_track_collection(right_ref)
        if not left_meta or not right_meta:
            return None

        def _key(t: dict[str, Any]) -> str:
            return str(t.get("spotify_id") or t.get("id"))

        left_map: dict[str, dict[str, Any]] = {}
        for t in left_tracks:
            left_map.setdefault(_key(t), t)
        right_map: dict[str, dict[str, Any]] = {}
        for t in right_tracks:
            right_map.setdefault(_key(t), t)

        common_keys = [k for k in left_map if k in right_map]
        only_left_keys = [k for k in left_map if k not in right_map]
        only_right_keys = [k for k in right_map if k not in left_map]

        return {
            "left": left_meta,
            "right": right_meta,
            "common": [left_map[k] for k in common_keys],
            "only_left": [left_map[k] for k in only_left_keys],
            "only_right": [right_map[k] for k in only_right_keys],
        }

    def get_similar_artists(self, artist_id: int, limit: int = 12) -> list[dict[str, Any]]:
        """Finds similar artists inside the local library using Discogs styles, MB tags, labels, credits, and relations."""
        scores: dict[int, float] = {}
        reasons: dict[int, list[str]] = {}

        def _add(aid: int, pts: float, reason: str) -> None:
            if aid == artist_id:
                return
            scores[aid] = scores.get(aid, 0.0) + pts
            lst = reasons.setdefault(aid, [])
            if reason not in lst and len(lst) < 5:
                lst.append(reason)

        with self.session() as conn:
            # 1. Direct artist relations
            for r in conn.execute(
                """
                SELECT target_artist_id AS other_id, relation_type
                FROM artist_relations WHERE source_artist_id=? AND target_artist_id IS NOT NULL
                UNION
                SELECT source_artist_id AS other_id, relation_type
                FROM artist_relations WHERE target_artist_id=?
                """,
                (artist_id, artist_id),
            ).fetchall():
                _add(int(r["other_id"]), 8.0, f"Relação: {r['relation_type']}")

            # 2. Shared styles / genres on albums
            for r in conn.execute(
                """
                WITH my_tags AS (
                    SELECT DISTINCT tg.source, tg.name_norm, tg.name
                    FROM album_artists aa
                    JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=aa.album_id
                    WHERE aa.artist_id = ? AND tg.source IN ('discogs_style', 'discogs_genre', 'mb_tag', 'mb_genre')
                )
                SELECT aa2.artist_id, mt.source, mt.name, COUNT(DISTINCT aa2.album_id) AS cnt
                FROM my_tags mt
                JOIN tags_genres tg2 ON tg2.entity_type='album' AND tg2.source=mt.source AND tg2.name_norm=mt.name_norm
                JOIN album_artists aa2 ON aa2.album_id=tg2.entity_id
                WHERE aa2.artist_id != ?
                GROUP BY aa2.artist_id, mt.source, mt.name_norm
                """,
                (artist_id, artist_id),
            ).fetchall():
                w = 3.0 if r["source"] == "discogs_style" else (2.0 if r["source"] in ("mb_tag", "mb_genre") else 1.0)
                _add(int(r["artist_id"]), w, r["name"])

            # 3. Shared MusicBrainz artist tags
            for r in conn.execute(
                """
                SELECT tg2.entity_id AS other_id, tg1.name
                FROM tags_genres tg1
                JOIN tags_genres tg2 ON tg2.entity_type='artist' AND tg2.source=tg1.source AND tg2.name_norm=tg1.name_norm
                WHERE tg1.entity_type='artist' AND tg1.entity_id=? AND tg2.entity_id != ?
                """,
                (artist_id, artist_id),
            ).fetchall():
                _add(int(r["other_id"]), 2.5, r["name"])

            # 4. Shared record labels
            for r in conn.execute(
                """
                WITH my_labels AS (
                    SELECT DISTINCT abl.label_id, l.name
                    FROM album_artists aa
                    JOIN album_labels abl ON abl.album_id=aa.album_id
                    JOIN labels l ON l.id=abl.label_id
                    WHERE aa.artist_id=?
                )
                SELECT aa2.artist_id, ml.name
                FROM my_labels ml
                JOIN album_labels abl2 ON abl2.label_id=ml.label_id
                JOIN album_artists aa2 ON aa2.album_id=abl2.album_id
                WHERE aa2.artist_id != ?
                GROUP BY aa2.artist_id, ml.label_id
                """,
                (artist_id, artist_id),
            ).fetchall():
                _add(int(r["artist_id"]), 3.0, f"Selo: {r['name']}")

            # 5. Shared credited people (producers, musicians, engineers)
            for r in conn.execute(
                """
                WITH my_people AS (
                    SELECT DISTINCT c.person_id, p.name
                    FROM album_artists aa
                    JOIN credits c ON c.entity_type='album' AND c.entity_id=CAST(aa.album_id AS TEXT)
                    JOIN people p ON p.id=c.person_id
                    WHERE aa.artist_id=?
                )
                SELECT aa2.artist_id, mp.name
                FROM my_people mp
                JOIN credits c2 ON c2.entity_type='album' AND c2.person_id=mp.person_id
                JOIN album_artists aa2 ON CAST(aa2.album_id AS TEXT)=c2.entity_id
                WHERE aa2.artist_id != ?
                GROUP BY aa2.artist_id, mp.person_id
                """,
                (artist_id, artist_id),
            ).fetchall():
                _add(int(r["artist_id"]), 4.0, f"Crédito: {r['name']}")

            if not scores:
                return []

            top_ids = sorted(scores.keys(), key=lambda aid: -scores[aid])[:limit]
            ph = ",".join("?" for _ in top_ids)
            art_rows = {
                int(r["id"]): dict(r)
                for r in conn.execute(
                    f"SELECT id, spotify_id, name, image_url, country, followed, in_library FROM artists WHERE id IN ({ph})",
                    top_ids,
                ).fetchall()
            }

        out = []
        for aid in top_ids:
            if aid in art_rows:
                item = art_rows[aid]
                item["score"] = round(scores[aid], 1)
                item["reasons"] = reasons.get(aid, [])[:3]
                out.append(item)
        return out

    def set_manual_match(
        self,
        entity_type: str,
        entity_id: int,
        mbid: str | None = None,
        discogs_id: int | None = None,
        discogs_kind: str = "master",
    ) -> bool:
        """Overrides MB/Discogs IDs manually and resets enrichment flags so next enrich uses them."""
        now = int(time.time())
        with self.session() as conn:
            if entity_type == "artist":
                row = conn.execute("SELECT id FROM artists WHERE id=?", (entity_id,)).fetchone()
                if not row:
                    return False
                if mbid is not None:
                    val = mbid.strip() or None
                    conn.execute("UPDATE artists SET mbid=?, enriched_mb=0, updated_at=? WHERE id=?", (val, now, entity_id))
                if discogs_id is not None:
                    val_dg = int(discogs_id) if discogs_id else None
                    conn.execute("UPDATE artists SET discogs_id=?, enriched_dg=0, updated_at=? WHERE id=?", (val_dg, now, entity_id))
                return True
            if entity_type == "album":
                row = conn.execute("SELECT id FROM albums WHERE id=?", (entity_id,)).fetchone()
                if not row:
                    return False
                if mbid is not None:
                    val = mbid.strip() or None
                    conn.execute(
                        "UPDATE albums SET mb_release_group_id=?, mb_release_id=NULL, enriched_mb=0, updated_at=? WHERE id=?",
                        (val, now, entity_id),
                    )
                if discogs_id is not None:
                    val_dg = int(discogs_id) if discogs_id else None
                    if discogs_kind == "release":
                        conn.execute(
                            "UPDATE albums SET discogs_release_id=?, discogs_master_id=NULL, enriched_dg=0, updated_at=? WHERE id=?",
                            (val_dg, now, entity_id),
                        )
                    else:
                        conn.execute(
                            "UPDATE albums SET discogs_master_id=?, discogs_release_id=NULL, enriched_dg=0, updated_at=? WHERE id=?",
                            (val_dg, now, entity_id),
                        )
                return True
        return False

    def get_album_ids_for_scope(self, scope_type: str, entity_id: int | None = None) -> list[int]:
        with self.session() as conn:
            if scope_type == "saved_tracks":
                rows = conn.execute(
                    "SELECT DISTINCT album_id FROM tracks WHERE saved_track=1 AND album_id IS NOT NULL"
                ).fetchall()
                return [int(r["album_id"]) for r in rows]
            if scope_type == "playlist" and entity_id:
                rows = conn.execute(
                    """
                    SELECT DISTINCT t.album_id
                    FROM playlist_tracks pt
                    JOIN tracks t ON t.id = pt.track_id
                    WHERE pt.playlist_id = ? AND t.album_id IS NOT NULL
                    """,
                    (int(entity_id),),
                ).fetchall()
                return [int(r["album_id"]) for r in rows]
        return []

    def get_library_insights(self) -> dict[str, Any]:
        """Aggregates geographic distribution, Original vs Spotify timeline, and top profiles."""
        with self.session() as conn:
            countries = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ar.country AS code,
                           COUNT(DISTINCT ar.id) AS artist_count,
                           COUNT(DISTINCT CASE WHEN al.in_library=1 THEN al.id END) AS album_count
                    FROM artists ar
                    LEFT JOIN album_artists aa ON aa.artist_id = ar.id
                    LEFT JOIN albums al ON al.id = aa.album_id
                    WHERE (ar.in_library=1 OR ar.followed=1) AND ar.country IS NOT NULL AND ar.country != ''
                    GROUP BY ar.country
                    ORDER BY album_count DESC, artist_count DESC
                    """
                ).fetchall()
            ]
            cities = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT COALESCE(NULLIF(ar.begin_area,''), ar.area) AS city,
                           ar.country AS code,
                           COUNT(DISTINCT ar.id) AS artist_count
                    FROM artists ar
                    WHERE (ar.in_library=1 OR ar.followed=1)
                      AND COALESCE(NULLIF(ar.begin_area,''), ar.area) IS NOT NULL
                      AND COALESCE(NULLIF(ar.begin_area,''), ar.area) != ''
                    GROUP BY city, ar.country
                    ORDER BY artist_count DESC
                    LIMIT 20
                    """
                ).fetchall()
            ]
            orig_decades = {
                int(r["decade"]): int(r["cnt"])
                for r in conn.execute(
                    """
                    SELECT (COALESCE(original_year, spotify_year) / 10) * 10 AS decade, COUNT(*) AS cnt
                    FROM albums
                    WHERE in_library=1 AND COALESCE(original_year, spotify_year) IS NOT NULL
                    GROUP BY decade
                    """
                ).fetchall()
            }
            sp_decades = {
                int(r["decade"]): int(r["cnt"])
                for r in conn.execute(
                    """
                    SELECT (spotify_year / 10) * 10 AS decade, COUNT(*) AS cnt
                    FROM albums
                    WHERE in_library=1 AND spotify_year IS NOT NULL
                    GROUP BY decade
                    """
                ).fetchall()
            }
            all_decs = sorted(set(orig_decades.keys()) | set(sp_decades.keys()))
            timeline = [
                {"decade": d, "original_count": orig_decades.get(d, 0), "spotify_count": sp_decades.get(d, 0)}
                for d in all_decs
            ]
            remaster_shift = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM albums
                WHERE in_library=1 AND original_year IS NOT NULL AND spotify_year IS NOT NULL
                  AND (spotify_year - original_year) >= 2
                """
            ).fetchone()["cnt"]

            top_styles = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT tg.name, COUNT(DISTINCT tg.entity_id) AS count
                    FROM tags_genres tg
                    JOIN albums al ON al.id = tg.entity_id
                    WHERE tg.entity_type='album' AND tg.source='discogs_style' AND al.in_library=1
                    GROUP BY tg.name_norm ORDER BY count DESC LIMIT 15
                    """
                ).fetchall()
            ]
            top_labels = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT l.id, l.name, COUNT(DISTINCT abl.album_id) AS count
                    FROM album_labels abl
                    JOIN labels l ON l.id = abl.label_id
                    JOIN albums al ON al.id = abl.album_id
                    WHERE al.in_library=1
                    GROUP BY l.id ORDER BY count DESC LIMIT 12
                    """
                ).fetchall()
            ]
            top_people = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT p.id, p.name, c.role_category, COUNT(DISTINCT c.entity_id) AS count
                    FROM credits c
                    JOIN people p ON p.id = c.person_id
                    WHERE c.entity_type='album' AND c.role_category IN ('Production', 'Engineering', 'Composition')
                    GROUP BY p.id ORDER BY count DESC LIMIT 12
                    """
                ).fetchall()
            ]

        return {
            "countries": countries,
            "cities": cities,
            "timeline": timeline,
            "remaster_shift_count": int(remaster_shift or 0),
            "top_styles": top_styles,
            "top_labels": top_labels,
            "top_people": top_people,
        }

    def _build_artist_graph(self, conn: sqlite3.Connection, include_labels: bool = False) -> dict[int, list[tuple[int, str, str]]]:
        """Builds adjacency list: artist_id -> list of (neighbor_id, edge_kind, label)."""
        adj: dict[int, dict[int, tuple[str, str]]] = {}

        def _link(a: int, b: int, kind: str, label: str) -> None:
            if a == b:
                return
            if b not in adj.setdefault(a, {}):
                adj[a][b] = (kind, label)
            if a not in adj.setdefault(b, {}):
                adj[b][a] = (kind, label)

        # 1. Direct artist relations (strongest)
        for r in conn.execute(
            "SELECT source_artist_id, target_artist_id, relation_type FROM artist_relations WHERE target_artist_id IS NOT NULL"
        ).fetchall():
            _link(int(r["source_artist_id"]), int(r["target_artist_id"]), "relation", r["relation_type"])

        # 2. Shared album collaborators/credits (producers, musicians, engineers)
        person_artists: dict[int, tuple[str, list[int]]] = {}
        for r in conn.execute(
            """
            SELECT c.person_id, p.name, aa.artist_id
            FROM credits c
            JOIN people p ON p.id = c.person_id
            JOIN album_artists aa ON CAST(aa.album_id AS TEXT) = c.entity_id
            WHERE c.entity_type = 'album'
            GROUP BY c.person_id, aa.artist_id
            """
        ).fetchall():
            pid = int(r["person_id"])
            entry = person_artists.setdefault(pid, (r["name"], []))
            if len(entry[1]) < 25:
                entry[1].append(int(r["artist_id"]))
        for pname, aids in person_artists.values():
            if 2 <= len(aids) <= 20:
                for i in range(len(aids)):
                    for j in range(i + 1, len(aids)):
                        _link(aids[i], aids[j], "credit", pname)

        # 3. Optional shared labels
        if include_labels:
            label_artists: dict[int, tuple[str, list[int]]] = {}
            for r in conn.execute(
                """
                SELECT abl.label_id, l.name, aa.artist_id
                FROM album_labels abl
                JOIN labels l ON l.id = abl.label_id
                JOIN album_artists aa ON aa.album_id = abl.album_id
                GROUP BY abl.label_id, aa.artist_id
                """
            ).fetchall():
                lid = int(r["label_id"])
                entry = label_artists.setdefault(lid, (r["name"], []))
                if len(entry[1]) < 25:
                    entry[1].append(int(r["artist_id"]))
            for lname, aids in label_artists.values():
                if 2 <= len(aids) <= 20:
                    for i in range(len(aids)):
                        for j in range(i + 1, len(aids)):
                            _link(aids[i], aids[j], "label", f"Selo: {lname}")

        return {k: [(nb, v[0], v[1]) for nb, v in nbs.items()] for k, nbs in adj.items()}

    def get_artist_network(self, artist_id: int, limit: int = 16) -> dict[str, Any]:
        with self.session() as conn:
            adj = self._build_artist_graph(conn, include_labels=True)
            neighbors = adj.get(artist_id, [])
            priority = {"relation": 0, "credit": 1, "label": 2}
            neighbors.sort(key=lambda x: (priority.get(x[1], 9), x[2]))
            neighbors = neighbors[:limit]

            node_ids = [artist_id] + [nb for nb, _, _ in neighbors]
            ph = ",".join("?" for _ in node_ids)
            info = {
                int(r["id"]): dict(r)
                for r in conn.execute(
                    f"SELECT id, name, image_url, country FROM artists WHERE id IN ({ph})",
                    node_ids,
                ).fetchall()
            }
        nodes = [info[nid] for nid in node_ids if nid in info]
        edges = [
            {"source": artist_id, "target": nb, "kind": kind, "label": label}
            for nb, kind, label in neighbors
            if nb in info
        ]
        return {"center_id": artist_id, "nodes": nodes, "edges": edges}

    def find_artist_path(self, source_id: int, target_id: int, max_depth: int = 4) -> dict[str, Any]:
        from collections import deque

        if source_id == target_id:
            with self.session() as conn:
                r = conn.execute("SELECT id, name, image_url, country FROM artists WHERE id=?", (source_id,)).fetchone()
            return {"found": bool(r), "steps": [dict(r)] if r else [], "edges": []}

        with self.session() as conn:
            adj = self._build_artist_graph(conn, include_labels=True)
            visited = {source_id}
            queue: deque[tuple[int, list[int], list[dict[str, Any]]]] = deque([(source_id, [source_id], [])])
            found_nodes: list[int] | None = None
            found_edges: list[dict[str, Any]] = []

            while queue:
                curr, path_nodes, path_edges = queue.popleft()
                if len(path_edges) >= max_depth:
                    continue
                for nb, kind, label in adj.get(curr, []):
                    if nb in visited:
                        continue
                    new_nodes = path_nodes + [nb]
                    new_edges = path_edges + [{"from": curr, "to": nb, "kind": kind, "label": label}]
                    if nb == target_id:
                        found_nodes = new_nodes
                        found_edges = new_edges
                        queue.clear()
                        break
                    visited.add(nb)
                    queue.append((nb, new_nodes, new_edges))

            if not found_nodes:
                return {"found": False, "steps": [], "edges": []}

            ph = ",".join("?" for _ in found_nodes)
            info = {
                int(r["id"]): dict(r)
                for r in conn.execute(
                    f"SELECT id, name, image_url, country FROM artists WHERE id IN ({ph})",
                    found_nodes,
                ).fetchall()
            }
        return {
            "found": True,
            "steps": [info[nid] for nid in found_nodes if nid in info],
            "edges": found_edges,
        }
