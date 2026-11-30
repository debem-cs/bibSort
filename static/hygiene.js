/* BibSort v3 — Integrated Library Hygiene & Audit Module */

async function renderHygiene(container) {
  container.innerHTML = `<div class="loading-state">Auditando biblioteca...</div>`;
  const summary = await api('/api/hygiene/summary');
  const c = summary.counts || {};
  const h = state.hygiene;

  const nfCountMap = {
    all: c.not_followed_all,
    albums: c.not_followed_albums,
    tracks: c.not_followed_tracks,
    playlists: c.not_followed_playlists,
    either: c.not_followed_either,
  };
  const fwCountMap = {
    all: c.followed_no_all,
    albums: c.followed_no_albums,
    tracks: c.followed_no_tracks,
    playlists: c.followed_no_playlists,
    either: c.followed_no_either,
  };

  const nfCount = nfCountMap[h.nfMode] ?? c.not_followed_all ?? 0;
  const fwCount = fwCountMap[h.fwMode] ?? c.followed_no_all ?? 0;
  const unavailTotal = (c.unavailable_albums || 0) + (c.unavailable_saved_tracks || 0);

  const categories = [
    {
      id: 'not_followed',
      title: 'Salvos que não sigo',
      count: nfCount,
      desc: 'Artistas presentes nos seus álbuns salvos, curtidas ou playlists que você ainda não segue.',
    },
    {
      id: 'followed_no_saved',
      title: 'Sigo sem salvos',
      count: fwCount,
      desc: 'Artistas que você segue mas dos quais não possui álbum salvo, curtida ou faixa em playlist.',
    },
    {
      id: 'duplicates',
      title: 'Álbuns Duplicados',
      count: c.duplicate_groups || 0,
      desc: 'Mesmo álbum salvo mais de uma vez (relicenciamento do Spotify ou original + remaster/deluxe).',
    },
    {
      id: 'unavailable',
      title: 'Faixas & Álbuns Removidos',
      count: unavailTotal,
      desc: 'Álbuns ou músicas curtidas indisponíveis/cinzas por perda de licença ou bloqueio regional.',
    },
    {
      id: 'playlist_issues',
      title: 'Saúde das Playlists',
      count: c.playlist_issues || 0,
      desc: 'Faixas duplicadas ou removidas/indisponíveis dentro das suas playlists próprias ou colaborativas.',
    },
    {
      id: 'singles',
      title: 'Singles como Álbum',
      count: c.singles_in_albums || 0,
      desc: 'Singles ou micro-lançamentos (≤ 3 faixas) misturados na sua estante de álbuns salvos.',
    },
    {
      id: 'compilations',
      title: 'Coletâneas & Various',
      count: c.compilations_in_albums || 0,
      desc: 'Coletâneas (Greatest Hits / Best Of) e discos de Various Artists salvos entre álbuns de estúdio.',
    },
    {
      id: 'remasters',
      title: 'Remasters & Deluxe',
      count: c.remasters_deluxe || 0,
      desc: 'Edições com sufixos Remaster, Deluxe, Expanded ou Anniversary (muitas vezes com faixas bônus ou ano alterado).',
    },
    {
      id: 'dup_artists',
      title: 'Perfis Duplicados',
      count: c.duplicate_artists || 0,
      desc: 'Mesmo nome de artista aparecendo sob dois perfis (IDs) diferentes no Spotify na sua biblioteca.',
    },
  ];

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Higiene & Auditoria da Biblioteca</h2>
        <div class="section-sub">Todos os artefatos detectados na sua conta, prontos para revisar e resolver.</div>
      </div>
    </div>

    <div class="hygiene-banner" data-about="hygiene:batch_actions">
      <div style="display:flex; flex-direction:column; gap:6px;">
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          ${
            summary.has_write_scopes
              ? `<span class="tag-pill tag-genre">Escrita no Spotify autorizada</span>`
              : `<span class="tag-pill tag-amber">Somente leitura — autorize escrita para aplicar correções em 1 clique</span>`
          }
          <span class="tag-pill tag-meta">Curtidas: ${summary.saved_tracks_count || 0}</span>
          <span class="tag-pill tag-meta">Playlists: ${summary.playlists_count || 0}</span>
          ${
            summary.last_availability_scan
              ? `<span class="tag-pill tag-style">Faixas tocáveis verificadas</span>`
              : `<span class="tag-pill tag-amber">Execute o scan para detectar faixas removidas</span>`
          }
        </div>
        <div class="section-sub" style="font-size:12px;">
          O scan verifica disponibilidade real (<code>market=from_token</code>) dos álbuns salvos, músicas curtidas e playlists próprias.
        </div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" onclick="startHygieneScan()">Escanear Tudo (Saúde + Curtidas + Playlists)</button>
        ${
          !summary.has_write_scopes
            ? `<button class="btn btn-primary btn-sm" onclick="authorizeSpotifyWrite()">Autorizar escrita no Spotify</button>`
            : ''
        }
      </div>
    </div>

    <div class="hygiene-cat-grid">
      ${categories
        .map(
          (cat) => {
            const aboutMap = {
              not_followed: 'hygiene:not_followed',
              followed_no_saved: 'hygiene:followed_no_saved',
              duplicates: 'hygiene:duplicates',
              dup_artists: 'hygiene:dup_artists',
              duplicate_artists: 'hygiene:dup_artists',
              unavailable: 'hygiene:unavailable',
              playlist_issues: 'hygiene:playlist_issues',
            };
            const ak = aboutMap[cat.id] || 'nav:hygiene';
            return `
        <button class="hygiene-cat-card ${h.tab === cat.id ? 'active' : ''}" data-about="${ak}" onclick="setHygieneTab('${cat.id}')">
          <div class="hygiene-cat-top">
            <span class="hygiene-cat-title">${esc(cat.title)}</span>
            <span class="hygiene-cat-count">${cat.count}</span>
          </div>
          <div class="hygiene-cat-desc">${esc(cat.desc)}</div>
        </button>`;
          }
        )
        .join('')}
    </div>

    <div id="hygieneBody"><div class="loading-state">Carregando...</div></div>
  `;

  const body = document.getElementById('hygieneBody');
  if (h.tab === 'not_followed') await renderHygieneNotFollowed(body, summary);
  else if (h.tab === 'followed_no_saved') await renderHygieneFollowedNoSaved(body, summary);
  else if (h.tab === 'duplicates') await renderHygieneDuplicates(body);
  else if (h.tab === 'unavailable') await renderHygieneUnavailable(body);
  else if (h.tab === 'playlist_issues') await renderHygienePlaylistIssues(body);
  else if (h.tab === 'singles' || h.tab === 'compilations' || h.tab === 'remasters') {
    await renderHygieneSimpleArtifact(body, h.tab);
  } else if (h.tab === 'dup_artists') await renderHygieneDupArtists(body);
}

function setHygieneTab(tab) {
  state.hygiene.tab = tab;
  state.hygiene.offset = 0;
  state.hygiene.q = '';
  state.hygiene.selectedArtists.clear();
  state.hygiene.selectedDupAlbums.clear();
  renderCurrentRoute();
}

async function authorizeSpotifyWrite() {
  try {
    const res = await api('/api/auth/spotify/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    });
    window.location.href = res.auth_url;
  } catch (err) {
    showToast(`Erro ao iniciar OAuth: ${err.message}`);
  }
}

async function startHygieneScan() {
  await api('/api/hygiene/scan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ include_saved_tracks: true, include_playlists: true }),
  });
  showToast('Scan completo iniciado! Acompanhe na barra lateral.');
}

// ------------------------------------------------------------------
// 1. Not Followed (Multi-select checkboxes + Album/Track/Playlist selector)
// ------------------------------------------------------------------
async function renderHygieneNotFollowed(body, summary) {
  const h = state.hygiene;
  const data = await api(
    `/api/hygiene/not-followed?mode=${h.nfMode}&q=${encodeURIComponent(h.q)}&limit=60&offset=${h.offset}`
  );
  const visibleIds = data.items.map((a) => a.id);
  const selCount = h.selectedArtists.size;

  body.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:14px;">
      <div class="segmented">
        <button class="seg-btn ${h.nfMode === 'all' ? 'active' : ''}" onclick="setNfMode('all')">Qualquer</button>
        <button class="seg-btn ${h.nfMode === 'albums' ? 'active' : ''}" onclick="setNfMode('albums')">Álbuns</button>
        <button class="seg-btn ${h.nfMode === 'tracks' ? 'active' : ''}" onclick="setNfMode('tracks')">Músicas</button>
        <button class="seg-btn ${h.nfMode === 'playlists' ? 'active' : ''}" onclick="setNfMode('playlists')">Playlists</button>
      </div>
      <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
        <input type="text" value="${esc(h.q)}" placeholder="Filtrar artista..." style="background:var(--bg-input);border:1px solid var(--border);color:#fff;padding:7px 12px;border-radius:999px;"
          onchange="state.hygiene.q=this.value; state.hygiene.offset=0; renderCurrentRoute()" />
        <button class="btn btn-ghost btn-sm" onclick="selectAllVisibleArtists([${visibleIds.join(',')}])">Marcar página</button>
      </div>
    </div>

    <div class="select-bar ${selCount > 0 ? '' : 'hidden'}" id="nfSelectBar">
      <span><strong id="nfSelectCount">${selCount}</strong> artista(s) selecionado(s)</span>
      <div style="display:flex; gap:8px;">
        <button class="btn btn-primary btn-sm" id="nfSelectBtn" onclick="followSelectedArtists()">+ Seguir selecionados (${selCount})</button>
        <button class="btn btn-ghost btn-sm" onclick="clearArtistSelection()">Limpar seleção</button>
      </div>
    </div>

    ${
      h.nfMode === 'playlists' && !(summary.playlists_count > 0)
        ? `<div class="panel-box" style="border-color:var(--amber-text)">Você ainda não sincronizou suas playlists. Clique em <strong>Escanear Tudo</strong> acima (ou vá em <strong>Playlists</strong>) para popular este filtro.</div>`
        : ''
    }

    ${
      data.items.length
        ? data.items
            .map((ar) => {
              const checked = h.selectedArtists.has(ar.id);
              return `
          <div class="hygiene-row ${checked ? 'selected' : ''}" data-artist-row="${ar.id}">
            <div class="hygiene-row-left">
              <input type="checkbox" class="sel-check" data-artist-check="${ar.id}" ${checked ? 'checked' : ''} onchange="toggleSelectArtist(${ar.id}, this)" />
              ${ar.image_url ? `<img class="avatar-sm" src="${esc(ar.image_url)}" alt="" />` : `<div class="avatar-sm" style="display:grid;place-items:center;color:var(--text-muted);font-weight:700">A</div>`}
              <div>
                <a href="#artist/${ar.id}" style="font-weight:800; font-size:15px;">${esc(ar.name)}</a>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">
                  <strong>${ar.saved_albums}</strong> álbum(ns) • <strong>${ar.saved_tracks}</strong> curtida(s) • <strong>${ar.playlist_tracks || 0}</strong> em playlists
                  ${ar.country ? `• ${esc(ar.country)}` : ''}
                </div>
                ${
                  (ar.sample_albums || []).length
                    ? `<div class="mini-covers">${ar.sample_albums
                        .map((a) => `<img src="${esc(a.cover_url || '')}" title="${esc(a.title)} (${a.year || ''})" onclick="navigate('album/${a.id}')" />`)
                        .join('')}</div>`
                    : ''
                }
              </div>
            </div>
            <div style="display:flex; gap:8px; align-items:center;">
              <button class="btn btn-primary btn-sm" onclick="hygieneFollow([${ar.id}], false)">+ Seguir</button>
              <button class="btn btn-ghost btn-sm" onclick="navigate('artist/${ar.id}')">Ver página</button>
              ${ar.spotify_url ? `<a class="btn btn-ghost btn-sm" href="${esc(ar.spotify_url)}" target="_blank">Spotify ↗</a>` : ''}
            </div>
          </div>`;
            })
            .join('')
        : `<div class="empty-state">Nenhum artista encontrado neste filtro.</div>`
    }

    <div class="section-head">
      <div class="section-sub">Total: ${data.total}</div>
      <div style="display:flex; gap:8px;">
        ${h.offset > 0 ? `<button class="btn btn-secondary btn-sm" onclick="state.hygiene.offset=Math.max(0,state.hygiene.offset-60); renderCurrentRoute()">← Anterior</button>` : ''}
        ${h.offset + 60 < data.total ? `<button class="btn btn-secondary btn-sm" onclick="state.hygiene.offset+=60; renderCurrentRoute()">Próxima →</button>` : ''}
      </div>
    </div>
  `;
}

