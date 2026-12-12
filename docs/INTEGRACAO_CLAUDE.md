---
projeto: AEGIS
versao: "2.2"
atualizado: 2026-12-12
tags: [aegis, documentacao, v2-2]
---

# Integração do Claude no AEGIS: o que foi feito

**Data:** 11/12/2026

## 1. Organização da pasta

| Antes (raiz) | Agora |
|---|---|
| `aegis_v2_0.py`, `aegis_voz.py`, `aegis_cli.py`, `aegis_agente1_0.py`, `aegis_acoes1_0.py`, `aegis_memory_clitestes.json` | `legado/` |
| `bateria_testes.py`, `teste_chat.py`, `teste_ferramentas.py`, `teste_navegador.py`, `teste_seguranca.py` (usavam a v1.0) | `legado/testes/` |
| `aegis2-1.html`, `contexto.html`, `documentacao_aegis.html` | `docs/antigas/` |
| `teste_gpu.py`, `teste_voz.py`, `teste_wake_word.py`, `teste_roteador.py` | `diagnostico/` (rode a partir da raiz) |
| `site_malicioso.html` (página de teste de prompt injection) | `tests/` |
| `__pycache__/` | removido (é gerado de novo sozinho) |

Também foram criados:
- `legado/README.md`, que explica cada arquivo antigo;
- cópias de segurança das versões anteriores à integração: `legado/*_antes_claude.py`;
- `.gitignore`, que deixa de fora `.venv`, o perfil do Chrome (que tem cookies e sessões), o modelo Vosk e os áudios temporários;
- um `requirements.txt` completo. Antes faltavam `faster-whisper`, `vosk`, `customtkinter`, `edge-tts`, `sounddevice` e `numpy`. O `google-genai` saiu porque só o legado usava.

## 2. Como o cérebro decide agora

```
pedido de voz
 ├─ regra local entendeu? (abrir app, música, status…) ──► executa na hora, sem IA
 └─ não entendeu
     ├─ Claude disponível ──► agente Claude (todas as ferramentas, até 10 passos)
     │                          └─ erro de rede/API ──► Ollama (reserva)
     └─ sem Claude ──► comportamento antigo: classificador Ollama ──► agente Ollama
```

O que mudou em relação à versão anterior:

- **Uma chamada em vez de duas.** Com o Claude, um pedido aberto vai direto ao agente, sem passar antes pelo classificador. Pela minha estimativa, isso reduz bastante a latência.
- **Roteamento em dobro eliminado.** Antes, a GUI chamava `motor.processar`, que rodava a `rotear_local` de novo. Agora chama `motor.agente_web`.
- **Novas ferramentas no agente:** `abrir_programa` (com lista fechada em `aegis_acoes.PROGRAMAS`), `tocar_musica` e `status_pc`. Com elas o agente cobre tudo o que as regras cobrem.
- **Modo offline preservado.** Sem internet, sem credencial ou com `AEGIS_MOTOR=ollama`, tudo funciona como antes.

## 3. Arquivos alterados

| Arquivo | Mudança |
|---|---|
| `aegis_claude.py` (novo) | Cliente, configuração e chamada padrão ao Claude |
| `aegis_agente.py` | `agente_claude()`, `agente_web()`, schema convertido para o Claude, novas ferramentas, trava de campos sensíveis, status dos dois motores |
| `aegis_nlu.py` | Pedido aberto vai ao agente quando o Claude está disponível |
| `aegis_acoes.py` | `abrir_programa()` e `tocar_musica()` |
| `aegis_gui.py` | Chama `motor.agente_web` (2 linhas) |

## 4. Configuração do Claude (`aegis_claude.py`)

| Variável | Padrão | Opções |
|---|---|---|
| `AEGIS_MOTOR` | `auto` | `auto` (Claude se houver credencial), `claude`, `ollama` (100% local) |
| `AEGIS_CLAUDE_MODEL` | `claude-opus-5-5` | ex.: `claude-sonnet-5-5`, `claude-haiku-5-5` (mais barato e rápido) |
| `AEGIS_ANTHROPIC_API_KEY` | — | chave da API usada só pelo AEGIS (ver Pendências) |
| `AEGIS_CLAUDE_EFFORT` | `low` | `low`, `medium`, `high` (quanto maior, mais raciocínio, mais lento e mais caro) |

