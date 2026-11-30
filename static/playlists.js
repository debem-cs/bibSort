/* BibSort v3 — Playlists View, Músicas Salvas, Filtros Livres, Comparador & Smart Playlist Creator */

let _plViewCache = null; // { kind: 'playlist'|'saved', data, filters }
let _plListState = { q: '', ownerMode: 'all', sort: 'default' };
let _plListCache = null; // { all, saved }

function _defaultTrackFilters() {
  return {
    q: '',
    year_min: '',
    year_max: '',
    countries: [],
    area: '',
    labels: [],
    genres: [],
    styles: [],
    mb_tags: [],
    tag_mode: 'OR',
    artist_type: '',
    active_status: '',
    primary_types: [],
    exclude_secondary: [],
    libMode: 'all',
    sort: 'default',
  };
}

function updatePlaylistListFilter(key, val) {
  _plListState[key] = val;
  _renderPlaylistsMarkup(document.getElementById('appContent'));
}

function resetPlaylistListFilters() {
  _plListState = { q: '', ownerMode: 'all', sort: 'default' };
  _renderPlaylistsMarkup(document.getElementById('appContent'));
}

async function renderPlaylists(container) {
  container.innerHTML = `<div class="loading-state">Carregando playlists...</div>`;
  const data = await api('/api/playlists');
  _plListCache = {
    all: data.items || [],
    saved: data.saved_tracks || { total_items: 0, unplayable_count: 0 },
  };
  _renderPlaylistsMarkup(container);
}

