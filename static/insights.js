/* BibSort v3 — Panorama: Mapa Geográfico, Linha do Tempo Real & Caminhos Musicais */

const COUNTRY_COORDS = {
  US: [-98, 39], CA: [-106, 56], MX: [-102, 23], BR: [-52, -14], AR: [-64, -34],
  CL: [-71, -35], CO: [-74, 4], PE: [-76, -10], UY: [-56, -33], VE: [-66, 7],
  EC: [-78, -1], BO: [-64, -17], PY: [-58, -23], CR: [-84, 10], PA: [-80, 9],
  CU: [-79, 22], JM: [-77, 18], PR: [-66, 18], DO: [-70, 19],
  GB: [-2, 54], IE: [-8, 53], FR: [2, 46], DE: [10, 51], IT: [12, 42],
  ES: [-4, 40], PT: [-8, 39], NL: [5, 52], BE: [4, 51], CH: [8, 47],
  AT: [14, 47], SE: [15, 62], NO: [9, 61], DK: [10, 56], FI: [26, 64],
  IS: [-19, 65], PL: [19, 52], CZ: [15, 50], SK: [19, 49], HU: [19, 47],
  RO: [25, 46], BG: [25, 43], GR: [22, 39], HR: [16, 45], RS: [21, 44],
  SI: [15, 46], EE: [25, 59], LV: [25, 57], LT: [24, 55], BY: [28, 54],
  RU: [90, 60], UA: [32, 49], TR: [35, 39], IL: [35, 31], LB: [36, 34],
  ZA: [24, -29], NG: [8, 9], GH: [-1, 8], CM: [12, 6], CD: [23, -3],
  KE: [38, 1], ML: [-4, 17], SN: [-14, 14], ET: [39, 9], EG: [30, 26],
  MA: [-6, 32], DZ: [3, 28], TN: [9, 34], CV: [-24, 16], AO: [18, -12],
  IN: [79, 21], PK: [69, 30], JP: [138, 36], KR: [128, 36], CN: [104, 35],
  TW: [121, 24], HK: [114, 22], AU: [134, -25], NZ: [172, -41],
  ID: [117, -2], TH: [101, 15], PH: [122, 13], VN: [107, 16], MY: [102, 4], SG: [104, 1],
};

const COUNTRY_NAMES = {
  US: 'Estados Unidos', CA: 'Canadá', MX: 'México', BR: 'Brasil', AR: 'Argentina',
  CL: 'Chile', CO: 'Colômbia', PE: 'Peru', UY: 'Uruguai', VE: 'Venezuela',
  EC: 'Equador', BO: 'Bolívia', PY: 'Paraguai', CR: 'Costa Rica', PA: 'Panamá',
  CU: 'Cuba', JM: 'Jamaica', PR: 'Porto Rico', DO: 'Rep. Dominicana',
  GB: 'Reino Unido', IE: 'Irlanda', FR: 'França', DE: 'Alemanha', IT: 'Itália',
  ES: 'Espanha', PT: 'Portugal', NL: 'Países Baixos', BE: 'Bélgica', CH: 'Suíça',
  AT: 'Áustria', SE: 'Suécia', NO: 'Noruega', DK: 'Dinamarca', FI: 'Finlândia',
  IS: 'Islândia', PL: 'Polônia', CZ: 'Tchéquia', SK: 'Eslováquia', HU: 'Hungria',
  RO: 'Romênia', BG: 'Bulgária', GR: 'Grécia', HR: 'Croácia', RS: 'Sérvia',
  SI: 'Eslovênia', EE: 'Estônia', LV: 'Letônia', LT: 'Lituânia', BY: 'Belarus',
  RU: 'Rússia', UA: 'Ucrânia', TR: 'Turquia', IL: 'Israel', LB: 'Líbano',
  ZA: 'África do Sul', NG: 'Nigéria', GH: 'Gana', CM: 'Camarões', CD: 'RD Congo',
  KE: 'Quênia', ML: 'Mali', SN: 'Senegal', ET: 'Etiópia', EG: 'Egito',
  MA: 'Marrocos', DZ: 'Argélia', TN: 'Tunísia', CV: 'Cabo Verde', AO: 'Angola',
  IN: 'Índia', PK: 'Paquistão', JP: 'Japão', KR: 'Coreia do Sul', CN: 'China',
  TW: 'Taiwan', HK: 'Hong Kong', AU: 'Austrália', NZ: 'Nova Zelândia',
  ID: 'Indonésia', TH: 'Tailândia', PH: 'Filipinas', VN: 'Vietnã', MY: 'Malásia', SG: 'Singapura',
};

