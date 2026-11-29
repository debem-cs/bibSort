/* BibSort — Labels, People/Credits Directories & Global Search */

// ------------------------------------------------------------------
// View 6: Labels & People Directories + Detail Pages
// ------------------------------------------------------------------
function buildLabelQueryString() {
  const f = state.labelFilters;
  const p = new URLSearchParams();
  if (f.q) p.set('q', f.q);
  if (f.genres.length) p.set('genres', f.genres.join(','));
  if (f.styles.length) p.set('styles', f.styles.join(','));
  if (f.mb_tags.length) p.set('mb_tags', f.mb_tags.join(','));
  p.set('tag_mode', f.tag_mode || 'OR');
  if (f.countries.length) p.set('countries', f.countries.join(','));
  if (f.year_min) p.set('year_min', f.year_min);
  if (f.year_max) p.set('year_max', f.year_max);
  if (f.min_albums) p.set('min_albums', f.min_albums);
  p.set('sort', f.sort || 'albums_desc');
  p.set('limit', f.limit || 120);
  p.set('offset', f.offset || 0);
  return p.toString();
}

function updateLabelFilter(key, val) {
  state.labelFilters[key] = val;
  state.labelFilters.offset = 0;
  renderCurrentRoute();
}

function toggleLabelFilterArray(key, val) {
  if (!val) return;
  const arr = state.labelFilters[key];
  const idx = arr.indexOf(val);
  if (idx >= 0) arr.splice(idx, 1);
  else arr.push(val);
  state.labelFilters.offset = 0;
  renderCurrentRoute();
}

function setLabelDecade(d) {
  const f = state.labelFilters;
  if (String(f.year_min) === String(d) && String(f.year_max) === String(d + 9)) {
    f.year_min = '';
    f.year_max = '';
  } else {
    f.year_min = String(d);
    f.year_max = String(d + 9);
  }
  f.offset = 0;
  renderCurrentRoute();
}

function resetLabelFilters() {
  state.labelFilters = {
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
  };
  renderCurrentRoute();
}

async function spinRandomLabel() {
  try {
    const qs = new URLSearchParams(buildLabelQueryString());
    qs.set('limit', '1');
    qs.set('offset', '0');
    const first = await api(`/api/labels?${qs.toString()}`);
    if (!first.total) {
      showToast('Nenhum selo corresponde aos filtros ativos.');
      return;
    }
    qs.set('offset', String(Math.floor(Math.random() * first.total)));
    const pick = await api(`/api/labels?${qs.toString()}`);
    const lab = (pick.items || [])[0];
    if (lab) {
      showToast(`Sorteado: ${lab.name}`);
      navigate(`label/${lab.id}`);
    }
  } catch (err) {
    showToast(`Erro ao sortear selo: ${err.message}`);
  }
}