function setNfMode(mode) {
  state.hygiene.nfMode = mode;
  state.hygiene.offset = 0;
  state.hygiene.selectedArtists.clear();
  renderCurrentRoute();
}

function _syncArtistSelectBar() {
  const n = state.hygiene.selectedArtists.size;
  const bar = document.getElementById('nfSelectBar');
  if (!bar) return;
  bar.classList.toggle('hidden', n === 0);
  const cnt = document.getElementById('nfSelectCount');
  const btn = document.getElementById('nfSelectBtn');
  if (cnt) cnt.textContent = String(n);
  if (btn) btn.textContent = `+ Seguir selecionados (${n})`;
}

function toggleSelectArtist(id, el) {
  const checked = !!el.checked;
  if (checked) state.hygiene.selectedArtists.add(id);
  else state.hygiene.selectedArtists.delete(id);
  const row = el.closest('.hygiene-row');
  if (row) row.classList.toggle('selected', checked);
  _syncArtistSelectBar();
}

function selectAllVisibleArtists(ids) {
  ids.forEach((id) => {
    state.hygiene.selectedArtists.add(id);
    const cb = document.querySelector(`[data-artist-check="${id}"]`);
    if (cb) cb.checked = true;
    const row = document.querySelector(`[data-artist-row="${id}"]`);
    if (row) row.classList.add('selected');
  });
  _syncArtistSelectBar();
}

