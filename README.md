# BibSort v1.0 — Biblioteca Musical Inteligente

Aplicação web local (`aiohttp` + `SQLite`) com interface estilo Spotify que integra, enriquece, explora e audita sua biblioteca do **Spotify** com metadados estruturados do **MusicBrainz** e **Discogs**.

---

## Instalação e Execução

### Opção 1 — Executável pronto (sem instalar Python)

Baixe o executável do seu sistema (**Windows**, **macOS** ou **Linux**) na aba **Releases** do GitHub e dê dois cliques:
- O BibSort abre automaticamente em `http://127.0.0.1:8000`.
- `bibsort.db` e `credentials.txt` são salvos na pasta de dados do usuário (`%APPDATA%\BibSort` no Windows, `~/Library/Application Support/BibSort` no macOS, `~/.local/share/bibsort` no Linux).
- Para encerrar o servidor local, use **Configurações (engrenagem) → Encerrar BibSort**.

Para gerar o executável localmente com PyInstaller:

```bash
pip install -r requirements.txt pyinstaller
pyinstaller --clean --noconfirm bibsort.spec
```

Para publicar automaticamente builds de Windows, macOS e Linux via GitHub Actions:

```bash
git tag v1.1.0 && git push --tags
```

### Opção 2 — Rodando a partir do código-fonte

```bash
pip install -r requirements.txt
python3 app.py
```

O servidor inicia em `http://127.0.0.1:8000` e abre automaticamente no navegador (use `python3 app.py --no-browser` para não abrir o navegador).

### Variáveis de ambiente opcionais

Para manter o banco SQLite (modo WAL) e as credenciais fora de pastas sincronizadas em nuvem (como Google Drive):

```bash
export BIBSORT_DATA_DIR="$HOME/.local/share/bibsort"
# Ou individualmente:
# export BIBSORT_DB_PATH="$HOME/.local/share/bibsort/bibsort.db"
# export BIBSORT_CREDENTIALS_PATH="$HOME/.local/share/bibsort/credentials.txt"
# export BIBSORT_HOST="127.0.0.1"
# export BIBSORT_PORT="8000"
python3 app.py
```

---

## Principais Funcionalidades (v1.0)

1. **Sincronização Retomável & Painel ao Vivo (SSE):**
   - **Spotify:** importa álbuns salvos, músicas curtidas, playlists e artistas seguidos, registrando disponibilidade (`is_playable`) no mercado do usuário.
   - **MusicBrainz (1 req/s) + Discogs (~55 req/min):** enriquecimento paralelo e retomável de álbuns e artistas, com validação de match, correção manual (`Corrigir Match`) e cache local.
2. **Álbuns & Artistas com Filtros Combinados:**
   - Combine **Gêneros e Estilos (Discogs)**, **Tags (MusicBrainz)** com lógica `OU`/`E`, **Época Original** (corrigindo datas de remasters do Spotify), **País/Cidade**, **Tipo de lançamento** (`Album`, `EP`, `Single`), **exclusão de subtipos** (`Live`, `Compilation`, `Soundtrack`, `Remix`), **Tipo de Artista**, **Status Ativo/Encerrado** e sorteio aleatório.
3. **Playlists, Músicas Salvas & Smart Playlist Creator:**
   - Filtre qualquer playlist ou **Músicas Salvas** com o mesmo nível de liberdade de Álbuns e Artistas (todos os gêneros, estilos, tags, países, cidades, selos, anos/décadas, `Algum álbum salvo` / `Nenhum álbum salvo` / `Avulsas` / `Indisponíveis`), compare playlists e crie **Playlists Inteligentes** no Spotify a partir de qualquer recorte.
4. **Selos & Gravadoras e Pessoas & Créditos:**
   - Diretório de **Selos & Gravadoras** com filtros completos (gênero, estilo, tag, país dos artistas, época, volume mínimo de álbuns e ordenação) e diretório de **Pessoas, Produtores & Estúdios** filtrado por categoria de crédito.
5. **Higiene & Auditoria da Biblioteca:**
   - Detecta álbuns duplicados, álbuns e faixas curtidas indisponíveis com **busca automática de substitutos tocáveis** e substituição em 1 clique, problemas em playlists, singles/coletâneas/remasters, perfis duplicados e cruzamento de artistas seguidos vs. salvos.
6. **Páginas de Detalhe & Resolução Sob Demanda (`Recording → Work`):**
   - Páginas completas de **Artista** (com *Parcerias & Colaborações*, membros, projetos relacionados e similares), **Álbum**, **Faixa/Obra** (consulta `ISRC → Recording → Work` no MusicBrainz **100% sob demanda** ao abrir a música, cruzando outras gravações na biblioteca e no Spotify) e **Links Externos** limpos (MusicBrainz e Discogs).
7. **Panorama & Conexões:**
   - **Mapa Geográfico** com silhuetas de continentes, foco regional (*Mundo*, *Europa*, *Américas*, *Ásia & Oceania*, *África*), separação automática de bolhas e tooltips interativos.
   - **Linha do Tempo Real** (época original vs. data no Spotify).
   - **Grafo de Conexões & Caminho entre Artistas** com reconciliação automática de entidades, parcerias diretas, membros/bandas, créditos/compositores e filtro opcional de selos.

---

## Arquitetura do Projeto

Consulte [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) para o mapa completo de módulos, banco de dados, endpoints da API e guia para adicionar novos recursos.

---

## Testes Automatizados

```bash
pytest -v
# ou
python3 -m unittest discover -s tests -v
```
