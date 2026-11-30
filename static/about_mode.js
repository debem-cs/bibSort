/* BibSort — Modo "Sobre" (Inspetor Funcional, Inspeção ao Vivo & Arquitetura)
 * Explica fontes de dados, fluxos, prioridades, fórmulas, regras e decisões
 * funcionais por trás de cada elemento da aplicação, além de exibir um painel
 * de Inspeção ao Vivo no canto inferior esquerdo.
 */

(function () {
  const STORAGE_KEY = 'bibsort_about_mode';
  const DIAG_STORAGE_KEY = 'bibsort_about_diag';
  let active = localStorage.getItem(STORAGE_KEY) === '1';
  let diagAlwaysOn = localStorage.getItem(DIAG_STORAGE_KEY) === '1';
  let pinned = false;
  let popoverEl = null;
  let archModalEl = null;
  let queriesModalEl = null;
  let highlightedEl = null;
  let lastMouse = { x: 0, y: 0 };

  // Live Inspector runtime state (batch of active/recent queries + full session log)
  let reqSeq = 0;
  let tickTimer = null;
  const liveState = {
    route: 'explore',
    param: '',
    batchStartedAt: 0,
    batchFinishedAt: 0,
    total: 0,
    done: 0,
    inFlight: 0,
    items: [],
    allItems: [],
    modalFilter: 'all',
    modalQuery: '',
  };

  // ------------------------------------------------------------------
  // Catálogo Funcional Completo (sem detalhes de código)
  // ------------------------------------------------------------------
  const REGISTRY = {
    // --- Navegação principal ---
    'nav:explore': {
      title: 'Catálogo de Álbuns',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Reúne todos os álbuns da sua biblioteca enriquecidos com ano original de lançamento, gêneros/estilos, selos, país de origem e créditos de encarte.',
      flow: 'Spotify (álbuns salvos e capa) → MusicBrainz (ano original real, tipo de lançamento e origem) → Discogs (gêneros, estilos, selos, notas e avaliação) → Base Local.',
      rules: 'Usa sempre o ano original real (MB/Discogs) quando disponível e só recorre à data do Spotify como alternativa. Ao filtrar por Tags/Gêneros, álbuns também herdam tags dos seus artistas.',
      why: 'O Spotify costuma datar remasters e reedições com o ano da reedição. Cruzar com MusicBrainz e Discogs restaura a linha do tempo real da sua coleção.',
    },
    'nav:artists': {
      title: 'Catálogo de Artistas',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Lista os artistas da sua biblioteca (seguidos ou presentes em álbuns salvos) com filtros de época de início, país/cidade, tipo (solo/grupo), status de atividade e gêneros/estilos.',
      flow: 'Spotify (seguidos + gêneros de artista) → MusicBrainz (país, cidade, período de atividade, relações) → Discogs (biografia e estilos herdados dos discos) → Base Local.',
      rules: 'Ordenado por padrão pelos artistas mais recentes (data de início decrescente). Filtros de gênero/estilo combinam tags próprias do artista com os estilos dos discos vinculados a ele.',
      why: 'Muitos artistas têm poucos gêneros diretos no perfil, mas possuem discografia rica no Discogs — herdar estilos dos álbuns evita resultados vazios.',
    },
    'nav:playlists': {
      title: 'Playlists & Músicas Curtidas',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Reúne suas playlists sincronizadas e a coleção virtual de Músicas Curtidas, permitindo filtrar faixas por metadados enriquecidos e comparar duas playlists entre si.',
      flow: 'Spotify (faixas e playlists) → enriquecimento herdado do álbum e artista na Base Local → filtros instantâneos no navegador.',
      rules: 'Todas as faixas carregam gêneros, estilos, tags, países, selos e décadas sem limite de "top N", permitindo filtrar até os subestilos mais raros.',
      why: 'O Spotify não oferece filtros avançados por década original, país ou selo dentro de playlists; pré-anexar esses metadados torna a filtragem instantânea.',
    },
    'nav:labels': {
      title: 'Selos & Gravadoras',
      sources: ['Base Local', 'MusicBrainz', 'Discogs'],
      how: 'Agrupa sua biblioteca por selos e gravadoras, mostrando quantos discos você tem de cada selo, o recorte de anos, a nota média no Discogs e os estilos predominantes.',
      flow: 'MusicBrainz + Discogs (selos vinculados a cada lançamento) → deduplicação por nome → agregação local.',
      rules: 'Quando um mesmo selo aparece em ambas as fontes com variações de escrita, os vínculos são consolidados para não inflar contagens.',
      why: 'Explorar por selo (ex.: Blue Note, 4AD, Elenco, Warp) é uma das formas mais eficazes de descobrir afinidades estéticas na própria coleção.',
    },
    'nav:people': {
      title: 'Pessoas, Produtores & Estúdios',
      sources: ['Base Local', 'Discogs', 'MusicBrainz'],
      how: 'Diretório de bastidores: produtores, engenheiros de som, arranjadores, compositores, músicos de sessão, designers de capa e estúdios creditados nos seus discos.',
      flow: 'Créditos de encarte do Discogs + relações de gravação/obra do MusicBrainz → classificação em categorias → contagem de créditos distintos.',
      rules: 'Permite filtrar por categoria (Produção, Engenharia, Composição, Músico, Arte, Estúdio), por função/instrumento livre, estilos dos álbuns, década e mínimo de créditos.',
      why: 'Revela conexões invisíveis no Spotify — como descobrir que o mesmo produtor ou estúdio moldou vários dos seus discos favoritos.',
    },
    'nav:hygiene': {
      title: 'Higiene & Auditoria da Biblioteca',
      sources: ['Base Local', 'Spotify'],
      how: 'Faz um diagnóstico automático de inconsistências na sua biblioteca do Spotify e oferece ações em lote para corrigir tudo sem precisar limpar manualmente.',
      flow: 'Varredura na Base Local (comparando álbuns salvos, artistas seguidos, playlists e disponibilidade) → ações opcionais aplicadas direto na sua conta Spotify.',
      rules: 'Detecta: artistas não seguidos com discos salvos, seguidos sem discos salvos, perfis duplicados de artista, álbuns duplicados/remasters, faixas indisponíveis e problemas em playlists.',
      why: 'Com o tempo, licenças expiram, discos são relançados como remasters e o hábito de seguir artistas desalinha com os álbuns salvos.',
    },
    'nav:insights': {
      title: 'Panorama (Geografia, Linha do Tempo & Grafo)',
      sources: ['Base Local', 'MusicBrainz', 'Discogs', 'Spotify'],
      how: 'Oferece três visões macro da sua coleção: distribuição geográfica no mapa, comparação entre década original e data no Spotify, e grafo interativo de conexões entre artistas.',
      flow: 'Agregação de país/cidade (MB), anos originais vs Spotify e rede de vínculos (colaborações, bandas, créditos e selos) sobre a Base Local.',
      rules: 'Clicar em países, cidades, décadas ou nós do grafo leva diretamente ao catálogo filtrado ou à página do artista correspondente.',
      why: 'Transforma metadados isolados em visão panorâmica dos seus hábitos musicais, vieses geográficos e constelações de artistas.',
    },
    'nav:settings': {
      title: 'Credenciais & Conexões',
      sources: ['Spotify', 'Discogs', 'MusicBrainz'],
      how: 'Configura o acesso às três APIs externas: login seguro do Spotify (OAuth), token pessoal do Discogs e identificação (User-Agent) exigida pelo MusicBrainz.',
      flow: 'Credenciais salvas apenas localmente no seu computador → usadas exclusivamente nas chamadas às APIs oficiais.',
      rules: 'Inclui botões de teste individual para validar se cada API está autenticada e respondendo antes de iniciar sincronizações.',
      why: 'Manter as chaves localmente garante privacidade total e permite usar sua própria cota de requisições sem depender de servidor intermediário.',
    },

    // --- Topbar, Sidebar & Inspetor ---
    'topbar:search': {
      title: 'Busca Global (Local + Spotify ao Vivo)',
      sources: ['Base Local', 'Spotify'],
      how: 'Pesquisa simultaneamente em toda a sua base local (artistas, álbuns, faixas, selos e pessoas) e ao vivo no catálogo do Spotify para descobrir itens fora da biblioteca.',
      flow: 'Texto digitado → normalização (ignora acentos e maiúsculas) → busca instantânea local em paralelo com busca ao vivo na API do Spotify.',
      rules: 'Resultados locais aparecem primeiro com acesso imediato; resultados do Spotify fora da biblioteca podem ser abertos e explorados sem poluir seus salvos.',
      why: 'Une a velocidade e riqueza dos metadados locais com a abrangência infinita do catálogo do Spotify num único campo.',
    },
    'topbar:stats': {
      title: 'Resumo da Biblioteca',
      sources: ['Base Local'],
      how: 'Mostra os contadores rápidos de álbuns salvos na biblioteca e artistas seguidos. Clique em qualquer número para ir direto ao catálogo correspondente.',
      flow: 'Consolidado localmente após cada sincronização com o Spotify e atualizado automaticamente via eventos em tempo real.',
    },
    'topbar:about': {
      title: 'Modo Sobre (Inspetor Funcional)',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Ativa a inspeção ao passar o mouse sobre qualquer bloco da interface, revelando de onde vêm os dados, o fluxo de enriquecimento, as regras aplicadas e o porquê de cada decisão.',
      rules: 'Atalhos: passe o mouse para inspecionar; pressione Shift para fixar o popover e ler com calma; pressione ESC para soltar ou sair do modo.',
      why: 'Facilita entender o comportamento real do BibSort sem precisar ler código.',
    },
    'topbar:config': {
      title: 'Menu de Configurações & Sincronização',
      sources: ['Spotify', 'MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Centraliza no canto superior direito o acesso às Credenciais & Conexões, controle de Sincronização (com indicador luminoso quando há sync em andamento) e encerramento seguro do servidor local.',
      why: 'Mantém a barra lateral focada em navegação e descoberta, deixando ações administrativas agrupadas num único ponto.',
    },
    'topbar:shutdown': {
      title: 'Encerrar BibSort',
      sources: ['Base Local'],
      how: 'Interrompe qualquer sincronização em andamento, fecha as conexões com segurança e desliga o servidor local do BibSort (ideal ao usar o executável standalone).',
    },
    'inspector:live': {
      title: 'Painel de Inspeção ao Vivo',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Aparece apenas com o Modo Sobre ativo e acompanha em tempo real todas as consultas disparadas pela tela: quantas estão em andamento, porcentagem concluída, tempo decorrido e filtros aplicados.',
      why: 'Permite enxergar exatamente o que a aplicação está consultando no momento e quanto tempo cada operação leva.',
    },
    'inspector:architecture': {
      title: 'Visão Geral da Arquitetura Funcional',
      sources: ['Spotify', 'MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Abre um resumo completo de como o BibSort funciona de ponta a ponta: papel das 4 fontes, fluxo de sincronização, regras de prioridade, cache e fórmulas inteligentes.',
    },
    'inspector:queries_modal': {
      title: 'Painel Completo de Consultas',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Abre uma janela ampliada com todas as consultas realizadas nesta sessão, mostrando entidade relacionada, fontes acionadas, filtros ativos, quantidade de resultados, tempo médio e destaque para consultas lentas.',
    },

    // --- Sincronização ---
    'sync:card': {
      title: 'Motor de Sincronização em Tempo Real',
      sources: ['Spotify', 'MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Orquestra a importação da sua biblioteca do Spotify e o enriquecimento em segundo plano no MusicBrainz e no Discogs, transmitindo progresso ao vivo para a interface.',
      flow: '1) Importa biblioteca do Spotify → 2) Enfileira artistas e álbuns pendentes em paralelo no MB e Discogs → 3) Guarda respostas em cache local → 4) Reconcilia vínculos entre pessoas, artistas e relações.',
      rules: 'Respeita rigorosamente os limites de cada API (MusicBrainz: 1 req/s; Discogs: ~55 req/min). Todas as respostas ficam em cache para evitar retrabalho.',
      why: 'Rodar MB e Discogs em filas paralelas e com cache reduz drasticamente o tempo de enriquecimento sem sofrer bloqueios por excesso de requisições.',
    },
    'sync:all': {
      title: 'Sincronizar Tudo',
      sources: ['Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Executa o ciclo completo: primeiro atualiza álbuns salvos, artistas seguidos, faixas curtidas e playlists do Spotify; depois enriquece no MusicBrainz e Discogs tudo o que ainda estiver pendente.',
      rules: 'Itens já enriquecidos anteriormente não são reconsultados automaticamente — apenas novidades ou pendentes entram na fila.',
    },
    'sync:enrich': {
      title: 'Enriquecer Apenas MB / Discogs',
      sources: ['MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Pula a etapa do Spotify e processa imediatamente artistas e álbuns da base local que ainda não foram enriquecidos no MusicBrainz ou no Discogs.',
      why: 'Ideal para continuar um enriquecimento pausado anteriormente ou após corrigir credenciais do Discogs/MB, sem gastar tempo reimportando o Spotify.',
    },
    'sync:sp': {
      title: 'Sincronizar Apenas Spotify',
      sources: ['Spotify', 'Base Local'],
      how: 'Atualização rápida apenas dos dados vindos do Spotify (novos álbuns salvos, artistas seguidos, gêneros do Spotify, curtidas e playlists), sem consultar MusicBrainz ou Discogs.',
      why: 'Perfeito quando você acabou de salvar discos ou mexer em playlists e quer vê-los imediatamente no BibSort.',
    },
    'sync:stop': {
      title: 'Pausar Sincronização',
      sources: ['Base Local'],
      how: 'Interrompe com segurança a fila atual após finalizar o item em andamento. Todo o progresso já salvo permanece gravado na base local.',
      why: 'Você pode pausar a qualquer momento e retomar depois usando "MB/DG" sem perder o que já foi enriquecido.',
    },
    'sync:monitor': {
      title: 'Monitor de Sincronização & Cobertura',
      sources: ['Spotify', 'MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Exibe em tempo real o andamento de cada fila (Spotify, MusicBrainz e Discogs), estimativa de tempo restante, porcentagem de cobertura da base e o log ao vivo de eventos.',
      rules: 'A cobertura mostra quantos álbuns e artistas da sua biblioteca já possuem vínculo enriquecido em cada base externa.',
    },
    'sync:logs': {
      title: 'Log em Tempo Real',
      sources: ['Spotify', 'MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Mostra cada etapa executada pelo motor de sincronização conforme acontece (matches encontrados, alertas, erros de rede ou limites atingidos).',
    },

    // --- Filtros & Ações de Catálogo ---
    'filter:panel': {
      title: 'Painel de Filtros Combinados',
      sources: ['Base Local'],
      how: 'Permite cruzar múltiplos critérios ao mesmo tempo (época, gênero, estilo, tag, país, tipo e ordenação). Cada mudança recalcula instantaneamente a listagem a partir da primeira página.',
      rules: 'Os contadores mostrados nos seletores refletem a distribuição real da sua base local.',
    },
    'filter:scope': {
      title: 'Escopo da Listagem (Minha Biblioteca vs Tudo)',
      sources: ['Base Local', 'Spotify'],
      how: 'Alterna entre mostrar apenas itens salvos/seguidos na sua biblioteca do Spotify ou incluir também itens descobertos sob demanda (como discografias completas carregadas ou artistas relacionados).',
      why: 'Permite explorar discografias inteiras e projetos paralelos sem misturá-los com sua biblioteca pessoal salva.',
    },
    'filter:search': {
      title: 'Busca Rápida na Listagem',
      sources: ['Base Local'],
      how: 'Filtra a listagem atual por correspondência parcial de texto, ignorando acentos e diferenças entre maiúsculas e minúsculas.',
    },
    'filter:years': {
      title: 'Filtro de Anos & Décadas Originais',
      sources: ['MusicBrainz', 'Discogs', 'Spotify', 'Base Local'],
      how: 'Recorta a coleção por ano inicial/final ou por botões rápidos de década.',
      rules: 'Em Álbuns e Selos, usa prioritariamente o ano original de lançamento (MB/Discogs) em vez do ano de remaster do Spotify. Em Artistas, usa o ano de início de atividade.',
    },
    'filter:primary_type': {
      title: 'Tipo Primário de Lançamento',
      sources: ['MusicBrainz', 'Spotify', 'Base Local'],
      how: 'Filtra entre Album, EP, Single e outros formatos oficiais de lançamento.',
      flow: 'Usa a classificação oficial do MusicBrainz quando disponível, com fallback para o tipo informado pelo Spotify.',
    },
    'filter:exclude_secondary': {
      title: 'Exclusão de Tipos Secundários',
      sources: ['MusicBrainz', 'Base Local'],
      how: 'Remove rapidamente da listagem discos ao vivo (Live), coletâneas (Compilation), remixes, trilhas sonoras ou demos.',
      why: 'Ajuda a isolar apenas a discografia de estúdio quando você quer navegar pelos álbuns principais.',
    },
    'filter:country': {
      title: 'Filtro Geográfico (País & Cidade/Região)',
      sources: ['MusicBrainz', 'Base Local'],
      how: 'Filtra pela origem geográfica do artista (código de país e cidade/estado de formação ou nascimento).',
      rules: 'Em Álbuns e Selos, o filtro cruza o país de origem dos artistas vinculados aos discos.',
    },
    'filter:artist_type': {
      title: 'Tipo de Artista',
      sources: ['MusicBrainz', 'Base Local'],
      how: 'Distingue artistas solo (Person), bandas/grupos (Group), orquestras, corais e projetos especiais conforme classificação do MusicBrainz.',
    },
    'filter:active_status': {
      title: 'Status de Atividade',
      sources: ['MusicBrainz', 'Base Local'],
      how: 'Separa artistas/bandas ainda em atividade daqueles encerrados (com data de término ou falecimento registrada no MusicBrainz).',
    },
    'filter:genres': {
      title: 'Gênero Amplo (Discogs)',
      sources: ['Discogs', 'Base Local'],
      how: 'Filtra pelas grandes categorias oficiais do Discogs (ex.: Rock, Electronic, Jazz, Latin, Funk / Soul, Folk).',
      rules: 'É uma taxonomia fechada e consistente — ótima para recortes amplos que depois podem ser refinados com Estilos.',
    },
    'filter:styles': {
      title: 'Estilo Específico (Discogs)',
      sources: ['Discogs', 'Base Local'],
      how: 'Filtra pelos subestilos granulares do Discogs (ex.: MPB, Samba, Bossa Nova, Post-Punk, Shoegaze, Ambient).',
      rules: 'Em Artistas, Selos e Pessoas, cruza os estilos de todos os álbuns vinculados àquela entidade.',
    },
    'filter:mb_tags': {
      title: 'Tags (MusicBrainz + Spotify)',
      sources: ['MusicBrainz', 'Spotify', 'Base Local'],
      how: 'Combina tags comunitárias do MusicBrainz com os gêneros de artista fornecidos pelo Spotify (como pagode, forró, indie brasileiro).',
      rules: 'Na tela de Álbuns, cada disco também herda as tags dos seus artistas para ampliar a descoberta.',
    },
    'filter:tag_mode': {
      title: 'Lógica de Combinação de Tags (OU / E)',
      sources: ['Base Local'],
      how: 'Controla como múltiplos gêneros, estilos ou tags selecionados são combinados entre si.',
      rules: 'Em OU (padrão): basta o item ter qualquer uma das tags marcadas. Em E: exige que o item possua todas as tags selecionadas ao mesmo tempo.',
      why: 'O modo "E" é poderoso para interseções precisas (ex.: "Jazz" + "MPB" + "1970s").',
    },
    'filter:sort': {
      title: 'Ordenação da Listagem',
      sources: ['Base Local'],
      how: 'Reordena os resultados dinamicamente (ex.: adicionados recentemente, ano original mais antigo/recente, melhor nota no Discogs, ordem alfabética ou volume de discos/créditos).',
      rules: 'Padrões pensados para cada tela: Álbuns por adição recente; Artistas por início mais recente; Selos e Pessoas por volume de discos/créditos.',
    },
    'filter:role_category': {
      title: 'Categoria de Crédito',
      sources: ['Discogs', 'MusicBrainz', 'Base Local'],
      how: 'Filtra profissionais e estúdios por grande área de atuação: Produção, Engenharia/Mixagem, Composição, Músico, Arte/Design ou Estúdio.',
      rules: 'Funções textuais variadas das fontes externas são normalizadas automaticamente em categorias consistentes.',
    },
    'filter:role_text': {
      title: 'Filtro por Função ou Instrumento',
      sources: ['Discogs', 'MusicBrainz', 'Base Local'],
      how: 'Busca por qualquer função específica de encarte (ex.: "guitar", "mastered", "arranged", "sax", "photography").',
    },
    'filter:min_count': {
      title: 'Filtro de Volume Mínimo',
      sources: ['Base Local'],
      how: 'Exibe apenas selos ou pessoas com pelo menos N álbuns ou créditos na sua biblioteca, destacando os nomes mais recorrentes da sua coleção.',
    },
    'action:random': {
      title: 'Sorteio Inteligente',
      sources: ['Base Local'],
      how: 'Escolhe aleatoriamente um álbum, artista ou selo respeitando exatamente todos os filtros ativos no momento e abre sua página.',
      why: 'Resolve a indecisão de "o que ouvir agora" mantendo o clima, década ou estilo que você filtrou.',
    },
    'action:smart_playlist': {
      title: 'Criar Playlist Inteligente no Spotify',
      sources: ['Base Local', 'Spotify'],
      how: 'Transforma os filtros ativos (ou o recorte atual de faixas) em uma playlist real criada diretamente na sua conta do Spotify.',
      rules: 'Permite escolher nome, privacidade, limite de faixas e estratégia de seleção (ex.: faixas mais representativas ou ordem atual).',
    },
    'action:reset_filters': {
      title: 'Limpar Filtros',
      sources: ['Base Local'],
      how: 'Restaura todos os filtros da tela atual para o estado inicial padrão e recarrega a listagem completa.',
    },
    'action:pagination': {
      title: 'Paginação Sob Demanda',
      sources: ['Base Local'],
      how: 'Carrega a listagem em blocos (páginas) para manter a navegação leve e instantânea mesmo em bibliotecas com milhares de discos ou créditos.',
    },

    // --- Detalhes de Artista ---
    'artist:similar': {
      title: 'Similares na sua Biblioteca (Score de Afinidade)',
      sources: ['Base Local', 'MusicBrainz', 'Discogs'],
      how: 'Calcula afinidade entre este artista e todos os outros da sua base local, explicando os motivos de cada recomendação.',
      rules: 'Fórmula de pontuação: Relação direta MB/Discogs (+8,0) • Pessoa creditada em comum (+4,0) • Estilo Discogs em comum (+3,0) • Mesmo selo (+3,0) • Tag de artista (+2,5) • Tag de álbum (+2,0) • Gênero Discogs (+1,0).',
      why: 'Diferente de algoritmos "caixa-preta", aqui você vê exatamente por que dois artistas se conectam dentro da sua própria coleção.',
    },
    'artist:collaborators': {
      title: 'Parcerias & Colaborações Diretas',
      sources: ['Base Local', 'Spotify'],
      how: 'Encontra outros artistas da sua base que dividem álbuns ou faixas diretamente com este artista, permitindo expandir e abrir os discos em comum.',
    },
    'artist:credited_on': {
      title: 'Creditado em Outros Álbuns (Local + Externo)',
      sources: ['Base Local', 'Discogs', 'MusicBrainz', 'Spotify'],
      how: 'Mostra discos de outros artistas onde esta pessoa/banda atuou nos bastidores (produção, participação, arranjo, composição).',
      flow: 'Local: cruza o artista com registros de Pessoas/Créditos na base. Externo (sob demanda): consulta participações no Discogs e valida cada álbum no Spotify antes de mostrar.',
      why: 'Descobre discos onde seu artista favorito foi produtor ou músico convidado — algo que o perfil padrão do Spotify raramente exibe.',
    },
    'artist:members': {
      title: 'Membros, Bandas & Projetos Relacionados',
      sources: ['MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Lista integrantes de bandas, grupos dos quais um artista solo participou, subgrupos, fundadores e projetos paralelos.',
      flow: 'Combina relações do MusicBrainz e do Discogs, removendo duplicatas por nome normalizado. Ao clicar num nome ainda não salvo, busca vínculo exato no Spotify ou cria página local enriquecida mesmo fora do Spotify.',
      why: 'Permite navegar pela árvore genealógica de bandas e carreiras solo sem becos sem saída.',
    },
    'artist:bio': {
      title: 'Biografia do Artista',
      sources: ['Discogs'],
      how: 'Texto biográfico obtido do perfil oficial do artista no Discogs durante o enriquecimento e salvo localmente.',
    },
    'artist:discography_btn': {
      title: 'Carregar Discografia Completa do Spotify',
      sources: ['Spotify', 'Base Local'],
      how: 'Busca todos os álbuns, singles e compilações disponíveis do artista no Spotify e os adiciona à base local fora do escopo "Minha Biblioteca".',
      why: 'Permite explorar toda a obra do artista (e enriquecer discos específicos) sem bagunçar os álbuns que você realmente salvou.',
    },
    'artist:match_btn': {
      title: 'Corrigir Vínculo Manual (MB / Discogs)',
      sources: ['MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Permite informar manualmente a URL ou ID exato do MusicBrainz e/ou do Discogs quando o pareamento automático escolheu um homônimo ou edição errada.',
      flow: 'Sobrescreve o vínculo automático → limpa o status anterior → dispara re-enriquecimento imediato usando os IDs informados.',
      why: 'Homônimos (bandas ou discos com o mesmo nome) existem em qualquer catálogo musical; o ajuste manual dá controle total sobre a precisão.',
    },
    'artist:reenrich_btn': {
      title: 'Re-enriquecer Metadados',
      sources: ['MusicBrainz', 'Discogs', 'Spotify'],
      how: 'Executa novamente o enriquecimento deste item no MusicBrainz e no Discogs em paralelo (e completa gêneros do Spotify caso estejam ausentes).',
      rules: 'Se você sair da página enquanto o enriquecimento roda, ele termina em segundo plano sem puxar você de volta para a tela anterior.',
    },
    'artist:follow_btn': {
      title: 'Seguir / Deixar de Seguir no Spotify',
      sources: ['Spotify', 'Base Local'],
      how: 'Envia a ação diretamente para a sua conta do Spotify e sincroniza imediatamente o status na base local.',
    },

    // --- Detalhes de Álbum, Faixa, Selo e Pessoa ---
    'album:metrics': {
      title: 'Métricas de Comunidade (Discogs & MusicBrainz)',
      sources: ['Discogs', 'MusicBrainz'],
      how: 'Exibe a avaliação comunitária do disco (nota média e votos no Discogs/MB) e quantos colecionadores possuem (Have) ou procuram (Want) o lançamento físico no Discogs.',
      why: 'A relação Want/Have e a nota comunitária ajudam a identificar clássicos cultuados e raridades dentro da sua biblioteca.',
    },
    'album:credits': {
      title: 'Créditos de Encarte & Bastidores',
      sources: ['Discogs', 'MusicBrainz', 'Base Local'],
      how: 'Lista todos os profissionais e estúdios creditados no disco, agrupados por área (Produção, Engenharia, Composição, Músicos, Arte, Estúdio). Clique em qualquer nome para ver todos os discos dessa pessoa.',
    },
    'album:notes': {
      title: 'Notas de Encarte / Edição',
      sources: ['Discogs'],
      how: 'Observações editoriais e notas técnicas de gravação/prensagem extraídas da ficha do lançamento no Discogs.',
    },
    'album:tracks': {
      title: 'Lista de Faixas & Acesso à Obra',
      sources: ['Spotify', 'MusicBrainz', 'Base Local'],
      how: 'Mostra as faixas do disco com duração e indicação de disponibilidade. Clicar em qualquer música abre a tela de Faixa/Obra e dispara enriquecimento sob demanda no MusicBrainz.',
      why: 'Faixas só são consultadas no MusicBrainz quando você as abre, evitando milhares de requisições desnecessárias durante a sincronização geral.',
    },
    'album:links': {
      title: 'Links Externos Curados',
      sources: ['MusicBrainz', 'Discogs'],
      how: 'Atalhos diretos para a ficha exata vinculada no MusicBrainz e no Discogs, facilitando conferência de dados ou exploração aprofundada.',
    },
    'track:work': {
      title: 'Composição / Obra (MusicBrainz Work)',
      sources: ['MusicBrainz', 'Base Local'],
      how: 'Conecta esta gravação específica à composição abstrata (a "Obra") no MusicBrainz, revelando compositores, letristas, idioma e outras gravações da mesma canção.',
      flow: 'Código ISRC da faixa (ou busca por título + artista) → até 2 gravações candidatas no MB → fallback de título limpo (1 extra) → fallback direto de Obra (até 2 candidatos) → autores e versões.',
      rules: 'Executa em modo interativo (timeout de 12s, até 2 tentativas, respeitando 1 req/s do MB) e salva o resultado localmente. Se você sair da tela antes de terminar, não puxa você de volta.',
      why: 'Limitar a cascata de candidatos evita esperas longas quando o MusicBrainz oscila, mantendo a precisão para desvendar compositores e covers.',
    },
    'track:library_covers': {
      title: 'Covers & Versões na Biblioteca Local',
      sources: ['Base Local', 'MusicBrainz'],
      how: 'Procura outras gravações da mesma música já presentes na sua biblioteca local.',
      rules: 'Usa duas camadas: primeiro encontra faixas ligadas à mesma Obra no MusicBrainz (selo "Obra MB"); depois complementa com faixas de outros artistas cujo título limpo — sem "Remaster", "Ao Vivo" ou "feat." — coincide (selo "Mesmo título").',
    },
    'track:spotify_covers': {
      title: 'Covers Encontrados no Spotify',
      sources: ['MusicBrainz', 'Spotify', 'Base Local'],
      how: 'Busca sob demanda outras versões desta música no catálogo global do Spotify e guarda o resultado em cache local.',
      flow: '1) Busca no Spotify gravações ligadas à mesma Obra MB (via ISRC ou artista+título) → 2) Complementa com busca por título limpo deduplicada por artista principal → 3) Salva em cache.',
    },
    'track:credits': {
      title: 'Créditos Específicos da Gravação',
      sources: ['MusicBrainz', 'Discogs', 'Base Local'],
      how: 'Mostra músicos, produtores e engenheiros creditados especificamente nesta faixa (além dos créditos gerais do álbum).',
    },
    'track:other_albums': {
      title: 'Mesma Gravação em Outros Álbuns',
      sources: ['Base Local', 'Spotify'],
      how: 'Detecta outros discos ou coletâneas na sua biblioteca que contêm esta mesma faixa (por ISRC ou correspondência normalizada).',
    },
    'track:versions_playlist': {
      title: 'Criar Playlist de Versões',
      sources: ['Base Local', 'Spotify'],
      how: 'Reúne a faixa original e todas as versões/covers encontrados (locais e no Spotify) em uma nova playlist na sua conta.',
    },
    'label:detail': {
      title: 'Página do Selo / Gravadora',
      sources: ['Base Local', 'Discogs', 'MusicBrainz'],
      how: 'Consolida todos os discos da sua biblioteca lançados por este selo, os artistas ligados a ele, o recorte histórico de anos e os estilos predominantes.',
    },
    'person:detail': {
      title: 'Página de Pessoa / Produtor / Estúdio',
      sources: ['Base Local', 'Discogs', 'MusicBrainz'],
      how: 'Mostra a discografia de bastidores desta pessoa ou estúdio na sua coleção, separada por função/categoria, e se também existe um perfil de artista vinculado.',
    },

    // --- Playlists ---
    'playlist:saved': {
      title: 'Músicas Curtidas (Playlist Virtual)',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Trata todas as suas músicas curtidas no Spotify como uma playlist completa com os mesmos filtros avançados (gênero, estilo, país, década, selo, artista com/sem álbum salvo).',
    },
    'playlist:compare': {
      title: 'Comparador de Playlists',
      sources: ['Base Local', 'Spotify'],
      how: 'Compara quaisquer duas playlists (incluindo Músicas Curtidas) e separa automaticamente as faixas em comum (interseção) e as exclusivas de cada lado (diferença).',
      rules: 'Permite salvar qualquer um dos três grupos (Em comum, Só na A, Só na B) como uma nova playlist no Spotify.',
    },
    'playlist:filters': {
      title: 'Filtragem Instantânea de Faixas',
      sources: ['Base Local', 'Discogs', 'MusicBrainz', 'Spotify'],
      how: 'Filtra as faixas da playlist aberta no próprio navegador usando metadados enriquecidos (estilos, gêneros, tags, país, cidade, década original, selo e status do artista).',
      rules: 'Não corta as opções de filtro por "top N": todos os estilos e selos presentes na playlist aparecem disponíveis.',
    },
    'playlist:subplaylist': {
      title: 'Salvar Recorte ou Ordem no Spotify',
      sources: ['Base Local', 'Spotify'],
      how: 'Cria uma nova playlist no Spotify contendo exatamente as faixas filtradas (ou reordenadas) que você está vendo agora.',
    },
    'playlist:smart_modal': {
      title: 'Construtor de Playlist Inteligente',
      sources: ['Base Local', 'Spotify'],
      how: 'Permite revisar e criar uma playlist diretamente na sua conta Spotify a partir de filtros do catálogo, recortes de playlists ou versões de uma faixa.',
    },

    // --- Higiene & Auditoria ---
    'hygiene:not_followed': {
      title: 'Artistas Não Seguidos (com Álbuns Salvos)',
      sources: ['Base Local', 'Spotify'],
      how: 'Lista artistas dos quais você salvou discos na biblioteca, mas esqueceu de seguir no Spotify — permitindo seguir vários de uma vez.',
    },
    'hygiene:followed_no_saved': {
      title: 'Artistas Seguidos sem Álbuns Salvos',
      sources: ['Base Local', 'Spotify'],
      how: 'Identifica artistas que você segue no Spotify, mas dos quais não tem nenhum álbum salvo na biblioteca, ajudando a decidir entre salvar discos ou deixar de seguir.',
    },
    'hygiene:duplicates': {
      title: 'Álbuns Duplicados & Remasters',
      sources: ['Base Local', 'Spotify'],
      how: 'Agrupa discos do mesmo artista cujo título limpo coincide (removendo sufixos como "Remastered", "Deluxe", "Expanded", "Anniversary Edition") para identificar duplicatas na biblioteca.',
      rules: 'Permite comparar número de faixas e ano, e remover em lote as edições excedentes direto do Spotify.',
    },
    'hygiene:dup_artists': {
      title: 'Perfis Duplicados de Artista no Spotify',
      sources: ['Base Local', 'Spotify'],
      how: 'Detecta casos raros onde o mesmo nome de artista aparece com mais de um perfil diferente no Spotify (homônimos ou páginas duplicadas da própria plataforma).',
    },
    'hygiene:unavailable': {
      title: 'Faixas & Álbuns Indisponíveis (+ Substitutos)',
      sources: ['Base Local', 'Spotify'],
      how: 'Encontra discos com faixas bloqueadas/removidas e músicas curtidas indisponíveis para reprodução no seu mercado.',
      flow: 'Para cada item indisponível, pode buscar automaticamente versões substitutas disponíveis no Spotify (por artista + título) para troca rápida.',
    },
    'hygiene:playlist_issues': {
      title: 'Auditoria de Playlists',
      sources: ['Base Local', 'Spotify'],
      how: 'Analisa suas playlists próprias em busca de faixas duplicadas na mesma playlist e músicas indisponíveis, respeitando faixas com múltiplos artistas sem gerar falsos positivos.',
    },
    'hygiene:batch_actions': {
      title: 'Ações em Lote no Spotify',
      sources: ['Spotify', 'Base Local'],
      how: 'Aplica a seleção marcada diretamente na sua conta Spotify (seguir, deixar de seguir, remover álbuns/faixas) e atualiza a base local em seguida.',
    },

    // --- Panorama (Insights) ---
    'insights:geo': {
      title: 'Mapa Geográfico da Biblioteca',
      sources: ['Base Local', 'MusicBrainz'],
      how: 'Projeta no mapa-múndi (com zoom por continente) a distribuição dos seus artistas e álbuns por país e cidade de origem obtidos no MusicBrainz.',
      rules: 'Clicar em qualquer país ou cidade abre imediatamente o catálogo filtrado por aquela região.',
    },
    'insights:timeline': {
      title: 'Linha do Tempo Real vs. Spotify',
      sources: ['Base Local', 'MusicBrainz', 'Discogs', 'Spotify'],
      how: 'Compara a distribuição dos seus discos por década usando o ano original real (barra verde) contra o ano cadastrado no Spotify (barra azul).',
      rules: 'Destaca o total de discos com "desvio de remaster" (diferença de 2 anos ou mais entre o lançamento original e a data do Spotify).',
      why: 'Mostra visualmente quanto a datação de reedições distorce a percepção das décadas que você realmente ouve.',
    },
    'insights:graph': {
      title: 'Grafo de Conexões Musicais (4 Camadas)',
      sources: ['Base Local', 'MusicBrainz', 'Discogs', 'Spotify'],
      how: 'Desenha uma rede interativa conectando os artistas da sua biblioteca por vínculos reais de colaboração e afinidade.',
      rules: 'Combina 4 camadas priorizadas: 1) Colaborações diretas em álbuns/faixas → 2) Relações de banda/membro (MB/Discogs) → 3) Créditos e produtores em comum → 4) Mesmo selo (opcional).',
      why: 'Revela cenas musicais, coletivos e pontes inesperadas entre diferentes partes da sua biblioteca.',
    },
    'insights:top_lists': {
      title: 'Rankings da Coleção',
      sources: ['Base Local', 'Discogs', 'MusicBrainz'],
      how: 'Resume os estilos, selos e produtores/pessoas mais presentes nos discos salvos da sua biblioteca.',
    },

    // --- Credenciais & Busca ---
    'settings:credentials': {
      title: 'Credenciais Locais',
      sources: ['Spotify', 'Discogs', 'MusicBrainz'],
      how: 'Guarda suas chaves de acesso apenas no arquivo local de configuração na sua máquina, nunca enviando dados para terceiros além das próprias APIs oficiais.',
    },
    'settings:oauth': {
      title: 'Autenticação OAuth PKCE (Spotify)',
      sources: ['Spotify'],
      how: 'Realiza login seguro diretamente com o Spotify usando fluxo PKCE (com renovação automática de token), concedendo permissão para ler sua biblioteca e aplicar ações solicitadas por você.',
    },
    'settings:tests': {
      title: 'Teste de Conectividade das APIs',
      sources: ['Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Faz uma chamada leve de diagnóstico para cada serviço externo e confirma se as credenciais e o acesso de rede estão funcionando.',
    },
    'search:global': {
      title: 'Resultados da Busca Global',
      sources: ['Base Local', 'Spotify'],
      how: 'Exibe resultados separados por categoria: primeiro tudo o que já está na sua Base Local (artistas, álbuns, faixas, selos, pessoas) e, em seguida, descobertas ao vivo do Spotify.',
    },

    // --- Cards genéricos ---
    'card:media': {
      title: 'Card de Álbum / Artista',
      sources: ['Base Local', 'Spotify', 'MusicBrainz', 'Discogs'],
      how: 'Resumo visual consolidado: exibe o ano original real (com indicação de remaster no hover), ponto verde quando está salvo/seguido no Spotify e os principais estilos/tags. Clique para abrir os detalhes completos.',
    },
    'card:list': {
      title: 'Card de Diretório (Selo / Pessoa)',
      sources: ['Base Local', 'Discogs', 'MusicBrainz'],
      how: 'Mostra o volume de álbuns ou créditos vinculados a este selo/pessoa na sua biblioteca, o intervalo de anos e os estilos/categorias predominantes.',
    },
  };

  // ------------------------------------------------------------------
  // Semantic matcher (data-about sempre vence; fallbacks cobrem tudo)
  // ------------------------------------------------------------------
  function resolveAboutKey(target) {
    if (!target || !(target instanceof Element)) return null;
    if (target.closest('#aboutModePopover') || target.closest('#archModalBackdrop') || target.closest('#liveQueriesModalBackdrop')) return null;

    // 1. Explicit data-about attribute always wins
    const explicit = target.closest('[data-about]');
    if (explicit) {
      const k = explicit.getAttribute('data-about');
      if (REGISTRY[k]) return { key: k, el: explicit };
    }

    // 2. Topbar & sidebar controls
    const aboutBtn = target.closest('#btnAboutMode');
    if (aboutBtn) return { key: 'topbar:about', el: aboutBtn };

    const configBtn = target.closest('#btnConfigMenu');
    if (configBtn) return { key: 'topbar:config', el: configBtn };

    const searchBar = target.closest('.search-bar');
    if (searchBar) return { key: 'topbar:search', el: searchBar };

    const statsCard = target.closest('#sidebarStatsCard, #topStatsPill');
    if (statsCard) return { key: 'topbar:stats', el: statsCard };

    const liveCard = target.closest('#liveInspectorCard');
    if (liveCard) return { key: 'inspector:live', el: liveCard };

    const navItem = target.closest('.nav-item[data-route], .config-menu-item[data-route]');
    if (navItem) {
      const k = `nav:${navItem.getAttribute('data-route')}`;
      if (REGISTRY[k]) return { key: k, el: navItem };
    }

    if (target.closest('#btnSyncAll')) return { key: 'sync:all', el: target.closest('#btnSyncAll') };
    if (target.closest('#btnSyncEnrich')) return { key: 'sync:enrich', el: target.closest('#btnSyncEnrich') };
    if (target.closest('#btnSyncSp')) return { key: 'sync:sp', el: target.closest('#btnSyncSp') };
    if (target.closest('#btnSyncStop')) return { key: 'sync:stop', el: target.closest('#btnSyncStop') };
    const syncCard = target.closest('#syncCard');
    if (syncCard) return { key: 'sync:card', el: syncCard };

    // 3. Specific detail boxes & buttons
    if (target.closest('#similarArtistsBox')) return { key: 'artist:similar', el: target.closest('#similarArtistsBox') };
    if (target.closest('#creditedOnBox')) return { key: 'artist:credited_on', el: target.closest('#creditedOnBox') };
    if (target.closest('#playlistModalBody')) return { key: 'playlist:smart_modal', el: target.closest('#playlistModalBody') };
    if (target.closest('.sync-log-box')) return { key: 'sync:logs', el: target.closest('.sync-log-box') };

    const btn = target.closest('button');
    if (btn) {
      const oc = btn.getAttribute('onclick') || '';
      if (oc.includes('openArchitectureModal')) return { key: 'inspector:architecture', el: btn };
      if (oc.includes('loadFullDiscography')) return { key: 'artist:discography_btn', el: btn };
      if (oc.includes('openManualMatchModal')) return { key: 'artist:match_btn', el: btn };
      if (oc.includes('reEnrichArtist') || oc.includes('reEnrichAlbum')) return { key: 'artist:reenrich_btn', el: btn };
      if (oc.includes('toggleFollowArtist')) return { key: 'artist:follow_btn', el: btn };
      if (oc.includes('fetchSpotifyCovers')) return { key: 'track:spotify_covers', el: btn };
      if (oc.includes('spinRandom')) return { key: 'action:random', el: btn };
      if (oc.includes('openSmartPlaylistModal')) return { key: 'action:smart_playlist', el: btn };
      if (oc.includes('reset') && oc.includes('Filters')) return { key: 'action:reset_filters', el: btn };
      if (oc.includes('pageAlbums') || oc.includes('pageArtists') || oc.includes('pageLabels') || oc.includes('pagePeople')) {
        return { key: 'action:pagination', el: btn };
      }
      if (oc.includes("switchInsightsTab('geo')")) return { key: 'insights:geo', el: btn };
      if (oc.includes("switchInsightsTab('timeline')")) return { key: 'insights:timeline', el: btn };
      if (oc.includes("switchInsightsTab('graph')")) return { key: 'insights:graph', el: btn };
      if (oc.includes("switchHygieneTab('not_followed')")) return { key: 'hygiene:not_followed', el: btn };
      if (oc.includes("switchHygieneTab('followed_no_saved')")) return { key: 'hygiene:followed_no_saved', el: btn };
      if (oc.includes("switchHygieneTab('duplicates')")) return { key: 'hygiene:duplicates', el: btn };
      if (oc.includes("switchHygieneTab('dup_artists')")) return { key: 'hygiene:dup_artists', el: btn };
      if (oc.includes("switchHygieneTab('unavailable')")) return { key: 'hygiene:unavailable', el: btn };
      if (oc.includes("switchHygieneTab('playlist_issues')")) return { key: 'hygiene:playlist_issues', el: btn };
      if (oc.includes('hygieneBulk') || oc.includes('applyHygiene')) return { key: 'hygiene:batch_actions', el: btn };
      if (oc.includes('testConnections') || oc.includes('testApi')) return { key: 'settings:tests', el: btn };
      if (oc.includes('startSpotifyAuth') || oc.includes('connectSpotify')) return { key: 'settings:oauth', el: btn };
    }

    // 4. Filter chips (decades, primary types, exclude secondary)
    const chip = target.closest('.chip');
    if (chip) {
      const oc = chip.getAttribute('onclick') || '';
      if (oc.includes('setDecade') || oc.includes('Decade')) return { key: 'filter:years', el: chip };
      if (oc.includes('primary_types')) return { key: 'filter:primary_type', el: chip };
      if (oc.includes('exclude_secondary')) return { key: 'filter:exclude_secondary', el: chip };
    }

    // 5. Filter groups inside .filter-panel
    const fg = target.closest('.filter-group');
    if (fg) {
      const lbl = (fg.querySelector('label')?.textContent || '').toLowerCase();
      if (lbl.includes('escopo')) return { key: 'filter:scope', el: fg };
      if (lbl.includes('buscar') || lbl.includes('nome') || lbl.includes('título')) return { key: 'filter:search', el: fg };
      if (lbl.includes('ano') || lbl.includes('década') || lbl.includes('início') || lbl.includes('de') || lbl.includes('até')) return { key: 'filter:years', el: fg };
      if (lbl.includes('país') || lbl.includes('cidade') || lbl.includes('região')) return { key: 'filter:country', el: fg };
      if (lbl.includes('tipo')) return { key: 'filter:artist_type', el: fg };
      if (lbl.includes('status') || lbl.includes('atividade')) return { key: 'filter:active_status', el: fg };
      if (lbl.includes('lógica') || lbl.includes('combinação')) return { key: 'filter:tag_mode', el: fg };
      if (lbl.includes('gênero')) return { key: 'filter:genres', el: fg };
      if (lbl.includes('estilo')) return { key: 'filter:styles', el: fg };
      if (lbl.includes('tag')) return { key: 'filter:mb_tags', el: fg };
      if (lbl.includes('ordenar')) return { key: 'filter:sort', el: fg };
      if (lbl.includes('categoria')) return { key: 'filter:role_category', el: fg };
      if (lbl.includes('função') || lbl.includes('instrumento')) return { key: 'filter:role_text', el: fg };
      if (lbl.includes('mín')) return { key: 'filter:min_count', el: fg };
      return { key: 'filter:panel', el: fg };
    }

    const filterPanel = target.closest('.filter-panel');
    if (filterPanel) {
      const route = liveState.route;
      if (route === 'playlist' || route === 'saved-tracks') return { key: 'playlist:filters', el: filterPanel };
      return { key: 'filter:panel', el: filterPanel };
    }

    // 6. Track table & detail panels by heading text
    const trackTable = target.closest('.track-table');
    if (trackTable && liveState.route === 'album') {
      return { key: 'album:tracks', el: trackTable };
    }

    const panelBox = target.closest('.panel-box');
    if (panelBox) {
      const h3 = (panelBox.querySelector('h3')?.textContent || '').toLowerCase();
      if (h3.includes('parcerias')) return { key: 'artist:collaborators', el: panelBox };
      if (h3.includes('membros') || h3.includes('bandas / projetos')) return { key: 'artist:members', el: panelBox };
      if (h3.includes('biografia')) return { key: 'artist:bio', el: panelBox };
      if (h3.includes('notas de encarte')) return { key: 'album:notes', el: panelBox };
      if (h3.includes('links externos')) return { key: 'album:links', el: panelBox };
      if (h3.includes('composição / obra')) return { key: 'track:work', el: panelBox };
      if (h3.includes('covers na sua biblioteca') || h3.includes('outras gravações')) return { key: 'track:library_covers', el: panelBox };
      if (h3.includes('covers encontrados no spotify')) return { key: 'track:spotify_covers', el: panelBox };
      if (h3.includes('créditos da faixa')) return { key: 'track:credits', el: panelBox };
      if (h3.includes('mesma gravação')) return { key: 'track:other_albums', el: panelBox };
      if (h3.includes('créditos')) return { key: 'album:credits', el: panelBox };
      if (h3.includes('comparar playlists')) return { key: 'playlist:compare', el: panelBox };
      if (h3.includes('mapa') || h3.includes('países') || h3.includes('cidades')) return { key: 'insights:geo', el: panelBox };
      if (h3.includes('linha do tempo') || h3.includes('remaster')) return { key: 'insights:timeline', el: panelBox };
      if (h3.includes('grafo') || h3.includes('conexões')) return { key: 'insights:graph', el: panelBox };
      if (h3.includes('top estilos') || h3.includes('top selos')) return { key: 'insights:top_lists', el: panelBox };
      if (h3.includes('cobertura atual')) return { key: 'sync:monitor', el: panelBox };
      if (h3.includes('log em tempo real')) return { key: 'sync:logs', el: panelBox };
      if (h3.includes('credenciais')) return { key: 'settings:credentials', el: panelBox };
      if (h3.includes('redirect uri') || h3.includes('tutorial')) return { key: 'settings:oauth', el: panelBox };
      if (h3.includes('resultado dos testes')) return { key: 'settings:tests', el: panelBox };
    }

    // 7. Metric cards & catalog cards
    const metricCard = target.closest('.metric-card, .metric-box');
    if (metricCard) {
      if (liveState.route === 'sync') return { key: 'sync:monitor', el: metricCard };
      return { key: 'album:metrics', el: metricCard };
    }

    const mediaCard = target.closest('.media-card');
    if (mediaCard) return { key: 'card:media', el: mediaCard };

    const listCard = target.closest('.list-card');
    if (listCard) return { key: 'card:list', el: listCard };

    return null;
  }

  // ------------------------------------------------------------------
  // Popover rendering & positioning (com fixação via Shift)
  // ------------------------------------------------------------------
  function ensurePopover() {
    if (popoverEl) return popoverEl;
    popoverEl = document.createElement('div');
    popoverEl.id = 'aboutModePopover';
    popoverEl.className = 'about-popover hidden';
    document.body.appendChild(popoverEl);
    return popoverEl;
  }

  function sourceBadgeClass(src) {
    if (src === 'Spotify') return 'about-src-sp';
    if (src === 'MusicBrainz') return 'about-src-mb';
    if (src === 'Discogs') return 'about-src-dg';
    return 'about-src-db';
  }

  function positionPopover(x, y) {
    if (!popoverEl || popoverEl.classList.contains('hidden')) return;
    const pad = 14;
    const rect = popoverEl.getBoundingClientRect();
    let left = x + 16;
    let top = y + 16;
    if (left + rect.width > window.innerWidth - pad) {
      left = Math.max(pad, x - rect.width - 16);
    }
    if (top + rect.height > window.innerHeight - pad) {
      top = Math.max(pad, window.innerHeight - rect.height - pad);
    }
    if (top < pad) top = pad;
    popoverEl.style.left = `${left}px`;
    popoverEl.style.top = `${top}px`;
  }

  function clearHighlight() {
    pinned = false;
    if (highlightedEl) {
      highlightedEl.classList.remove('about-inspect-target');
      highlightedEl = null;
    }
    if (popoverEl) {
      popoverEl.classList.add('hidden');
      popoverEl.classList.remove('pinned');
    }
  }

  // Referência técnica enxuta (rota • módulo) exibida apenas na camada Diagnóstico
  const TECH_REF = {
    'nav:explore': 'GET /api/albums + /api/facets • database/catalog.py · static/catalog.js',
    'nav:artists': 'GET /api/artists + /api/facets • database/catalog.py · static/catalog.js',
    'nav:playlists': 'GET /api/playlists/* • database/playlists.py · static/playlists.js',
    'nav:labels': 'GET /api/labels • database/catalog.py · static/directories.js',
    'nav:people': 'GET /api/people • database/catalog.py · static/directories.js',
    'nav:hygiene': 'GET /api/hygiene/* • hygiene.py · static/hygiene.js',
    'nav:insights': 'GET /api/insights + /graph • database/insights.py · static/insights.js',
    'nav:settings': 'GET/POST /api/settings/* • app.py · config.py · static/settings.js',
    'topbar:search': 'GET /api/search?q= • database/catalog.py · clients/spotify.py',
    'topbar:stats': 'GET /api/stats • database/core.py · static/core.js',
    'topbar:about': 'Client-side Inspector • static/about_mode.js',
    'topbar:config': 'Menu Configurações • static/index.html · static/core.js',
    'topbar:shutdown': 'POST /api/system/shutdown • app.py · static/core.js',
    'inspector:live': 'Fetch Interceptor • static/about_mode.js',
    'inspector:architecture': 'Modal Arquitetura • static/about_mode.js',
    'inspector:queries_modal': 'Monitor de Consultas • static/about_mode.js',
    'sync:card': 'POST /api/sync/start + SSE /api/sync/events • sync.py · static/core.js',
    'sync:all': 'POST /api/sync/start {spotify_only:false, enrich_only:false} • sync.py',
    'sync:enrich': 'POST /api/sync/start {enrich_only:true} • sync.py',
    'sync:sp': 'POST /api/sync/start {spotify_only:true} • sync.py · clients/spotify.py',
    'sync:stop': 'POST /api/sync/stop • sync.py',
    'sync:monitor': 'SSE /api/sync/events + GET /api/stats • sync.py · static/core.js',
    'sync:logs': 'SSE /api/sync/events (logs[]) • sync.py · static/core.js',
    'filter:panel': 'Query params dinâmicos • database/catalog.py · static/catalog.js',
    'filter:scope': 'param scope=library|followed|all • database/catalog.py',
    'filter:search': 'param q= (normalize_text) • database/utils.py · database/catalog.py',
    'filter:years': 'params year_min & year_max (original_year / begin_date) • database/catalog.py',
    'filter:primary_type': 'param primary_types • database/catalog.py',
    'filter:exclude_secondary': 'param exclude_secondary • database/catalog.py',
    'filter:country': 'params countries & area • database/catalog.py',
    'filter:artist_type': 'param artist_type • database/catalog.py',
    'filter:active_status': 'param active_status • database/catalog.py',
    'filter:genres': "param genres (tags_genres source='discogs_genre') • database/catalog.py",
    'filter:styles': "param styles (tags_genres source='discogs_style') • database/catalog.py",
    'filter:mb_tags': "param mb_tags (mb_genre, mb_tag, spotify_genre) • database/catalog.py",
    'filter:tag_mode': 'param tag_mode=OR|AND • database/catalog.py',
    'filter:sort': 'param sort (sort_map) • database/catalog.py',
    'filter:role_category': 'param role_category (classify_role) • database/utils.py · catalog.py',
    'filter:role_text': 'param role (LOWER(credits.role)) • database/catalog.py',
    'filter:min_count': 'params min_albums / min_credits • database/catalog.py',
    'action:random': 'Seleção aleatória sobre query ativa • static/catalog.js · directories.js',
    'action:smart_playlist': 'POST /api/playlists/smart • database/playlists.py · clients/spotify.py',
    'action:reset_filters': 'Reset de state.*Filters • static/core.js · catalog.js',
    'action:pagination': 'params limit & offset • database/catalog.py',
    'artist:similar': 'GET /api/artists/{id}/similar • database/insights.py (5 etapas indexadas)',
    'artist:collaborators': 'GET /api/artists/{id} → collaborators • database/catalog.py',
    'artist:credited_on': 'GET /api/artists/{id} + POST /external-credits • database/catalog.py · clients/discogs.py',
    'artist:members': 'artist_relations + POST /api/artists/open-related • database/catalog.py · insights.py',
    'artist:bio': 'artists.bio (Discogs profile) • sync.py · clients/discogs.py',
    'artist:discography_btn': 'POST /api/artists/{id}/discography • sync.py · clients/spotify.py',
    'artist:match_btn': 'POST /api/{artists|albums}/{id}/match • database/insights.py · sync.py',
    'artist:reenrich_btn': 'POST /api/{artists|albums}/{id}/enrich • sync.py · clients/musicbrainz.py · discogs.py',
    'artist:follow_btn': 'POST /api/hygiene/actions/follow|unfollow • hygiene.py · clients/spotify.py',
    'album:metrics': 'albums.discogs_rating/have/want & mb_rating • sync.py · database/catalog.py',
    'album:credits': 'credits JOIN people (entity_type=album) • database/catalog.py',
    'album:notes': 'albums.notes (Discogs release notes) • sync.py · clients/discogs.py',
    'album:tracks': 'GET /api/albums/{id} → tracks • database/catalog.py · static/details.js',
    'album:links': 'external_links (MB & Discogs) • database/catalog.py',
    'track:work': 'GET /api/tracks/{id} (ISRC → Recording → Work) • sync.py · clients/musicbrainz.py',
    'track:library_covers': 'GET /api/tracks/{id} → library_covers • database/catalog.py',
    'track:spotify_covers': 'POST /api/tracks/{id}/covers (work_covers_cache) • sync.py · clients/spotify.py',
    'track:credits': 'credits (entity_type=track) • database/catalog.py',
    'track:other_albums': 'GET /api/tracks/{id} → other_albums • database/catalog.py',
    'track:versions_playlist': 'POST /api/playlists/smart (explicit_tracks) • static/playlists.js',
    'label:detail': 'GET /api/labels/{id} • database/catalog.py · static/directories.js',
    'person:detail': 'GET /api/people/{id} • database/catalog.py · static/directories.js',
    'playlist:saved': 'GET /api/playlists/saved (tracks.saved_track=1) • database/playlists.py',
    'playlist:compare': 'GET /api/playlists/compare • database/playlists.py · static/playlists.js',
    'playlist:filters': 'Client-side filter (_attach_track_filter_meta) • database/playlists.py · static/playlists.js',
    'playlist:subplaylist': 'POST /api/playlists/smart (explicit_tracks) • database/playlists.py',
    'playlist:smart_modal': 'POST /api/playlists/smart • database/playlists.py · clients/spotify.py',
    'hygiene:not_followed': 'GET /api/hygiene/not-followed • hygiene.py',
    'hygiene:followed_no_saved': 'GET /api/hygiene/followed-no-saved • hygiene.py',
    'hygiene:duplicates': 'GET /api/hygiene/duplicates (clean_album_title) • hygiene.py · database/utils.py',
    'hygiene:dup_artists': 'GET /api/hygiene/duplicate-artists • hygiene.py',
    'hygiene:unavailable': 'GET /api/hygiene/unavailable + /substitutes • hygiene.py · clients/spotify.py',
    'hygiene:playlist_issues': 'GET /api/hygiene/playlist-issues • hygiene.py',
    'hygiene:batch_actions': 'POST /api/hygiene/actions/* • hygiene.py · clients/spotify.py',
    'insights:geo': 'GET /api/insights → countries & cities • database/insights.py · static/insights.js',
    'insights:timeline': 'GET /api/insights → timeline & remaster_shift_count • database/insights.py',
    'insights:graph': 'GET /api/insights/graph (_build_artist_graph) • database/insights.py',
    'insights:top_lists': 'GET /api/insights → top_styles/labels/people • database/insights.py',
    'settings:credentials': 'GET/POST /api/settings/credentials (credentials.txt) • config.py · app.py',
    'settings:oauth': '/api/auth/spotify/login + /callback (PKCE) • clients/spotify.py · app.py',
    'settings:tests': 'POST /api/settings/test • app.py · clients/*.py',
    'search:global': 'GET /api/search?q= (local + live Spotify) • database/catalog.py · clients/spotify.py',
    'card:media': 'albumCardHTML / artistCardHTML • static/core.js',
    'card:list': 'Diretório Selos/Pessoas • static/directories.js',
  };

  function renderPopoverContent(info, key) {
    const pop = ensurePopover();
    const badges = (info.sources || [])
      .map((s) => `<span class="about-src-badge ${sourceBadgeClass(s)}">${esc(s)}</span>`)
      .join('');

    const showDiag = pinned || diagAlwaysOn;
    const ref = info.ref || (key && TECH_REF[key]) || '';

    const blocks = [];
    if (!showDiag) {
      // Camada 1 (Hover enxuto): apenas o critério/fluxo principal em 1 bloco curto
      const primary = info.rules || info.flow || '';
      if (primary) {
        blocks.push(`
          <div class="about-pop-block rules">
            <div class="about-pop-block-title">Como decide</div>
            <div class="about-pop-block-text">${esc(primary)}</div>
          </div>
        `);
      }
    } else {
      // Camada 2 (Diagnóstico completo ao fixar com Shift ou com toggle Diagnóstico ativo)
      if (info.flow) {
        blocks.push(`
          <div class="about-pop-block flow">
            <div class="about-pop-block-title">Fluxo &amp; Prioridade</div>
            <div class="about-pop-block-text">${esc(info.flow)}</div>
          </div>
        `);
      }
      if (info.rules) {
        blocks.push(`
          <div class="about-pop-block rules">
            <div class="about-pop-block-title">Regras, Etapas &amp; Limites</div>
            <div class="about-pop-block-text">${esc(info.rules)}</div>
          </div>
        `);
      }
      if (info.why) {
        blocks.push(`
          <div class="about-pop-block why">
            <div class="about-pop-block-title">Por que funciona assim</div>
            <div class="about-pop-block-text">${esc(info.why)}</div>
          </div>
        `);
      }
      if (ref) {
        blocks.push(`<div class="about-pop-ref" title="Coordenada técnica para diagnóstico">${esc(ref)}</div>`);
      }
    }

    const leftFoot = pinned
      ? 'Fixado (Diagnóstico) — <kbd>Shift</kbd> soltar'
      : diagAlwaysOn
        ? 'Diagnóstico ativo — <kbd>Shift</kbd> fixar'
        : '<kbd>Shift</kbd> fixar + diagnóstico';

    pop.innerHTML = `
      <div class="about-pop-head">
        <strong>${esc(info.title)}</strong>
        <div class="about-pop-badges">${badges}</div>
      </div>
      <div class="about-pop-body">${esc(info.how)}</div>
      ${blocks.join('')}
      <div class="about-pop-foot">
        <span>${leftFoot}</span>
        <span><kbd>ESC</kbd> sair</span>
      </div>
    `;
    pop.classList.toggle('pinned', pinned);
    pop.classList.toggle('diag-open', showDiag);
    pop.classList.remove('hidden');
  }

  function showInfo(match, x, y) {
    const info = REGISTRY[match.key];
    if (!info) {
      clearHighlight();
      return;
    }
    if (highlightedEl !== match.el) {
      if (highlightedEl) highlightedEl.classList.remove('about-inspect-target');
      highlightedEl = match.el;
      highlightedEl.classList.add('about-inspect-target');
      renderPopoverContent(info, match.key);
    }
    positionPopover(x, y);
  }

  window.toggleAboutDiag = function toggleAboutDiag() {
    diagAlwaysOn = !diagAlwaysOn;
    localStorage.setItem(DIAG_STORAGE_KEY, diagAlwaysOn ? '1' : '0');
    if (active && highlightedEl) {
      const match = resolveAboutKey(highlightedEl);
      if (match && REGISTRY[match.key]) renderPopoverContent(REGISTRY[match.key], match.key);
    }
    renderLiveInspector();
    if (typeof showToast === 'function') {
      showToast(diagAlwaysOn ? 'Modo Diagnóstico sempre visível no hover' : 'Hover resumido (Shift abre Diagnóstico)');
    }
  };

  function syncBodyState() {
    document.body.classList.toggle('about-mode-active', active);
    const btn = document.getElementById('btnAboutMode');
    if (btn) {
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    }
    const card = document.getElementById('liveInspectorCard');
    if (card) {
      card.classList.toggle('hidden', !active);
    }
    if (!active) clearHighlight();
    renderLiveInspector();
  }

  window.toggleAboutMode = function toggleAboutMode(forceVal) {
    active = typeof forceVal === 'boolean' ? forceVal : !active;
    localStorage.setItem(STORAGE_KEY, active ? '1' : '0');
    syncBodyState();
    if (typeof showToast === 'function') {
      showToast(
        active
          ? 'Modo Sobre ativado — passe o mouse (Shift fixa, ESC sai)'
          : 'Modo Sobre desativado'
      );
    }
  };

  // ------------------------------------------------------------------
  // Live Inspector (Inspeção ao Vivo no canto inferior esquerdo)
  // ------------------------------------------------------------------
  const PARAM_LABELS = {
    scope: 'Escopo',
    q: 'Busca',
    year_min: 'De',
    year_max: 'Até',
    genres: 'Gênero',
    styles: 'Estilo',
    mb_tags: 'Tag',
    tag_mode: 'Lógica',
    countries: 'País',
    area: 'Cidade',
    artist_type: 'Tipo',
    active_status: 'Status',
    primary_types: 'Formato',
    exclude_secondary: 'Sem',
    role_category: 'Área',
    role: 'Função',
    min_albums: 'Mín. álbuns',
    min_credits: 'Mín. créditos',
    sort: 'Ordem',
    tab: 'Aba',
  };

  // Cache leve de nomes (artist:12 -> "Chico Buarque", album:5 -> "Construção", etc.)
  const entityNames = new Map();

  function rememberEntity(kind, id, name) {
    if (!kind || id === undefined || id === null || !name) return;
    const key = `${kind}:${String(id)}`;
    const clean = String(name).trim();
    if (!clean) return;
    const prev = entityNames.get(key);
    entityNames.set(key, clean);
    if (prev !== clean) {
      let changed = false;
      for (const it of liveState.items) {
        if (it.entityKey === key && it.entityName !== clean) {
          it.entityName = clean;
          changed = true;
        }
      }
      for (const it of liveState.allItems) {
        if (it.entityKey === key && it.entityName !== clean) {
          it.entityName = clean;
          changed = true;
        }
      }
      if (changed) {
        if (active) renderLiveInspector();
        renderQueriesModalIfOpen();
      }
    }
  }

  function extractEntityKey(pathname) {
    let m = pathname.match(/^\/api\/artists\/(\d+)/);
    if (m) return `artist:${m[1]}`;
    m = pathname.match(/^\/api\/albums\/(\d+)/);
    if (m) return `album:${m[1]}`;
    m = pathname.match(/^\/api\/tracks\/(\d+)/);
    if (m) return `track:${m[1]}`;
    m = pathname.match(/^\/api\/labels\/(\d+)/);
    if (m) return `label:${m[1]}`;
    m = pathname.match(/^\/api\/people\/(\d+)/);
    if (m) return `person:${m[1]}`;
    m = pathname.match(/^\/api\/playlists\/([^/]+)$/);
    if (m && m[1] !== 'compare' && m[1] !== 'saved') return `playlist:${decodeURIComponent(m[1])}`;
    return null;
  }

  function harvestEntityNames(pathname, data) {
    if (!data || typeof data !== 'object') return;
    // Direct detail responses
    let m = pathname.match(/^\/api\/artists\/(\d+)$/);
    if (m && data.name) rememberEntity('artist', m[1], data.name);
    m = pathname.match(/^\/api\/albums\/(\d+)$/);
    if (m && data.title) rememberEntity('album', m[1], data.title);
    m = pathname.match(/^\/api\/tracks\/(\d+)$/);
    if (m && data.title) rememberEntity('track', m[1], data.title);
    m = pathname.match(/^\/api\/labels\/(\d+)$/);
    if (m && data.name) rememberEntity('label', m[1], data.name);
    m = pathname.match(/^\/api\/people\/(\d+)$/);
    if (m && data.name) rememberEntity('person', m[1], data.name);
    m = pathname.match(/^\/api\/playlists\/([^/]+)$/);
    if (m && m[1] !== 'compare' && m[1] !== 'saved' && data.name) {
      rememberEntity('playlist', decodeURIComponent(m[1]), data.name);
    }

    // List responses (albums, artists, labels, people, playlists, tracks, similar)
    const harvestList = (arr, kind, field) => {
      if (!Array.isArray(arr)) return;
      for (const el of arr) {
        if (el && el.id !== undefined && el[field]) rememberEntity(kind, el.id, el[field]);
      }
    };
    if (pathname === '/api/albums') harvestList(data.items, 'album', 'title');
    if (pathname === '/api/artists') harvestList(data.items, 'artist', 'name');
    if (pathname === '/api/labels') harvestList(data.items, 'label', 'name');
    if (pathname === '/api/people') harvestList(data.items, 'person', 'name');
    if (pathname === '/api/playlists') harvestList(data.playlists || data.items, 'playlist', 'name');
    harvestList(data.artists, 'artist', 'name');
    harvestList(data.albums, 'album', 'title');
    harvestList(data.tracks, 'track', 'title');
    harvestList(data.similar, 'artist', 'name');
    harvestList(data.collaborators, 'artist', 'name');
    harvestList(data.library_covers, 'track', 'title');
    if (data.local && typeof data.local === 'object') {
      harvestList(data.local.artists, 'artist', 'name');
      harvestList(data.local.albums, 'album', 'title');
      harvestList(data.local.tracks, 'track', 'title');
      harvestList(data.local.labels, 'label', 'name');
      harvestList(data.local.people, 'person', 'name');
    }
  }

  function describeApiCall(pathname, method) {
    if (pathname === '/api/albums') return 'Catálogo de Álbuns';
    if (pathname === '/api/artists') return 'Catálogo de Artistas';
    if (pathname === '/api/labels') return 'Selos & Gravadoras';
    if (pathname === '/api/people') return 'Pessoas & Créditos';
    if (pathname === '/api/playlists') return 'Lista de Playlists';
    if (pathname === '/api/playlists/compare') return 'Comparar Playlists';
    if (pathname === '/api/playlists/saved') return 'Músicas Curtidas';
    if (pathname.startsWith('/api/playlists/')) return 'Playlist';
    if (pathname === '/api/facets') return 'Facetas & Contadores';
    if (pathname === '/api/insights') return 'Panorama (Mapa & Tempo)';
    if (pathname === '/api/insights/graph') return 'Grafo de Conexões';
    if (pathname === '/api/search') return 'Busca Global';
    if (pathname.startsWith('/api/hygiene')) return 'Auditoria de Higiene';
    if (pathname.startsWith('/api/settings')) return 'Credenciais & Testes';
    if (pathname === '/api/system/shutdown') return 'Encerrar BibSort';
    if (pathname.startsWith('/api/sync')) return 'Controle de Sync';
    if (/^\/api\/artists\/\d+\/similar$/.test(pathname)) return 'Similares';
    if (/^\/api\/artists\/\d+\/external-credits$/.test(pathname)) return 'Créditos externos';
    if (/^\/api\/artists\/\d+\/discography$/.test(pathname)) return 'Discografia Spotify';
    if (/^\/api\/artists\/\d+\/enrich$/.test(pathname)) return 'Re-enriquecer artista';
    if (/^\/api\/artists\/\d+\/match$/.test(pathname)) return 'Match manual';
    if (/^\/api\/artists\/\d+$/.test(pathname)) return 'Artista';
    if (/^\/api\/albums\/\d+\/enrich$/.test(pathname)) return 'Re-enriquecer álbum';
    if (/^\/api\/albums\/\d+\/match$/.test(pathname)) return 'Match manual';
    if (/^\/api\/albums\/\d+$/.test(pathname)) return 'Álbum';
    if (/^\/api\/tracks\/\d+\/covers$/.test(pathname)) return 'Covers Spotify';
    if (/^\/api\/tracks\/\d+\/enrich$/.test(pathname)) return 'Enriquecer faixa (Obra MB)';
    if (/^\/api\/tracks\/\d+$/.test(pathname)) return 'Faixa / Obra';
    if (/^\/api\/labels\/\d+$/.test(pathname)) return 'Selo';
    if (/^\/api\/people\/\d+$/.test(pathname)) return 'Pessoa';
    return `${method} ${pathname.replace('/api/', '')}`;
  }

  function extractFilterChips(searchParams) {
    const chips = [];
    const seen = new Set();
    for (const [k, v] of searchParams.entries()) {
      if (!v || k === 'offset' || k === 'limit' || k === 'sort') continue;
      if (k === 'scope' && v === 'library') continue;
      if (k === 'tag_mode' && v === 'OR') continue;
      const lbl = PARAM_LABELS[k] || k;
      const val = k === 'scope' && v === 'all' ? 'Tudo' : v;
      const txt = `${lbl}: ${val}`;
      if (!seen.has(txt)) {
        seen.add(txt);
        chips.push(txt);
      }
    }
    return chips.slice(0, 4);
  }

  function inferApiSources(pathname) {
    if (pathname.startsWith('/api/sync') || pathname.startsWith('/api/settings')) {
      return ['Spotify', 'MusicBrainz', 'Discogs'];
    }
    if (pathname === '/api/search') return ['Base Local', 'Spotify'];
    if (/^\/api\/artists\/\d+\/discography$/.test(pathname)) return ['Spotify', 'Base Local'];
    if (/^\/api\/artists\/\d+\/external-credits$/.test(pathname)) return ['Discogs', 'Spotify'];
    if (/^\/api\/artists\/\d+\/(enrich|match)$/.test(pathname)) return ['MusicBrainz', 'Discogs', 'Spotify'];
    if (/^\/api\/albums\/\d+\/(enrich|match)$/.test(pathname)) return ['MusicBrainz', 'Discogs'];
    if (/^\/api\/tracks\/\d+\/covers$/.test(pathname)) return ['MusicBrainz', 'Spotify'];
    if (/^\/api\/tracks\/\d+\/enrich$/.test(pathname)) return ['MusicBrainz', 'Discogs'];
    if (/^\/api\/tracks\/\d+$/.test(pathname)) return ['Base Local', 'MusicBrainz'];
    if (pathname.startsWith('/api/hygiene')) return ['Base Local', 'Spotify'];
    return ['Base Local'];
  }

  function extractResultCount(data) {
    if (!data || typeof data !== 'object') return '';
    if (typeof data.total === 'number') return `${data.total} itens`;
    if (Array.isArray(data.items)) return `${data.items.length} itens`;
    if (Array.isArray(data.tracks)) return `${data.tracks.length} faixas`;
    if (Array.isArray(data.playlists)) return `${data.playlists.length} playlists`;
    if (Array.isArray(data.nodes)) return `${data.nodes.length} nós`;
    if (Array.isArray(data.similar)) return `${data.similar.length} similares`;
    if (Array.isArray(data.covers)) return `${data.covers.length} covers`;
    if (Array.isArray(data.albums)) return `${data.albums.length} álbuns`;
    if (Array.isArray(data.credits)) return `${data.credits.length} créditos`;
    if (Array.isArray(data.countries)) return `${data.countries.length} países`;
    return '';
  }

  function fmtDur(ms) {
    if (ms < 1000) return `${Math.max(1, Math.round(ms))}ms`;
    return `${(ms / 1000).toFixed(2)}s`;
  }

  function ensureTicker() {
    if (liveState.inFlight > 0 && !tickTimer) {
      tickTimer = setInterval(() => {
        if (liveState.inFlight <= 0) {
          clearInterval(tickTimer);
          tickTimer = null;
        }
        if (active) renderLiveInspector();
        renderQueriesModalIfOpen();
      }, 100);
    } else if (liveState.inFlight <= 0 && tickTimer) {
      clearInterval(tickTimer);
      tickTimer = null;
    }
  }

  function renderLiveInspector() {
    const body = document.getElementById('liveInspectorBody');
    const dot = document.getElementById('liveInspDot');
    if (!body) return;
    if (dot) dot.classList.toggle('busy', liveState.inFlight > 0);
    if (!active) return;

    if (!liveState.total) {
      body.innerHTML = `
        <div class="live-insp-empty">Nenhuma consulta registrada ainda. Navegue ou filtre para acompanhar ao vivo.</div>
        <button type="button" class="btn btn-ghost btn-xs live-insp-expand-btn" data-about="inspector:queries_modal" onclick="openLiveQueriesModal()">
          Todas as consultas (${liveState.allItems.length}) ↗
        </button>
      `;
      return;
    }

    const now = performance.now();
    const pct = liveState.total ? Math.round((liveState.done / liveState.total) * 100) : 0;
    const busy = liveState.inFlight > 0;
    const elapsedMs = busy
      ? Math.max(1, now - liveState.batchStartedAt)
      : Math.max(1, (liveState.batchFinishedAt || now) - liveState.batchStartedAt);

    const statusText = busy
      ? `${liveState.inFlight} em andamento (${liveState.done}/${liveState.total})`
      : `${liveState.done}/${liveState.total} concluída${liveState.total > 1 ? 's' : ''}`;

    const rowsHtml = liveState.items
      .slice(0, 5)
      .map((it) => {
        const ico = it.status === 'pending' ? '◌' : it.status === 'ok' ? '✓' : '✕';
        const dur = it.status === 'pending' ? fmtDur(now - it.startedAt) : fmtDur(it.ms);
        const fullTitle = it.entityName ? `${it.label} · ${it.entityName}` : it.label;
        const entitySub = it.entityName
          ? `<div class="live-insp-item-entity" title="${esc(it.entityName)}">${esc(it.entityName)}</div>`
          : '';
        const chipsHtml = it.chips.length
          ? `<div class="live-insp-badges">${it.chips.map((c) => `<span class="live-chip">${esc(c)}</span>`).join('')}</div>`
          : '';
        return `
          <div class="live-insp-item">
            <div class="live-insp-item-top">
              <div class="live-insp-item-name" title="${esc(fullTitle)}">
                <span class="live-status-ico ${it.status}">${ico}</span>
                <span>${esc(it.label)}</span>
              </div>
              <span class="live-insp-item-time">${esc(dur)}</span>
            </div>
            ${entitySub}
            ${chipsHtml}
          </div>
        `;
      })
      .join('');

    body.innerHTML = `
      <div class="live-insp-summary">
        <strong>${esc(statusText)}</strong>
        <span class="live-insp-pct ${busy ? 'busy' : ''}">${pct}%</span>
      </div>
      <div class="live-insp-meta-row">
        <span>Tempo ${busy ? 'decorrido' : 'total'}</span>
        <strong>${esc(fmtDur(elapsedMs))}</strong>
      </div>
      <div class="live-insp-list">${rowsHtml}</div>
      <button type="button" class="btn btn-ghost btn-xs live-insp-expand-btn" data-about="inspector:queries_modal" onclick="openLiveQueriesModal()">
        Ver todas as consultas (${liveState.allItems.length}) ↗
      </button>
    `;
  }

  // ------------------------------------------------------------------
  // Modal Completo de Todas as Consultas da Sessão
  // ------------------------------------------------------------------
  function isQueriesModalOpen() {
    return !!(queriesModalEl && !queriesModalEl.classList.contains('hidden'));
  }

  function renderQueriesModalIfOpen() {
    if (isQueriesModalOpen()) renderQueriesModalBody();
  }

  function renderQueriesModalBody() {
    if (!queriesModalEl) return;
    const now = performance.now();
    const all = liveState.allItems;
    const finished = all.filter((it) => it.status !== 'pending');
    const pendingCount = all.filter((it) => it.status === 'pending').length;
    const errCount = all.filter((it) => it.status === 'err').length;
    const avgMs = finished.length
      ? finished.reduce((acc, it) => acc + it.ms, 0) / finished.length
      : 0;
    const slowest = finished.length
      ? finished.reduce((best, it) => (it.ms > best.ms ? it : best), finished[0])
      : null;

    const q = (liveState.modalQuery || '').trim().toLowerCase();
    const filtered = all.filter((it) => {
      if (liveState.modalFilter === 'pending' && it.status !== 'pending') return false;
      if (liveState.modalFilter === 'slow' && (it.status === 'pending' ? now - it.startedAt : it.ms) < 200) return false;
      if (liveState.modalFilter === 'err' && it.status !== 'err') return false;
      if (q) {
        const hay = `${it.label} ${it.entityName || ''} ${(it.chips || []).join(' ')} ${(it.sources || []).join(' ')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const listEl = queriesModalEl.querySelector('#liveQueriesModalContent');
    if (!listEl) return;

    const rowsHtml = filtered.length
      ? filtered
          .map((it) => {
            const ico = it.status === 'pending' ? '◌' : it.status === 'ok' ? '✓' : '✕';
            const durMs = it.status === 'pending' ? now - it.startedAt : it.ms;
            const durCls = durMs >= 1000 ? 'very-slow' : durMs >= 200 ? 'slow' : '';
            const badges = (it.sources || [])
              .map((s) => `<span class="about-src-badge ${sourceBadgeClass(s)}">${esc(s)}</span>`)
              .join('');
            const chips = (it.chips || [])
              .map((c) => `<span class="live-chip">${esc(c)}</span>`)
              .join('');
            return `
              <div class="lq-row ${it.status}">
                <div class="lq-col-status">
                  <span class="live-status-ico ${it.status}">${ico}</span>
                  <span class="lq-time">${esc(it.clockTime)}</span>
                </div>
                <div class="lq-col-main">
                  <div class="lq-title-line">
                    <strong>${esc(it.label)}</strong>
                    ${it.entityName ? `<span class="lq-entity">· ${esc(it.entityName)}</span>` : ''}
                    ${it.count ? `<span class="lq-count">${esc(it.count)}</span>` : ''}
                  </div>
                  ${chips ? `<div class="live-insp-badges" style="margin-top:4px;">${chips}</div>` : ''}
                </div>
                <div class="lq-col-sources">${badges}</div>
                <div class="lq-col-dur ${durCls}">${esc(fmtDur(durMs))}</div>
              </div>
            `;
          })
          .join('')
      : `<div class="empty-state" style="padding:28px 12px;">Nenhuma consulta corresponde a este filtro.</div>`;

    listEl.innerHTML = `
      <div class="lq-kpi-grid">
        <div class="lq-kpi">
          <div class="lq-kpi-label">Total na sessão</div>
          <div class="lq-kpi-val">${all.length}</div>
        </div>
        <div class="lq-kpi">
          <div class="lq-kpi-label">Em andamento</div>
          <div class="lq-kpi-val ${pendingCount ? 'warn' : ''}">${pendingCount}</div>
        </div>
        <div class="lq-kpi">
          <div class="lq-kpi-label">Tempo médio</div>
          <div class="lq-kpi-val">${finished.length ? esc(fmtDur(avgMs)) : '—'}</div>
        </div>
        <div class="lq-kpi">
          <div class="lq-kpi-label">Mais lenta</div>
          <div class="lq-kpi-val ${slowest && slowest.ms >= 200 ? 'warn' : ''}" title="${esc(slowest ? `${slowest.label}${slowest.entityName ? ' · ' + slowest.entityName : ''}` : '')}">
            ${slowest ? esc(fmtDur(slowest.ms)) : '—'}
          </div>
        </div>
      </div>

      <div class="lq-toolbar">
        <input
          type="text"
          class="lq-search"
          placeholder="Filtrar por consulta, artista, álbum, música ou filtro..."
          value="${esc(liveState.modalQuery)}"
          oninput="setLiveQueriesSearch(this.value)"
        />
        <div class="lq-pills">
          <button type="button" class="tag-pill ${liveState.modalFilter === 'all' ? 'tag-genre' : 'tag-meta'}" onclick="setLiveQueriesFilter('all')">Todas (${all.length})</button>
          <button type="button" class="tag-pill ${liveState.modalFilter === 'pending' ? 'tag-genre' : 'tag-meta'}" onclick="setLiveQueriesFilter('pending')">Ativas (${pendingCount})</button>
          <button type="button" class="tag-pill ${liveState.modalFilter === 'slow' ? 'tag-amber' : 'tag-meta'}" onclick="setLiveQueriesFilter('slow')">Lentas (&gt;200ms)</button>
          ${errCount ? `<button type="button" class="tag-pill ${liveState.modalFilter === 'err' ? 'tag-amber' : 'tag-meta'}" onclick="setLiveQueriesFilter('err')">Erros (${errCount})</button>` : ''}
        </div>
        <button type="button" class="btn btn-ghost btn-xs" onclick="clearLiveQueriesLog()">Limpar</button>
      </div>

      <div class="lq-list">${rowsHtml}</div>
    `;
  }

  window.openLiveQueriesModal = function openLiveQueriesModal() {
    if (!queriesModalEl) {
      queriesModalEl = document.createElement('div');
      queriesModalEl.id = 'liveQueriesModalBackdrop';
      queriesModalEl.className = 'modal-backdrop hidden';
      queriesModalEl.addEventListener('click', (ev) => {
        if (ev.target === queriesModalEl) window.closeLiveQueriesModal();
      });
      queriesModalEl.innerHTML = `
        <div class="modal-dialog lq-modal-dialog">
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:12px;">
            <div>
              <h3 style="margin:0;">Monitor Completo de Consultas ao Vivo</h3>
              <div class="section-sub" style="margin-top:3px;">
                Todas as consultas executadas nesta sessão, com item relacionado, fontes, filtros e desempenho em tempo real.
              </div>
            </div>
            <button type="button" class="btn btn-ghost btn-xs" onclick="closeLiveQueriesModal()">Fechar ✕</button>
          </div>
          <div id="liveQueriesModalContent"></div>
        </div>
      `;
      document.body.appendChild(queriesModalEl);
    }
    queriesModalEl.classList.remove('hidden');
    renderQueriesModalBody();
  };

  window.closeLiveQueriesModal = function closeLiveQueriesModal() {
    if (queriesModalEl) queriesModalEl.classList.add('hidden');
  };

  window.setLiveQueriesFilter = function setLiveQueriesFilter(mode) {
    liveState.modalFilter = mode;
    renderQueriesModalBody();
  };

  window.setLiveQueriesSearch = function setLiveQueriesSearch(val) {
    liveState.modalQuery = val;
    const prevSel = document.activeElement && document.activeElement.classList.contains('lq-search')
      ? document.activeElement.selectionStart
      : null;
    renderQueriesModalBody();
    const inp = queriesModalEl && queriesModalEl.querySelector('.lq-search');
    if (inp && prevSel !== null) {
      inp.focus();
      inp.setSelectionRange(prevSel, prevSel);
    }
  };

  window.clearLiveQueriesLog = function clearLiveQueriesLog() {
    liveState.allItems = liveState.allItems.filter((it) => it.status === 'pending');
    if (liveState.inFlight === 0) {
      liveState.items = [];
      liveState.total = 0;
      liveState.done = 0;
    }
    renderLiveInspector();
    renderQueriesModalBody();
  };

  // Intercepta window.fetch de forma transparente para acompanhar consultas ao vivo
  const origFetch = window.fetch.bind(window);
  window.fetch = async function interceptedFetch(input, init) {
    const urlStr = typeof input === 'string' ? input : (input && input.url) || '';
    const isApi = urlStr.startsWith('/api/') || urlStr.includes('/api/');
    const method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();

    if (!isApi) {
      return origFetch(input, init);
    }

    let parsedUrl = null;
    try {
      parsedUrl = new URL(urlStr, window.location.origin);
    } catch {}
    const pathname = parsedUrl ? parsedUrl.pathname : urlStr;

    // Ignora apenas polling silencioso de stats/credenciais
    const ignored = pathname === '/api/stats' || pathname === '/api/settings/credentials';
    if (ignored) {
      return origFetch(input, init);
    }

    const now = performance.now();
    // Inicia novo lote se não havia nada rodando há > 350ms
    if (liveState.inFlight === 0 && (!liveState.batchFinishedAt || now - liveState.batchFinishedAt > 350)) {
      liveState.batchStartedAt = now;
      liveState.batchFinishedAt = 0;
      liveState.total = 0;
      liveState.done = 0;
      liveState.items = [];
    }

    const entityKey = extractEntityKey(pathname);
    const item = {
      id: ++reqSeq,
      label: describeApiCall(pathname, method),
      entityKey,
      entityName: entityKey ? entityNames.get(entityKey) || '' : '',
      sources: inferApiSources(pathname),
      chips: parsedUrl ? extractFilterChips(parsedUrl.searchParams) : [],
      status: 'pending',
      startedAt: now,
      clockTime: new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      ms: 0,
      count: '',
    };

    liveState.total += 1;
    liveState.inFlight += 1;
    liveState.items.unshift(item);
    liveState.allItems.unshift(item);
    if (liveState.allItems.length > 200) liveState.allItems.length = 200;
    ensureTicker();
    if (active) renderLiveInspector();
    renderQueriesModalIfOpen();

    try {
      const resp = await origFetch(input, init);
      const end = performance.now();
      item.ms = Math.max(1, end - item.startedAt);
      item.status = resp.ok ? 'ok' : 'err';
      liveState.done += 1;
      liveState.inFlight = Math.max(0, liveState.inFlight - 1);
      if (liveState.inFlight === 0) liveState.batchFinishedAt = end;
      ensureTicker();
      if (active) renderLiveInspector();
      renderQueriesModalIfOpen();

      // Coleta nomes e contagem de resultados para rotular consultas
      resp
        .clone()
        .json()
        .then((data) => {
          item.count = extractResultCount(data);
          harvestEntityNames(pathname, data);
          renderQueriesModalIfOpen();
        })
        .catch(() => {});

      return resp;
    } catch (err) {
      const end = performance.now();
      item.ms = Math.max(1, end - item.startedAt);
      item.status = 'err';
      liveState.done += 1;
      liveState.inFlight = Math.max(0, liveState.inFlight - 1);
      if (liveState.inFlight === 0) liveState.batchFinishedAt = end;
      ensureTicker();
      if (active) renderLiveInspector();
      renderQueriesModalIfOpen();
      throw err;
    }
  };

  window.aboutInspectorOnRouteChange = function (page, param) {
    liveState.route = page;
    liveState.param = param || '';
    if (liveState.inFlight === 0) {
      liveState.batchFinishedAt = 0; // próxima consulta inicia um lote limpo
    }
    if (active) renderLiveInspector();
  };

  window.aboutInspectorOnSyncUpdate = function () {};

  // ------------------------------------------------------------------
  // Modal de Arquitetura Funcional (Visão Geral)
  // ------------------------------------------------------------------
  window.openArchitectureModal = function openArchitectureModal() {
    if (!archModalEl) {
      archModalEl = document.createElement('div');
      archModalEl.id = 'archModalBackdrop';
      archModalEl.className = 'modal-backdrop hidden';
      archModalEl.addEventListener('click', (ev) => {
        if (ev.target === archModalEl) window.closeArchitectureModal();
      });
      document.body.appendChild(archModalEl);
    }

    const st = (typeof state !== 'undefined' && state.stats) || {};
    const mbPct = st.albums_library ? Math.round(((st.albums_enriched_mb || 0) / st.albums_library) * 100) : 0;
    const dgPct = st.albums_library ? Math.round(((st.albums_enriched_dg || 0) / st.albums_library) * 100) : 0;

    archModalEl.innerHTML = `
      <div class="modal-dialog arch-modal-dialog">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:10px;">
          <div>
            <h3 style="margin:0;">Como o BibSort Funciona por Trás dos Panos</h3>
            <div class="section-sub" style="margin-top:3px;">
              Visão funcional das fontes de dados, fluxo de enriquecimento, prioridades e regras inteligentes.
            </div>
          </div>
          <button type="button" class="btn btn-ghost btn-xs" onclick="closeArchitectureModal()">Fechar ✕</button>
        </div>

        <h4 style="margin:14px 0 6px; font-size:13px; color:var(--text-primary);">1. As 4 Fontes de Dados</h4>
        <div class="arch-grid">
          <div class="arch-card">
            <h4><span class="about-src-badge about-src-sp">Spotify</span> Biblioteca &amp; Ações</h4>
            <p>Fornece seus álbuns salvos, artistas seguidos, músicas curtidas, playlists, capas, disponibilidade de reprodução e execução de ações (criar playlists, seguir/remover).</p>
          </div>
          <div class="arch-card">
            <h4><span class="about-src-badge about-src-mb">MusicBrainz</span> História &amp; Estrutura</h4>
            <p>Traz a data original real de lançamento, país/cidade de origem, tipo de artista, relações entre bandas/membros, e o vínculo de faixas com Obras (compositores e covers).</p>
          </div>
          <div class="arch-card">
            <h4><span class="about-src-badge about-src-dg">Discogs</span> Encarte &amp; Taxonomia</h4>
            <p>Enriquece com gêneros amplos, subestilos granulares (MPB, Shoegaze, etc.), selos/gravadoras, créditos completos de encarte (produtores, engenheiros, estúdios), notas e avaliações.</p>
          </div>
          <div class="arch-card">
            <h4><span class="about-src-badge about-src-db">Base Local</span> Consolidação &amp; Cache</h4>
            <p>Unifica tudo localmente para buscas e filtros instantâneos, guarda cache das APIs externas e mantém sua cobertura atual (MB: <strong>${mbPct}%</strong> • Discogs: <strong>${dgPct}%</strong>).</p>
          </div>
        </div>

        <h4 style="margin:14px 0 6px; font-size:13px; color:var(--text-primary);">2. Fluxo de Sincronização &amp; Enriquecimento</h4>
        <div class="arch-flow-steps">
          <div class="arch-step">
            <div class="arch-step-num">Etapa 1</div>
            <div class="arch-step-title">Importação Spotify</div>
            <div class="arch-step-desc">Salva localmente álbuns, artistas seguidos (+ gêneros), curtidas e playlists.</div>
          </div>
          <div class="arch-step">
            <div class="arch-step-num">Etapa 2</div>
            <div class="arch-step-title">Filas Paralelas</div>
            <div class="arch-step-desc">Enriquece artistas e álbuns em paralelo: MusicBrainz (1 req/s) e Discogs (~55 req/min).</div>
          </div>
          <div class="arch-step">
            <div class="arch-step-num">Etapa 3</div>
            <div class="arch-step-title">Cache &amp; Reconciliação</div>
            <div class="arch-step-desc">Respostas externas ficam em cache e vínculos entre artistas, membros e créditos são cruzados.</div>
          </div>
          <div class="arch-step">
            <div class="arch-step-num">Etapa 4</div>
            <div class="arch-step-title">Sob Demanda</div>
            <div class="arch-step-desc">Faixas (ISRC → Obra/Covers) e discografias completas só são consultadas quando você abre.</div>
          </div>
        </div>

        <h4 style="margin:14px 0 6px; font-size:13px; color:var(--text-primary);">3. Regras de Consolidação &amp; Sistemas Inteligentes</h4>
        <div class="arch-grid">
          <div class="arch-card">
            <h4>Data Original vs. Remaster</h4>
            <ul>
              <li>Prioriza sempre o ano original (MB/Discogs) sobre o ano de catálogo do Spotify.</li>
              <li>Diferenças de 2+ anos são contabilizadas no Panorama como desvio de remaster.</li>
            </ul>
          </div>
          <div class="arch-card">
            <h4>Herança &amp; Deduplicação</h4>
            <ul>
              <li>Álbuns herdam tags dos artistas; artistas herdam estilos Discogs dos seus álbuns.</li>
              <li>Selos, relações e créditos vindos de múltiplas fontes são deduplicados por nome normalizado.</li>
            </ul>
          </div>
          <div class="arch-card">
            <h4>Similares &amp; Grafo (4 Camadas)</h4>
            <ul>
              <li><strong>Similares:</strong> relação (+8), pessoa em comum (+4), estilo (+3), selo (+3), tag artista (+2,5), tag álbum (+2), gênero (+1).</li>
              <li><strong>Grafo:</strong> colaborações → banda/membro → créditos em comum → selo.</li>
            </ul>
          </div>
        </div>
      </div>
    `;

    archModalEl.classList.remove('hidden');
  };

  window.closeArchitectureModal = function closeArchitectureModal() {
    if (archModalEl) archModalEl.classList.add('hidden');
  };

  // ------------------------------------------------------------------
  // Global Listeners
  // ------------------------------------------------------------------
  document.addEventListener('mousemove', (ev) => {
    lastMouse.x = ev.clientX;
    lastMouse.y = ev.clientY;
    if (!active || pinned) return;
    const match = resolveAboutKey(ev.target);
    if (match) showInfo(match, ev.clientX, ev.clientY);
    else clearHighlight();
  });

  document.addEventListener(
    'scroll',
    (ev) => {
      if (!active || pinned) return;
      if (popoverEl && popoverEl.contains(ev.target)) return;
      clearHighlight();
    },
    true
  );

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      if (isQueriesModalOpen()) {
        window.closeLiveQueriesModal();
        return;
      }
      if (archModalEl && !archModalEl.classList.contains('hidden')) {
        window.closeArchitectureModal();
        return;
      }
      if (pinned) {
        pinned = false;
        if (popoverEl) popoverEl.classList.remove('pinned');
        clearHighlight();
        return;
      }
      if (active) {
        window.toggleAboutMode(false);
      }
      return;
    }

    if ((ev.key === 'Shift' || ev.key === 'f' || ev.key === 'F') && active && highlightedEl) {
      if (ev.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(ev.target.tagName)) return;
      if (ev.repeat) return;
      pinned = !pinned;
      const match = resolveAboutKey(highlightedEl);
      if (match && REGISTRY[match.key]) {
        renderPopoverContent(REGISTRY[match.key], match.key);
        positionPopover(lastMouse.x, lastMouse.y);
      }
    }
  });

  document.addEventListener('DOMContentLoaded', () => {
    ensurePopover();
    syncBodyState();
    renderLiveInspector();
  });
})();
