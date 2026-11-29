/* BibSort v3 — Playlists View, Músicas Salvas, Raio-X Interativo, Comparador & Smart Playlist Creator */

let _plViewCache = null; // { kind: 'playlist'|'saved', data, filters }

function _defaultTrackFilters() {
  return { q: '', style: '', decade: null, country: '', labelId: null, libMode: 'all', sort: 'default' };
}

async function renderPlaylists(container) {
  container.innerHTML = `<div class="loading-state">Carregando playlists...</div>`;
  const data = await api('/api/playlists');
  const all = data.items || [];
  const saved = data.saved_tracks || { total_items: 0, unplayable_count: 0 };
  const mine = all.filter((p) => p.is_owner || p.collaborative);
  const others = all.filter((p) => !p.is_owner && !p.collaborative);

  const compareOpts = [
    `<option value="saved">Músicas Salvas (${saved.total_items || 0})</option>`,
    ...mine.map((p) => `<option value="${p.id}">${esc(p.name)} (${p.total_items || 0})</option>`),
  ].join('');

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Playlists <span class="section-sub">(${all.length + 1})</span></h2>
        <div class="section-sub">Explore suas playlists com Raio-X de estilos/décadas/países ou crie playlists inteligentes a partir de qualquer filtro.</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" onclick="openSmartPlaylistModal('filters', null, 'Nova Playlist Inteligente')">+ Criar Playlist Inteligente</button>
        <button class="btn btn-ghost btn-sm" onclick="document.getElementById('plCompareBox').classList.toggle('hidden')">⇄ Comparar</button>
        <button class="btn btn-secondary btn-sm" onclick="syncPlaylistsNow()">↻ Sincronizar Playlists</button>
      </div>
    </div>

    <div class="panel-box hidden" id="plCompareBox" style="margin-bottom:16px;">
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

    <div class="section-head"><h2>Minhas Playlists & Colaborativas <span class="section-sub">(${mine.length + 1})</span></h2></div>
    <div class="card-grid">
      ${savedTracksCardHTML(saved)}
      ${mine.map(playlistCardHTML).join('')}
    </div>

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

function togglePlFilter(key, val) {
  if (!_plViewCache) return;
  const f = _plViewCache.filters;
  f[key] = f[key] === val ? (key === 'decade' || key === 'labelId' ? null : '') : val;
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function setPlFilter(key, val) {
  if (!_plViewCache) return;
  _plViewCache.filters[key] = val;
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function clearPlFilters() {
  if (!_plViewCache) return;
  _plViewCache.filters = _defaultTrackFilters();
  _renderTrackCollectionView(document.getElementById('appContent'));
}

function _applyPlFilters(tracks, f) {
  const q = (f.q || '').trim().toLowerCase();
  let out = tracks.filter((t) => {
    if (f.style && !(t.styles || []).includes(f.style)) return false;
    if (f.decade !== null && t.decade !== f.decade) return false;
    if (f.country && !(t.countries || []).includes(f.country)) return false;
    if (f.labelId !== null && !(t.label_ids || []).includes(f.labelId)) return false;
    if (f.libMode === 'saved_album' && !t.album_in_library) return false;
    if (f.libMode === 'orphan' && t.album_in_library) return false;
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
  } else if (f.sort === 'title_asc') {
    out = [...out].sort((a, b) => (a.title || '').localeCompare(b.title || ''));
  } else if (f.sort === 'artist_asc') {
    out = [...out].sort((a, b) => (a.artist_names || '').localeCompare(b.artist_names || ''));
  } else if (f.sort === 'dur_desc') {
    out = [...out].sort((a, b) => (b.duration_ms || 0) - (a.duration_ms || 0));
  }
  return out;
}

function _renderTrackCollectionView(container) {
  if (!_plViewCache || !container) return;
  const { kind, data, filters: f } = _plViewCache;
  const isSaved = kind === 'saved';
  const allTracks = data.tracks || [];
  const filtered = _applyPlFilters(allTracks, f);
  const xray = data.xray || { styles: [], decades: [], countries: [], labels: [] };
  const canEdit = isSaved || !!(data.is_owner || data.collaborative);
  const hasFilter = !!(f.q || f.style || f.decade !== null || f.country || f.labelId !== null || f.libMode !== 'all');

  window._currentFilteredPlIds = filtered.filter((t) => t.is_playable && t.spotify_id).map((t) => t.spotify_id);
  const collectionName = isSaved ? 'Músicas Salvas' : data.name;
  const filterDescParts = [
    f.style ? f.style : '',
    f.decade !== null ? `${f.decade}s` : '',
    f.country ? f.country : '',
    f.libMode === 'orphan' ? 'Avulsas' : f.libMode === 'saved_album' ? 'Álbuns salvos' : '',
  ].filter(Boolean);
  const subPlName = filterDescParts.length ? `${collectionName} — ${filterDescParts.join(' · ')}` : `${collectionName} (Recorte)`;

  const activeStyle = 'outline:2px solid var(--accent); outline-offset:1px;';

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
              ? `<button class="btn btn-ghost btn-sm" onclick="startPriorityEnrich('${isSaved ? 'saved_tracks' : 'playlist'}', ${isSaved ? 'null' : data.id}, '${escJs(collectionName)}')" title="Enriquecer primeiro os álbuns desta lista no MusicBrainz e Discogs">⚡ Enriquecer álbuns</button>`
              : ''
          }
        </div>
      </div>
    </div>

    ${
      allTracks.length
        ? `
          <div class="metrics-grid">
            <div class="metric-box">
              <div class="metric-label">Top Estilos (Discogs) — clique para filtrar</div>
              <div class="card-tags" style="margin-top:6px;">
                ${xray.styles.slice(0, 6).map((s) => `<span class="tag-pill tag-style" style="${f.style === s.name ? activeStyle : ''}" onclick="togglePlFilter('style','${escJs(s.name)}')">${esc(s.name)} (${s.count})</span>`).join('') || '<span class="section-sub">Use "Enriquecer álbuns" para preencher</span>'}
              </div>
            </div>
            <div class="metric-box">
              <div class="metric-label">Décadas Originais</div>
              <div class="card-tags" style="margin-top:6px;">
                ${xray.decades.map((d) => `<span class="tag-pill tag-meta" style="cursor:pointer; ${f.decade === d.decade ? activeStyle : ''}" onclick="togglePlFilter('decade', ${d.decade})">${d.decade}s (${d.count})</span>`).join('') || '—'}
              </div>
            </div>
            <div class="metric-box">
              <div class="metric-label">Países (MusicBrainz)</div>
              <div class="card-tags" style="margin-top:6px;">
                ${xray.countries.slice(0, 6).map((c) => `<span class="tag-pill tag-amber" style="cursor:pointer; ${f.country === c.code ? activeStyle : ''}" onclick="togglePlFilter('country','${escJs(c.code)}')">${esc(c.code)} (${c.count})</span>`).join('') || '—'}
              </div>
            </div>
            <div class="metric-box">
              <div class="metric-label">Top Selos</div>
              <div class="card-tags" style="margin-top:6px;">
                ${xray.labels.slice(0, 5).map((l) => `<span class="tag-pill tag-genre" style="${f.labelId === l.id ? activeStyle : ''}" onclick="togglePlFilter('labelId', ${l.id})">${esc(l.name)} (${l.count})</span>`).join('') || '—'}
              </div>
            </div>
          </div>

          <div class="pl-toolbar">
            <input type="text" class="inline-input" value="${esc(f.q)}" placeholder="Filtrar nesta lista..."
              onchange="setPlFilter('q', this.value)" />
            <select class="inline-select" onchange="setPlFilter('sort', this.value)">
              <option value="default" ${f.sort === 'default' ? 'selected' : ''}>Ordem original</option>
              <option value="year_asc" ${f.sort === 'year_asc' ? 'selected' : ''}>Ano original (antigo → novo)</option>
              <option value="year_desc" ${f.sort === 'year_desc' ? 'selected' : ''}>Ano original (novo → antigo)</option>
              <option value="artist_asc" ${f.sort === 'artist_asc' ? 'selected' : ''}>Artista (A–Z)</option>
              <option value="title_asc" ${f.sort === 'title_asc' ? 'selected' : ''}>Faixa (A–Z)</option>
              <option value="dur_desc" ${f.sort === 'dur_desc' ? 'selected' : ''}>Maior duração</option>
            </select>
            <div class="chip-bar">
              <button class="tag-pill ${f.libMode === 'all' ? 'tag-genre' : 'tag-meta'}" onclick="setPlFilter('libMode','all')">Todas (${allTracks.length})</button>
              <button class="tag-pill ${f.libMode === 'saved_album' ? 'tag-genre' : 'tag-meta'}" onclick="setPlFilter('libMode','saved_album')">Álbum salvo (${data.saved_album_tracks || 0})</button>
              <button class="tag-pill ${f.libMode === 'orphan' ? 'tag-genre' : 'tag-meta'}" onclick="setPlFilter('libMode','orphan')">Avulsas (${data.orphan_tracks || 0})</button>
            </div>
            <div style="margin-left:auto; display:flex; gap:8px; align-items:center;">
              ${hasFilter ? `<button class="btn btn-ghost btn-xs" onclick="clearPlFilters()">Limpar filtros (${filtered.length}/${allTracks.length})</button>` : ''}
              ${
                hasFilter && window._currentFilteredPlIds.length
                  ? `<button class="btn btn-primary btn-xs" onclick="openSmartPlaylistModal('explicit_tracks', null, '${escJs(subPlName)}', window._currentFilteredPlIds)">+ Criar playlist do recorte (${window._currentFilteredPlIds.length})</button>`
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
