"""Automated tests for BibSort v3 (DB, Hygiene SQL regressions, Saved Tracks, and HTTP API)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from aiohttp.test_utils import AioHTTPTestCase

from app import DB_KEY, create_app
from clients.spotify import SpotifyClient
from config import Credentials
from db import Database, normalize_text
from hygiene import HygieneEngine
from sync import clean_album_title


def _seed_sample_data(db: Database) -> dict[str, int]:
    """Seeds multi-artist albums, saved tracks, and playlists to test regressions."""
    with db.session() as conn:
        # 2 artists
        conn.execute(
            "INSERT INTO artists (spotify_id, name, name_norm, country, in_library, followed, updated_at) "
            "VALUES ('sp_art_1', 'Caetano Veloso', 'caetano veloso', 'BR', 1, 1, 1000)"
        )
        art1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO artists (spotify_id, name, name_norm, country, in_library, followed, updated_at) "
            "VALUES ('sp_art_2', 'Gilberto Gil', 'gilberto gil', 'BR', 1, 0, 1000)"
        )
        art2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO artists (spotify_id, name, name_norm, country, in_library, followed, updated_at) "
            "VALUES ('sp_art_3', 'Guns N'' Roses', 'guns n'' roses', 'US', 1, 1, 1000)"
        )
        art3 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        # 2 duplicate editions of a multi-artist album (2 artists, 2 tracks each)
        conn.execute(
            "INSERT INTO albums (spotify_id, title, title_norm, original_year, spotify_year, total_tracks, in_library, added_at, updated_at) "
            "VALUES ('sp_alb_1', 'Transa', 'transa', 1972, 1972, 2, 1, '2026-01-01', 1000)"
        )
        alb1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO albums (spotify_id, title, title_norm, original_year, spotify_year, total_tracks, in_library, added_at, updated_at) "
            "VALUES ('sp_alb_2', 'Transa (2025 Remaster)', 'transa (2025 remaster)', 1972, 2025, 2, 1, '2026-01-02', 1000)"
        )
        alb2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        for alb_id in (alb1, alb2):
            conn.execute("INSERT INTO album_artists (album_id, artist_id, position) VALUES (?, ?, 0)", (alb_id, art1))
            conn.execute("INSERT INTO album_artists (album_id, artist_id, position) VALUES (?, ?, 1)", (alb_id, art2))

        # Tracks for alb1: 1 playable, 1 unplayable (both saved)
        conn.execute(
            "INSERT INTO tracks (spotify_id, album_id, disc_number, track_number, title, title_norm, duration_ms, is_playable, saved_track, saved_at, updated_at) "
            "VALUES ('sp_tr_1', ?, 1, 1, 'You Don''t Know Me', 'you don''t know me', 210000, 1, 1, '2026-02-02', 1000)",
            (alb1,),
        )
        tr1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO tracks (spotify_id, album_id, disc_number, track_number, title, title_norm, duration_ms, is_playable, restriction_reason, saved_track, saved_at, updated_at) "
            "VALUES ('sp_tr_2', ?, 1, 2, 'Nine Out of Ten', 'nine out of ten', 240000, 0, 'market', 1, '2026-02-01', 1000)",
            (alb1,),
        )
        tr2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Tracks for alb2: 2 playable
        conn.execute(
            "INSERT INTO tracks (spotify_id, album_id, disc_number, track_number, title, title_norm, duration_ms, is_playable, saved_track, updated_at) "
            "VALUES ('sp_tr_3', ?, 1, 1, 'You Don''t Know Me', 'you don''t know me', 210000, 1, 0, 1000)",
            (alb2,),
        )
        tr3 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO tracks (spotify_id, album_id, disc_number, track_number, title, title_norm, duration_ms, is_playable, saved_track, updated_at) "
            "VALUES ('sp_tr_4', ?, 1, 2, 'Nine Out of Ten', 'nine out of ten', 240000, 1, 0, 1000)",
            (alb2,),
        )
        tr4 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Multi-artist credits on tr1 and tr2
        for tid in (tr1, tr2):
            conn.execute("INSERT INTO track_artists (track_id, artist_id, position) VALUES (?, ?, 0)", (tid, art1))
            conn.execute("INSERT INTO track_artists (track_id, artist_id, position) VALUES (?, ?, 1)", (tid, art2))

        # Style & label for Raio-X
        conn.execute(
            "INSERT INTO tags_genres (entity_type, entity_id, source, name, name_norm, vote_count) "
            "VALUES ('album', ?, 'discogs_style', 'MPB', 'mpb', 1)",
            (alb1,),
        )
        conn.execute("INSERT INTO labels (name, name_norm) VALUES ('Philips', 'philips')")
        lab1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, '6349', 'discogs')", (alb1, lab1))

        # Playlist with tr1 appearing ONCE (2 artists -> must NOT be flagged as duplicate!)
        conn.execute(
            "INSERT INTO playlists (spotify_id, name, name_norm, is_owner, items_synced, total_items, updated_at) "
            "VALUES ('sp_pl_1', 'Brasil 70s', 'brasil 70s', 1, 1, 1, 1000)"
        )
        pl1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO playlist_tracks (playlist_id, position, track_id, is_playable) VALUES (?, 1, ?, 1)",
            (pl1, tr1),
        )

    return {"art1": art1, "art2": art2, "art3": art3, "alb1": alb1, "alb2": alb2, "tr1": tr1, "tr2": tr2, "pl1": pl1}


class TestCoreLogicAndHygiene(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = Database(self.db_path)
        self.ids = _seed_sample_data(self.db)
        creds = Credentials(Path(self._tmp.name) / "missing_creds.txt")
        self.spotify = SpotifyClient(creds, self.db)
        self.hygiene = HygieneEngine(self.db, self.spotify)

    def tearDown(self) -> None:
        self.db.close()
        self._tmp.cleanup()

    def test_clean_album_title_and_normalize(self) -> None:
        self.assertEqual(clean_album_title("Transa (2025 Remaster)"), "Transa")
        self.assertEqual(clean_album_title("Abbey Road - Super Deluxe Edition"), "Abbey Road")
        self.assertEqual(normalize_text("  Caetâno   Veloso "), "caetano veloso")

    def test_duplicate_albums_no_cartesian_inflation(self) -> None:
        groups = self.hygiene.get_duplicate_albums()
        self.assertEqual(len(groups), 1)
        items_by_id = {it["id"]: it for it in groups[0]["items"]}
        # alb1 has 2 artists and 1 playable / 1 unplayable track -> must NOT be 2 / 2
        self.assertEqual(items_by_id[self.ids["alb1"]]["playable_tracks"], 1)
        self.assertEqual(items_by_id[self.ids["alb1"]]["unplayable_tracks"], 1)
        # artist_names must list each artist once, not repeated per track
        names = items_by_id[self.ids["alb1"]]["artist_names"]
        self.assertEqual(names.count("Caetano Veloso"), 1)
        self.assertEqual(names.count("Gilberto Gil"), 1)

    def test_unavailable_albums_no_cartesian_inflation(self) -> None:
        unavail = self.hygiene.get_unavailable_albums()
        self.assertEqual(len(unavail), 1)
        alb = unavail[0]
        self.assertEqual(alb["loaded_tracks"], 2)
        self.assertEqual(alb["playable_tracks"], 1)
        self.assertEqual(alb["unplayable_tracks"], 1)
        self.assertEqual(alb["status"], "partial")

    def test_playlist_issues_no_false_duplicate_for_multi_artist_track(self) -> None:
        issues = self.hygiene.get_playlist_issues()
        self.assertEqual(issues, [])

        # Now actually duplicate tr1 at position 2
        with self.db.session() as conn:
            conn.execute(
                "INSERT INTO playlist_tracks (playlist_id, position, track_id, is_playable) VALUES (?, 2, ?, 1)",
                (self.ids["pl1"], self.ids["tr1"]),
            )
        issues = self.hygiene.get_playlist_issues()
        self.assertEqual(len(issues), 1)
        self.assertEqual(len(issues[0]["duplicate_tracks"]), 1)
        self.assertEqual(issues[0]["duplicate_tracks"][0]["occurrences"], 2)

    def test_hygiene_summary_follow_counts(self) -> None:
        summary = self.hygiene.get_summary()
        c = summary["counts"]
        # art2 (Gilberto Gil) is NOT followed, has saved albums, saved tracks, and playlist tracks
        self.assertEqual(c["not_followed_albums"], 1)
        self.assertEqual(c["not_followed_tracks"], 1)
        self.assertEqual(c["not_followed_playlists"], 1)
        # art3 (Guns N' Roses) is followed, has 0 albums, 0 tracks, 0 playlists
        self.assertEqual(c["followed_no_albums"], 1)
        self.assertEqual(c["followed_no_tracks"], 1)
        self.assertEqual(c["followed_no_playlists"], 1)
        self.assertEqual(c["followed_no_all"], 1)

    def test_saved_tracks_summary_detail_and_smart_playlist(self) -> None:
        summary = self.db.get_saved_tracks_summary()
        self.assertEqual(summary["total_items"], 2)
        self.assertEqual(summary["unplayable_count"], 1)
        self.assertEqual(summary["duration_ms"], 450000)

        detail = self.db.get_saved_tracks_detail(q="Nine")
        self.assertEqual(detail["total"], 1)
        self.assertEqual(detail["total_all"], 2)
        self.assertEqual(detail["tracks"][0]["title"], "Nine Out of Ten")
        self.assertEqual(detail["xray"]["styles"][0]["name"], "MPB")
        self.assertEqual(detail["xray"]["decades"][0]["decade"], 1970)
        self.assertEqual(detail["xray"]["countries"][0]["code"], "BR")
        self.assertEqual(detail["xray"]["labels"][0]["name"], "Philips")

        unavail_only = self.db.get_saved_tracks_detail(only_unplayable=True)
        self.assertEqual(unavail_only["total"], 1)

        smart = self.db.collect_tracks_for_smart_playlist(source_type="saved_tracks", max_tracks=50)
        # Only playable saved tracks are collected
        self.assertEqual(len(smart), 1)
        self.assertEqual(smart[0]["spotify_id"], "sp_tr_1")

        explicit = self.db.collect_tracks_for_smart_playlist(
            source_type="explicit_tracks", track_spotify_ids=["sp_tr_1", "sp_tr_1", "sp_tr_3"]
        )
        self.assertEqual([t["spotify_id"] for t in explicit], ["sp_tr_1", "sp_tr_3"])

    def test_similar_artists_compare_insights_and_network(self) -> None:
        # Similar artists: art1 and art2 share album style 'MPB' and label 'Philips'
        sim = self.db.get_similar_artists(self.ids["art1"])
        self.assertTrue(any(s["id"] == self.ids["art2"] for s in sim))

        # Compare playlist pl1 (has tr1) vs saved tracks (has tr1, tr2)
        cmp_res = self.db.compare_playlists(str(self.ids["pl1"]), "saved")
        self.assertIsNotNone(cmp_res)
        self.assertEqual(len(cmp_res["common"]), 1)
        self.assertEqual(len(cmp_res["only_left"]), 0)
        self.assertEqual(len(cmp_res["only_right"]), 1)

        # Insights: geography & remaster shift (alb2 has 1972 vs 2025)
        ins = self.db.get_library_insights()
        self.assertGreaterEqual(ins["remaster_shift_count"], 1)
        self.assertTrue(any(c["code"] == "BR" for c in ins["countries"]))

        # Label detail must NOT duplicate an album that has multiple catno rows for the same label
        with self.db.session() as conn:
            lid = conn.execute("SELECT id FROM labels WHERE name='Philips'").fetchone()[0]
            conn.execute(
                "INSERT INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, '', 'musicbrainz')",
                (self.ids["alb1"], lid),
            )
        lab = self.db.get_label_detail(lid)
        self.assertEqual(len(lab["albums"]), 1)

    def test_artist_default_sort_collaborators_and_local_artist(self) -> None:
        # Default artist sort should be begin_desc (most recent first)
        with self.db.session() as conn:
            conn.execute("UPDATE artists SET begin_date='1965' WHERE id=?", (self.ids["art1"],))
            conn.execute("UPDATE artists SET begin_date='1978' WHERE id=?", (self.ids["art2"],))
        res = self.db.query_artists({"scope": "library"})
        self.assertEqual([a["id"] for a in res["items"][:2]], [self.ids["art2"], self.ids["art1"]])

        # Collaborators should include expandable shared_albums list
        with self.db.session() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO album_artists (album_id, artist_id, position) VALUES (?, ?, 1)",
                (self.ids["alb1"], self.ids["art2"]),
            )
        detail = self.db.get_artist_detail(self.ids["art1"])
        self.assertIsNotNone(detail)
        collab = next((c for c in detail["collaborators"] if c["id"] == self.ids["art2"]), None)
        self.assertIsNotNone(collab)
        self.assertGreaterEqual(collab["album_count"], 2)
        self.assertEqual(len(collab["shared_albums"]), collab["album_count"])
        self.assertIn(self.ids["alb1"], [al["id"] for al in collab["shared_albums"]])

        # Local artist creation without Spotify profile + later merge when Spotify profile appears
        local_id = self.db.upsert_artist_local(
            "Artista Sem Spotify",
            mbid="11111111-2222-3333-4444-555555555555",
            discogs_id=77777,
        )
        local_detail = self.db.get_artist_detail(local_id)
        self.assertIsNotNone(local_detail)
        self.assertIsNone(local_detail["spotify_id"])
        self.assertEqual(local_detail["mbid"], "11111111-2222-3333-4444-555555555555")

        merged_id = self.db.upsert_artist_spotify({"id": "sp_later_1", "name": "Artista Sem Spotify"})
        self.assertEqual(merged_id, local_id)
        merged_detail = self.db.get_artist_detail(local_id)
        self.assertEqual(merged_detail["spotify_id"], "sp_later_1")

    def test_spotify_genres_inheritance_and_cross_artist_credits(self) -> None:
        # Ingest Spotify genres on art1
        self.db.upsert_artist_spotify(
            {"id": "sp_art_1", "name": "Artista A", "genres": ["pagode", "samba"]},
            in_library=True,
        )
        facets = self.db.get_facets("library")
        self.assertTrue(any(t["name_norm"] == "pagode" for t in facets["mb_tags"]))

        # Album query inherits artist's spotify_genre ('pagode')
        alb_res = self.db.query_albums({"scope": "library", "mb_tags": ["pagode"]})
        self.assertIn(self.ids["alb1"], [a["id"] for a in alb_res["items"]])

        # Track detail inherits genre context
        tr_detail = self.db.get_track_detail(self.ids["tr1"])
        self.assertTrue(any(t["name"].lower() == "pagode" for t in tr_detail["inherited_tags"]))

        # Cross-artist credits: art1 credited as Producer on art3's album (alb3)
        with self.db.session() as conn:
            alb3 = conn.execute(
                "INSERT INTO albums (spotify_id, title, title_norm, original_year, spotify_year, total_tracks, in_library, updated_at) "
                "VALUES ('sp_alb_3', 'Disco Terceiro', 'disco terceiro', 1980, 1980, 8, 1, 1000)"
            ).lastrowid
            conn.execute("INSERT INTO album_artists (album_id, artist_id, position) VALUES (?, ?, 0)", (alb3, self.ids["art3"]))
            pid = conn.execute(
                "INSERT INTO people (name, name_norm, spotify_artist_id) VALUES ('Artista A', 'artista a', 'sp_art_1')"
            ).lastrowid
            conn.execute(
                "INSERT INTO credits (person_id, entity_type, entity_id, role, role_category, source) VALUES (?, 'album', ?, 'Producer', 'Production', 'discogs')",
                (pid, str(alb3)),
            )
        ar1 = self.db.get_artist_detail(self.ids["art1"])
        cred = next((c for c in ar1["credited_on"] if c["id"] == self.ids["art3"]), None)
        self.assertIsNotNone(cred)
        self.assertEqual(cred["album_count"], 1)
        self.assertEqual(cred["shared_albums"][0]["id"], alb3)
        self.assertIn("Producer", cred["roles_summary"])

    def test_manual_match_parser_and_override(self) -> None:
        from sync import SyncEngine

        mbid, dg_id, kind = SyncEngine.parse_manual_match_input(
            "https://musicbrainz.org/artist/b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d",
            "https://www.discogs.com/release/987654",
        )
        self.assertEqual(mbid, "b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d")
        self.assertEqual(dg_id, 987654)
        self.assertEqual(kind, "release")

        ok = self.db.set_manual_match("artist", self.ids["art1"], mbid=mbid, discogs_id=12345)
        self.assertTrue(ok)
        ar = self.db.get_artist_detail(self.ids["art1"])
        self.assertEqual(ar["mbid"], mbid)
        self.assertEqual(ar["discogs_id"], 12345)

    def test_detail_deduplication_and_playlist_facets(self) -> None:
        # Insert duplicate multi-source label rows, duplicate credits, and duplicate artist relations
        with self.db.session() as conn:
            lid = self.db.upsert_label(conn, "Inside Out Music", discogs_id=31693)
            conn.execute(
                "INSERT OR IGNORE INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, ?, ?)",
                (self.ids["alb1"], lid, "IOM001", "discogs"),
            )
            conn.execute(
                "INSERT OR IGNORE INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, ?, ?)",
                (self.ids["alb1"], lid, "IOM002", "discogs"),
            )
            conn.execute(
                "INSERT OR IGNORE INTO album_labels (album_id, label_id, catno, source) VALUES (?, ?, ?, ?)",
                (self.ids["alb1"], lid, "[none]", "musicbrainz"),
            )
            pid = self.db.upsert_person(conn, "Steven Wilson")
            conn.execute(
                "INSERT OR IGNORE INTO credits (entity_type, entity_id, person_id, role, role_category, detail, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("album", str(self.ids["alb1"]), pid, "Producer", "Production", "", "discogs"),
            )
            conn.execute(
                "INSERT OR IGNORE INTO credits (entity_type, entity_id, person_id, role, role_category, detail, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("album", str(self.ids["alb1"]), pid, "producer", "Production", "", "musicbrainz"),
            )
            conn.execute(
                "INSERT INTO artist_relations (source_artist_id, target_artist_id, target_name, relation_type, active, source) VALUES (?, ?, ?, ?, ?, ?)",
                (self.ids["art1"], self.ids["art2"], "Artista B", "member", 1, "discogs"),
            )
            conn.execute(
                "INSERT INTO artist_relations (source_artist_id, target_artist_id, target_name, relation_type, active, source) VALUES (?, ?, ?, ?, ?, ?)",
                (self.ids["art1"], None, "Artista B", "member", 0, "musicbrainz"),
            )
            conn.commit()

        lab = self.db.get_label_detail(lid)
        self.assertEqual(len(lab["albums"]), 1)

        alb = self.db.get_album_detail(self.ids["alb1"])
        lab_matches = [l for l in alb["labels"] if l["id"] == lid]
        self.assertEqual(len(lab_matches), 1)
        self.assertIn("IOM001", lab_matches[0]["catno"])
        self.assertNotIn("[none]", lab_matches[0]["catno"])
        wilson_credits = [c for c in alb["credits"] if c["name"] == "Steven Wilson"]
        self.assertEqual(len(wilson_credits), 1)

        ar = self.db.get_artist_detail(self.ids["art1"])
        rel_b = [r for r in ar["relations"] if r["target_name"] == "Artista B" and r["relation_type"] == "member"]
        self.assertEqual(len(rel_b), 1)
        self.assertEqual(rel_b[0]["target_artist_id"], self.ids["art2"])

        # Playlist detail returns full facets & rich per-track filter metadata
        pl = self.db.get_playlist_detail(self.ids["pl1"])
        self.assertIn("facets", pl)
        for key in ("genres", "styles", "mb_tags", "countries", "labels", "decades"):
            self.assertIn(key, pl["facets"])
        tr0 = pl["tracks"][0]
        for key in ("genres", "styles", "mb_tags", "countries", "areas", "artist_types", "active_statuses", "label_ids", "secondary_types"):
            self.assertIn(key, tr0)


class TestApiEndpoints(AioHTTPTestCase):
    async def get_application(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "api_test.db"
        app = create_app(db_path=self.db_path)
        _seed_sample_data(app[DB_KEY])
        return app

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self._tmp.cleanup()

    async def test_playlists_includes_saved_tracks_summary(self) -> None:
        resp = await self.client.get("/api/playlists")
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["saved_tracks"]["total_items"], 2)
        self.assertEqual(data["saved_tracks"]["unplayable_count"], 1)

    async def test_saved_tracks_endpoint(self) -> None:
        resp = await self.client.get("/api/saved-tracks?only_unplayable=1")
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["tracks"][0]["spotify_id"], "sp_tr_2")

    async def test_oauth_callback_escapes_html(self) -> None:
        resp = await self.client.get("/callback?error=<script>alert(1)</script>")
        self.assertEqual(resp.status, 200)
        body = await resp.text()
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)

    async def test_invalid_json_returns_400(self) -> None:
        resp = await self.client.post("/api/hygiene/actions/ignore", data="{not-json")
        self.assertEqual(resp.status, 400)
        data = await resp.json()
        self.assertFalse(data["ok"])

    async def test_new_insights_compare_and_similar_endpoints(self) -> None:
        resp = await self.client.get("/api/insights")
        self.assertEqual(resp.status, 200)
        ins = await resp.json()
        self.assertIn("timeline", ins)
        self.assertIn("countries", ins)

        resp = await self.client.get("/api/playlists/compare?left=1&right=saved")
        self.assertEqual(resp.status, 200)
        cmp_data = await resp.json()
        self.assertEqual(len(cmp_data["common"]), 1)

        resp = await self.client.get("/api/artists/1/similar")
        self.assertEqual(resp.status, 200)
        sim = await resp.json()
        self.assertTrue(len(sim["items"]) >= 1)

        # Caminhos Musicais endpoints removed
        resp = await self.client.get("/api/insights/path?from=1&to=2")
        self.assertEqual(resp.status, 404)
        resp = await self.client.get("/api/insights/network/1")
        self.assertEqual(resp.status, 404)

        resp = await self.client.get("/api/artists?styles=MPB&countries=BR&year_min=1970&year_max=1979")
        self.assertEqual(resp.status, 200)
        ar_res = await resp.json()
        self.assertEqual(ar_res["total"], 2)

    async def test_people_filters_and_pagination(self) -> None:
        db = self.app[DB_KEY]
        with db.session() as conn:
            p1 = conn.execute("INSERT INTO people (name, name_norm) VALUES ('Produtor A', 'produtor a')").lastrowid
            p2 = conn.execute("INSERT INTO people (name, name_norm) VALUES ('Engenheiro B', 'engenheiro b')").lastrowid
            conn.execute(
                "INSERT INTO credits (person_id, entity_type, entity_id, role, role_category, source) VALUES (?, 'album', '1', 'Producer', 'Production', 'discogs')",
                (p1,),
            )
            conn.execute(
                "INSERT INTO credits (person_id, entity_type, entity_id, role, role_category, source) VALUES (?, 'album', '2', 'Mastering', 'Engineering', 'discogs')",
                (p2,),
            )

        resp = await self.client.get("/api/people?role=prod&category=Production&styles=MPB&year_min=1970&year_max=1979")
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["name"], "Produtor A")

        # Pagination: limit=1, offset=1
        resp = await self.client.get("/api/people?sort=name_asc&limit=1&offset=1")
        self.assertEqual(resp.status, 200)
        page2 = await resp.json()
        self.assertGreaterEqual(page2["total"], 2)
        self.assertEqual(len(page2["items"]), 1)
        self.assertEqual(page2["offset"], 1)

    async def test_system_shutdown_endpoint(self) -> None:
        resp = await self.client.post("/api/system/shutdown")
        self.assertEqual(resp.status, 200)
        data = await resp.json()
        self.assertTrue(data["ok"])


if __name__ == "__main__":
    unittest.main()
