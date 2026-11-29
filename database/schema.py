"""SQLite schema definition (DDL tables and indexes) for BibSort."""

from __future__ import annotations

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


