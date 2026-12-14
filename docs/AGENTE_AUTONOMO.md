---
projeto: AEGIS
atualizado: 2026-12-14
tags: [aegis, agente, memoria]
---

# Agente autônomo (v3.4)

Voltar ao [[AEGIS - Início]]. Histórico em [[Histórico de versões]].

## Níveis de pedido
| Nível | Quem resolve | Exemplo |
|---|---|---|
| 0 | roteador local, sem IA e sem custo | "toca lofi", rotinas |
| 1 | loop normal do Claude com ferramentas | "qual a capital da França?" |
| 2 | orquestrador Plan -> Act -> Verify -> Report | "verifique CPU, RAM e GPU e depois diga qual está mais alto" |

O nível 2 é escolhido por sinais no pedido (`agente/plano.py`, `classificar_nivel`): "e depois",
"em seguida", "compare", "relatório", "planeje", "organize os...", ou 3+ verbos de ação.
Desligável no Painel (aba Agente, "Tarefas autônomas").

## O ciclo
1. **Plan**: o Claude devolve JSON com saída estruturada (`goal`, `steps`, `requires_confirmation`,
   `acceptance_criteria`). O código valida: ferramentas só do catálogo, 1 a `max_passos` passos,
   1 a 4 critérios. Se o plano vier inválido, o pedido volta ao loop normal.
2. **Confirmação**: forçada pelo código se o plano usa `usar_computador`, `preencher_campo`,
   `clicar_texto` ou `fechar_programa`, ou se o pedido fala em apagar, enviar, pagar, comprar,
   instalar, formatar... Pergunta por voz; silêncio ou "não" cancela sem executar nada.
3. **Act**: loop de ferramentas com o plano junto do pedido. Limites: `max_passos` chamadas ao
   modelo (padrão 6), `timeout_ferramenta` por ferramenta (padrão 60 s; `usar_computador` 600 s),
   no máximo 2 novas tentativas da mesma ferramenta depois de erro.
4. **Verify**: checagens objetivas (alguma ferramenta funcionou? estourou o limite?) e revisão do
   Claude, que só aceita como evidência o registro das ferramentas. Se faltar algo, um único ciclo
   de correção (até 3 chamadas) e nova verificação.
5. **Report**: fala de até 3 frases (cita o que não foi confirmado) e um cartão com plano,
   checklist, passos, tempo por fase, modelo, tokens e custo estimado. O cartão vai para a memória
   (e, na etapa 6, para o Painel).

ESC ou clique no orbe interrompe entre um passo e outro.

## Memória local
`%USERPROFILE%\.aegis\memoria.db` (SQLite, fora do repositório). `AEGIS_MEMORIA_DB` troca o arquivo.
- **pendências**: "Sócrates, me lembra de revisar o relatório" / "quais minhas pendências?"
- **preferências**: "guarda que minha playlist de foco é Lo-fi Beats"
- **entregas**: registro auditável das tarefas de nível 2 (últimas 500)

Ao modelo vai só um resumo de até 700 caracteres, marcado como dado e não instrução.

## Workspace (etapa 3)
Pastas autorizadas no Painel (aba Agente, até 10; nunca disco inteiro, Windows ou Arquivos de Programas).
Sem pasta autorizada, as ferramentas de arquivo nem são oferecidas ao Claude.

| Ferramenta | O que faz | Trava |
|---|---|---|
| listar_arquivos | lista arquivos (sem .git, .venv, node_modules) | só nas pastas |
| ler_arquivo | lê texto, até 20.000 caracteres | sem segredos, sem binários; conteúdo marcado como dado |
| escrever_arquivo | cria arquivo de texto | sobrescrever: voz + backup; nada de .bat/.ps1/.js/.exe |
| mover_arquivo | move ou renomeia | não sobrescreve, não sai da pasta |
| apagar_arquivo | tira da pasta | voz + vai para `~/.aegis/backups` |
| diagnostico | git_status, git_diff_stat, git_log, testes | lista fechada, sem shell, com limite de tempo |

Caminhos são resolvidos com `realpath`: junções e atalhos que levam para fora são bloqueados. Por isso
`C:\aegis\docs` (junção para o cofre do Obsidian) só é acessível se o cofre também for autorizado.

A API aceita no máximo 20 ferramentas `strict`; `ferramentas_claude()` garante esse limite.