// Stylized world continent & major island polygons in [lon, lat] degrees
const WORLD_LAND_POLYGONS = [
  // North America
  [[-168,66],[-162,70],[-140,70],[-124,70],[-95,69],[-80,63],[-64,60],[-56,52],[-60,46],[-67,44],[-70,41],[-75,35],[-81,25],[-83,29],[-90,29],[-97,26],[-97,19],[-88,21],[-84,11],[-78,8],[-83,9],[-92,15],[-105,20],[-110,24],[-117,32],[-124,40],[-125,49],[-135,57],[-152,60],[-164,55],[-166,60]],
  // Greenland
  [[-52,60],[-42,60],[-34,68],[-20,74],[-20,82],[-42,83],[-62,80],[-72,76],[-58,68]],
  // Cuba & Caribbean
  [[-84,22],[-75,20],[-74,21],[-81,23]],
  // South America
  [[-78,9],[-72,11],[-62,10],[-50,1],[-35,-6],[-38,-14],[-41,-22],[-48,-27],[-54,-34],[-62,-40],[-67,-52],[-71,-55],[-75,-48],[-72,-35],[-70,-18],[-81,-5],[-79,2]],
  // UK & Ireland
  [[-6,50],[-1,51],[1,52],[-1,55],[-3,58],[-6,57],[-5,53]],
  [[-10,51],[-6,52],[-6,55],[-9,55]],
  // Iceland
  [[-24,64],[-14,64],[-14,66],[-22,66]],
  // Mainland Europe
  [[-9,37],[-9,43],[-2,43],[-5,48],[2,51],[6,53],[9,55],[11,54],[19,55],[24,57],[28,60],[32,68],[42,67],[55,68],[58,52],[46,46],[39,45],[30,46],[28,41],[24,38],[20,40],[16,42],[18,40],[15,38],[12,41],[14,45],[9,44],[5,43],[3,42],[-1,38],[-5,36]],
  // Scandinavia
  [[5,59],[10,58],[12,56],[16,56],[19,60],[21,64],[25,65],[22,60],[29,60],[31,69],[25,71],[16,69],[10,64],[5,61]],
  // Africa
  [[-17,15],[-12,28],[-6,36],[10,37],[12,33],[25,31],[33,31],[43,12],[51,11],[41,-2],[40,-15],[35,-24],[28,-33],[18,-34],[14,-22],[12,-6],[9,4],[0,5],[-8,5],[-15,11]],
  // Madagascar
  [[44,-25],[47,-25],[50,-15],[48,-13],[44,-20]],
  // Asia
  [[27,40],[35,36],[36,31],[44,13],[55,22],[59,25],[67,25],[73,20],[77,8],[81,16],[89,22],[98,16],[101,3],[104,2],[103,10],[109,12],[108,21],[118,24],[122,31],[120,39],[126,38],[129,35],[129,41],[136,44],[141,53],[160,60],[178,66],[170,70],[135,72],[105,76],[80,72],[60,68],[58,52],[48,46],[40,42]],
  // Japan
  [[130,31],[135,34],[141,36],[141,41],[145,44],[141,45],[138,38],[131,34]],
  // Taiwan & Philippines
  [[120,22],[122,25],[121,25],[120,23]],
  [[120,14],[123,18],[126,8],[122,7]],
  // Indonesia (Sumatra, Java, Borneo)
  [[95,5],[105,-6],[104,-6],[96,2]],
  [[106,-6],[114,-8],[114,-7],[106,-5]],
  [[109,1],[117,6],[118,-3],[111,-3]],
  // Australia
  [[114,-22],[122,-18],[131,-12],[136,-12],[142,-11],[146,-19],[153,-28],[150,-37],[141,-38],[135,-34],[125,-33],[115,-34],[113,-26]],
  // Tasmania & New Zealand
  [[145,-41],[148,-41],[147,-43]],
  [[167,-46],[172,-43],[174,-41],[178,-37],[174,-35],[172,-40],[167,-45]],
];

