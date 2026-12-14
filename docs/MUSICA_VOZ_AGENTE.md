---
projeto: AEGIS
versao: "3.1"
atualizado: 2026-12-14
tags: [aegis, documentacao, v3-1]
---

# AEGIS v3.1: música, interface compacta, voz e agente de computador

Data: 11/12/2026. Testes automáticos: **63, todos passando** (`python -m unittest discover -s tests`).

---

## 1. Música

| Você diz | O que acontece |
|---|---|
| "toca Numb" / "toca Coldplay no Spotify" | Toca no **aplicativo do Spotify** do PC (API oficial) |
| "toca minhas curtidas" / "as músicas que eu curti" | Toca a sua lista de **Curtidas**, começando pelas mais recentes (v3.2.1) |
| "toca minhas curtidas no aleatório" / "embaralhadas" | Curtidas em ordem aleatória (sorteia entre as 200 mais recentes) |
| "toca lofi no navegador" / "no Chrome" / "no YouTube" | Abre o **Chrome já tocando** o 1º vídeo do YouTube |
| "pesquisa gatos no YouTube" | Abre a página de resultados (só pesquisa) |
| "próxima música", "volta a música", "continua a música" | Controle do Spotify |
| "volume 40", "coloca o volume em 40" | Volume do Spotify |
| "pausa a música" / "para a música" | Pausa o Spotify (e o player antigo, se estiver tocando) |
| "que música é essa?" | Diz o que está tocando |

Pedidos abertos ("coloca uma música animada pra treinar") vão para o Claude, que usa as mesmas
ferramentas (`tocar_musica`, `tocar_no_navegador`, `controlar_musica`).

> **Permissões pedidas ao Spotify:** ver e controlar o que está tocando e, desde a v3.2.1, **ler**
> suas Curtidas. O AEGIS nunca curte, remove ou altera nada na sua biblioteca. Quem conectou antes
> da v3.2.1 precisa refazer o login uma vez (`.venv\Scripts\python.exe aegis_spotify.py login`);
> o AEGIS avisa quando falta a permissão.

### Conectar o Spotify (uma vez, ~3 minutos)

A API do Spotify só controla a reprodução em contas **Premium**.

1. Entre em <https://developer.spotify.com/dashboard> com a sua conta e clique em **Create app**.
   - App name: `AEGIS` (qualquer nome) · Description: `assistente pessoal`
   - **Redirect URI:** `http://127.0.0.1:8888/callback` (exatamente assim; o Spotify não aceita `localhost`)
   - Marque **Web API** e aceite os termos do desenvolvedor (isso é com você).
2. Abra o app criado, vá em **Settings** e copie o **Client ID**. Não existe "client secret" no
   AEGIS: usamos o fluxo PKCE, feito para aplicativos de desktop.
3. No PowerShell, grave o Client ID (ele não é segredo, mas fica só no seu usuário do Windows):

   ```powershell
   [Environment]::SetEnvironmentVariable("AEGIS_SPOTIFY_CLIENT_ID", "COLE_O_CLIENT_ID_AQUI", "User")
   ```

4. Feche e abra o terminal e autorize (abre o navegador; o login é você quem faz, no site do Spotify):

   ```powershell
   .venv\Scripts\python.exe aegis_spotify.py login
   ```

5. Teste: `.venv\Scripts\python.exe aegis_spotify.py tocar numb linkin park`

O AEGIS pede só duas permissões: **ler** e **controlar** a reprodução. Não acessa playlists, perfil
nem e-mail. O token fica em `%USERPROFILE%\.aegis\spotify_token.json`; para desconectar, apague esse
arquivo e remova o app em <https://www.spotify.com/account/apps/>.

**Problemas comuns (vistos na primeira conexão, 12/12/2026):**
- *"The user is not registered for this application"*: a conta que clicou em "Concordar" não é a
  dona do app. Refaça o login (a tela sempre mostra "Não é você?") com a conta certa, ou adicione a
  outra conta em **User Management** no painel.
- Para refazer o login: apague `%USERPROFILE%\.aegis\spotify_token.json` e rode `aegis_spotify.py login`.

