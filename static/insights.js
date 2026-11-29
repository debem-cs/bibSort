/* BibSort v3 — Panorama: Mapa Geográfico, Linha do Tempo Real & Caminhos Musicais */

const COUNTRY_COORDS = {
  US: [-98, 39], CA: [-106, 56], MX: [-102, 23], BR: [-52, -14], AR: [-64, -34],
  CL: [-71, -35], CO: [-74, 4], PE: [-76, -10], UY: [-56, -33], VE: [-66, 7],
  CU: [-79, 22], JM: [-77, 18], PR: [-66, 18], GB: [-2, 54], IE: [-8, 53],
  FR: [2, 46], DE: [10, 51], IT: [12, 42], ES: [-4, 40], PT: [-8, 39],
  NL: [5, 52], BE: [4, 51], CH: [8, 47], AT: [14, 47], SE: [15, 62],
  NO: [9, 61], DK: [10, 56], FI: [26, 64], IS: [-19, 65], PL: [19, 52],
  CZ: [15, 50], HU: [19, 47], RO: [25, 46], GR: [22, 39], RU: [90, 60],
  UA: [32, 49], TR: [35, 39], IL: [35, 31], ZA: [24, -29], NG: [8, 9],
  ML: [-4, 17], SN: [-14, 14], ET: [39, 9], EG: [30, 26], MA: [-6, 32],
  IN: [79, 21], JP: [138, 36], KR: [128, 36], CN: [104, 35], TW: [121, 24],
  AU: [134, -25], NZ: [172, -41], ID: [117, -2], TH: [101, 15], PH: [122, 13],
};

let _insightsTab = 'geo';
let _insightsNetworkArtistId = null;

async function renderInsights(container, param) {
  if (param && param.startsWith('network/')) {
    _insightsTab = 'network';
    _insightsNetworkArtistId = Number(param.split('/')[1]) || null;
  } else if (param === 'timeline' || param === 'geo' || param === 'network') {
    _insightsTab = param;
  }

  container.innerHTML = `<div class="loading-state">Carregando panorama da biblioteca...</div>`;
  const data = await api('/api/insights');
  window._insightsData = data;
  _renderInsightsShell(container, data);
}

function switchInsightsTab(tab) {
  _insightsTab = tab;
  _renderInsightsShell(document.getElementById('appContent'), window._insightsData);
}

