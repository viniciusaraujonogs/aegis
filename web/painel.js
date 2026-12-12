// AEGIS · Painel de configuração (v3.2)
// Sem frameworks. Todo texto vindo do usuário entra no DOM por textContent (nunca innerHTML).

const token = new URLSearchParams(location.search).get("token") || "";
const $ = (s) => document.querySelector(s);
const ICONES = "/static/vendor/tabler/icones.svg";

// ------------------------------------------------------------------ utilidades de DOM
function h(tag, props = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos.flat()) {
    if (f === null || f === undefined || f === false) continue;
    el.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return el;
}
function icone(nome) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", `${ICONES}#ti-${nome}`);
  svg.append(use);
  return svg;
}
const botao = (rotulo, onclick, { classe = "", ic = "", titulo = "" } = {}) =>
  h("button", { class: `botao ${classe}`, onclick, title: titulo || null, "aria-label": titulo || null, type: "button" },
    ic ? icone(ic) : null, rotulo);
const chave = (marcado, onchange, rotulo) =>
  h("label", { class: "chave", title: rotulo }, h("input", { type: "checkbox", checked: marcado, "aria-label": rotulo, onchange }), h("span"));
const copiar = (x) => JSON.parse(JSON.stringify(x));

function slug(nome, existentes) {
  let base = (nome || "item").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 32) || "item";
  let id = base, n = 2;
  while (existentes.includes(id)) id = `${base}-${n++}`;
  return id;
}

