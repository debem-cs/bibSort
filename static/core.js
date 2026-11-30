/* BibSort — Core State, Utilities, SPA Router, Live Sync SSE & Shared Cards */

const state = {
  facets: null,
  stats: null,
  sync: null,
  filters: {
    scope: 'library',
    q: '',
    year_min: '',
    year_max: '',
    primary_types: [],
    exclude_secondary: [],
    countries: [],
    area: '',
    artist_type: '',
    active_status: '',
    genres: [],
    styles: [],
    mb_tags: [],
    tag_mode: 'OR',
    sort: 'added_desc',
    offset: 0,
    limit: 60,
  },
  artistFilters: {
    scope: 'library',
    q: '',
    year_min: '',
    year_max: '',
    countries: [],
    area: '',
    artist_type: '',
    active_status: '',
    genres: [],
    styles: [],
    mb_tags: [],
    tag_mode: 'OR',
    sort: 'begin_desc',
    offset: 0,
    limit: 60,
  },
  labelFilters: {
    q: '',
    genres: [],
    styles: [],
    mb_tags: [],
    tag_mode: 'OR',
    countries: [],
    year_min: '',
    year_max: '',
    min_albums: '',
    sort: 'albums_desc',
    offset: 0,
    limit: 120,
  },
  peopleFilters: {
    q: '',
    role_category: '',
    role: '',
    genres: [],
    styles: [],
    mb_tags: [],
    tag_mode: 'OR',
    year_min: '',
    year_max: '',
    min_credits: '',
    sort: 'credits_desc',
    offset: 0,
    limit: 120,
  },
  hygiene: {
    tab: 'not_followed',
    nfMode: 'all',
    fwMode: 'all',
    q: '',
    offset: 0,
    selectedArtists: new Set(),
    selectedDupAlbums: new Set(),
  },
};

// ------------------------------------------------------------------
// Utilities
// ------------------------------------------------------------------
function esc(s) {
  if (s === null || s === undefined) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function escJs(s) {
  if (s === null || s === undefined) return '';
  return String(s)
    .replace(/\\/g, '\\\\')
    .replace(/'/g, "\\'")
    .replace(/\r/g, '\\r')
    .replace(/\n/g, '\\n')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtMs(ms) {
  if (!ms) return '—';
  const totalSec = Math.floor(ms / 1000);
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function fmtAlbumDur(ms) {
  if (!ms) return '';
  const mins = Math.round(ms / 60000);
  if (mins < 60) return `${mins} min`;
  return `${Math.floor(mins / 60)}h ${mins % 60}min`;
}

function placeholderIcon(kind) {
  if (kind === 'artist') {
    return `<svg viewBox="0 0 24 24" width="36" height="36" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="8" r="4"/><path d="M5 20c0-3.5 3.1-6 7-6s7 2.5 7 6"/></svg>`;
  }
  if (kind === 'liked') {
    return `<svg viewBox="0 0 24 24" width="36" height="36" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>`;
  }
  if (kind === 'playlist') {
    return `<svg viewBox="0 0 24 24" width="36" height="36" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><line x1="4" y1="7" x2="15" y2="7"/><line x1="4" y1="12" x2="15" y2="12"/><line x1="4" y1="17" x2="11" y2="17"/><circle cx="18" cy="16" r="2.5"/><path d="M20.5 16V8l-3 1"/></svg>`;
  }
  if (kind === 'track') {
    return `<svg viewBox="0 0 24 24" width="36" height="36" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>`;
  }
  return `<svg viewBox="0 0 24 24" width="36" height="36" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/></svg>`;
}

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.add('hidden'), 3000);
}

async function api(path, opts = {}) {
  const resp = await fetch(path, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error || `HTTP ${resp.status}`);
  }
  return data;
}

// ------------------------------------------------------------------
// Routing
// ------------------------------------------------------------------
function navigate(route) {
  window.location.hash = '#' + route;
}

function parseRoute() {
  const hash = (window.location.hash || '#explore').slice(1);
  const parts = hash.split('/');
  const page = parts[0] || 'explore';
  const param = parts.length > 1 ? decodeURIComponent(parts.slice(1).join('/')) : '';
  return { page, param };
}

function setActiveNav(page) {
  document.querySelectorAll('.nav-item').forEach((btn) => {
    const r = btn.dataset.route;
    btn.classList.toggle(
      'active',
      r === page || (page === 'album' && r === 'explore') || ((page === 'playlist' || page === 'saved-tracks') && r === 'playlists')
    );
  });
  const gearBtn = document.getElementById('btnConfigMenu');
  if (gearBtn) {
    gearBtn.classList.toggle('route-active', page === 'settings' || page === 'sync');
  }
}

function toggleConfigMenu(ev) {
  if (ev) ev.stopPropagation();
  const dd = document.getElementById('configDropdown');
  const btn = document.getElementById('btnConfigMenu');
  if (!dd || !btn) return;
  const open = dd.classList.toggle('hidden') === false;
  btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  btn.classList.toggle('open', open);
}

function closeConfigMenu() {
  const dd = document.getElementById('configDropdown');
  const btn = document.getElementById('btnConfigMenu');
  if (!dd || !btn) return;
  dd.classList.add('hidden');
  btn.setAttribute('aria-expanded', 'false');
  btn.classList.remove('open');
}

async function shutdownBibSort() {
  closeConfigMenu();
  if (!confirm('Deseja encerrar o servidor local do BibSort?')) return;
  try {
    await api('/api/system/shutdown', { method: 'POST' });
  } catch {}
  const content = document.getElementById('appContent');
  if (content) {
    content.innerHTML = `
      <div class="empty-state" style="padding:64px 20px;">
        <h2 style="margin:0 0 8px;">BibSort encerrado</h2>
        <div class="section-sub">O servidor local foi desligado com segurança. Você já pode fechar esta aba.</div>
      </div>
    `;
  }
}

document.addEventListener('click', (ev) => {
  const wrap = document.getElementById('configMenuWrap');
  if (wrap && !wrap.contains(ev.target)) {
    closeConfigMenu();
  }
});

document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape') closeConfigMenu();
});

