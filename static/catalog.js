/* BibSort — Albums & Artists Explorers with Multi-Criteria Smart Filters */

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
        <button class="btn btn-secondary btn-sm" data-about="action:random" onclick="spinRandomAlbum()" title="Sortear um álbum respeitando os filtros ativos">↻ O que ouvir agora</button>
        <button class="btn btn-primary btn-sm" data-about="action:smart_playlist" onclick="openSmartPlaylistModal('filters', null, 'Playlist dos Filtros')">+ Criar Playlist</button>
        <button class="btn btn-ghost btn-sm" data-about="action:reset_filters" onclick="resetFilters()">Limpar filtros</button>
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
    sort: 'begin_desc',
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
        <button class="btn btn-secondary btn-sm" data-about="action:random" onclick="spinRandomArtist()" title="Sortear um artista respeitando os filtros ativos">↻ Artista aleatório</button>
        <button class="btn btn-ghost btn-sm" data-about="action:reset_filters" onclick="resetArtistFilters()">Limpar filtros</button>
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