const MAP_REGIONS = {
  world: { label: 'Mundo', lonMin: -180, lonMax: 180, latMax: 84, latMin: -58 },
  europe: { label: 'Europa', lonMin: -15, lonMax: 42, latMax: 72, latMin: 34 },
  americas: { label: 'Américas', lonMin: -135, lonMax: -30, latMax: 68, latMin: -56 },
  asia_oceania: { label: 'Ásia & Oceania', lonMin: 60, lonMax: 180, latMax: 58, latMin: -48 },
  africa: { label: 'África', lonMin: -22, lonMax: 55, latMax: 38, latMin: -38 },
};

let _insightsTab = 'geo';
let _insightsNetworkArtistId = null;
let _geoRegion = 'world';
let _netKinds = { collab: true, relation: true, credit: true, label: false };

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

function setGeoRegion(regionKey) {
  _geoRegion = MAP_REGIONS[regionKey] ? regionKey : 'world';
  const body = document.getElementById('insightsBody');
  if (body && window._insightsData) _renderGeoTab(body, window._insightsData);
}

function showGeoTooltip(ev, code, albums, artists) {
  const tip = document.getElementById('geoMapTooltip');
  const stage = document.getElementById('geoMapStage');
  if (!tip || !stage) return;
  const rect = stage.getBoundingClientRect();
  const x = ev.clientX - rect.left;
  const y = ev.clientY - rect.top;
  const fullName = COUNTRY_NAMES[code] || code;
  tip.innerHTML = `
    <strong>${esc(fullName)} (${esc(code)})</strong>
    <span>${albums} ${albums === 1 ? 'álbum' : 'álbuns'} · ${artists} ${artists === 1 ? 'artista' : 'artistas'} — clique para filtrar</span>
  `;
  tip.style.left = `${Math.max(95, Math.min(rect.width - 95, x))}px`;
  tip.style.top = `${Math.max(46, y)}px`;
  tip.classList.remove('hidden');
}

function hideGeoTooltip() {
  const tip = document.getElementById('geoMapTooltip');
  if (tip) tip.classList.add('hidden');
}

function _relaxMapBubbles(nodes, bounds, padding) {
  // Deterministic gentle separation so dense regions (like Europe) never overlap into unreadable text
  for (let iter = 0; iter < 48; iter++) {
    let moved = false;
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i];
        const b = nodes[j];
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let dist = Math.hypot(dx, dy);
        const minDist = a.r + b.r + padding;
        if (dist < minDist) {
          if (dist < 0.01) {
            dx = 0.5;
            dy = 0.5;
            dist = Math.hypot(dx, dy);
          }
          const push = (minDist - dist) * 0.52;
          const ux = dx / dist;
          const uy = dy / dist;
          // Smaller bubbles yield slightly more than big anchors
          const wa = b.r / (a.r + b.r);
          const wb = a.r / (a.r + b.r);
          a.x -= ux * push * wa;
          a.y -= uy * push * wa;
          b.x += ux * push * wb;
          b.y += uy * push * wb;
          moved = true;
        }
      }
    }
    // Gentle spring back toward true geographic coordinates & clamp within viewBox
    for (const n of nodes) {
      n.x += (n.gx - n.x) * 0.06;
      n.y += (n.gy - n.y) * 0.06;
      n.x = Math.max(bounds.xMin + n.r + 2, Math.min(bounds.xMax - n.r - 2, n.x));
      n.y = Math.max(bounds.yMin + n.r + 2, Math.min(bounds.yMax - n.r - 2, n.y));
    }
    if (!moved) break;
  }
}

