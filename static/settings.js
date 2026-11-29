/* BibSort v3 — Settings, Credentials Generator & First-Time Setup Tutorial */

async function renderSettings(container) {
  container.innerHTML = `<div class="loading-state">Carregando configurações...</div>`;
  const st = await api('/api/settings/credentials');
  window._spotifyConfigured = !!st.spotify_configured;
  const firstTime = !st.file_exists || !st.spotify_configured || !st.discogs_configured || !st.mb_configured;

  container.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <div>
        <h2>Credenciais & Configuração</h2>
        <div class="section-sub">Configure suas chaves das 3 APIs para gerar ou atualizar automaticamente o arquivo <code>credentials.txt</code>.</div>
      </div>
      <button class="btn btn-secondary btn-sm" onclick="testAllCredentials()">Testar Conexões</button>
    </div>

    ${
      firstTime
        ? `<div class="panel-box" style="border-color:var(--accent); background:rgba(29,185,84,0.08);">
            <h3>Primeira utilização detectada</h3>
            <div class="section-sub">Siga o tutorial passo a passo ao lado para criar suas credenciais gratuitas no Spotify, Discogs e MusicBrainz, preencha os campos abaixo e clique em <strong>Salvar e gerar credentials.txt</strong>.</div>
          </div>`
        : ''
    }

    <div class="metrics-grid">
      <div class="metric-box">
        <div class="metric-label">Arquivo credentials.txt</div>
        <div class="metric-val" style="font-size:15px;">${st.file_exists ? 'Criado' : 'Não encontrado'}</div>
        <div class="metric-sub" style="word-break:break-all;">${esc(st.file_path)}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">Spotify</div>
        <div class="metric-val" style="font-size:15px;">${st.spotify_has_tokens ? (st.spotify_write_scopes ? 'Conectado (Leitura + Escrita)' : 'Conectado (Leitura)') : (st.spotify_configured ? 'Falta conectar OAuth' : 'Não configurado')}</div>
        <div class="metric-sub">${st.spotify_configured ? `Client ID: ${esc(st.spotify_masked)}` : 'OAuth PKCE sem Client Secret'}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">Discogs</div>
        <div class="metric-val" style="font-size:15px;">${st.discogs_configured ? 'Configurado' : 'Pendente'}</div>
        <div class="metric-sub">${st.discogs_configured ? `Token: ${esc(st.discogs_masked)}` : 'Personal Access Token'}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">MusicBrainz</div>
        <div class="metric-val" style="font-size:15px;">${st.mb_configured ? 'Configurado' : 'Pendente'}</div>
        <div class="metric-sub">${esc(st.mb_email || 'E-mail para User-Agent')}</div>
      </div>
    </div>

    <div id="credTestResults" class="hidden" style="margin-bottom:16px;"></div>

    <div class="detail-cols">
      <div>
        <div class="panel-box">
          <h3>Formulário de Credenciais</h3>
          <form onsubmit="submitCredentialsForm(event)" style="display:flex; flex-direction:column; gap:14px;">
            <div class="modal-field">
              <label>Spotify — Client ID</label>
              <input type="password" id="credSpClientId" value="" placeholder="${st.spotify_configured ? 'Já configurado (deixe em branco para manter)' : 'Cole aqui o Client ID do Spotify'}" autocomplete="off" />
              <div class="section-sub" style="font-size:11px;">
                Os tokens de acesso e renovação (<code>access_token</code> e <code>refresh_token</code>) são gerados automaticamente ao clicar em <strong>Conectar com Spotify</strong> abaixo.
              </div>
            </div>

            <div class="modal-field">
              <label>Discogs — Personal Access Token</label>
              <input type="password" id="credDgToken" value="" placeholder="${st.discogs_configured ? 'Já configurado (deixe em branco para manter)' : 'Cole aqui o Personal Access Token do Discogs'}" autocomplete="off" />
            </div>

            <div class="modal-field">
              <label>MusicBrainz — E-mail de contato (User-Agent)</label>
              <input type="email" id="credMbEmail" value="${esc(st.mb_email || '')}" placeholder="seu-email@exemplo.com" autocomplete="off" />
              <div class="section-sub" style="font-size:11px;">
                O MusicBrainz não exige chave de API, apenas um e-mail válido no cabeçalho <code>User-Agent</code>.
              </div>
            </div>

            <div style="display:flex; gap:10px; flex-wrap:wrap; padding-top:6px;">
              <button type="submit" class="btn btn-primary btn-sm">Salvar e gerar credentials.txt</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="connectSpotifyFromSettings()">Conectar / Autorizar Spotify (OAuth)</button>
            </div>
          </form>
        </div>

        <div class="panel-box">
          <h3>Redirect URI do Spotify</h3>
          <div class="section-sub" style="margin-bottom:8px;">
            Cadastre exatamente este endereço como <strong>Redirect URI</strong> nas configurações do seu app no Spotify Developer Dashboard:
          </div>
          <div style="display:flex; gap:8px; align-items:center;">
            <code id="redirectUriCode" style="flex:1; background:var(--bg-input); padding:8px 12px; border-radius:6px; border:1px solid var(--border); font-size:12px;">${esc(st.redirect_uri)}</code>
            <button class="btn btn-ghost btn-sm" onclick="copyRedirectUri()">Copiar</button>
          </div>
        </div>
      </div>

      <div>
        <div class="panel-box">
          <h3>Tutorial — Primeira Utilização</h3>

          <div class="credit-group">
            <div class="credit-cat">Passo 1: Spotify Web API</div>
            <ol style="margin:6px 0 0 18px; padding:0; color:var(--text-secondary); line-height:1.65; font-size:13px;">
              <li>Acesse o <a href="https://developer.spotify.com/dashboard" target="_blank" style="color:var(--accent); font-weight:600;">Spotify Developer Dashboard</a> e faça login com sua conta Premium.</li>
              <li>Clique em <strong>Create app</strong>, dê um nome (ex.: <em>BibSort</em>) e em <strong>Redirect URIs</strong> adicione <code>${esc(st.redirect_uri)}</code>.</li>
              <li>Marque a opção <strong>Web API</strong> e salve o app.</li>
              <li>Em <strong>Settings</strong>, copie o <strong>Client ID</strong> e cole no campo ao lado (o Client Secret não é necessário).</li>
              <li>Clique em <strong>Salvar e gerar credentials.txt</strong> e depois em <strong>Conectar / Autorizar Spotify (OAuth)</strong> para gerar seus tokens automaticamente.</li>
            </ol>
          </div>

          <div class="credit-group" style="margin-top:16px;">
            <div class="credit-cat">Passo 2: Discogs API</div>
            <ol style="margin:6px 0 0 18px; padding:0; color:var(--text-secondary); line-height:1.65; font-size:13px;">
              <li>Crie ou acesse sua conta gratuita no <a href="https://www.discogs.com/settings/developers" target="_blank" style="color:var(--accent); font-weight:600;">Discogs Developer Settings</a>.</li>
              <li>Clique em <strong>Generate new token</strong> (Personal Access Token).</li>
              <li>Copie o token gerado e cole no campo <strong>Discogs</strong> ao lado. Isso libera 60 requisições por minuto.</li>
            </ol>
          </div>

          <div class="credit-group" style="margin-top:16px; margin-bottom:0;">
            <div class="credit-cat">Passo 3: MusicBrainz API</div>
            <ol style="margin:6px 0 0 18px; padding:0; color:var(--text-secondary); line-height:1.65; font-size:13px;">
              <li>O MusicBrainz é aberto e não requer cadastro nem chave de API.</li>
              <li>Basta informar seu e-mail de contato no campo <strong>MusicBrainz</strong> ao lado para identificar o aplicativo conforme as diretrizes da API.</li>
              <li>Depois de salvar, clique em <strong>Testar Conexões</strong> no topo desta página e inicie a sincronização na barra lateral.</li>
            </ol>
          </div>
        </div>
      </div>
    </div>
  `;
}

async function submitCredentialsForm(ev) {
  ev.preventDefault();
  const payload = {
    spotify_client_id: document.getElementById('credSpClientId').value.trim() || null,
    discogs_token: document.getElementById('credDgToken').value.trim() || null,
    mb_email: document.getElementById('credMbEmail').value.trim(),
  };
  try {
    await api('/api/settings/credentials', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    showToast('credentials.txt salvo com sucesso!');
    await renderCurrentRoute();
  } catch (err) {
    showToast(`Erro ao salvar credenciais: ${err.message}`);
  }
}

async function connectSpotifyFromSettings() {
  const cid = document.getElementById('credSpClientId')?.value?.trim() || null;
  if (!cid && !window._spotifyConfigured) {
    showToast('Informe o Client ID do Spotify antes de conectar.');
    return;
  }
  if (cid) {
    await api('/api/settings/credentials', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        spotify_client_id: cid,
        discogs_token: document.getElementById('credDgToken')?.value?.trim() || null,
        mb_email: document.getElementById('credMbEmail')?.value?.trim() || null,
      }),
    });
  }
  await authorizeSpotifyWrite();
}

async function testAllCredentials() {
  const box = document.getElementById('credTestResults');
  box.classList.remove('hidden');
  box.innerHTML = `<div class="panel-box">Testando conexões com Spotify, Discogs e MusicBrainz...</div>`;
  try {
    const res = await api('/api/settings/test', { method: 'POST' });
    const rows = [
      ['Spotify', res.spotify],
      ['Discogs', res.discogs],
      ['MusicBrainz', res.musicbrainz],
    ];
    box.innerHTML = `
      <div class="panel-box">
        <h3>Resultado dos Testes</h3>
        <div class="credit-list">
          ${rows
            .map(
              ([name, info]) => `
            <div class="credit-item" style="cursor:default;">
              <span><strong>${name}</strong></span>
              <span class="tag-pill ${info.ok ? 'tag-genre' : 'tag-amber'}">${info.ok ? 'OK' : 'Pendente'} — ${esc(info.message)}</span>
            </div>`
            )
            .join('')}
        </div>
      </div>
    `;
  } catch (err) {
    box.innerHTML = `<div class="panel-box">Erro ao testar conexões: ${esc(err.message)}</div>`;
  }
}

function copyRedirectUri() {
  const text = document.getElementById('redirectUriCode')?.textContent || '';
  if (navigator.clipboard && text) {
    navigator.clipboard.writeText(text);
    showToast('Redirect URI copiado!');
  }
}
