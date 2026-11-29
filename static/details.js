/* BibSort — Artist, Album & Track/Work Detail Views + Manual Match Modal */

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
          (ar.collaborators || []).length
            ? `<div class="panel-box"><h3>Parcerias & Colaborações (${ar.collaborators.length})</h3><div class="credit-list">
                ${ar.collaborators
                  .map(
                    (c) => `
                  <div class="credit-item" onclick="navigate('artist/${c.id}')">
                    <span><strong>${esc(c.name)}</strong> ${c.country ? `<span style="color:var(--text-muted)">(${esc(c.country)})</span>` : ''}</span>
                    <span class="credit-role">${c.album_count} ${c.album_count === 1 ? 'disco' : 'discos'} · ${esc(c.sample_album || '')}</span>
                  </div>`
                  )
                  .join('')}
              </div></div>`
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