async function renderCurrentRoute() {
  const { page, param } = parseRoute();
  setActiveNav(page);
  closeConfigMenu();
  if (typeof window.aboutInspectorOnRouteChange === 'function') {
    window.aboutInspectorOnRouteChange(page, param);
  }
  const content = document.getElementById('appContent');
  try {
    if (page === 'explore') await renderExplore(content);
    else if (page === 'artists') await renderArtists(content);
    else if (page === 'artist' && param) await renderArtistDetail(content, param);
    else if (page === 'album' && param) await renderAlbumDetail(content, param);
    else if (page === 'track' && param) await renderTrackDetail(content, param);
    else if (page === 'playlists') await renderPlaylists(content);
    else if (page === 'saved-tracks') await renderSavedTracks(content);
    else if (page === 'playlist' && param) await renderPlaylistDetail(content, param);
    else if (page === 'labels') await renderLabels(content);
    else if (page === 'label' && param) await renderLabelDetail(content, param);
    else if (page === 'people') await renderPeople(content);
    else if (page === 'person' && param) await renderPersonDetail(content, param);
    else if (page === 'hygiene') await renderHygiene(content);
    else if (page === 'insights') await renderInsights(content, param);
    else if (page === 'sync') renderSyncMonitor(content);
    else if (page === 'settings') await renderSettings(content);
    else if (page === 'search') await renderSearch(content, param);
    else await renderExplore(content);
  } catch (err) {
    content.innerHTML = `<div class="empty-state">Erro ao carregar página: ${esc(err.message)}</div>`;
  }
}

window.addEventListener('hashchange', renderCurrentRoute);

// ------------------------------------------------------------------
// Sync & Live SSE
// ------------------------------------------------------------------
function initSyncStream() {
  const es = new EventSource('/api/sync/events');
  es.onmessage = (ev) => {
    try {
      const data = JSON.parse(ev.data);
      updateSyncUI(data);
    } catch {}
  };
  es.onerror = () => {
    setTimeout(refreshStats, 5000);
  };
}

async function refreshStats() {
  try {
    const res = await api('/api/stats');
    updateSyncUI({ ...res.sync, stats: res.stats });
  } catch {}
}