## Pesquisa (etapa 4)
- **pesquisar_web(pergunta)**: chamada separada do Claude ("leitor em quarentena") com só
  `web_search` (até `max_buscas`, padrão 5, localização Brasil) e `web_fetch` (até 3 páginas).
  Sem nenhuma ferramenta que aja no PC. As fontes vêm dos resultados da API, não do texto do modelo.
- **Detector** (`agente/sanitizar.py`): normaliza Unicode, tira invisíveis, scripts, tags e imagens
  markdown, e troca frases com cara de ordem por `[trecho removido: possível instrução embutida]`,
  com aviso ao agente. Também em `ler_pagina`; em arquivos do workspace só avisa (não altera).
  É camada extra: falso positivo conhecido em "execute o comando ...".
- **salvar_pesquisa(titulo, conteudo)**: Markdown em `Documentos\AEGIS\Pesquisas` (ou a pasta do
  Painel), nunca sobrescreve, e recusa qualquer link que não tenha vindo de uma busca da sessão.
- Custo: US$ 0,01 por busca + tokens das páginas. Medido: comparativo de 2 produtos ≈ US$ 0,43, 85 s.

## Custo: reuso e orçamento
- **Reuso** (`agente/reuso.py`): depois que o Claude responde, o pedido é guardado se for seguro
  reutilizar. Igual (similaridade >= 0,93, comparando o radical das palavras) → repete de graça;
  parecido (>= 0,72) e só de conhecimento → o Ollama responde com o exemplo do Claude.
  Não guarda: o que depende do momento ou do usuário, respostas com ferramenta que falhou,
  ações fora da lista segura. É reuso de exemplos, não treino do modelo.
- **Gastos** (`agente/gastos.py`): toda resposta da API soma o custo estimado do dia.
  Orçamento mensal no Painel; 0 = sem limite.

### Onde a API gasta (e onde não gasta)
Todo gasto passa por `aegis_claude.criar_mensagem` e fica em `~/.aegis/memoria.db`, tabela
`gastos` (dia, origem, chamadas, custo). Quem chama a API:

| Origem | Onde | Observação |
|---|---|---|
| Conversa | `aegis_agente.py` | só quando a memória de respostas não tem a resposta |
| Orquestrador | `agente/plano.py`, `orquestrador.py`, `verificar.py` | planejar, agir e conferir |
| Pesquisa web | `agente/pesquisa.py` | US$ 0,01 por busca, mais a leitura |
| Agente de computador | `aegis_computador.py` | o mais caro: manda capturas de tela a cada passo |

Grátis: rotinas, modos, comandos simples, Ollama, clima (Open-Meteo), notícias (G1),
reconhecimento de voz (Vosk/Whisper) e respostas reaproveitadas.

**Correção (14/12/2026):** `tests/test_aegis.py` gravava gastos falsos no banco real (cerca de
US$ 2 e 7 pedidos por rodada de testes). Agora os testes usam um banco temporário
(`AEGIS_MEMORIA_DB`), um teste garante isso, e os registros falsos foram removidos, com cópia
guardada antes da limpeza.

## Modos de contexto (etapa 5)
- `aegis_modos.py`: `casar` (frases quase exatas; "sair do modo", "qual modo está ativo"),
  `ativar`, `sair`, `avisos`. Estado em `config/modo_ativo.json` com o que desfazer.
- Segurança: só programas do catálogo; fechar desligado por padrão e sempre com confirmação
  por voz (silêncio = não fecha); ao sair, só o que o próprio modo abriu. Sem a API.
- Ferramenta do agente: `modo_contexto(acao, modo)`.

## Relatório de QA
`.venv\Scripts\python.exe relatorios\gerar_relatorio_qa.py` roda a suíte e gera
`relatorios/QA_AEGIS_v3.4.html`, com cada teste da v3.4 descrito em BDD (Dado/Quando/Então).

## Custo (estimativa, Claude Opus 5.5)
Medido: tarefa de 2 ferramentas = 4 chamadas, ~US$ 0,05, 16,7 s. A tabela de preços fica em
`agente/rastro.py`; a fatura da Anthropic é a referência.

## Próximas etapas
~~5 modos de contexto~~ (feito) ·
6 cartão "Entregas" no Painel · 7 evals em `tests/evals/`.
