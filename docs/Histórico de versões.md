---
projeto: AEGIS
atualizado: 2026-12-14
tags: [aegis, versoes, changelog]
---

# Histórico de versões do AEGIS

Da mais nova para a mais antiga. Voltar ao [[AEGIS - Início]].

## v3.4 (em andamento, 13 a 14/12/2026): agente autônomo, modos, visual neon e ajustes de uso
Documentação: [[AGENTE_AUTONOMO]]
- **Orquestrador Plan -> Act -> Verify -> Report** (pacote `agente/`). Pedidos de vários passos
  ("pesquise e compare", "e depois", "relatório"...) viram um plano em JSON validado (objetivo,
  passos, confirmação, critérios de aceite), são executados com limite de passos e de tempo por
  ferramenta, conferidos contra os critérios (com evidência do registro das ferramentas) e relatados
  em até três frases. Um ciclo de correção se algo faltar. Pedidos simples seguem como antes.
- Confirmação por voz forçada pelo código quando o plano usa ferramenta sensível ou o pedido fala em
  apagar, enviar, pagar, comprar, instalar...; sem confirmação, nada roda. ESC / orbe interrompe.
- **Memória local** em SQLite (`~/.aegis/memoria.db`, fora do repositório): pendências,
  preferências e registro de cada entrega (passos, tokens, custo estimado). Novas ferramentas do
  Claude: lembrar, ver_pendencias, concluir_pendencia, guardar_preferencia.
- Painel, aba Agente: liga/desliga das tarefas autônomas, máximo de passos e tempo por ferramenta.
- **Workspace** (etapa 3): o agente lê, cria, organiza e roda diagnósticos (git status, git diff,
  git log, testes) só nas pastas autorizadas no Painel. Bloqueia travessia com "..", junções que
  saem da pasta, caminhos de rede, arquivos de segredo (.env, chaves, tokens), criação de
  executáveis/scripts (.bat, .ps1, .js...) e escrita em .git/.venv. Sobrescrever e apagar pedem
  confirmação por voz e guardam cópia em `~/.aegis/backups` (apagar nunca é definitivo).
- Correção: a API aceita no máximo 20 ferramentas `strict`; com o workspace o AEGIS passava disso
  (erro 400 também no agente normal). Ferramentas sem argumentos críticos deixaram de ser strict.
- Testes reais: tarefa de 2 ferramentas em 16,7 s (~US$ 0,05); workspace com tentativa de prompt
  injection num arquivo, ignorada, em 29,6 s (~US$ 0,08).
- **Pesquisa web** (etapa 4): `pesquisar_web` roda num "leitor em quarentena", uma chamada separada
  do Claude que só tem busca e leitura de página (nada que aja no PC). O texto passa pelo
  **detector de prompt injection** (`agente/sanitizar.py`: ordens pt/en, troca de papel, tags de
  sistema falsas, caracteres invisíveis, scripts, imagens de vazamento), também aplicado a
  `ler_pagina` e, só como aviso, a arquivos do workspace. `salvar_pesquisa` grava o comparativo em
  Documentos\AEGIS\Pesquisas e recusa links que não vieram das buscas (fonte inventada).
  Painel: liga/desliga, buscas por pesquisa (1 a 10) e pasta dos relatórios. Custo das buscas
  (US$ 0,01 cada) entra no custo da tarefa.
- Teste real: comparativo Raspberry Pi 5 x Orange Pi 5 com 12 fontes conferidas, 84,6 s, 4 buscas,
  ~US$ 0,43. 295 testes.
- Relatório de QA em BDD gerado da execução real: `relatorios/gerar_relatorio_qa.py`.
- **Identidade visual nova** (aprovada pelo usuário em 13/12/2026): fundo marfim #FFFFF0, texto
  café #2B1A10 e estados em tons terrosos (terracota aguardando, vinho ouvindo, ocre pensando,
  oliva falando). O orbe de partículas (Three.js) deu lugar ao **Núcleo gravitacional**
  (`web/nucleo.js`, SVG animado): esfera de vidro lilás #E0C4DF com núcleo escuro, anel de luz,
  disco de partículas e dois elétrons; cor e velocidade mudam com o estado e o núcleo pulsa
  com a voz. Fontes embutidas (OFL, conferidas pelo SHA no repositório google/fonts): Cinzel
  nos títulos, EB Garamond na fala do Sócrates e Source Sans 3 na interface
  (`web/identidade.css`, `web/vendor/fontes`). Ícone do app em `web/icone.ico` (16 a 256 px).
