---
projeto: AEGIS
versao_atual: "3.4"
atualizado: 2026-12-14
tags: [aegis, indice]
---

# AEGIS OS: início

Assistente pessoal por voz para Windows (palavra de ativação padrão: **"Sócrates"**, configurável no Painel).
Código em `C:\aegis`. Esta pasta do cofre **é** a pasta `C:\aegis\docs` (as duas são a mesma,
ligadas por um atalho do tipo *junction*): editar aqui ou lá dá no mesmo.

**Versão atual: 3.4**. Veja o [[Histórico de versões]].

## Documentação

| Nota | Versão | Assunto |
|---|---|---|
| [[AGENTE_AUTONOMO]] | 3.4 | Agente de vários passos, memória, pastas, pesquisa, modos, custo e reuso |
| [[PAINEL_CONFIGURACAO]] | 3.4 | Painel de configuração: rotinas, modos, tarefas, ativação, voz, áudio, programas, agente, monitor |
| [[MUSICA_VOZ_AGENTE]] | 3.1 | Spotify, interface compacta, modo mini, Whisper turbo, agente de computador, dicas J.A.R.V.I.S. |
| [[INTERFACE_WEB]] | 3.0 → 3.4 | Interface web com orbe 3D, tema escuro, tela cheia, atalho, arquitetura e segurança |
| [[INTEGRACAO_CLAUDE]] | 2.2 | Cérebro Claude + Ollama, organização da pasta, testes reais |
| [[SEGURANCA_DEPENDENCIAS]] | 2.2 → 3.4 | Como cada pacote, modelo e certificado foi verificado |
| [[PROPOSTA_GUI_JARVIS]] | 2.2 | Proposta original da interface J.A.R.V.I.S. (em `antigas/`) |

Documentos antigos em HTML ficam em `antigas/` (abrir pelo navegador):
`aegis2-1.html`, `contexto.html`, `documentacao_aegis.html`.

## Arquitetura em uma linha

Microfone → Vosk (ativação) → Whisper large-v3-turbo → regras locais, rotinas e modos (grátis) →
memória de respostas (grátis) → Claude (Ollama de reserva), ou o agente de vários passos para
pedidos maiores → ações (programas, Spotify, YouTube, pastas, pesquisa, agente de computador) → edge-tts.

## Como rodar

Pelo atalho **AEGIS** na área de trabalho ou no Menu Iniciar (sem terminal; o registro fica em
`logs\aegis.log`). Para criar os atalhos, uma vez:

```powershell
cd C:\aegis
powershell -ExecutionPolicy Bypass -File .\criar_atalhos.ps1
```

Ou pelo terminal:

```powershell
cd C:\aegis
.venv\Scripts\python.exe aegis_web.py
```

Testes: `.venv\Scripts\python.exe -m unittest discover -s tests -v` (366 testes).

## Pendências

- [x] Conectar a API do Spotify (12/12/2026, app "agentDesk") (passo a passo em [[MUSICA_VOZ_AGENTE#Conectar o Spotify (uma vez, ~3 minutos)]])
- [x] Primeiro teste real do agente de computador: "abre o Bloco de Notas e escreve olá, mundo"
- [x] Testar a voz na janela nativa com o microfone
- [ ] Abrir o Painel pela engrenagem na janela nativa e testar uma rotina falando ("Sócrates, modo jogo")
- [ ] Em tela cheia, clicar na engrenagem e conferir que a janela continua maximizada
- [ ] Criar uma rotina com "Bloquear a tela (Win+L)" e testar falando
- [ ] Conferir se a coluna de ícones (trilho de seções) aparece à esquerda do orbe na janela nativa
- [ ] Cadastrar um programa pelo botão "Procurar" (seletor nativo de arquivo)
- [ ] Plugar a webcam, escolhê-la em Painel > Áudio, testar e salvar
- [ ] Adicionar "Falar o clima", "Falar as notícias" e "Sugestão do momento" na rotina Boas Vindas