function updateSyncUI(data) {
  state.sync = data;
  if (data.stats) state.stats = data.stats;
  const st = state.stats || {};

  const elAlbums = document.getElementById('statAlbums');
  if (elAlbums) elAlbums.textContent = st.albums_library || 0;
  const elArtists = document.getElementById('statArtists');
  if (elArtists) elArtists.textContent = st.artists_followed || 0;
  const topPill = document.getElementById('topStatsPill');
  if (topPill) {
    topPill.textContent = `${st.albums_library || 0} álbuns • ${st.artists_followed || 0} artistas`;
  }

  const mbPct = st.albums_library ? Math.round(((st.albums_enriched_mb || 0) / st.albums_library) * 100) : 0;
  const dgPct = st.albums_library ? Math.round(((st.albums_enriched_dg || 0) / st.albums_library) * 100) : 0;
  const enrichMeta = document.getElementById('syncEnrichMeta');
  if (enrichMeta) enrichMeta.textContent = `Enriquecidos — MB: ${mbPct}% • Discogs: ${dgPct}%`;

  const badge = document.getElementById('syncBadge');
  if (badge) {
    badge.textContent = data.running ? (data.phase || 'Ativo') : (data.phase === 'done' ? 'Concluído' : 'Pronto');
    badge.classList.toggle('running', !!data.running);
  }

  const syncDot = document.getElementById('configSyncDot');
  if (syncDot) syncDot.classList.toggle('hidden', !data.running);

  let pct = 0;
  if (data.phase === 'spotify' && data.sp_albums_total) {
    pct = Math.round(((data.sp_albums_done || 0) / data.sp_albums_total) * 100);
  } else if (data.phase === 'enrich') {
    const tot = (data.mb_total || 0) + (data.dg_total || 0);
    const dn = (data.mb_done || 0) + (data.dg_done || 0);
    pct = tot ? Math.round((dn / tot) * 100) : 0;
  } else if (data.phase === 'done') {
    pct = 100;
  } else {
    pct = Math.round((mbPct + dgPct) / 2);
  }
  const fill = document.getElementById('syncProgressFill');
  if (fill) fill.style.width = `${Math.min(100, pct)}%`;
  const msg = document.getElementById('syncMsg');
  if (msg) msg.textContent = data.message || '';

  const btnAll = document.getElementById('btnSyncAll');
  if (btnAll) btnAll.classList.toggle('hidden', !!data.running);
  const btnEnrich = document.getElementById('btnSyncEnrich');
  if (btnEnrich) btnEnrich.classList.toggle('hidden', !!data.running);
  const btnSp = document.getElementById('btnSyncSp');
  if (btnSp) btnSp.classList.toggle('hidden', !!data.running);
  const btnStop = document.getElementById('btnSyncStop');
  if (btnStop) btnStop.classList.toggle('hidden', !data.running);

  if (typeof window.aboutInspectorOnSyncUpdate === 'function') {
    window.aboutInspectorOnSyncUpdate(data, st);
  }

  if (parseRoute().page === 'sync') {
    const el = document.getElementById('appContent');
    if (el) renderSyncMonitor(el);
  }
}

