# Relatório de desenvolvimento: AEGIS OS (v2.2 → v3.2)

**Período:** 11/12/2026, 17:08 → 12/12/2026, ~04:30 (horário de Brasília)
**Escopo coberto:** avaliação do projeto legado, integração com o Claude, interface J.A.R.V.I.S.,
música/voz/agente de computador, documentação no Obsidian, API do Spotify e Painel de configuração.

> Documento de gestão, mantido **fora** da documentação técnica (`docs/`) de propósito.

---

## 1. Tempo de desenvolvimento

### Como foi medido

Os tempos saem dos horários registrados no histórico da sessão de desenvolvimento.

- **Tempo ativo:** soma dos intervalos entre eventos consecutivos menores que 15 minutos.
- **Pausas:** intervalos de 15 minutos ou mais (ex.: a criação do app no painel do Spotify pelo
  responsável), que **não** entram como tempo ativo.
- **Janela:** do primeiro ao último registro da fase, pausas incluídas.

### Por fase

| # | Fase | Janela | Tempo ativo | Entregas |
|---|---|---|---|---|
| 1 | Avaliação, legado, Claude, testes e interface v3.0 | 11/12 17:08 – 18:01 | **≈ 53 min** | Pasta organizada, Claude + Ollama de reserva, login `ant`, 1ª suíte de testes, interface web com orbe 3D |
| 2 | v3.1: música, voz e agente de computador | 11/12 18:20 – 18:45 | **≈ 25 min** | Spotify/YouTube, interface compacta, modo mini, Whisper large-v3-turbo, agente de computador |
| 3 | Documentação no Obsidian | 12/12 02:22 – 02:28 | **≈ 6 min** | Junction `docs` ↔ cofre, propriedades YAML, histórico de versões |
| 4 | Conexão com a API do Spotify | 12/12 02:52 – 03:37 | **≈ 7 min** (+ ~37 min de pausa para o app no painel do Spotify) | Login PKCE, busca com ranking, controles, testes reais |
| 5 | Painel de configuração v3.2 | 12/12 04:06 – ~04:30 | **≈ 20 min** | Escopo, design, 4 módulos novos, interface de 7 seções, 58 testes, docs |
| | **Total** | **≈ 11 h 20 min de janela** | **≈ 1 h 50 min ativos** | |

### Resultado em números

| Indicador | Início (v2.1 legado) | Fim (v3.2) |
|---|---|---|
| Testes automáticos | 0 | **123** (todos passando) |
| Autoteste do entendimento de comandos | — | 36/36 |
| Módulos Python principais | 1 arquivo monolítico | 15 módulos com papéis separados |
| Configuração do assistente | Fixa no código | **Painel visual**, validado, com backup |
| Notas de documentação versionadas | HTML solto | 7 notas no Obsidian (com índice e histórico de versões) |

---

## 2. Principais enfrentamentos

### 2.1 Certificados SSL no Windows

- **Problema:** o `pip` e depois o `yt-dlp` falhavam com `CERTIFICATE_VERIFY_FAILED`. O pacote de
  certificados do Python não tinha a raiz usada pela rede da máquina.
- **Solução:** exportar os certificados raiz do próprio Windows e juntar com o pacote `certifi`
  (`aegis_ssl.py`); no yt-dlp, usar a loja do Windows.
- **Decisão importante:** a verificação SSL **nunca foi desligada**, mesmo sendo o atalho mais rápido.

### 2.2 Verificação de fontes antes de instalar

- **Exigência:** nenhum pacote sem origem conferida.
- **Como foi atendida:** cada dependência foi conferida (mantenedor, repositório, licença, data de
  publicação) e os downloads diretos tiveram o hash comparado ao oficial: Three.js, Whisper turbo e
  ícones Tabler.
- **Redirecionamento inesperado:** o repositório do modelo Whisper redirecionava para outra
  organização no HuggingFace. O redirecionamento foi investigado e o hash SHA-256 conferido antes
  de aceitar o arquivo.
- **Regra dos 7 dias:** no Painel, a versão mais nova dos ícones (2 dias de publicada) foi
  descartada em favor de uma com 11 dias.

### 2.3 Precisão da escuta

