"""Library Hygiene, Audit & Remediation Engine for BibSort v3."""

from __future__ import annotations

import re
import time
from collections import defaultdict
from typing import Any

from clients.spotify import SpotifyClient
from db import Database, normalize_text
from sync import clean_album_title

_VOLUME_SUFFIX_RE = re.compile(r"\b(?:vol(?:ume)?\.?|pt\.?|part)\s*(\d+|[ivx]+)\s*$|(?:\s+)(\d+)\s*$", re.IGNORECASE)
_HOMONYM_YEAR_RE = re.compile(r"\(\s*((?:19|20)\d{2})\s*\)\s*$")


def _volume_tag(title: str) -> str:
    m_yr = _HOMONYM_YEAR_RE.search(title.strip())
    if m_yr:
        return f"y{m_yr.group(1)}"
    m = _VOLUME_SUFFIX_RE.search(normalize_text(clean_album_title(title)))
    if not m:
        return ""
    return (m.group(1) or m.group(2) or "").lower()


def _alnum_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", normalize_text(clean_album_title(title)))


class HygieneEngine:
    def __init__(self, db: Database, spotify: SpotifyClient) -> None:
        self.db = db
        self.spotify = spotify

    def _ignored_keys(self, category: str) -> set[str]:
        with self.db.session() as conn:
            return {
                r["item_key"]
                for r in conn.execute(
                    "SELECT item_key FROM hygiene_ignored WHERE category=?", (category,)
                ).fetchall()
            }

    def ignore_item(self, category: str, item_key: str) -> None:
        with self.db.session() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO hygiene_ignored (category, item_key, created_at) VALUES (?, ?, ?)",
                (category, str(item_key), int(time.time())),
            )

    def unignore_item(self, category: str, item_key: str) -> None:
        with self.db.session() as conn:
            conn.execute(
                "DELETE FROM hygiene_ignored WHERE category=? AND item_key=?",
                (category, str(item_key)),
            )

    # ------------------------------------------------------------------
    # Summary Dashboard
    # ------------------------------------------------------------------
    def _get_artist_follow_summary_counts(self) -> dict[str, int]:
        """Computes all 10 followed/not-followed audit counts in a single pass."""
        with self.db.session() as conn:
            row = conn.execute(
                """
                WITH artist_activity AS (
                    SELECT ar.id,
                           ar.followed,
                           EXISTS(
                               SELECT 1 FROM album_artists aa
                               JOIN albums al ON al.id = aa.album_id
                               WHERE aa.artist_id = ar.id AND al.in_library = 1
                           ) AS has_alb,
                           EXISTS(
                               SELECT 1 FROM track_artists ta
                               JOIN tracks t ON t.id = ta.track_id
                               WHERE ta.artist_id = ar.id AND t.saved_track = 1
                           ) AS has_tr,
                           EXISTS(
                               SELECT 1 FROM track_artists ta
                               JOIN playlist_tracks pt ON pt.track_id = ta.track_id
                               WHERE ta.artist_id = ar.id
                           ) AS has_pl
                    FROM artists ar
                )
                SELECT
                    SUM(CASE WHEN followed = 0 AND has_alb = 1 THEN 1 ELSE 0 END) AS nf_albums,
                    SUM(CASE WHEN followed = 0 AND has_tr = 1 THEN 1 ELSE 0 END) AS nf_tracks,
                    SUM(CASE WHEN followed = 0 AND has_pl = 1 THEN 1 ELSE 0 END) AS nf_playlists,
                    SUM(CASE WHEN followed = 0 AND (has_alb = 1 OR has_tr = 1) THEN 1 ELSE 0 END) AS nf_either,
                    SUM(CASE WHEN followed = 0 AND (has_alb = 1 OR has_tr = 1 OR has_pl = 1) THEN 1 ELSE 0 END) AS nf_all,
                    SUM(CASE WHEN followed = 1 AND has_alb = 0 THEN 1 ELSE 0 END) AS fw_albums,
                    SUM(CASE WHEN followed = 1 AND has_tr = 0 THEN 1 ELSE 0 END) AS fw_tracks,
                    SUM(CASE WHEN followed = 1 AND has_pl = 0 THEN 1 ELSE 0 END) AS fw_playlists,
                    SUM(CASE WHEN followed = 1 AND has_alb = 0 AND has_tr = 0 THEN 1 ELSE 0 END) AS fw_either,
                    SUM(CASE WHEN followed = 1 AND has_alb = 0 AND has_tr = 0 AND has_pl = 0 THEN 1 ELSE 0 END) AS fw_all
                FROM artist_activity
                """
            ).fetchone()
        return {k: int(row[k] or 0) for k in row.keys()} if row else {}

    def get_summary(self) -> dict[str, Any]:
        dups = self.get_duplicate_albums()
        unavail_albs = self.get_unavailable_albums()
        unavail_tracks = self.get_unavailable_saved_tracks()
        singles = self.get_album_artifacts("singles")
        comps = self.get_album_artifacts("compilations")
        remasters = self.get_album_artifacts("remasters")
        dup_artists = self.get_duplicate_artists()
        follow_counts = self._get_artist_follow_summary_counts()
        pl_issues = self.get_playlist_issues()
        stats = self.db.get_stats()

        return {
            "has_write_scopes": self.spotify.has_write_scopes(),
            "granted_scopes": self.spotify.get_granted_scopes(),
            "last_availability_scan": self.db.get_sync_state("last_availability_scan"),
            "last_saved_tracks_sync": self.db.get_sync_state("last_saved_tracks_sync"),
            "last_playlists_sync": self.db.get_sync_state("last_playlists_sync"),
            "saved_tracks_count": stats["tracks_saved"],
            "playlists_count": stats["playlists_total"],
            "counts": {
                "duplicate_groups": len(dups),
                "duplicate_exact_groups": sum(1 for g in dups if g["match_type"] == "exact"),
                "unavailable_albums": len(unavail_albs),
                "dead_albums": sum(1 for a in unavail_albs if a["status"] == "dead"),
                "unavailable_saved_tracks": len(unavail_tracks),
                "playlist_issues": len(pl_issues),
                "singles_in_albums": len(singles),
                "compilations_in_albums": len(comps),
                "remasters_deluxe": len(remasters),
                "duplicate_artists": len(dup_artists),
                "not_followed_albums": follow_counts.get("nf_albums", 0),
                "not_followed_tracks": follow_counts.get("nf_tracks", 0),
                "not_followed_playlists": follow_counts.get("nf_playlists", 0),
                "not_followed_either": follow_counts.get("nf_either", 0),
                "not_followed_all": follow_counts.get("nf_all", 0),
                "followed_no_albums": follow_counts.get("fw_albums", 0),
                "followed_no_tracks": follow_counts.get("fw_tracks", 0),
                "followed_no_playlists": follow_counts.get("fw_playlists", 0),
                "followed_no_either": follow_counts.get("fw_either", 0),
                "followed_no_all": follow_counts.get("fw_all", 0),
            },
        }

    # ------------------------------------------------------------------
    # Audit 1: Duplicate Albums (Exact & Edition/Remaster)
    # ------------------------------------------------------------------
    def get_duplicate_albums(self, include_ignored: bool = False) -> list[dict[str, Any]]:
        ignored = set() if include_ignored else self._ignored_keys("duplicates")
        with self.db.session() as conn:
            rows = conn.execute(
                """
                WITH track_stats AS (
                    SELECT album_id,
                           SUM(CASE WHEN is_playable = 1 THEN 1 ELSE 0 END) AS playable_tracks,
                           SUM(CASE WHEN is_playable = 0 THEN 1 ELSE 0 END) AS unplayable_tracks
                    FROM tracks
                    GROUP BY album_id
                ),
                artist_stats AS (
                    SELECT aa.album_id,
                           GROUP_CONCAT(ar.name, ', ') AS artist_names,
                           MIN(ar.id) AS primary_artist_id
                    FROM album_artists aa
                    JOIN artists ar ON ar.id = aa.artist_id
                    GROUP BY aa.album_id
                )
                SELECT al.id, al.spotify_id, al.title, al.title_norm, al.cover_url,
                       al.spotify_url, al.spotify_year, al.original_year, al.total_tracks,
                       al.added_at, al.upc,
                       al.mb_release_group_id, al.discogs_master_id,
                       ast.artist_names,
                       ast.primary_artist_id,
                       COALESCE(ts.playable_tracks, 0) AS playable_tracks,
                       COALESCE(ts.unplayable_tracks, 0) AS unplayable_tracks
                FROM albums al
                LEFT JOIN artist_stats ast ON ast.album_id = al.id
                LEFT JOIN track_stats ts ON ts.album_id = al.id
                WHERE al.in_library = 1
                ORDER BY al.added_at DESC
                """
            ).fetchall()

        albums = [dict(r) for r in rows]
        n = len(albums)
        parent = list(range(n))

        def _find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def _union(a: int, b: int) -> None:
            ra, rb = _find(a), _find(b)
            if ra != rb:
                parent[rb] = ra

        by_alnum: dict[tuple[Any, str], list[int]] = defaultdict(list)
        by_mb_rg: dict[tuple[str, str], list[int]] = defaultdict(list)
        by_dg_master: dict[tuple[Any, int, str], list[int]] = defaultdict(list)

        for idx, d in enumerate(albums):
            aid = d["primary_artist_id"]
            alnum = _alnum_title(d["title"])
            vol = _volume_tag(d["title"])
            if alnum:
                by_alnum[(aid, f"{alnum}::{vol}" if vol.startswith("y") else alnum)].append(idx)
            if d.get("mb_release_group_id"):
                by_mb_rg[(str(d["mb_release_group_id"]), vol)].append(idx)
            if d.get("discogs_master_id"):
                by_dg_master[(aid, int(d["discogs_master_id"]), vol)].append(idx)

        for bucket_map in (by_alnum, by_mb_rg, by_dg_master):
            for idxs in bucket_map.values():
                if len(idxs) > 1:
                    first = idxs[0]
                    for other in idxs[1:]:
                        _union(first, other)

        clusters: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for idx, d in enumerate(albums):
            clusters[_find(idx)].append(d)

        result = []
        for items in clusters.values():
            if len(items) < 2:
                continue
            items.sort(key=lambda x: (-(x["playable_tracks"] or 0), -(x["total_tracks"] or 0), x["added_at"] or ""))
            artist_id = items[0]["primary_artist_id"]
            clean_norm = _alnum_title(items[0]["title"]) or items[0]["title_norm"]
            group_key = f"{artist_id}::{clean_norm}"
            if group_key in ignored:
                continue
            raw_titles = {i["title_norm"] for i in items}
            match_type = "exact" if len(raw_titles) == 1 else "edition"
            result.append(
                {
                    "group_key": group_key,
                    "match_type": match_type,
                    "artist_names": items[0]["artist_names"] or "Artista desconhecido",
                    "clean_title": clean_album_title(items[0]["title"]),
                    "items": items,
                }
            )
        result.sort(key=lambda g: (0 if g["match_type"] == "exact" else 1, g["artist_names"].lower()))
        return result

    # ------------------------------------------------------------------
    # Audit 2: Unavailable / Broken Albums & Saved Tracks
    # ------------------------------------------------------------------
    def get_unavailable_albums(self, include_ignored: bool = False) -> list[dict[str, Any]]:
        ignored = set() if include_ignored else self._ignored_keys("unavailable_albums")
        with self.db.session() as conn:
            rows = conn.execute(
                """
                WITH track_stats AS (
                    SELECT album_id,
                           COUNT(id) AS loaded_tracks,
                           SUM(CASE WHEN is_playable = 1 THEN 1 ELSE 0 END) AS playable_tracks,
                           SUM(CASE WHEN is_playable = 0 THEN 1 ELSE 0 END) AS unplayable_tracks
                    FROM tracks
                    GROUP BY album_id
                    HAVING unplayable_tracks > 0
                ),
                artist_stats AS (
                    SELECT aa.album_id,
                           GROUP_CONCAT(ar.name, ', ') AS artist_names
                    FROM album_artists aa
                    JOIN artists ar ON ar.id = aa.artist_id
                    GROUP BY aa.album_id
                )
                SELECT al.id, al.spotify_id, al.title, al.cover_url, al.spotify_url,
                       al.original_year, al.spotify_year, al.total_tracks,
                       ast.artist_names,
                       ts.loaded_tracks,
                       ts.playable_tracks,
                       ts.unplayable_tracks
                FROM albums al
                JOIN track_stats ts ON ts.album_id = al.id
                LEFT JOIN artist_stats ast ON ast.album_id = al.id
                WHERE al.in_library = 1
                ORDER BY ts.playable_tracks ASC, ts.unplayable_tracks DESC
                """
            ).fetchall()

            result = []
            for r in rows:
                d = dict(r)
                if str(d["id"]) in ignored:
                    continue
                d["status"] = "dead" if (d["playable_tracks"] or 0) == 0 else "partial"
                d["missing_tracks"] = [
                    dict(tr)
                    for tr in conn.execute(
                        "SELECT id, track_number, title, restriction_reason FROM tracks WHERE album_id=? AND is_playable=0 ORDER BY disc_number, track_number",
                        (d["id"],),
                    ).fetchall()
                ]
                result.append(d)
            return result

    def get_unavailable_saved_tracks(self) -> list[dict[str, Any]]:
        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT t.id, t.spotify_id, t.title, t.duration_ms, t.restriction_reason, t.spotify_url,
                       al.id AS album_id, al.title AS album_title, al.cover_url,
                       GROUP_CONCAT(ar.name, ', ') AS artist_names
                FROM tracks t
                JOIN albums al ON al.id = t.album_id
                LEFT JOIN track_artists ta ON ta.track_id = t.id
                LEFT JOIN artists ar ON ar.id = ta.artist_id
                WHERE t.saved_track = 1 AND t.is_playable = 0
                GROUP BY t.id
                ORDER BY t.saved_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Audit 3: Singles, Compilations, Remasters/Deluxe
    # ------------------------------------------------------------------
    def get_album_artifacts(self, kind: str, include_ignored: bool = False) -> list[dict[str, Any]]:
        ignored = set() if include_ignored else self._ignored_keys(f"artifact_{kind}")
        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT al.id, al.spotify_id, al.title, al.cover_url, al.spotify_url,
                       al.original_year, al.spotify_year, al.total_tracks,
                       al.primary_type, al.secondary_types_json, al.added_at,
                       GROUP_CONCAT(DISTINCT ar.name) AS artist_names
                FROM albums al
                LEFT JOIN album_artists aa ON aa.album_id = al.id
                LEFT JOIN artists ar ON ar.id = aa.artist_id
                WHERE al.in_library = 1
                GROUP BY al.id
                ORDER BY al.added_at DESC
                """
            ).fetchall()

        out = []
        for r in rows:
            d = dict(r)
            if str(d["id"]) in ignored:
                continue
            if kind == "singles":
                if d["primary_type"] == "Single" or (d["total_tracks"] and d["total_tracks"] <= 3):
                    out.append(d)
            elif kind == "compilations":
                if "Compilation" in (d["secondary_types_json"] or "") or "various artists" in (d["artist_names"] or "").lower():
                    out.append(d)
            elif kind == "remasters":
                if clean_album_title(d["title"]) != d["title"].strip():
                    d["clean_title"] = clean_album_title(d["title"])
                    out.append(d)
        return out

    # ------------------------------------------------------------------
    # Audit 4: Duplicate Artist Profiles on Spotify
    # ------------------------------------------------------------------
    def get_duplicate_artists(self) -> list[dict[str, Any]]:
        with self.db.session() as conn:
            rows = conn.execute(
                """
                SELECT ar.id, ar.spotify_id, ar.name, ar.name_norm, ar.image_url, ar.spotify_url,
                       ar.followed, ar.in_library,
                       (SELECT COUNT(*) FROM album_artists aa JOIN albums al ON al.id=aa.album_id WHERE aa.artist_id=ar.id AND al.in_library=1) AS saved_albums,
                       (SELECT COUNT(*) FROM track_artists ta JOIN tracks t ON t.id=ta.track_id WHERE ta.artist_id=ar.id AND t.saved_track=1) AS saved_tracks
                FROM artists ar
                WHERE ar.in_library = 1 OR ar.followed = 1
                """
            ).fetchall()
        by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_name[r["name_norm"]].append(dict(r))
        return [
            {"name": items[0]["name"], "items": items}
            for items in by_name.values()
            if len(items) > 1
        ]

    # ------------------------------------------------------------------
    # Audit 5: Artists with Saved Albums/Tracks/Playlists that I do NOT Follow
    # ------------------------------------------------------------------
    def get_not_followed_artists(
        self, mode: str = "all", q: str = "", limit: int = 80, offset: int = 0
    ) -> dict[str, Any]:
        """mode: 'albums' | 'tracks' | 'playlists' | 'either' (alb|tr) | 'all' (alb|tr|pl)"""
        if mode == "albums":
            having = "saved_albums > 0"
        elif mode == "tracks":
            having = "saved_tracks > 0"
        elif mode == "playlists":
            having = "playlist_tracks > 0"
        elif mode == "either":
            having = "(saved_albums > 0 OR saved_tracks > 0)"
        else:
            having = "(saved_albums > 0 OR saved_tracks > 0 OR playlist_tracks > 0)"

        where = ["ar.followed = 0"]
        args: list[Any] = []
        if q.strip():
            where.append("ar.name_norm LIKE ?")
            args.append(f"%{normalize_text(q)}%")
        wsql = " AND ".join(where)

        base_sql = f"""
            SELECT ar.id, ar.spotify_id, ar.name, ar.image_url, ar.spotify_url, ar.country,
                   (SELECT COUNT(DISTINCT aa.album_id)
                    FROM album_artists aa JOIN albums al ON al.id=aa.album_id
                    WHERE aa.artist_id=ar.id AND al.in_library=1) AS saved_albums,
                   (SELECT COUNT(DISTINCT ta.track_id)
                    FROM track_artists ta JOIN tracks t ON t.id=ta.track_id
                    WHERE ta.artist_id=ar.id AND t.saved_track=1) AS saved_tracks,
                   (SELECT COUNT(DISTINCT pt.track_id)
                    FROM track_artists ta JOIN playlist_tracks pt ON pt.track_id=ta.track_id
                    WHERE ta.artist_id=ar.id) AS playlist_tracks
            FROM artists ar
            WHERE {wsql}
        """
        with self.db.session() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM ({base_sql}) WHERE {having}", args).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM ({base_sql}) WHERE {having} ORDER BY (saved_albums * 5 + saved_tracks * 2 + playlist_tracks) DESC, name ASC LIMIT ? OFFSET ?",
                args + [limit, offset],
            ).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                d["sample_albums"] = [
                    dict(a)
                    for a in conn.execute(
                        """
                        SELECT al.id, al.title, al.cover_url, COALESCE(al.original_year, al.spotify_year) AS year
                        FROM album_artists aa JOIN albums al ON al.id=aa.album_id
                        WHERE aa.artist_id=? AND al.in_library=1
                        ORDER BY al.added_at DESC LIMIT 4
                        """,
                        (d["id"],),
                    ).fetchall()
                ]
                items.append(d)
        return {"total": total, "mode": mode, "items": items}

    # ------------------------------------------------------------------
    # Audit 6: Followed Artists WITHOUT Saved Albums/Tracks/Playlists
    # ------------------------------------------------------------------
    def get_followed_without_saved(
        self, mode: str = "all", q: str = "", limit: int = 80, offset: int = 0
    ) -> dict[str, Any]:
        """mode: 'albums' | 'tracks' | 'playlists' | 'either' (0 alb & 0 tr) | 'all' (0 alb & 0 tr & 0 pl)"""
        if mode == "albums":
            having = "saved_albums = 0"
        elif mode == "tracks":
            having = "saved_tracks = 0"
        elif mode == "playlists":
            having = "playlist_tracks = 0"
        elif mode == "either":
            having = "(saved_albums = 0 AND saved_tracks = 0)"
        else:
            having = "(saved_albums = 0 AND saved_tracks = 0 AND playlist_tracks = 0)"

        where = ["ar.followed = 1"]
        args: list[Any] = []
        if q.strip():
            where.append("ar.name_norm LIKE ?")
            args.append(f"%{normalize_text(q)}%")
        wsql = " AND ".join(where)

        base_sql = f"""
            SELECT ar.id, ar.spotify_id, ar.name, ar.image_url, ar.spotify_url, ar.country,
                   ar.discography_loaded,
                   (SELECT COUNT(DISTINCT aa.album_id)
                    FROM album_artists aa JOIN albums al ON al.id=aa.album_id
                    WHERE aa.artist_id=ar.id AND al.in_library=1) AS saved_albums,
                   (SELECT COUNT(DISTINCT ta.track_id)
                    FROM track_artists ta JOIN tracks t ON t.id=ta.track_id
                    WHERE ta.artist_id=ar.id AND t.saved_track=1) AS saved_tracks,
                   (SELECT COUNT(DISTINCT pt.track_id)
                    FROM track_artists ta JOIN playlist_tracks pt ON pt.track_id=ta.track_id
                    WHERE ta.artist_id=ar.id) AS playlist_tracks
            FROM artists ar
            WHERE {wsql}
        """
        with self.db.session() as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM ({base_sql}) WHERE {having}", args).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM ({base_sql}) WHERE {having} ORDER BY name ASC LIMIT ? OFFSET ?",
                args + [limit, offset],
            ).fetchall()
            items = [dict(r) for r in rows]
        return {"total": total, "mode": mode, "items": items}

    # ------------------------------------------------------------------
    # Audit 7: Playlist Health (Duplicates & Unplayable Tracks inside Playlists)
    # ------------------------------------------------------------------
    def get_playlist_issues(self) -> list[dict[str, Any]]:
        with self.db.session() as conn:
            pls = conn.execute(
                "SELECT id, spotify_id, name, cover_url, spotify_url, is_owner, collaborative, total_items FROM playlists WHERE items_synced=1"
            ).fetchall()
            out = []
            for p in pls:
                pid = p["id"]
                unavail = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT pt.position, t.id, t.spotify_id, t.title, pt.restriction_reason,
                               GROUP_CONCAT(ar.name, ', ') AS artist_names
                        FROM playlist_tracks pt
                        JOIN tracks t ON t.id = pt.track_id
                        LEFT JOIN track_artists ta ON ta.track_id = t.id
                        LEFT JOIN artists ar ON ar.id = ta.artist_id
                        WHERE pt.playlist_id=? AND pt.is_playable=0
                        GROUP BY pt.position
                        """,
                        (pid,),
                    ).fetchall()
                ]
                dups = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT t.id, t.spotify_id, t.title, COUNT(DISTINCT pt.position) AS occurrences,
                               GROUP_CONCAT(DISTINCT ar.name) AS artist_names
                        FROM playlist_tracks pt
                        JOIN tracks t ON t.id = pt.track_id
                        LEFT JOIN track_artists ta ON ta.track_id = t.id
                        LEFT JOIN artists ar ON ar.id = ta.artist_id
                        WHERE pt.playlist_id=?
                        GROUP BY pt.track_id
                        HAVING COUNT(DISTINCT pt.position) > 1
                        """,
                        (pid,),
                    ).fetchall()
                ]
                if unavail or dups:
                    d = dict(p)
                    d["unplayable_tracks"] = unavail
                    d["duplicate_tracks"] = dups
                    out.append(d)
            return out

    async def remove_playlist_tracks(self, playlist_id: int, spotify_track_ids: list[str]) -> dict[str, Any]:
        with self.db.session() as conn:
            row = conn.execute("SELECT spotify_id FROM playlists WHERE id=?", (playlist_id,)).fetchone()
            if not row:
                return {"ok": False, "error": "Playlist não encontrada."}
            sp_pl_id = row["spotify_id"]
        uris = [f"spotify:track:{tid}" for tid in spotify_track_ids if tid]
        ok, err = await self.spotify.remove_playlist_items(sp_pl_id, uris)
        if not ok:
            return {"ok": False, "error": err}
        # Refresh playlist items from Spotify so positions stay exact
        raw_items = await self.spotify.get_playlist_items(sp_pl_id)
        self.db.replace_playlist_tracks(playlist_id, raw_items)
        return {"ok": True, "removed": len(uris)}

    # ------------------------------------------------------------------
    # Remediation Actions (Spotify API + Atomic SQLite Sync)
    # ------------------------------------------------------------------
    async def follow_artists(self, artist_ids: list[int]) -> dict[str, Any]:
        with self.db.session() as conn:
            rows = conn.execute(
                f"SELECT id, spotify_id FROM artists WHERE id IN ({','.join('?' for _ in artist_ids)}) AND spotify_id IS NOT NULL",
                artist_ids,
            ).fetchall()
        uris = [f"spotify:artist:{r['spotify_id']}" for r in rows]
        ok, err = await self.spotify.modify_library(uris, action="save")
        if not ok:
            return {"ok": False, "error": err}
        with self.db.session() as conn:
            for r in rows:
                conn.execute("UPDATE artists SET followed=1, in_library=1, updated_at=? WHERE id=?", (int(time.time()), r["id"]))
        return {"ok": True, "updated": len(rows)}

    async def unfollow_artists(self, artist_ids: list[int]) -> dict[str, Any]:
        with self.db.session() as conn:
            rows = conn.execute(
                f"SELECT id, spotify_id FROM artists WHERE id IN ({','.join('?' for _ in artist_ids)}) AND spotify_id IS NOT NULL",
                artist_ids,
            ).fetchall()
        uris = [f"spotify:artist:{r['spotify_id']}" for r in rows]
        ok, err = await self.spotify.modify_library(uris, action="remove")
        if not ok:
            return {"ok": False, "error": err}
        with self.db.session() as conn:
            for r in rows:
                conn.execute("UPDATE artists SET followed=0, updated_at=? WHERE id=?", (int(time.time()), r["id"]))
        return {"ok": True, "updated": len(rows)}

    async def save_albums(self, spotify_album_ids: list[str]) -> dict[str, Any]:
        uris = [f"spotify:album:{sid}" for sid in spotify_album_ids if sid]
        ok, err = await self.spotify.modify_library(uris, action="save")
        if not ok:
            return {"ok": False, "error": err}
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for sid in spotify_album_ids:
            sp_alb = await self.spotify.get_album(sid, bypass_cache=True)
            if sp_alb:
                self.db.upsert_album_spotify(sp_alb, in_library=True, added_at=now_iso)
            else:
                with self.db.session() as conn:
                    conn.execute("UPDATE albums SET in_library=1, added_at=COALESCE(added_at, ?) WHERE spotify_id=?", (now_iso, sid))
        return {"ok": True, "updated": len(spotify_album_ids)}

    async def remove_albums(self, album_ids: list[int]) -> dict[str, Any]:
        with self.db.session() as conn:
            rows = conn.execute(
                f"SELECT id, spotify_id FROM albums WHERE id IN ({','.join('?' for _ in album_ids)})",
                album_ids,
            ).fetchall()
        uris = [f"spotify:album:{r['spotify_id']}" for r in rows]
        ok, err = await self.spotify.modify_library(uris, action="remove")
        if not ok:
            return {"ok": False, "error": err}
        with self.db.session() as conn:
            for r in rows:
                conn.execute("UPDATE albums SET in_library=0, updated_at=? WHERE id=?", (int(time.time()), r["id"]))
        return {"ok": True, "updated": len(rows)}

    async def save_tracks(self, spotify_track_ids: list[str]) -> dict[str, Any]:
        uris = [f"spotify:track:{sid}" for sid in spotify_track_ids if sid]
        ok, err = await self.spotify.modify_library(uris, action="save")
        if not ok:
            return {"ok": False, "error": err}
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with self.db.session() as conn:
            for sid in spotify_track_ids:
                conn.execute("UPDATE tracks SET saved_track=1, saved_at=COALESCE(saved_at, ?) WHERE spotify_id=?", (now_iso, sid))
        return {"ok": True, "updated": len(spotify_track_ids)}

    async def remove_tracks(self, track_ids: list[int]) -> dict[str, Any]:
        with self.db.session() as conn:
            rows = conn.execute(
                f"SELECT id, spotify_id FROM tracks WHERE id IN ({','.join('?' for _ in track_ids)})",
                track_ids,
            ).fetchall()
        uris = [f"spotify:track:{r['spotify_id']}" for r in rows]
        ok, err = await self.spotify.modify_library(uris, action="remove")
        if not ok:
            return {"ok": False, "error": err}
        with self.db.session() as conn:
            for r in rows:
                conn.execute("UPDATE tracks SET saved_track=0, updated_at=? WHERE id=?", (int(time.time()), r["id"]))
        return {"ok": True, "updated": len(rows)}

    async def find_playable_replacement(self, album_id: int) -> list[dict[str, Any]]:
        with self.db.session() as conn:
            al = conn.execute("SELECT id, spotify_id, title FROM albums WHERE id=?", (album_id,)).fetchone()
            if not al:
                return []
            ar = conn.execute(
                "SELECT ar.name FROM album_artists aa JOIN artists ar ON ar.id=aa.artist_id WHERE aa.album_id=? ORDER BY aa.position LIMIT 1",
                (album_id,),
            ).fetchone()
        artist_name = ar["name"] if ar else ""
        cleaned = clean_album_title(al["title"])
        q = f'album:"{cleaned}" artist:"{artist_name}"' if artist_name else cleaned
        res = await self.spotify.search(q, types="album", limit=6)
        candidates = []
        for item in (res.get("albums") or {}).get("items") or []:
            if item.get("id") == al["spotify_id"]:
                continue
            full = await self.spotify.get_album(item["id"], bypass_cache=True)
            if not full:
                continue
            tracks = (full.get("tracks") or {}).get("items") or []
            playable = sum(1 for t in tracks if t.get("is_playable", True))
            if playable == 0:
                continue
            imgs = full.get("images") or []
            candidates.append(
                {
                    "spotify_id": full["id"],
                    "title": full.get("name"),
                    "artist_names": ", ".join(a.get("name", "") for a in (full.get("artists") or [])),
                    "release_date": full.get("release_date"),
                    "total_tracks": full.get("total_tracks") or len(tracks),
                    "playable_tracks": playable,
                    "cover_url": imgs[0]["url"] if imgs else None,
                    "spotify_url": (full.get("external_urls") or {}).get("spotify"),
                }
            )
        candidates.sort(key=lambda c: -c["playable_tracks"])
        return candidates

    async def replace_album(self, old_album_id: int, new_spotify_album_id: str) -> dict[str, Any]:
        save_res = await self.save_albums([new_spotify_album_id])
        if not save_res["ok"]:
            return save_res
        rem_res = await self.remove_albums([old_album_id])
        if not rem_res["ok"]:
            return rem_res
        return {"ok": True}