async function startSync(mode) {
  let payload = {};
  let toastMsg = 'Sincronização completa iniciada!';
  if (mode === true || mode === 'spotify') {
    payload = { spotify_only: true };
    toastMsg = 'Importando biblioteca do Spotify...';
  } else if (mode === 'enrich') {
    payload = { enrich_only: true };
    toastMsg = 'Enriquecendo base local (MusicBrainz + Discogs)...';
  } else {
    payload = { spotify_only: false, enrich_only: false };
  }
  await api('/api/sync/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  showToast(toastMsg);
}

async function stopSync() {
  await api('/api/sync/stop', { method: 'POST' });
  showToast('Pausando sincronização...');
}

function _fmtEta(done, total, startedAt) {
  if (!done || !total || done >= total || !startedAt) return '';
  const elapsed = Math.max(1, Math.floor(Date.now() / 1000) - startedAt);
  const rate = done / elapsed;
  if (rate <= 0) return '';
  const remSec = Math.round((total - done) / rate);
  const mins = Math.floor(remSec / 60);
  const secs = remSec % 60;
  const perMin = Math.round(rate * 60);
  return `${perMin}/min · ~${mins > 0 ? `${mins}m ${secs}s` : `${secs}s`} restantes`;
}

function renderSyncMonitor(container) {
  const s = state.sync || {};
  const st = state.stats || {};
  const mbPct = s.mb_total ? Math.round(((s.mb_done || 0) / s.mb_total) * 100) : 0;
  const dgPct = s.dg_total ? Math.round(((s.dg_done || 0) / s.dg_total) * 100) : 0;
  const spPct = s.sp_albums_total ? Math.round(((s.sp_albums_done || 0) / s.sp_albums_total) * 100) : 0;

  const albMbPct = st.albums_library ? Math.round(((st.albums_enriched_mb || 0) / st.albums_library) * 100) : 0;
  const albDgPct = st.albums_library ? Math.round(((st.albums_enriched_dg || 0) / st.albums_library) * 100) : 0;
  const artLib = st.artists_library || st.artists_followed || 0;
  const artMbPct = artLib ? Math.round(((st.artists_enriched_mb || 0) / artLib) * 100) : 0;
  const artDgPct = artLib ? Math.round(((st.artists_enriched_dg || 0) / artLib) * 100) : 0;

  const logs = [...(s.logs || [])].reverse();

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Acompanhamento da Sincronização</h2>
        <div class="section-sub">${esc(s.message || 'Pronto para sincronizar')}</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        ${
          s.running
            ? `<button class="btn btn-danger btn-sm" onclick="stopSync()">Pausar</button>`
            : `
              <button class="btn btn-primary btn-sm" onclick="startSync('enrich')">▶ Enriquecer DB (MB + Discogs)</button>
              <button class="btn btn-secondary btn-sm" onclick="startSync('all')">Sincronizar Tudo</button>
              <button class="btn btn-ghost btn-sm" onclick="startSync('spotify')">Só Spotify</button>`
        }
      </div>
    </div>

    <div class="metrics-grid" style="margin-bottom:16px;">
      <div class="metric-box">
        <div class="metric-label">Spotify (Biblioteca)</div>
        <div style="font-size:18px; font-weight:700; margin:6px 0 4px;">
          ${s.sp_albums_done || 0} / ${s.sp_albums_total || st.albums_library || 0} álbuns
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${spPct}%"></div></div>
        <div class="section-sub" style="margin-top:6px;">
          Artistas: ${s.sp_artists_done || 0}/${s.sp_artists_total || st.artists_followed || 0} · Playlists: ${st.playlists_total || 0}
        </div>
      </div>

      <div class="metric-box">
        <div class="metric-label">MusicBrainz (1 req/s)</div>
        <div style="font-size:18px; font-weight:700; margin:6px 0 4px;">
          ${s.mb_done || 0} / ${s.mb_total || 0} <span class="section-sub">(${mbPct}%)</span>
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${mbPct}%"></div></div>
        <div class="section-sub" style="margin-top:6px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
          ${esc(s.mb_current || _fmtEta(s.mb_done, s.mb_total, s.started_at) || 'Aguardando')}
          ${s.mb_errors ? ` · <span style="color:var(--amber-text)">${s.mb_errors} erros</span>` : ''}
        </div>
      </div>

      <div class="metric-box">
        <div class="metric-label">Discogs (~55 req/min)</div>
        <div style="font-size:18px; font-weight:700; margin:6px 0 4px;">
          ${s.dg_done || 0} / ${s.dg_total || 0} <span class="section-sub">(${dgPct}%)</span>
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${dgPct}%"></div></div>
        <div class="section-sub" style="margin-top:6px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
          ${esc(s.dg_current || _fmtEta(s.dg_done, s.dg_total, s.started_at) || 'Aguardando')}
          ${s.dg_errors ? ` · <span style="color:var(--amber-text)">${s.dg_errors} erros</span>` : ''}
        </div>
      </div>
    </div>

    <div class="panel-box" style="margin-bottom:16px;">
      <h3 style="margin-top:0;">Cobertura Atual do Banco</h3>
      <div class="metrics-grid">
        <div class="metric-box">
          <div class="metric-label">Álbuns (MusicBrainz)</div>
          <div style="font-weight:700; margin-top:4px;">${st.albums_enriched_mb || 0} / ${st.albums_library || 0} (${albMbPct}%)</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Álbuns (Discogs)</div>
          <div style="font-weight:700; margin-top:4px;">${st.albums_enriched_dg || 0} / ${st.albums_library || 0} (${albDgPct}%)</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Artistas (MusicBrainz)</div>
          <div style="font-weight:700; margin-top:4px;">${st.artists_enriched_mb || 0} / ${artLib} (${artMbPct}%)</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Artistas (Discogs)</div>
          <div style="font-weight:700; margin-top:4px;">${st.artists_enriched_dg || 0} / ${artLib} (${artDgPct}%)</div>
        </div>
      </div>
    </div>

    <div class="panel-box">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <h3 style="margin:0;">Log em Tempo Real (${logs.length})</h3>
        <span class="section-sub">Atualizado automaticamente via SSE</span>
      </div>
      <div class="sync-log-box">
        ${
          logs.length
            ? logs
                .map((l) => {
                  const t = new Date((l.ts || 0) * 1000).toLocaleTimeString('pt-BR');
                  const cls = l.source === 'MB' ? 'tag-mb' : l.source === 'Discogs' ? 'tag-style' : l.source === 'Spotify' ? 'tag-genre' : 'tag-meta';
                  return `<div class="sync-log-line ${l.level === 'error' ? 'sync-log-err' : ''}">
                    <span class="sync-log-ts">${t}</span>
                    <span class="tag-pill ${cls}">${esc(l.source)}</span>
                    <span>${esc(l.text)}</span>
                  </div>`;
                })
                .join('')
            : `<div class="section-sub">Nenhum evento registrado nesta sessão ainda.</div>`
        }
      </div>
    </div>
  `;
}

// ------------------------------------------------------------------
// Reusable Card Builders
// ------------------------------------------------------------------
function albumCardHTML(al) {
  const year = al.original_year || al.spotify_year || '';
  const remasterTip =
    al.original_year && al.spotify_year && al.original_year !== al.spotify_year
      ? `Original: ${al.original_year} (Spotify: ${al.spotify_year})`
      : '';
  const artistsStr = (al.artists || []).map((a) => a.name).join(', ') || 'Artista desconhecido';
  const pills = [];
  (al.styles || []).slice(0, 2).forEach((s) => pills.push(`<span class="tag-pill tag-style">${esc(s)}</span>`));
  if (!pills.length && (al.genres || []).length) {
    pills.push(`<span class="tag-pill tag-genre">${esc(al.genres[0])}</span>`);
  }
  if (al.discogs_rating) {
    pills.push(`<span class="tag-pill tag-amber">Nota ${Number(al.discogs_rating).toFixed(1)}</span>`);
  }

  return `
    <div class="media-card" onclick="navigate('album/${al.id}')">
      <div class="cover-wrap">
        ${al.cover_url ? `<img src="${esc(al.cover_url)}" loading="lazy" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("album")}</div>`}
        ${al.in_library ? `<span class="lib-dot" title="Salvo na sua biblioteca"></span>` : ''}
        ${year ? `<span class="year-badge" title="${esc(remasterTip)}">${esc(year)}</span>` : ''}
      </div>
      <div class="card-title" title="${esc(al.title)}">${esc(al.title)}</div>
      <div class="card-sub" title="${esc(artistsStr)}">${esc(artistsStr)}</div>
      <div class="card-tags">${pills.join('')}</div>
    </div>
  `;
}

function artistCardHTML(ar) {
  const meta = [ar.country, ar.artist_type].filter(Boolean).join(' • ');
  const pills = (ar.tags || []).slice(0, 2).map((t) => `<span class="tag-pill tag-style">${esc(t)}</span>`);
  return `
    <div class="media-card" onclick="navigate('artist/${ar.id}')">
      <div class="cover-wrap circle">
        ${ar.image_url ? `<img src="${esc(ar.image_url)}" loading="lazy" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("artist")}</div>`}
        ${ar.followed ? `<span class="lib-dot" title="Seguido no Spotify"></span>` : ''}
      </div>
      <div class="card-title" title="${esc(ar.name)}">${esc(ar.name)}</div>
      <div class="card-sub">${esc(meta || (ar.album_count ? `${ar.album_count} álbuns` : 'Artista'))}</div>
      <div class="card-tags">${pills.join('')}</div>
    </div>
  `;
}