function _renderPlaylistsMarkup(container) {
  if (!_plListCache || !container) return;
  const { all, saved } = _plListCache;
  const lf = _plListState;
  const mineAll = all.filter((p) => p.is_owner || p.collaborative);

  const q = (lf.q || '').trim().toLowerCase();
  let filtered = all.filter((p) => {
    if (lf.ownerMode === 'mine' && !(p.is_owner || p.collaborative)) return false;
    if (lf.ownerMode === 'others' && (p.is_owner || p.collaborative)) return false;
    if (lf.ownerMode === 'issues' && !((p.unplayable_count || 0) > 0 || (p.duplicate_count || 0) > 0)) return false;
    if (q) {
      const hay = `${p.name || ''} ${p.owner_name || ''} ${p.description || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (lf.sort === 'name_asc') {
    filtered = [...filtered].sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  } else if (lf.sort === 'tracks_desc') {
    filtered = [...filtered].sort((a, b) => (b.total_items || 0) - (a.total_items || 0));
  } else if (lf.sort === 'tracks_asc') {
    filtered = [...filtered].sort((a, b) => (a.total_items || 0) - (b.total_items || 0));
  }

  const mine = filtered.filter((p) => p.is_owner || p.collaborative);
  const others = filtered.filter((p) => !p.is_owner && !p.collaborative);
  const showSaved =
    lf.ownerMode !== 'others' &&
    (lf.ownerMode !== 'issues' || (saved.unplayable_count || 0) > 0) &&
    (!q || 'músicas salvas musicas salvas sua biblioteca'.includes(q));

  const compareOpts = [
    `<option value="saved">Músicas Salvas (${saved.total_items || 0})</option>`,
    ...mineAll.map((p) => `<option value="${p.id}">${esc(p.name)} (${p.total_items || 0})</option>`),
  ].join('');

  const hasListFilter = !!(lf.q || lf.ownerMode !== 'all' || lf.sort !== 'default');

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Playlists <span class="section-sub">(${all.length + 1})</span></h2>
        <div class="section-sub">Explore suas playlists com filtros livres por gênero, estilo, tags, época, país e selo, ou crie playlists inteligentes.</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" data-about="action:smart_playlist" onclick="openSmartPlaylistModal('filters', null, 'Nova Playlist Inteligente')">+ Criar Playlist Inteligente</button>
        <button class="btn btn-ghost btn-sm" data-about="playlist:compare" onclick="document.getElementById('plCompareBox').classList.toggle('hidden')">⇄ Comparar</button>
        <button class="btn btn-secondary btn-sm" data-about="sync:sp" onclick="syncPlaylistsNow()">↻ Sincronizar Playlists</button>
      </div>
    </div>

    <div class="filter-panel" style="padding:12px 16px;">
      <div class="filter-row">
        <div class="filter-group" style="flex:1; min-width:200px;">
          <label>Filtrar playlists</label>
          <input type="text" value="${esc(lf.q)}" placeholder="Nome, criador ou descrição..." onchange="updatePlaylistListFilter('q', this.value)" />
        </div>
        <div class="filter-group">
          <label>Exibir</label>
          <select onchange="updatePlaylistListFilter('ownerMode', this.value)">
            <option value="all" ${lf.ownerMode === 'all' ? 'selected' : ''}>Todas (${all.length + 1})</option>
            <option value="mine" ${lf.ownerMode === 'mine' ? 'selected' : ''}>Minhas & Colaborativas (${mineAll.length + 1})</option>
            <option value="others" ${lf.ownerMode === 'others' ? 'selected' : ''}>De Terceiros (${all.length - mineAll.length})</option>
            <option value="issues" ${lf.ownerMode === 'issues' ? 'selected' : ''}>Com indisponíveis / duplicatas</option>
          </select>
        </div>
        <div class="filter-group">
          <label>Ordenar por</label>
          <select onchange="updatePlaylistListFilter('sort', this.value)">
            <option value="default" ${lf.sort === 'default' ? 'selected' : ''}>Padrão</option>
            <option value="name_asc" ${lf.sort === 'name_asc' ? 'selected' : ''}>Nome (A–Z)</option>
            <option value="tracks_desc" ${lf.sort === 'tracks_desc' ? 'selected' : ''}>Mais faixas</option>
            <option value="tracks_asc" ${lf.sort === 'tracks_asc' ? 'selected' : ''}>Menos faixas</option>
          </select>
        </div>
        ${hasListFilter ? `<button class="btn btn-ghost btn-sm" onclick="resetPlaylistListFilters()">Limpar</button>` : ''}
      </div>
    </div>

    <div class="panel-box hidden" id="plCompareBox" data-about="playlist:compare" style="margin-bottom:16px;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <h3 style="margin:0;">Comparar Playlists & Músicas Salvas</h3>
        <button class="btn btn-ghost btn-xs" onclick="document.getElementById('plCompareBox').classList.add('hidden')">Fechar</button>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <select id="cmpLeft" class="inline-select">${compareOpts}</select>
        <span class="section-sub">vs</span>
        <select id="cmpRight" class="inline-select">${compareOpts}</select>
        <button class="btn btn-primary btn-sm" onclick="runPlaylistCompare()">Comparar</button>
      </div>
      <div id="plCompareResult" style="margin-top:12px;"></div>
    </div>

    ${
      showSaved || mine.length
        ? `
          <div class="section-head"><h2>Minhas Playlists & Colaborativas <span class="section-sub">(${mine.length + (showSaved ? 1 : 0)})</span></h2></div>
          <div class="card-grid">
            ${showSaved ? savedTracksCardHTML(saved) : ''}
            ${mine.map(playlistCardHTML).join('')}
          </div>`
        : ''
    }

    ${
      others.length
        ? `
          <div class="section-head">
            <div>
              <h2>Playlists de Terceiros <span class="section-sub">(${others.length})</span></h2>
              <div class="section-sub" style="font-size:12px;">A API 2026 do Spotify retorna apenas metadados para playlists que você não criou/colabora.</div>
            </div>
          </div>
          <div class="card-grid">${others.map(playlistCardHTML).join('')}</div>`
        : ''
    }

    ${!showSaved && !mine.length && !others.length ? `<div class="empty-state">Nenhuma playlist corresponde aos filtros ativos.</div>` : ''}
  `;

  // Pre-select second option on right dropdown if available
  const rSel = document.getElementById('cmpRight');
  if (rSel && rSel.options.length > 1) rSel.selectedIndex = 1;
}

async function runPlaylistCompare() {
  const left = document.getElementById('cmpLeft')?.value;
  const right = document.getElementById('cmpRight')?.value;
  const out = document.getElementById('plCompareResult');
  if (!left || !right || left === right) {
    out.innerHTML = `<div class="section-sub">Selecione duas listas diferentes para comparar.</div>`;
    return;
  }
  out.innerHTML = `<div class="section-sub">Comparando...</div>`;
  try {
    const res = await api(`/api/playlists/compare?left=${encodeURIComponent(left)}&right=${encodeURIComponent(right)}`);
    window._lastCompareRes = res;
    renderCompareTab('common');
  } catch (err) {
    out.innerHTML = `<div class="section-sub">Erro: ${esc(err.message)}</div>`;
  }
}

function renderCompareTab(tab) {
  const res = window._lastCompareRes;
  const out = document.getElementById('plCompareResult');
  if (!res || !out) return;
  const list = tab === 'common' ? res.common : tab === 'left' ? res.only_left : res.only_right;
  const label =
    tab === 'common'
      ? `Em comum (${res.left.name} ∩ ${res.right.name})`
      : tab === 'left'
        ? `Só em ${res.left.name}`
        : `Só em ${res.right.name}`;
  const spIds = list.filter((t) => t.is_playable && t.spotify_id).map((t) => t.spotify_id);

  out.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
      <div class="chip-bar">
        <button class="tag-pill ${tab === 'common' ? 'tag-genre' : 'tag-meta'}" onclick="renderCompareTab('common')">Em comum (${res.common.length})</button>
        <button class="tag-pill ${tab === 'left' ? 'tag-genre' : 'tag-meta'}" onclick="renderCompareTab('left')">Só em ${esc(res.left.name)} (${res.only_left.length})</button>
        <button class="tag-pill ${tab === 'right' ? 'tag-genre' : 'tag-meta'}" onclick="renderCompareTab('right')">Só em ${esc(res.right.name)} (${res.only_right.length})</button>
      </div>
      ${
        spIds.length
          ? `<button class="btn btn-secondary btn-xs" onclick="openSmartPlaylistModal('explicit_tracks', null, '${escJs(label)}', window._lastCompareIds)">+ Salvar como playlist (${spIds.length})</button>`
          : ''
      }
    </div>
    ${
      list.length
        ? `<div class="credit-list" style="max-height:320px; overflow-y:auto;">
            ${list
              .slice(0, 150)
              .map(
                (t) => `
              <div class="credit-item" onclick="navigate('track/${t.id}')">
                <span><strong>${esc(t.title)}</strong> <span style="color:var(--text-secondary)">— ${esc(t.artist_names)}</span></span>
                <span class="credit-role">${esc(t.album_title)} ${t.year ? `(${t.year})` : ''}</span>
              </div>`
              )
              .join('')}
          </div>`
        : `<div class="section-sub">Nenhuma faixa nesta categoria.</div>`
    }
  `;
  window._lastCompareIds = spIds;
}

function savedTracksCardHTML(saved) {
  const badges = [];
  if (saved.unplayable_count > 0) {
    badges.push(`<span class="tag-pill tag-amber">${saved.unplayable_count} indisponíveis</span>`);
  }
  return `
    <div class="media-card" onclick="navigate('saved-tracks')">
      <div class="cover-wrap">
        <div class="cover-placeholder">${placeholderIcon('liked')}</div>
        <span class="lib-dot" title="Músicas Salvas"></span>
        <span class="year-badge">${saved.total_items || 0} faixas</span>
      </div>
      <div class="card-title" title="Músicas Salvas">Músicas Salvas</div>
      <div class="card-sub">Sua biblioteca</div>
      <div class="card-tags">${badges.join('')}</div>
    </div>
  `;
}

function playlistCardHTML(pl) {
  const badges = [];
  if (pl.unplayable_count > 0) badges.push(`<span class="tag-pill tag-amber">${pl.unplayable_count} indisponíveis</span>`);
  if (pl.duplicate_count > 0) badges.push(`<span class="tag-pill tag-style">${pl.duplicate_count} dup</span>`);
  return `
    <div class="media-card" onclick="navigate('playlist/${pl.id}')">
      <div class="cover-wrap">
        ${pl.cover_url ? `<img src="${esc(pl.cover_url)}" loading="lazy" alt="" />` : `<div class="cover-placeholder">${placeholderIcon('playlist')}</div>`}
        ${pl.is_owner ? `<span class="lib-dot" title="Sua playlist"></span>` : ''}
        <span class="year-badge">${pl.total_items || 0} faixas</span>
      </div>
      <div class="card-title" title="${esc(pl.name)}">${esc(pl.name)}</div>
      <div class="card-sub">${esc(pl.owner_name || 'Spotify')} ${pl.collaborative ? '• Colaborativa' : ''}</div>
      <div class="card-tags">${badges.join('')}</div>
    </div>
  `;
}

async function syncPlaylistsNow() {
  showToast('Sincronizando playlists do Spotify...');
  try {
    await api('/api/playlists/sync', { method: 'POST' });
    showToast('Playlists sincronizadas!');
    await renderCurrentRoute();
    await refreshStats();
  } catch (err) {
    showToast(`Erro ao sincronizar playlists: ${err.message}`);
  }
}

async function syncSavedTracksNow() {
  showToast('Sincronizando músicas salvas do Spotify...');
  try {
    await api('/api/saved-tracks/sync', { method: 'POST' });
    showToast('Músicas salvas sincronizadas!');
    await renderCurrentRoute();
    await refreshStats();
  } catch (err) {
    showToast(`Erro ao sincronizar músicas salvas: ${err.message}`);
  }
}

async function startPriorityEnrich(scopeType, entityId, label) {
  try {
    await api('/api/sync/enrich-scope', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scope_type: scopeType, entity_id: entityId, label }),
    });
    showToast(`Enriquecimento prioritário iniciado para "${label}"! Acompanhe na barra lateral.`);
  } catch (err) {
    showToast(err.message);
  }
}

async function removeSavedTrackFromList(trackId) {
  try {
    await api('/api/hygiene/actions/remove-tracks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track_ids: [trackId] }),
    });
    showToast('Faixa removida das Músicas Salvas!');
    await renderCurrentRoute();
    await refreshStats();
  } catch (err) {
    showToast(`Erro ao remover faixa: ${err.message}`);
  }
}

// ------------------------------------------------------------------
// Shared Interactive Raio-X + Track Table (Playlists & Músicas Salvas)
// ------------------------------------------------------------------
async function renderSavedTracks(container) {
  container.innerHTML = `<div class="loading-state">Carregando músicas salvas...</div>`;
  const data = await api('/api/saved-tracks');
  _plViewCache = { kind: 'saved', data, filters: _defaultTrackFilters() };
  _renderTrackCollectionView(container);
}

async function renderPlaylistDetail(container, playlistId) {
  container.innerHTML = `<div class="loading-state">Carregando playlist...</div>`;
  const pl = await api(`/api/playlists/${playlistId}`);
  _plViewCache = { kind: 'playlist', data: pl, filters: _defaultTrackFilters() };
  _renderTrackCollectionView(container);
}

function setPlFilter(key, val) {
  if (!_plViewCache) return;
  _plViewCache.filters[key] = val;
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function addPlFilterArray(key, val) {
  if (!_plViewCache || val === '' || val === null || val === undefined) return;
  const parsed = key === 'labels' ? Number(val) : val;
  const arr = _plViewCache.filters[key];
  if (!arr.includes(parsed)) arr.push(parsed);
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function togglePlFilterArray(key, val) {
  if (!_plViewCache) return;
  const parsed = key === 'labels' ? Number(val) : val;
  const arr = _plViewCache.filters[key];
  const idx = arr.indexOf(parsed);
  if (idx >= 0) arr.splice(idx, 1);
  else arr.push(parsed);
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function setPlDecade(d) {
  if (!_plViewCache) return;
  const f = _plViewCache.filters;
  if (String(f.year_min) === String(d) && String(f.year_max) === String(d + 9)) {
    f.year_min = '';
    f.year_max = '';
  } else {
    f.year_min = String(d);
    f.year_max = String(d + 9);
  }
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function clearPlFilters() {
  if (!_plViewCache) return;
  _plViewCache.filters = _defaultTrackFilters();
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function spinRandomPlaylistTrack() {
  if (!_plViewCache) return;
  const filtered = _applyPlFilters(_plViewCache.data.tracks || [], _plViewCache.filters);
  if (!filtered.length) {
    showToast('Nenhuma faixa corresponde aos filtros ativos.');
    return;
  }
  const pick = filtered[Math.floor(Math.random() * filtered.length)];
  if (pick) {
    showToast(`Sorteada: ${pick.title} — ${pick.artist_names}`);
    navigate(`track/${pick.id}`);
  }
}

function _matchTagList(trackVals, filterVals, mode) {
  if (!filterVals.length) return true;
  const set = new Set((trackVals || []).map((v) => String(v).toLowerCase()));
  if (mode === 'AND') return filterVals.every((v) => set.has(String(v).toLowerCase()));
  return filterVals.some((v) => set.has(String(v).toLowerCase()));
}

function _applyPlFilters(tracks, f) {
  const q = (f.q || '').trim().toLowerCase();
  const areaQ = (f.area || '').trim().toLowerCase();
  const yMin = f.year_min !== '' && f.year_min !== null ? Number(f.year_min) : null;
  const yMax = f.year_max !== '' && f.year_max !== null ? Number(f.year_max) : null;

  let out = tracks.filter((t) => {
    if (yMin !== null && (!t.year || Number(t.year) < yMin)) return false;
    if (yMax !== null && (!t.year || Number(t.year) > yMax)) return false;
    if (f.countries.length && !(t.countries || []).some((c) => f.countries.includes(c))) return false;
    if (areaQ && !(t.areas || []).some((a) => String(a).toLowerCase().includes(areaQ))) return false;
    if (f.labels.length && !(t.label_ids || []).some((lid) => f.labels.includes(Number(lid)))) return false;
    if (!_matchTagList(t.genres, f.genres, f.tag_mode)) return false;
    if (!_matchTagList(t.styles, f.styles, f.tag_mode)) return false;
    if (!_matchTagList(t.mb_tags, f.mb_tags, f.tag_mode)) return false;
    if (f.artist_type && !(t.artist_types || []).includes(f.artist_type)) return false;
    if (f.active_status && !(t.active_statuses || []).includes(f.active_status)) return false;
    if (f.primary_types.length && !f.primary_types.includes(t.primary_type || '')) return false;
    if (f.exclude_secondary.length && (t.secondary_types || []).some((s) => f.exclude_secondary.includes(s))) return false;
    if (f.libMode === 'saved_album' && !t.artist_has_saved_album) return false;
    if (f.libMode === 'orphan' && t.album_in_library) return false;
    if (f.libMode === 'no_artist_album' && t.artist_has_saved_album) return false;
    if (f.libMode === 'unplayable' && t.is_playable) return false;
    if (q) {
      const hay = `${t.title || ''} ${t.artist_names || ''} ${t.album_title || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (f.sort === 'year_asc') {
    out = [...out].sort((a, b) => (a.year || 9999) - (b.year || 9999));
  } else if (f.sort === 'year_desc') {
    out = [...out].sort((a, b) => (b.year || 0) - (a.year || 0));
  } else if (f.sort === 'rating_desc') {
    out = [...out].sort((a, b) => (b.discogs_rating || 0) - (a.discogs_rating || 0));
  } else if (f.sort === 'title_asc') {
    out = [...out].sort((a, b) => (a.title || '').localeCompare(b.title || ''));
  } else if (f.sort === 'artist_asc') {
    out = [...out].sort((a, b) => (a.artist_names || '').localeCompare(b.artist_names || ''));
  } else if (f.sort === 'dur_desc') {
    out = [...out].sort((a, b) => (b.duration_ms || 0) - (a.duration_ms || 0));
  } else if (f.sort === 'dur_asc') {
    out = [...out].sort((a, b) => (a.duration_ms || 9e9) - (b.duration_ms || 9e9));
  }
  return out;
}

function _renderTrackCollectionView(container) {
  if (!_plViewCache || !container) return;
  const { kind, data, filters: f } = _plViewCache;
  const isSaved = kind === 'saved';
  const allTracks = data.tracks || [];
  const filtered = _applyPlFilters(allTracks, f);
  const facets = data.facets || data.xray || { genres: [], styles: [], mb_tags: [], decades: [], countries: [], labels: [] };
  const canEdit = isSaved || !!(data.is_owner || data.collaborative);
  const hasFilter = !!(
    f.q ||
    f.year_min ||
    f.year_max ||
    f.countries.length ||
    f.area ||
    f.labels.length ||
    f.genres.length ||
    f.styles.length ||
    f.mb_tags.length ||
    f.artist_type ||
    f.active_status ||
    f.primary_types.length ||
    f.exclude_secondary.length ||
    f.libMode !== 'all'
  );

  window._currentFilteredPlIds = filtered.filter((t) => t.is_playable && t.spotify_id).map((t) => t.spotify_id);
  const collectionName = isSaved ? 'Músicas Salvas' : data.name;
  const labelMap = new Map((facets.labels || []).map((l) => [Number(l.id), l.name]));

  const filterDescParts = [
    ...f.genres,
    ...f.styles,
    ...f.mb_tags,
    f.year_min || f.year_max ? `${f.year_min || ''}–${f.year_max || ''}` : '',
    ...f.countries,
    ...f.labels.map((id) => labelMap.get(Number(id)) || `#${id}`),
    f.libMode === 'orphan'
      ? 'Avulsas'
      : f.libMode === 'saved_album'
        ? 'Algum álbum salvo'
        : f.libMode === 'no_artist_album'
          ? 'Nenhum álbum salvo'
          : '',
  ].filter(Boolean);
  const subPlName = filterDescParts.length
    ? `${collectionName} — ${filterDescParts.slice(0, 3).join(' · ')}`
    : `${collectionName} (Recorte)`;

  const decades = (facets.decades || []).length
    ? facets.decades.map((d) => d.decade)
    : [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];
  const decadeCountMap = new Map((facets.decades || []).map((d) => [Number(d.decade), d.count]));
  const primaryOpts = ['Album', 'EP', 'Single'];
  const excludeOpts = ['Live', 'Compilation', 'Soundtrack', 'Remix'];
  const unplayableCount = allTracks.filter((t) => !t.is_playable).length;
  const hasArtistAlbumCount = allTracks.filter((t) => t.artist_has_saved_album).length;
  const noArtistAlbumCount = allTracks.length - hasArtistAlbumCount;
  const filteredDurMs = filtered.reduce((acc, t) => acc + (t.duration_ms || 0), 0);

  const activeChips = [];
  f.genres.forEach((v) => activeChips.push(`<span class="tag-pill tag-genre" onclick="togglePlFilterArray('genres','${escJs(v)}')">Gênero: ${esc(v)} ×</span>`));
  f.styles.forEach((v) => activeChips.push(`<span class="tag-pill tag-style" onclick="togglePlFilterArray('styles','${escJs(v)}')">Estilo: ${esc(v)} ×</span>`));
  f.mb_tags.forEach((v) => activeChips.push(`<span class="tag-pill tag-mb" onclick="togglePlFilterArray('mb_tags','${escJs(v)}')">Tag: ${esc(v)} ×</span>`));
  f.countries.forEach((v) => activeChips.push(`<span class="tag-pill tag-amber" onclick="togglePlFilterArray('countries','${escJs(v)}')">País: ${esc(v)} ×</span>`));
  f.labels.forEach((id) => activeChips.push(`<span class="tag-pill tag-meta" onclick="togglePlFilterArray('labels', ${Number(id)})">Selo: ${esc(labelMap.get(Number(id)) || id)} ×</span>`));

  container.innerHTML = `
    <div class="hero">
      <div class="hero-cover">
        ${
          !isSaved && data.cover_url
            ? `<img src="${esc(data.cover_url)}" alt="" />`
            : `<div class="cover-placeholder">${placeholderIcon(isSaved ? 'liked' : 'playlist')}</div>`
        }
      </div>
      <div class="hero-info">
        <div class="hero-kicker">${
          isSaved
            ? 'Playlist • Sua biblioteca'
            : `Playlist ${data.is_owner ? '• Sua' : data.collaborative ? '• Colaborativa' : '• De terceiros'}`
        }</div>
        <h1 class="hero-title">${esc(collectionName)}</h1>
        ${!isSaved && data.description ? `<div style="color:var(--text-secondary)">${esc(data.description)}</div>` : ''}
        <div class="hero-meta">
          ${!isSaved ? `<span>Por <strong>${esc(data.owner_name || 'Spotify')}</strong></span>` : ''}
          <span>${!isSaved ? '• ' : ''}${allTracks.length || data.total_items || data.total_all || 0} faixas</span>
          ${data.duration_ms ? `<span>• ${fmtAlbumDur(data.duration_ms)}</span>` : ''}
          ${
            allTracks.length
              ? `<span>• ${data.saved_album_tracks || 0} em álbuns salvos · ${data.orphan_tracks || 0} avulsas</span>`
              : ''
          }
        </div>
        <div class="hero-actions">
          <a class="btn btn-primary btn-sm" href="${esc(isSaved ? 'https://open.spotify.com/collection/tracks' : data.spotify_url || '#')}" target="_blank">▶ Abrir no Spotify</a>
          <button class="btn btn-secondary btn-sm" onclick="${isSaved ? 'syncSavedTracksNow()' : 'syncPlaylistsNow()'}">↻ Atualizar</button>
          ${
            allTracks.length
              ? `<button class="btn btn-secondary btn-sm" onclick="spinRandomPlaylistTrack()" title="Sortear uma faixa respeitando os filtros ativos">↻ Sortear faixa</button>
                 <button class="btn btn-ghost btn-sm" onclick="startPriorityEnrich('${isSaved ? 'saved_tracks' : 'playlist'}', ${isSaved ? 'null' : data.id}, '${escJs(collectionName)}')" title="Enriquecer primeiro os álbuns desta lista no MusicBrainz e Discogs">⚡ Enriquecer álbuns</button>`
              : ''
          }
        </div>
      </div>
    </div>

    ${
      allTracks.length
        ? `
          <div class="filter-panel">
            <div class="filter-row">
              <div class="filter-group" style="flex:1; min-width:180px;">
                <label>Filtrar por texto</label>
                <input type="text" value="${esc(f.q)}" placeholder="Faixa, artista ou álbum..." onchange="setPlFilter('q', this.value)" />
              </div>
              <div class="filter-group" style="min-width:95px;">
                <label>Ano mín.</label>
                <input type="number" value="${esc(f.year_min)}" placeholder="${facets.min_year || 1950}" onchange="setPlFilter('year_min', this.value)" />
              </div>
              <div class="filter-group" style="min-width:95px;">
                <label>Ano máx.</label>
                <input type="number" value="${esc(f.year_max)}" placeholder="${facets.max_year || 2026}" onchange="setPlFilter('year_max', this.value)" />
              </div>
              <div class="filter-group">
                <label>País (Artista)</label>
                <select onchange="addPlFilterArray('countries', this.value); this.value=''">
                  <option value="">+ Adicionar país (${(facets.countries || []).length})...</option>
                  ${(facets.countries || []).map((c) => `<option value="${esc(c.code)}">${esc(c.code)} (${c.count})</option>`).join('')}
                </select>
              </div>
              <div class="filter-group">
                <label>Cidade / Área</label>
                <input type="text" value="${esc(f.area)}" placeholder="Ex: London, Rio..." onchange="setPlFilter('area', this.value)" />
              </div>
              <div class="filter-group">
                <label>Selo / Gravadora</label>
                <select onchange="addPlFilterArray('labels', this.value); this.value=''">
                  <option value="">+ Selecionar selo (${(facets.labels || []).length})...</option>
                  ${(facets.labels || []).map((l) => `<option value="${l.id}">${esc(l.name)} (${l.count})</option>`).join('')}
                </select>
              </div>
              <div class="filter-group">
                <label>Ordenar por</label>
                <select onchange="setPlFilter('sort', this.value)">
                  <option value="default" ${f.sort === 'default' ? 'selected' : ''}>Ordem original</option>
                  <option value="year_asc" ${f.sort === 'year_asc' ? 'selected' : ''}>Época original (antigo → novo)</option>
                  <option value="year_desc" ${f.sort === 'year_desc' ? 'selected' : ''}>Época original (novo → antigo)</option>
                  <option value="rating_desc" ${f.sort === 'rating_desc' ? 'selected' : ''}>Maior nota Discogs</option>
                  <option value="artist_asc" ${f.sort === 'artist_asc' ? 'selected' : ''}>Artista (A–Z)</option>
                  <option value="title_asc" ${f.sort === 'title_asc' ? 'selected' : ''}>Faixa (A–Z)</option>
                  <option value="dur_desc" ${f.sort === 'dur_desc' ? 'selected' : ''}>Maior duração</option>
                  <option value="dur_asc" ${f.sort === 'dur_asc' ? 'selected' : ''}>Menor duração</option>
                </select>
              </div>
            </div>

            <div class="filter-row">
              <div class="filter-group">
                <label>Gênero (Discogs)</label>
                <select onchange="addPlFilterArray('genres', this.value); this.value=''">
                  <option value="">+ Selecionar gênero (${(facets.genres || []).length})...</option>
                  ${(facets.genres || []).map((g) => `<option value="${esc(g.name)}">${esc(g.name)} (${g.count})</option>`).join('')}
                </select>
              </div>
              <div class="filter-group">
                <label>Estilo (Discogs)</label>
                <select onchange="addPlFilterArray('styles', this.value); this.value=''">
                  <option value="">+ Selecionar estilo (${(facets.styles || []).length})...</option>
                  ${(facets.styles || []).map((s) => `<option value="${esc(s.name)}">${esc(s.name)} (${s.count})</option>`).join('')}
                </select>
              </div>
              <div class="filter-group">
                <label>Tag (MusicBrainz)</label>
                <select onchange="addPlFilterArray('mb_tags', this.value); this.value=''">
                  <option value="">+ Selecionar tag (${(facets.mb_tags || []).length})...</option>
                  ${(facets.mb_tags || []).map((t) => `<option value="${esc(t.name)}">${esc(t.name)} (${t.count})</option>`).join('')}
                </select>
              </div>
              <div class="filter-group" style="min-width:105px;">
                <label>Lógica Tags</label>
                <select onchange="setPlFilter('tag_mode', this.value)">
                  <option value="OR" ${f.tag_mode === 'OR' ? 'selected' : ''}>Qualquer (OU)</option>
                  <option value="AND" ${f.tag_mode === 'AND' ? 'selected' : ''}>Todos (E)</option>
                </select>
              </div>
              <div class="filter-group" style="min-width:120px;">
                <label>Tipo Artista</label>
                <select onchange="setPlFilter('artist_type', this.value)">
                  <option value="">Todos</option>
                  <option value="Group" ${f.artist_type === 'Group' ? 'selected' : ''}>Banda / Grupo</option>
                  <option value="Person" ${f.artist_type === 'Person' ? 'selected' : ''}>Artista Solo</option>
                  <option value="Orchestra" ${f.artist_type === 'Orchestra' ? 'selected' : ''}>Orquestra</option>
                  <option value="Choir" ${f.artist_type === 'Choir' ? 'selected' : ''}>Coral</option>
                </select>
              </div>
              <div class="filter-group" style="min-width:115px;">
                <label>Atividade</label>
                <select onchange="setPlFilter('active_status', this.value)">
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
                  const cnt = decadeCountMap.get(Number(d));
                  return `<span class="chip ${active ? 'active' : ''}" onclick="setPlDecade(${d})">${d}s${cnt ? ` (${cnt})` : ''}</span>`;
                })
                .join('')}
              <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin:0 4px 0 12px;">BIBLIOTECA:</span>
              <span class="chip ${f.libMode === 'all' ? 'active' : ''}" onclick="setPlFilter('libMode','all')">Todas (${allTracks.length})</span>
              <span class="chip ${f.libMode === 'saved_album' ? 'active' : ''}" onclick="setPlFilter('libMode','saved_album')" title="Faixas de artistas que possuem pelo menos um álbum salvo na sua biblioteca">Algum álbum salvo (${hasArtistAlbumCount})</span>
              <span class="chip ${f.libMode === 'no_artist_album' ? 'active' : ''}" onclick="setPlFilter('libMode','no_artist_album')" title="Faixas de artistas que não têm nenhum álbum salvo na sua biblioteca">Nenhum álbum salvo (${noArtistAlbumCount})</span>
              <span class="chip ${f.libMode === 'orphan' ? 'active' : ''}" onclick="setPlFilter('libMode','orphan')" title="Faixas cujo álbum específico não está salvo na sua biblioteca">Avulsas (${data.orphan_tracks || 0})</span>
              ${unplayableCount ? `<span class="chip exclude ${f.libMode === 'unplayable' ? 'active' : ''}" onclick="setPlFilter('libMode','unplayable')">Indisponíveis (${unplayableCount})</span>` : ''}
            </div>

            <div class="chip-bar">
              <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin-right:4px;">TIPO:</span>
              ${primaryOpts
                .map((t) => `<span class="chip ${f.primary_types.includes(t) ? 'active' : ''}" onclick="togglePlFilterArray('primary_types','${t}')">${t}</span>`)
                .join('')}
              <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin:0 4px 0 12px;">EXCLUIR:</span>
              ${excludeOpts
                .map((t) => `<span class="chip exclude ${f.exclude_secondary.includes(t) ? 'active' : ''}" onclick="togglePlFilterArray('exclude_secondary','${t}')">Sem ${t}</span>`)
                .join('')}
            </div>

            ${activeChips.length ? `<div class="chip-bar" style="padding-top:6px; border-top:1px solid var(--border);">${activeChips.join('')}</div>` : ''}
          </div>

          <div class="section-head" style="margin-top:8px;">
            <div>
              <h2>Faixas <span class="section-sub">(${filtered.length}${hasFilter ? ` de ${allTracks.length}` : ''}${filteredDurMs ? ` • ${fmtAlbumDur(filteredDurMs)}` : ''})</span></h2>
            </div>
            <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
              ${hasFilter ? `<button class="btn btn-ghost btn-sm" onclick="clearPlFilters()">Limpar filtros</button>` : ''}
              ${
                window._currentFilteredPlIds.length
                  ? `<button class="btn btn-primary btn-sm" onclick="openSmartPlaylistModal('explicit_tracks', null, '${escJs(subPlName)}', window._currentFilteredPlIds)">+ Criar playlist ${hasFilter ? 'do recorte' : 'desta ordem'} (${window._currentFilteredPlIds.length})</button>`
                  : ''
              }
            </div>
          </div>

          ${
            filtered.length
              ? `
                <table class="track-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Faixa</th>
                      <th>Álbum</th>
                      <th>Ano</th>
                      <th style="text-align:right">Duração</th>
                      ${canEdit ? '<th></th>' : ''}
                    </tr>
                  </thead>
                  <tbody>
                    ${filtered
                      .map(
                        (t, idx) => `
                      <tr class="track-row" style="${t.is_playable ? '' : 'opacity:0.5'}">
                        <td class="track-num">${isSaved ? idx + 1 : t.position}</td>
                        <td onclick="navigate('track/${t.id}')">
                          <div style="font-weight:600;">
                            ${esc(t.title)}
                            ${!t.is_playable ? '<span class="tag-pill tag-amber">Indisponível</span>' : ''}
                          </div>
                          <div style="font-size:12px; color:var(--text-secondary);">${esc(t.artist_names)}</div>
                        </td>
                        <td onclick="navigate('album/${t.album_id}')" style="color:var(--text-secondary); font-size:13px;">
                          <span title="${t.album_in_library ? 'Álbum salvo na biblioteca' : 'Faixa avulsa (álbum não salvo)'}" style="color:${t.album_in_library ? 'var(--accent)' : 'var(--text-muted)'}; margin-right:5px;">●</span>${esc(t.album_title)}
                        </td>
                        <td style="color:var(--text-muted); font-size:12px;">${t.year || ''}</td>
                        <td class="track-dur">${fmtMs(t.duration_ms)}</td>
                        ${
                          canEdit
                            ? isSaved
                              ? `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="event.stopPropagation(); removeSavedTrackFromList(${t.id})">×</button></td>`
                              : `<td style="text-align:right"><button class="btn btn-ghost btn-xs" onclick="event.stopPropagation(); removePlaylistItems(${data.id}, ['${escJs(t.spotify_id)}'])">×</button></td>`
                            : ''
                        }
                      </tr>`
                      )
                      .join('')}
                  </tbody>
                </table>
              `
              : `<div class="empty-state">Nenhuma faixa corresponde aos filtros ativos. <button class="btn btn-ghost btn-xs" onclick="clearPlFilters()">Limpar filtros</button></div>`
          }
        `
        : `<div class="empty-state">
            ${
              isSaved
                ? 'Nenhuma música salva sincronizada ainda. Clique em "Atualizar" para importar do Spotify.'
                : canEdit
                  ? 'Esta playlist está vazia ou ainda não teve as faixas sincronizadas.'
                  : 'A API 2026 do Spotify não permite listar faixas de playlists públicas de terceiros.'
            }
          </div>`
    }
  `;
}

// ------------------------------------------------------------------
// Smart Playlist Creator Modal
// ------------------------------------------------------------------
let _smartModalCtx = { sourceType: 'filters', entityId: null, defaultName: '', explicitTrackIds: null };

async function openSmartPlaylistModal(sourceType, entityId, defaultName, explicitTrackIds = null) {
  _smartModalCtx = { sourceType, entityId, defaultName, explicitTrackIds };
  const modal = document.getElementById('playlistModal');
  const body = document.getElementById('playlistModalBody');
  modal.classList.remove('hidden');

  let ownedPlaylists = [];
  try {
    const res = await api('/api/playlists');
    ownedPlaylists = (res.items || []).filter((p) => p.is_owner || p.collaborative);
  } catch {}

  const isExplicit = sourceType === 'explicit_tracks';

  body.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <h3>Criar Playlist Inteligente no Spotify</h3>
      <button class="icon-btn" onclick="closeSmartPlaylistModal()">×</button>
    </div>

    <div class="modal-field">
      <label>Destino</label>
      <select id="spTargetPl" onchange="document.getElementById('spNewFields').classList.toggle('hidden', !!this.value)">
        <option value="">+ Criar nova playlist</option>
        ${ownedPlaylists.map((p) => `<option value="${p.id}">Adicionar à existente: ${esc(p.name)}</option>`).join('')}
      </select>
    </div>

    <div id="spNewFields" style="display:flex; flex-direction:column; gap:10px;">
      <div class="modal-field">
        <label>Nome da Playlist</label>
        <input type="text" id="spPlName" value="${esc(defaultName || 'BibSort Mix')}" />
      </div>
      <div class="modal-field">
        <label>Descrição</label>
        <input type="text" id="spPlDesc" value="Gerada pelo BibSort (Spotify + MusicBrainz + Discogs)" />
      </div>
      <label style="display:flex; align-items:center; gap:8px; font-size:13px; cursor:pointer;">
        <input type="checkbox" id="spPlPublic" class="sel-check" /> Tornar playlist pública
      </label>
    </div>

    <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
      ${
        isExplicit
          ? ''
          : `
            <div class="modal-field">
              <label>Seleção de faixas</label>
              <select id="spPlStrategy" onchange="updateSmartPlaylistPreview()">
                <option value="sample_per_album">Amostra por álbum</option>
                <option value="all">Todas as faixas</option>
                <option value="saved_only">Apenas músicas curtidas</option>
              </select>
            </div>
            <div class="modal-field">
              <label>Faixas por álbum (amostra)</label>
              <input type="number" id="spPlPerAlbum" value="2" min="1" max="20" onchange="updateSmartPlaylistPreview()" />
            </div>`
      }
      <div class="modal-field">
        <label>Máximo de faixas</label>
        <input type="number" id="spPlMax" value="${isExplicit ? Math.max(60, (explicitTrackIds || []).length) : 60}" min="1" max="500" onchange="updateSmartPlaylistPreview()" />
      </div>
      <div class="modal-field" style="justify-content:flex-end;">
        <label style="display:flex; align-items:center; gap:8px; font-size:13px; text-transform:none; cursor:pointer;">
          <input type="checkbox" id="spPlShuffle" class="sel-check" ${isExplicit ? '' : 'checked'} onchange="updateSmartPlaylistPreview()" /> Embaralhar ordem
        </label>
      </div>
    </div>

    <div class="panel-box" style="margin:0; padding:10px 12px;" id="spPlPreview">Calculando prévia...</div>

    <div style="display:flex; justify-content:flex-end; gap:8px;">
      <button class="btn btn-ghost btn-sm" onclick="closeSmartPlaylistModal()">Cancelar</button>
      <button class="btn btn-primary btn-sm" id="spPlCreateBtn" onclick="submitSmartPlaylist()">▶ Criar no Spotify</button>
    </div>
  `;

  await updateSmartPlaylistPreview();
}

function closeSmartPlaylistModal() {
  document.getElementById('playlistModal').classList.add('hidden');
}

function _smartPlaylistPayload() {
  return {
    source_type: _smartModalCtx.sourceType,
    entity_id: _smartModalCtx.entityId,
    filters: _smartModalCtx.sourceType === 'filters' ? state.filters : null,
    track_spotify_ids: _smartModalCtx.explicitTrackIds || null,
    target_playlist_id: document.getElementById('spTargetPl')?.value || null,
    name: document.getElementById('spPlName')?.value || '',
    description: document.getElementById('spPlDesc')?.value || '',
    public: !!document.getElementById('spPlPublic')?.checked,
    strategy: document.getElementById('spPlStrategy')?.value || 'all',
    per_album: Number(document.getElementById('spPlPerAlbum')?.value || 2),
    max_tracks: Number(document.getElementById('spPlMax')?.value || 100),
    shuffle: !!document.getElementById('spPlShuffle')?.checked,
  };
}

async function updateSmartPlaylistPreview() {
  const el = document.getElementById('spPlPreview');
  if (!el) return;
  try {
    const res = await api('/api/playlists/preview-smart', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(_smartPlaylistPayload()),
    });
    el.innerHTML = `<strong>${res.count} faixas</strong> selecionadas • ${fmtAlbumDur(res.duration_ms) || '0 min'}`;
  } catch (err) {
    el.textContent = `Erro na prévia: ${err.message}`;
  }
}

async function submitSmartPlaylist() {
  const btn = document.getElementById('spPlCreateBtn');
  btn.disabled = true;
  btn.textContent = 'Criando...';
  try {
    const res = await api('/api/playlists/create-smart', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(_smartPlaylistPayload()),
    });
    closeSmartPlaylistModal();
    showToast(`Playlist criada com ${res.tracks_added} faixas!`);
    if (res.playlist_id) navigate(`playlist/${res.playlist_id}`);
  } catch (err) {
    showToast(err.message);
    btn.disabled = false;
    btn.textContent = '▶ Criar no Spotify';
  }
}
