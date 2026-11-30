"""Catalog queries and detail views for albums, artists, tracks, labels, people, and local search."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from database.utils import clean_track_title, normalize_text


class CatalogMixin:
    """Read-focused catalog queries composed into Database."""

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
                    SELECT name, name_norm, COUNT(DISTINCT eid) AS count FROM (
                        SELECT t.name, t.name_norm, 'al:' || t.entity_id AS eid
                        FROM tags_genres t
                        JOIN albums al ON t.entity_type='album' AND t.entity_id=al.id
                        WHERE {alb_filter} AND t.source IN ('mb_genre','mb_tag')
                        UNION ALL
                        SELECT t.name, t.name_norm, 'ar:' || t.entity_id AS eid
                        FROM tags_genres t
                        JOIN artists ar ON t.entity_type='artist' AND t.entity_id=ar.id
                        WHERE {art_filter} AND t.source IN ('mb_genre','mb_tag','spotify_genre')
                    )
                    GROUP BY name_norm ORDER BY count DESC LIMIT 140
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

        # Multi-tag filtering (genres, styles, mb_tags + spotify_genre) with AND/OR mode and artist inheritance
        tag_mode = (params.get("tag_mode") or "OR").upper()
        for field, sources, inherit_artist in (
            ("genres", ("discogs_genre",), False),
            ("styles", ("discogs_style",), False),
            ("mb_tags", ("mb_genre", "mb_tag", "spotify_genre"), True),
        ):
            vals = [normalize_text(v) for v in (params.get(field) or []) if v]
            if not vals:
                continue
            src_ph = ",".join("?" for _ in sources)
            if tag_mode == "AND":
                for v in vals:
                    if inherit_artist:
                        where.append(
                            f"(EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='album' AND tg.entity_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm=?) "
                            f"OR EXISTS (SELECT 1 FROM album_artists aa JOIN tags_genres tg ON tg.entity_type='artist' AND tg.entity_id=aa.artist_id WHERE aa.album_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm=?))"
                        )
                        args.extend(list(sources) + [v] + list(sources) + [v])
                    else:
                        where.append(
                            f"EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='album' AND tg.entity_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm=?)"
                        )
                        args.extend(list(sources) + [v])
            else:
                val_ph = ",".join("?" for _ in vals)
                if inherit_artist:
                    where.append(
                        f"(EXISTS (SELECT 1 FROM tags_genres tg WHERE tg.entity_type='album' AND tg.entity_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm IN ({val_ph})) "
                        f"OR EXISTS (SELECT 1 FROM album_artists aa JOIN tags_genres tg ON tg.entity_type='artist' AND tg.entity_id=aa.artist_id WHERE aa.album_id=al.id AND tg.source IN ({src_ph}) AND tg.name_norm IN ({val_ph})))"
                    )
                    args.extend(list(sources) + vals + list(sources) + vals)
                else:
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
        _apply_artist_tags(mb_tags, ("mb_tag", "mb_genre", "spotify_genre"))

        sort_map = {
            "name_asc": "ar.name_norm ASC",
            "albums_desc": "album_count DESC, ar.name_norm ASC",
            "begin_asc": "COALESCE(NULLIF(ar.begin_date, ''), '9999') ASC, ar.name_norm ASC",
            "begin_desc": "COALESCE(NULLIF(ar.begin_date, ''), '0000') DESC, ar.name_norm ASC",
            "rating_desc": "COALESCE(ar.mb_rating, 0) DESC, ar.mb_rating_count DESC, ar.name_norm ASC",
        }
        order_by = sort_map.get(params.get("sort") or "begin_desc", sort_map["begin_desc"])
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
                        SELECT MIN(name) AS name, MAX(vote_count) AS v FROM (
                            SELECT name, name_norm, vote_count FROM tags_genres WHERE entity_type='artist' AND entity_id=?
                            UNION ALL
                            SELECT tg.name, tg.name_norm, tg.vote_count FROM album_artists aa
                            JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=aa.album_id AND tg.source='discogs_style'
                            WHERE aa.artist_id=?
                        ) GROUP BY name_norm ORDER BY v DESC LIMIT 4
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
            "SELECT source, name, name_norm, vote_count FROM tags_genres WHERE entity_type='album' AND entity_id=? ORDER BY vote_count DESC",
            (al["id"],),
        ).fetchall()
        al["genres"] = [t["name"] for t in tags if t["source"] == "discogs_genre"]
        al["styles"] = [t["name"] for t in tags if t["source"] == "discogs_style"]
        seen_mb: set[str] = set()
        mb_list: list[str] = []
        for t in tags:
            if t["source"] in ("mb_genre", "mb_tag"):
                nm = t["name_norm"] or normalize_text(t["name"])
                if nm and nm not in seen_mb:
                    seen_mb.add(nm)
                    mb_list.append(t["name"])
        if len(mb_list) < 6 and al["artists"]:
            aids = [int(a["id"]) for a in al["artists"]]
            aph = ",".join("?" for _ in aids)
            for ar_t in conn.execute(
                f"SELECT name, name_norm FROM tags_genres WHERE entity_type='artist' AND entity_id IN ({aph}) AND source IN ('spotify_genre','mb_genre') ORDER BY (source='spotify_genre') DESC, vote_count DESC LIMIT 12",
                aids,
            ).fetchall():
                nm = ar_t["name_norm"] or normalize_text(ar_t["name"])
                if nm and nm not in seen_mb and len(mb_list) < 6:
                    seen_mb.add(nm)
                    mb_list.append(ar_t["name"])
        al["mb_tags"] = mb_list[:6]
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
                    """
                    SELECT
                        CASE
                            WHEN SUM(CASE WHEN source='spotify_genre' THEN 1 ELSE 0 END) > 0 THEN 'spotify_genre'
                            WHEN SUM(CASE WHEN source='mb_genre' THEN 1 ELSE 0 END) > 0 THEN 'mb_genre'
                            ELSE MIN(source)
                        END AS source,
                        MIN(name) AS name,
                        MAX(vote_count) AS vote_count
                    FROM tags_genres
                    WHERE entity_type='artist' AND entity_id=?
                    GROUP BY name_norm
                    ORDER BY vote_count DESC, name ASC
                    LIMIT 25
                    """,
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
            rel_rows = conn.execute(
                """
                SELECT rel.*, t.spotify_id AS target_spotify_id, t.image_url AS target_image_url
                FROM artist_relations rel
                LEFT JOIN artists t ON t.id = rel.target_artist_id
                WHERE rel.source_artist_id=?
                ORDER BY (rel.target_artist_id IS NOT NULL) DESC,
                         rel.active DESC,
                         (CASE WHEN COALESCE(rel.instruments, '') != '' THEN 1 ELSE 0 END) DESC,
                         (CASE WHEN COALESCE(rel.begin_date, '') != '' THEN 1 ELSE 0 END) DESC,
                         rel.begin_date ASC,
                         rel.target_name ASC
                """,
                (artist_id,),
            ).fetchall()
            seen_rels: set[tuple[str, str]] = set()
            deduped_rels: list[dict[str, Any]] = []
            for r in rel_rows:
                rd = dict(r)
                rkey = (normalize_text(rd.get("target_name")), (rd.get("relation_type") or "").lower())
                if rkey in seen_rels:
                    continue
                seen_rels.add(rkey)
                deduped_rels.append(rd)
            artist["relations"] = deduped_rels
            artist["links"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT platform, url FROM external_links "
                    "WHERE entity_type='artist' AND entity_id=? AND LOWER(platform) IN ('musicbrainz', 'discogs') "
                    "ORDER BY platform",
                    (artist_id,),
                ).fetchall()
            ]
            alb_rows = conn.execute(
                """
                SELECT al.* FROM albums al
                JOIN album_artists aa ON aa.album_id=al.id
                WHERE aa.artist_id=?
                GROUP BY al.id
                ORDER BY COALESCE(al.original_year, al.spotify_year, 0) DESC, al.title_norm ASC
                """,
                (artist_id,),
            ).fetchall()
            artist["albums"] = [self._hydrate_album_summary(conn, dict(r)) for r in alb_rows]
            # Direct album & track collaborators in local library
            collab_rows = conn.execute(
                """
                SELECT ar.id, ar.name, ar.country, ar.image_url,
                       COUNT(DISTINCT shared_alb) AS album_count,
                       MIN(al_title) AS sample_album
                FROM (
                    SELECT aa2.artist_id AS other_id, aa1.album_id AS shared_alb, al.title AS al_title
                    FROM album_artists aa1
                    JOIN album_artists aa2 ON aa2.album_id = aa1.album_id AND aa2.artist_id != aa1.artist_id
                    JOIN albums al ON al.id = aa1.album_id
                    WHERE aa1.artist_id = ?
                    UNION
                    SELECT ta2.artist_id AS other_id, t.album_id AS shared_alb, al.title AS al_title
                    FROM track_artists ta1
                    JOIN track_artists ta2 ON ta2.track_id = ta1.track_id AND ta2.artist_id != ta1.artist_id
                    JOIN tracks t ON t.id = ta1.track_id
                    JOIN albums al ON al.id = t.album_id
                    WHERE ta1.artist_id = ?
                ) s
                JOIN artists ar ON ar.id = s.other_id
                GROUP BY ar.id
                ORDER BY album_count DESC, (ar.in_library + ar.followed) DESC, ar.name_norm ASC
                LIMIT 20
                """,
                (artist_id, artist_id),
            ).fetchall()
            collaborators = [dict(r) for r in collab_rows]
            if collaborators:
                cids = [int(c["id"]) for c in collaborators]
                cph = ",".join("?" for _ in cids)
                shared_rows = conn.execute(
                    f"""
                    SELECT other_id,
                           al.id, al.title, al.cover_url, al.original_year, al.spotify_year,
                           al.primary_type, al.in_library,
                           MAX(is_album_collab) AS is_album_collab,
                           SUM(track_collab_count) AS shared_tracks
                    FROM (
                        SELECT aa2.artist_id AS other_id, aa1.album_id AS album_id, 1 AS is_album_collab, 0 AS track_collab_count
                        FROM album_artists aa1
                        JOIN album_artists aa2 ON aa2.album_id = aa1.album_id AND aa2.artist_id != aa1.artist_id
                        WHERE aa1.artist_id = ? AND aa2.artist_id IN ({cph})
                        UNION ALL
                        SELECT ta2.artist_id AS other_id, t.album_id AS album_id, 0 AS is_album_collab, COUNT(DISTINCT t.id) AS track_collab_count
                        FROM track_artists ta1
                        JOIN track_artists ta2 ON ta2.track_id = ta1.track_id AND ta2.artist_id != ta1.artist_id
                        JOIN tracks t ON t.id = ta1.track_id
                        WHERE ta1.artist_id = ? AND ta2.artist_id IN ({cph})
                        GROUP BY ta2.artist_id, t.album_id
                    ) s
                    JOIN albums al ON al.id = s.album_id
                    GROUP BY s.other_id, al.id
                    ORDER BY COALESCE(al.original_year, al.spotify_year, 0) DESC, al.title_norm ASC
                    """,
                    [artist_id, *cids, artist_id, *cids],
                ).fetchall()
                by_other: dict[int, list[dict[str, Any]]] = {}
                for sr in shared_rows:
                    d = dict(sr)
                    oid = int(d.pop("other_id"))
                    by_other.setdefault(oid, []).append(d)
                for c in collaborators:
                    c["shared_albums"] = by_other.get(int(c["id"]), [])
            artist["collaborators"] = collaborators

            # Cross-artist credits in local library (albums of OTHER artists where this artist is credited)
            person_where = []
            person_args: list[Any] = []
            if artist.get("mbid"):
                person_where.append("mbid=?")
                person_args.append(artist["mbid"])
            if artist.get("discogs_id"):
                person_where.append("discogs_id=?")
                person_args.append(int(artist["discogs_id"]))
            if artist.get("spotify_id"):
                person_where.append("spotify_artist_id=?")
                person_args.append(artist["spotify_id"])
            if artist.get("name_norm"):
                person_where.append("name_norm=?")
                person_args.append(artist["name_norm"])

            credited_on: list[dict[str, Any]] = []
            if person_where:
                p_ids = [
                    int(r["id"])
                    for r in conn.execute(
                        f"SELECT id FROM people WHERE {' OR '.join(person_where)}",
                        person_args,
                    ).fetchall()
                ]
                if p_ids:
                    pph = ",".join("?" for _ in p_ids)
                    cred_rows = conn.execute(
                        f"""
                        SELECT al.id AS album_id, al.title, al.cover_url, al.original_year, al.spotify_year,
                               al.primary_type, al.in_library,
                               GROUP_CONCAT(DISTINCT c.role) AS roles,
                               ar.id AS other_artist_id, ar.name AS other_artist_name, ar.country AS other_artist_country
                        FROM credits c
                        LEFT JOIN tracks tr ON c.entity_type='track' AND tr.id=CAST(c.entity_id AS INTEGER)
                        JOIN albums al ON al.id=CASE WHEN c.entity_type='album' THEN CAST(c.entity_id AS INTEGER) ELSE tr.album_id END
                        JOIN album_artists aa ON aa.album_id=al.id AND aa.position=0
                        JOIN artists ar ON ar.id=aa.artist_id
                        WHERE c.person_id IN ({pph})
                          AND NOT EXISTS (SELECT 1 FROM album_artists aa_self WHERE aa_self.album_id=al.id AND aa_self.artist_id=?)
                        GROUP BY al.id
                        ORDER BY COALESCE(al.original_year, al.spotify_year, 0) DESC, al.title_norm ASC
                        LIMIT 60
                        """,
                        [*p_ids, artist_id],
                    ).fetchall()
                    by_other_art: dict[int, dict[str, Any]] = {}
                    for cr in cred_rows:
                        oid = int(cr["other_artist_id"])
                        grp = by_other_art.setdefault(
                            oid,
                            {
                                "id": oid,
                                "name": cr["other_artist_name"],
                                "country": cr["other_artist_country"],
                                "album_count": 0,
                                "sample_album": cr["title"],
                                "roles_set": [],
                                "shared_albums": [],
                            },
                        )
                        grp["album_count"] += 1
                        roles_str = cr["roles"] or ""
                        for r_part in roles_str.split(","):
                            rp = r_part.strip()
                            if rp and rp not in grp["roles_set"] and len(grp["roles_set"]) < 3:
                                grp["roles_set"].append(rp)
                        grp["shared_albums"].append(
                            {
                                "id": int(cr["album_id"]),
                                "title": cr["title"],
                                "cover_url": cr["cover_url"],
                                "original_year": cr["original_year"],
                                "spotify_year": cr["spotify_year"],
                                "primary_type": cr["primary_type"],
                                "in_library": cr["in_library"],
                                "roles": roles_str,
                            }
                        )
                    credited_on = sorted(
                        (
                            {
                                "id": g["id"],
                                "name": g["name"],
                                "country": g["country"],
                                "album_count": g["album_count"],
                                "sample_album": g["sample_album"],
                                "roles_summary": ", ".join(g["roles_set"]),
                                "shared_albums": g["shared_albums"],
                            }
                            for g in by_other_art.values()
                        ),
                        key=lambda x: (-x["album_count"], normalize_text(x["name"])),
                    )[:20]
            artist["credited_on"] = credited_on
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
                    SELECT l.id, l.name,
                           GROUP_CONCAT(DISTINCT NULLIF(NULLIF(NULLIF(abl.catno, ''), 'none'), '[none]')) AS catno,
                           l.country
                    FROM album_labels abl JOIN labels l ON l.id=abl.label_id
                    WHERE abl.album_id=?
                    GROUP BY l.id
                    ORDER BY l.name_norm ASC
                    """,
                    (album_id,),
                ).fetchall()
            ]
            al["credits"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT p.id AS person_id, p.name, p.spotify_artist_id,
                           MIN(c.role) AS role, c.role_category,
                           GROUP_CONCAT(DISTINCT NULLIF(c.detail, '')) AS detail,
                           MIN(c.source) AS source
                    FROM credits c JOIN people p ON p.id=c.person_id
                    WHERE c.entity_type='album' AND c.entity_id=?
                    GROUP BY p.id, LOWER(c.role), c.role_category
                    ORDER BY c.role_category, role, p.name
                    """,
                    (str(album_id),),
                ).fetchall()
            ]
            al["links"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT platform, url FROM external_links "
                    "WHERE entity_type='album' AND entity_id=? AND LOWER(platform) IN ('musicbrainz', 'discogs') "
                    "ORDER BY platform",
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
                    SELECT p.id AS person_id, p.name, p.spotify_artist_id,
                           MIN(c.role) AS role, c.role_category,
                           GROUP_CONCAT(DISTINCT NULLIF(c.detail, '')) AS detail,
                           MIN(c.source) AS source
                    FROM credits c JOIN people p ON p.id=c.person_id
                    WHERE c.entity_type='track' AND c.entity_id=?
                    GROUP BY p.id, LOWER(c.role), c.role_category
                    ORDER BY c.role_category, role, p.name
                    """,
                    (str(track_id),),
                ).fetchall()
            ]
            tr["tags"] = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT MIN(source) AS source, MIN(name) AS name, MAX(vote_count) AS vote_count
                    FROM tags_genres
                    WHERE entity_type='track' AND entity_id=?
                    GROUP BY name_norm
                    ORDER BY vote_count DESC, name ASC
                    """,
                    (track_id,),
                ).fetchall()
            ]
            # Inherit album styles/genres and artist spotify/MB genres as context for tracks
            inh_tags: list[dict[str, Any]] = []
            seen_t = {normalize_text(t["name"]) for t in tr["tags"]}
            if tr.get("album"):
                for s in (tr["album"].get("styles") or []) + (tr["album"].get("mb_tags") or []) + (tr["album"].get("genres") or []):
                    sn = normalize_text(s)
                    if sn and sn not in seen_t and len(inh_tags) < 8:
                        seen_t.add(sn)
                        inh_tags.append({"name": s, "source": "album"})
            if tr["artists"] and len(inh_tags) < 8:
                t_aids = [int(a["id"]) for a in tr["artists"]]
                t_aph = ",".join("?" for _ in t_aids)
                for r in conn.execute(
                    f"SELECT name, source FROM tags_genres WHERE entity_type='artist' AND entity_id IN ({t_aph}) AND source IN ('spotify_genre','mb_genre','mb_tag') ORDER BY (source='spotify_genre') DESC, vote_count DESC LIMIT 8",
                    t_aids,
                ).fetchall():
                    sn = normalize_text(r["name"])
                    if sn and sn not in seen_t and len(inh_tags) < 8:
                        seen_t.add(sn)
                        inh_tags.append({"name": r["name"], "source": r["source"]})
            tr["inherited_tags"] = inh_tags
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
                            SELECT p.id AS person_id, p.name, MIN(c.role) AS role, c.role_category,
                                   GROUP_CONCAT(DISTINCT NULLIF(c.detail, '')) AS detail
                            FROM credits c JOIN people p ON p.id=c.person_id
                            WHERE c.entity_type='work' AND c.entity_id=?
                            GROUP BY p.id, LOWER(c.role), c.role_category
                            ORDER BY role, p.name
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

            # External Spotify covers (confirmed MB Work first, then Spotify same-title matches)
            base_norm = normalize_text(clean_track_title(tr.get("title")))
            cache_keys = [k for k in (tr.get("mb_work_id"), f"title:{base_norm}" if base_norm else None) if k]
            if cache_keys:
                kph = ",".join("?" for _ in cache_keys)
                ext_rows = conn.execute(
                    f"""
                    SELECT * FROM work_covers_cache
                    WHERE mb_work_id IN ({kph}) AND spotify_track_id IS NOT NULL AND spotify_track_id != ?
                    GROUP BY spotify_track_id
                    ORDER BY (CASE WHEN mb_recording_id LIKE 'sp_title:%' THEN 1 ELSE 0 END) ASC, artist_name ASC
                    """,
                    (*cache_keys, tr.get("spotify_id") or ""),
                ).fetchall()
                tr["external_covers"] = [
                    {**dict(r), "match_source": "title" if str(r["mb_recording_id"]).startswith("sp_title:") else "work"}
                    for r in ext_rows
                ]

            # Fallback: same cleaned base title by other artists (or other studio/live versions) in local library
            existing_cov_ids = {c["id"] for c in tr["library_covers"]}
            existing_cov_ids.add(track_id)
            own_artist_ids = {a["id"] for a in tr.get("artists", [])}
            if base_norm and len(base_norm) >= 3:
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
                    WHERE (t.title_norm = ? OR t.title_norm LIKE ?) AND t.id != ?
                    GROUP BY t.id
                    LIMIT 60
                    """,
                    (base_norm, f"{base_norm} %", track_id),
                ).fetchall()
                for r in title_rows:
                    d = dict(r)
                    if d["id"] in existing_cov_ids:
                        continue
                    if normalize_text(clean_track_title(d.get("title"))) != base_norm:
                        continue
                    row_aids = {int(x) for x in (d.pop("artist_ids_csv", None) or "").split(",") if x.isdigit()}
                    # Keep different-artist covers OR same-artist alternate album recordings
                    if own_artist_ids and row_aids and row_aids == own_artist_ids and d.get("album_id") == tr.get("album_id"):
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
            links = []
            if lab.get("mbid"):
                links.append({"platform": "MusicBrainz", "url": f"https://musicbrainz.org/label/{lab['mbid']}"})
            if lab.get("discogs_id"):
                links.append({"platform": "Discogs", "url": f"https://www.discogs.com/label/{lab['discogs_id']}"})
            lab["links"] = links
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
                JOIN albums al ON c.entity_type='album' AND al.id=CAST(c.entity_id AS INTEGER)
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
                JOIN tracks t ON c.entity_type='track' AND t.id=CAST(c.entity_id AS INTEGER)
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

    def list_labels(
        self,
        q: str = "",
        genres: list[str] | None = None,
        styles: list[str] | None = None,
        mb_tags: list[str] | None = None,
        tag_mode: str = "OR",
        countries: list[str] | None = None,
        year_min: int | str | None = None,
        year_max: int | str | None = None,
        min_albums: int | str | None = None,
        sort: str = "albums_desc",
        limit: int = 120,
        offset: int = 0,
    ) -> dict[str, Any]:
        with self.session() as conn:
            where = ["1=1"]
            args: list[Any] = []

            if q and q.strip():
                where.append("l.name_norm LIKE ?")
                args.append(f"%{normalize_text(q)}%")

            def _apply_label_tags(vals: list[str] | None, sources: tuple[str, ...]) -> None:
                clean = [normalize_text(v) for v in (vals or []) if v and v.strip()]
                if not clean:
                    return
                src_ph = ",".join("?" for _ in sources)
                if (tag_mode or "OR").upper() == "AND":
                    for v in clean:
                        where.append(
                            f"EXISTS (SELECT 1 FROM album_labels abl2 "
                            f"JOIN tags_genres tg2 ON tg2.entity_type='album' AND tg2.entity_id=abl2.album_id "
                            f"WHERE abl2.label_id=l.id AND tg2.source IN ({src_ph}) AND tg2.name_norm=?)"
                        )
                        args.extend(list(sources) + [v])
                else:
                    v_ph = ",".join("?" for _ in clean)
                    where.append(
                        f"EXISTS (SELECT 1 FROM album_labels abl2 "
                        f"JOIN tags_genres tg2 ON tg2.entity_type='album' AND tg2.entity_id=abl2.album_id "
                        f"WHERE abl2.label_id=l.id AND tg2.source IN ({src_ph}) AND tg2.name_norm IN ({v_ph}))"
                    )
                    args.extend(list(sources) + clean)

            _apply_label_tags(genres, ("discogs_genre",))
            _apply_label_tags(styles, ("discogs_style",))
            _apply_label_tags(mb_tags, ("mb_tag", "mb_genre", "spotify_genre"))

            clean_countries = [c.strip().upper() for c in (countries or []) if c and c.strip()]
            if clean_countries:
                c_ph = ",".join("?" for _ in clean_countries)
                where.append(
                    f"EXISTS (SELECT 1 FROM album_labels abl2 "
                    f"JOIN album_artists aa2 ON aa2.album_id=abl2.album_id "
                    f"JOIN artists ar2 ON ar2.id=aa2.artist_id "
                    f"WHERE abl2.label_id=l.id AND ar2.country IN ({c_ph}))"
                )
                args.extend(clean_countries)

            if year_min not in (None, ""):
                where.append(
                    "EXISTS (SELECT 1 FROM album_labels abl2 JOIN albums al2 ON al2.id=abl2.album_id "
                    "WHERE abl2.label_id=l.id AND COALESCE(al2.original_year, al2.spotify_year) >= ?)"
                )
                args.append(int(year_min))
            if year_max not in (None, ""):
                where.append(
                    "EXISTS (SELECT 1 FROM album_labels abl2 JOIN albums al2 ON al2.id=abl2.album_id "
                    "WHERE abl2.label_id=l.id AND COALESCE(al2.original_year, al2.spotify_year) <= ?)"
                )
                args.append(int(year_max))

            wsql = " AND ".join(where)
            having_sql = ""
            having_args: list[Any] = []
            if min_albums not in (None, ""):
                min_alb_int = max(0, int(min_albums))
                if min_alb_int > 0:
                    having_sql = "HAVING COUNT(DISTINCT abl.album_id) >= ?"
                    having_args.append(min_alb_int)

            order_map = {
                "albums_desc": "album_count DESC, l.name_norm ASC",
                "albums_asc": "album_count ASC, l.name_norm ASC",
                "name_asc": "l.name_norm ASC",
                "rating_desc": "COALESCE(avg_rating, 0) DESC, album_count DESC, l.name_norm ASC",
                "year_asc": "COALESCE(min_year, 9999) ASC, album_count DESC, l.name_norm ASC",
                "year_desc": "COALESCE(max_year, 0) DESC, album_count DESC, l.name_norm ASC",
            }
            order_sql = order_map.get(sort, order_map["albums_desc"])

            total = conn.execute(
                f"""
                SELECT COUNT(*) FROM (
                    SELECT l.id
                    FROM labels l
                    LEFT JOIN album_labels abl ON abl.label_id=l.id
                    WHERE {wsql}
                    GROUP BY l.id
                    {having_sql}
                )
                """,
                args + having_args,
            ).fetchone()[0]

            rows = conn.execute(
                f"""
                SELECT l.*,
                       COUNT(DISTINCT abl.album_id) AS album_count,
                       MIN(COALESCE(al.original_year, al.spotify_year)) AS min_year,
                       MAX(COALESCE(al.original_year, al.spotify_year)) AS max_year,
                       ROUND(AVG(al.discogs_rating), 2) AS avg_rating
                FROM labels l
                LEFT JOIN album_labels abl ON abl.label_id=l.id
                LEFT JOIN albums al ON al.id=abl.album_id
                WHERE {wsql}
                GROUP BY l.id
                {having_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                args + having_args + [limit, offset],
            ).fetchall()
            items = [dict(r) for r in rows]

            if items:
                lids = [int(it["id"]) for it in items]
                lph = ",".join("?" for _ in lids)
                style_map: dict[int, list[str]] = {}
                for sr in conn.execute(
                    f"""
                    SELECT abl.label_id, tg.name, COUNT(DISTINCT abl.album_id) AS cnt
                    FROM album_labels abl
                    JOIN tags_genres tg ON tg.entity_type='album' AND tg.entity_id=abl.album_id
                         AND tg.source IN ('discogs_style', 'discogs_genre')
                    WHERE abl.label_id IN ({lph})
                    GROUP BY abl.label_id, tg.name_norm
                    ORDER BY abl.label_id, cnt DESC, tg.name ASC
                    """,
                    lids,
                ).fetchall():
                    lst = style_map.setdefault(int(sr["label_id"]), [])
                    if len(lst) < 3 and sr["name"] not in lst:
                        lst.append(sr["name"])
                for it in items:
                    it["top_styles"] = style_map.get(int(it["id"]), [])

            return {"total": total, "items": items}

    def list_people(
        self,
        q: str = "",
        role_category: str = "",
        role: str = "",
        genres: list[str] | None = None,
        styles: list[str] | None = None,
        mb_tags: list[str] | None = None,
        tag_mode: str = "OR",
        year_min: int | str | None = None,
        year_max: int | str | None = None,
        min_credits: int | str | None = None,
        sort: str = "credits_desc",
        limit: int = 120,
        offset: int = 0,
    ) -> dict[str, Any]:
        with self.session() as conn:
            where = ["1=1"]
            args: list[Any] = []
            if q and q.strip():
                where.append("p.name_norm LIKE ?")
                args.append(f"%{normalize_text(q)}%")
            if role_category and role_category.strip():
                where.append("c.role_category = ?")
                args.append(role_category.strip())
            if role and role.strip():
                where.append("LOWER(c.role) LIKE ?")
                args.append(f"%{role.strip().lower()}%")

            def _apply_people_tags(vals: list[str] | None, sources: tuple[str, ...]) -> None:
                clean = [normalize_text(v) for v in (vals or []) if v and v.strip()]
                if not clean:
                    return
                src_ph = ",".join("?" for _ in sources)
                if (tag_mode or "OR").upper() == "AND":
                    for v in clean:
                        where.append(
                            f"EXISTS (SELECT 1 FROM credits c2 "
                            f"LEFT JOIN tracks t2 ON c2.entity_type='track' AND t2.id=CAST(c2.entity_id AS INTEGER) "
                            f"JOIN tags_genres tg2 ON tg2.entity_type='album' "
                            f"  AND tg2.entity_id=CASE WHEN c2.entity_type='album' THEN CAST(c2.entity_id AS INTEGER) ELSE t2.album_id END "
                            f"WHERE c2.person_id=p.id AND tg2.source IN ({src_ph}) AND tg2.name_norm=?)"
                        )
                        args.extend(list(sources) + [v])
                else:
                    v_ph = ",".join("?" for _ in clean)
                    where.append(
                        f"EXISTS (SELECT 1 FROM credits c2 "
                        f"LEFT JOIN tracks t2 ON c2.entity_type='track' AND t2.id=CAST(c2.entity_id AS INTEGER) "
                        f"JOIN tags_genres tg2 ON tg2.entity_type='album' "
                        f"  AND tg2.entity_id=CASE WHEN c2.entity_type='album' THEN CAST(c2.entity_id AS INTEGER) ELSE t2.album_id END "
                        f"WHERE c2.person_id=p.id AND tg2.source IN ({src_ph}) AND tg2.name_norm IN ({v_ph}))"
                    )
                    args.extend(list(sources) + clean)

            _apply_people_tags(genres, ("discogs_genre",))
            _apply_people_tags(styles, ("discogs_style",))
            _apply_people_tags(mb_tags, ("mb_tag", "mb_genre", "spotify_genre"))

            if year_min not in (None, ""):
                where.append("COALESCE(al.original_year, al.spotify_year) >= ?")
                args.append(int(year_min))
            if year_max not in (None, ""):
                where.append("COALESCE(al.original_year, al.spotify_year) <= ?")
                args.append(int(year_max))

            wsql = " AND ".join(where)
            having_sql = ""
            having_args: list[Any] = []
            if min_credits not in (None, ""):
                mc = max(0, int(min_credits))
                if mc > 0:
                    having_sql = "HAVING COUNT(DISTINCT c.entity_type || ':' || c.entity_id) >= ?"
                    having_args.append(mc)

            order_map = {
                "credits_desc": "credit_count DESC, p.name_norm ASC",
                "credits_asc": "credit_count ASC, p.name_norm ASC",
                "name_asc": "p.name_norm ASC",
                "year_desc": "COALESCE(max_year, 0) DESC, credit_count DESC, p.name_norm ASC",
                "year_asc": "COALESCE(min_year, 9999) ASC, credit_count DESC, p.name_norm ASC",
            }
            order_sql = order_map.get(sort, order_map["credits_desc"])

            # Bug note (2026-11): Never compare c.entity_id = CAST(tr.id AS TEXT); wrapping
            # the INTEGER PRIMARY KEY disables SQLite index lookup and caused 56-75s full scans.
            # Always cast the TEXT side (tr.id = CAST(c.entity_id AS INTEGER)).
            base_from = """
                FROM people p
                JOIN credits c ON c.person_id=p.id
                LEFT JOIN tracks tr ON c.entity_type='track' AND tr.id=CAST(c.entity_id AS INTEGER)
                LEFT JOIN albums al ON al.id=CASE WHEN c.entity_type='album' THEN CAST(c.entity_id AS INTEGER) ELSE tr.album_id END
            """
            total = conn.execute(
                f"""
                SELECT COUNT(*) FROM (
                    SELECT p.id
                    {base_from}
                    WHERE {wsql}
                    GROUP BY p.id
                    {having_sql}
                )
                """,
                args + having_args,
            ).fetchone()[0]

            rows = conn.execute(
                f"""
                SELECT p.*,
                       COUNT(DISTINCT c.entity_type || ':' || c.entity_id) AS credit_count,
                       GROUP_CONCAT(DISTINCT c.role_category) AS categories,
                       MIN(COALESCE(al.original_year, al.spotify_year)) AS min_year,
                       MAX(COALESCE(al.original_year, al.spotify_year)) AS max_year
                {base_from}
                WHERE {wsql}
                GROUP BY p.id
                {having_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                args + having_args + [limit, offset],
            ).fetchall()
            return {"total": total, "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}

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
