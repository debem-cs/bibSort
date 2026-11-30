"""BibSort v3 — Local aiohttp server serving the REST/SSE API and Spotify-inspired UI."""

from __future__ import annotations

import asyncio
import html
import json
import re
import socket
import sys
import threading
import webbrowser
from typing import Any

from aiohttp import web

from clients.discogs import DiscogsClient
from clients.musicbrainz import MusicBrainzClient
from clients.spotify import SpotifyClient
from config import Credentials, DB_PATH, HOST, PORT, STATIC_DIR
from db import Database
from hygiene import HygieneEngine
from sync import SyncEngine


def _split_csv(val: str | None) -> list[str]:
    if not val:
        return []
    return [v.strip() for v in val.split(",") if v.strip()]


@web.middleware
async def api_error_middleware(request: web.Request, handler: Any) -> web.StreamResponse:
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except (json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        if request.path.startswith("/api/"):
            return web.json_response({"ok": False, "error": f"Requisição inválida: {exc}"}, status=400)
        raise
    except Exception as exc:
        if request.path.startswith("/api/"):
            return web.json_response({"ok": False, "error": f"Erro interno: {exc}"}, status=500)
        raise


DB_KEY: web.AppKey[Database] = web.AppKey("db", Database)
SPOTIFY_KEY: web.AppKey[SpotifyClient] = web.AppKey("spotify", SpotifyClient)
MB_KEY: web.AppKey[MusicBrainzClient] = web.AppKey("mb", MusicBrainzClient)
DISCOGS_KEY: web.AppKey[DiscogsClient] = web.AppKey("discogs", DiscogsClient)
ENGINE_KEY: web.AppKey[SyncEngine] = web.AppKey("engine", SyncEngine)
HYGIENE_KEY: web.AppKey[HygieneEngine] = web.AppKey("hygiene", HygieneEngine)
SHUTDOWN_KEY: web.AppKey[asyncio.Event] = web.AppKey("shutdown_event", asyncio.Event)


def create_app(db_path=DB_PATH) -> web.Application:
    creds = Credentials()
    db = Database(db_path)
    spotify = SpotifyClient(creds, db)
    mb = MusicBrainzClient(creds, db)
    discogs = DiscogsClient(creds, db)
    engine = SyncEngine(db, spotify, mb, discogs)
    hygiene = HygieneEngine(db, spotify)

    app = web.Application(middlewares=[api_error_middleware])
    app[DB_KEY] = db
    app[SPOTIFY_KEY] = spotify
    app[MB_KEY] = mb
    app[DISCOGS_KEY] = discogs
    app[ENGINE_KEY] = engine
    app[HYGIENE_KEY] = hygiene

    async def on_cleanup(app_inst: web.Application) -> None:
        engine.stop_sync()
        await spotify.close()
        await mb.close()
        await discogs.close()
        db.close()

    app.on_cleanup.append(on_cleanup)

    # ------------------------------------------------------------------
    # Static / Index
    # ------------------------------------------------------------------
    async def handle_index(_request: web.Request) -> web.StreamResponse:
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        # Bust browser cache automatically using each static file's mtime
        def _bust(m: re.Match[str]) -> str:
            fname = m.group(1)
            fpath = STATIC_DIR / fname
            ver = int(fpath.stat().st_mtime) if fpath.exists() else 0
            return f'/static/{fname}?v={ver}'

        html = re.sub(r'/static/([a-zA-Z0-9._-]+)(?:\?[^"\']*)?', _bust, html)
        return web.Response(
            text=html,
            content_type="text/html",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
        )

    # ------------------------------------------------------------------
    # Stats & Facets
    # ------------------------------------------------------------------
    async def handle_stats(_request: web.Request) -> web.Response:
        stats = await asyncio.to_thread(db.get_stats)
        return web.json_response({"stats": stats, "sync": engine.status})

    async def handle_facets(request: web.Request) -> web.Response:
        scope = request.query.get("scope", "library")
        facets = await asyncio.to_thread(db.get_facets, scope=scope)
        return web.json_response(facets)

    # ------------------------------------------------------------------
    # Albums & Smart Filters
    # ------------------------------------------------------------------
    async def handle_albums(request: web.Request) -> web.Response:
        q = request.query
        params: dict[str, Any] = {
            "scope": q.get("scope", "library"),
            "q": q.get("q", ""),
            "year_min": q.get("year_min"),
            "year_max": q.get("year_max"),
            "primary_types": _split_csv(q.get("primary_types")),
            "exclude_secondary": _split_csv(q.get("exclude_secondary")),
            "include_secondary": _split_csv(q.get("include_secondary")),
            "countries": _split_csv(q.get("countries")),
            "area": q.get("area", ""),
            "artist_type": q.get("artist_type", ""),
            "active_status": q.get("active_status", ""),
            "label_id": q.get("label_id"),
            "person_id": q.get("person_id"),
            "genres": _split_csv(q.get("genres")),
            "styles": _split_csv(q.get("styles")),
            "mb_tags": _split_csv(q.get("mb_tags")),
            "tag_mode": q.get("tag_mode", "OR"),
            "sort": q.get("sort", "added_desc"),
            "limit": q.get("limit", 60),
            "offset": q.get("offset", 0),
        }
        return web.json_response(await asyncio.to_thread(db.query_albums, params))

    async def handle_album_detail(request: web.Request) -> web.Response:
        album_id = int(request.match_info["id"])
        detail = db.get_album_detail(album_id)
        if not detail:
            return web.json_response({"error": "Album not found"}, status=404)
        return web.json_response(detail)

    async def handle_album_enrich(request: web.Request) -> web.Response:
        album_id = int(request.match_info["id"])
        await engine.ensure_album_full_and_enrich(album_id)
        detail = db.get_album_detail(album_id)
        if not detail:
            return web.json_response({"error": "Album not found"}, status=404)
        return web.json_response(detail)

    # ------------------------------------------------------------------
    # Artists
    # ------------------------------------------------------------------
    async def handle_artists(request: web.Request) -> web.Response:
        q = request.query
        params: dict[str, Any] = {
            "scope": q.get("scope", "library"),
            "q": q.get("q", ""),
            "countries": _split_csv(q.get("countries")),
            "area": q.get("area", ""),
            "year_min": q.get("year_min"),
            "year_max": q.get("year_max"),
            "artist_type": q.get("artist_type", ""),
            "active_status": q.get("active_status", ""),
            "label_id": q.get("label_id"),
            "genres": _split_csv(q.get("genres")),
            "styles": _split_csv(q.get("styles")),
            "mb_tags": _split_csv(q.get("mb_tags")),
            "tag_mode": q.get("tag_mode", "OR"),
            "sort": q.get("sort", "begin_desc"),
            "limit": q.get("limit", 60),
            "offset": q.get("offset", 0),
        }
        return web.json_response(await asyncio.to_thread(db.query_artists, params))

    async def handle_artist_detail(request: web.Request) -> web.Response:
        artist_id = int(request.match_info["id"])
        detail = db.get_artist_detail(artist_id)
        if not detail:
            return web.json_response({"error": "Artist not found"}, status=404)
        return web.json_response(detail)

    async def handle_artist_enrich(request: web.Request) -> web.Response:
        artist_id = int(request.match_info["id"])
        await asyncio.gather(
            engine.enrich_artist_mb(artist_id),
            engine.enrich_artist_dg(artist_id),
        )
        detail = db.get_artist_detail(artist_id)
        return web.json_response(detail or {"error": "Artist not found"})

    async def handle_artist_discography(request: web.Request) -> web.Response:
        artist_id = int(request.match_info["id"])
        await engine.load_artist_discography(artist_id)
        detail = db.get_artist_detail(artist_id)
        return web.json_response(detail or {"error": "Artist not found"})

    async def handle_artist_external_credits(request: web.Request) -> web.Response:
        artist_id = int(request.match_info["id"])
        items = await engine.find_artist_external_credits_on_spotify(artist_id)
        return web.json_response({"items": items})

    async def handle_artist_similar(request: web.Request) -> web.Response:
        artist_id = int(request.match_info["id"])
        limit = int(request.query.get("limit", 12))
        items = await asyncio.to_thread(db.get_similar_artists, artist_id, limit=limit)
        return web.json_response({"items": items})

    async def handle_open_related_artist(request: web.Request) -> web.Response:
        body = await request.json()
        name = str(body.get("name") or "").strip()
        mbid = body.get("mbid")
        discogs_id = body.get("discogs_id")
        aid = await engine.open_related_artist_on_demand(
            name=name,
            mbid=str(mbid) if mbid else None,
            discogs_id=int(discogs_id) if discogs_id else None,
        )
        if not aid:
            return web.json_response({"ok": False, "error": "Nome de artista inválido."}, status=400)
        return web.json_response({"ok": True, "artist_id": aid})

    async def handle_artist_manual_match(request: web.Request) -> web.Response:
        artist_id = int(request.match_info["id"])
        body = await request.json()
        ok = await engine.apply_manual_match_and_enrich(
            "artist",
            artist_id,
            mb_input=body.get("mb_input"),
            discogs_input=body.get("discogs_input"),
        )
        if not ok:
            return web.json_response({"ok": False, "error": "Artista não encontrado."}, status=404)
        return web.json_response({"ok": True, "artist": db.get_artist_detail(artist_id)})

    async def handle_album_manual_match(request: web.Request) -> web.Response:
        album_id = int(request.match_info["id"])
        body = await request.json()
        ok = await engine.apply_manual_match_and_enrich(
            "album",
            album_id,
            mb_input=body.get("mb_input"),
            discogs_input=body.get("discogs_input"),
        )
        if not ok:
            return web.json_response({"ok": False, "error": "Álbum não encontrado."}, status=404)
        return web.json_response({"ok": True, "album": db.get_album_detail(album_id)})

    # ------------------------------------------------------------------
    # Tracks & Works (Deep Enrichment + Covers)
    # ------------------------------------------------------------------
    async def handle_track_detail(request: web.Request) -> web.Response:
        track_id = int(request.match_info["id"])
        detail = db.get_track_detail(track_id)
        if not detail:
            return web.json_response({"error": "Track not found"}, status=404)
        return web.json_response(detail)

    async def handle_track_enrich(request: web.Request) -> web.Response:
        track_id = int(request.match_info["id"])
        await engine.enrich_track_deep(track_id)
        detail = db.get_track_detail(track_id)
        return web.json_response(detail or {"error": "Track not found"})

    async def handle_track_covers(request: web.Request) -> web.Response:
        track_id = int(request.match_info["id"])
        await engine.find_work_covers_on_spotify(track_id)
        detail = db.get_track_detail(track_id)
        return web.json_response(detail or {"error": "Track not found"})

    # ------------------------------------------------------------------
    # Labels & People (Credits)
    # ------------------------------------------------------------------
    async def handle_labels(request: web.Request) -> web.Response:
        qp = request.query
        return web.json_response(
            await asyncio.to_thread(
                db.list_labels,
                q=qp.get("q", ""),
                genres=_split_csv(qp.get("genres")),
                styles=_split_csv(qp.get("styles")),
                mb_tags=_split_csv(qp.get("mb_tags")),
                tag_mode=qp.get("tag_mode", "OR"),
                countries=_split_csv(qp.get("countries")),
                year_min=qp.get("year_min"),
                year_max=qp.get("year_max"),
                min_albums=qp.get("min_albums"),
                sort=qp.get("sort", "albums_desc"),
                limit=int(qp.get("limit", 120)),
                offset=int(qp.get("offset", 0)),
            )
        )

    async def handle_label_detail(request: web.Request) -> web.Response:
        lid = int(request.match_info["id"])
        detail = db.get_label_detail(lid)
        if not detail:
            return web.json_response({"error": "Label not found"}, status=404)
        return web.json_response(detail)

    async def handle_people(request: web.Request) -> web.Response:
        q = request.query
        return web.json_response(
            await asyncio.to_thread(
                db.list_people,
                q=q.get("q", ""),
                role_category=q.get("category", ""),
                role=q.get("role", ""),
                genres=_split_csv(q.get("genres")),
                styles=_split_csv(q.get("styles")),
                mb_tags=_split_csv(q.get("mb_tags")),
                tag_mode=q.get("tag_mode", "OR"),
                year_min=q.get("year_min"),
                year_max=q.get("year_max"),
                min_credits=q.get("min_credits"),
                sort=q.get("sort", "credits_desc"),
                limit=min(int(q.get("limit", 120)), 200),
                offset=max(int(q.get("offset", 0)), 0),
            )
        )

    async def handle_person_detail(request: web.Request) -> web.Response:
        pid = int(request.match_info["id"])
        detail = db.get_person_detail(pid)
        if not detail:
            return web.json_response({"error": "Person not found"}, status=404)
        return web.json_response(detail)

    # ------------------------------------------------------------------
    # Global Search & On-Demand External Spotify Entities
    # ------------------------------------------------------------------
    async def handle_search(request: web.Request) -> web.Response:
        q = (request.query.get("q") or "").strip()
        if not q:
            return web.json_response({"local": {}, "spotify": {}})
        local = db.search_local(q)
        sp_data: dict[str, Any] = {}
        if request.query.get("external") == "1":
            raw = await spotify.search(q, types="artist,album", limit=8)
            sp_data = {
                "artists": [
                    {
                        "spotify_id": a["id"],
                        "name": a.get("name"),
                        "image_url": (a.get("images") or [{}])[0].get("url"),
                        "spotify_url": (a.get("external_urls") or {}).get("spotify"),
                    }
                    for a in (raw.get("artists") or {}).get("items") or []
                ],
                "albums": [
                    {
                        "spotify_id": al["id"],
                        "title": al.get("name"),
                        "cover_url": (al.get("images") or [{}])[0].get("url"),
                        "release_date": al.get("release_date"),
                        "artist_names": ", ".join(a.get("name", "") for a in (al.get("artists") or [])),
                    }
                    for al in (raw.get("albums") or {}).get("items") or []
                ],
            }
        return web.json_response({"local": local, "spotify": sp_data})

    async def handle_open_spotify_artist(request: web.Request) -> web.Response:
        sp_id = request.match_info["spotify_id"]
        aid = await engine.open_spotify_artist_on_demand(sp_id, load_discography=True)
        if not aid:
            return web.json_response({"error": "Artist not found on Spotify"}, status=404)
        return web.json_response({"artist_id": aid, "artist": db.get_artist_detail(aid)})

    async def handle_open_spotify_album(request: web.Request) -> web.Response:
        sp_id = request.match_info["spotify_id"]
        sp_alb = await spotify.get_album(sp_id)
        if not sp_alb:
            return web.json_response({"error": "Album not found on Spotify"}, status=404)
        alb_id = db.upsert_album_spotify(sp_alb, in_library=False)
        asyncio.create_task(engine.ensure_album_full_and_enrich(alb_id))
        return web.json_response({"album_id": alb_id, "album": db.get_album_detail(alb_id)})

    # ------------------------------------------------------------------
    # Spotify OAuth PKCE (Write Scopes)
    # ------------------------------------------------------------------
    async def handle_auth_status(request: web.Request) -> web.Response:
        default_redir = f"http://{request.host}/callback"
        return web.json_response(
            {
                "has_write_scopes": spotify.has_write_scopes(),
                "scopes": spotify.get_granted_scopes(),
                "default_redirect_uri": default_redir,
            }
        )

    async def handle_auth_start(request: web.Request) -> web.Response:
        redirect_uri = f"http://{request.host}/callback"
        if request.can_read_body:
            try:
                body = await request.json()
                if body.get("redirect_uri"):
                    redirect_uri = str(body["redirect_uri"]).strip()
            except Exception:
                pass
        auth_url = spotify.build_pkce_auth_url(redirect_uri)
        return web.json_response({"auth_url": auth_url, "redirect_uri": redirect_uri})

    async def handle_oauth_callback(request: web.Request) -> web.Response:
        err = request.query.get("error")
        if err:
            safe_err = html.escape(err)
            return web.Response(
                text=f"<html><body style='background:#121212;color:#fff;font-family:sans-serif;padding:40px'><h2>Autorização cancelada: {safe_err}</h2><a href='/#settings' style='color:#1db954'>Voltar ao BibSort</a></body></html>",
                content_type="text/html",
            )
        code = request.query.get("code", "")
        state = request.query.get("state", "")
        ok, msg = await spotify.exchange_pkce_code(code, state)
        color = "#1db954" if ok else "#e22134"
        safe_msg = html.escape(msg)
        return web.Response(
            text=f"<html><body style='background:#121212;color:#fff;font-family:sans-serif;padding:40px'><h2 style='color:{color}'>{safe_msg}</h2><p>Redirecionando...</p><script>setTimeout(()=>location.href='/#settings',1200)</script><a href='/#settings' style='color:#1db954'>Voltar agora</a></body></html>",
            content_type="text/html",
        )

    # ------------------------------------------------------------------
    # Settings & Credentials Management
    # ------------------------------------------------------------------
    async def handle_get_credentials(request: web.Request) -> web.Response:
        status = creds.get_public_status()
        status["spotify_write_scopes"] = spotify.has_write_scopes()
        status["spotify_scopes"] = spotify.get_granted_scopes()
        status["redirect_uri"] = f"http://{request.host}/callback"
        return web.json_response(status)

    async def handle_save_credentials(request: web.Request) -> web.Response:
        body = await request.json()
        creds.save_user_credentials(
            spotify_client_id=body.get("spotify_client_id"),
            discogs_token=body.get("discogs_token"),
            mb_email=body.get("mb_email"),
        )
        # Reset HTTP sessions so updated User-Agent / Discogs token apply immediately
        await mb.close()
        await discogs.close()
        status = creds.get_public_status()
        status["spotify_write_scopes"] = spotify.has_write_scopes()
        status["redirect_uri"] = f"http://{request.host}/callback"
        return web.json_response({"ok": True, "status": status})

    async def handle_test_credentials(_request: web.Request) -> web.Response:
        results: dict[str, Any] = {}
        # 1. Spotify
        if not creds.spotify_client_id:
            results["spotify"] = {"ok": False, "message": "Client ID não configurado."}
        elif not creds.spotify_refresh_token and not creds.spotify_access_token:
            results["spotify"] = {"ok": False, "message": "Client ID salvo, falta conectar via OAuth."}
        else:
            try:
                me = await spotify._get("/me")
                if me and me.get("id"):
                    results["spotify"] = {"ok": True, "message": f"Conectado como {me.get('display_name') or me.get('id')}"}
                else:
                    results["spotify"] = {"ok": False, "message": "Token inválido ou expirado. Reconecte via OAuth."}
            except Exception as exc:
                results["spotify"] = {"ok": False, "message": str(exc)}

        # 2. Discogs
        if not creds.discogs_token:
            results["discogs"] = {"ok": False, "message": "Token do Discogs não configurado."}
        else:
            try:
                dg_res = await discogs.search_artist("The Beatles")
                if dg_res:
                    results["discogs"] = {"ok": True, "message": "Token válido e respondendo."}
                else:
                    results["discogs"] = {"ok": False, "message": "Sem resposta válida do Discogs."}
            except Exception as exc:
                results["discogs"] = {"ok": False, "message": str(exc)}

        # 3. MusicBrainz
        if not creds.get_public_status()["mb_configured"]:
            results["musicbrainz"] = {"ok": False, "message": "E-mail de contato não configurado."}
        else:
            try:
                mb_res = await mb.lookup_artist("b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d")
                if mb_res and mb_res.get("name"):
                    results["musicbrainz"] = {"ok": True, "message": f"User-Agent aceito ({creds.mb_user_agent})."}
                else:
                    results["musicbrainz"] = {"ok": False, "message": "Falha ao consultar MusicBrainz."}
            except Exception as exc:
                results["musicbrainz"] = {"ok": False, "message": str(exc)}

        return web.json_response(results)

    # ------------------------------------------------------------------
    # Library Hygiene & Audit Endpoints
    # ------------------------------------------------------------------
    async def handle_hygiene_summary(_request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(hygiene.get_summary))

    async def handle_hygiene_scan(request: web.Request) -> web.Response:
        include_tracks = True
        include_playlists = True
        if request.can_read_body:
            try:
                body = await request.json()
                include_tracks = bool(body.get("include_saved_tracks", True))
                include_playlists = bool(body.get("include_playlists", True))
            except Exception:
                pass
        started = engine.start_sync(
            spotify_only=True,
            include_saved_tracks=include_tracks,
            include_playlists=include_playlists,
        )
        return web.json_response({"started": started, "sync": engine.status})

    async def handle_hygiene_duplicates(request: web.Request) -> web.Response:
        inc = request.query.get("include_ignored") == "1"
        return web.json_response({"items": await asyncio.to_thread(hygiene.get_duplicate_albums, include_ignored=inc)})

    async def handle_hygiene_unavail_albums(request: web.Request) -> web.Response:
        inc = request.query.get("include_ignored") == "1"
        return web.json_response({"items": await asyncio.to_thread(hygiene.get_unavailable_albums, include_ignored=inc)})

    async def handle_hygiene_unavail_tracks(_request: web.Request) -> web.Response:
        return web.json_response({"items": await asyncio.to_thread(hygiene.get_unavailable_saved_tracks)})

    async def handle_hygiene_artifacts(request: web.Request) -> web.Response:
        kind = request.match_info["kind"]
        inc = request.query.get("include_ignored") == "1"
        return web.json_response({"kind": kind, "items": hygiene.get_album_artifacts(kind, include_ignored=inc)})

    async def handle_hygiene_dup_artists(_request: web.Request) -> web.Response:
        return web.json_response({"items": hygiene.get_duplicate_artists()})

    async def handle_hygiene_not_followed(request: web.Request) -> web.Response:
        mode = request.query.get("mode", "either")
        q = request.query.get("q", "")
        limit = int(request.query.get("limit", 80))
        offset = int(request.query.get("offset", 0))
        return web.json_response(hygiene.get_not_followed_artists(mode=mode, q=q, limit=limit, offset=offset))

    async def handle_hygiene_followed_no_saved(request: web.Request) -> web.Response:
        mode = request.query.get("mode", "either")
        q = request.query.get("q", "")
        limit = int(request.query.get("limit", 80))
        offset = int(request.query.get("offset", 0))
        return web.json_response(hygiene.get_followed_without_saved(mode=mode, q=q, limit=limit, offset=offset))

    async def handle_hygiene_replacements(request: web.Request) -> web.Response:
        album_id = int(request.match_info["id"])
        items = await hygiene.find_playable_replacement(album_id)
        return web.json_response({"items": items})

    async def handle_hygiene_track_replacements(request: web.Request) -> web.Response:
        track_id = int(request.match_info["id"])
        items = await hygiene.find_playable_track_replacement(track_id)
        return web.json_response({"items": items})

    async def handle_hygiene_follow(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.follow_artists([int(x) for x in body.get("artist_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_unfollow(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.unfollow_artists([int(x) for x in body.get("artist_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_save_albums(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.save_albums([str(x) for x in body.get("spotify_album_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_remove_albums(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.remove_albums([int(x) for x in body.get("album_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_save_tracks(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.save_tracks([str(x) for x in body.get("spotify_track_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_remove_tracks(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.remove_tracks([int(x) for x in body.get("track_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_replace_album(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.replace_album(int(body["old_album_id"]), str(body["new_spotify_album_id"]))
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_replace_track(request: web.Request) -> web.Response:
        body = await request.json()
        res = await hygiene.replace_saved_track(int(body["old_track_id"]), str(body["new_spotify_track_id"]))
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_hygiene_ignore(request: web.Request) -> web.Response:
        body = await request.json()
        hygiene.ignore_item(str(body["category"]), str(body["item_key"]))
        return web.json_response({"ok": True})

    async def handle_hygiene_playlist_issues(_request: web.Request) -> web.Response:
        return web.json_response({"items": hygiene.get_playlist_issues()})

    # ------------------------------------------------------------------
    # Playlists, Saved Tracks & Smart Playlist Creator
    # ------------------------------------------------------------------
    async def handle_playlists(_request: web.Request) -> web.Response:
        items = await asyncio.to_thread(db.list_playlists)
        saved_tracks = await asyncio.to_thread(db.get_saved_tracks_summary)
        return web.json_response({"items": items, "saved_tracks": saved_tracks})

    async def handle_saved_tracks(request: web.Request) -> web.Response:
        q = request.query.get("q", "")
        only_unplayable = request.query.get("only_unplayable") == "1"
        sort = request.query.get("sort", "saved_desc")
        limit = int(request.query.get("limit", 2000))
        offset = int(request.query.get("offset", 0))
        detail = await asyncio.to_thread(
            db.get_saved_tracks_detail,
            q=q,
            only_unplayable=only_unplayable,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        return web.json_response(detail)

    async def handle_saved_tracks_sync(_request: web.Request) -> web.Response:
        await engine.sync_saved_tracks()
        summary = await asyncio.to_thread(db.get_saved_tracks_summary)
        return web.json_response({"ok": True, "saved_tracks": summary})

    async def handle_playlist_detail(request: web.Request) -> web.Response:
        pid = int(request.match_info["id"])
        detail = db.get_playlist_detail(pid)
        if not detail:
            return web.json_response({"error": "Playlist not found"}, status=404)
        return web.json_response(detail)

    async def handle_playlists_sync(_request: web.Request) -> web.Response:
        count = await engine.sync_playlists()
        return web.json_response({"ok": True, "synced": count, "items": db.list_playlists()})

    async def handle_playlist_remove_items(request: web.Request) -> web.Response:
        pid = int(request.match_info["id"])
        body = await request.json()
        res = await hygiene.remove_playlist_tracks(pid, [str(x) for x in body.get("spotify_track_ids", [])])
        return web.json_response(res, status=200 if res["ok"] else 400)

    async def handle_playlist_compare(request: web.Request) -> web.Response:
        left_ref = (request.query.get("left") or "").strip()
        right_ref = (request.query.get("right") or "").strip()
        if not left_ref or not right_ref:
            return web.json_response({"ok": False, "error": "Informe as duas playlists para comparar."}, status=400)
        res = await asyncio.to_thread(db.compare_playlists, left_ref, right_ref)
        if not res:
            return web.json_response({"ok": False, "error": "Playlist não encontrada."}, status=404)
        return web.json_response(res)

    async def handle_playlist_preview_smart(request: web.Request) -> web.Response:
        body = await request.json()
        tracks = db.collect_tracks_for_smart_playlist(
            source_type=body.get("source_type", "filters"),
            filters=body.get("filters"),
            entity_id=body.get("entity_id"),
            strategy=body.get("strategy", "all"),
            per_album=int(body.get("per_album", 2)),
            shuffle=bool(body.get("shuffle", False)),
            max_tracks=int(body.get("max_tracks", 100)),
            track_spotify_ids=body.get("track_spotify_ids"),
        )
        return web.json_response(
            {
                "count": len(tracks),
                "duration_ms": sum(t.get("duration_ms") or 0 for t in tracks),
                "sample": tracks[:10],
            }
        )

    async def handle_playlist_create_smart(request: web.Request) -> web.Response:
        body = await request.json()
        tracks = db.collect_tracks_for_smart_playlist(
            source_type=body.get("source_type", "filters"),
            filters=body.get("filters"),
            entity_id=body.get("entity_id"),
            strategy=body.get("strategy", "all"),
            per_album=int(body.get("per_album", 2)),
            shuffle=bool(body.get("shuffle", False)),
            max_tracks=int(body.get("max_tracks", 100)),
            track_spotify_ids=body.get("track_spotify_ids"),
        )
        if not tracks:
            return web.json_response({"ok": False, "error": "Nenhuma faixa encontrada para criar a playlist."}, status=400)

        uris = [f"spotify:track:{t['spotify_id']}" for t in tracks]
        target_pl_id = body.get("target_playlist_id")

        if target_pl_id:
            with db.session() as conn:
                row = conn.execute("SELECT id, spotify_id, spotify_url FROM playlists WHERE id=?", (int(target_pl_id),)).fetchone()
            if not row:
                return web.json_response({"ok": False, "error": "Playlist de destino não encontrada."}, status=404)
            sp_pl_id = row["spotify_id"]
            local_pl_id = int(row["id"])
            sp_url = row["spotify_url"]
        else:
            name = (body.get("name") or "").strip() or "BibSort Smart Playlist"
            desc = (body.get("description") or "").strip()
            public = bool(body.get("public", False))
            created, err = await spotify.create_playlist(name=name, description=desc, public=public)
            if not created:
                return web.json_response({"ok": False, "error": err}, status=400)
            uid = await spotify.get_current_user_id()
            local_pl_id, _ = db.upsert_playlist_spotify(created, current_user_id=uid)
            sp_pl_id = created["id"]
            sp_url = (created.get("external_urls") or {}).get("spotify")

        ok, err = await spotify.add_playlist_items(sp_pl_id, uris)
        if not ok:
            return web.json_response({"ok": False, "error": err}, status=400)

        # Sync the updated playlist items into local DB
        raw_items = await spotify.get_playlist_items(sp_pl_id)
        db.replace_playlist_tracks(local_pl_id, raw_items)
        return web.json_response(
            {"ok": True, "playlist_id": local_pl_id, "spotify_url": sp_url, "tracks_added": len(uris)}
        )

    # ------------------------------------------------------------------
    # Sync Control & SSE Progress Stream
    # ------------------------------------------------------------------
    async def handle_sync_start(request: web.Request) -> web.Response:
        spotify_only = False
        include_saved_tracks = False
        enrich_only = False
        if request.can_read_body:
            try:
                body = await request.json()
                spotify_only = bool(body.get("spotify_only", False))
                include_saved_tracks = bool(body.get("include_saved_tracks", False))
                enrich_only = bool(body.get("enrich_only", False))
            except Exception:
                pass
        started = engine.start_sync(
            spotify_only=spotify_only,
            include_saved_tracks=include_saved_tracks,
            enrich_only=enrich_only,
        )
        return web.json_response({"started": started, "sync": engine.status})

    async def handle_sync_stop(_request: web.Request) -> web.Response:
        engine.stop_sync()
        return web.json_response({"stopped": True, "sync": engine.status})

    async def handle_sync_enrich_scope(request: web.Request) -> web.Response:
        body = await request.json()
        scope_type = str(body.get("scope_type") or "").strip()
        entity_id = body.get("entity_id")
        label = str(body.get("label") or scope_type)
        started = engine.start_priority_enrich(
            scope_type=scope_type,
            entity_id=int(entity_id) if entity_id else None,
            label=label,
        )
        if not started:
            return web.json_response(
                {"started": False, "error": "Já existe uma sincronização em andamento ou nenhum álbum pendente.", "sync": engine.status},
                status=409,
            )
        return web.json_response({"started": True, "sync": engine.status})

    # ------------------------------------------------------------------
    # Library Insights (Geography, Timeline)
    # ------------------------------------------------------------------
    async def handle_insights(_request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(db.get_library_insights))

    async def handle_sync_events(request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            status=200,
            reason="OK",
            headers={
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
        await resp.prepare(request)
        q = engine.subscribe()
        try:
            init_payload = {**engine.status, "stats": db.get_stats()}
            await resp.write(f"data: {json.dumps(init_payload, ensure_ascii=False)}\n\n".encode("utf-8"))
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20.0)
                    await resp.write(f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode("utf-8"))
                except asyncio.TimeoutError:
                    await resp.write(b": keepalive\n\n")
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            engine.unsubscribe(q)
        return resp

    async def _no_cache_static(request: web.Request, response: web.StreamResponse) -> None:
        if request.path == "/" or request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"

    app.on_response_prepare.append(_no_cache_static)

    # Routes
    app.router.add_get("/", handle_index)
    app.router.add_static("/static", STATIC_DIR, show_index=False)
    app.router.add_get("/api/stats", handle_stats)
    app.router.add_get("/api/facets", handle_facets)
    app.router.add_get("/api/albums", handle_albums)
    app.router.add_get("/api/albums/{id:\\d+}", handle_album_detail)
    app.router.add_post("/api/albums/{id:\\d+}/enrich", handle_album_enrich)
    app.router.add_post("/api/albums/{id:\\d+}/match", handle_album_manual_match)
    app.router.add_get("/api/artists", handle_artists)
    app.router.add_get("/api/artists/{id:\\d+}", handle_artist_detail)
    app.router.add_get("/api/artists/{id:\\d+}/similar", handle_artist_similar)
    app.router.add_post("/api/artists/{id:\\d+}/enrich", handle_artist_enrich)
    app.router.add_post("/api/artists/{id:\\d+}/match", handle_artist_manual_match)
    app.router.add_post("/api/artists/{id:\\d+}/discography", handle_artist_discography)
    app.router.add_post("/api/artists/{id:\\d+}/external-credits", handle_artist_external_credits)
    app.router.add_post("/api/artists/open-related", handle_open_related_artist)
    app.router.add_get("/api/tracks/{id:\\d+}", handle_track_detail)
    app.router.add_post("/api/tracks/{id:\\d+}/enrich", handle_track_enrich)
    app.router.add_post("/api/tracks/{id:\\d+}/covers", handle_track_covers)
    app.router.add_get("/api/labels", handle_labels)
    app.router.add_get("/api/labels/{id:\\d+}", handle_label_detail)
    app.router.add_get("/api/people", handle_people)
    app.router.add_get("/api/people/{id:\\d+}", handle_person_detail)
    app.router.add_get("/api/search", handle_search)
    app.router.add_post("/api/spotify/open-artist/{spotify_id}", handle_open_spotify_artist)
    app.router.add_post("/api/spotify/open-album/{spotify_id}", handle_open_spotify_album)
    app.router.add_post("/api/sync/start", handle_sync_start)
    app.router.add_post("/api/sync/stop", handle_sync_stop)
    app.router.add_post("/api/sync/enrich-scope", handle_sync_enrich_scope)
    app.router.add_get("/api/sync/events", handle_sync_events)
    app.router.add_get("/api/insights", handle_insights)
    app.router.add_get("/api/auth/spotify/status", handle_auth_status)
    app.router.add_post("/api/auth/spotify/start", handle_auth_start)
    app.router.add_get("/callback", handle_oauth_callback)
    app.router.add_get("/api/hygiene/summary", handle_hygiene_summary)
    app.router.add_post("/api/hygiene/scan", handle_hygiene_scan)
    app.router.add_get("/api/hygiene/duplicates", handle_hygiene_duplicates)
    app.router.add_get("/api/hygiene/unavailable-albums", handle_hygiene_unavail_albums)
    app.router.add_get("/api/hygiene/unavailable-tracks", handle_hygiene_unavail_tracks)
    app.router.add_get("/api/hygiene/artifacts/{kind}", handle_hygiene_artifacts)
    app.router.add_get("/api/hygiene/duplicate-artists", handle_hygiene_dup_artists)
    app.router.add_get("/api/hygiene/not-followed", handle_hygiene_not_followed)
    app.router.add_get("/api/hygiene/followed-without-saved", handle_hygiene_followed_no_saved)
    app.router.add_get("/api/hygiene/albums/{id:\\d+}/replacements", handle_hygiene_replacements)
    app.router.add_get("/api/hygiene/tracks/{id:\\d+}/replacements", handle_hygiene_track_replacements)
    app.router.add_post("/api/hygiene/actions/follow-artists", handle_hygiene_follow)
    app.router.add_post("/api/hygiene/actions/unfollow-artists", handle_hygiene_unfollow)
    app.router.add_post("/api/hygiene/actions/save-albums", handle_hygiene_save_albums)
    app.router.add_post("/api/hygiene/actions/remove-albums", handle_hygiene_remove_albums)
    app.router.add_post("/api/hygiene/actions/save-tracks", handle_hygiene_save_tracks)
    app.router.add_post("/api/hygiene/actions/remove-tracks", handle_hygiene_remove_tracks)
    app.router.add_post("/api/hygiene/actions/replace-album", handle_hygiene_replace_album)
    app.router.add_post("/api/hygiene/actions/replace-track", handle_hygiene_replace_track)
    app.router.add_post("/api/hygiene/actions/ignore", handle_hygiene_ignore)
    app.router.add_get("/api/hygiene/playlist-issues", handle_hygiene_playlist_issues)
    app.router.add_get("/api/playlists", handle_playlists)
    app.router.add_get("/api/playlists/compare", handle_playlist_compare)
    app.router.add_get("/api/saved-tracks", handle_saved_tracks)
    app.router.add_post("/api/saved-tracks/sync", handle_saved_tracks_sync)
    app.router.add_get("/api/playlists/{id:\\d+}", handle_playlist_detail)
    app.router.add_post("/api/playlists/sync", handle_playlists_sync)
    app.router.add_post("/api/playlists/{id:\\d+}/remove-items", handle_playlist_remove_items)
    app.router.add_post("/api/playlists/preview-smart", handle_playlist_preview_smart)
    app.router.add_post("/api/playlists/create-smart", handle_playlist_create_smart)
    async def handle_system_shutdown(request: web.Request) -> web.Response:
        engine.stop_sync()
        ev = request.app.get(SHUTDOWN_KEY)
        if ev is not None:
            loop = asyncio.get_running_loop()
            loop.call_later(0.2, ev.set)
        return web.json_response({"ok": True})

    app.router.add_get("/api/settings/credentials", handle_get_credentials)
    app.router.add_post("/api/settings/credentials", handle_save_credentials)
    app.router.add_post("/api/settings/test", handle_test_credentials)
    app.router.add_post("/api/system/shutdown", handle_system_shutdown)

    return app


def _is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.35)
        return sock.connect_ex((host, port)) == 0


async def _run_server(app: web.Application, host: str, port: int, open_browser: bool) -> None:
    shutdown_event = asyncio.Event()
    app[SHUTDOWN_KEY] = shutdown_event
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()

    url = f"http://{host}:{port}"
    print(f"BibSort v3 rodando em {url} (Ctrl+C ou menu Configurações → Encerrar)")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        await shutdown_event.wait()
    finally:
        await runner.cleanup()


def main() -> None:
    url = f"http://{HOST}:{PORT}"
    open_browser = "--no-browser" not in sys.argv

    # If another BibSort instance is already listening on HOST:PORT, just open it instead of crashing.
    if _is_port_in_use(HOST, PORT):
        print(f"BibSort já está em execução em {url}")
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        return

    app = create_app()
    try:
        asyncio.run(_run_server(app, HOST, PORT, open_browser))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
