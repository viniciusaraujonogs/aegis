---
projeto: AEGIS
versao: "3.4"
atualizado: 2026-12-14
status: implementado
tags: [aegis, documentacao, v3-2, v3-3, v3-4, painel, escopo]
---

# Painel de configuração do AEGIS (v3.2 → v3.4): escopo, arquitetura e uso

Voltar ao [[AEGIS - Início]] · [[Histórico de versões]]

## Como usar

1. Abra o AEGIS normalmente e clique na **engrenagem** no topo da janela. O Painel abre na
   mesma janela, à direita do orbe (desde a v3.3). Com a janela maximizada, a engrenagem só mostra
   ou esconde o Painel, sem mudar o tamanho. No modo navegador ele abre numa aba.
2. Escolha a seção no menu da esquerda, altere o que quiser e clique em **Salvar** (ou Ctrl+S).
   Se algo estiver errado, o Painel diz o quê e onde (ex.: "Modo jogo · ação 5: escolha o
   programa") e nada é gravado.
3. As mudanças valem **na hora**, sem reiniciar: nova palavra de ativação, voz, sensibilidade,
   rotinas, tarefas e programas.

Exemplos prontos: as rotinas "Modo jogo" e "Modo trabalho" já vêm criadas, **desligadas**. Ative
uma, salve e diga "Sócrates, modo jogo". O botão **Testar** roda a rotina salva sem precisar falar.

A configuração fica em `C:\aegis\config\aegis.json` (com cópia `aegis.json.bak` da versão anterior).
Dá para fazer backup copiando esse arquivo. Não precisa editar à mão.

## 1. Objetivo

Configurar o AEGIS **pela interface**, sem editar código: rotinas, tarefas agendadas, palavras de
ativação, voz, programas e regras do agente. Tudo fica num arquivo de configuração validado; o
código passa a **ler** esse arquivo em vez de ter valores fixos.

## 2. Escopo

### Dentro (v3.2 → v3.4)

| Seção (ícone) | O que dá para fazer |
|---|---|
| **Início** (casa) | Estado do AEGIS, cérebro em uso, atalhos para as seções |
| **Rotinas** (camadas) | Criar sequências de ações disparadas por frases ("hora de dormir"). Ações de um **catálogo fechado** (16): abrir/fechar programa, tocar no Spotify, tocar no YouTube (Chrome), volume do Spotify, pausar/continuar/próxima/parar música, falar uma frase, abrir site, esperar, falar o clima, falar as notícias (G1), sugestão do momento e **bloquear a tela (Win+L)** (v3.4). Janelas abertas pela rotina ficam lado a lado. Botão "Testar" (atenção: o teste do bloqueio bloqueia a tela de verdade) |
| **Modos** (v3.4) | Perfis de ambiente: "modo foco", "modo trabalho", "modo estudo", "modo jogo". Abrem programas, ajustam volumes, podem fechar o que atrapalha (com confirmação por voz) e definem os avisos (normais, discretos ou silenciosos). "Sair do modo" desfaz. Detalhes em [[AGENTE_AUTONOMO#Modos de contexto (etapa 5)]] |
| **Tarefas** (relógio) | Agendar uma rotina ou um aviso falado: uma vez, todo dia ou dias da semana, em um horário |
| **Ativação** (microfone) | Adicionar/remover palavras de ativação, com validação contra o vocabulário do Vosk |
| **Voz** (onda sonora) | Voz da fala (vozes pt-BR do edge-tts), velocidade, botão "ouvir exemplo", sensibilidade do microfone |
| **Programas** (grade) | Ver o catálogo de programas e adicionar novos escolhendo o executável (.exe) |
| **Áudio** (fone) — v3.3 | Escolher o **microfone** e a **saída** de som entre os dispositivos do Windows, testar o microfone (nível em 2 s), nível ao vivo do microfone em uso, tocar frase de teste na saída |
| **Monitor** (atividade) — v3.3 | CPU, RAM e GPU ao vivo (atualiza a cada 2 s, últimos 2 minutos em gráfico), VRAM, temperatura da GPU e memória usada pelo AEGIS |
| **Agente** (escudo) | Motor (automático/Claude/Ollama), esforço, ligar/desligar o agente de computador, limites. Desde a v3.4: gasto de hoje e do mês, quanto a memória de respostas economizou e o **orçamento mensal** do Claude (0 = sem limite) |

### Fora (agora)

- Comandos de terminal ou scripts livres numa rotina (risco de segurança: só catálogo fechado).
- Editor visual de fluxos com condições ("se... então"). Pode vir depois.
- Sincronizar configuração entre computadores.
- Integrações novas (agenda, e-mail, casa inteligente): ficam no roadmap J.A.R.V.I.S.

## 3. Arquitetura

```
web/painel.html + painel.js + painel.css   (janela "Painel", menu lateral esquerdo)
        │  REST /api/... (token no cabeçalho + checagem de Origin)
        ▼
aegis_web.py  ──►  aegis_config.py  ──►  config/aegis.json   (validado com pydantic,
        │                │                                     gravação atômica, backup)
        │                └─ eventos "config" pelo WebSocket (janela principal atualiza)
        ▼
aegis_nucleo.py   lê a configuração "ao vivo":
   • palavras de ativação → recarregadas sem reiniciar
   • voz/velocidade/sensibilidade → próxima fala/escuta
   • rotinas → aegis_rotinas.py (casamento de frase antes das regras e do Claude)
   • tarefas → agendador (thread leve, checa a cada 15 s) → fila do núcleo
```

**Por que um arquivo JSON e não um banco:** poucos dados, fácil de copiar/guardar, legível e
versionável. Validação forte evita arquivo quebrado derrubar o AEGIS.

### Modelo de dados (resumo)

```json
{
  "versao": 1,
  "ativacao": {"palavras": ["sócrates", "socrates"]},
  "voz": {"voz": "pt-BR-AntonioNeural", "velocidade": 0, "sensibilidade": 350},
  "agente": {"motor": "auto", "esforco": "low", "computador": true},
  "programas": [{"id": "discord", "nome": "Discord", "caminho": "C:\\...\\Discord.exe"}],
  "rotinas": [{"id": "modo-jogo", "nome": "Modo jogo", "ativa": true,
               "frases": ["modo jogo", "hora de jogar"],
               "acoes": [{"tipo": "fechar_programa", "alvo": "vscode"},
                         {"tipo": "abrir_programa", "alvo": "valorant"},
                         {"tipo": "volume", "valor": 40},
                         {"tipo": "falar", "texto": "Bom jogo, senhor."}]}],
  "tarefas": [{"id": "bom-dia", "nome": "Bom dia", "ativa": true, "rotina": "modo-trabalho",
               "quando": {"tipo": "semanal", "hora": "08:30", "dias": [0, 1, 2, 3, 4]}}]
}
```

## 4. Riscos mapeados

| Risco | Tipo | Tratamento |
|---|---|---|
| Arquivo corrompido (queda de energia no meio da gravação) | Confiabilidade | Gravação atômica (arquivo temporário + troca), backup `.bak`, volta ao padrão se inválido |
| Painel e núcleo mexendo na configuração ao mesmo tempo | Concorrência | Trava na gravação; leitura de cópia imutável em memória |
| Rotina abrindo algo perigoso | Segurança | Catálogo fechado de ações; programas só por caminho de `.exe` existente, sem shell e sem argumentos |
| Outro site no PC chamando a API local | Segurança | Token por sessão no cabeçalho + checagem de Origin (igual ao WebSocket) |
| Palavra de ativação que o Vosk não conhece (nunca dispara) ou muito comum (dispara toda hora) | Utilidade | Validação no vocabulário; aviso para palavras curtas/comuns ("ok", "sim") |
| Frase de rotina conflitando com comando existente ("abre o chrome") | Utilidade | Rotina tem prioridade só com casamento quase exato; painel avisa conflito com outra rotina |
| Tarefa no horário em que o AEGIS está ocupado falando/ouvindo | Utilidade | Tarefa entra na fila do núcleo e roda em seguida |
| PC desligado no horário da tarefa | Utilidade | Não executa atrasado (evita surpresa); registra "perdida" no histórico |
| Rotina disparando duas vezes no mesmo minuto | Correção | Registro do último disparo por tarefa |
| Memória: segunda janela WebView2 (~80–120 MB) | Desempenho | Painel criado só quando aberto e destruído ao fechar |
| Agendador gastando CPU | Desempenho | Thread dormindo 15 s entre checagens (custo desprezível) |
| Microfone do headset disputado com o Discord | Utilidade | Escolha do microfone no Painel (ex.: o da webcam); o AEGIS abre em modo **compartilhado** (WASAPI), então nem o mesmo microfone dá conflito |
| Microfone escolhido desplugado | Confiabilidade | Usa o padrão do Windows e avisa; ao salvar de novo, relê os dispositivos (microfone recém-plugado aparece) |
| Taxa do microfone diferente de 16 kHz (webcams usam 44,1/48 kHz) | Correção | Conversão automática do WASAPI; MME como reserva |
| Listar dispositivos derrubando o microfone em uso | Confiabilidade | A lista é lida num processo separado; o PortAudio só é reiniciado com o microfone fechado, na troca |
| Monitor gastando CPU/GPU | Desempenho | Só mede com a aba aberta; `nvidia-smi` no máximo a cada 1,5 s, mesmo com várias janelas |
| Rotina mexendo em janelas de outros programas | Segurança | Só posiciona as janelas dos programas que a própria rotina abriu (pelo nome do processo); nada é fechado nem clicado; jogos ficam de fora |
| Tela de carregamento confundida com a janela (ex.: Discord atualizando) | Correção | Janelas menores que 420×320 são ignoradas; espera até 20 s em segundo plano, sem atrasar a fala |
| Clima/notícias sem internet ou fora do ar | Confiabilidade | Frase curta de aviso; a rotina continua; a sugestão usa só a hora |
| Privacidade nas consultas de clima e notícias | Segurança | Só o nome da cidade vai ao Open-Meteo; nada vai ao G1; sem chave de API |
| Feed grande ou compactado (o G1 às vezes manda gzip sem pedir) | Segurança | Leitura limitada a 2 MB e descompressão com teto de 8 MB |
| Recarregar o Vosk a cada mudança | Desempenho | Só o reconhecedor é recriado (milissegundos); o modelo fica carregado |

## 5. Testes (implementados: `tests/test_painel.py`, 58 testes)

- **Configuração:** padrão quando não existe, validação (campos, limites, ids repetidos),
  gravação atômica, recuperação de arquivo corrompido, migração de versão.
- **Rotinas:** casamento de frases (com erro de transcrição, sem falso positivo), execução de cada
  tipo de ação (com mocks), ação inválida não executa nada.
- **Tarefas:** cálculo do próximo horário, dias da semana, "uma vez", sem disparo duplo, tarefa
  perdida não roda atrasada.
- **Ativação:** palavra fora do vocabulário recusada; troca recarrega o reconhecedor.
- **API:** sem token → 401; outro Origin → 403; dados inválidos → 422 com mensagem; salvar e ler.
- **Interface:** navegação pelo menu, criar/editar/excluir rotina, mensagens de erro, teclado.
  Conferido no navegador embutido: as 7 seções, salvar com erro (mensagem com local) e salvar
  certo, tarefa semanal com próximo horário, e a janela principal trocando "Diga “Jarvis”" na
  hora em que a palavra foi salva no Painel.
- **Desempenho:** 50 tarefas checadas 1000 vezes em menos de 1 s; 100 leituras da configuração
  sem tocar o disco (cache por data de modificação).

## 6. Arquivos

| Arquivo | Papel |
|---|---|
| `aegis_config.py` | Modelos (pydantic), padrão, leitura com cache, gravação atômica, backup, erros legíveis |
| `aegis_rotinas.py` | Casamento de frases e execução do catálogo fechado de ações |
| `aegis_tarefas.py` | Agendador (15 s), próximo horário, sem disparo duplo nem atrasado |
| `aegis_painel_api.py` | API REST `/api/...` com token e checagem de Origin |
| `web/painel.html`, `painel.css`, `painel.js` | Interface (sem frameworks; texto do usuário só por `textContent`) |
| `aegis_dispositivos.py` | Listar, abrir e testar microfones (WASAPI compartilhado, 16 kHz); escolher a saída no VLC (v3.3) |
| `aegis_janelas.py` | Rotina com 2+ programas: espera as janelas aparecerem (até 20 s) e as põe lado a lado (v3.3) |
| `aegis_informacoes.py` | Ações de rotina de clima (Open-Meteo), notícias (RSS do G1) e sugestão do momento (v3.3) |
| `aegis_sistema.py` | Leituras de CPU, RAM e GPU para a aba Monitor (v3.3) |
| `web/vendor/tabler/` | 43 ícones Tabler (MIT) copiados para um único arquivo, sem nada externo |

Variáveis de ambiente continuam valendo e **têm prioridade** sobre o Painel (uso avançado):
`AEGIS_MOTOR`, `AEGIS_CLAUDE_EFFORT`, `AEGIS_WHISPER`.

## 7. Problemas conhecidos e próximos passos

- Desde a v3.3 o Painel fica **na mesma janela** do orbe (à direita, num `iframe` da mesma origem,
  carregado só na primeira abertura). A engrenagem mostra/oculta e, com a janela pequena, ela vai de
  496×680 para 1340×760 e volta. Maximizada ou já larga, a janela não muda de tamanho (v3.4): antes,
  o redimensionamento tirava o AEGIS da tela cheia a cada clique. Em telas grandes a coluna do
  orbe ocupa 30% da largura (440 a 600 px) e o Painel cresce com zoom (1,12 a 1,25). Janela estreita (< 860 px) com o Painel aberto mostra só o Painel.

- A saída escolhida vale para a voz do AEGIS (e o player antigo). O **Spotify** usa a saída
  configurada dentro do próprio aplicativo do Spotify.
- Um microfone plugado com o AEGIS aberto aparece na lista na hora; para o AEGIS passar a usá-lo,
  basta salvar a escolha.

- A validação de palavra de ativação no vocabulário só funciona com o AEGIS completo rodando
  (no modo `--sem-nucleo` a palavra é aceita com aviso).
- Tarefas usam o relógio do Windows; trocar o fuso no meio do dia pode pular um disparo.
- Ideias para depois: condições nas rotinas ("se for depois das 22h…"), histórico de execuções,
  importar/exportar rotinas.