Enquanto o Spotify não estiver conectado, "toca X" abre a busca do Spotify e avisa que falta conectar.

---

## 2. Interface compacta e modo mini

- **Janela normal (496 × 680 desde a v3.3; 440 × 680 na v3.1):** só o orbe 3D e a lista de **comandos executados**. Cada comando
  mostra a hora, o que você disse, as ferramentas usadas (etiquetas amarelas) e a resposta.
- **Botões no topo:** microfone (ouvir agora, também `Ctrl+Espaço`) e **modo mini**.
- **Modo mini:** uma janela redonda de 132 px, sem borda, **sempre por cima**, no centro do topo da
  tela, só com o orbe reagindo à voz.
  - Clique: ouvir · Duplo clique ou `Esc`: volta para a janela normal · Arraste: move.
- Fechar a janela normal encerra o AEGIS.
- Removidos da tela: painel de hardware, relógio, caixa de texto e conversa central. O monitor de
  hardware deixou de rodar (economiza uma chamada ao `nvidia-smi` a cada 2 s).

Para testar no navegador comum: `python aegis_web.py --navegador` (o modo mini só existe na janela nativa).

---

## 3. Escuta: o que mudou

| Antes | Agora | Por quê |
|---|---|---|
| Whisper `small` | Whisper **large-v3-turbo** na GPU (o `small` continua como reserva na CPU) | Bem mais preciso em português; na RTX 4070 Ti SUPER carrega em ~3 s e responde rápido |
| Guardava 0,3 s antes da fala | Guarda **0,5 s** | Não corta a primeira sílaba |
| Parava após 0,9 s de silêncio | Para após **1,2 s** | Não corta a frase numa pausa para respirar |
| Volume do microfone cru | **Ganho automático** (até 8×, sem estourar) | Microfone baixo gera mais erros |
| Vocabulário de comandos | Vocabulário com Spotify, Chrome, volume, próxima música etc. | O Whisper "puxa" para palavras esperadas |
| VAD padrão | VAD com 0,7 s de silêncio mínimo e 0,4 s de folga | Menos cortes no meio da fala |

Teste com voz sintética, microfone fraco e ruído (mesmas frases nos dois modelos):

| Frase falada | small | large-v3-turbo |
|---|---|---|
| Abre o Chrome e coloca o volume em quarenta. | Abre o Chrome, **coloque** o volume em 40. | Abre o Chrome e coloca o volume em 40. |
| Pesquisa no YouTube como trocar a pasta térmica... | **Precisa** no YouTube como... | Pesquisa no YouTube como... |
| Sócrates, toca Numb do Linkin Park no Spotify. | toca **num delinque em parque** | toca **num do Lincoln Park** |

Nomes estrangeiros ainda podem sair errados, mas a busca do Spotify tolera ("num do Lincoln Park"
encontra a música). Se um nome errar sempre, adicione-o a `PROMPT_VOCAB` em `aegis_nucleo.py`.

**Dicas de ambiente que ajudam muito:** microfone a ~20 cm da boca; desligar o "aprimoramento de
áudio" do Windows se cortar a voz; falar depois que o orbe ficar verde.

Para voltar ao modelo antigo: variável de ambiente `AEGIS_WHISPER=small`.

---

## 4. Outros pacotes de voz (pesquisa)

Nada abaixo foi instalado. Qualquer instalação passa pela mesma verificação de origem.

### Fala (TTS)

| Opção | Local? | Português BR | Observação |
|---|---|---|---|
| **edge-tts** (atual) | Não (internet) | Ótimo (Antonio, Francisca, Thalita) | Grátis, natural, sem GPU. Continua sendo a melhor relação qualidade/esforço |
| **Kokoro** (82M) | Sim | Tem vozes pt-BR | Apache 2.0, roda mais rápido que tempo real até na CPU. Melhor candidato para **modo offline** |
| **Piper** | Sim | Tem voz pt-BR | O mais leve e rápido, porém mais robótico; licença do projeto atual é GPL |
| **XTTS v2** | Sim (GPU 4–6 GB) | Sim | Clona vozes a partir de uma amostra; licença **não comercial**. Só clone a sua própria voz ou uma voz que você tenha direito de usar |