- **Persona Sócrates** (`agente/persona.py`): Sócrates é a voz que conversa e o AEGIS é o
  sistema. Calmo, humilde e honesto sobre o que não sabe; direto em pedidos de ação; em dúvidas
  e decisões faz uma pergunta que esclarece antes de opinar (método socrático); só cita frases
  amplamente atribuídas a Sócrates. O mesmo texto vale para o Claude, o Ollama (versão curta) e o
  classificador local, sempre antes das regras de segurança. Nova saudação: "AEGIS online.
  Sócrates à sua disposição, senhor."
- **Custo: memória reutilizável e orçamento** (`agente/reuso.py`, `agente/gastos.py`): o que o
  Claude resolve fica guardado no PC (memoria.db). Pedido igual (inclusive com outra conjugação)
  é repetido sem chamar o Claude; pergunta parecida vai para o Ollama com a resposta do Claude
  como exemplo. Só guarda perguntas de conhecimento que não dependem do momento (nada de hora,
  preços, clima, notícias, "meu/minha") e ações seguras (abrir, tocar, pesquisar imagem);
  ações só se repetem com as mesmas palavras. Respostas valem 30 dias, ações 180. Todo gasto da
  API é registrado por dia; Painel > Agente mostra gasto de hoje e do mês, economia e o
  orçamento mensal (ao estourar, usa só o Ollama até o mês seguinte).
- Teste real: pergunta ao Claude US$ 0,024 em 8 s; repetição US$ 0 em 0 s; paráfrase pelo
  Ollama US$ 0 em ~1 s com o modelo carregado (168 s na primeira carga do modelo). 332 testes.
- **Ajustes visuais:** a coluna do AEGIS não invade mais o Painel; ícone do app com fundo
  verde-oliva; a janela principal voltou ao orbe de partículas (agora em tons terrosos).
- **Modos de contexto** (`aegis_modos.py`, aba "Modos" do Painel): "Sócrates, modo foco"
  arruma o PC; "sair do modo" desfaz. Vêm 4 exemplos (Trabalho, Estudo, Foco, Jogo), que
  substituem as rotinas de exemplo "Modo jogo/Modo trabalho" em instalações novas. Cada modo:
  abre programas (lado a lado), fecha o que atrapalha (desligado por padrão; ligado, pergunta
  por voz), volume do Windows (`aegis_volume.py`, API do Windows via ctypes), música e volume
  do Spotify, e avisos do AEGIS (normais, discretos: sem "Sim, senhor?" e lembretes só na
  tela; silenciosos: também pula tarefas agendadas e conta quais ao sair). Sair volta volumes,
  para a música que o modo tocou, retoma a que ele pausou e oferece fechar só o que o modo
  abriu. Ativar e sair rodam sem a API; o agente também tem a ferramenta `modo_contexto`.
  Etiqueta "Modo X" no canto do orbe. Ícones novos do Tabler v3.55.0 (SHA conferido). 363 testes.
- **Tema escuro com neon** (a pedido): fundo preto na janela e no Painel; ícone do app em
  fundo preto com órbita vermelha, órbita azul e núcleo verde, com brilho; orbe de
  partículas em neon (verde aguardando, vermelho ouvindo, azul pensando, ciano falando).
  Textos e ícones claros, com contraste de leitura folgado. As fontes (Cinzel, EB Garamond,
  Source Sans 3) continuam.
- **Cores por estado e trilho de seções:** aguardando mostra as três cores juntas (traços
  externos vermelhos, pontilhado azul, orbe central verde; rótulo em degradê); ouvindo tudo
  verde, pensando tudo azul, falando tudo vermelho. Os ícones das seções do Painel ficam num
  trilho à esquerda do orbe; a seção abre à direita dele (clicar de novo no ícone fecha).
  Fade curto ao abrir, fechar e trocar de seção (desligado se o Windows pedir menos animação).
- **Orbe em branco neon** (a pedido, 14/12/2026): as cores puras ficavam escuras demais para a
  percepção. Agora o orbe é branco e mais claro (traços e pontos mais visíveis); cada estado só
  puxa o branco para um tom: aguardando branco puro, ouvindo esverdeado, pensando azulado,
  falando avermelhado. O nome do estado continua escrito abaixo do orbe.
