# Arquitetura — BibSort v1.0

Este documento descreve a organização modular do código para facilitar manutenção, depuração e novos incrementos.

---

## 1. Mapa de Diretórios e Módulos

```text
v3/
├── app.py                     # Servidor aiohttp, middleware de erro, AppKeys tipados e rotas REST/SSE
├── config.py                  # Configuração de paths (DB/credenciais/host/porta) e parser de credentials.txt
├── db.py                      # Fachada retrocompatível que compõe e re-exporta o pacote database/
├── database/                  # Camada de dados SQLite modularizada por domínio
│   ├── __init__.py            # Compõe Database(DatabaseCore, CatalogMixin, PlaylistsMixin, InsightsMixin)
│   ├── utils.py               # normalize_text, clean_track_title, ISO de países, extract_year, classify_role
│   ├── schema.py              # DDL completo das tabelas e índices SQLite (SCHEMA_SQL)
│   ├── core.py                # Conexão WAL, session(), cache bruto, sync_state, upserts e get_stats()
│   ├── catalog.py             # Facetas, query_albums, query_artists, detalhes (artista/álbum/faixa/selo/pessoa), list_labels, list_people, search_local
│   ├── playlists.py           # Playlists, Músicas Salvas, metadados/facetas sem limite, comparador e Smart Playlist
│   └── insights.py            # Panorama (geografia/timeline), similaridade, manual match, reconciliação e grafo de conexões
├── clients/                   # Clientes HTTP assíncronos (aiohttp) para APIs externas
│   ├── spotify.py             # OAuth PKCE, biblioteca, playlists, busca (API 2026: limit<=10 sem market=from_token em /search)
│   ├── musicbrainz.py         # Rate limit 1 req/s, artistas, release-groups, releases, recordings e works
│   └── discogs.py             # Rate limit ~55 req/min, artistas, masters e releases
├── sync.py                    # Motor de sincronização (Spotify -> MB/Discogs em paralelo) e enriquecimento sob demanda de faixas
├── hygiene.py                 # Auditoria da biblioteca e ações em lote (duplicados, indisponíveis + substitutos, artistas, playlists)
├── static/                    # Frontend SPA em Vanilla JS/CSS (sem build step)
│   ├── index.html             # Shell principal (sidebar, topbar, modal e ordem de carga dos módulos)
│   ├── styles.css             # Design system escuro estilo Spotify (tokens CSS, grids, filtros, mapas e modais)
│   ├── core.js                # Estado global, utilitários, roteador hash, Sync SSE/Monitor e cards reutilizáveis
│   ├── catalog.js             # Telas Álbuns e Artistas (filtros combinados, paginação e sorteio)
│   ├── details.js             # Páginas de detalhe: Artista, Álbum, Faixa/Obra e modal Corrigir Match
│   ├── directories.js         # Telas Selos & Gravadoras (com filtros), Pessoas & Créditos e Busca Global
│   ├── playlists.js           # Lista de Playlists, detalhe de Playlist/Músicas Salvas com filtros livres, Comparador e Smart Playlist Modal
│   ├── hygiene.js             # Higiene & Auditoria (tabs, multi-seleção e busca de substitutos em álbuns/faixas)
│   ├── insights.js            # Panorama: Mapa Geográfico (continentes + zoom regional), Linha do Tempo e Grafo de Conexões
│   ├── settings.js            # Configuração de credenciais, testes de API e OAuth PKCE
│   ├── about_mode.js          # Modo Sobre (popover em 2 níveis: Resumido + Diagnóstico via Shift), Inspeção ao Vivo e Monitor Completo de Consultas
│   └── app.js                 # Bootstrap inicial da SPA (executa por último)
├── tests/
│   └── test_app.py            # Testes unitários e de integração HTTP (aiohttp TestClient + SQLite temporário)
├── bibsort.spec               # Especificação PyInstaller para executável standalone único (Windows/macOS/Linux)
├── .github/workflows/
│   └── release.yml            # CI/CD: executa pytest, gera binários para 3 plataformas e publica GitHub Release em tags v*
└── docs/
    └── ARCHITECTURE.md        # Este documento
```

---

## 2. Fluxo de Dados

1. **Ingestão (`sync.py` + `clients/spotify.py` → `database/core.py`)**
   - Importa artistas seguidos, álbuns salvos, músicas curtidas e playlists no SQLite em modo WAL.
   - Enriquecimento de **artistas** e **álbuns** roda em paralelo nas filas de `MusicBrainz` e `Discogs`.
   - Enriquecimento de **faixas** (`ISRC → Recording → Work`) é **100% sob demanda** ao abrir uma música.
2. **Consultas e Deduplicação (`database/catalog.py`, `database/playlists.py`)**
   - Junções multi-fonte (`album_labels`, `credits`, `artist_relations`) são agrupadas/deduplicadas nas queries de detalhe.
   - `external_links` retorna apenas links curados (`MusicBrainz` e `Discogs`).
   - `_attach_track_filter_meta` injeta em cada faixa de playlist/curtidas todos os metadados (`genres`, `styles`, `mb_tags`, `countries`, `areas`, `label_ids`, `artist_has_saved_album`, etc.) e devolve facetas completas sem corte de top-N.
3. **Grafo e Relacionamentos (`database/insights.py`)**
   - `reconcile_entity_links()` vincula `artist_relations → artists` e `people ↔ artists` por `mbid`, `discogs_id` e `name_norm`.
   - `_build_artist_graph()` combina 4 camadas priorizadas: `collab` (álbuns/faixas juntos) → `relation` (membro/banda) → `credit` (artista creditado / colaborador em comum) → `label` (opcional).
