"""Library insights (geography, timeline), artist similarity, entity link reconciliation, and connection graph."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from database.utils import normalize_text


class InsightsMixin:
    """Analytics, similarity, manual match override, and artist network graph composed into Database."""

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

    def reconcile_entity_links(self, conn: sqlite3.Connection | None = None) -> dict[str, int]:
        """Links unresolved artist_relations -> artists and people -> artists by MBID, Discogs ID, or normalized name."""
        def _run(c: sqlite3.Connection) -> dict[str, int]:
            # Build lookup maps prioritizing library/followed artists
            rows = c.execute(
                """
                SELECT id, spotify_id, name_norm, mbid, discogs_id
                FROM artists
                ORDER BY (in_library + followed) DESC, id ASC
                """
            ).fetchall()
            by_mbid: dict[str, tuple[int, str]] = {}
            by_dg: dict[int, tuple[int, str]] = {}
            by_name: dict[str, tuple[int, str]] = {}
            for r in rows:
                pair = (int(r["id"]), r["spotify_id"])
                if r["mbid"] and r["mbid"] not in by_mbid:
                    by_mbid[r["mbid"]] = pair
                if r["discogs_id"] and int(r["discogs_id"]) not in by_dg:
                    by_dg[int(r["discogs_id"])] = pair
                if r["name_norm"] and r["name_norm"] not in by_name:
                    by_name[r["name_norm"]] = pair

            rel_updates: list[tuple[int, int]] = []
            for rel in c.execute(
                "SELECT id, source_artist_id, target_name, target_mbid, target_discogs_id "
                "FROM artist_relations WHERE target_artist_id IS NULL"
            ).fetchall():
                match = None
                if rel["target_mbid"] and rel["target_mbid"] in by_mbid:
                    match = by_mbid[rel["target_mbid"]]
                elif rel["target_discogs_id"] and int(rel["target_discogs_id"]) in by_dg:
                    match = by_dg[int(rel["target_discogs_id"])]
                else:
                    tn = normalize_text(rel["target_name"])
                    if tn and tn in by_name:
                        match = by_name[tn]
                if match and match[0] != int(rel["source_artist_id"]):
                    rel_updates.append((match[0], int(rel["id"])))

            if rel_updates:
                c.executemany("UPDATE artist_relations SET target_artist_id=? WHERE id=?", rel_updates)

            ppl_updates: list[tuple[str, int]] = []
            for p in c.execute(
                "SELECT id, name_norm, mbid, discogs_id FROM people WHERE spotify_artist_id IS NULL"
            ).fetchall():
                match = None
                if p["mbid"] and p["mbid"] in by_mbid:
                    match = by_mbid[p["mbid"]]
                elif p["discogs_id"] and int(p["discogs_id"]) in by_dg:
                    match = by_dg[int(p["discogs_id"])]
                elif p["name_norm"] and p["name_norm"] in by_name:
                    match = by_name[p["name_norm"]]
                if match and match[1]:
                    ppl_updates.append((match[1], int(p["id"])))

            if ppl_updates:
                c.executemany("UPDATE people SET spotify_artist_id=? WHERE id=?", ppl_updates)

            return {"relations_linked": len(rel_updates), "people_linked": len(ppl_updates)}

        if conn is not None:
            return _run(conn)
        with self.session() as c:
            return _run(c)

    def _build_artist_graph(
        self,
        conn: sqlite3.Connection,
        include_labels: bool = False,
        allowed_kinds: set[str] | None = None,
    ) -> dict[int, list[tuple[int, str, str]]]:
        """Builds adjacency list: artist_id -> list of (neighbor_id, edge_kind, label)."""
        self.reconcile_entity_links(conn)
        adj: dict[int, dict[int, tuple[str, str]]] = {}
        kinds = allowed_kinds or ({"collab", "relation", "credit", "label"} if include_labels else {"collab", "relation", "credit"})
        priority = {"collab": 0, "relation": 1, "credit": 2, "label": 3}

        def _link(a: int, b: int, kind: str, label: str) -> None:
            if a == b or kind not in kinds:
                return
            for u, v in ((a, b), (b, a)):
                cur = adj.setdefault(u, {}).get(v)
                if cur is None or priority.get(kind, 9) < priority.get(cur[0], 9):
                    adj[u][v] = (kind, label)

        # 1. Direct collaborations on shared albums or tracks (strongest musical link)
        if "collab" in kinds:
            for r in conn.execute(
                """
                SELECT aa1.artist_id AS a1, aa2.artist_id AS a2, MIN(al.title) AS title, COUNT(DISTINCT aa1.album_id) AS cnt
                FROM album_artists aa1
                JOIN album_artists aa2 ON aa2.album_id = aa1.album_id AND aa2.artist_id > aa1.artist_id
                JOIN albums al ON al.id = aa1.album_id
                GROUP BY aa1.artist_id, aa2.artist_id
                """
            ).fetchall():
                cnt = int(r["cnt"] or 1)
                lbl = f"Álbum: {r['title']}" if cnt == 1 else f"{cnt} álbuns juntos ({r['title']})"
                _link(int(r["a1"]), int(r["a2"]), "collab", lbl)

            for r in conn.execute(
                """
                SELECT ta1.artist_id AS a1, ta2.artist_id AS a2, MIN(t.title) AS title, COUNT(DISTINCT ta1.track_id) AS cnt
                FROM track_artists ta1
                JOIN track_artists ta2 ON ta2.track_id = ta1.track_id AND ta2.artist_id > ta1.artist_id
                JOIN tracks t ON t.id = ta1.track_id
                GROUP BY ta1.artist_id, ta2.artist_id
                """
            ).fetchall():
                cnt = int(r["cnt"] or 1)
                lbl = f"Faixa: {r['title']}" if cnt == 1 else f"{cnt} faixas juntos ({r['title']})"
                _link(int(r["a1"]), int(r["a2"]), "collab", lbl)

        # 2. Direct artist relations (member / band / subgroup / collaboration)
        if "relation" in kinds:
            for r in conn.execute(
                "SELECT source_artist_id, target_artist_id, relation_type FROM artist_relations WHERE target_artist_id IS NOT NULL"
            ).fetchall():
                rtype = (r["relation_type"] or "relation").replace("_", " ")
                _link(int(r["source_artist_id"]), int(r["target_artist_id"]), "relation", rtype)

        # 3. Credits: (a) artist directly credited on another artist's album, (b) shared collaborator
        if "credit" in kinds:
            for r in conn.execute(
                """
                SELECT ar.id AS credited_artist_id, aa.artist_id AS album_artist_id,
                       MIN(c.role) AS role, COUNT(DISTINCT aa.album_id) AS cnt
                FROM credits c
                JOIN people p ON p.id = c.person_id
                JOIN artists ar ON ar.spotify_id = p.spotify_artist_id
                JOIN album_artists aa ON CAST(aa.album_id AS TEXT) = c.entity_id
                WHERE c.entity_type = 'album' AND p.spotify_artist_id IS NOT NULL AND ar.id != aa.artist_id
                GROUP BY ar.id, aa.artist_id
                """
            ).fetchall():
                lbl = f"Crédito: {r['role']}"
                _link(int(r["credited_artist_id"]), int(r["album_artist_id"]), "credit", lbl)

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
                if len(entry[1]) < 20:
                    entry[1].append(int(r["artist_id"]))
            for pname, aids in person_artists.values():
                if 2 <= len(aids) <= 15:
                    for i in range(len(aids)):
                        for j in range(i + 1, len(aids)):
                            _link(aids[i], aids[j], "credit", f"Comum: {pname}")

        # 4. Optional shared labels
        if include_labels and "label" in kinds:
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
                if len(entry[1]) < 20:
                    entry[1].append(int(r["artist_id"]))
            for lname, aids in label_artists.values():
                if 2 <= len(aids) <= 16:
                    for i in range(len(aids)):
                        for j in range(i + 1, len(aids)):
                            _link(aids[i], aids[j], "label", f"Selo: {lname}")

        return {k: [(nb, v[0], v[1]) for nb, v in nbs.items()] for k, nbs in adj.items()}

    def get_artist_network(
        self,
        artist_id: int,
        limit: int = 18,
        include_labels: bool = False,
        kinds: list[str] | None = None,
    ) -> dict[str, Any]:
        allowed = set(kinds) if kinds else None
        with self.session() as conn:
            adj = self._build_artist_graph(conn, include_labels=include_labels, allowed_kinds=allowed)
            all_neighbors = adj.get(artist_id, [])
            counts_by_kind: dict[str, int] = {}
            for _, k, _ in all_neighbors:
                counts_by_kind[k] = counts_by_kind.get(k, 0) + 1

            priority = {"collab": 0, "relation": 1, "credit": 2, "label": 3}
            all_neighbors.sort(key=lambda x: (priority.get(x[1], 9), x[2]))
            neighbors = all_neighbors[:limit]

            node_ids = [artist_id] + [nb for nb, _, _ in neighbors]
            node_set = set(node_ids)
            ph = ",".join("?" for _ in node_ids)
            info = {
                int(r["id"]): dict(r)
                for r in conn.execute(
                    f"SELECT id, name, image_url, country, artist_type FROM artists WHERE id IN ({ph})",
                    node_ids,
                ).fetchall()
            }

            # Include edges from center AND edges between neighbors (reveals musical scenes/clusters!)
            edges: list[dict[str, Any]] = []
            seen_pairs: set[tuple[int, int]] = set()
            for u in node_ids:
                if u not in info:
                    continue
                for v, kind, label in adj.get(u, []):
                    if v not in node_set or v not in info:
                        continue
                    pair = (min(u, v), max(u, v))
                    if pair in seen_pairs:
                        continue
                    seen_pairs.add(pair)
                    edges.append({"source": u, "target": v, "kind": kind, "label": label})

        nodes = [info[nid] for nid in node_ids if nid in info]
        return {
            "center_id": artist_id,
            "nodes": nodes,
            "edges": edges,
            "counts_by_kind": counts_by_kind,
            "total_neighbors": len(all_neighbors),
        }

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
