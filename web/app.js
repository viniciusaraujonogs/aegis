// AEGIS — interface compacta: orbe + lista de comandos executados (v3.1)
import { criarOrbe } from "./orbe.js";
import { criarNucleo } from "./nucleo.js";  // só o ícone do topo

const $ = (s) => document.querySelector(s);
const params = new URLSearchParams(location.search);
const token = params.get("token") || "";
const MODO = params.get("modo") === "mini" ? "mini" : "normal";
document.body.dataset.modo = MODO;

const TEXTO_ESTADO = {
  iniciando: "Inicializando",
  dormindo: "Aguardando “Sócrates”",  // trocado pela palavra configurada no Painel
  ouvindo: "Ouvindo",
  pensando: "Processando",
  falando: "Falando",
};
const MAX_COMANDOS = 80;

const orbe = criarOrbe($("#orbe"));
if (!orbe) document.body.classList.add("sem-webgl");
criarNucleo($("#marca-icone"), { forma: "quadrado", animar: false, inicial: "dormindo", fases: [0.6, 0.3] });

const api = () => window.pywebview?.api; // existe só dentro da janela nativa

// ---------------------------------------------------------------- estado
function definirEstado(estado) {
  document.body.dataset.estado = estado;
  $("#estado").textContent = TEXTO_ESTADO[estado] || estado;
  orbe?.definirEstado(estado);
}

// ---------------------------------------------------------------- lista de comandos
let atual = null; // <li> do comando em andamento
const hora = (t) =>
  new Date((t || Date.now() / 1000) * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });

function novoComando(texto, t) {
  const lista = $("#comandos");
  lista.querySelector(".vazio")?.remove();
  lista.querySelector(".ativo")?.classList.remove("ativo");
  const li = document.createElement("li");
  li.className = "ativo";
  const p = document.createElement("div");
  p.className = "pedido";
  const tm = document.createElement("time");
  tm.textContent = hora(t);
  p.append(tm, document.createTextNode(texto));
  li.append(p);
  lista.prepend(li);
  while (lista.children.length > MAX_COMANDOS) lista.lastChild.remove();
  atual = li;
  return li;
}

function anexar(classe, texto) {
  if (!atual) return;
  const el = document.createElement("span");
  el.className = classe;
  el.textContent = texto;
  atual.append(el);
}