Fontes: [comparativo Kokoro × Chatterbox × XTTS](https://localaimaster.com/blog/kokoro-vs-xtts-vs-chatterbox),
[Piper × Kokoro](https://www.promptquorum.com/pt/power-local-llm/piper-vs-kokoro-tts),
[TTS local com clonagem](https://www.promptquorum.com/pt/power-local-llm/local-tts-voice-cloning-piper-coqui-xtts),
[melhores modelos de TTS locais](https://localaimaster.com/blog/best-local-tts-models).
Um [artigo do STIL 2026](https://aclanthology.org/2026.stil-1.29.pdf) lembra que modelos neurais ainda
rendem menos em pt-BR do que em inglês: vale ouvir uma amostra antes de trocar.

### Transcrição (STT)

- **faster-whisper large-v3-turbo**: adotado (seção 3).
- **distil-whisper**: mais rápido, mas os modelos destilados são focados em inglês; não compensa para pt-BR.
- Serviços na nuvem (Azure, Google, Deepgram) são precisos, mas mandam todo áudio para fora e cobram
  por minuto; com a sua GPU, o Whisper local já é muito bom.

### Palavra de ativação

- **Vosk** (atual): funciona com "Sócrates" sem treinamento.
- **openWakeWord**: dá para treinar uma palavra própria, mas o treino depende de vozes sintéticas
  e não há suporte oficial confirmado para português; usuários relatam 50–60% de acerto ao adaptar
  ([fórum Aqara](https://forum.aqara.com/t/custom-wake-word-challenge-and-success-story/213968),
  [Home Assistant](https://www.home-assistant.io/voice_control/create_wake_word)).
- **Porcupine (Picovoice)**: muito preciso e com português, mas exige chave de acesso e conta.

Recomendação: manter Vosk + Whisper turbo + edge-tts agora; adicionar **Kokoro** como voz offline
se a internet cair (posso fazer isso quando quiser, com verificação do pacote antes).

---

## 5. Agente de computador (modo J.A.R.V.I.S.)

O Claude passa a **ver a tela e usar mouse e teclado** para fazer tarefas em qualquer programa.
Ele decide sozinho quando usar: pedidos como "abre o Bloco de Notas e escreve uma lista de
compras com arroz e feijão" ou "deixa o Windows no modo escuro" vão para a ferramenta
`usar_computador`. Música, programas e pesquisas continuam usando as ferramentas rápidas.

Implementado com o **computer toolset** oficial da API (`computer_toolset_20260801`), em
`aegis_computador.py`, **sem pacotes novos**: captura de tela, mouse e teclado usam a API do
Windows via `ctypes`.

### Como parar a qualquer momento

- Segure **ESC**, ou
- Jogue o **mouse no canto superior esquerdo** da tela, ou
- Clique no **orbe mini** (ele fica com borda vermelha enquanto o agente trabalha) ou no botão
  vermelho de parar.

Durante a tarefa a janela do AEGIS vira o orbe mini automaticamente, para não atrapalhar a tela.

### Travas de segurança

- **Confirmação por voz** antes de qualquer ação irreversível ou sensível: enviar mensagem ou
  e-mail, publicar, apagar, comprar, pagar, instalar, mudar configurações, aceitar termos. O AEGIS
  pergunta "Confirma, senhor? ..." e só segue com "sim", "pode", "confirmo". Silêncio, "não" ou
  qualquer resposta com negação contam como **não**.
- Nunca digita senhas, cartões ou documentos e não faz login por você.
- Atalhos bloqueados: bloquear a tela (`Win+L`), gerenciador de tarefas, `Ctrl+Alt+Del`.
  Vale para o agente de computador. Desde a v3.4 uma **rotina** pode bloquear a tela pela ação
  fechada "Bloquear a tela (Win+L)", que chama o bloqueio do Windows e não aperta teclas.
- Texto que aparece na tela (páginas, e-mails, pop-ups) é tratado como **dado**, nunca como ordem.
- Limites: 25 rodadas e 5 minutos por tarefa.

### Privacidade e custo

- Cada captura da tela vai para a Anthropic para o Claude enxergar. **Tudo o que estiver na tela
  vai junto**, inclusive notificações (por exemplo, prévias de mensagens do WhatsApp). Antes de
  tarefas longas, considere ativar o modo **Não perturbe** do Windows.
- Cada captura custa cerca de 1.200 tokens de entrada (imagem reduzida para 1280 × 720). Uma
  tarefa simples usa de 3 a 10 capturas.

### Teste realizado

Loop completo contra a **API real** com uma tela **simulada** (nenhum clique de verdade e nenhuma
captura da sua tela enviada): o Claude apertou a tecla Windows, esperou, tirou a captura e
respondeu em 11 s. Como o "menu" simulado era um painel em branco, ele disse que não podia
confirmar com certeza, em vez de inventar. Os testes automáticos cobrem lote de ações com falha,
confirmação negada, parada de emergência e o formato `toolset_name` exigido pela API.

**Primeiro uso real sugerido:** "Sócrates, abre o Bloco de Notas e escreve olá, mundo." Fique de
olho e lembre do ESC.

---

## 6. Dicas para o AEGIS ficar mais parecido com o J.A.R.V.I.S.

Em ordem de impacto:

1. **Responder enquanto pensa (streaming).** Hoje o AEGIS espera a resposta inteira do Claude e
   depois gera o áudio inteiro. Com streaming, ele começa a falar a primeira frase em menos de 1 s.
   É a mudança que mais dá a sensação de "assistente vivo".
2. **Interromper a fala ("barge-in").** Dizer "Sócrates" enquanto ele fala corta a fala e já
   escuta o novo pedido. Precisa de cancelamento de eco (fone de ouvido resolve na hora).
3. **Memória de longo prazo.** Um arquivo de preferências que o Claude lê e atualiza ("o senhor
   prefere rock enquanto programa", "a reunião de segunda é às 9h").
4. **Rotinas por voz.** "Modo jogo": fecha VS Code e Chrome, abre Discord e o jogo, ajusta volume.
   "Modo trabalho": abre VS Code, Spotify com playlist de foco, Não perturbe ligado. São listas
   fechadas de ações, sem risco.
5. **Proatividade.** Avisar sozinho quando a GPU passar de 85 °C, resumo do dia ao ligar o PC
   (clima, agenda), lembretes com hora marcada.
6. **Contexto da tela.** Saber qual janela está ativa ("fecha isso", "pesquisa o que está
   selecionado").
7. **Integrações somente leitura primeiro.** Agenda e e-mail (ler e resumir) antes de qualquer
   ação de envio, sempre com confirmação por voz.
8. **Casa inteligente.** Se tiver lâmpadas ou tomadas Wi-Fi, o Home Assistant tem API local e
   deixa o AEGIS controlar luzes sem nuvem.
9. **Voz offline (Kokoro)** para continuar falando sem internet.

Posso implementar qualquer um desses; os itens 1, 2 e 4 são os que mais mudam a experiência.

---

## 7. Arquivos alterados nesta versão

| Arquivo | Mudança |
|---|---|
| `aegis_spotify.py` (novo) | API oficial do Spotify com PKCE, busca, dispositivo do PC, controles |
| `aegis_computador.py` (novo) | Agente de computador, captura de tela, mouse e teclado via Windows |
| `aegis_ssl.py` (novo) | Pacote de certificados certifi + Windows |
| `aegis_acoes.py` | `tocar_musica` (Spotify), `tocar_no_navegador`, `controlar_musica`, correção SSL do yt-dlp |
| `aegis_nlu.py` | Rotas: Spotify, navegador, próxima/anterior/continuar/volume |
| `aegis_agente.py` | Ferramentas novas para o Claude e o prompt do sistema atualizado |
| `aegis_nucleo.py` | Whisper turbo, captura ajustada, confirmação por voz, parada do agente |
| `aegis_audio.py` | `normalizar()` (ganho automático) |
| `aegis_web.py` | Janelas normal (440 × 680) e mini, ação `parar_agente`, mini automático durante o agente |
| `web/*` | Interface compacta: orbe + comandos executados, modo mini, botão de parar |
| `tests/test_novos.py` (novo) | 24 testes das funções novas |