function _renderGeoTab(body, data) {
  const countries = data.countries || [];
  const cities = data.cities || [];
  const maxAlb = Math.max(1, ...countries.map((c) => c.album_count || c.artist_count || 1));

  // World coordinate space: 800 x 380 covering lon [-180, 180], lat [84, -58]
  const W = 800;
  const H = 380;
  const LAT_MAX = 84;
  const LAT_MIN = -58;
  const projX = (lon) => ((lon + 180) / 360) * W;
  const projY = (lat) => ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * H;

  // Compute viewBox for selected region preserving 800:380 aspect ratio
  const reg = MAP_REGIONS[_geoRegion] || MAP_REGIONS.world;
  let vx0 = projX(reg.lonMin);
  let vx1 = projX(reg.lonMax);
  let vy0 = projY(reg.latMax);
  let vy1 = projY(reg.latMin);
  let vw = vx1 - vx0;
  let vh = vy1 - vy0;
  const targetRatio = W / H;
  if (vw / vh > targetRatio) {
    const newH = vw / targetRatio;
    vy0 -= (newH - vh) / 2;
    vh = newH;
  } else {
    const newW = vh * targetRatio;
    vx0 -= (newW - vw) / 2;
    vw = newW;
  }
  const scale = vw / W; // 1.0 for world, ~0.22 for Europe

  const landPaths = WORLD_LAND_POLYGONS.map((poly) => {
    const pts = poly.map(([lon, lat]) => `${projX(lon).toFixed(1)},${projY(lat).toFixed(1)}`).join(' ');
    return `<polygon points="${pts}" class="map-land" />`;
  }).join('');

  // Subtle graticule (every 30 deg lon, 30 deg lat)
  const graticule = [
    ...[-150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150].map((lon) => {
      const x = projX(lon).toFixed(1);
      return `<line x1="${x}" y1="0" x2="${x}" y2="${H}" stroke="#1a1e1c" stroke-width="${(0.7 * scale).toFixed(2)}" />`;
    }),
    ...[-30, 0, 30, 60].map((lat) => {
      const y = projY(lat).toFixed(1);
      const isEq = lat === 0;
      return `<line x1="0" y1="${y}" x2="${W}" y2="${y}" stroke="${isEq ? '#262c29' : '#1a1e1c'}" stroke-width="${(0.7 * scale).toFixed(2)}" ${isEq ? `stroke-dasharray="${(4 * scale).toFixed(1)} ${(4 * scale).toFixed(1)}"` : ''} />`;
    }),
  ].join('');

  // Build visible country nodes and separate overlapping bubbles
  const mapNodes = countries
    .filter((c) => COUNTRY_COORDS[c.code])
    .map((c) => {
      const [lon, lat] = COUNTRY_COORDS[c.code];
      const gx = projX(lon);
      const gy = projY(lat);
      const val = c.album_count || c.artist_count || 1;
      const baseR = 7 + Math.sqrt(val / maxAlb) * 16;
      const r = baseR * scale;
      return { ...c, gx, gy, x: gx, y: gy, r };
    })
    .filter((n) => n.gx >= vx0 - n.r * 2 && n.gx <= vx0 + vw + n.r * 2 && n.gy >= vy0 - n.r * 2 && n.gy <= vy0 + vh + n.r * 2);

  _relaxMapBubbles(
    mapNodes,
    { xMin: vx0, xMax: vx0 + vw, yMin: vy0, yMax: vy0 + vh },
    2.2 * scale
  );

  // Leader lines for any bubble nudged from its exact geo anchor
  const leaders = mapNodes
    .map((n) => {
      const drift = Math.hypot(n.x - n.gx, n.y - n.gy);
      if (drift < n.r * 0.45) return '';
      return `
        <line x1="${n.gx.toFixed(1)}" y1="${n.gy.toFixed(1)}" x2="${n.x.toFixed(1)}" y2="${n.y.toFixed(1)}"
              stroke="rgba(29,185,84,0.45)" stroke-width="${(0.9 * scale).toFixed(2)}" />
        <circle cx="${n.gx.toFixed(1)}" cy="${n.gy.toFixed(1)}" r="${(1.8 * scale).toFixed(2)}" fill="#1db954" opacity="0.85" />
      `;
    })
    .join('');

  const bubbles = mapNodes
    .map((c) => {
      const fontSize = Math.max(6.5, Math.min(11, (c.r / scale) * 0.65)) * scale;
      const strokeW = (1.35 * scale).toFixed(2);
      return `
        <g class="map-node"
           onclick="jumpToCountryExplore('${escJs(c.code)}')"
           onmousemove="showGeoTooltip(event, '${escJs(c.code)}', ${c.album_count || 0}, ${c.artist_count || 0})"
           onmouseleave="hideGeoTooltip()"
           style="cursor:pointer;">
          <circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="${c.r.toFixed(2)}"
                  fill="rgba(29,185,84,0.32)" stroke="#1db954" stroke-width="${strokeW}" />
          <text x="${c.x.toFixed(1)}" y="${(c.y + fontSize * 0.35).toFixed(1)}"
                text-anchor="middle" fill="#fff" font-size="${fontSize.toFixed(2)}" font-weight="700"
                style="pointer-events:none;">${esc(c.code)}</text>
        </g>`;
    })
    .join('');

  const regionChips = Object.entries(MAP_REGIONS)
    .map(([key, cfg]) => `<button class="chip ${_geoRegion === key ? 'active' : ''}" onclick="setGeoRegion('${key}')">${cfg.label}</button>`)
    .join('');

  body.innerHTML = `
    <div class="panel-box" style="margin-bottom:16px;">
      <div class="map-controls">
        <div>
          <h3 style="margin:0;">Mapa Geográfico da Biblioteca (${countries.length} países)</h3>
          <div class="section-sub" style="font-size:12px;">Passe o mouse para detalhes ou clique em um país para filtrar em Álbuns</div>
        </div>
        <div class="chip-bar">${regionChips}</div>
      </div>
      ${
        countries.length
          ? `<div class="map-stage" id="geoMapStage">
              <div id="geoMapTooltip" class="map-tooltip hidden"></div>
              <svg viewBox="${vx0.toFixed(1)} ${vy0.toFixed(1)} ${vw.toFixed(1)} ${vh.toFixed(1)}" class="insights-svg">
                <rect x="${vx0.toFixed(1)}" y="${vy0.toFixed(1)}" width="${vw.toFixed(1)}" height="${vh.toFixed(1)}" fill="#0f1211" />
                ${graticule}
                ${landPaths}
                ${leaders}
                ${bubbles}
              </svg>
            </div>`
          : `<div class="empty-state">Enriqueça seus artistas no MusicBrainz para preencher a geografia da biblioteca.</div>`
      }
    </div>

    <div class="detail-cols">
      <div class="panel-box">
        <h3>Países (${countries.length})</h3>
        <div class="credit-list">
          ${countries
            .map(
              (c) => `
            <div class="credit-item" onclick="jumpToCountryExplore('${escJs(c.code)}')">
              <span><strong>${esc(COUNTRY_NAMES[c.code] || c.code)}</strong> <span style="color:var(--text-muted)">(${esc(c.code)})</span></span>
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
                    <div class="tl-row" onclick="jumpToDecadeExplore(${d.decade})" title="Clique para filtrar ${d.decade}s em Álbuns">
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
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <input type="text" class="inline-input" placeholder="Buscar artista central..." oninput="searchNetworkCenter(this.value)" />
          <select id="netCenterSel" class="inline-select" style="min-width:200px;" onchange="if(this.value) loadArtistNetworkGraph(Number(this.value))">
            <option value="">Escolher artista...</option>
          </select>
        </div>
      </div>
      <div class="chip-bar" style="margin-bottom:12px;" id="netKindBar">
        <span style="font-size:11px; color:var(--text-muted); font-weight:700;">CONEXÕES:</span>
        <button class="chip ${_netKinds.collab ? 'active' : ''}" onclick="toggleNetKind('collab')"><span style="color:#1db954;">●</span> Parcerias diretas</button>
        <button class="chip ${_netKinds.relation ? 'active' : ''}" onclick="toggleNetKind('relation')"><span style="color:#c084fc;">●</span> Membro / Banda</button>
        <button class="chip ${_netKinds.credit ? 'active' : ''}" onclick="toggleNetKind('credit')"><span style="color:#7cc0ff;">●</span> Créditos / Compositores</button>
        <button class="chip ${_netKinds.label ? 'active' : ''}" onclick="toggleNetKind('label')"><span style="color:#fbbf24;">●</span> Mesmo selo</button>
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
        const cls = e.kind === 'collab' ? 'tag-genre' : e.kind === 'relation' ? 'tag-mb' : e.kind === 'credit' ? 'tag-style' : 'tag-amber';
        parts.push(`<span class="tag-pill ${cls}">— ${esc(e.label)} →</span>`);
      }
    });
    out.innerHTML = `<div style="display:flex; flex-wrap:wrap; align-items:center; gap:8px;">${parts.join('')}</div>`;
  } catch (err) {
    out.innerHTML = `<div class="section-sub">Erro: ${esc(err.message)}</div>`;
  }
}

