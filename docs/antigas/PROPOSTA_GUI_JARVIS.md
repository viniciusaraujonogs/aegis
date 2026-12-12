# Proposta: nova interface do AEGIS no estilo J.A.R.V.I.S.

**Status:** proposta, ainda não implementada. Ela depende da sua aprovação, porque instala pacotes novos.

## 1. Projetos avaliados

| Projeto | Licença | Pontos fortes | Por que não usar como está |
|---|---|---|---|
| [ethanplusai/jarvis](https://github.com/ethanplusai/jarvis) (~1,1 mil estrelas) | Uso pessoal e não comercial | Orbe de partículas em Three.js que reage à voz, painel moderno, FastAPI + WebSocket, usa Claude | **Só roda no macOS** (AppleScript), usa o reconhecimento de voz do Chrome e roda o Claude Code com `--dangerously-skip-permissions`, ou seja, com permissão total na máquina |
| [PanPenek/JarvisAi](https://github.com/PanPenek/JarvisAi) | MIT | **Feito para Windows**, FastAPI + WebSocket, HUD com "reator arc", painel de ferramentas, faster-whisper | Pequeno (25 estrelas, 4 commits) e marcado como *depreciado*. A interface é um único `index.html`. Usa Ollama/OpenAI, sem Claude |
| [cam-hm/jarvis](https://github.com/cam-hm/jarvis), [32mill/jarvis](https://github.com/32mill/jarvis) | Não verificada | FastAPI + WebSocket, áudio em streaming | Não avaliados a fundo |

## 2. Recomendação

**Não copiar nenhum projeto inteiro.** O backend do AEGIS (voz, regras, agente e segurança) já está mais maduro que o desses projetos. O que vale aproveitar é a **arquitetura** e as **ideias visuais**:

- do PanPenek (MIT, Windows): servidor **FastAPI + WebSocket** servindo a interface, além do padrão de "painel de ferramentas" e "feed de eventos";
- do ethanplusai: a **ideia** do orbe 3D que reage à voz. O código será escrito do zero, sem copiar o deles, para não depender da licença.

```
┌──────────── janela nativa (pywebview) ────────────┐
│  Frontend web (HTML/CSS/JS + Three.js)            │
│   • orbe 3D (dormindo/ouvindo/pensando/falando)   │
│   • transcrição em tempo real e resposta digitada │
│   • painel: CPU/GPU/RAM, ferramentas usadas, logs │
│   • campo de texto (comando sem voz)              │
└──────────────▲───────────────────────┬────────────┘
               │ WebSocket (JSON)      │
┌──────────────┴───────────────────────▼────────────┐
│  aegis_servidor.py (FastAPI)                      │
│  aegis_nucleo.py  ← laço de áudio extraído da GUI │
│  aegis_nlu / aegis_agente / aegis_claude (iguais) │
└───────────────────────────────────────────────────┘
```

## 3. O que precisa mudar

| Item | Mudança |
|---|---|
| `aegis_gui.py` | Separar o **núcleo** (laço de áudio, máquina de estados, transcrição e fala) da interface Tk. Hoje ele já manda tudo por fila (`self.ui(...)`), então a troca é simples: a fila passa a publicar eventos no WebSocket |
| Novo `aegis_nucleo.py` | Núcleo sem interface, que emite eventos `{tipo: "status" \| "log" \| "voce" \| "fala" \| "ferramenta" \| "nivel_audio" \| "hardware"}` |
| Novo `aegis_servidor.py` | FastAPI: serve o `web/` e o `/ws`, recebe comandos de texto e botões (ouvir, parar música) |
| Novo `web/` | `index.html`, `estilo.css`, `orbe.js` (Three.js), `app.js` (WebSocket). Sem etapa de build, o que dispensa o Node.js |
| `aegis_agente.py` | Emitir um evento a cada ferramenta usada, para ela aparecer no painel |
| Áudio | O nível do microfone (RMS) é enviado cerca de 20 vezes por segundo para o orbe pulsar com a voz |
| Mantido | Vosk, Whisper, edge-tts, regras, Claude e Ollama não mudam. A GUI Tk antiga continua funcionando como alternativa |

**Pacotes novos (precisam de autorização para baixar):** `fastapi`, `uvicorn`, `pywebview`. O Three.js pode ser servido de um arquivo local ou de CDN.

## 4. Etapas sugeridas

1. Extrair o `aegis_nucleo.py` e manter a GUI Tk funcionando por cima dele, com os testes passando.
2. Criar o servidor e o WebSocket, com uma página simples que mostra os logs.
3. Criar o visual: orbe, painel e tema HUD (ciano `#00ffcc` sobre azul escuro, que já é a paleta do AEGIS).
4. Abrir em janela nativa com pywebview e criar um atalho na área de trabalho.