- **Correção:** `tests/test_aegis.py` gravava gastos falsos (US$ 2 e 7 pedidos por rodada) na
  memória real `~/.aegis/memoria.db`, inflando o gasto do Painel e podendo estourar o orçamento.
  Os testes agora usam um banco temporário (com teste que garante isso) e os registros falsos
  de 13/12 foram removidos (cópia guardada antes da limpeza). 364 testes.
- **Proporção em tela cheia** (a pedido): o orbe ocupa ~2/3 da coluna e o histórico ~1/3; com o
  Painel aberto a coluna do orbe cresce com a tela (440 a 600 px, 30% da largura). Em telas
  grandes os menus, o trilho, o topo, o histórico e o Painel crescem juntos (zoom 1,15 a partir de
  1500 px e 1,3 em 1920x1080; o Painel embutido 1,12 a 1,25). O canvas do orbe não usa zoom, para
  não borrar; só ganha área. Os anéis ganharam folga dos lados.
- **Abrir sem terminal:** `AEGIS.pyw` (roda no pythonw do .venv, sem console; o que iria para o
  terminal vai para `logs\aegis.log`, fora do git; avisa se o AEGIS já está aberto ou se der erro)
  e `criar_atalhos.ps1`, que cria o atalho "AEGIS" com o ícone na área de trabalho e no Menu
  Iniciar.
- **Ação "Bloquear a tela (Win+L)"** nas rotinas (a pedido): chama o bloqueio do Windows
  (`LockWorkStation`), sem desligar nem fechar nada; música e voz continuam com a tela bloqueada.
  Ícone `lock` do Tabler v3.55.0 (SHA conferido). 365 testes.
- **Correção:** com a janela maximizada, clicar na engrenagem tirava o AEGIS da tela cheia
  (a engrenagem redimensionava a janela). Agora, maximizada ou já larga, a janela fica como está e
  só o layout muda; ela só volta ao tamanho compacto se foi a engrenagem que a alargou. 366 testes.
- **Sem bipe** (a pedido): o AEGIS não apita mais antes de ouvir (nem na confirmação por voz);
  o orbe verde e o rótulo "Ouvindo" indicam a hora de falar.

## v3.3 (12/12/2026): escolha de microfone/saída e Monitor do PC
Documentação: [[PAINEL_CONFIGURACAO]]
- Nova aba **Áudio** no Painel: escolher o microfone (ex.: o da webcam, para não disputar o do
  headset com o Discord) e a saída de som da voz do AEGIS, com teste de microfone, nível ao vivo e
  frase de teste. A troca vale na hora, sem reiniciar; microfone desplugado cai no padrão com aviso.
- Microfone aberto em modo compartilhado (WASAPI) com conversão automática para 16 kHz.
- Nova aba **Monitor**: CPU, RAM e GPU ao vivo com gráfico dos últimos 2 minutos, VRAM,
  temperatura e memória do AEGIS. Só mede com a aba aberta.
- **Tudo na mesma janela**: o Painel fica ao lado do orbe e dos comandos (não abre mais outra
  janela). A engrenagem mostra/oculta o Painel e a janela alarga ou volta ao tamanho compacto;
  a escolha fica lembrada. Com o Painel oculto, o Monitor não mede nada.
- **Janelas lado a lado nas rotinas**: quando uma rotina abre 2 ou mais programas, as janelas
  deles são postas lado a lado na tela (2 = metades, 3 = colunas, 4 = 2×2). Jogos ficam de fora.
  Opção por rotina no Painel (ligada por padrão). Módulo `aegis_janelas.py`.
- **Novas ações de rotina**: "Falar o clima" (Open-Meteo, cidade escolhida na ação; padrão
  São Paulo, SP), "Falar as notícias (G1)" (manchete mais recente de política, economia, mundo e
  Ceará) e "Sugestão do momento" (sorteada pela hora e pelo clima, sem repetir as 3 últimas).
  Sem chave de API e sem dependências novas; cache de 10 min. Módulo `aegis_informacoes.py`.
- Removido o monitor antigo da v3.0, que não era mais usado. 185 testes.

