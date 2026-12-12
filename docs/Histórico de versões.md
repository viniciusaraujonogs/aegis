---
projeto: AEGIS
atualizado: 2026-12-12
tags: [aegis, versoes, changelog]
---

# Histórico de versões do AEGIS

Da mais nova para a mais antiga. Voltar ao [[AEGIS - Início]].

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