function clearArtistSelection() {
  state.hygiene.selectedArtists.clear();
  document.querySelectorAll('[data-artist-check]').forEach((cb) => { cb.checked = false; });
  document.querySelectorAll('[data-artist-row]').forEach((row) => row.classList.remove('selected'));
  _syncArtistSelectBar();
}

async function followSelectedArtists() {
  const ids = Array.from(state.hygiene.selectedArtists);
  if (!ids.length) return;
  await hygieneFollow(ids, false);
  state.hygiene.selectedArtists.clear();
}

// ------------------------------------------------------------------
// 2. Followed Without Saved (Album/Track/Playlist selector)
// ------------------------------------------------------------------
async function renderHygieneFollowedNoSaved(body, summary) {
  const h = state.hygiene;
  const data = await api(
    `/api/hygiene/followed-without-saved?mode=${h.fwMode}&q=${encodeURIComponent(h.q)}&limit=60&offset=${h.offset}`
  );

  body.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:14px;">
      <div class="segmented">
        <button class="seg-btn ${h.fwMode === 'all' ? 'active' : ''}" onclick="setFwMode('all')">Sem nenhum</button>
        <button class="seg-btn ${h.fwMode === 'albums' ? 'active' : ''}" onclick="setFwMode('albums')">Sem álbum</button>
        <button class="seg-btn ${h.fwMode === 'tracks' ? 'active' : ''}" onclick="setFwMode('tracks')">Sem música</button>
        <button class="seg-btn ${h.fwMode === 'playlists' ? 'active' : ''}" onclick="setFwMode('playlists')">Sem playlist</button>
      </div>
      <input type="text" value="${esc(h.q)}" placeholder="Filtrar artista..." style="background:var(--bg-input);border:1px solid var(--border);color:#fff;padding:7px 12px;border-radius:999px;"
        onchange="state.hygiene.q=this.value; state.hygiene.offset=0; renderCurrentRoute()" />
    </div>
    ${
      data.items.length
        ? data.items
            .map(
              (ar) => `
          <div class="hygiene-row" id="fw-row-${ar.id}">
            <div class="hygiene-row-left">
              ${ar.image_url ? `<img class="avatar-sm" src="${esc(ar.image_url)}" alt="" />` : `<div class="avatar-sm" style="display:grid;place-items:center;color:var(--text-muted);font-weight:700">A</div>`}
              <div>
                <a href="#artist/${ar.id}" style="font-weight:800; font-size:15px;">${esc(ar.name)}</a>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">
                  ${ar.saved_albums} álbuns • ${ar.saved_tracks} curtidas • ${ar.playlist_tracks || 0} em playlists ${ar.country ? `• ${esc(ar.country)}` : ''}
                </div>
              </div>
            </div>
            <div style="display:flex; gap:8px; align-items:center;">
              <button class="btn btn-primary btn-sm" onclick="expandArtistDiscographyInline(${ar.id})">Escolher álbum para salvar</button>
              <button class="btn btn-ghost btn-sm" onclick="hygieneUnfollow([${ar.id}], false)">Deixar de seguir</button>
              ${ar.spotify_url ? `<a class="btn btn-ghost btn-sm" href="${esc(ar.spotify_url)}" target="_blank">Spotify ↗</a>` : ''}
            </div>
            <div class="inline-panel hidden" id="fw-discog-${ar.id}"></div>
          </div>`
            )
            .join('')
        : `<div class="empty-state">Nenhum artista encontrado neste filtro.</div>`
    }
    <div class="section-head">
      <div class="section-sub">Total: ${data.total}</div>
      <div style="display:flex; gap:8px;">
        ${h.offset > 0 ? `<button class="btn btn-secondary btn-sm" onclick="state.hygiene.offset=Math.max(0,state.hygiene.offset-60); renderCurrentRoute()">← Anterior</button>` : ''}
        ${h.offset + 60 < data.total ? `<button class="btn btn-secondary btn-sm" onclick="state.hygiene.offset+=60; renderCurrentRoute()">Próxima →</button>` : ''}
      </div>
    </div>
  `;
}

function setFwMode(mode) {
  state.hygiene.fwMode = mode;
  state.hygiene.offset = 0;
  renderCurrentRoute();
}

async function expandArtistDiscographyInline(artistId) {
  const panel = document.getElementById(`fw-discog-${artistId}`);
  if (!panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `<div class="section-sub">Carregando discografia no Spotify...</div>`;
  const ar = await api(`/api/artists/${artistId}/discography`, { method: 'POST' });
  const albs = ar.albums || [];
  if (!albs.length) {
    panel.innerHTML = `<div class="section-sub">Nenhum álbum encontrado no Spotify para este artista.</div>`;
    return;
  }
  panel.innerHTML = `
    <div class="dup-compare">
      ${albs
        .slice(0, 12)
        .map(
          (al) => `
        <div class="dup-item">
          ${al.cover_url ? `<img class="dup-cover" src="${esc(al.cover_url)}" alt="" />` : `<div class="dup-cover"></div>`}
          <div style="flex:1; min-width:0;">
            <a href="#album/${al.id}" style="font-weight:700; display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(al.title)}</a>
            <div style="font-size:12px; color:var(--text-secondary); margin:3px 0;">
              ${al.original_year || al.spotify_year || ''} • ${al.total_tracks || '?'} faixas • ${esc(al.primary_type || '')}
            </div>
            ${
              al.in_library
                ? `<span class="tag-pill tag-genre">Já salvo</span>`
                : `<button class="btn btn-primary btn-xs" onclick="hygieneSaveAlbums(['${escJs(al.spotify_id)}'], false)">+ Salvar álbum</button>`
            }
          </div>
        </div>`
        )
        .join('')}
    </div>
  `;
}

// ------------------------------------------------------------------
// 3. Duplicate Albums (Multi-select checkboxes + Remove selected)
// ------------------------------------------------------------------
async function renderHygieneDuplicates(body) {
  const data = await api('/api/hygiene/duplicates');
  const groups = data.items || [];
  const selCount = state.hygiene.selectedDupAlbums.size;

  if (!groups.length) {
    body.innerHTML = `<div class="empty-state">Nenhum álbum duplicado encontrado!</div>`;
    return;
  }

  body.innerHTML = `
    <div class="select-bar ${selCount > 0 ? '' : 'hidden'}" id="dupSelectBar">
      <span><strong id="dupSelectCount">${selCount}</strong> versão(ões) selecionada(s) para remover</span>
      <div style="display:flex; gap:8px;">
        <button class="btn btn-danger btn-sm" id="dupSelectBtn" onclick="removeSelectedDupAlbums()">Remover selecionados (${selCount})</button>
        <button class="btn btn-ghost btn-sm" onclick="clearDupSelection()">Limpar seleção</button>
      </div>
    </div>
    <div class="section-sub ${selCount > 0 ? 'hidden' : ''}" id="dupSelectHint" style="margin-bottom:12px;">Marque as versões que deseja remover em lote ou remova individualmente.</div>
    ${groups
      .map(
        (g) => `
      <div class="dup-group">
        <div class="dup-group-head">
          <div>
            <strong>${esc(g.artist_names)}</strong> — ${esc(g.clean_title)}
            <span class="tag-pill ${g.match_type === 'exact' ? 'tag-amber' : 'tag-style'}" style="margin-left:8px;">
              ${g.match_type === 'exact' ? 'Duplicado Exato' : 'Edição / Remaster'}
            </span>
          </div>
          <button class="btn btn-ghost btn-xs" onclick="hygieneIgnore('duplicates', '${escJs(g.group_key)}')">Manter ambos (Ignorar)</button>
        </div>
        <div class="dup-compare">
          ${g.items
            .map((al) => {
              const checked = state.hygiene.selectedDupAlbums.has(al.id);
              return `
            <div class="dup-item ${checked ? 'selected' : ''}" data-dup-item="${al.id}">
              <input type="checkbox" class="sel-check" data-dup-check="${al.id}" ${checked ? 'checked' : ''} onchange="toggleSelectDupAlbum(${al.id}, this)" />
              ${al.cover_url ? `<img class="dup-cover" src="${esc(al.cover_url)}" alt="" />` : `<div class="dup-cover"></div>`}
              <div style="flex:1; min-width:0;">
                <a href="#album/${al.id}" style="font-weight:700;">${esc(al.title)}</a>
                <div style="font-size:12px; color:var(--text-secondary); margin:4px 0;">
                  Ano Spotify: ${al.spotify_year || '?'} • ${al.total_tracks} faixas
                  ${al.unplayable_tracks > 0 ? `<span style="color:#ff6b7a"> • ${al.unplayable_tracks} indisponíveis!</span>` : ''}
                </div>
                <div style="font-size:11px; color:var(--text-muted); margin-bottom:8px;">
                  Salvo em: ${(al.added_at || '').slice(0, 10) || '—'}
                </div>
                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                  <button class="btn btn-danger btn-xs" onclick="hygieneRemoveAlbums([${al.id}], false)">Remover esta versão</button>
                  ${al.spotify_url ? `<a class="btn btn-ghost btn-xs" href="${esc(al.spotify_url)}" target="_blank">Spotify ↗</a>` : ''}
                </div>
              </div>
            </div>`;
            })
            .join('')}
        </div>
      </div>`
      )
      .join('')}
  `;
}

function _syncDupSelectBar() {
  const n = state.hygiene.selectedDupAlbums.size;
  const bar = document.getElementById('dupSelectBar');
  const hint = document.getElementById('dupSelectHint');
  if (bar) bar.classList.toggle('hidden', n === 0);
  if (hint) hint.classList.toggle('hidden', n > 0);
  const cnt = document.getElementById('dupSelectCount');
  const btn = document.getElementById('dupSelectBtn');
  if (cnt) cnt.textContent = String(n);
  if (btn) btn.textContent = `Remover selecionados (${n})`;
}

function toggleSelectDupAlbum(id, el) {
  const checked = !!el.checked;
  if (checked) state.hygiene.selectedDupAlbums.add(id);
  else state.hygiene.selectedDupAlbums.delete(id);
  const item = el.closest('.dup-item');
  if (item) item.classList.toggle('selected', checked);
  _syncDupSelectBar();
}

function clearDupSelection() {
  state.hygiene.selectedDupAlbums.clear();
  document.querySelectorAll('[data-dup-check]').forEach((cb) => { cb.checked = false; });
  document.querySelectorAll('[data-dup-item]').forEach((item) => item.classList.remove('selected'));
  _syncDupSelectBar();
}

async function removeSelectedDupAlbums() {
  const ids = Array.from(state.hygiene.selectedDupAlbums);
  if (!ids.length) return;
  await hygieneRemoveAlbums(ids, false);
  state.hygiene.selectedDupAlbums.clear();
}

// ------------------------------------------------------------------
// 4. Unavailable Albums & Saved Tracks
// ------------------------------------------------------------------
async function renderHygieneUnavailable(body) {
  const [albRes, trRes] = await Promise.all([
    api('/api/hygiene/unavailable-albums'),
    api('/api/hygiene/unavailable-tracks'),
  ]);
  const albs = albRes.items || [];
  const trs = trRes.items || [];

  body.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>Álbuns com Faixas Removidas / Indisponíveis (${albs.length})</h2>
    </div>
    ${
      albs.length
        ? albs
            .map(
              (al) => `
          <div class="hygiene-row">
            <div class="hygiene-row-left">
              ${al.cover_url ? `<img class="avatar-sq" src="${esc(al.cover_url)}" alt="" />` : `<div class="avatar-sq"></div>`}
              <div>
                <a href="#album/${al.id}" style="font-weight:800;">${esc(al.title)}</a>
                <span class="tag-pill ${al.status === 'dead' ? 'tag-amber' : 'tag-meta'}" style="margin-left:6px;">
                  ${al.status === 'dead' ? '100% Indisponível (Fantasma)' : `${al.unplayable_tracks}/${al.loaded_tracks} faixas removidas`}
                </span>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">${esc(al.artist_names)} (${al.original_year || al.spotify_year || ''})</div>
                <div style="font-size:11px; color:#ff8a95; margin-top:4px;">
                  Indisponíveis: ${(al.missing_tracks || []).slice(0, 5).map((t) => `#${t.track_number} ${esc(t.title)}`).join(', ')}${(al.missing_tracks || []).length > 5 ? '...' : ''}
                </div>
              </div>
            </div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm" onclick="findAlbumReplacements(${al.id})">Buscar substituto tocável</button>
              <button class="btn btn-danger btn-sm" onclick="hygieneRemoveAlbums([${al.id}], false)">Remover</button>
              <button class="btn btn-ghost btn-sm" onclick="hygieneIgnore('unavailable_albums', '${al.id}')">Ignorar</button>
            </div>
            <div class="inline-panel hidden" id="rep-panel-${al.id}"></div>
          </div>`
            )
            .join('')
        : `<div class="empty-state">Nenhum álbum com faixas indisponíveis detectado.</div>`
    }

    <div class="section-head">
      <h2>Músicas Curtidas Indisponíveis (${trs.length})</h2>
    </div>
    ${
      trs.length
        ? trs
            .map(
              (t) => `
          <div class="hygiene-row">
            <div class="hygiene-row-left">
              ${t.cover_url ? `<img class="avatar-sq" src="${esc(t.cover_url)}" alt="" />` : `<div class="avatar-sq"></div>`}
              <div>
                <strong>${esc(t.title)}</strong>
                <div style="font-size:12px; color:var(--text-secondary);">${esc(t.artist_names)} — ${esc(t.album_title)}</div>
                ${t.restriction_reason ? `<div style="font-size:11px; color:#ff8a95;">Motivo: ${esc(t.restriction_reason)}</div>` : ''}
              </div>
            </div>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm" onclick="findTrackReplacements(${t.id})">Buscar substituto tocável</button>
              <button class="btn btn-danger btn-sm" onclick="hygieneRemoveTracks([${t.id}])">Remover das curtidas</button>
            </div>
            <div class="inline-panel hidden" id="rep-track-panel-${t.id}"></div>
          </div>`
            )
            .join('')
        : `<div class="section-sub">Nenhuma música curtida indisponível detectada.</div>`
    }
  `;
}

