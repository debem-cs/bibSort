"""Playlist synchronization, Saved Tracks, uncapped track facets, comparator, and Smart Playlist builder."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from database.utils import normalize_text


class PlaylistsMixin:
    """Playlist and Saved Tracks operations composed into Database."""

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
                       al.primary_type, al.secondary_types_json AS secondary_types, al.discogs_rating,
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
            facets = self._attach_track_filter_meta(conn, tracks)
            pl["tracks"] = tracks
            pl["duration_ms"] = sum(t.get("duration_ms") or 0 for t in tracks)
            pl["saved_album_tracks"] = sum(1 for t in tracks if t.get("album_in_library"))
            pl["orphan_tracks"] = len(tracks) - pl["saved_album_tracks"]
            pl["xray"] = facets
            pl["facets"] = facets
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
                       al.primary_type, al.secondary_types_json AS secondary_types, al.discogs_rating,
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
            facets = self._attach_track_filter_meta(conn, tracks)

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
            "xray": facets,
            "facets": facets,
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
    def _attach_track_filter_meta(self, conn: sqlite3.Connection, tracks: list[dict[str, Any]]) -> dict[str, Any]:
        """Attaches full filter metadata to tracks and returns uncapped facets for the collection."""
        empty_facets = {
            "genres": [],
            "styles": [],
            "mb_tags": [],
            "decades": [],
            "countries": [],
            "labels": [],
            "min_year": None,
            "max_year": None,
        }
        if not tracks:
            return empty_facets

        album_ids = sorted({int(t["album_id"]) for t in tracks if t.get("album_id")})
        track_ids = sorted({int(t["id"]) for t in tracks if t.get("id")})

        genres_by_alb: dict[int, list[str]] = {}
        styles_by_alb: dict[int, list[str]] = {}
        mb_tags_by_alb: dict[int, list[str]] = {}
        labels_by_alb: dict[int, list[int]] = {}
        label_names: dict[int, str] = {}

        countries_by_tr: dict[int, list[str]] = {}
        areas_by_tr: dict[int, list[str]] = {}
        artist_types_by_tr: dict[int, list[str]] = {}
        active_by_tr: dict[int, list[str]] = {}
        artist_ids_by_tr: dict[int, list[int]] = {}
        mb_tags_by_art: dict[int, list[str]] = {}
        mb_tags_by_tr: dict[int, list[str]] = {}

        def _append_unique(mapping: dict[int, list[Any]], key: int, val: Any) -> None:
            lst = mapping.setdefault(key, [])
            if val not in lst:
                lst.append(val)

        if album_ids:
            ph = ",".join("?" for _ in album_ids)
            for r in conn.execute(
                f"SELECT entity_id, source, name FROM tags_genres "
                f"WHERE entity_type='album' AND source IN ('discogs_genre','discogs_style','musicbrainz') "
                f"AND entity_id IN ({ph})",
                album_ids,
            ).fetchall():
                eid = int(r["entity_id"])
                src = r["source"]
                if src == "discogs_genre":
                    _append_unique(genres_by_alb, eid, r["name"])
                elif src == "discogs_style":
                    _append_unique(styles_by_alb, eid, r["name"])
                elif src == "musicbrainz":
                    _append_unique(mb_tags_by_alb, eid, r["name"])
            for r in conn.execute(
                f"SELECT DISTINCT abl.album_id, l.id AS label_id, l.name "
                f"FROM album_labels abl JOIN labels l ON l.id = abl.label_id "
                f"WHERE abl.album_id IN ({ph})",
                album_ids,
            ).fetchall():
                lid = int(r["label_id"])
                label_names[lid] = r["name"]
                _append_unique(labels_by_alb, int(r["album_id"]), lid)

        if track_ids:
            ph = ",".join("?" for _ in track_ids)
            all_artist_ids: set[int] = set()
            for r in conn.execute(
                f"SELECT ta.track_id, ar.id AS artist_id, ar.country, ar.area, ar.begin_area, "
                f"       ar.artist_type, ar.ended "
                f"FROM track_artists ta JOIN artists ar ON ar.id = ta.artist_id "
                f"WHERE ta.track_id IN ({ph})",
                track_ids,
            ).fetchall():
                tid = int(r["track_id"])
                aid = int(r["artist_id"])
                all_artist_ids.add(aid)
                _append_unique(artist_ids_by_tr, tid, aid)
                if r["country"]:
                    _append_unique(countries_by_tr, tid, r["country"])
                if r["area"]:
                    _append_unique(areas_by_tr, tid, r["area"])
                if r["begin_area"]:
                    _append_unique(areas_by_tr, tid, r["begin_area"])
                if r["artist_type"]:
                    _append_unique(artist_types_by_tr, tid, r["artist_type"])
                status = "ended" if r["ended"] else "active"
                _append_unique(active_by_tr, tid, status)

            for r in conn.execute(
                f"SELECT entity_id, name FROM tags_genres "
                f"WHERE entity_type='track' AND source='musicbrainz' AND entity_id IN ({ph})",
                track_ids,
            ).fetchall():
                _append_unique(mb_tags_by_tr, int(r["entity_id"]), r["name"])

            artists_with_saved_album: set[int] = set()
            if all_artist_ids:
                aph = ",".join("?" for _ in all_artist_ids)
                sorted_aids = sorted(all_artist_ids)
                for r in conn.execute(
                    f"SELECT entity_id, name FROM tags_genres "
                    f"WHERE entity_type='artist' AND source='musicbrainz' AND entity_id IN ({aph})",
                    sorted_aids,
                ).fetchall():
                    _append_unique(mb_tags_by_art, int(r["entity_id"]), r["name"])
                for r in conn.execute(
                    f"SELECT DISTINCT aa.artist_id FROM album_artists aa "
                    f"JOIN albums al ON al.id = aa.album_id "
                    f"WHERE al.in_library = 1 AND aa.artist_id IN ({aph})",
                    sorted_aids,
                ).fetchall():
                    artists_with_saved_album.add(int(r["artist_id"]))
        else:
            artists_with_saved_album = set()

        genre_counts: dict[str, int] = {}
        style_counts: dict[str, int] = {}
        mb_tag_counts: dict[str, int] = {}
        country_counts: dict[str, int] = {}
        label_counts: dict[int, int] = {}
        decade_counts: dict[int, int] = {}
        years: list[int] = []

        for t in tracks:
            aid = int(t["album_id"]) if t.get("album_id") else 0
            tid = int(t["id"]) if t.get("id") else 0
            yr = int(t["year"]) if t.get("year") else None
            dec = (yr // 10) * 10 if yr else None
            if yr:
                years.append(yr)
            if dec is not None:
                decade_counts[dec] = decade_counts.get(dec, 0) + 1

            raw_sec = t.get("secondary_types")
            if isinstance(raw_sec, str):
                try:
                    sec_list = json.loads(raw_sec) or []
                except Exception:
                    sec_list = []
            elif isinstance(raw_sec, list):
                sec_list = raw_sec
            else:
                sec_list = []

            tr_genres = list(genres_by_alb.get(aid, []))
            tr_styles = list(styles_by_alb.get(aid, []))
            tr_mb_tags: list[str] = []
            for tag in mb_tags_by_alb.get(aid, []) + mb_tags_by_tr.get(tid, []):
                if tag not in tr_mb_tags:
                    tr_mb_tags.append(tag)
            for ar_id in artist_ids_by_tr.get(tid, []):
                for tag in mb_tags_by_art.get(ar_id, []):
                    if tag not in tr_mb_tags:
                        tr_mb_tags.append(tag)
            tr_labels = list(labels_by_alb.get(aid, []))
            tr_countries = list(countries_by_tr.get(tid, []))

            t["decade"] = dec
            t["genres"] = tr_genres
            t["styles"] = tr_styles
            t["mb_tags"] = tr_mb_tags
            t["label_ids"] = tr_labels
            t["countries"] = tr_countries
            t["areas"] = areas_by_tr.get(tid, [])
            t["artist_types"] = artist_types_by_tr.get(tid, [])
            t["active_statuses"] = active_by_tr.get(tid, [])
            t["secondary_types"] = sec_list
            t["artist_has_saved_album"] = bool(
                t.get("album_in_library")
                or any(ar_id in artists_with_saved_album for ar_id in artist_ids_by_tr.get(tid, []))
            )

            for g in tr_genres:
                genre_counts[g] = genre_counts.get(g, 0) + 1
            for s in tr_styles:
                style_counts[s] = style_counts.get(s, 0) + 1
            for mt in tr_mb_tags:
                mb_tag_counts[mt] = mb_tag_counts.get(mt, 0) + 1
            for c in tr_countries:
                country_counts[c] = country_counts.get(c, 0) + 1
            for lid in tr_labels:
                label_counts[lid] = label_counts.get(lid, 0) + 1

        return {
            "genres": [{"name": k, "count": v} for k, v in sorted(genre_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))],
            "styles": [{"name": k, "count": v} for k, v in sorted(style_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))],
            "mb_tags": [{"name": k, "count": v} for k, v in sorted(mb_tag_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))],
            "countries": [{"code": k, "count": v} for k, v in sorted(country_counts.items(), key=lambda kv: (-kv[1], kv[0]))],
            "labels": [
                {"id": lid, "name": label_names.get(lid, str(lid)), "count": cnt}
                for lid, cnt in sorted(label_counts.items(), key=lambda kv: (-kv[1], label_names.get(kv[0], "").lower()))
            ],
            "decades": [{"decade": d, "count": c} for d, c in sorted(decade_counts.items())],
            "min_year": min(years) if years else None,
            "max_year": max(years) if years else None,
        }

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