// ------------------------------------------------------------------ API
async function api(metodo, caminho, corpo) {
  const r = await fetch(`/api${caminho}`, {
    method: metodo,
    headers: { "X-Aegis-Token": token, ...(corpo !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
  });
  let dados = null;
  try { dados = await r.json(); } catch { /* sem corpo */ }
  if (!r.ok) {
    const erro = new Error(dados?.detail || `Erro ${r.status}`);
    erro.status = r.status;
    erro.erros = dados?.erros;
    throw erro;
  }
  return dados;
}

// ------------------------------------------------------------------ estado
const estado = {
  cfg: null,            // configuração salva no servidor
  rascunho: null,       // cópia em edição da seção atual
  sujo: false,
  secao: "inicio",
  selecionado: null,    // id da rotina/tarefa aberta
  catalogo: null,
  vozes: null,
  proximos: {},
};

const SECOES = {
  inicio: { titulo: "Início", sub: "Visão geral do AEGIS", chave: null },
  rotinas: { titulo: "Rotinas", sub: "Sequências de ações disparadas por uma frase", chave: "rotinas" },
  tarefas: { titulo: "Tarefas agendadas", sub: "Rotinas ou avisos em horários marcados", chave: "tarefas" },
  ativacao: { titulo: "Palavras de ativação", sub: "O que você fala para o AEGIS começar a ouvir", chave: "ativacao" },
  voz: { titulo: "Voz", sub: "Como o AEGIS fala e quão sensível é o microfone", chave: "voz" },
  audio: { titulo: "Dispositivos de áudio", sub: "Qual microfone o AEGIS escuta e por onde ele fala", chave: "audio" },
  monitor: { titulo: "Monitor do PC", sub: "CPU, memória e placa de vídeo, ao vivo", chave: null },
  programas: { titulo: "Programas", sub: "O que o AEGIS pode abrir e fechar", chave: "programas" },
  agente: { titulo: "Agente e segurança", sub: "Cérebro, esforço e o agente de computador", chave: "agente" },
};

function marcarSujo(sujo = true) {
  estado.sujo = sujo;
  $("#btn-salvar").hidden = !sujo;
  const s = $("#situacao");
  s.className = "situacao" + (sujo ? " pendente" : "");
  s.textContent = sujo ? "Alterações não salvas" : "";
}

function mostrarErros(lista) {
  const caixa = $("#erros");
  if (!lista || !lista.length) { caixa.hidden = true; caixa.replaceChildren(); return; }
  caixa.hidden = false;
  caixa.replaceChildren(h("strong", {}, "Não foi possível salvar:"),
    h("ul", {}, lista.map((e) => h("li", {}, e.mensagem || String(e)))));
}

function avisar(texto, tipo = "ok") {
  const s = $("#situacao");
  s.className = `situacao ${tipo}`;
  s.replaceChildren(tipo === "ok" ? icone("check") : icone("alert-triangle"), texto);
  if (tipo === "ok") setTimeout(() => { if (!estado.sujo && s.textContent === texto) s.textContent = ""; }, 2500);
}

// ------------------------------------------------------------------ navegação
function irPara(secao) {
  if (estado.sujo && !confirm("Há alterações não salvas. Descartar?")) return;
  estado.secao = secao;
  estado.selecionado = null;
  pararMonitor();
  const chaveCfg = SECOES[secao].chave;
  estado.rascunho = chaveCfg ? copiar(estado.cfg[chaveCfg]) : null;
  marcarSujo(false);
  mostrarErros(null);
  document.querySelectorAll(".item").forEach((b) => {
    b.classList.toggle("ativo", b.dataset.secao === secao);
    b.setAttribute("aria-current", b.dataset.secao === secao ? "page" : "false");
  });
  $("#titulo").textContent = SECOES[secao].titulo;
  $("#subtitulo").textContent = SECOES[secao].sub;
  history.replaceState(null, "", `#${secao}`);
  render();
}

function render() {
  const corpo = $("#corpo");
  const fn = { inicio: telaInicio, rotinas: telaRotinas, tarefas: telaTarefas, ativacao: telaAtivacao,
               voz: telaVoz, audio: telaAudio, monitor: telaMonitor, programas: telaProgramas,
               agente: telaAgente }[estado.secao];
  corpo.replaceChildren(fn());
}

async function salvar() {
  const chaveCfg = SECOES[estado.secao].chave;
  if (!chaveCfg || !estado.sujo) return;
  try {
    const r = await api("PUT", `/config/${chaveCfg}`, estado.rascunho);
    estado.cfg = r.config;
    estado.rascunho = copiar(r.config[chaveCfg]);
    marcarSujo(false);
    mostrarErros(null);
    avisar("Salvo");
    if (chaveCfg === "tarefas" || chaveCfg === "rotinas") estado.proximos = await api("GET", "/tarefas/proximos");
    render();
  } catch (e) {
    mostrarErros((e.erros || [{ mensagem: e.message }]).map((x) => ({ mensagem: localErro(x.campo, chaveCfg) + x.mensagem })));
  }
}

// "rotinas.0.acoes.4" -> "Modo jogo · ação 5: "
function localErro(campo, chaveCfg) {
  const p = String(campo || "").split(".");
  if (p[0] !== chaveCfg || !Array.isArray(estado.rascunho)) return "";
  const item = estado.rascunho[Number(p[1])];
  if (!item) return "";
  let txt = item.nome || item.id;
  if (p[2] === "acoes" && p[3] !== undefined) txt += ` · ação ${Number(p[3]) + 1}`;
  if (p[2] === "quando") txt += " · horário";
  return `${txt}: `;
}

// ------------------------------------------------------------------ tela: início
function telaInicio() {
  const c = estado.cfg;
  const ativas = c.rotinas.filter((r) => r.ativa).length;
  const tarefasAtivas = c.tarefas.filter((t) => t.ativa).length;
  const metrica = (ic, rotulo, valor, detalhe, secao) =>
    h("button", { class: "metrica", onclick: () => irPara(secao), type: "button" },
      h("div", { class: "rotulo" }, icone(ic), rotulo), h("div", { class: "valor" }, valor),
      h("div", { class: "detalhe" }, detalhe));
  const proximas = c.tarefas.filter((t) => estado.proximos[t.id]?.proximo)
    .sort((a, b) => (estado.proximos[a.id].proximo > estado.proximos[b.id].proximo ? 1 : -1)).slice(0, 5);
  return h("div", {},
    h("div", { class: "grade" },
      metrica("stack-2", "Rotinas ativas", ativas, `${c.rotinas.length} no total`, "rotinas"),
      metrica("clock", "Tarefas ativas", tarefasAtivas, `${c.tarefas.length} no total`, "tarefas"),
      metrica("microphone", "Ativação", c.ativacao.palavras[0], `${c.ativacao.palavras.length} palavra(s)`, "ativacao"),
      metrica("brain", "Cérebro", { auto: "Automático", claude: "Claude", ollama: "Ollama (local)" }[c.agente.motor],
        `esforço ${c.agente.esforco}`, "agente")),
    h("div", { class: "cartao", style: "margin-top:16px" },
      h("h2", {}, "Próximas tarefas"),
      proximas.length
        ? h("ul", { class: "lista-simples" }, proximas.map((t) =>
            h("li", {}, icone("calendar"), h("span", { class: "cresce" }, t.nome),
              h("span", { class: "etiqueta" }, estado.proximos[t.id].proximo))))
        : h("p", { class: "suave" }, "Nenhuma tarefa agendada.")),
    estado.avisos?.length
      ? h("div", { class: "cartao" }, h("h2", {}, "Avisos"),
          h("ul", { class: "lista-simples" }, estado.avisos.map((a) => h("li", {}, icone("alert-triangle"), a))))
      : null);
}

// ------------------------------------------------------------------ tela: rotinas
const nomeAcao = (tipo) => estado.catalogo.acoes.find((a) => a.tipo === tipo);
function todosProgramas() {
  return [...estado.catalogo.programas_fixos,
          ...(estado.secao === "programas" ? estado.rascunho : estado.cfg.programas).map((p) => ({ id: p.id, nome: p.nome }))];
}

function campoAcao(acao) {
  const meta = nomeAcao(acao.tipo);
  const mudar = (campo, conv = (x) => x) => (e) => { acao[campo] = conv(e.target.value); marcarSujo(); };
  switch (meta.campo) {
    case "alvo":
      return h("select", { onchange: mudar("alvo"), "aria-label": "Programa" },
        h("option", { value: "" }, "Escolha o programa"),
        todosProgramas().map((p) => h("option", { value: p.id, selected: p.id === acao.alvo }, p.nome)));
    case "termo":
      return h("input", { value: acao.termo, placeholder: "Numb, Linkin Park", oninput: mudar("termo"), "aria-label": "O que tocar" });
    case "cidade":
      return h("input", { value: acao.termo, placeholder: "Caucaia, Ceará", maxlength: 120, oninput: mudar("termo"), "aria-label": "Cidade do clima" });
    case "texto":
      return h("input", { value: acao.texto, placeholder: "Bom jogo, senhor.", oninput: mudar("texto"), "aria-label": "Frase" });
    case "url":
      return h("input", { value: acao.url, placeholder: "https://", oninput: mudar("url"), "aria-label": "Endereço" });
    case "valor":
      return h("div", { class: "linha" },
        h("input", { type: "range", min: 0, max: 100, step: 5, value: acao.valor, class: "cresce", "aria-label": "Volume",
          oninput: (e) => { acao.valor = Number(e.target.value); e.target.nextSibling.textContent = `${acao.valor}%`; marcarSujo(); } }),
        h("span", { class: "etiqueta" }, `${acao.valor}%`));
    case "segundos":
      return h("div", { class: "linha" },
        h("input", { type: "number", min: 0.5, max: 60, step: 0.5, value: acao.segundos, style: "width:90px",
          oninput: mudar("segundos", Number), "aria-label": "Segundos" }), h("span", { class: "etiqueta" }, "segundos"));
    default:
      return h("span", { class: "dica" }, "sem ajustes");
  }
}

function editorFrases(lista, placeholder, aoMudar) {
  const entrada = h("input", { class: "ficha-entrada", placeholder, "aria-label": placeholder,
    onkeydown: (e) => {
      if (e.key !== "Enter" && e.key !== ",") return;
      e.preventDefault();
      const v = e.target.value.trim().toLowerCase();
      if (v && !lista.includes(v)) { lista.push(v); aoMudar(); }
      e.target.value = "";
    } });
  return h("div", { class: "fichas" },
    lista.map((f, i) => h("span", { class: "ficha" }, f,
      h("button", { type: "button", title: `Remover ${f}`, "aria-label": `Remover ${f}`,
        onclick: () => { lista.splice(i, 1); aoMudar(); } }, icone("x")))),
    entrada);
}

function telaRotinas() {
  const rotinas = estado.rascunho;
  if (!estado.selecionado && rotinas.length) estado.selecionado = rotinas[0].id;
  const atual = rotinas.find((r) => r.id === estado.selecionado);
  const nova = () => {
    const id = slug("Nova rotina", rotinas.map((r) => r.id));
    rotinas.push({ id, nome: "Nova rotina", ativa: true, frases: [], acoes: [], lado_a_lado: true });
    estado.selecionado = id;
    marcarSujo(); render();
  };
  const lista = h("div", { class: "lista" },
    h("div", { class: "lista-topo" }, `${rotinas.length} rotina(s)`, botao("", nova, { classe: "icone", ic: "plus", titulo: "Nova rotina" })),
    rotinas.length
      ? rotinas.map((r) => h("button", { class: `linha-lista ${r.id === estado.selecionado ? "ativo" : ""}`, type: "button",
          onclick: () => { estado.selecionado = r.id; render(); } },
          icone("stack-2"),
          h("div", {}, h("div", { class: `nome ${r.ativa ? "" : "pausada"}` }, r.nome),
            h("div", { class: "meta" }, `${r.acoes.length} ação(ões) · ${r.ativa ? "ativa" : "pausada"}`))))
      : h("div", { class: "vazio" }, icone("stack-2"), h("div", {}, "Crie sua primeira rotina"),
          h("p", { class: "dica" }, "Ex.: “modo jogo” fecha o VS Code e abre o Valorant.")));
  return h("div", { class: "mestre-detalhe" }, lista, atual ? editorRotina(atual, rotinas) : h("div"));
}

function editorRotina(r, rotinas) {
  const redesenhar = () => { marcarSujo(); render(); };
  const adicionarSel = h("select", { "aria-label": "Tipo de ação" },
    estado.catalogo.acoes.map((a) => h("option", { value: a.tipo }, a.rotulo)));
  return h("div", { class: "cartao" },
    h("div", { class: "linha" },
      h("input", { class: "cresce", value: r.nome, "aria-label": "Nome da rotina", maxlength: 60,
        oninput: (e) => { r.nome = e.target.value; marcarSujo(); } }),
      chave(r.ativa, (e) => { r.ativa = e.target.checked; marcarSujo(); }, "Rotina ativa"),
      botao("Testar", async () => {
        if (estado.sujo) return avisar("Salve antes de testar", "pendente");
        try { await api("POST", `/rotinas/${r.id}/testar`); avisar("Executando no AEGIS"); }
        catch (e) { avisar(e.message, "pendente"); }
      }, { ic: "player-play" }),
      botao("", () => {
        if (!confirm(`Excluir a rotina “${r.nome}”?`)) return;
        rotinas.splice(rotinas.indexOf(r), 1); estado.selecionado = null; redesenhar();
      }, { classe: "icone perigo", ic: "trash", titulo: "Excluir rotina" })),
    h("div", { class: "bloco" }, h("h2", {}, "Frases que disparam"),
      editorFrases(r.frases, "nova frase + Enter", redesenhar),
      h("p", { class: "dica" }, "Diga “Sócrates” e depois a frase. Pequenos erros de pronúncia são tolerados.")),
    h("div", { class: "bloco" }, h("h2", {}, "Ações, em ordem"),
      r.acoes.length
        ? h("div", { class: "acoes" }, r.acoes.map((a, i) => {
            const meta = nomeAcao(a.tipo);
            const mover = (d) => () => { const j = i + d; [r.acoes[i], r.acoes[j]] = [r.acoes[j], r.acoes[i]]; redesenhar(); };
            return h("div", { class: "acao" },
              h("span", { class: "num" }, i + 1),
              h("span", { class: "tipo" }, icone(meta.icone), meta.rotulo),
              campoAcao(a),
              h("span", { class: "botoes" },
                botao("", mover(-1), { classe: "icone fantasma", ic: "arrow-up", titulo: "Subir" }),
                botao("", mover(1), { classe: "icone fantasma", ic: "arrow-down", titulo: "Descer" }),
                botao("", () => { r.acoes.splice(i, 1); redesenhar(); }, { classe: "icone fantasma", ic: "trash", titulo: "Remover ação" })));
          }))
        : h("p", { class: "suave" }, "Nenhuma ação ainda."),
      r.acoes.filter((a) => a.tipo === "abrir_programa").length >= 2
        ? h("div", { class: "linha", style: "margin-top:10px; gap:10px" },
            chave(r.lado_a_lado !== false, (e) => { r.lado_a_lado = e.target.checked; marcarSujo(); }, "Janelas lado a lado"),
            h("span", {}, "Colocar as janelas dos programas lado a lado"),
            h("span", { class: "dica" }, "jogos ficam de fora"))
        : null,
      h("div", { class: "linha", style: "margin-top:10px" }, adicionarSel,
        botao("Adicionar ação", () => {
          const tipo = adicionarSel.value;
          r.acoes.push({ tipo, alvo: "", termo: tipo === "clima" ? "Caucaia, Ceará" : "", valor: 50, texto: "", url: "", segundos: 1 });
          redesenhar();
        }, { ic: "plus" }))));
}

// ------------------------------------------------------------------ tela: tarefas
function telaTarefas() {
  const tarefas = estado.rascunho;
  if (!estado.selecionado && tarefas.length) estado.selecionado = tarefas[0].id;
  const atual = tarefas.find((t) => t.id === estado.selecionado);
  const hoje = new Date().toISOString().slice(0, 10);
  const nova = () => {
    const id = slug("Nova tarefa", tarefas.map((t) => t.id));
    tarefas.push({ id, nome: "Nova tarefa", ativa: true, rotina: "", falar: "Lembrete, senhor.",
                   quando: { tipo: "diario", hora: "08:00", dias: [], data: hoje } });
    estado.selecionado = id; marcarSujo(); render();
  };
  const lista = h("div", { class: "lista" },
    h("div", { class: "lista-topo" }, `${tarefas.length} tarefa(s)`, botao("", nova, { classe: "icone", ic: "plus", titulo: "Nova tarefa" })),
    tarefas.length
      ? tarefas.map((t) => h("button", { class: `linha-lista ${t.id === estado.selecionado ? "ativo" : ""}`, type: "button",
          onclick: () => { estado.selecionado = t.id; render(); } },
          icone("clock"),
          h("div", {}, h("div", { class: `nome ${t.ativa ? "" : "pausada"}` }, t.nome),
            h("div", { class: "meta" }, estado.proximos[t.id]?.descricao || (t.ativa ? "não salva" : "pausada")))))
      : h("div", { class: "vazio" }, icone("clock"), h("div", {}, "Agende sua primeira tarefa"),
          h("p", { class: "dica" }, "Ex.: todo dia útil às 8h30, rodar o “Modo trabalho”.")));
  return h("div", { class: "mestre-detalhe" }, lista, atual ? editorTarefa(atual, tarefas) : h("div"));
}

function editorTarefa(t, tarefas) {
  const redesenhar = () => { marcarSujo(); render(); };
  const q = t.quando;
  const modo = t.rotina ? "rotina" : "aviso";
  const rotinas = estado.cfg.rotinas;
  const proximo = estado.proximos[t.id]?.proximo;
  return h("div", { class: "cartao" },
    h("div", { class: "linha" },
      h("input", { class: "cresce", value: t.nome, maxlength: 60, "aria-label": "Nome da tarefa",
        oninput: (e) => { t.nome = e.target.value; marcarSujo(); } }),
      chave(t.ativa, (e) => { t.ativa = e.target.checked; marcarSujo(); }, "Tarefa ativa"),
      botao("", () => {
        if (!confirm(`Excluir a tarefa “${t.nome}”?`)) return;
        tarefas.splice(tarefas.indexOf(t), 1); estado.selecionado = null; redesenhar();
      }, { classe: "icone perigo", ic: "trash", titulo: "Excluir tarefa" })),
    h("div", { class: "bloco" }, h("h2", {}, "O que fazer"),
      h("div", { class: "segmentado", role: "group", "aria-label": "O que fazer" },
        h("button", { type: "button", class: modo === "rotina" ? "marcado" : "",
          onclick: () => { t.rotina = rotinas[0]?.id || ""; t.falar = ""; redesenhar(); } }, "Rodar uma rotina"),
        h("button", { type: "button", class: modo === "aviso" ? "marcado" : "",
          onclick: () => { t.rotina = ""; t.falar = t.falar || "Lembrete, senhor."; redesenhar(); } }, "Falar um aviso")),
      h("div", { style: "margin-top:10px" },
        modo === "rotina"
          ? (rotinas.length
              ? h("select", { "aria-label": "Rotina", onchange: (e) => { t.rotina = e.target.value; marcarSujo(); } },
                  rotinas.map((r) => h("option", { value: r.id, selected: r.id === t.rotina }, r.nome)))
              : h("p", { class: "msg aviso" }, "Crie e salve uma rotina primeiro."))
          : h("input", { value: t.falar, maxlength: 300, style: "width:100%", placeholder: "Hora de beber água, senhor.",
              "aria-label": "Aviso", oninput: (e) => { t.falar = e.target.value; marcarSujo(); } }))),
    h("div", { class: "bloco" }, h("h2", {}, "Quando"),
      h("div", { class: "linha" },
        h("select", { "aria-label": "Repetição", onchange: (e) => {
          q.tipo = e.target.value;
          if (q.tipo === "semanal" && !q.dias.length) q.dias = [0, 1, 2, 3, 4];
          if (q.tipo === "uma_vez" && !q.data) q.data = new Date().toISOString().slice(0, 10);
          redesenhar(); } },
          [["diario", "Todo dia"], ["semanal", "Dias da semana"], ["uma_vez", "Uma vez"]]
            .map(([v, n]) => h("option", { value: v, selected: q.tipo === v }, n))),
        h("input", { type: "time", value: q.hora, "aria-label": "Hora", onchange: (e) => { q.hora = e.target.value; marcarSujo(); } }),
        q.tipo === "uma_vez"
          ? h("input", { type: "date", value: q.data, "aria-label": "Data", onchange: (e) => { q.data = e.target.value; marcarSujo(); } })
          : null),
      q.tipo === "semanal"
        ? h("div", { class: "fichas", style: "margin-top:10px", role: "group", "aria-label": "Dias da semana" },
            estado.catalogo.dias.map((d, i) => h("button", { type: "button", class: `ficha opcao ${q.dias.includes(i) ? "marcada" : ""}`,
              "aria-pressed": q.dias.includes(i) ? "true" : "false",
              onclick: () => { q.dias = q.dias.includes(i) ? q.dias.filter((x) => x !== i) : [...q.dias, i].sort(); redesenhar(); } }, d)))
        : null,
      h("p", { class: "dica" }, proximo && !estado.sujo ? `Próxima execução: ${proximo}.` :
        "Se o PC estiver desligado no horário, a tarefa não roda depois (para não surpreender).")));
}

// ------------------------------------------------------------------ tela: ativação
function telaAtivacao() {
  const palavras = estado.rascunho.palavras;
  const msg = h("p", { class: "msg" });
  const entrada = h("input", { class: "cresce", placeholder: "jarvis", maxlength: 30, "aria-label": "Nova palavra de ativação" });
  const adicionar = async () => {
    const p = entrada.value.trim().toLowerCase();
    if (!p) { msg.className = "msg erro"; msg.textContent = "Digite uma palavra."; return; }
    if (palavras.includes(p)) { msg.className = "msg aviso"; msg.textContent = "Essa palavra já está na lista."; return; }
    msg.className = "msg"; msg.textContent = "Conferindo no reconhecedor…";
    try {
      const r = await api("POST", "/ativacao/validar", { palavra: p });
      if (r.ok === false) { msg.className = "msg erro"; msg.textContent = r.mensagem; entrada.classList.add("invalido"); return; }
      palavras.push(p); marcarSujo(); render();
      if (r.ok === null) avisar(r.mensagem, "pendente");
    } catch (e) { msg.className = "msg erro"; msg.textContent = e.message; }
  };
  entrada.addEventListener("keydown", (e) => { if (e.key === "Enter") adicionar(); });
  entrada.addEventListener("input", () => { entrada.classList.remove("invalido"); msg.textContent = ""; });
  return h("div", { class: "cartao", style: "max-width:640px" },
    h("h2", {}, "Palavras ativas"),
    h("div", { class: "fichas" }, palavras.map((p, i) => h("span", { class: "ficha" }, p,
      h("button", { type: "button", title: `Remover ${p}`, "aria-label": `Remover ${p}`,
        onclick: () => {
          if (palavras.length === 1) return avisar("Mantenha pelo menos uma palavra", "pendente");
          palavras.splice(i, 1); marcarSujo(); render();
        } }, icone("x"))))),
    h("div", { class: "bloco" }, h("h2", {}, "Adicionar"),
      h("div", { class: "linha" }, entrada, botao("Adicionar", adicionar, { ic: "plus" })), msg,
      h("p", { class: "dica" }, "A palavra precisa existir no vocabulário do reconhecedor em português. Prefira nomes com 3 sílabas ou mais; palavras comuns disparam sem querer.")));
}

// ------------------------------------------------------------------ tela: voz
function telaVoz() {
  const v = estado.rascunho;
  const vozes = estado.vozes || [];
  const leitura = (x) => (x === 0 ? "normal" : `${x > 0 ? "+" : ""}${x}%`);
  return h("div", { class: "cartao", style: "max-width:640px" },
    h("label", { class: "campo" }, "Voz",
      h("select", { onchange: (e) => { v.voz = e.target.value; marcarSujo(); } },
        (vozes.some((x) => x.id === v.voz) ? vozes : [{ id: v.voz, nome: v.voz }, ...vozes])
          .map((x) => h("option", { value: x.id, selected: x.id === v.voz }, x.nome)))),
    h("div", { class: "bloco" },
      h("label", { class: "campo" }, h("span", {}, "Velocidade: ", h("b", { id: "leitura-vel" }, leitura(v.velocidade))),
        h("input", { type: "range", min: -50, max: 50, step: 5, value: v.velocidade,
          oninput: (e) => { v.velocidade = Number(e.target.value); $("#leitura-vel").textContent = leitura(v.velocidade); marcarSujo(); } }))),
    h("div", { class: "bloco" },
      h("label", { class: "campo" }, h("span", {}, "Sensibilidade do microfone: ", h("b", { id: "leitura-sens" }, v.sensibilidade)),
        h("input", { type: "range", min: 100, max: 3000, step: 50, value: v.sensibilidade,
          oninput: (e) => { v.sensibilidade = Number(e.target.value); $("#leitura-sens").textContent = v.sensibilidade; marcarSujo(); } })),
      h("p", { class: "dica" }, "Número menor = capta voz mais baixa (e mais ruído). Se ele não ouve você, diminua; se dispara com barulho, aumente.")),
    h("div", { class: "bloco linha" },
      botao("Ouvir exemplo", async () => {
        try { await api("POST", "/voz/exemplo", v); avisar("Tocando exemplo"); } catch (e) { avisar(e.message, "pendente"); }
      }, { ic: "volume" }),
      estado.vozesOffline ? h("span", { class: "dica" }, "Sem internet: mostrando só as vozes principais.") : null));
}

// ------------------------------------------------------------------ tela: áudio
function seletorDispositivo(lista, atual, rotulo, aoMudar) {
  const opcoes = [h("option", { value: "", selected: !atual }, "Padrão do Windows")];
  if (atual && !lista.includes(atual)) opcoes.push(h("option", { value: atual, selected: true }, `${atual} (não encontrado agora)`));
  lista.forEach((n) => opcoes.push(h("option", { value: n, selected: n === atual }, n)));
  return h("select", { class: "cresce", "aria-label": rotulo, onchange: (e) => aoMudar(e.target.value) }, opcoes);
}

function barraNivel(id) {
  return h("div", { class: "nivel", role: "meter", "aria-label": "Nível do microfone", "aria-valuemin": 0, "aria-valuemax": 100 },
    h("span", { id }));
}

function telaAudio() {
  const a = estado.rascunho;
  const disp = estado.dispositivos;
  if (!disp) {
    carregarDispositivos();
    return h("div", { class: "cartao" }, h("p", { class: "suave" }, "Procurando dispositivos de áudio…"));
  }
  const msgMic = h("p", { class: "msg" });
  const msgSaida = h("p", { class: "msg" });
  const testarMic = botao("Testar microfone", async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    msgMic.className = "msg"; msgMic.textContent = "Fale alguma coisa agora (2 segundos)…";
    try {
      const r = await api("POST", "/audio/testar_microfone", { nome: a.microfone });
      // vermelho só se o microfone nem abriu; silêncio ou som baixo é aviso (amarelo)
      msgMic.className = `msg ${r.ok && r.pico >= 0.08 ? "ok" : r.pico > 0 || r.medio > 0 ? "aviso" : "erro"}`;
      msgMic.textContent = `${r.mensagem} (pico ${Math.round(r.pico * 100)}%)`;
      const barra = $("#nivel-teste");
      if (barra) barra.style.width = `${Math.min(100, Math.round(r.pico * 100))}%`;
    } catch (err) { msgMic.className = "msg erro"; msgMic.textContent = err.message; }
    b.disabled = false;
  }, { ic: "microphone" });
  return h("div", { style: "max-width:720px" },
    h("div", { class: "cartao" },
      h("div", { class: "linha" }, h("h2", { class: "cresce", style: "margin:0" }, "Microfone (entrada)"),
        botao("", () => { estado.dispositivos = null; render(); }, { classe: "icone fantasma", ic: "refresh", titulo: "Procurar dispositivos de novo" })),
      h("div", { class: "linha", style: "margin-top:8px" },
        seletorDispositivo(disp.entradas, a.microfone, "Microfone", (v) => { a.microfone = v; marcarSujo(); }), testarMic),
      h("div", { class: "bloco" }, h("div", { class: "rotulo-nivel" }, "Resultado do teste"), barraNivel("nivel-teste"), msgMic),
      h("div", { class: "bloco" }, h("div", { class: "rotulo-nivel" }, "Ao vivo: microfone que o AEGIS está usando"), barraNivel("nivel-vivo")),
      h("p", { class: "dica" }, "O AEGIS abre o microfone em modo compartilhado: ele pode ser usado ao mesmo tempo pelo Discord. ",
        "Ao salvar, a troca acontece na hora, sem reiniciar. Se o microfone escolhido for desplugado, o AEGIS usa o padrão do Windows e avisa.")),
    h("div", { class: "cartao" },
      h("h2", {}, "Saída (alto-falante ou fone)"),
      h("div", { class: "linha" },
        seletorDispositivo(disp.saidas, a.saida, "Saída de som", (v) => { a.saida = v; marcarSujo(); }),
        botao("Tocar teste", async () => {
          try { await api("POST", "/audio/testar_saida", { nome: a.saida }); msgSaida.className = "msg ok"; msgSaida.textContent = "Tocando a frase de teste."; }
          catch (err) { msgSaida.className = "msg erro"; msgSaida.textContent = err.message; }
        }, { ic: "device-speaker" })),
      msgSaida,
      h("p", { class: "dica" }, "Vale para a voz do AEGIS. O Spotify toca na saída escolhida dentro do próprio aplicativo do Spotify.")));
}

async function carregarDispositivos() {
  try { estado.dispositivos = await api("GET", "/audio/dispositivos"); }
  catch (e) { estado.dispositivos = { entradas: [], saidas: [] }; avisar(e.message, "pendente"); }
  if (estado.secao === "audio") render();
}

// ------------------------------------------------------------------ tela: monitor
const HIST = 60;            // 60 leituras × 2 s = últimos 2 minutos
const monitor = { timer: null, hist: { cpu: [], ram: [], gpu: [] }, ultimo: null };

function pararMonitor() {
  clearInterval(monitor.timer);
  monitor.timer = null;
}

// Painel embutido e oculto (engrenagem): não mede nada até voltar a aparecer
function painelVisivel() {
  if (document.hidden) return false;
  try { return !window.frameElement || window.frameElement.offsetWidth > 0; } catch { return true; }
}

async function lerSistema() {
  if (!painelVisivel()) return;
  try {
    const d = await api("GET", "/sistema");
    monitor.ultimo = d;
    const empurrar = (k, v) => { monitor.hist[k].push(v); if (monitor.hist[k].length > HIST) monitor.hist[k].shift(); };
    empurrar("cpu", d.cpu); empurrar("ram", d.ram); empurrar("gpu", d.gpu ? d.gpu.uso : null);
    if (estado.secao === "monitor") atualizarMonitor();
  } catch { /* servidor ocupado: tenta na próxima */ }
}

function cartaoMetrica(id, ic, rotulo) {
  return h("div", { class: "cartao metrica-viva", id: `m-${id}` },
    h("div", { class: "rotulo" }, icone(ic), rotulo),
    h("div", { class: "valor-grande" }, h("span", { class: "num" }, "–"), h("span", { class: "unidade" }, "%")),
    h("div", { class: "detalhe" }, " "),
    h("div", { class: "grafico", role: "img", "aria-label": `${rotulo} nos últimos 2 minutos` }),
    h("div", { class: "extra" }));
}

function telaMonitor() {
  if (!monitor.timer) {
    lerSistema();
    monitor.timer = setInterval(lerSistema, 2000);
  }
  setTimeout(atualizarMonitor, 0);
  return h("div", {},
    h("div", { class: "grade-monitor" },
      cartaoMetrica("cpu", "cpu", "CPU"), cartaoMetrica("ram", "database", "Memória RAM"), cartaoMetrica("gpu", "device-desktop", "GPU")),
    h("p", { class: "dica" }, "Atualiza a cada 2 segundos enquanto esta aba está aberta; fora dela, nada é medido."));
}

// gráfico de linha de uma série, eixo fixo 0–100%, com dica ao passar o mouse
function grafico(alvo, valores, rotulo) {
  // desenha na largura real do cartão (sem esticar: textos do eixo ficam nítidos)
  const L = Math.max(200, Math.round(alvo.clientWidth || 300)), A = 84, m = { t: 6, d: 34, b: 6, e: 4 };
  const ns = "http://www.w3.org/2000/svg";
  const el = (tag, at) => { const x = document.createElementNS(ns, tag); for (const k in at) x.setAttribute(k, at[k]); return x; };
  const svg = el("svg", { viewBox: `0 0 ${L} ${A}`, class: "spark" });
  const x = (i) => m.e + (i + (HIST - valores.length)) * ((L - m.e - m.d) / (HIST - 1));
  const y = (v) => m.t + (1 - v / 100) * (A - m.t - m.b);
  for (const g of [0, 50, 100]) {
    svg.append(el("line", { x1: m.e, x2: L - m.d, y1: y(g), y2: y(g), class: "grade-linha" }));
    const t = el("text", { x: L - m.d + 6, y: y(g) + 3, class: "eixo" }); t.textContent = `${g}%`; svg.append(t);
  }
  const pts = valores.map((v, i) => (v == null ? null : [x(i), y(v)])).filter(Boolean);
  if (pts.length > 1) {
    const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
    svg.append(el("path", { d: `${d}L${pts.at(-1)[0]},${y(0)}L${pts[0][0]},${y(0)}Z`, class: "area" }));
    svg.append(el("path", { d, class: "linha-serie" }));
    const u = pts.at(-1);
    svg.append(el("circle", { cx: u[0], cy: u[1], r: 3.5, class: "ponto-final" }));
  }
  const mira = el("line", { y1: m.t, y2: A - m.b, class: "mira", visibility: "hidden" });
  const marca = el("circle", { r: 4, class: "ponto-final", visibility: "hidden" });
  svg.append(mira, marca);
  const dica = h("div", { class: "dica-grafico", hidden: true });
  svg.addEventListener("mousemove", (ev) => {
    const caixa = svg.getBoundingClientRect();
    const px = ((ev.clientX - caixa.left) / caixa.width) * L;
    let i = Math.round((px - m.e) / ((L - m.e - m.d) / (HIST - 1))) - (HIST - valores.length);
    i = Math.max(0, Math.min(valores.length - 1, i));
    const v = valores[i];
    if (v == null) return;
    mira.setAttribute("x1", x(i)); mira.setAttribute("x2", x(i)); mira.setAttribute("visibility", "visible");
    marca.setAttribute("cx", x(i)); marca.setAttribute("cy", y(v)); marca.setAttribute("visibility", "visible");
    const seg = (valores.length - 1 - i) * 2;
    dica.textContent = `${rotulo}: ${Math.round(v)}% · ${seg ? `há ${seg} s` : "agora"}`;
    dica.hidden = false;
    dica.style.left = `${Math.min(caixa.width - 120, Math.max(0, ev.clientX - caixa.left - 50))}px`;
  });
  svg.addEventListener("mouseleave", () => { mira.setAttribute("visibility", "hidden"); marca.setAttribute("visibility", "hidden"); dica.hidden = true; });
  alvo.replaceChildren(svg, dica);
}

function atualizarMonitor() {
  const d = monitor.ultimo;
  if (!d) return;
  const preencher = (id, valor, detalhe, extra, rotulo) => {
    const c = $(`#m-${id}`);
    if (!c) return;
    c.querySelector(".num").textContent = valor == null ? "–" : Math.round(valor);
    c.querySelector(".detalhe").textContent = detalhe;
    c.querySelector(".extra").replaceChildren(...extra);
    grafico(c.querySelector(".grafico"), monitor.hist[id], rotulo);
  };
  const item = (ic, texto) => h("span", { class: "item-extra" }, icone(ic), texto);
  preencher("cpu", d.cpu, `${d.cpu_nucleos} núcleos lógicos${d.cpu_ghz ? ` · ${d.cpu_ghz} GHz` : ""}`,
    [item("cpu", `AEGIS usa ${d.aegis_ram_mb} MB de RAM`)], "CPU");
  preencher("ram", d.ram, `${d.ram_usada_gb} de ${d.ram_total_gb} GB em uso`, [], "RAM");
  if (d.gpu) {
    preencher("gpu", d.gpu.uso, d.gpu.nome,
      [item("database", `VRAM ${d.gpu.vram_usada_gb}/${d.gpu.vram_total_gb} GB (${Math.round(d.gpu.vram)}%)`),
       item("temperature", `${Math.round(d.gpu.temp)} °C`)], "GPU");
  } else {
    preencher("gpu", null, "GPU NVIDIA indisponível (sem nvidia-smi)", [], "GPU");
  }
}

// API da janela nativa: no Painel embutido ela existe na janela de cima (mesma origem)
function apiNativa() {
  try { return window.pywebview?.api || window.parent?.pywebview?.api || null; } catch { return null; }
}

// ------------------------------------------------------------------ tela: programas
function telaProgramas() {
  const progs = estado.rascunho;
  const msg = h("p", { class: "msg" });
  const caminho = h("input", { class: "cresce", placeholder: "C:\\Program Files\\Discord\\Discord.exe", "aria-label": "Caminho do programa" });
  const nome = h("input", { placeholder: "Discord", maxlength: 40, "aria-label": "Nome falado", style: "width:180px" });
  const nativo = apiNativa();
  const procurar = nativo?.escolher_exe
    ? botao("Procurar", async () => {
        const c = await nativo.escolher_exe();
        if (c) { caminho.value = c; await validar(); }
      }, { ic: "folder" })
    : null;
  async function validar() {
    const r = await api("POST", "/programas/validar", { caminho: caminho.value });
    msg.className = `msg ${r.ok ? "ok" : "erro"}`; msg.textContent = r.mensagem;
    if (r.ok) { caminho.value = r.caminho; if (!nome.value) nome.value = r.nome_sugerido; }
    return r.ok;
  }
  const adicionar = async () => {
    if (!caminho.value.trim()) { msg.className = "msg erro"; msg.textContent = "Informe o caminho do .exe."; return; }
    if (!(await validar())) return;
    if (!nome.value.trim()) { msg.className = "msg erro"; msg.textContent = "Dê um nome para falar."; return; }
    const ids = [...estado.catalogo.programas_fixos.map((p) => p.id), ...progs.map((p) => p.id)];
    progs.push({ id: slug(nome.value, ids), nome: nome.value.trim(), caminho: caminho.value.trim() });
    marcarSujo(); render();
  };
  return h("div", {},
    h("div", { class: "cartao" }, h("h2", {}, "Cadastrados por você"),
      progs.length
        ? h("ul", { class: "lista-simples" }, progs.map((p, i) => h("li", {}, icone("apps"),
            h("span", {}, p.nome), h("span", { class: "cresce etiqueta", title: p.caminho }, p.caminho),
            botao("", () => {
              const usado = estado.cfg.rotinas.find((r) => r.acoes.some((a) => a.alvo === p.id));
              if (usado) return mostrarErros([{ mensagem: `“${p.nome}” é usado pela rotina “${usado.nome}”. Remova de lá primeiro.` }]);
              progs.splice(i, 1); marcarSujo(); render();
            }, { classe: "icone fantasma", ic: "trash", titulo: `Remover ${p.nome}` }))))
        : h("p", { class: "suave" }, "Nenhum ainda. Depois de salvar, diga “Sócrates, abre o Discord”."),
      h("div", { class: "bloco" }, h("h2", {}, "Adicionar programa"),
        h("div", { class: "linha" }, caminho, procurar), h("div", { class: "linha", style: "margin-top:8px" }, nome,
          botao("Validar", validar, { ic: "check" }), botao("Adicionar", adicionar, { ic: "plus" })), msg,
        h("p", { class: "dica" }, "Só arquivos .exe que existem no disco. O AEGIS abre o programa direto, sem linha de comando nem argumentos."))),
    h("div", { class: "cartao" }, h("h2", {}, "Já incluídos no AEGIS"),
      h("div", { class: "fichas" }, estado.catalogo.programas_fixos.map((p) => h("span", { class: "ficha opcao" }, p.nome)))));
}

// ------------------------------------------------------------------ tela: agente
function telaAgente() {
  const a = estado.rascunho;
  const seg = (opcoes, atual, aoEscolher, rotulo) => h("div", { class: "segmentado", role: "group", "aria-label": rotulo },
    opcoes.map(([v, n]) => h("button", { type: "button", class: v === atual ? "marcado" : "", "aria-pressed": v === atual ? "true" : "false",
      onclick: () => { aoEscolher(v); marcarSujo(); render(); } }, n)));
  return h("div", { style: "max-width:680px" },
    h("div", { class: "cartao" },
      h("h2", {}, "Cérebro"),
      seg([["auto", "Automático"], ["claude", "Claude"], ["ollama", "Ollama (local)"]], a.motor, (v) => (a.motor = v), "Cérebro"),
      h("p", { class: "dica" }, "Automático usa o Claude quando houver créditos e internet, e o modelo local como reserva."),
      h("div", { class: "bloco" }, h("h2", {}, "Esforço do Claude"),
        seg([["low", "Rápido"], ["medium", "Equilibrado"], ["high", "Caprichado"]], a.esforco, (v) => (a.esforco = v), "Esforço"),
        h("p", { class: "dica" }, "Mais esforço = respostas mais elaboradas, porém mais lentas e caras."))),
    h("div", { class: "cartao" },
      h("div", { class: "linha" }, h("div", { class: "cresce" }, h("h2", { style: "margin:0" }, "Agente de computador"),
        h("p", { class: "dica" }, "O Claude vê a tela e usa mouse e teclado. Pede confirmação por voz antes de ações sensíveis. Pare com ESC.")),
        chave(a.computador, (e) => { a.computador = e.target.checked; marcarSujo(); }, "Agente de computador ligado")),
      h("div", { class: "bloco" },
        h("label", { class: "campo" }, h("span", {}, "Máximo de rodadas por tarefa: ", h("b", { id: "leitura-turnos" }, a.max_turnos)),
          h("input", { type: "range", min: 5, max: 40, step: 1, value: a.max_turnos,
            oninput: (e) => { a.max_turnos = Number(e.target.value); $("#leitura-turnos").textContent = a.max_turnos; marcarSujo(); } })))));
}

// ------------------------------------------------------------------ conexão ao vivo (estado do AEGIS)
function conectar() {
  const ws = new WebSocket(`ws://${location.host}/ws?token=${encodeURIComponent(token)}`);
  ws.onopen = () => $("#conexao").classList.remove("off");
  ws.onclose = (e) => { $("#conexao").classList.add("off"); if (e.code !== 1008) setTimeout(conectar, 3000); };
  ws.onmessage = async (m) => {
    const ev = JSON.parse(m.data);
    if (ev.tipo === "nivel") {
      const b = document.getElementById("nivel-vivo");
      if (b) b.style.width = `${Math.min(100, Math.round(ev.valor * 100))}%`;
      return;
    }
    // outra janela (ou uma tarefa "uma vez") mudou a configuração: atualiza se não houver edição em curso
    if (ev.tipo === "config" && !estado.sujo) {
      const r = await api("GET", "/config");
      estado.cfg = r.config;
      const c = SECOES[estado.secao].chave;
      if (c) estado.rascunho = copiar(estado.cfg[c]);
      render();
    }
  };
}

// ------------------------------------------------------------------ início
async function iniciar() {
  document.querySelectorAll(".item").forEach((b) => b.addEventListener("click", () => irPara(b.dataset.secao)));
  $("#btn-salvar").addEventListener("click", salvar);
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); salvar(); }
  });
  window.addEventListener("beforeunload", (e) => { if (estado.sujo) { e.preventDefault(); e.returnValue = ""; } });
  try {
    const [cfg, catalogo, proximos] = await Promise.all([api("GET", "/config"), api("GET", "/catalogo"), api("GET", "/tarefas/proximos")]);
    estado.cfg = cfg.config; estado.avisos = cfg.avisos; estado.catalogo = catalogo; estado.proximos = proximos;
  } catch (e) {
    $("#corpo").replaceChildren(h("div", { class: "vazio" }, icone("alert-triangle"),
      h("div", {}, e.status === 401 ? "Sessão inválida. Abra o painel pelo botão de engrenagem do AEGIS." : `Não consegui carregar: ${e.message}`)));
    return;
  }
  api("GET", "/vozes").then((r) => { estado.vozes = r.vozes; estado.vozesOffline = r.offline; if (estado.secao === "voz") render(); })
    .catch(() => {});
  const inicial = location.hash.slice(1);
  irPara(SECOES[inicial] ? inicial : "inicio");
  conectar();
}
iniciar();
window.aegisPainel = estado; // inspeção nos testes