async function renderLabels(container) {
  await loadFacets();
  const f = state.labelFilters;
  const facets = state.facets || { genres: [], styles: [], mb_tags: [], countries: [] };
  const data = await api(`/api/labels?${buildLabelQueryString()}`);
  const decades = [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];

  const chips = [];
  f.genres.forEach((v) => chips.push(`<span class="tag-pill tag-genre" onclick="toggleLabelFilterArray('genres','${escJs(v)}')">Gênero: ${esc(v)} ×</span>`));
  f.styles.forEach((v) => chips.push(`<span class="tag-pill tag-style" onclick="toggleLabelFilterArray('styles','${escJs(v)}')">Estilo: ${esc(v)} ×</span>`));
  f.mb_tags.forEach((v) => chips.push(`<span class="tag-pill tag-mb" onclick="toggleLabelFilterArray('mb_tags','${escJs(v)}')">Tag: ${esc(v)} ×</span>`));
  f.countries.forEach((v) => chips.push(`<span class="tag-pill tag-amber" onclick="toggleLabelFilterArray('countries','${escJs(v)}')">País: ${esc(v)} ×</span>`));

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Selos & Gravadoras <span class="section-sub">(${data.total})</span></h2>
        <div class="section-sub">Filtre selos pelos gêneros, estilos, tags, países dos artistas, época de lançamento e volume na sua base.</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button class="btn btn-secondary btn-sm" onclick="spinRandomLabel()" title="Sortear um selo respeitando os filtros ativos">↻ Selo aleatório</button>
        <button class="btn btn-ghost btn-sm" onclick="resetLabelFilters()">Limpar filtros</button>
      </div>
    </div>

    <div class="filter-panel">
      <div class="filter-row">
        <div class="filter-group" style="flex:1; min-width:180px;">
          <label>Nome do selo</label>
          <input type="text" value="${esc(f.q)}" placeholder="Filtrar selo..." onchange="updateLabelFilter('q', this.value)" />
        </div>
        <div class="filter-group" style="min-width:95px;">
          <label>Ano mín.</label>
          <input type="number" value="${esc(f.year_min)}" placeholder="${facets.min_year || 1950}" onchange="updateLabelFilter('year_min', this.value)" />
        </div>
        <div class="filter-group" style="min-width:95px;">
          <label>Ano máx.</label>
          <input type="number" value="${esc(f.year_max)}" placeholder="${facets.max_year || 2026}" onchange="updateLabelFilter('year_max', this.value)" />
        </div>
        <div class="filter-group">
          <label>País (Artistas)</label>
          <select onchange="toggleLabelFilterArray('countries', this.value); this.value=''">
            <option value="">+ Adicionar país...</option>
            ${(facets.countries || []).map((c) => `<option value="${esc(c.code)}">${esc(c.code)} (${c.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group" style="min-width:115px;">
          <label>Mín. Álbuns</label>
          <select onchange="updateLabelFilter('min_albums', this.value)">
            <option value="" ${!f.min_albums ? 'selected' : ''}>Qualquer</option>
            <option value="2" ${String(f.min_albums) === '2' ? 'selected' : ''}>2+ álbuns</option>
            <option value="3" ${String(f.min_albums) === '3' ? 'selected' : ''}>3+ álbuns</option>
            <option value="5" ${String(f.min_albums) === '5' ? 'selected' : ''}>5+ álbuns</option>
            <option value="10" ${String(f.min_albums) === '10' ? 'selected' : ''}>10+ álbuns</option>
          </select>
        </div>
        <div class="filter-group">
          <label>Ordenar por</label>
          <select onchange="updateLabelFilter('sort', this.value)">
            <option value="albums_desc" ${f.sort === 'albums_desc' ? 'selected' : ''}>Mais álbuns</option>
            <option value="albums_asc" ${f.sort === 'albums_asc' ? 'selected' : ''}>Menos álbuns</option>
            <option value="name_asc" ${f.sort === 'name_asc' ? 'selected' : ''}>Nome (A–Z)</option>
            <option value="rating_desc" ${f.sort === 'rating_desc' ? 'selected' : ''}>Melhor nota Discogs</option>
            <option value="year_asc" ${f.sort === 'year_asc' ? 'selected' : ''}>Mais antigos</option>
            <option value="year_desc" ${f.sort === 'year_desc' ? 'selected' : ''}>Mais recentes</option>
          </select>
        </div>
      </div>

      <div class="filter-row">
        <div class="filter-group">
          <label>Gênero (Discogs)</label>
          <select onchange="toggleLabelFilterArray('genres', this.value); this.value=''">
            <option value="">+ Selecionar gênero...</option>
            ${(facets.genres || []).map((g) => `<option value="${esc(g.name)}">${esc(g.name)} (${g.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Estilo (Discogs)</label>
          <select onchange="toggleLabelFilterArray('styles', this.value); this.value=''">
            <option value="">+ Selecionar estilo...</option>
            ${(facets.styles || []).map((s) => `<option value="${esc(s.name)}">${esc(s.name)} (${s.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group">
          <label>Tag (MusicBrainz)</label>
          <select onchange="toggleLabelFilterArray('mb_tags', this.value); this.value=''">
            <option value="">+ Selecionar tag...</option>
            ${(facets.mb_tags || []).map((t) => `<option value="${esc(t.name)}">${esc(t.name)} (${t.count})</option>`).join('')}
          </select>
        </div>
        <div class="filter-group" style="min-width:105px;">
          <label>Lógica Tags</label>
          <select onchange="updateLabelFilter('tag_mode', this.value)">
            <option value="OR" ${f.tag_mode === 'OR' ? 'selected' : ''}>Qualquer (OU)</option>
            <option value="AND" ${f.tag_mode === 'AND' ? 'selected' : ''}>Todos (E)</option>
          </select>
        </div>
      </div>

      <div class="chip-bar">
        <span style="font-size:11px; color:var(--text-muted); font-weight:700; margin-right:4px;">DÉCADAS:</span>
        ${decades
          .map((d) => {
            const active = String(f.year_min) === String(d) && String(f.year_max) === String(d + 9);
            return `<span class="chip ${active ? 'active' : ''}" onclick="setLabelDecade(${d})">${d}s</span>`;
          })
          .join('')}
      </div>

      ${chips.length ? `<div class="chip-bar" style="padding-top:6px; border-top:1px solid var(--border);">${chips.join('')}</div>` : ''}
    </div>

    ${
      data.items.length
        ? `<div class="list-grid">${data.items
            .map((l) => {
              const yearSpan =
                l.min_year && l.max_year
                  ? l.min_year === l.max_year
                    ? `${l.min_year}`
                    : `${l.min_year}–${l.max_year}`
                  : '';
              const subParts = [
                yearSpan,
                l.avg_rating ? `Nota ${Number(l.avg_rating).toFixed(1)}` : '',
                ...(l.top_styles || []).slice(0, 2),
              ].filter(Boolean);
              const subStr = subParts.join(' · ');
              return `
            <div class="list-card" onclick="navigate('label/${l.id}')">
              <div class="list-card-main">
                <div class="list-card-title" title="${esc(l.name)}">${esc(l.name)}</div>
                ${subStr ? `<div class="list-card-sub" title="${esc(subStr)}">${esc(subStr)}</div>` : ''}
              </div>
              <span class="tag-pill tag-meta">${l.album_count} ${l.album_count === 1 ? 'álbum' : 'álbuns'}</span>
            </div>`;
            })
            .join('')}</div>`
        : `<div class="empty-state">Nenhum selo encontrado com os filtros ativos.</div>`
    }

    <div class="section-head">
      <div class="section-sub">Mostrando ${data.items.length} de ${data.total} selos</div>
      <div style="display:flex; gap:8px;">
        ${f.offset > 0 ? `<button class="btn btn-secondary btn-sm" onclick="state.labelFilters.offset=Math.max(0,state.labelFilters.offset-120); renderCurrentRoute()">← Anterior</button>` : ''}
        ${f.offset + f.limit < data.total ? `<button class="btn btn-secondary btn-sm" onclick="state.labelFilters.offset+=120; renderCurrentRoute()">Próxima →</button>` : ''}
      </div>
    </div>
  `;
}

async function renderLabelDetail(container, labelId) {
  const lab = await api(`/api/labels/${labelId}`);
  const linksHTML = (lab.links || [])
    .map((l) => `<a class="btn btn-ghost btn-sm" href="${esc(l.url)}" target="_blank">${esc(l.platform)} ↗</a>`)
    .join('');
  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>${esc(lab.name)}</h2>
        <div class="section-sub">${(lab.albums || []).length} álbuns na sua base</div>
      </div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        ${linksHTML}
        <button class="btn btn-primary btn-sm" onclick="openSmartPlaylistModal('label', ${lab.id}, 'Selo: ${escJs(lab.name)}')">+ Criar Playlist do Selo</button>
      </div>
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
            .map((p) => {
              const catsFormatted = (p.categories || '')
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean)
                .join(' · ');
              return `
            <div class="list-card" onclick="navigate('person/${p.id}')">
              <div class="list-card-main">
                <div class="list-card-title" title="${esc(p.name)}">${esc(p.name)}</div>
                <div class="list-card-sub" title="${esc(catsFormatted)}">${esc(catsFormatted)}</div>
              </div>
              <span class="tag-pill tag-meta">${p.credit_count} ${p.credit_count === 1 ? 'crédito' : 'créditos'}</span>
            </div>`;
            })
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