function _renderInsightsShell(container, data) {
  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Panorama & Conexões</h2>
        <div class="section-sub">Geografia da sua biblioteca, linha do tempo original vs. Spotify e caminhos musicais entre artistas.</div>
      </div>
    </div>

    <div class="chip-bar" style="margin-bottom:16px;">
      <button class="tag-pill ${_insightsTab === 'geo' ? 'tag-genre' : 'tag-meta'}" onclick="switchInsightsTab('geo')">Geografia & Mapa</button>
      <button class="tag-pill ${_insightsTab === 'timeline' ? 'tag-genre' : 'tag-meta'}" onclick="switchInsightsTab('timeline')">Linha do Tempo Real</button>
      <button class="tag-pill ${_insightsTab === 'network' ? 'tag-genre' : 'tag-meta'}" onclick="switchInsightsTab('network')">Caminhos Musicais</button>
    </div>

    <div id="insightsBody"></div>
  `;

  const body = document.getElementById('insightsBody');
  if (_insightsTab === 'geo') _renderGeoTab(body, data);
  else if (_insightsTab === 'timeline') _renderTimelineTab(body, data);
  else _renderNetworkTab(body);
}

function jumpToCountryExplore(code) {
  state.filters.countries = [code];
  state.filters.offset = 0;
  navigate('explore');
}

function jumpToAreaExplore(city) {
  state.filters.area = city;
  state.filters.offset = 0;
  navigate('explore');
}

function jumpToDecadeExplore(decade) {
  state.filters.year_min = String(decade);
  state.filters.year_max = String(decade + 9);
  state.filters.offset = 0;
  navigate('explore');
}

function _renderGeoTab(body, data) {
  const countries = data.countries || [];
  const cities = data.cities || [];
  const maxAlb = Math.max(1, ...countries.map((c) => c.album_count || c.artist_count || 1));

  // Equirectangular projection into 800x360 dark SVG canvas
  const projX = (lon) => ((lon + 180) / 360) * 800;
  const projY = (lat) => ((90 - lat) / 180) * 360;

  const bubbles = countries
    .filter((c) => COUNTRY_COORDS[c.code])
    .map((c) => {
      const [lon, lat] = COUNTRY_COORDS[c.code];
      const x = projX(lon).toFixed(1);
      const y = projY(lat).toFixed(1);
      const val = c.album_count || c.artist_count || 1;
      const r = (5 + Math.sqrt(val / maxAlb) * 20).toFixed(1);
      return `
        <g class="map-node" onclick="jumpToCountryExplore('${escJs(c.code)}')" style="cursor:pointer;">
          <circle cx="${x}" cy="${y}" r="${r}" fill="rgba(29,185,84,0.28)" stroke="#1db954" stroke-width="1.5" />
          <text x="${x}" y="${Number(y) + 3}" text-anchor="middle" fill="#fff" font-size="9" font-weight="700">${esc(c.code)}</text>
          <title>${esc(c.code)}: ${c.album_count} álbuns • ${c.artist_count} artistas</title>
        </g>`;
    })
    .join('');

  const gridLines = [
    ...[60, 120, 180, 240, 300].map((y) => `<line x1="0" y1="${y}" x2="800" y2="${y}" stroke="#222" stroke-width="1" />`),
    ...[100, 200, 300, 400, 500, 600, 700].map((x) => `<line x1="${x}" y1="0" x2="${x}" y2="360" stroke="#222" stroke-width="1" />`),
  ].join('');

  body.innerHTML = `
    <div class="panel-box" style="margin-bottom:16px;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <h3 style="margin:0;">Mapa Geográfico da Biblioteca (${countries.length} países)</h3>
        <span class="section-sub">Clique em um país para filtrar no Explorar</span>
      </div>
      ${
        countries.length
          ? `<svg viewBox="0 0 800 360" class="insights-svg">
              <rect width="800" height="360" fill="#121212" rx="8" />
              ${gridLines}
              <line x1="0" y1="180" x2="800" y2="180" stroke="#2a2a2a" stroke-dasharray="4 4" />
              ${bubbles}
            </svg>`
          : `<div class="empty-state">Enriqueça seus artistas no MusicBrainz para preencher a geografia da biblioteca.</div>`
      }
    </div>

    <div class="detail-cols">
      <div class="panel-box">
        <h3>Países (${countries.length})</h3>
        <div class="credit-list">
          ${countries
            .slice(0, 25)
            .map(
              (c) => `
            <div class="credit-item" onclick="jumpToCountryExplore('${escJs(c.code)}')">
              <span><strong>${esc(c.code)}</strong></span>
              <span class="credit-role">${c.album_count} álbuns · ${c.artist_count} artistas</span>
            </div>`
            )
            .join('') || '<div class="section-sub">Sem dados geográficos ainda.</div>'}
        </div>
      </div>

      <div class="panel-box">
        <h3>Principais Cidades / Regiões (${cities.length})</h3>
        <div class="credit-list">
          ${cities
            .map(
              (c) => `
            <div class="credit-item" onclick="jumpToAreaExplore('${escJs(c.city)}')">
              <span><strong>${esc(c.city)}</strong> ${c.code ? `<span style="color:var(--text-muted)">(${esc(c.code)})</span>` : ''}</span>
              <span class="credit-role">${c.artist_count} artistas</span>
            </div>`
            )
            .join('') || '<div class="section-sub">Sem cidades enriquecidas ainda.</div>'}
        </div>
      </div>
    </div>
  `;
}

function _renderTimelineTab(body, data) {
  const tl = data.timeline || [];
  const maxVal = Math.max(1, ...tl.map((d) => Math.max(d.original_count, d.spotify_count)));

  body.innerHTML = `
    <div class="metrics-grid" style="margin-bottom:16px;">
      <div class="metric-box">
        <div class="metric-label">Remasters / Relançamentos Corrigidos</div>
        <div style="font-size:24px; font-weight:800; color:var(--accent); margin-top:4px;">${data.remaster_shift_count || 0}</div>
        <div class="section-sub">Álbuns cuja data no Spotify está ≥ 2 anos após o lançamento original</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">Décadas Cobertas</div>
        <div style="font-size:24px; font-weight:800; margin-top:4px;">${tl.length}</div>
        <div class="section-sub">${tl.length ? `${tl[0].decade}s até ${tl[tl.length - 1].decade}s` : '—'}</div>
      </div>
    </div>

    <div class="panel-box" style="margin-bottom:16px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:14px;">
        <h3 style="margin:0;">Linha do Tempo: Época Original vs. Data no Spotify</h3>
        <div style="display:flex; gap:14px; font-size:12px;">
          <span><span style="color:var(--accent);">■</span> Ano Original (MB/Discogs)</span>
          <span><span style="color:var(--blue-text);">■</span> Ano no Spotify</span>
        </div>
      </div>
      ${
        tl.length
          ? `<div class="timeline-bars">
              ${tl
                .map((d) => {
                  const origPct = Math.round((d.original_count / maxVal) * 100);
                  const spPct = Math.round((d.spotify_count / maxVal) * 100);
                  return `
                    <div class="tl-row" onclick="jumpToDecadeExplore(${d.decade})" title="Clique para filtrar ${d.decade}s no Explorar">
                      <div class="tl-label">${d.decade}s</div>
                      <div class="tl-tracks">
                        <div class="tl-bar-wrap">
                          <div class="tl-bar tl-bar-orig" style="width:${origPct}%"></div>
                          <span class="tl-num">${d.original_count}</span>
                        </div>
                        <div class="tl-bar-wrap">
                          <div class="tl-bar tl-bar-sp" style="width:${spPct}%"></div>
                          <span class="tl-num">${d.spotify_count}</span>
                        </div>
                      </div>
                    </div>`;
                })
                .join('')}
            </div>`
          : `<div class="empty-state">Sem álbuns na biblioteca ainda.</div>`
      }
    </div>

    <div class="detail-cols">
      <div class="panel-box">
        <h3>Top Estilos (Discogs)</h3>
        <div class="chip-bar">
          ${(data.top_styles || []).map((s) => `<span class="tag-pill tag-style" onclick="jumpToTagFilter('styles','${escJs(s.name)}')">${esc(s.name)} (${s.count})</span>`).join('') || '<span class="section-sub">Enriqueça álbuns para ver</span>'}
        </div>
      </div>
      <div class="panel-box">
        <h3>Top Selos & Produtores</h3>
        <div class="credit-list">
          ${(data.top_labels || []).slice(0, 6).map((l) => `<div class="credit-item" onclick="navigate('label/${l.id}')"><span><strong>${esc(l.name)}</strong></span><span class="credit-role">Selo · ${l.count} álbuns</span></div>`).join('')}
          ${(data.top_people || []).slice(0, 6).map((p) => `<div class="credit-item" onclick="navigate('person/${p.id}')"><span><strong>${esc(p.name)}</strong></span><span class="credit-role">${esc(p.role_category)} · ${p.count}</span></div>`).join('')}
        </div>
      </div>
    </div>
  `;
}

// ------------------------------------------------------------------
// Tab 3: Caminhos Musicais (Artist Network Graph & Shortest Path)
// ------------------------------------------------------------------
async function _renderNetworkTab(body) {
  body.innerHTML = `
    <div class="panel-box" style="margin-bottom:16px;">
      <h3 style="margin-top:0;">Encontrar Caminho entre Dois Artistas</h3>
      <div class="section-sub" style="margin-bottom:10px;">Descubra conexões via membros, bandas relacionadas, produtores/músicos creditados e selos em comum.</div>
      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <input type="text" id="pathFromQuery" class="inline-input" placeholder="Artista A (ex: Caetano...)" oninput="searchPathArtist('from', this.value)" />
        <select id="pathFromSel" class="inline-select" style="min-width:190px;"><option value="">Selecione Artista A</option></select>
        <span class="section-sub">→</span>
        <input type="text" id="pathToQuery" class="inline-input" placeholder="Artista B (ex: Gilberto...)" oninput="searchPathArtist('to', this.value)" />
        <select id="pathToSel" class="inline-select" style="min-width:190px;"><option value="">Selecione Artista B</option></select>
        <button class="btn btn-primary btn-sm" onclick="runArtistPath()">Buscar Caminho</button>
      </div>
      <div id="artistPathResult" style="margin-top:12px;"></div>
    </div>

    <div class="panel-box">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
        <h3 style="margin:0;">Mapa de Conexões de um Artista</h3>
        <div style="display:flex; gap:8px; align-items:center;">
          <input type="text" class="inline-input" placeholder="Buscar artista central..." oninput="searchNetworkCenter(this.value)" />
          <select id="netCenterSel" class="inline-select" style="min-width:200px;" onchange="if(this.value) loadArtistNetworkGraph(Number(this.value))">
            <option value="">Escolher artista...</option>
          </select>
        </div>
      </div>
      <div style="display:flex; gap:14px; font-size:12px; margin-bottom:10px;">
        <span><span style="color:var(--accent);">●</span> Relação direta (membro/banda)</span>
        <span><span style="color:var(--blue-text);">●</span> Colaborador/Produtor em comum</span>
        <span><span style="color:var(--amber-text);">●</span> Mesmo selo</span>
      </div>
      <div id="artistNetworkCanvas"><div class="section-sub">Selecione um artista acima ou clique em "Conexões" na página de qualquer artista.</div></div>
    </div>
  `;

  // Pre-populate dropdowns with library artists
  try {
    const res = await api('/api/artists?scope=library&limit=80&sort=albums_desc');
    const opts = (res.items || []).map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join('');
    ['pathFromSel', 'pathToSel', 'netCenterSel'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.innerHTML = `<option value="">Selecionar artista...</option>${opts}`;
    });
    if (_insightsNetworkArtistId) {
      await loadArtistNetworkGraph(_insightsNetworkArtistId);
    } else if ((res.items || []).length) {
      await loadArtistNetworkGraph(res.items[0].id);
    }
  } catch {}
}

async function searchPathArtist(side, q) {
  const sel = document.getElementById(side === 'from' ? 'pathFromSel' : 'pathToSel');
  if (!sel) return;
  const res = await api(`/api/artists?scope=all&limit=30&q=${encodeURIComponent(q)}`);
  sel.innerHTML = (res.items || []).map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join('') || '<option value="">Nenhum encontrado</option>';
}

async function searchNetworkCenter(q) {
  const sel = document.getElementById('netCenterSel');
  if (!sel) return;
  const res = await api(`/api/artists?scope=all&limit=30&q=${encodeURIComponent(q)}`);
  sel.innerHTML = `<option value="">Escolher artista...</option>` + (res.items || []).map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join('');
}

async function runArtistPath() {
  const from = document.getElementById('pathFromSel')?.value;
  const to = document.getElementById('pathToSel')?.value;
  const out = document.getElementById('artistPathResult');
  if (!from || !to) {
    out.innerHTML = `<div class="section-sub">Selecione dois artistas para buscar o caminho.</div>`;
    return;
  }
  out.innerHTML = `<div class="section-sub">Calculando caminho mais curto...</div>`;
  try {
    const res = await api(`/api/insights/path?from=${from}&to=${to}`);
    if (!res.found) {
      out.innerHTML = `<div class="section-sub">Nenhum caminho encontrado (até 4 saltos) com os dados enriquecidos atuais.</div>`;
      return;
    }
    const parts = [];
    res.steps.forEach((st, i) => {
      parts.push(`<button class="btn btn-secondary btn-sm" onclick="navigate('artist/${st.id}')">${esc(st.name)}</button>`);
      if (res.edges[i]) {
        const e = res.edges[i];
        const cls = e.kind === 'relation' ? 'tag-genre' : e.kind === 'credit' ? 'tag-mb' : 'tag-amber';
        parts.push(`<span class="tag-pill ${cls}">— ${esc(e.label)} →</span>`);
      }
    });
    out.innerHTML = `<div style="display:flex; flex-wrap:wrap; align-items:center; gap:8px;">${parts.join('')}</div>`;
  } catch (err) {
    out.innerHTML = `<div class="section-sub">Erro: ${esc(err.message)}</div>`;
  }
}

async function loadArtistNetworkGraph(artistId) {
  _insightsNetworkArtistId = artistId;
  const canvas = document.getElementById('artistNetworkCanvas');
  if (!canvas) return;
  canvas.innerHTML = `<div class="section-sub">Carregando grafo de conexões...</div>`;
  try {
    const net = await api(`/api/insights/network/${artistId}?limit=14`);
    const nodes = net.nodes || [];
    const edges = net.edges || [];
    if (nodes.length <= 1) {
      canvas.innerHTML = `<div class="empty-state">Nenhuma conexão local encontrada para este artista ainda. Enriqueça mais álbuns/artistas no MusicBrainz e Discogs.</div>`;
      return;
    }

    const cx = 400, cy = 210, R = 155;
    const centerNode = nodes.find((n) => n.id === net.center_id) || nodes[0];
    const outerNodes = nodes.filter((n) => n.id !== centerNode.id);
    const pos = { [centerNode.id]: { x: cx, y: cy } };
    outerNodes.forEach((n, idx) => {
      const ang = (2 * Math.PI * idx) / outerNodes.length - Math.PI / 2;
      pos[n.id] = { x: cx + R * Math.cos(ang), y: cy + R * Math.sin(ang) };
    });

    const colorOf = (kind) => (kind === 'relation' ? '#1db954' : kind === 'credit' ? '#7cc0ff' : '#fbbf24');

    const edgesSVG = edges
      .map((e) => {
        const p1 = pos[e.source], p2 = pos[e.target];
        if (!p1 || !p2) return '';
        const mx = ((p1.x + p2.x) / 2).toFixed(1);
        const my = ((p1.y + p2.y) / 2).toFixed(1);
        return `
          <line x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}"
                stroke="${colorOf(e.kind)}" stroke-opacity="0.55" stroke-width="1.6" />
          <text x="${mx}" y="${my}" text-anchor="middle" fill="#b3b3b3" font-size="9">${esc(e.label.slice(0, 22))}</text>`;
      })
      .join('');

    const nodesSVG = nodes
      .map((n) => {
        const p = pos[n.id];
        const isCenter = n.id === centerNode.id;
        return `
          <g style="cursor:pointer;" onclick="${isCenter ? `navigate('artist/${n.id}')` : `loadArtistNetworkGraph(${n.id})`}">
            <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${isCenter ? 26 : 16}"
                    fill="${isCenter ? '#1db954' : '#242424'}" stroke="${isCenter ? '#fff' : '#555'}" stroke-width="1.8" />
            <text x="${p.x.toFixed(1)}" y="${(p.y + (isCenter ? 40 : 28)).toFixed(1)}"
                  text-anchor="middle" fill="#fff" font-size="${isCenter ? 12 : 10}" font-weight="${isCenter ? 700 : 600}">${esc(n.name.slice(0, 24))}</text>
            <title>${esc(n.name)} — clique para ${isCenter ? 'abrir artista' : 'centralizar grafo'}</title>
          </g>`;
      })
      .join('');

    canvas.innerHTML = `
      <svg viewBox="0 0 800 420" class="insights-svg">
        <rect width="800" height="420" fill="#121212" rx="8" />
        ${edgesSVG}
        ${nodesSVG}
      </svg>
      <div class="section-sub" style="margin-top:8px;">Clique em qualquer artista ao redor para centralizar o grafo nele, ou no nó verde central para abrir sua página.</div>
    `;
  } catch (err) {
    canvas.innerHTML = `<div class="section-sub">Erro ao carregar grafo: ${esc(err.message)}</div>`;
  }
}
