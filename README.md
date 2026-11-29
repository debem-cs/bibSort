# BibSort v3 — Biblioteca Musical Inteligente

Aplicação local em Python (`aiohttp` + `SQLite`) com interface web estilo Spotify que agrega, cruza e audita sua biblioteca do **Spotify** com **MusicBrainz** e **Discogs**.

## Instalação e execução

```bash
pip install -r requirements.txt
python3 app.py
```

O servidor inicia em `http://127.0.0.1:8000` e abre automaticamente no navegador (use `python3 app.py --no-browser` para não abrir o navegador).

### Variáveis de ambiente opcionais

Para manter o banco SQLite (em modo WAL) e suas credenciais fora de pastas sincronizadas em nuvem (como Google Drive):

```bash
export BIBSORT_DATA_DIR="$HOME/.local/share/bibsort"
# Ou individualmente:
# export BIBSORT_DB_PATH="$HOME/.local/share/bibsort/bibsort.db"
# export BIBSORT_CREDENTIALS_PATH="$HOME/.local/share/bibsort/credentials.txt"
# export BIBSORT_HOST="127.0.0.1"
# export BIBSORT_PORT="8000"
python3 app.py
```

## Funcionalidades

1. **Sincronização Retomável (barra lateral esquerda):**
   - **Só Spotify:** importa rapidamente álbuns salvos, disponibilidade das faixas e artistas seguidos para o `bibsort.db`.
   - **Sincronizar:** além do Spotify, enriquece artistas e álbuns em paralelo no **MusicBrainz** (1 req/s) e no **Discogs** (~55 req/min), com progresso em tempo real via SSE.
2. **Explorar & Filtros Inteligentes:**
   - Combine **Gêneros e Estilos (Discogs)**, **Tags (MusicBrainz)**, **Época Original** (corrigindo remasters do Spotify), **País/Cidade do Artista**, **Tipo de lançamento** (`Album`, `EP`, `Single`), **exclusão de subtipos** (`Live`, `Compilation`, `Soundtrack`, `Remix`), **Tipo de Artista** e **Status Ativo/Encerrado**.
3. **Playlists, Músicas Salvas & Smart Playlist Creator:**
   - Visualize suas **Músicas Salvas (Curtidas)** junto às suas playlists, com **Raio-X Inteligente** (top estilos, décadas originais, países e selos), busca, ordenação, filtro de faixas indisponíveis e remoção direta.
   - Crie **Playlists Inteligentes** no Spotify a partir de filtros, artistas, selos, pessoas/créditos ou das suas Músicas Salvas.
4. **Higiene & Auditoria da Biblioteca:**
   - Detecta álbuns duplicados (exatos e edições/remasters), álbuns e faixas indisponíveis com busca de substitutos em 1 clique, problemas em playlists, singles/coletâneas/remasters na biblioteca, perfis duplicados e cruzamento entre artistas seguidos e salvos.
5. **Páginas Completas & Sob Demanda:**
   - **Artista, Álbum, Faixa/Obra (ISRC → Recording → Work + covers no Spotify), Selos & Gravadoras e Pessoas & Créditos.**
   - Use a busca superior para abrir qualquer artista ou álbum do Spotify sob demanda com cache local.
6. **Credenciais & OAuth PKCE:**
   - Configure `Spotify Client ID`, `Discogs Token` e e-mail de contato do `MusicBrainz` diretamente na aba **Credenciais**, com teste de conectividade e fluxo OAuth PKCE para escopos de leitura e escrita.

## Testes automatizados

```bash
python3 -m unittest discover -s tests -v
```