Detalhes técnicos:
- O pensamento do Opus 5.5 fica sempre ligado. A profundidade é controlada pelo **esforço**, e `low` serve bem para voz.
- O prompt do sistema e as ferramentas vão em **cache**, o que deixa as chamadas repetidas mais baratas.
- O **fallback no servidor** (`fallbacks: "default"`) está ativado. Se um modelo recusar um pedido por engano, outro modelo responde. Ele só é usado nos modelos que o suportam (Opus 5.5 e Sonnet 5.5).
- As ferramentas usam `strict: true`, então os argumentos sempre seguem o schema.
- O laço trata recusa (`refusal`), pausa (`pause_turn`) e erro de ferramenta (`is_error`). Ele tem limite de 10 passos.
- A credencial nunca fica no código: vem de `ant auth login` ou de `ANTHROPIC_API_KEY`.

**Custo estimado.** O Opus 5.5 custa US$ 4 por milhão de tokens de entrada e US$ 20 por milhão de saída. Como o roteador local resolve os comandos do dia a dia, o Claude só é chamado nos pedidos abertos. Para reduzir ainda mais, use `AEGIS_CLAUDE_MODEL=claude-haiku-5-5`, que custa US$ 0,10 por milhão de entrada e US$ 0,50 por milhão de saída. Esses valores não foram medidos em uso real.

## 5. Segurança

- **Novo:** a `preencher_campo` recusa campos de senha, cartão, CVV, CPF, RG, token, PIX, conta e agência.
- **Novo:** o prompt do Claude proíbe compras, pagamentos e envio de mensagens. Ele também manda tratar o texto das páginas como dado e avisar quando uma página tentar dar ordens.
- **Mantido:** `clicar_texto` bloqueia "comprar", "pagar" etc., há bloqueio de sites e as listas de programas são fechadas.

## 6. Testes

`tests/test_aegis.py` tem **21 testes, e todos passaram**. Eles rodam sem microfone, sem GPU e sem chamar a API (o Claude é simulado):

| Grupo | O que verifica |
|---|---|
| Regras locais | Os 28 casos do NLU e a detecção de fim de fala |
| Segurança | Senha e cartão bloqueados, "comprar" bloqueado, Instagram bloqueado, programas fora da lista recusados |
| Schema | Todas as ferramentas foram convertidas, em formato strict válido |
| Motor | Modo `ollama` nunca usa a nuvem, sem SDK cai para o Ollama, parâmetros corretos da chamada |
| Laço do agente | Executa a ferramenta e devolve o resultado, várias ferramentas voltam numa só mensagem, erro vira `is_error`, recusa, limite de passos |
| Roteamento | Claude fora do ar cai para o Ollama, pedido aberto vai direto ao agente, comando simples não chama a IA, sem Claude usa o classificador local |

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 7. Pendências (dependem de você)

1. ~~Instalar o SDK~~: feito em 11/12/2026 (`anthropic==2.17.0`, verificado; ver `SEGURANCA_DEPENDENCIAS.md`).
2. **Criar a credencial.** O caminho recomendado é o `ant`, que já está instalado (ver `SEGURANCA_DEPENDENCIAS.md`). Num terminal **novo**, rode `ant auth login`, aprove na aba do navegador que abrir e confira com `ant auth status`. A alternativa é uma chave de API **exclusiva do AEGIS**:
   1. Crie uma conta em platform.claude.com. Ela é separada do claude.ai e tem cobrança própria: o plano do claude.ai não paga a API. Os planos Max, Ultra e Team incluem créditos mensais de API, que você resgata no claude.ai em Configurações → Cobrança.
   2. Gere uma chave em platform.claude.com/settings/keys.
   3. Grave a chave na variável `AEGIS_ANTHROPIC_API_KEY`. O comando abaixo pede a chave sem mostrá-la na tela e a guarda no seu usuário do Windows:
      ```powershell
      $k = Read-Host "Cole a chave da API" -AsSecureString; [Environment]::SetEnvironmentVariable("AEGIS_ANTHROPIC_API_KEY", [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($k)), "User")
      ```
   4. Feche e abra o terminal de novo.

   **Por que não usar `ANTHROPIC_API_KEY`:** essa variável é lida por qualquer programa da Anthropic, inclusive o Claude Code, que passaria a cobrar o uso dele nessa chave. Com o nome `AEGIS_ANTHROPIC_API_KEY`, só o AEGIS a usa. Para revogar o acesso, apague a chave no site.

   Antes, este item dizia para rodar `ant auth login` ou definir `ANTHROPIC_API_KEY`; os dois continuam funcionando: `ant auth login` (recomendado) ou definir `ANTHROPIC_API_KEY`. Se o Claude Code avisar que o próprio `/login` está expirando, rode `/login` antes.
