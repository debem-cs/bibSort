/* BibSort v3 — Frontend SPA (Spotify-inspired UI) */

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
    sort: 'name_asc',
    offset: 0,
    limit: 60,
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
}

async function renderCurrentRoute() {
  const { page, param } = parseRoute();
  setActiveNav(page);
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

  document.getElementById('statAlbums').textContent = st.albums_library || 0;
  document.getElementById('statArtists').textContent = st.artists_followed || 0;
  document.getElementById('topStatsPill').textContent =
    `${st.albums_library || 0} álbuns • ${st.artists_followed || 0} artistas seguidos`;

  const mbPct = st.albums_library ? Math.round(((st.albums_enriched_mb || 0) / st.albums_library) * 100) : 0;
  const dgPct = st.albums_library ? Math.round(((st.albums_enriched_dg || 0) / st.albums_library) * 100) : 0;
  document.getElementById('syncEnrichMeta').textContent = `Enriquecidos — MB: ${mbPct}% • Discogs: ${dgPct}%`;

  const badge = document.getElementById('syncBadge');
  badge.textContent = data.running ? (data.phase || 'Ativo') : (data.phase === 'done' ? 'Concluído' : 'Pronto');
  badge.classList.toggle('running', !!data.running);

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
  document.getElementById('syncProgressFill').style.width = `${Math.min(100, pct)}%`;
  document.getElementById('syncMsg').textContent = data.message || '';

  document.getElementById('btnSyncAll').classList.toggle('hidden', !!data.running);
  const btnEnrich = document.getElementById('btnSyncEnrich');
  if (btnEnrich) btnEnrich.classList.toggle('hidden', !!data.running);
  document.getElementById('btnSyncSp').classList.toggle('hidden', !!data.running);
  document.getElementById('btnSyncStop').classList.toggle('hidden', !data.running);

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

// ------------------------------------------------------------------
// View 1: Explore & Smart Filters
// ------------------------------------------------------------------
async function loadFacets() {
  state.facets = await api(`/api/facets?scope=${encodeURIComponent(state.filters.scope)}`);
}

function buildAlbumQueryString() {
  const f = state.filters;
  const p = new URLSearchParams();
  p.set('scope', f.scope);
  if (f.q) p.set('q', f.q);
  if (f.year_min) p.set('year_min', f.year_min);
  if (f.year_max) p.set('year_max', f.year_max);
  if (f.primary_types.length) p.set('primary_types', f.primary_types.join(','));
  if (f.exclude_secondary.length) p.set('exclude_secondary', f.exclude_secondary.join(','));
  if (f.countries.length) p.set('countries', f.countries.join(','));
  if (f.area) p.set('area', f.area);
  if (f.artist_type) p.set('artist_type', f.artist_type);
  if (f.active_status) p.set('active_status', f.active_status);
  if (f.genres.length) p.set('genres', f.genres.join(','));
  if (f.styles.length) p.set('styles', f.styles.join(','));
  if (f.mb_tags.length) p.set('mb_tags', f.mb_tags.join(','));
  p.set('tag_mode', f.tag_mode);
  p.set('sort', f.sort);
  p.set('limit', f.limit);
  p.set('offset', f.offset);
  return p.toString();
}

async function renderExplore(container) {
  await loadFacets();
  const f = state.filters;
  const facets = state.facets || { genres: [], styles: [], mb_tags: [], countries: [], labels: [] };
  const data = await api(`/api/albums?${buildAlbumQueryString()}`);

  const decades = [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];
  const primaryOpts = ['Album', 'EP', 'Single'];
  const excludeOpts = ['Live', 'Compilation', 'Soundtrack', 'Remix'];

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Álbuns <span class="section-sub">(${data.total})</span></h2>
        <div class="section-sub">Combine gêneros/estilos (Discogs), época original, país/cidade e tags (MusicBrainz) sobre sua biblioteca do Spotify.</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" onclick="spinRandomAlbum()" title="Sortear um álbum respeitando os filtros ativos">↻ O que ouvir agora</button>
        <button class="btn btn-primary btn-sm" onclick="openSmartPlaylistModal('filters', null, 'Playlist dos Filtros')">+ Criar Playlist</button>
        <button class="btn btn-ghost btn-sm" onclick="resetFilters()">Limpar filtros</button>
      </div>
    </div>

    <div class="filter-panel">
      <div class="filter-row">
        <div class="filter-group">
          <label>Escopo</label>
          <select onchange="updateFilter('scope', this.value)">
            <option value="library" ${f.scope === 'library' ? 'selected' : ''}>Minha Biblioteca</option>
            <option value="all" ${f.scope === 'all' ? 'selected' : ''}>Tudo no Cache</option>
          </select>
        </div>
        <div class="filter-group" style="flex:1; min-width:180px;">
          <label>Filtrar por texto</label>
          <input type="text" value="${esc(f.q)}" placeholder="Álbum ou artista..." onchange="updateFilter('q', this.value)" />
        </div>
        <div class="filter-group" style="min-width:95px;">
          <label>Ano mín.</label>
          <input type="number" value="${esc(f.year_min)}" placeholder="${facets.min_year}" onchange="updateFilter('year_min', this.value)" />
        </div>
        <div class="filter-group" style="min-width:95px;">
          <label>Ano máx.</label>
          <input type="number" value="${esc(f.year_max)}" placeholder="${facets.max_year}" onchange="updateFilter('year_max', this.value)" />
        </div>
        <div class="filter-group">
          <label>País (Artista)</label>
          <select onchange="addFilterArray('countries', this.value)">
            <option value="">+ Adicionar país...</option>
            ${facets.countries.map((c) => `<option value="${esc(c.code)}">${esc(c.code)} (${c.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Cidade / Área</label>
          <input type="text" value="${esc(f.area)}" placeholder="Ex: London, Rio..." onchange="updateFilter('area', this.value)" />
        </div>
        <div class="filter-group">
          <label>Ordenar por</label>
          <select onchange="updateFilter('sort', this.value)">
            <option value="added_desc" ${f.sort === 'added_desc' ? 'selected' : ''}>Adicionados recentemente</option>
            <option value="year_desc" ${f.sort === 'year_desc' ? 'selected' : ''}>Época original (novos → antigos)</option>
            <option value="year_asc" ${f.sort === 'year_asc' ? 'selected' : ''}>Época original (antigos → novos)</option>
            <option value="rating_desc" ${f.sort === 'rating_desc' ? 'selected' : ''}>Maior nota Discogs</option>
            <option value="want_desc" ${f.sort === 'want_desc' ? 'selected' : ''}>Mais procurados (Want)</option>
            <option value="have_desc" ${f.sort === 'have_desc' ? 'selected' : ''}>Mais colecionados (Have)</option>
            <option value="title_asc" ${f.sort === 'title_asc' ? 'selected' : ''}>Título (A–Z)</option>
          </select>
        </div>
      </div>

      <div class="filter-row">
        <div class="filter-group">
          <label>Gênero (Discogs)</label>
          <select onchange="addFilterArray('genres', this.value)">
            <option value="">+ Selecionar gênero...</option>
            ${facets.genres.map((g) => `<option value="${esc(g.name)}">${esc(g.name)} (${g.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Estilo (Discogs)</label>
          <select onchange="addFilterArray('styles', this.value)">
            <option value="">+ Selecionar estilo...</option>
            ${facets.styles.map((s) => `<option value="${esc(s.name)}">${esc(s.name)} (${s.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Tag (MusicBrainz)</label>
          <select onchange="addFilterArray('mb_tags', this.value)">
            <option value="">+ Selecionar tag...</option>
            ${facets.mb_tags.map((t) => `<option value="${esc(t.name)}">${esc(t.name)} (${t.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group" style="min-width:105px;">
          <label>Lógica Tags</label>
          <select onchange="updateFilter('tag_mode', this.value)">
            <option value="OR" ${f.tag_mode === 'OR' ? 'selected' : ''}>Qualquer (OU)</option>
            <option value="AND" ${f.tag_mode === 'AND' ? 'selected' : ''}>Todos (E)</option>
          </select>
        </div>
        <div class="filter-group" style="min-width:120px;">
          <label>Tipo Artista</label>
          <select onchange="updateFilter('artist_type', this.value)">
            <option value="">Todos</option>
            <option value="Group" ${f.artist_type === 'Group' ? 'selected' : ''}>Banda / Grupo</option>
            <option value="Person" ${f.artist_type === 'Person' ? 'selected' : ''}>Artista Solo</option>
          </select>
        </div>
        <div class="filter-group" style="min-width:115px;">
          <label>Atividade</label>
          <select onchange="updateFilter('active_status', this.value)">
            <option value="">Todos</option>
            <option value="active" ${f.active_status === 'active' ? 'selected' : ''}>Ativos</option>
            <option value="ended" ${f.active_status === 'ended' ? 'selected' : ''}>Encerrados</option>
          </select>
        </div>
      </div>

      <div class="chip-bar">
        <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin-right:4px;">DÉCADAS:</span>
        ${decades
          .map((d) => {
            const active = String(f.year_min) === String(d) && String(f.year_max) === String(d + 9);
            return `<span class="chip ${active ? 'active' : ''}" onclick="setDecade(${d})">${d}s</span>`;
          })
          .join('')}
        <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin:0 4px 0 12px;">TIPO:</span>
        ${primaryOpts
          .map((t) => `<span class="chip ${f.primary_types.includes(t) ? 'active' : ''}" onclick="toggleFilterArray('primary_types','${t}')">${t}</span>`)
          .join('')}
        <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin:0 4px 0 12px;">EXCLUIR:</span>
        ${excludeOpts
          .map((t) => `<span class="chip exclude ${f.exclude_secondary.includes(t) ? 'active' : ''}" onclick="toggleFilterArray('exclude_secondary','${t}')">Sem ${t}</span>`)
          .join('')}
      </div>

      ${renderActiveFilterChips()}
    </div>

    <div class="section-head">
      <h2>Álbuns <span class="section-sub">(${data.total} encontrados)</span></h2>
      <div style="display:flex; gap:8px;">
        ${f.offset > 0 ? `<button class="btn btn-secondary btn-sm" onclick="pageAlbums(-1)">← Anterior</button>` : ''}
        ${f.offset + f.limit < data.total ? `<button class="btn btn-secondary btn-sm" onclick="pageAlbums(1)">Próxima →</button>` : ''}
      </div>
    </div>

    ${
      data.items.length
        ? `<div class="card-grid">${data.items.map(albumCardHTML).join('')}</div>`
        : `<div class="empty-state">
            <p>Nenhum álbum encontrado com esses filtros.</p>
            ${(state.stats?.albums_library || 0) === 0 ? `<button class="btn btn-primary" onclick="startSync(false)">Sincronizar minha biblioteca do Spotify</button>` : ''}
          </div>`
    }
  `;
}

function renderActiveFilterChips() {
  const f = state.filters;
  const chips = [];
  f.genres.forEach((v) => chips.push(`<span class="tag-pill tag-genre" onclick="toggleFilterArray('genres','${escJs(v)}')">Gênero: ${esc(v)} ×</span>`));
  f.styles.forEach((v) => chips.push(`<span class="tag-pill tag-style" onclick="toggleFilterArray('styles','${escJs(v)}')">Estilo: ${esc(v)} ×</span>`));
  f.mb_tags.forEach((v) => chips.push(`<span class="tag-pill tag-mb" onclick="toggleFilterArray('mb_tags','${escJs(v)}')">Tag: ${esc(v)} ×</span>`));
  f.countries.forEach((v) => chips.push(`<span class="tag-pill tag-amber" onclick="toggleFilterArray('countries','${escJs(v)}')">País: ${esc(v)} ×</span>`));
  if (!chips.length) return '';
  return `<div class="chip-bar" style="padding-top:4px; border-top:1px solid var(--border);">${chips.join('')}</div>`;
}

function updateFilter(key, val) {
  state.filters[key] = val;
  state.filters.offset = 0;
  renderCurrentRoute();
}

function addFilterArray(key, val) {
  if (!val) return;
  if (!state.filters[key].includes(val)) state.filters[key].push(val);
  state.filters.offset = 0;
  renderCurrentRoute();
}

function toggleFilterArray(key, val) {
  const arr = state.filters[key];
  const idx = arr.indexOf(val);
  if (idx >= 0) arr.splice(idx, 1);
  else arr.push(val);
  state.filters.offset = 0;
  renderCurrentRoute();
}

function setDecade(d) {
  if (String(state.filters.year_min) === String(d) && String(state.filters.year_max) === String(d + 9)) {
    state.filters.year_min = '';
    state.filters.year_max = '';
  } else {
    state.filters.year_min = String(d);
    state.filters.year_max = String(d + 9);
  }
  state.filters.offset = 0;
  renderCurrentRoute();
}

async function spinRandomAlbum() {
  try {
    const baseQs = new URLSearchParams(buildAlbumQueryString());
    baseQs.set('limit', '1');
    baseQs.set('offset', '0');
    const first = await api(`/api/albums?${baseQs.toString()}`);
    if (!first.total) {
      showToast('Nenhum álbum corresponde aos filtros ativos.');
      return;
    }
    const randOffset = Math.floor(Math.random() * first.total);
    baseQs.set('offset', String(randOffset));
    const pick = await api(`/api/albums?${baseQs.toString()}`);
    const alb = (pick.items || [])[0];
    if (alb) {
      showToast(`Sorteado: ${alb.title}`);
      navigate(`album/${alb.id}`);
    }
  } catch (err) {
    showToast(`Erro ao sortear álbum: ${err.message}`);
  }
}

function resetFilters() {
  state.filters = {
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
  };
  renderCurrentRoute();
}

function pageAlbums(dir) {
  state.filters.offset = Math.max(0, state.filters.offset + dir * state.filters.limit);
  renderCurrentRoute();
  document.getElementById('appContent').scrollTop = 0;
}

function jumpToTagFilter(field, val) {
  resetFilters();
  state.filters[field] = [val];
  navigate('explore');
}

// ------------------------------------------------------------------
// View 2: Artists Explorer & Smart Filters
// ------------------------------------------------------------------
function buildArtistQueryString() {
  const f = state.artistFilters;
  const p = new URLSearchParams();
  p.set('scope', f.scope);
  if (f.q) p.set('q', f.q);
  if (f.year_min) p.set('year_min', f.year_min);
  if (f.year_max) p.set('year_max', f.year_max);
  if (f.countries.length) p.set('countries', f.countries.join(','));
  if (f.area) p.set('area', f.area);
  if (f.artist_type) p.set('artist_type', f.artist_type);
  if (f.active_status) p.set('active_status', f.active_status);
  if (f.genres.length) p.set('genres', f.genres.join(','));
  if (f.styles.length) p.set('styles', f.styles.join(','));
  if (f.mb_tags.length) p.set('mb_tags', f.mb_tags.join(','));
  p.set('tag_mode', f.tag_mode || 'OR');
  p.set('sort', f.sort);
  p.set('limit', f.limit);
  p.set('offset', f.offset);
  return p.toString();
}

function updateArtistFilter(key, val) {
  state.artistFilters[key] = val;
  state.artistFilters.offset = 0;
  renderCurrentRoute();
}

function toggleArtistFilterArray(key, val) {
  if (!val) return;
  const arr = state.artistFilters[key];
  const idx = arr.indexOf(val);
  if (idx >= 0) arr.splice(idx, 1);
  else arr.push(val);
  state.artistFilters.offset = 0;
  renderCurrentRoute();
}

function setArtistDecade(dec) {
  const f = state.artistFilters;
  if (Number(f.year_min) === dec && Number(f.year_max) === dec + 9) {
    f.year_min = '';
    f.year_max = '';
  } else {
    f.year_min = String(dec);
    f.year_max = String(dec + 9);
  }
  f.offset = 0;
  renderCurrentRoute();
}

function resetArtistFilters() {
  state.artistFilters = {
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
    sort: 'name_asc',
    offset: 0,
    limit: 60,
  };
  renderCurrentRoute();
}

async function spinRandomArtist() {
  try {
    const qs = new URLSearchParams(buildArtistQueryString());
    qs.set('limit', '1');
    qs.set('offset', '0');
    const first = await api(`/api/artists?${qs.toString()}`);
    if (!first.total) {
      showToast('Nenhum artista corresponde aos filtros ativos.');
      return;
    }
    qs.set('offset', String(Math.floor(Math.random() * first.total)));
    const pick = await api(`/api/artists?${qs.toString()}`);
    const ar = (pick.items || [])[0];
    if (ar) {
      showToast(`Sorteado: ${ar.name}`);
      navigate(`artist/${ar.id}`);
    }
  } catch (err) {
    showToast(`Erro ao sortear artista: ${err.message}`);
  }
}

async function renderArtists(container) {
  await loadFacets();
  const f = state.artistFilters;
  const facets = state.facets || { genres: [], styles: [], mb_tags: [], countries: [] };
  const data = await api(`/api/artists?${buildArtistQueryString()}`);
  const decades = [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];

  const chips = [];
  f.genres.forEach((v) => chips.push(`<span class="tag-pill tag-genre" onclick="toggleArtistFilterArray('genres','${escJs(v)}')">Gênero: ${esc(v)} ×</span>`));
  f.styles.forEach((v) => chips.push(`<span class="tag-pill tag-style" onclick="toggleArtistFilterArray('styles','${escJs(v)}')">Estilo: ${esc(v)} ×</span>`));
  f.mb_tags.forEach((v) => chips.push(`<span class="tag-pill tag-mb" onclick="toggleArtistFilterArray('mb_tags','${escJs(v)}')">Tag: ${esc(v)} ×</span>`));
  f.countries.forEach((v) => chips.push(`<span class="tag-pill tag-amber" onclick="toggleArtistFilterArray('countries','${escJs(v)}')">País: ${esc(v)} ×</span>`));

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Artistas <span class="section-sub">(${data.total})</span></h2>
        <div class="section-sub">Combine países, cidades, gêneros/estilos (Discogs), tags (MusicBrainz), tipo e período de atividade.</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" onclick="spinRandomArtist()" title="Sortear um artista respeitando os filtros ativos">↻ Artista aleatório</button>
        <button class="btn btn-ghost btn-sm" onclick="resetArtistFilters()">Limpar filtros</button>
      </div>
    </div>

    <div class="filter-panel">
      <div class="filter-row">
        <div class="filter-group">
          <label>Escopo</label>
          <select onchange="updateArtistFilter('scope', this.value)">
            <option value="library" ${f.scope === 'library' ? 'selected' : ''}>Biblioteca + Seguidos</option>
            <option value="followed" ${f.scope === 'followed' ? 'selected' : ''}>Apenas Seguidos</option>
            <option value="all" ${f.scope === 'all' ? 'selected' : ''}>Tudo no Cache</option>
          </select>
        </div>
        <div class="filter-group" style="flex:1; min-width:170px;">
          <label>Nome</label>
          <input type="text" value="${esc(f.q)}" placeholder="Filtrar artista..." onchange="updateArtistFilter('q', this.value)" />
        </div>
        <div class="filter-group" style="min-width:95px;">
          <label>Início mín.</label>
          <input type="number" value="${esc(f.year_min)}" placeholder="${facets.min_year || 1950}" onchange="updateArtistFilter('year_min', this.value)" />
        </div>
        <div class="filter-group" style="min-width:95px;">
          <label>Início máx.</label>
          <input type="number" value="${esc(f.year_max)}" placeholder="${facets.max_year || 2026}" onchange="updateArtistFilter('year_max', this.value)" />
        </div>
        <div class="filter-group">
          <label>País</label>
          <select onchange="toggleArtistFilterArray('countries', this.value); this.value=''">
            <option value="">+ Adicionar país</option>
            ${(facets.countries || []).map((c) => `<option value="${esc(c.code)}">${esc(c.code)} (${c.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group" style="min-width:140px;">
          <label>Cidade / Região</label>
          <input type="text" value="${esc(f.area)}" placeholder="Ex: London, Rio..." onchange="updateArtistFilter('area', this.value)" />
        </div>
      </div>

      <div class="filter-row">
        <div class="filter-group">
          <label>Gênero (Discogs)</label>
          <select onchange="toggleArtistFilterArray('genres', this.value); this.value=''">
            <option value="">+ Adicionar gênero</option>
            ${(facets.genres || []).map((g) => `<option value="${esc(g.name)}">${esc(g.name)} (${g.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Estilo (Discogs)</label>
          <select onchange="toggleArtistFilterArray('styles', this.value); this.value=''">
            <option value="">+ Adicionar estilo</option>
            ${(facets.styles || []).map((s) => `<option value="${esc(s.name)}">${esc(s.name)} (${s.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Tag (MusicBrainz)</label>
          <select onchange="toggleArtistFilterArray('mb_tags', this.value); this.value=''">
            <option value="">+ Adicionar tag</option>
            ${(facets.mb_tags || []).map((t) => `<option value="${esc(t.name)}">${esc(t.name)} (${t.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Combinação</label>
          <select onchange="updateArtistFilter('tag_mode', this.value)">
            <option value="OR" ${f.tag_mode === 'OR' ? 'selected' : ''}>Qualquer (OU)</option>
            <option value="AND" ${f.tag_mode === 'AND' ? 'selected' : ''}>Todas (E)</option>
          </select>
        </div>
        <div class="filter-group">
          <label>Tipo</label>
          <select onchange="updateArtistFilter('artist_type', this.value)">
            <option value="">Todos</option>
            <option value="Group" ${f.artist_type === 'Group' ? 'selected' : ''}>Banda / Grupo</option>
            <option value="Person" ${f.artist_type === 'Person' ? 'selected' : ''}>Solo</option>
            <option value="Orchestra" ${f.artist_type === 'Orchestra' ? 'selected' : ''}>Orquestra</option>
            <option value="Choir" ${f.artist_type === 'Choir' ? 'selected' : ''}>Coral</option>
          </select>
        </div>
        <div class="filter-group">
          <label>Status</label>
          <select onchange="updateArtistFilter('active_status', this.value)">
            <option value="">Todos</option>
            <option value="active" ${f.active_status === 'active' ? 'selected' : ''}>Ativo</option>
            <option value="ended" ${f.active_status === 'ended' ? 'selected' : ''}>Encerrado</option>
          </select>
        </div>
        <div class="filter-group">
          <label>Ordenar</label>
          <select onchange="updateArtistFilter('sort', this.value)">
            <option value="name_asc" ${f.sort === 'name_asc' ? 'selected' : ''}>Nome (A–Z)</option>
            <option value="albums_desc" ${f.sort === 'albums_desc' ? 'selected' : ''}>Mais álbuns salvos</option>
            <option value="begin_asc" ${f.sort === 'begin_asc' ? 'selected' : ''}>Mais antigos</option>
            <option value="begin_desc" ${f.sort === 'begin_desc' ? 'selected' : ''}>Mais recentes</option>
            <option value="rating_desc" ${f.sort === 'rating_desc' ? 'selected' : ''}>Melhor nota MB</option>
          </select>
        </div>
      </div>

      <div class="chip-bar" style="margin-top:8px;">
        <span class="section-sub" style="margin-right:4px;">Década:</span>
        ${decades
          .map((d) => {
            const on = Number(f.year_min) === d && Number(f.year_max) === d + 9;
            return `<button class="tag-pill ${on ? 'tag-genre' : 'tag-meta'}" onclick="setArtistDecade(${d})">${d}s</button>`;
          })
          .join('')}
      </div>
      ${chips.length ? `<div class="chip-bar" style="margin-top:8px;">${chips.join('')}</div>` : ''}
    </div>

    ${
      data.items.length
        ? `<div class="card-grid">${data.items.map(artistCardHTML).join('')}</div>`
        : `<div class="empty-state">Nenhum artista encontrado com os filtros ativos.</div>`
    }

    <div class="section-head">
      <div class="section-sub">Mostrando ${data.items.length} de ${data.total} artistas</div>
      <div style="display:flex; gap:8px;">
        ${f.offset > 0 ? `<button class="btn btn-secondary btn-sm" onclick="state.artistFilters.offset=Math.max(0,state.artistFilters.offset-60); renderCurrentRoute()">← Anterior</button>` : ''}
        ${f.offset + f.limit < data.total ? `<button class="btn btn-secondary btn-sm" onclick="state.artistFilters.offset+=60; renderCurrentRoute()">Próxima →</button>` : ''}
      </div>
    </div>
  `;
}

// ------------------------------------------------------------------
// View 3: Artist Detail Page
// ------------------------------------------------------------------
async function renderArtistDetail(container, artistId) {
  container.innerHTML = `<div class="loading-state">Carregando artista...</div>`;
  let ar = await api(`/api/artists/${artistId}`);

  // Auto-enrich on first visit if not yet enriched
  if (!ar.enriched_mb || !ar.enriched_dg) {
    renderArtistMarkup(container, ar, true);
    try {
      ar = await api(`/api/artists/${artistId}/enrich`, { method: 'POST' });
    } catch {}
  }
  renderArtistMarkup(container, ar, false);
}

function renderArtistMarkup(container, ar, enriching) {
  const origin = [ar.begin_area || ar.area, ar.country].filter(Boolean).join(', ');
  const life = ar.begin_date
    ? `${ar.begin_date} – ${ar.ended ? (ar.end_date || 'encerrado') : 'presente'}`
    : '';
  const members = (ar.relations || []).filter((r) => r.relation_type === 'member');
  const groups = (ar.relations || []).filter((r) => r.relation_type !== 'member');

  // Group albums cleanly
  const studio = [];
  const live = [];
  const comps = [];
  const eps = [];
  const singles = [];
  (ar.albums || []).forEach((al) => {
    const secs = al.secondary_types || [];
    if (secs.includes('Live')) live.push(al);
    else if (secs.includes('Compilation')) comps.push(al);
    else if (al.primary_type === 'EP') eps.push(al);
    else if (al.primary_type === 'Single') singles.push(al);
    else studio.push(al);
  });

  const sections = [
    ['Álbuns de Estúdio', studio],
    ['EPs', eps],
    ['Ao Vivo', live],
    ['Coletâneas', comps],
    ['Singles', singles],
  ].filter(([, list]) => list.length > 0);

  container.innerHTML = `
    <div class="hero">
      <div class="hero-cover circle">
        ${ar.image_url ? `<img src="${esc(ar.image_url)}" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("artist")}</div>`}
      </div>
      <div class="hero-info">
        <div class="hero-kicker">${esc(ar.artist_type || 'Artista')} ${ar.followed ? '• Seguido' : ''} ${enriching ? '• Enriquecendo MB/Discogs...' : ''}</div>
        <h1 class="hero-title">${esc(ar.name)}</h1>
        ${ar.disambiguation ? `<div style="color:var(--text-secondary)">${esc(ar.disambiguation)}</div>` : ''}
        <div class="hero-meta">
          ${origin ? `<span>${esc(origin)}</span>` : ''}
          ${life ? `<span>${esc(life)}</span>` : ''}
          ${ar.mb_rating ? `<span>Nota ${Number(ar.mb_rating).toFixed(1)} MB (${ar.mb_rating_count})</span>` : ''}
        </div>
        <div class="card-tags" style="margin-top:4px;">
          ${(ar.album_styles || []).slice(0, 8).map((s) => `<span class="tag-pill tag-style" onclick="jumpToTagFilter('styles','${escJs(s.name)}')">${esc(s.name)}</span>`).join('')}
          ${(ar.tags || []).slice(0, 8).map((t) => `<span class="tag-pill tag-mb" onclick="jumpToTagFilter('mb_tags','${escJs(t.name)}')">${esc(t.name)}</span>`).join('')}
        </div>
        <div class="hero-actions">
          ${ar.spotify_url ? `<a class="btn btn-primary btn-sm" href="${esc(ar.spotify_url)}" target="_blank">▶ Abrir no Spotify</a>` : ''}
          ${
            ar.followed
              ? `<button class="btn btn-secondary btn-sm" onclick="hygieneUnfollow([${ar.id}], true)">Seguindo (Deixar de seguir)</button>`
              : `<button class="btn btn-primary btn-sm" onclick="hygieneFollow([${ar.id}], true)">+ Seguir no Spotify</button>`
          }
          <button class="btn btn-secondary btn-sm" onclick="loadFullDiscography(${ar.id})">
            ${ar.discography_loaded ? '↻ Atualizar discografia Spotify' : 'Carregar discografia completa do Spotify'}
          </button>
          <button class="btn btn-secondary btn-sm" onclick="openSmartPlaylistModal('artist', ${ar.id}, '${escJs(ar.name)}')">+ Criar Playlist</button>
          <button class="btn btn-ghost btn-sm" onclick="navigate('insights/network/${ar.id}')">Conexões</button>
          <button class="btn btn-ghost btn-sm" onclick="reEnrichArtist(${ar.id})">↻ Re-enriquecer MB/Discogs</button>
          <button class="btn btn-ghost btn-sm" onclick="openManualMatchModal('artist', ${ar.id}, '${escJs(ar.name)}', '${escJs(ar.mbid || '')}', '${escJs(ar.discogs_id || '')}')">Corrigir Match</button>
        </div>
      </div>
    </div>

    <div class="detail-cols">
      <div>
        ${
          sections.length
            ? sections
                .map(
                  ([label, list]) => `
                <div class="section-head">
                  <h2>${label} <span class="section-sub">(${list.length})</span></h2>
                </div>
                <div class="card-grid">${list.map(albumCardHTML).join('')}</div>
              `
                )
                .join('')
            : `<div class="empty-state">Nenhum álbum carregado ainda. Clique em "Carregar discografia completa do Spotify" acima.</div>`
        }
      </div>

      <div>
        ${
          ar.bio
            ? `<div class="panel-box"><h3>Biografia (Discogs)</h3><div class="bio-text">${esc(ar.bio)}</div></div>`
            : ''
        }
        ${
          members.length
            ? `<div class="panel-box"><h3>Membros (${members.length})</h3><div class="credit-list">
                ${members
                  .map(
                    (m) => `
                  <div class="credit-item" onclick="${
                    m.target_artist_id
                      ? `navigate('artist/${m.target_artist_id}')`
                      : `openRelatedArtist('${escJs(m.target_name)}','${escJs(m.target_mbid || '')}',${m.target_discogs_id || 'null'})`
                  }">
                    <span><strong>${esc(m.target_name)}</strong> ${m.active ? '<span style="color:var(--accent)">•</span>' : ''}</span>
                    <span class="credit-role">${esc([m.instruments, m.begin_date ? `${m.begin_date}–${m.end_date || ''}` : ''].filter(Boolean).join(' · ') || (m.target_artist_id ? '' : 'Abrir ↗'))}</span>
                  </div>`
                  )
                  .join('')}
              </div></div>`
            : ''
        }
        ${
          groups.length
            ? `<div class="panel-box"><h3>Bandas / Projetos Relacionados</h3><div class="credit-list">
                ${groups
                  .map(
                    (g) => `
                  <div class="credit-item" onclick="${
                    g.target_artist_id
                      ? `navigate('artist/${g.target_artist_id}')`
                      : `openRelatedArtist('${escJs(g.target_name)}','${escJs(g.target_mbid || '')}',${g.target_discogs_id || 'null'})`
                  }">
                    <span><strong>${esc(g.target_name)}</strong></span>
                    <span class="credit-role">${esc(g.relation_type)} ${g.target_artist_id ? '' : '↗'}</span>
                  </div>`
                  )
                  .join('')}
              </div></div>`
            : ''
        }
        <div class="panel-box" id="similarArtistsBox">
          <h3>Similares na sua Biblioteca</h3>
          <div class="section-sub">Calculando afinidade por estilos, selos e colaboradores...</div>
        </div>
        ${
          (ar.links || []).length
            ? `<div class="panel-box"><h3>Links Externos</h3><div class="chip-bar">
                ${ar.links.map((l) => `<a class="tag-pill tag-meta" href="${esc(l.url)}" target="_blank">${esc(l.platform)} ↗</a>`).join('')}
              </div></div>`
            : ''
        }
      </div>
    </div>
  `;
  loadSimilarArtists(ar.id);
}

async function loadSimilarArtists(artistId) {
  const box = document.getElementById('similarArtistsBox');
  if (!box) return;
  try {
    const res = await api(`/api/artists/${artistId}/similar?limit=8`);
    const items = res.items || [];
    if (!items.length) {
      box.innerHTML = `<h3>Similares na sua Biblioteca</h3><div class="section-sub">Enriqueça mais artistas e álbuns para calcular similaridade.</div>`;
      return;
    }
    box.innerHTML = `
      <h3>Similares na sua Biblioteca (${items.length})</h3>
      <div class="credit-list">
        ${items
          .map(
            (s) => `
          <div class="credit-item" onclick="navigate('artist/${s.id}')">
            <span><strong>${esc(s.name)}</strong> ${s.country ? `<span style="color:var(--text-muted)">(${esc(s.country)})</span>` : ''}</span>
            <span class="credit-role">${esc((s.reasons || []).join(' · '))}</span>
          </div>`
          )
          .join('')}
      </div>
    `;
  } catch {
    box.innerHTML = `<h3>Similares na sua Biblioteca</h3><div class="section-sub">Não foi possível carregar similares.</div>`;
  }
}

async function openRelatedArtist(name, mbid, discogsId) {
  showToast(`Abrindo ${name}...`);
  try {
    const res = await api('/api/artists/open-related', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, mbid: mbid || null, discogs_id: discogsId || null }),
    });
    if (res.artist_id) navigate(`artist/${res.artist_id}`);
  } catch {
    navigate(`search/${encodeURIComponent(name)}`);
  }
}

function openManualMatchModal(entityType, entityId, title, curMb, curDg) {
  const modal = document.getElementById('playlistModal');
  const body = document.getElementById('playlistModalBody');
  modal.classList.remove('hidden');
  const mbLabel = entityType === 'artist' ? 'MusicBrainz Artist URL ou MBID' : 'MusicBrainz Release-Group URL ou MBID';
  const dgLabel = entityType === 'artist' ? 'Discogs Artist URL ou ID' : 'Discogs Master/Release URL ou ID';
  body.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <h3>Corrigir Match — ${esc(title)}</h3>
      <button class="icon-btn" onclick="closeSmartPlaylistModal()">×</button>
    </div>
    <div class="section-sub">Cole a URL ou o ID correto do MusicBrainz e/ou Discogs para substituir o vínculo automático e re-enriquecer este item.</div>
    <div class="modal-field">
      <label>${mbLabel}</label>
      <input type="text" id="mmMbInput" value="${esc(curMb || '')}" placeholder="Ex: https://musicbrainz.org/..." />
    </div>
    <div class="modal-field">
      <label>${dgLabel}</label>
      <input type="text" id="mmDgInput" value="${esc(curDg || '')}" placeholder="Ex: https://www.discogs.com/master/12345" />
    </div>
    <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:6px;">
      <button class="btn btn-ghost btn-sm" onclick="closeSmartPlaylistModal()">Cancelar</button>
      <button class="btn btn-primary btn-sm" id="mmSaveBtn" onclick="submitManualMatch('${entityType}', ${entityId})">Salvar & Re-enriquecer</button>
    </div>
  `;
}

async function submitManualMatch(entityType, entityId) {
  const btn = document.getElementById('mmSaveBtn');
  btn.disabled = true;
  btn.textContent = 'Enriquecendo...';
  try {
    const mb_input = document.getElementById('mmMbInput')?.value ?? '';
    const discogs_input = document.getElementById('mmDgInput')?.value ?? '';
    const url = entityType === 'artist' ? `/api/artists/${entityId}/match` : `/api/albums/${entityId}/match`;
    const res = await api(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mb_input, discogs_input }),
    });
    closeSmartPlaylistModal();
    showToast('Match atualizado e re-enriquecido!');
    const content = document.getElementById('appContent');
    if (entityType === 'artist' && res.artist) renderArtistMarkup(content, res.artist, false);
    else if (entityType === 'album' && res.album) renderAlbumMarkup(content, res.album, false);
  } catch (err) {
    showToast(err.message);
    btn.disabled = false;
    btn.textContent = 'Salvar & Re-enriquecer';
  }
}

async function loadFullDiscography(artistId) {
  showToast('Carregando discografia completa no Spotify...');
  const ar = await api(`/api/artists/${artistId}/discography`, { method: 'POST' });
  renderArtistMarkup(document.getElementById('appContent'), ar, false);
  showToast('Discografia atualizada!');
}

async function reEnrichArtist(artistId) {
  showToast('Enriquecendo artista no MusicBrainz e Discogs...');
  const ar = await api(`/api/artists/${artistId}/enrich`, { method: 'POST' });
  renderArtistMarkup(document.getElementById('appContent'), ar, false);
  showToast('Artista atualizado!');
}

// ------------------------------------------------------------------
// View 4: Album Detail Page
// ------------------------------------------------------------------
async function renderAlbumDetail(container, albumId) {
  container.innerHTML = `<div class="loading-state">Carregando álbum...</div>`;
  let al = await api(`/api/albums/${albumId}`);
  if (!al.tracks.length || !al.enriched_mb || !al.enriched_dg) {
    renderAlbumMarkup(container, al, true);
    try {
      al = await api(`/api/albums/${albumId}/enrich`, { method: 'POST' });
    } catch {}
  }
  renderAlbumMarkup(container, al, false);
}

function renderAlbumMarkup(container, al, enriching) {
  const artistsHTML = (al.artists || [])
    .map((a) => `<a href="#artist/${a.id}" style="font-weight:700; color:#fff">${esc(a.name)}</a>`)
    .join(', ');
  const typesBadge = [al.primary_type, ...(al.secondary_types || [])].filter(Boolean).join(' • ');

  // Group credits by category
  const creditsByCat = {};
  (al.credits || []).forEach((c) => {
    const cat = c.role_category || 'Other';
    if (!creditsByCat[cat]) creditsByCat[cat] = [];
    creditsByCat[cat].push(c);
  });

  container.innerHTML = `
    <div class="hero">
      <div class="hero-cover">
        ${al.cover_url ? `<img src="${esc(al.cover_url)}" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("album")}</div>`}
      </div>
      <div class="hero-info">
        <div class="hero-kicker">${esc(typesBadge || 'Álbum')} ${al.in_library ? '• Na Biblioteca' : ''} ${enriching ? '• Enriquecendo...' : ''}</div>
        <h1 class="hero-title">${esc(al.title)}</h1>
        <div class="hero-meta">
          <span>${artistsHTML}</span>
          ${al.original_release_date ? `<span>• <strong>Original: ${esc(al.original_release_date)}</strong></span>` : ''}
          ${al.spotify_release_date && al.spotify_release_date !== al.original_release_date ? `<span>(Edição Spotify: ${esc(al.spotify_release_date)})</span>` : ''}
          ${al.country ? `<span>• ${esc(al.country)}</span>` : ''}
          ${al.total_tracks ? `<span>• ${al.total_tracks} faixas</span>` : ''}
          ${al.duration_ms ? `<span>• ${fmtAlbumDur(al.duration_ms)}</span>` : ''}
        </div>
        <div class="card-tags" style="margin-top:4px;">
          ${(al.genres || []).map((g) => `<span class="tag-pill tag-genre" onclick="jumpToTagFilter('genres','${escJs(g)}')">${esc(g)}</span>`).join('')}
          ${(al.styles || []).map((s) => `<span class="tag-pill tag-style" onclick="jumpToTagFilter('styles','${escJs(s)}')">${esc(s)}</span>`).join('')}
          ${(al.mb_tags || []).map((t) => `<span class="tag-pill tag-mb" onclick="jumpToTagFilter('mb_tags','${escJs(t)}')">${esc(t)}</span>`).join('')}
        </div>
        <div class="hero-actions">
          ${al.spotify_url ? `<a class="btn btn-primary btn-sm" href="${esc(al.spotify_url)}" target="_blank">▶ Ouvir no Spotify</a>` : ''}
          ${
            al.in_library
              ? `<button class="btn btn-secondary btn-sm" onclick="hygieneRemoveAlbums([${al.id}], true)">Salvo (Remover da biblioteca)</button>`
              : `<button class="btn btn-primary btn-sm" onclick="hygieneSaveAlbums(['${escJs(al.spotify_id)}'], true)">+ Salvar na biblioteca</button>`
          }
          <button class="btn btn-ghost btn-sm" onclick="reEnrichAlbum(${al.id})">↻ Enriquecer / Atualizar</button>
          <button class="btn btn-ghost btn-sm" onclick="openManualMatchModal('album', ${al.id}, '${escJs(al.title)}', '${escJs(al.mb_release_group_id || '')}', '${escJs(al.discogs_master_id || al.discogs_release_id || '')}')">Corrigir Match</button>
        </div>
      </div>
    </div>

    <div class="metrics-grid">
      <div class="metric-box">
        <div class="metric-label">Nota Discogs</div>
        <div class="metric-val">${al.discogs_rating ? `Nota ${Number(al.discogs_rating).toFixed(2)}` : '—'}</div>
        <div class="metric-sub">${al.discogs_rating_count ? `${al.discogs_rating_count} votos` : 'Sem avaliações'}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">Colecionadores (Discogs)</div>
        <div class="metric-val">${(al.discogs_have || 0).toLocaleString()}</div>
        <div class="metric-sub">Procuram (Want): ${(al.discogs_want || 0).toLocaleString()}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">Nota MusicBrainz</div>
        <div class="metric-val">${al.mb_rating ? `Nota ${Number(al.mb_rating).toFixed(2)}` : '—'}</div>
        <div class="metric-sub">${al.mb_rating_count ? `${al.mb_rating_count} votos` : 'Sem avaliações'}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">Selos / Gravadoras</div>
        <div class="metric-val" style="font-size:14px;">
          ${(al.labels || []).length ? al.labels.map((l) => `<a href="#label/${l.id}">${esc(l.name)}</a>`).join(', ') : '—'}
        </div>
        <div class="metric-sub">${(al.labels || []).map((l) => l.catno).filter(Boolean).slice(0, 2).join(' · ') || (al.upc ? `UPC: ${al.upc}` : '')}</div>
      </div>
    </div>

    <div class="detail-cols">
      <div>
        <div class="section-head" style="margin-top:0"><h2>Faixas</h2><span class="section-sub">Clique em uma música para ver composição (Work), créditos e covers</span></div>
        <table class="track-table">
          <thead><tr><th>#</th><th>Título</th><th>ISRC</th><th style="text-align:right">Duração</th></tr></thead>
          <tbody>
            ${(al.tracks || [])
              .map(
                (t) => `
              <tr class="track-row" onclick="navigate('track/${t.id}')">
                <td class="track-num">${t.disc_number > 1 ? `${t.disc_number}-` : ''}${t.track_number}</td>
                <td>
                  <div style="font-weight:600">${esc(t.title)} ${t.explicit ? '<span class="tag-pill tag-meta">E</span>' : ''}</div>
                  <div style="font-size:12px; color:var(--text-secondary)">${(t.artists || []).map((a) => esc(a.name)).join(', ')}</div>
                </td>
                <td style="font-size:11px; color:var(--text-muted)">${esc(t.isrc || '')}</td>
                <td class="track-dur">${fmtMs(t.duration_ms)}</td>
              </tr>`
              )
              .join('')}
          </tbody>
        </table>

        ${
          al.notes
            ? `<div class="panel-box"><h3>Notas de Encarte / Edição (Discogs)</h3><div class="bio-text">${esc(al.notes)}</div></div>`
            : ''
        }
        ${
          (al.copyrights || []).length
            ? `<div style="font-size:11px; color:var(--text-muted); margin-top:8px;">${al.copyrights.map(esc).join('<br/>')}</div>`
            : ''
        }
      </div>

      <div>
        <div class="panel-box">
          <h3>Créditos & Bastidores</h3>
          ${
            Object.keys(creditsByCat).length
              ? Object.entries(creditsByCat)
                  .map(
                    ([cat, list]) => `
                  <div class="credit-group">
                    <div class="credit-cat">${esc(cat)}</div>
                    <div class="credit-list">
                      ${list
                        .map(
                          (c) => `
                        <div class="credit-item" onclick="navigate('person/${c.person_id}')">
                          <span><strong>${esc(c.name)}</strong></span>
                          <span class="credit-role">${esc(c.role)}${c.detail ? ` (${esc(c.detail)})` : ''}</span>
                        </div>`
                        )
                        .join('')}
                    </div>
                  </div>`
                  )
                  .join('')
              : `<div class="section-sub">Sem créditos cadastrados ainda.</div>`
          }
        </div>
        ${
          (al.links || []).length
            ? `<div class="panel-box"><h3>Links Externos</h3><div class="chip-bar">
                ${al.links.map((l) => `<a class="tag-pill tag-meta" href="${esc(l.url)}" target="_blank">${esc(l.platform)} ↗</a>`).join('')}
              </div></div>`
            : ''
        }
      </div>
    </div>
  `;
}

async function reEnrichAlbum(albumId) {
  showToast('Enriquecendo álbum no MusicBrainz e Discogs...');
  const al = await api(`/api/albums/${albumId}/enrich`, { method: 'POST' });
  renderAlbumMarkup(document.getElementById('appContent'), al, false);
  showToast('Álbum atualizado!');
}

// ------------------------------------------------------------------
// View 5: Track / Song Detail Page (Work, Credits, Covers)
// ------------------------------------------------------------------
async function renderTrackDetail(container, trackId) {
  container.innerHTML = `<div class="loading-state">Carregando faixa...</div>`;
  let tr = await api(`/api/tracks/${trackId}`);
  if (!tr.enriched_mb) {
    renderTrackMarkup(container, tr, true);
    try {
      tr = await api(`/api/tracks/${trackId}/enrich`, { method: 'POST' });
    } catch {}
  }
  renderTrackMarkup(container, tr, false);
}

function renderTrackMarkup(container, tr, enriching) {
  const artistsHTML = (tr.artists || [])
    .map((a) => `<a href="#artist/${a.id}" style="font-weight:700; color:#fff">${esc(a.name)}</a>`)
    .join(', ');

  const allCoverIds = [
    tr.spotify_id,
    ...(tr.library_covers || []).map((c) => c.spotify_id),
    ...(tr.external_covers || []).map((c) => c.spotify_track_id),
  ].filter(Boolean);
  window._currentTrackVersionIds = [...new Set(allCoverIds)];

  container.innerHTML = `
    <div class="hero">
      <div class="hero-cover">
        ${tr.album?.cover_url ? `<img src="${esc(tr.album.cover_url)}" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("track")}</div>`}
      </div>
      <div class="hero-info">
        <div class="hero-kicker">Música ${enriching ? '• Consultando ISRC / Recording / Work no MusicBrainz...' : ''}</div>
        <h1 class="hero-title">${esc(tr.title)}</h1>
        <div class="hero-meta">
          <span>${artistsHTML}</span>
          ${tr.album ? `<span>• Álbum: <a href="#album/${tr.album.id}" style="color:#fff; font-weight:600">${esc(tr.album.title)}</a></span>` : ''}
          <span>• ${fmtMs(tr.duration_ms)}</span>
          ${tr.isrc ? `<span>• ISRC: <code>${esc(tr.isrc)}</code></span>` : ''}
        </div>
        <div class="card-tags">
          ${(tr.tags || []).map((t) => `<span class="tag-pill tag-mb">${esc(t.name)}</span>`).join('')}
        </div>
        <div class="hero-actions">
          ${tr.spotify_url ? `<a class="btn btn-primary btn-sm" href="${esc(tr.spotify_url)}" target="_blank">▶ Ouvir no Spotify</a>` : ''}
          ${tr.work ? `<button class="btn btn-secondary btn-sm" onclick="fetchSpotifyCovers(${tr.id})">Buscar outros covers no Spotify</button>` : ''}
          ${
            window._currentTrackVersionIds.length > 1
              ? `<button class="btn btn-ghost btn-sm" onclick="openSmartPlaylistModal('explicit_tracks', null, 'Versões: ${escJs(tr.title)}', window._currentTrackVersionIds)">+ Playlist de versões (${window._currentTrackVersionIds.length})</button>`
              : ''
          }
        </div>
      </div>
    </div>

    <div class="detail-cols">
      <div>
        <div class="panel-box">
          <h3>Composição / Obra (MusicBrainz Work)</h3>
          ${
            tr.work
              ? `
                <div style="margin-bottom:10px;">
                  <strong>${esc(tr.work.title)}</strong>
                  ${tr.work.language ? `<span class="tag-pill tag-amber" style="margin-left:8px;">Idioma: ${esc(tr.work.language)}</span>` : ''}
                </div>
                <div class="credit-list">
                  ${(tr.work_credits || [])
                    .map(
                      (c) => `
                    <div class="credit-item" onclick="navigate('person/${c.person_id}')">
                      <span><strong>${esc(c.name)}</strong></span>
                      <span class="credit-role">${esc(c.role)}</span>
                    </div>`
                    )
                    .join('') || '<div class="section-sub">Sem compositores cadastrados nesta obra.</div>'}
                </div>`
              : `<div class="section-sub">Obra (Work) não vinculada no MusicBrainz para esta gravação.</div>`
          }
        </div>

        <div class="panel-box">
          <h3>Outras Gravações / Covers na sua Biblioteca (${(tr.library_covers || []).length})</h3>
          ${
            (tr.library_covers || []).length
              ? `<div class="credit-list">${tr.library_covers
                  .map(
                    (c) => `
                  <div class="credit-item" onclick="navigate('track/${c.id}')">
                    <span><strong>${esc(c.artist_names || 'Artista')}</strong> — ${esc(c.album_title)} (${c.original_year || ''}) <span class="tag-pill tag-meta" style="margin-left:4px;">${c.match_source === 'work' ? 'Obra MB' : 'Mesmo título'}</span></span>
                    <span class="credit-role">${fmtMs(c.duration_ms)}</span>
                  </div>`
                  )
                  .join('')}</div>`
              : `<div class="section-sub">Nenhuma outra gravação desta mesma obra encontrada na sua biblioteca local.</div>`
          }
        </div>

        <div class="panel-box">
          <h3>Covers Encontrados no Spotify (${(tr.external_covers || []).length})</h3>
          ${
            (tr.external_covers || []).length
              ? `<div class="credit-list">${tr.external_covers
                  .map(
                    (c) => `
                  <div class="credit-item" onclick="window.open('${escJs(c.spotify_url)}','_blank')">
                    <span><strong>${esc(c.artist_name)}</strong> — ${esc(c.title)} <span style="color:var(--text-muted)">(${esc(c.spotify_album_name || '')})</span></span>
                    <span class="credit-role" style="color:var(--accent)">Abrir no Spotify ↗</span>
                  </div>`
                  )
                  .join('')}</div>`
              : `<div class="section-sub">Clique em "Buscar outros covers no Spotify" acima para verificar quais outras gravações desta composição existem no Spotify.</div>`
          }
        </div>
      </div>

      <div>
        <div class="panel-box">
          <h3>Créditos da Faixa</h3>
          ${
            (tr.credits || []).length
              ? `<div class="credit-list">${tr.credits
                  .map(
                    (c) => `
                  <div class="credit-item" onclick="navigate('person/${c.person_id}')">
                    <span><strong>${esc(c.name)}</strong></span>
                    <span class="credit-role">${esc(c.role)}${c.detail ? ` (${esc(c.detail)})` : ''}</span>
                  </div>`
                  )
                  .join('')}</div>`
              : `<div class="section-sub">Sem créditos individuais cadastrados (veja os créditos gerais na página do álbum).</div>`
          }
        </div>
        ${
          (tr.same_recording_albums || []).length
            ? `<div class="panel-box"><h3>Mesma Gravação em Outros Álbuns</h3><div class="credit-list">
                ${tr.same_recording_albums
                  .map(
                    (a) => `
                  <div class="credit-item" onclick="navigate('album/${a.id}')">
                    <span><strong>${esc(a.title)}</strong></span>
                    <span class="credit-role">${esc(a.original_year || '')} • ${esc(a.primary_type || '')}</span>
                  </div>`
                  )
                  .join('')}
              </div></div>`
            : ''
        }
      </div>
    </div>
  `;
}

async function fetchSpotifyCovers(trackId) {
  showToast('Verificando covers da mesma obra no Spotify...');
  const tr = await api(`/api/tracks/${trackId}/covers`, { method: 'POST' });
  renderTrackMarkup(document.getElementById('appContent'), tr, false);
  showToast('Busca de covers concluída!');
}

// ------------------------------------------------------------------
// View 6: Labels & People Directories + Detail Pages
// ------------------------------------------------------------------
async function renderLabels(container) {
  const q = window._labelSearch || '';
  const data = await api(`/api/labels?q=${encodeURIComponent(q)}&limit=120`);
  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>Selos & Gravadoras <span class="section-sub">(${data.total})</span></h2>
      <input type="text" value="${esc(q)}" placeholder="Filtrar selo..." style="background:var(--bg-input);border:1px solid var(--border);color:#fff;padding:7px 12px;border-radius:999px;"
        onchange="window._labelSearch=this.value; renderCurrentRoute()" />
    </div>
    ${
      data.items.length
        ? `<div class="list-grid">${data.items
            .map(
              (l) => `
            <div class="list-card" onclick="navigate('label/${l.id}')">
              <strong>${esc(l.name)}</strong>
              <span class="tag-pill tag-meta">${l.album_count} álbuns</span>
            </div>`
            )
            .join('')}</div>`
        : `<div class="empty-state">Os selos aparecem automaticamente conforme os álbuns são enriquecidos no Discogs e MusicBrainz.</div>`
    }
  `;
}

async function renderLabelDetail(container, labelId) {
  const lab = await api(`/api/labels/${labelId}`);
  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>${esc(lab.name)}</h2>
        <div class="section-sub">${(lab.albums || []).length} álbuns na sua base</div>
      </div>
      <button class="btn btn-primary btn-sm" onclick="openSmartPlaylistModal('label', ${lab.id}, 'Selo: ${escJs(lab.name)}')">+ Criar Playlist do Selo</button>
    </div>
    <div class="card-grid">${(lab.albums || []).map(albumCardHTML).join('')}</div>
  `;
}

async function renderPeople(container) {
  const q = window._peopleSearch || '';
  const cat = window._peopleCat || '';
  const data = await api(`/api/people?q=${encodeURIComponent(q)}&category=${encodeURIComponent(cat)}&limit=120`);
  const cats = ['', 'Production', 'Engineering', 'Composition', 'Musician', 'Artwork', 'Studio'];
  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>Pessoas, Produtores & Estúdios <span class="section-sub">(${data.total})</span></h2>
      <input type="text" value="${esc(q)}" placeholder="Filtrar nome..." style="background:var(--bg-input);border:1px solid var(--border);color:#fff;padding:7px 12px;border-radius:999px;"
        onchange="window._peopleSearch=this.value; renderCurrentRoute()" />
    </div>
    <div class="chip-bar" style="margin-bottom:16px;">
      ${cats.map((c) => `<span class="chip ${cat === c ? 'active' : ''}" onclick="window._peopleCat='${c}'; renderCurrentRoute()">${c || 'Todos'}</span>`).join('')}
    </div>
    ${
      data.items.length
        ? `<div class="list-grid">${data.items
            .map(
              (p) => `
            <div class="list-card" onclick="navigate('person/${p.id}')">
              <div>
                <strong>${esc(p.name)}</strong>
                <div style="font-size:11px; color:var(--text-muted)">${esc(p.categories || '')}</div>
              </div>
              <span class="tag-pill tag-meta">${p.credit_count} créditos</span>
            </div>`
            )
            .join('')}</div>`
        : `<div class="empty-state">Os créditos aparecem conforme os álbuns são enriquecidos no Discogs e MusicBrainz.</div>`
    }
  `;
}

async function renderPersonDetail(container, personId) {
  const p = await api(`/api/people/${personId}`);
  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>${esc(p.name)}</h2>
        <div class="section-sub">${(p.albums || []).length} álbuns • ${(p.tracks || []).length} faixas creditadas</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" onclick="openSmartPlaylistModal('person', ${p.id}, 'Créditos: ${escJs(p.name)}')">+ Criar Playlist</button>
        <button class="btn btn-secondary btn-sm" onclick="navigate('search/${encodeURIComponent(p.name)}')">Buscar como Artista no Spotify</button>
      </div>
    </div>
    ${
      (p.albums || []).length
        ? `<div class="section-head"><h2>Álbuns Creditados</h2></div>
           <div class="card-grid">${p.albums
             .map((al) => {
               const card = albumCardHTML(al);
               return card.replace('<div class="card-tags">', `<div style="font-size:11px;color:var(--accent);margin-top:2px;">${esc(al.roles || '')}</div><div class="card-tags">`);
             })
             .join('')}</div>`
        : ''
    }
    ${
      (p.tracks || []).length
        ? `<div class="section-head"><h2>Faixas Creditadas</h2></div>
           <div class="credit-list">${p.tracks
             .map(
               (t) => `
             <div class="credit-item" onclick="navigate('track/${t.id}')">
               <span><strong>${esc(t.title)}</strong> <span style="color:var(--text-muted)">— ${esc(t.album_title)}</span></span>
               <span class="credit-role">${esc(t.roles || '')}</span>
             </div>`
             )
             .join('')}</div>`
        : ''
    }
  `;
}

// ------------------------------------------------------------------
// View 7: Global Search (Local + Live Spotify External Discovery)
// ------------------------------------------------------------------
function submitGlobalSearch(ev) {
  ev.preventDefault();
  const q = document.getElementById('globalSearchInput').value.trim();
  if (q) navigate(`search/${encodeURIComponent(q)}`);
}

async function renderSearch(container, query) {
  document.getElementById('globalSearchInput').value = query;
  container.innerHTML = `<div class="loading-state">Buscando "${esc(query)}" na biblioteca local e no Spotify...</div>`;
  const res = await api(`/api/search?q=${encodeURIComponent(query)}&external=1`);
  const loc = res.local || {};
  const sp = res.spotify || {};

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>Resultados para "${esc(query)}"</h2>
    </div>

    ${
      (loc.artists || []).length
        ? `<div class="section-head"><h2>Artistas na Base Local</h2></div><div class="card-grid">${loc.artists.map(artistCardHTML).join('')}</div>`
        : ''
    }
    ${
      (loc.albums || []).length
        ? `<div class="section-head"><h2>Álbuns na Base Local</h2></div><div class="card-grid">${loc.albums.map(albumCardHTML).join('')}</div>`
        : ''
    }
    ${
      (loc.tracks || []).length
        ? `<div class="section-head"><h2>Músicas na Base Local</h2></div><div class="credit-list">${loc.tracks
            .map(
              (t) => `
            <div class="credit-item" onclick="navigate('track/${t.id}')">
              <span><strong>${esc(t.title)}</strong> <span style="color:var(--text-muted)">— ${esc(t.album_title)}</span></span>
              <span class="credit-role">${fmtMs(t.duration_ms)}</span>
            </div>`
            )
            .join('')}</div>`
        : ''
    }

    <div class="section-head">
      <h2>No Spotify (abrir artistas/álbuns fora da biblioteca sob demanda)</h2>
    </div>
    ${
      (sp.artists || []).length
        ? `<div class="card-grid">${sp.artists
            .map(
              (a) => `
            <div class="media-card" onclick="openExternalArtist('${escJs(a.spotify_id)}')">
              <div class="cover-wrap circle">
                ${a.image_url ? `<img src="${esc(a.image_url)}" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("artist")}</div>`}
              </div>
              <div class="card-title">${esc(a.name)}</div>
              <div class="card-sub" style="color:var(--accent)">Abrir & enriquecer ↗</div>
            </div>`
            )
            .join('')}</div>`
        : `<div class="section-sub">Nenhum artista encontrado no Spotify.</div>`
    }
    ${
      (sp.albums || []).length
        ? `<div class="section-head"><h2>Álbuns no Spotify</h2></div>
           <div class="card-grid">${sp.albums
             .map(
               (al) => `
             <div class="media-card" onclick="openExternalAlbum('${escJs(al.spotify_id)}')">
               <div class="cover-wrap">
                 ${al.cover_url ? `<img src="${esc(al.cover_url)}" alt="" />` : `<div class="cover-placeholder">${placeholderIcon("album")}</div>`}
                 ${al.release_date ? `<span class="year-badge">${esc(al.release_date.slice(0, 4))}</span>` : ''}
               </div>
               <div class="card-title">${esc(al.title)}</div>
               <div class="card-sub">${esc(al.artist_names)}</div>
             </div>`
             )
             .join('')}</div>`
        : ''
    }
  `;
}

async function openExternalArtist(spotifyId) {
  showToast('Buscando artista e discografia no Spotify...');
  const res = await api(`/api/spotify/open-artist/${encodeURIComponent(spotifyId)}`, { method: 'POST' });
  if (res.artist_id) navigate(`artist/${res.artist_id}`);
}

async function openExternalAlbum(spotifyId) {
  showToast('Carregando álbum do Spotify...');
  const res = await api(`/api/spotify/open-album/${encodeURIComponent(spotifyId)}`, { method: 'POST' });
  if (res.album_id) navigate(`album/${res.album_id}`);
}

// ------------------------------------------------------------------
// Boot
// ------------------------------------------------------------------
(async function init() {
  try {
    const credStatus = await api('/api/settings/credentials');
    if (!credStatus.file_exists && !window.location.hash) {
      window.location.hash = '#settings';
    }
  } catch {}
  await refreshStats();
  initSyncStream();
  await renderCurrentRoute();
})();