async function findAlbumReplacements(albumId) {
  const panel = document.getElementById(`rep-panel-${albumId}`);
  if (!panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `<div class="section-sub">Buscando edições tocáveis no Spotify...</div>`;
  try {
    const res = await api(`/api/hygiene/albums/${albumId}/replacements`);
    const items = res.items || [];
    if (!items.length) {
      panel.innerHTML = `<div class="section-sub">Nenhuma edição tocável alternativa encontrada no Spotify.</div>`;
      return;
    }
    panel.innerHTML = `
      <div style="font-size:12px; font-weight:700; margin-bottom:8px; color:var(--accent);">Edições tocáveis encontradas no Spotify (${items.length}):</div>
      <div class="dup-compare">
        ${items
          .map(
            (c) => `
          <div class="dup-item">
            ${c.cover_url ? `<img class="dup-cover" src="${esc(c.cover_url)}" alt="" />` : `<div class="dup-cover"></div>`}
            <div style="flex:1; min-width:0;">
              <strong>${esc(c.title)}</strong>
              <div style="font-size:12px; color:var(--text-secondary); margin:3px 0;">
                ${esc(c.artist_names)} • ${(c.release_date || '').slice(0, 4)} • <strong>${c.playable_tracks}/${c.total_tracks} tocáveis</strong>
              </div>
              <div style="display:flex; gap:6px; flex-wrap:wrap;">
                <button class="btn btn-primary btn-xs" onclick="hygieneReplaceAlbum(${albumId}, '${escJs(c.spotify_id)}')">Substituir em 1 clique</button>
                ${c.spotify_url ? `<a class="btn btn-ghost btn-xs" href="${esc(c.spotify_url)}" target="_blank">Abrir ↗</a>` : ''}
              </div>
            </div>
          </div>`
          )
          .join('')}
      </div>
    `;
  } catch (err) {
    panel.innerHTML = `<div class="section-sub" style="color:#ff8a95;">Erro ao buscar substitutos: ${esc(err.message)}</div>`;
  }
}

async function findTrackReplacements(trackId) {
  const panel = document.getElementById(`rep-track-panel-${trackId}`);
  if (!panel) return;
  panel.classList.remove('hidden');
  panel.innerHTML = `<div class="section-sub">Buscando versões tocáveis no Spotify...</div>`;
  try {
    const res = await api(`/api/hygiene/tracks/${trackId}/replacements`);
    const items = res.items || [];
    if (!items.length) {
      panel.innerHTML = `<div class="section-sub">Nenhuma faixa tocável alternativa encontrada no Spotify.</div>`;
      return;
    }
    panel.innerHTML = `
      <div style="font-size:12px; font-weight:700; margin-bottom:8px; color:var(--accent);">Versões tocáveis encontradas no Spotify (${items.length}):</div>
      <div class="dup-compare">
        ${items
          .map(
            (c) => `
          <div class="dup-item">
            ${c.cover_url ? `<img class="dup-cover" src="${esc(c.cover_url)}" alt="" />` : `<div class="dup-cover"></div>`}
            <div style="flex:1; min-width:0;">
              <strong>${esc(c.title)}</strong> ${c.same_isrc ? '<span class="tag-pill tag-genre" style="margin-left:4px;">Mesmo ISRC</span>' : ''}
              <div style="font-size:12px; color:var(--text-secondary); margin:3px 0;">
                ${esc(c.artist_names)} • ${esc(c.album_title)} ${(c.release_date || '').slice(0, 4) ? `(${(c.release_date || '').slice(0, 4)})` : ''} • ${fmtMs(c.duration_ms)}
              </div>
              <div style="display:flex; gap:6px; flex-wrap:wrap;">
                <button class="btn btn-primary btn-xs" onclick="hygieneReplaceTrack(${trackId}, '${escJs(c.spotify_id)}')">Substituir em 1 clique</button>
                ${c.spotify_url ? `<a class="btn btn-ghost btn-xs" href="${esc(c.spotify_url)}" target="_blank">Abrir ↗</a>` : ''}
              </div>
            </div>
          </div>`
          )
          .join('')}
      </div>
    `;
  } catch (err) {
    panel.innerHTML = `<div class="section-sub" style="color:#ff8a95;">Erro ao buscar substitutos: ${esc(err.message)}</div>`;
  }
}

// ------------------------------------------------------------------
// 5. Playlist Health (Duplicates & Unplayable inside Playlists)
// ------------------------------------------------------------------
async function renderHygienePlaylistIssues(body) {
  const res = await api('/api/hygiene/playlist-issues');
  const items = res.items || [];
  if (!items.length) {
    body.innerHTML = `<div class="empty-state">Nenhum problema detectado nas suas playlists sincronizadas. (Use "Escanear Tudo" se ainda não sincronizou suas playlists.)</div>`;
    return;
  }
  body.innerHTML = items
    .map(
      (pl) => `
    <div class="dup-group">
      <div class="dup-group-head">
        <div>
          <a href="#playlist/${pl.id}" style="font-weight:800; font-size:15px;">${esc(pl.name)}</a>
          <span class="tag-pill tag-meta" style="margin-left:8px;">${pl.total_items} faixas</span>
        </div>
        ${pl.spotify_url ? `<a class="btn btn-ghost btn-xs" href="${esc(pl.spotify_url)}" target="_blank">Spotify ↗</a>` : ''}
      </div>
      ${
        (pl.unplayable_tracks || []).length
          ? `<div style="margin-bottom:10px;">
              <div style="font-size:12px; font-weight:700; color:#ff8a95; margin-bottom:6px;">Faixas indisponíveis (${pl.unplayable_tracks.length}):</div>
              ${pl.unplayable_tracks
                .map(
                  (t) => `
                <div class="credit-item">
                  <span><strong>${esc(t.title)}</strong> <span style="color:var(--text-secondary)">— ${esc(t.artist_names)}</span></span>
                  <button class="btn btn-danger btn-xs" onclick="removePlaylistItems(${pl.id}, ['${escJs(t.spotify_id)}'])">Remover da playlist</button>
                </div>`
                )
                .join('')}
            </div>`
          : ''
      }
      ${
        (pl.duplicate_tracks || []).length
          ? `<div>
              <div style="font-size:12px; font-weight:700; color:var(--amber-text); margin-bottom:6px;">Faixas duplicadas (${pl.duplicate_tracks.length}):</div>
              ${pl.duplicate_tracks
                .map(
                  (t) => `
                <div class="credit-item">
                  <span><strong>${esc(t.title)}</strong> <span style="color:var(--text-secondary)">— ${esc(t.artist_names)} (${t.occurrences}x)</span></span>
                  <button class="btn btn-ghost btn-xs" onclick="navigate('playlist/${pl.id}')">Ver na playlist</button>
                </div>`
                )
                .join('')}
            </div>`
          : ''
      }
    </div>`
    )
    .join('');
}

// ------------------------------------------------------------------
// 6–9. Direct Top-Level Artifact Views (Singles, Compilations, Remasters, Dup Artists)
// ------------------------------------------------------------------
async function renderHygieneSimpleArtifact(body, kind) {
  const res = await api(`/api/hygiene/artifacts/${kind}`);
  const items = res.items || [];
  if (!items.length) {
    body.innerHTML = `<div class="empty-state">Nenhum item encontrado nesta categoria.</div>`;
    return;
  }
  body.innerHTML = items
    .map(
      (al) => `
    <div class="hygiene-row">
      <div class="hygiene-row-left">
        ${al.cover_url ? `<img class="avatar-sq" src="${esc(al.cover_url)}" alt="" />` : `<div class="avatar-sq"></div>`}
        <div>
          <a href="#album/${al.id}" style="font-weight:700;">${esc(al.title)}</a>
          <div style="font-size:12px; color:var(--text-secondary);">${esc(al.artist_names)} • ${al.original_year || al.spotify_year || ''} • ${al.total_tracks} faixas</div>
        </div>
      </div>
      <div style="display:flex; gap:8px;">
        <button class="btn btn-danger btn-xs" onclick="hygieneRemoveAlbums([${al.id}], false)">Remover</button>
        <button class="btn btn-ghost btn-xs" onclick="hygieneIgnore('artifact_${kind}', '${al.id}')">Ignorar</button>
        ${al.spotify_url ? `<a class="btn btn-ghost btn-xs" href="${esc(al.spotify_url)}" target="_blank">Spotify ↗</a>` : ''}
      </div>
    </div>`
    )
    .join('');
}

async function renderHygieneDupArtists(body) {
  const res = await api('/api/hygiene/duplicate-artists');
  const groups = res.items || [];
  if (!groups.length) {
    body.innerHTML = `<div class="empty-state">Nenhum perfil de artista duplicado encontrado.</div>`;
    return;
  }
  body.innerHTML = groups
    .map(
      (g) => `
    <div class="dup-group">
      <div class="dup-group-head"><strong>${esc(g.name)}</strong><span class="tag-pill tag-amber">${g.items.length} perfis no Spotify</span></div>
      <div class="dup-compare">
        ${g.items
          .map(
            (a) => `
          <div class="dup-item">
            ${a.image_url ? `<img class="avatar-sm" src="${esc(a.image_url)}" alt="" />` : `<div class="avatar-sm"></div>`}
            <div>
              <a href="#artist/${a.id}" style="font-weight:700;">${esc(a.name)}</a>
              <div style="font-size:12px; color:var(--text-secondary);">${a.saved_albums} álbuns • ${a.saved_tracks} curtidas • ${a.followed ? 'Seguido' : 'Não seguido'}</div>
              <div style="font-size:11px; color:var(--text-muted);">ID: ${esc(a.spotify_id)}</div>
            </div>
          </div>`
          )
          .join('')}
      </div>
    </div>`
    )
    .join('');
}

// ------------------------------------------------------------------
// Shared Write Action Helpers
// ------------------------------------------------------------------
async function _runHygieneAction(url, payload, successMsg, refreshPage = true) {
  try {
    await api(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    showToast(successMsg);
    if (refreshPage) await renderCurrentRoute();
    await refreshStats();
  } catch (err) {
    showToast(err.message);
  }
}

function hygieneFollow(artistIds) {
  return _runHygieneAction('/api/hygiene/actions/follow-artists', { artist_ids: artistIds }, 'Artista(s) seguido(s) no Spotify!', true);
}

function hygieneUnfollow(artistIds) {
  return _runHygieneAction('/api/hygiene/actions/unfollow-artists', { artist_ids: artistIds }, 'Deixou de seguir no Spotify!', true);
}

function hygieneSaveAlbums(spotifyAlbumIds) {
  return _runHygieneAction('/api/hygiene/actions/save-albums', { spotify_album_ids: spotifyAlbumIds }, 'Álbum salvo na sua biblioteca!', true);
}

function hygieneRemoveAlbums(albumIds) {
  return _runHygieneAction('/api/hygiene/actions/remove-albums', { album_ids: albumIds }, 'Álbum(ns) removido(s) da biblioteca!', true);
}

function hygieneRemoveTracks(trackIds) {
  return _runHygieneAction('/api/hygiene/actions/remove-tracks', { track_ids: trackIds }, 'Música removida das curtidas!', true);
}

function hygieneReplaceAlbum(oldAlbumId, newSpotifyAlbumId) {
  return _runHygieneAction(
    '/api/hygiene/actions/replace-album',
    { old_album_id: oldAlbumId, new_spotify_album_id: newSpotifyAlbumId },
    'Álbum substituído por versão tocável!',
    true
  );
}

function hygieneReplaceTrack(oldTrackId, newSpotifyTrackId) {
  return _runHygieneAction(
    '/api/hygiene/actions/replace-track',
    { old_track_id: oldTrackId, new_spotify_track_id: newSpotifyTrackId },
    'Faixa substituída por versão tocável!',
    true
  );
}

function hygieneIgnore(category, itemKey) {
  return _runHygieneAction('/api/hygiene/actions/ignore', { category, item_key: itemKey }, 'Item ignorado na auditoria.', true);
}

function removePlaylistItems(playlistId, spotifyTrackIds) {
  return _runHygieneAction(
    `/api/playlists/${playlistId}/remove-items`,
    { spotify_track_ids: spotifyTrackIds },
    'Faixa(s) removida(s) da playlist!',
    true
  );
}
