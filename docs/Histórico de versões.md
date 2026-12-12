---
projeto: AEGIS
atualizado: 2026-12-12
tags: [aegis, versoes, changelog]
---

# Histórico de versões do AEGIS

Da mais nova para a mais antiga. Voltar ao [[AEGIS - Início]].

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
  Caucaia, Ceará), "Falar as notícias (G1)" (manchete mais recente de política, economia, mundo e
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