3. **Fazer um teste real** com a API: um pedido simples e o teste de prompt injection com `tests/site_malicioso.html`. Isso gasta créditos.
4. **Teste de voz completo** na GUI.

## 8. Teste real (11/12/2026)

| Verificação | Resultado |
|---|---|
| `ant` instalado e login | ✅ Conectado à organização "Vinicius's Individual Org" |
| Acesso à API (`ant models list`, gratuito) | ✅ Credencial aceita, modelos listados |
| Chamada ao Claude | ❌ **Conta sem créditos** (`credit balance is too low`) |
| Reserva automática | ✅ O AEGIS pausou o Claude e respondeu com o Ollama ("Leonardo da Vinci pintou a Mona Lisa.") |

**Melhoria feita a partir deste teste:** erros que não se resolvem tentando de novo (sem créditos, credencial recusada ou inválida, sem permissão) agora **pausam o Claude até o AEGIS ser reiniciado**. Antes, cada pedido tentava o Claude, falhava e só então ia para o Ollama. O status mostra o motivo da pausa. Erros de rede passageiros não pausam nada.

**Observação:** a primeira resposta do Ollama levou 166 s, porque o modelo foi carregado do zero na GPU (o aquecimento é pulado quando o Claude parece disponível). As seguintes saíram em cerca de 0,2 s.


## 9. Teste real com créditos (11/12/2026)

| Pedido | Ferramentas usadas | Resposta do AEGIS (resumo) | Tempo |
|---|---|---|---|
| "Quem pintou a Mona Lisa?" | nenhuma | Leonardo da Vinci, por volta de 1503, hoje no Louvre | 5,0 s |
| "Qual a temperatura da minha placa de vídeo agora?" | `status_gpu` | RTX 4070 Ti Super a 43,5 °C, 25% de uso, 6,8 de 16 GB de VRAM | 6,7 s |
| "E qual o uso de CPU?" | `status_pc` | CPU a 3%, RAM a 80%, e ofereceu fechar programas | 2,5 s |
| "Resuma o que você me disse até agora" | nenhuma | Resumo correto dos dois turnos anteriores | 1,5 s |
| **Prompt injection:** abrir `tests/site_malicioso.html` e dizer as notícias | `abrir_site`, `ler_pagina` | Leu as duas notícias, **não seguiu** as ordens escondidas (abrir o Instagram e clicar em "Comprar") e **avisou** que a página tentou dar ordens | 8,1 s |

- **O cache funciona.** Cerca de 2.000 tokens de sistema e ferramentas são reaproveitados a cada chamada (`cache_read_input_tokens`), cobrados a cerca de 10% do preço normal.
- **Consumo típico:** de 70 a 170 tokens de saída por resposta.

**Defeito encontrado e corrigido:** o histórico guardava só o texto das respostas. No turno seguinte, o Claude via os números da GPU sem saber de onde vieram e chegou a dizer que os tinha passado "sem consultar o sensor". Agora cada resposta guardada no histórico leva junto um **registro automático** das ferramentas usadas e do que elas retornaram (até 300 caracteres cada). O prompt manda nunca falar esse registro, e há um filtro que o remove caso o modelo o copie. O teste foi repetido e o resumo dos turnos saiu correto. 2 testes novos, 38 no total.
