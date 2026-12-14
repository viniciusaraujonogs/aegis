---
projeto: AEGIS
versao: "3.4"
atualizado: 2026-12-14
tags: [aegis, documentacao, v3-0, v3-4]
---

# Interface web estilo J.A.R.V.I.S. (v3.0, atualizada na v3.4)

Implementada em 11/12/2026 a partir da proposta em `docs/antigas/PROPOSTA_GUI_JARVIS.md`.

## Como abrir

Sem terminal (v3.4): pelo atalho **AEGIS** na área de trabalho ou no Menu Iniciar. Ele roda o
`AEGIS.pyw` no `pythonw` do `.venv` (sem console). O que iria para o terminal vai para
`logs\aegis.log` (a execução anterior fica em `logs\aegis.anterior.log`; a pasta está fora do
git porque guarda os pedidos). Se o AEGIS já estiver aberto, aparece o aviso "O AEGIS já está
aberto."; se der erro, uma mensagem com o caminho do registro. Os atalhos são criados uma vez
com `criar_atalhos.ps1`.

Pelo terminal:

```powershell
.venv\Scripts\python.exe aegis_web.py               # janela nativa (recomendado)
.venv\Scripts\python.exe aegis_web.py --navegador   # no navegador padrão
.venv\Scripts\python.exe aegis_web.py --sem-nucleo  # só o visual, sem microfone e sem cérebro
```

A interface clássica continua disponível: `.venv\Scripts\python.exe aegis_gui.py`.

## Arquitetura

```
aegis_nucleo.py   microfone, palavra de ativação, Whisper, cérebro (NLU + Claude/Ollama), fala
      │ eventos: status · log · voce · fala · nivel
      ▼
aegis_web.py      FastAPI em 127.0.0.1:8765, WebSocket /ws com token, monitor de hardware
      │                                     ▲ comandos: ouvir · texto · parar_musica
      ▼                                     │
web/              index.html · estilo.css · app.js · orbe.js · vendor/three.*.js
      ▲
pywebview         janela nativa (WebView2 do Windows)
```

- **`aegis_nucleo.py` (novo):** toda a lógica que antes estava presa à janela Tk. As duas interfaces usam o mesmo núcleo.
- **`aegis_gui.py`:** reescrito como uma "casca" fina sobre o núcleo. Visual e botões continuam iguais.

## O que a tela mostra

| Área | Conteúdo |
|---|---|
| Centro | **Orbe 3D** de 2.600 partículas com anéis de HUD. Desde a v3.4 é **branco neon** e ganha só um tom por estado: branco aguardando (anéis gelo), branco esverdeado ouvindo, branco azulado pensando, branco avermelhado falando. A palavra do estado também aparece. Ele pulsa com o volume real do microfone. Não há mais bipe antes de ouvir: o orbe esverdeado avisa a hora de falar |
| Abaixo do orbe | O que você disse e a resposta do AEGIS, com efeito de digitação |
| Esquerda | CPU, memória, GPU, VRAM e temperatura (atualizados a cada 2 s) e cartões das **ferramentas** usadas pelo Claude/Ollama |
| Direita | Feed de atividade (logs coloridos) |
| Rodapé | **Ouvir** (ou `Ctrl+Espaço`), campo para **digitar comandos** (atalho `/`) e **Parar música** |
| Topo | Cérebro em uso (Claude ou Ollama), estado da conexão e relógio |

A interface se adapta à largura da janela (mínimo de 360×520). Desde a v3.4 o fundo é preto com
neon e, em telas grandes, o trilho, o topo, o histórico e o rótulo do estado crescem com zoom
(1,15 a partir de 1500 px de largura, 1,3 em 1920×1080). O canvas do orbe não usa zoom, para não
borrar: só ganha área (cerca de 2/3 da coluna; o histórico fica com o resto). Quem prefere menos animação (opção de acessibilidade do Windows) recebe o orbe parado.

## Segurança

- O servidor escuta **só em 127.0.0.1**, ou seja, não fica acessível na rede.
- O WebSocket exige um **token aleatório gerado a cada execução** e recusa conexões vindas de outros sites. Uma página maliciosa aberta no navegador não consegue mandar comandos ao AEGIS. Isso foi testado.
- A documentação automática do FastAPI (`/docs`) está desligada.
- Comandos digitados têm limite de 500 caracteres.

## Testes

Arquivo `tests/test_web.py`, com 12 testes:
- servidor: arquivos servidos, `/docs` desligado, token exigido, origem estrangeira recusada, comandos chegando ao núcleo, histórico;
- núcleo: sequência de eventos, erro no cérebro não derruba nada, comando digitado não se perde, nível do microfone, texto vazio ignorado.

O visual foi conferido no navegador em 1280×800 e 960×680, simulando os estados. A **janela pywebview e o fluxo de voz completo** precisam ser testados por você. O WebView2 158 já está instalado.

## Próximos passos possíveis

- ~~Ícone e atalho na área de trabalho.~~ Feito na v3.4.
- Instalador `.exe` (PyInstaller + Inno Setup), com as fontes verificadas antes.
- Iniciar com o Windows (bandeja do sistema).
- Volume real da voz do AEGIS no orbe (hoje a cadência da fala é simulada).
- Histórico de conversas persistente.