4. **Modo Sobre & Inspeção ao Vivo (`static/about_mode.js`, `static/index.html`)**
   - **Layout:** resumo compacto de álbuns/artistas no topo do menu lateral; Credenciais e controle de Sincronização agrupados no menu de engrenagem (canto superior direito).
   - **Popover em 2 níveis:** hover exibe resumo funcional + critério principal (`Como decide`); pressionar `Shift` fixa o popover e expande o nível **Diagnóstico** (`Fluxo & Prioridade`, `Regras/Limites`, `Por que funciona assim` e coordenada técnica `rota • módulo`).
   - **Inspeção ao Vivo (canto inferior esquerdo, visível apenas com Modo Sobre ativo):** intercepta `window.fetch` para `/api/*` e mostra consultas em andamento/concluídas, tempo decorrido, entidade relacionada (artista/álbum/faixa/selo/pessoa/playlist) e botão para o **Monitor Completo de Consultas** da sessão.

---

## 3. Guia Rápido para Novos Incrementos

- **Adicionar um novo filtro em Álbuns / Artistas / Selos:**
  1. Adicione o parâmetro em `database/catalog.py` (`query_albums`, `query_artists` ou `list_labels`).
  2. Exponha o query param correspondente no handler em `app.py`.
  3. Adicione o campo em `state.*Filters` (`static/core.js`) e o controle na view (`static/catalog.js` ou `static/directories.js`).
- **Adicionar um novo filtro em Playlists / Músicas Salvas:**
  1. Anexe o atributo por faixa em `_attach_track_filter_meta` (`database/playlists.py`).
  2. Adicione a regra em `_defaultTrackFilters`, `_applyPlFilters` e `_renderTrackCollectionView` (`static/playlists.js`).
- **Adicionar uma nova aba ou visualização:**
  1. Crie um novo arquivo `static/<feature>.js` e registre o `<script>` em `static/index.html` antes de `static/app.js`.
  2. Adicione a rota no roteador `renderCurrentRoute()` em `static/core.js` e o item de navegação em `static/index.html`.
  3. Registre a explicação funcional e a coordenada técnica (`REGISTRY` e `TECH_REF`) em `static/about_mode.js`.
- **Antes de finalizar qualquer alteração:**
  - Execute `pytest -v` para garantir zero regressões e zero warnings.

---

## 4. Registro de Bugs Encontrados & Correções (Guardrails)

Documentação das causas-raiz corrigidas para evitar regressões futuras:

1. **`CAST()` em chave primária/indexada anulando índices SQLite (`database/insights.py`, `database/catalog.py`)**
   - **Sintoma:** `GET /api/artists/{id}/similar` levava ~30s e `GET /api/people` (17.745 itens) levava 56–75s.
   - **Causa-raiz:** junções com `credits.entity_id` (`TEXT`) usavam `c.entity_id = CAST(tr.id AS TEXT)` ou `CAST(aa2.album_id AS TEXT) = c2.entity_id`, impedindo o SQLite de usar índices em `tracks.id` / `album_artists.album_id` (além de CTE `CO-ROUTINE` reexecutada por linha em `get_similar_artists`).
   - **Correção & Impacto:** invertido o cast para o lado `TEXT` (`tr.id = CAST(c.entity_id AS INTEGER)` / `al.id = CAST(c.entity_id AS INTEGER)`) em todas as queries de créditos e reescrita a etapa 5 de `get_similar_artists` em 2 passos indexados. `similar` caiu de ~30s para **7–13ms**; `list_people` caiu de 75s para **~60ms**.
   - **Regra:** nunca aplicar `CAST()` sobre a coluna inteira indexada/PK em cláusulas `JOIN` ou `WHERE`.

2. **Sequestro de navegação em enriquecimentos assíncronos (`static/details.js`)**
   - **Sintoma:** ao sair da página de um artista, álbum ou faixa enquanto um enriquecimento/discografia/covers ainda estava em andamento, a conclusão da chamada sobrescrevia `#appContent` e puxava o usuário de volta para a página antiga.
   - **Correção:** adicionado guard `_isStillOnDetailRoute(page, id)` antes de toda renderização pós-`await` em `renderArtistDetail`, `reEnrichArtist`, `loadFullDiscography`, `submitManualMatch`, `renderAlbumDetail`, `reEnrichAlbum`, `renderTrackDetail` e `fetchSpotifyCovers`.

3. **Amplificação de latência no enriquecimento sob demanda de faixas no MusicBrainz (`sync.py`, `clients/musicbrainz.py`)**
   - **Sintoma:** `POST /api/tracks/{id}/enrich` levava 10–58s em faixas sem Obra direta ou quando o MusicBrainz oscilava (`503`/timeout).
   - **Causa-raiz:** `enrich_track_deep` encadeava até ~12 chamadas sequenciais sob o lock global de `1 req/s` (`3 + 3 + 3` candidatos) herdando o timeout de lote (`25s` × 4 tentativas).
   - **Correção:** introduzido modo `interactive=True` em `MusicBrainzClient._request` (timeout `12s`, máximo 2 tentativas), cascata limitada a `2` gravações primárias + `1` fallback de título limpo + `2` obras, pulando busca duplicada de título limpo e reutilizando `work_data` já carregado.

4. **Rotulagem incompleta de `POST /api/tracks/{id}/enrich` no Monitor de Consultas (`static/about_mode.js`)**
   - **Sintoma:** aparecia como `POST tracks/<id>/enrich` com badge `Base Local`.
   - **Correção:** mapeado explicitamente em `describeApiCall` (`Enriquecer faixa (Obra MB)`) e `inferApiSources` (`['MusicBrainz', 'Discogs']`).