function toggleNetKind(kind) {
  _netKinds[kind] = !_netKinds[kind];
  const bar = document.getElementById('netKindBar');
  if (bar) {
    bar.innerHTML = `
      <span style="font-size:11px; color:var(--text-muted); font-weight:700;">CONEXÕES:</span>
      <button class="chip ${_netKinds.collab ? 'active' : ''}" onclick="toggleNetKind('collab')"><span style="color:#1db954;">●</span> Parcerias diretas</button>
      <button class="chip ${_netKinds.relation ? 'active' : ''}" onclick="toggleNetKind('relation')"><span style="color:#c084fc;">●</span> Membro / Banda</button>
      <button class="chip ${_netKinds.credit ? 'active' : ''}" onclick="toggleNetKind('credit')"><span style="color:#7cc0ff;">●</span> Créditos / Compositores</button>
      <button class="chip ${_netKinds.label ? 'active' : ''}" onclick="toggleNetKind('label')"><span style="color:#fbbf24;">●</span> Mesmo selo</button>
    `;
  }
  if (_insightsNetworkArtistId) loadArtistNetworkGraph(_insightsNetworkArtistId);
}

function highlightNetNode(nodeId) {
  const svg = document.getElementById('netGraphSvg');
  const infoBar = document.getElementById('netHoverInfo');
  const data = window._lastNetworkData;
  if (!svg || !data) return;

  if (!nodeId) {
    svg.querySelectorAll('.net-edge').forEach((el) => {
      el.setAttribute('stroke-opacity', el.dataset.inter === '1' ? '0.28' : '0.6');
      el.setAttribute('stroke-width', el.dataset.inter === '1' ? '1.1' : '1.8');
    });
    svg.querySelectorAll('.net-node').forEach((el) => el.setAttribute('opacity', '1'));
    if (infoBar) infoBar.innerHTML = 'Passe o mouse sobre um artista para destacar suas conexões, clique para centralizar nele ou clique no nó verde central para abrir sua página.';
    return;
  }

  const connected = new Set([nodeId]);
  const relDescs = [];
  const nameById = new Map((data.nodes || []).map((n) => [n.id, n.name]));
  svg.querySelectorAll('.net-edge').forEach((el) => {
    const s = Number(el.dataset.source);
    const t = Number(el.dataset.target);
    if (s === nodeId || t === nodeId) {
      connected.add(s);
      connected.add(t);
      el.setAttribute('stroke-opacity', '0.95');
      el.setAttribute('stroke-width', '2.5');
      const other = s === nodeId ? t : s;
      relDescs.push(`<strong>${esc(nameById.get(other) || '')}</strong> (${esc(el.dataset.label || '')})`);
    } else {
      el.setAttribute('stroke-opacity', '0.08');
      el.setAttribute('stroke-width', '1');
    }
  });
  svg.querySelectorAll('.net-node').forEach((el) => {
    el.setAttribute('opacity', connected.has(Number(el.dataset.id)) ? '1' : '0.25');
  });
  if (infoBar) {
    infoBar.innerHTML = `<strong>${esc(nameById.get(nodeId) || '')}</strong> conectado a: ${relDescs.slice(0, 6).join(' · ') || '—'}`;
  }
}