// Logs que representam ações executadas viram "etiquetas" no comando atual:
//   CLAUDE: abrir_youtube({'termo': 'lofi'})   AGENTE: status_gpu({})
//   NLU[regex]: abrir_app alvo='chrome' termo=''
const RE_FERRAMENTA = /^(?:CLAUDE|AGENTE|COMPUTADOR):\s*([a-z_]+)\((.*)\)$/s;
const RE_NLU = /^NLU\[(\w+)\]:\s*([a-z_]+)(?:\s+alvo='([^']*)')?(?:\s+termo='([^']*)')?/;
function etiquetaDe(texto) {
  let m = RE_FERRAMENTA.exec(texto);
  if (m) {
    const args = m[2].replace(/^\{|\}$/g, "").replace(/'[a-z_]+':\s*/g, "").trim();
    return args ? `${m[1]} · ${args}` : m[1];
  }
  m = RE_NLU.exec(texto);
  if (m && m[1] !== "claude" && m[2] !== "conversa" && m[2] !== "perguntar") {
    return [m[2], m[3], m[4]].filter(Boolean).join(" · ");
  }
  return null;
}

// ---------------------------------------------------------------- eventos
// modo de contexto ativo (Trabalho, Foco...): etiqueta no canto do orbe
function mostrarModo(modo) {
  const el = $("#modo-ativo");
  el.hidden = !modo;
  el.textContent = modo ? `Modo ${modo.nome}` : "";
}

function tratar(ev) {
  switch (ev.tipo) {
    case "inicial":
      if (ev.ativacao) TEXTO_ESTADO.dormindo = `Aguardando “${ev.ativacao}”`;
      $("#comandos").replaceChildren();
      atual = null;
      ev.historico.forEach((h) => tratar(h));
      if (!$("#comandos").children.length) {
        const li = document.createElement("li");
        li.className = "vazio";
        li.textContent = `Diga “${ev.ativacao || "Sócrates"}” para começar.`;
        $("#comandos").append(li);
      }
      definirEstado(ev.estado);
      mostrarModo(ev.modo);
      if (ev.motor) {
        $("#motor").textContent = `${ev.motor.nome} · ${ev.motor.modelo}`;
        $("#motor").title = ev.motor.local ? "Rodando 100% local" : "Rodando na nuvem (Anthropic)";
      }
      break;
    case "status":
      definirEstado(ev.estado);
      if (ev.estado === "dormindo") $("#comandos .ativo")?.classList.remove("ativo");
      break;
    case "config":
      if (ev.ativacao) {
        TEXTO_ESTADO.dormindo = `Aguardando “${ev.ativacao}”`;
        const vazio = $("#comandos .vazio");
        if (vazio) vazio.textContent = `Diga “${ev.ativacao}” para começar.`;
      }
      if (ev.motor) $("#motor").textContent = `${ev.motor.nome} · ${ev.motor.modelo}`;
      break;
    case "modo":
      mostrarModo(ev.modo);
      break;
    case "agente":
      document.body.dataset.agente = ev.ativo ? "1" : "0";
      $("#btn-parar").hidden = !ev.ativo;
      break;
    case "nivel":
      orbe?.definirNivel(ev.valor);
      break;
    case "voce":
      novoComando(ev.texto, ev.t);
      break;
    case "log": {
      const etiqueta = etiquetaDe(ev.texto);
      if (etiqueta) anexar("ferramenta", etiqueta);
      else if (ev.nivel === "erro") anexar("erro", ev.texto);
      break;
    }
    case "fala":
      if (atual && !atual.querySelector(".resposta")) anexar("resposta", ev.texto);
      break;
  }
}
window.aegisSimular = tratar; // testes no console: aegisSimular({tipo: "status", estado: "falando"})

// ---------------------------------------------------------------- conexão
let ws = null;
let espera = 500;
function conectar() {
  ws = new WebSocket(`ws://${location.host}/ws?token=${encodeURIComponent(token)}`);
  ws.onopen = () => { espera = 500; $("#conexao").classList.remove("off"); };
  ws.onmessage = (m) => {
    try { tratar(JSON.parse(m.data)); } catch (e) { console.error("evento inválido", e); }
  };
  ws.onclose = (e) => {
    $("#conexao").classList.add("off");
    if (e.code === 1008) return; // token errado: não adianta insistir
    setTimeout(conectar, espera);
    espera = Math.min(espera * 2, 8000);
  };
}
conectar();

function enviar(obj) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

// ---------------------------------------------------------------- controles
$("#btn-ouvir").addEventListener("click", () => enviar({ acao: "ouvir" }));
$("#btn-parar").addEventListener("click", () => enviar({ acao: "parar_agente" }));
// Painel na mesma janela, à direita do orbe; as seções ficam no trilho à esquerda do orbe.
// Abrir e fechar têm um fade curto. A escolha (aberto/fechado) fica lembrada.
const CHAVE_PAINEL = "aegis.painel";
const SEM_MOVIMENTO = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const FADE_MS = SEM_MOVIMENTO ? 0 : 220;
let secaoAtual = "inicio";
let fadeTimer = null;

function marcarTrilho() {
  const aberto = document.body.dataset.painel === "aberto";
  document.querySelectorAll(".trilho-item").forEach((b) => {
    const ativo = aberto && b.dataset.secao === secaoAtual;
    b.classList.toggle("ativo", ativo);
    b.setAttribute("aria-pressed", String(ativo));
  });
}

function mostrarPainel(aberto, { ajustarJanela = true, secao = null } = {}) {
  const quadro = $("#painel-embutido");
  if (secao) secaoAtual = secao;
  clearTimeout(fadeTimer);
  if (aberto) {
    if (!quadro.getAttribute("src")) quadro.src = `/painel?token=${encodeURIComponent(token)}&embutido=1#${secaoAtual}`;
    if (ajustarJanela && document.body.dataset.painel !== "aberto") api()?.ajustar_largura?.(true);  // alarga antes do fade
    quadro.hidden = false;
    requestAnimationFrame(() => requestAnimationFrame(() => quadro.classList.add("visivel")));
  } else {
    quadro.classList.remove("visivel");
    fadeTimer = setTimeout(() => {
      quadro.hidden = true;
      if (ajustarJanela) api()?.ajustar_largura?.(false);   // estreita depois do fade
    }, FADE_MS);
  }
  document.body.dataset.painel = aberto ? "aberto" : "fechado";
  $("#btn-painel").setAttribute("aria-pressed", String(aberto));
  try { localStorage.setItem(CHAVE_PAINEL, aberto ? "1" : "0"); } catch { /* sem armazenamento */ }
  marcarTrilho();
}

// pede ao Painel (mesma origem) para trocar de seção; ele pode recusar se houver edição não salva
function irParaSecao(secao) {
  const p = $("#painel-embutido").contentWindow?.aegisIrPara;
  if (p) {
    p(secao);
    secaoAtual = $("#painel-embutido").contentWindow.aegisPainel?.secao || secao;
  } else {
    secaoAtual = secao;
  }
  marcarTrilho();
}

document.querySelectorAll(".trilho-item").forEach((b) => b.addEventListener("click", () => {
  const aberto = document.body.dataset.painel === "aberto";
  if (aberto && b.dataset.secao === secaoAtual) return mostrarPainel(false);   // mesmo ícone: fecha
  if (!aberto) {
    irParaSecao(b.dataset.secao);
    mostrarPainel(true);
  } else {
    irParaSecao(b.dataset.secao);
  }
}));
$("#btn-painel").addEventListener("click", () => mostrarPainel(document.body.dataset.painel !== "aberto"));
if (MODO === "normal") {
  let salvo = null;
  try { salvo = localStorage.getItem(CHAVE_PAINEL); } catch { /* sem armazenamento */ }
  const aberto = salvo !== "0";  // padrão: tudo na mesma tela
  // a janela nativa já nasce larga; só estreita se o usuário tinha fechado o Painel
  mostrarPainel(aberto, { ajustarJanela: false });
  if (!aberto) {
    if (api()) api().ajustar_largura?.(false);
    else window.addEventListener("pywebviewready", () => api()?.ajustar_largura?.(false), { once: true });
  }
}
const agenteAtivo = () => document.body.dataset.agente === "1";
$("#btn-mini").addEventListener("click", () => api()?.mini());
if (!api() && MODO === "normal") {
  // no navegador comum não existe janela mini; o botão só aparece na janela nativa
  window.addEventListener("pywebviewready", () => ($("#btn-mini").hidden = false));
  $("#btn-mini").hidden = true;
}

document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.code === "Space") {
    e.preventDefault();
    enviar({ acao: "ouvir" });
  } else if (e.key === "Escape" && MODO === "mini") {
    api()?.normal();
  }
});

// modo mini: clique = ouvir, duplo clique = voltar à janela completa
if (MODO === "mini") {
  let timer = null;
  const area = $(".orbe-area");
  area.title = "Clique: ouvir (ou parar o agente) · Duplo clique: janela completa · Arraste para mover";
  area.addEventListener("click", () => {
    clearTimeout(timer);
    // com o agente de computador rodando, clicar no orbe PARA o agente
    timer = setTimeout(() => enviar({ acao: agenteAtivo() ? "parar_agente" : "ouvir" }), 260);
  });
  area.addEventListener("dblclick", () => {
    clearTimeout(timer);
    api()?.normal();
  });
}