## v3.2.1 (12/12/2026): Curtidas do Spotify e correção do "conecte a API"
Documentação: [[MUSICA_VOZ_AGENTE#1. Música]]
- "Toca minhas curtidas" toca a sua lista de Curtidas, em ordem ou no aleatório. Nova permissão
  de **leitura** da biblioteca (login refeito em 12/12/2026); testado com as 399 Curtidas.
- Correção: o AEGIS aberto num terminal antigo não via o Client ID do Spotify e respondia "conecte
  a API do Spotify". Duas causas: o terminal não recebia a variável do Client ID (agora lida direto
  do registro do Windows) e o token ficava em `AppData\Local`, que o Windows isola para apps
  empacotados. O token mudou para `%USERPROFILE%\.aegis\` (migrado sozinho). 133 testes.

## v3.2 (12/12/2026): Painel de configuração
Documentação: [[PAINEL_CONFIGURACAO]]
- Novo **Painel** (engrenagem na janela principal) com menu lateral de ícones: Início, Rotinas,
  Tarefas, Ativação, Voz, Programas e Agente. Configura o AEGIS sem mexer no código.
- **Rotinas**: frases que disparam uma sequência de ações de um catálogo fechado.
- **Tarefas agendadas**: rotina ou aviso falado, uma vez, todo dia ou em dias da semana.
- Palavras de ativação, voz, velocidade e sensibilidade do microfone valem **na hora**.
- **Programas próprios** por caminho de `.exe` (sem shell nem argumentos), que o Claude também
  passa a conhecer.
- Configuração validada, gravação atômica com backup, API protegida por token e Origin.
- Ícones Tabler 3.55.0 (MIT) verificados e copiados localmente. 123 testes.

## v3.1.1 (12/12/2026): Spotify conectado
Documentação: [[MUSICA_VOZ_AGENTE#Conectar o Spotify (uma vez, ~3 minutos)]]
- API do Spotify conectada (app "agentDesk") e testada no PC: tocar, volume, próxima, anterior,
  pausar, continuar, parar e "que música é essa".
- Busca mais esperta: pede 5 resultados e escolhe o que combina com o que foi falado (acerta
  "numb do lincoln park" → Numb, Linkin Park).
- A faixa toca dentro do álbum, para "próxima" e "anterior" funcionarem.
- Correções: respostas sem JSON do Spotify (próxima/pausar); tela de login sempre permite trocar
  de conta. 65 testes.

## v3.1 (11/12/2026): música, voz e agente de computador
Documentação: [[MUSICA_VOZ_AGENTE]]
- Música toca no **Spotify** (API oficial); "no navegador" toca o YouTube no Chrome.
- Controles por voz: próxima, anterior, continuar, volume, "que música é essa".
- Interface compacta (orbe + comandos executados, 440 × 680) e **modo mini** sempre por cima.
- Escuta: Whisper **large-v3-turbo** na GPU, captura com mais folga e ganho automático.
- **Agente de computador**: o Claude vê a tela e usa mouse/teclado, com confirmação por voz e
  parada por ESC, canto da tela ou clique no orbe.
- Correção do erro de certificado do yt-dlp. 63 testes.

## v3.0 (11/12/2026): interface web J.A.R.V.I.S.
Documentação: [[INTERFACE_WEB]]
- FastAPI + janela nativa pywebview, orbe 3D em Three.js reagindo à voz.
- Núcleo separado da interface (`aegis_nucleo.py`), WebSocket com token.

## v2.2 (11/12/2026): integração com o Claude
Documentação: [[INTEGRACAO_CLAUDE]], [[SEGURANCA_DEPENDENCIAS]]
- Claude como cérebro principal, Ollama (qwen3:8b) como reserva e modo offline.
- Login pela CLI `ant`; pausa automática sem créditos.
- Pasta organizada: `legado/`, `diagnostico/`, `docs/`. Primeiros testes automáticos.

## v2.1: GUI CustomTkinter + Ollama
Documentação antiga: `antigas/aegis2-1.html`
- Vosk para a palavra de ativação, faster-whisper, regras locais (NLU) e Ollama.

## v2.0: GUI com speech_recognition
- Reconhecimento de voz pelo `speech_recognition`, Gemini como reserva (`legado/aegis_v2_0.py`).

## v1.0: voz e terminal
- Versões só-voz e só-terminal, agente e ações v1.0 (`legado/`).

---

### Como registrar uma nova versão
1. Criar a nota da versão (ou atualizar a existente) nesta pasta.
2. Adicionar uma seção no topo deste histórico.
3. Atualizar `versao_atual` e a tabela em [[AEGIS - Início]].