async function loadArtistNetworkGraph(artistId) {
  _insightsNetworkArtistId = artistId;
  const canvas = document.getElementById('artistNetworkCanvas');
  if (!canvas) return;
  canvas.innerHTML = `<div class="section-sub">Carregando grafo de conexões...</div>`;
  try {
    const activeKinds = Object.entries(_netKinds).filter(([, on]) => on).map(([k]) => k);
    if (!activeKinds.length) {
      canvas.innerHTML = `<div class="empty-state">Ative pelo menos um tipo de conexão acima.</div>`;
      return;
    }
    const qs = new URLSearchParams({
      limit: '18',
      include_labels: _netKinds.label ? '1' : '0',
      kinds: activeKinds.join(','),
    });
    const net = await api(`/api/insights/network/${artistId}?${qs.toString()}`);
    window._lastNetworkData = net;
    const nodes = net.nodes || [];
    const edges = net.edges || [];
    if (nodes.length <= 1) {
      canvas.innerHTML = `<div class="empty-state">Nenhuma conexão encontrada com os filtros ativos. Tente ativar "Mesmo selo" ou enriquecer mais artistas/álbuns.</div>`;
      return;
    }

    const W = 800, H = 440, cx = W / 2, cy = H / 2, R = 165;
    const centerNode = nodes.find((n) => n.id === net.center_id) || nodes[0];
    const outerNodes = nodes.filter((n) => n.id !== centerNode.id);
    const pos = { [centerNode.id]: { x: cx, y: cy } };
    outerNodes.forEach((n, idx) => {
      const ang = (2 * Math.PI * idx) / outerNodes.length - Math.PI / 2;
      pos[n.id] = { x: cx + R * Math.cos(ang), y: cy + R * Math.sin(ang) };
    });

    const colorOf = (kind) =>
      kind === 'collab' ? '#1db954' : kind === 'relation' ? '#c084fc' : kind === 'credit' ? '#7cc0ff' : '#fbbf24';
    const badgeOf = (kind) =>
      kind === 'collab' ? 'tag-genre' : kind === 'relation' ? 'tag-mb' : kind === 'credit' ? 'tag-style' : 'tag-amber';

    const edgesSVG = edges
      .map((e) => {
        const p1 = pos[e.source], p2 = pos[e.target];
        if (!p1 || !p2) return '';
        const isInter = e.source !== centerNode.id && e.target !== centerNode.id;
        return `
          <line class="net-edge"
                data-source="${e.source}" data-target="${e.target}" data-inter="${isInter ? '1' : '0'}" data-label="${esc(e.label)}"
                x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}"
                stroke="${colorOf(e.kind)}"
                stroke-opacity="${isInter ? '0.28' : '0.6'}"
                stroke-width="${isInter ? '1.1' : '1.8'}"
                ${isInter ? 'stroke-dasharray="3 3"' : ''} />`;
      })
      .join('');

    const nodesSVG = nodes
      .map((n) => {
        const p = pos[n.id];
        const isCenter = n.id === centerNode.id;
        const primaryEdge = edges.find((e) => (e.source === centerNode.id && e.target === n.id) || (e.target === centerNode.id && e.source === n.id));
        const ringColor = isCenter ? '#ffffff' : primaryEdge ? colorOf(primaryEdge.kind) : '#555';
        return `
          <g class="net-node" data-id="${n.id}" style="cursor:pointer;"
             onmouseenter="highlightNetNode(${n.id})"
             onmouseleave="highlightNetNode(null)"
             onclick="${isCenter ? `navigate('artist/${n.id}')` : `loadArtistNetworkGraph(${n.id})`}">
            <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${isCenter ? 26 : 15}"
                    fill="${isCenter ? '#1db954' : '#202020'}" stroke="${ringColor}" stroke-width="${isCenter ? 2.2 : 1.8}" />
            <text x="${p.x.toFixed(1)}" y="${(p.y + (isCenter ? 41 : 27)).toFixed(1)}"
                  text-anchor="middle" fill="#fff" font-size="${isCenter ? 12 : 10}" font-weight="${isCenter ? 800 : 600}"
                  style="pointer-events:none;">${esc(n.name.slice(0, 22))}</text>
            <title>${esc(n.name)}${primaryEdge ? ` — ${esc(primaryEdge.label)}` : ''}</title>
          </g>`;
      })
      .join('');

    const centerEdges = edges.filter((e) => e.source === centerNode.id || e.target === centerNode.id);
    const nameMap = new Map(nodes.map((n) => [n.id, n]));
    const listHTML = centerEdges
      .map((e) => {
        const otherId = e.source === centerNode.id ? e.target : e.source;
        const other = nameMap.get(otherId);
        if (!other) return '';
        return `
          <div class="credit-item" onclick="loadArtistNetworkGraph(${other.id})" onmouseenter="highlightNetNode(${other.id})" onmouseleave="highlightNetNode(null)">
            <span><strong>${esc(other.name)}</strong> ${other.country ? `<span style="color:var(--text-muted)">(${esc(other.country)})</span>` : ''}</span>
            <span class="tag-pill ${badgeOf(e.kind)}" style="flex-shrink:0;">${esc(e.label)}</span>
          </div>`;
      })
      .join('');

    canvas.innerHTML = `
      <svg id="netGraphSvg" viewBox="0 0 ${W} ${H}" class="insights-svg">
        <rect width="${W}" height="${H}" fill="#0f1211" rx="8" />
        ${edgesSVG}
        ${nodesSVG}
      </svg>
      <div id="netHoverInfo" class="section-sub" style="margin-top:8px; min-height:20px;">
        Passe o mouse sobre um artista para destacar suas conexões, clique para centralizar nele ou clique no nó verde central para abrir sua página.
      </div>
      <div class="credit-list" style="margin-top:10px; max-height:240px; overflow-y:auto;">${listHTML}</div>
    `;
  } catch (err) {
    canvas.innerHTML = `<div class="section-sub">Erro ao carregar grafo: ${esc(err.message)}</div>`;
  }
}
