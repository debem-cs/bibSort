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
│   └── app.js                 # Bootstrap inicial da SPA (executa por último)
├── tests/
│   └── test_app.py            # Testes unitários e de integração HTTP (aiohttp TestClient + SQLite temporário)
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
- **Antes de finalizar qualquer alteração:**
  - Execute `pytest -v` para garantir zero regressões e zero warnings.