- **Problema:** o Whisper `small` errava palavras com frequência.
- **Solução:** troca para o `large-v3-turbo` na GPU (RTX 4070 Ti SUPER), mais vocabulário de apoio,
  captura com mais folga e ganho automático.
- **Atrito no caminho:** sem `ffmpeg` na máquina, a decodificação de áudio dos testes foi feita pela
  própria biblioteca.

### 2.4 Spotify: conta, busca e restrições da API

- **Conta errada (403):** o login inicial foi feito numa conta que não estava cadastrada no app.
  A tela de autorização passou a sempre permitir trocar de conta (`show_dialog`), e o token foi refeito.
- **Busca:** pedindo só 1 resultado, a API devolvia a faixa errada ("numb do lincoln park" →
  "Autumn"). Passamos a buscar 5 e escolher por semelhança com o que foi falado.
- **Respostas sem JSON:** "próxima" e "pausar" devolvem texto puro e quebravam a leitura.
- **Música anterior (403 "Restriction violated"):** tocar uma faixa solta impede o "anterior".
  A faixa passou a tocar dentro do álbum.

### 2.5 Tamanho das capturas do agente de computador

- **Problema:** cada captura de tela em PNG tinha ~1,9 MB, o que estourava o limite de um pedido de
  25 rodadas.
- **Solução:** filtro PNG "Up" e redução de cores, chegando a ~650 KB sem perder legibilidade.

### 2.6 Ferramentas de desenvolvimento

- **Scripts de correção:** gerados via terminal, transformavam `\b` (expressões regulares) em
  caractere de controle. A correção passou a ser conferida depois de cada aplicação.
- **Contexto da sessão esgotado:** o histórico foi resumido algumas vezes. O trabalho seguiu sem
  perda graças à documentação e ao plano de tarefas sempre atualizados.
- **Créditos da API do Claude:** acabaram no meio da integração. O assistente passou a pausar o
  Claude sozinho e usar o Ollama local até os créditos voltarem.

### 2.7 Painel de configuração (v3.2)

- **Tirar valores fixos do código sem quebrar nada:**
  - palavras de ativação, voz, sensibilidade, motor e esforço passaram a ser lidos da configuração
    "ao vivo";
  - as variáveis de ambiente continuam com prioridade, para não alterar o comportamento de quem já
    usava.
- **Segurança de uma API local:** qualquer site aberto no PC poderia tentar chamar
  `127.0.0.1`. Toda rota exige token da sessão e recusa outra origem.
- **Rotinas seguras:**
  - só ações de um catálogo fechado;
  - programas próprios só por caminho de `.exe` existente, sem shell e sem argumentos;
  - sites só `https://`.
- **Falsos disparos:** uma frase de rotina dentro de um pedido maior ("explica o modo jogo do
  Windows") não pode disparar a rotina. O casamento exige frase quase exata, com tolerância a erro
  de transcrição.
- **Tarefas agendadas:**
  - sem disparo duplo no mesmo minuto;
  - sem execução atrasada quando o PC estava desligado, para evitar surpresas.
- **Testes isolados:** a primeira rodada de testes criou a configuração real do usuário com valores
  padrão. Os testes passaram a usar uma pasta temporária.
- **Achados da validação visual (no navegador):**
  - o navegador usava uma cópia antiga do JavaScript, o que também afetaria o usuário após
    atualizações (corrigido com revalidação obrigatória);
  - as mensagens de erro não diziam qual rotina/ação tinha o problema (agora dizem
    "Modo jogo · ação 5: escolha o programa");
  - a janela principal continuava mostrando "Sócrates" depois da troca da palavra de ativação
    (agora atualiza na hora).

---

## 3. Riscos e pendências em aberto

| Item | Situação |
|---|---|
| Abrir o Painel pela engrenagem na **janela nativa** e testar rotina por voz | Pendente de teste manual (validado no navegador e por testes automáticos) |
| Botão "Procurar" (seletor nativo de `.exe`) | Pendente de teste manual na janela nativa |
| Validação de palavra de ativação no vocabulário | Só com o AEGIS completo rodando; no modo de teste é aceita com aviso |
| Troca de fuso horário no meio do dia | Pode pular um disparo de tarefa (baixo impacto) |

---

**Vinicius Souza**
Analista de engenharia de software
12/12/2026
