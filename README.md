# AEGIS OS

Assistente pessoal por voz para Windows (palavra de ativação: **"Sócrates"**).

```
Microfone → Vosk (palavra de ativação) → Whisper (transcrição)
   → aegis_nlu: regras locais (0 ms, sem IA)
   → se não entendeu: aegis_agente → Claude (nuvem) ─┐
                                    → Ollama (local) ←┘ reserva / offline
   → aegis_acoes (programas, Spotify, YouTube no Chrome) → edge-tts (fala)
   → aegis_computador (Claude vê a tela e usa mouse/teclado, com confirmação por voz)
```

## Estrutura

| Caminho | Função |
|---|---|
| `aegis_web.py` | **Interface nova** estilo J.A.R.V.I.S. (FastAPI + janela pywebview) — **ponto de entrada** |
| `aegis_gui.py` | Interface clássica (CustomTkinter), alternativa leve |
| `aegis_nucleo.py` | Núcleo sem interface: microfone, transcrição, cérebro e fala |
| `aegis_nlu.py` | Entendimento de comandos por regras + classificador local |
| `aegis_agente.py` | Agente com ferramentas (Claude e Ollama) + navegador Playwright |
| `aegis_claude.py` | Configuração e chamadas ao Claude |
| `aegis_acoes.py` | Ações no sistema (listas fechadas de programas) |
| `aegis_audio.py` | Detecção de fim de fala e ganho do microfone |
| `aegis_spotify.py` | Controle do Spotify pela API oficial (tocar, pausar, pular, volume) |
| `aegis_computador.py` | Agente de uso do computador (modo J.A.R.V.I.S.) |
| `aegis_config.py` | Configuração editável pelo Painel (`config/aegis.json`, validada, com backup) |
| `aegis_rotinas.py` / `aegis_tarefas.py` | Rotinas por frase e agendador de tarefas |
| `aegis_modos.py` / `aegis_volume.py` | Modos de contexto (Trabalho, Estudo, Foco, Jogo): ativar e desfazer; volume do Windows |
| `aegis_dispositivos.py` / `aegis_sistema.py` / `aegis_janelas.py` / `aegis_informacoes.py` | Microfone e saída escolhidos no Painel; leituras de CPU, RAM e GPU; janelas lado a lado; clima, notícias e sugestões nas rotinas |
| `aegis_painel_api.py` | API do Painel de configuração (token + Origin) |
| `aegis_ssl.py` | Certificados do Windows para downloads (corrige CERTIFICATE_VERIFY_FAILED) |
| `modelos/` | Whisper large-v3-turbo (baixado e conferido por SHA-256; fora do git) |
| `web/` | Interface (orbe 3D) e Painel de configuração (`painel.html`) |
| `config/` | Sua configuração (criada sozinha; fora do git) |
| `tests/` | 366 testes automáticos (sem microfone, sem GPU, sem gastar API) |
| `diagnostico/` | Scripts manuais de hardware (GPU, microfone, palavra de ativação) |
| `docs/` | Documentação |
| `legado/` | Versões antigas, só para consulta |

## Como rodar

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
# credencial do Claude: ver docs/INTEGRACAO_CLAUDE.md (sem ela, usa o Ollama)
.venv\Scripts\python.exe aegis_web.py
```

Sem terminal: crie os atalhos "AEGIS" (área de trabalho e Menu Iniciar) uma vez e abra por eles.
O registro de cada execução fica em `logs\aegis.log`.

```powershell
powershell -ExecutionPolicy Bypass -File .\criar_atalhos.ps1
```

Testes:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Documentação

- [docs/AEGIS - Início.md](docs/AEGIS%20-%20In%C3%ADcio.md): índice e [histórico de versões](docs/Hist%C3%B3rico%20de%20vers%C3%B5es.md) (a pasta docs é o cofre do Obsidian)
- [docs/INTEGRACAO_CLAUDE.md](docs/INTEGRACAO_CLAUDE.md): cérebro Claude + Ollama, organização da pasta
- [docs/INTERFACE_WEB.md](docs/INTERFACE_WEB.md): nova interface, arquitetura e segurança
- [docs/PAINEL_CONFIGURACAO.md](docs/PAINEL_CONFIGURACAO.md): v3.2: Painel de configuração (rotinas, tarefas, ativação, voz, áudio, programas, agente, monitor)
- [docs/MUSICA_VOZ_AGENTE.md](docs/MUSICA_VOZ_AGENTE.md): v3.1: Spotify, interface compacta, modo mini, voz, agente de computador e dicas J.A.R.V.I.S.
- [docs/SEGURANCA_DEPENDENCIAS.md](docs/SEGURANCA_DEPENDENCIAS.md): como os pacotes instalados foram verificados

## Licença

MIT. Veja [LICENSE](LICENSE). Os ícones Tabler (`web/vendor/tabler/`) e o Three.js (`web/vendor/`) mantêm as próprias licenças MIT.
