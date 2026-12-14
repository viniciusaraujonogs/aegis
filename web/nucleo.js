// AEGIS — Núcleo gravitacional (v3.4). Substitui o orbe de partículas.
// Fundo preto; dentro, um núcleo escuro com anel de luz neon, um disco de partículas e
// dois elétrons orbitando (órbita vermelha e órbita azul, com brilho). Cor e velocidade mudam com o estado,
// e o núcleo pulsa com a voz. SVG puro, sem WebGL. Código original do projeto AEGIS.

const NS = "http://www.w3.org/2000/svg";

// Fundo do ícone: preto. Neon: órbita vermelha, órbita azul e o disco do núcleo,
// que muda com o estado (verde aguardando). acc = tom principal, luz = realce.
const FUNDO = [["0", "#1C2029"], [".55", "#0A0B10"], ["1", "#020203"]];
const ORBITAS = ["#FF3B5C", "#3DA5FF"];          // vermelho e azul neon
export const ESTADOS = {
  iniciando: { acc: "#8A95A5", luz: "#D6DCE5", vel: 0.25 },
  dormindo:  { acc: "#2BFF88", luz: "#B8FFD6", vel: 0.35 },   // verde neon
  ouvindo:   { acc: "#2BFF88", luz: "#B8FFD6", vel: 0.9 },    // verde neon
  pensando:  { acc: "#3DA5FF", luz: "#B5DCFF", vel: 2.4 },    // azul neon
  falando:   { acc: "#FF3B5C", luz: "#FFB3C1", vel: 1.1 },    // vermelho neon
};

let seq = 0;

function el(nome, attrs = {}, pai) {
  const e = document.createElementNS(NS, nome);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (pai) pai.appendChild(e);
  return e;
}

function rgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function hex([r, g, b]) {
  return "#" + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
}
function misturar(a, b, t) {
  return a.map((v, i) => v + (b[i] - v) * t);
}

/**
 * Desenha o Núcleo dentro de `alvo` (um elemento HTML).
 * forma: "esfera" (janela do app) ou "quadrado" (ícone do app).
 * inicial: estado das cores ao abrir; fases: posições fixas (ícone parado).
 * Retorna { definirEstado(nome), definirNivel(0..1), svg }.
 */
export function criarNucleo(alvo, { forma = "esfera", animar = true, inicial = "iniciando", fases = null } = {}) {
  const n = ++seq;
  const svg = el("svg", { viewBox: "0 0 200 200", role: "img", "aria-label": "AEGIS" });
  const defs = el("defs", {}, svg);
  const lil = el("radialGradient", { id: `nL${n}`, cx: "34%", cy: "26%", r: "85%" }, defs);
  FUNDO.forEach(([o, c]) => el("stop", { offset: o, "stop-color": c }, lil));
  const brilho = el("linearGradient", { id: `nB${n}`, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el("stop", { offset: 0, "stop-color": "#fff", "stop-opacity": ".10" }, brilho);
  el("stop", { offset: 1, "stop-color": "#fff", "stop-opacity": "0" }, brilho);
  const nucleo = el("radialGradient", { id: `nN${n}`, cx: "38%", cy: "32%", r: "75%" }, defs);
  el("stop", { offset: 0, "stop-color": "#2A2F3A" }, nucleo);
  el("stop", { offset: ".55", "stop-color": "#0B0D12" }, nucleo);
  el("stop", { offset: 1, "stop-color": "#000000" }, nucleo);
  const disco = el("linearGradient", { id: `nD${n}`, x1: 0, y1: 0, x2: 1, y2: 0 }, defs);
  const sd = [0, 0.5, 1].map((o) => el("stop", { offset: o }, disco));
  const bola = el("radialGradient", { id: `nE${n}`, cx: "35%", cy: "30%", r: "70%" }, defs);
  const sb = [el("stop", { offset: 0, "stop-color": "#FFF4DC" }, bola), el("stop", { offset: 0.45 }, bola), el("stop", { offset: 1 }, bola)];
  const sombra = el("filter", { id: `nS${n}`, x: "-30%", y: "-30%", width: "160%", height: "170%" }, defs);
  el("feDropShadow", { dx: 0, dy: 5, stdDeviation: 5, "flood-color": "#000", "flood-opacity": ".55" }, sombra);
  // brilho neon: a forma + uma cópia desfocada por baixo
  const neon = el("filter", { id: `nG${n}`, x: "-50%", y: "-50%", width: "200%", height: "200%" }, defs);
  el("feGaussianBlur", { in: "SourceGraphic", stdDeviation: 2.6, result: "b" }, neon);
  const mg = el("feMerge", {}, neon);
  el("feMergeNode", { in: "b" }, mg);
  el("feMergeNode", { in: "b" }, mg);
  el("feMergeNode", { in: "SourceGraphic" }, mg);

  if (forma === "quadrado") {
    el("rect", { x: 10, y: 8, width: 180, height: 180, rx: 44, fill: `url(#nL${n})`, filter: `url(#nS${n})` }, svg);
    el("rect", { x: 10.5, y: 8.5, width: 179, height: 179, rx: 43.5, fill: "none", stroke: "#fff", "stroke-opacity": ".10" }, svg);
    el("rect", { x: 18, y: 14, width: 164, height: 74, rx: 36, fill: `url(#nB${n})` }, svg);
  } else {
    el("circle", { cx: 100, cy: 100, r: 96, fill: `url(#nL${n})`, filter: `url(#nS${n})` }, svg);
    el("ellipse", { cx: 88, cy: 52, rx: 58, ry: 30, fill: `url(#nB${n})` }, svg);
  }
  const mundo = el("g", { ...(forma === "quadrado" ? { transform: "translate(100 98) scale(.8) translate(-100 -100)" } : {}), filter: `url(#nG${n})` }, svg);

  // órbitas dos elétrons (atrás) e núcleo inclinado com o disco
  const tras = el("g", {}, mundo);
  const orbitas = [28, -28].map((ang, i) => {
    el("ellipse", { cx: 100, cy: 100, rx: 82, ry: 30, fill: "none", stroke: ORBITAS[i], "stroke-opacity": ".9", "stroke-width": 1.8, transform: `rotate(${ang} 100 100)` }, tras);
    return { ang: (ang * Math.PI) / 180, f: fases ? fases[0] + 2.2 * (ang < 0) : Math.random() * 6.28, rastro: [], cor: ORBITAS[i] };
  });
  const sis = el("g", { transform: "rotate(-8 100 100)" }, mundo);
  el("path", { d: "M52 100 A48 11 0 0 1 148 100", fill: "none", stroke: `url(#nD${n})`, "stroke-width": 4, opacity: 0.85 }, sis);
  const ptras = el("g", {}, sis);
  el("path", { d: "M70 100 A30 28 0 0 1 130 100", fill: "none", stroke: `url(#nD${n})`, "stroke-width": 3, opacity: 0.85 }, sis);
  const corpo = el("circle", { cx: 100, cy: 100, r: 23, fill: `url(#nN${n})` }, sis);
  const anel = el("circle", { cx: 100, cy: 100, r: 25, fill: "none", "stroke-width": 1.4 }, sis);
  el("path", { d: "M52 100 A48 11 0 0 0 148 100", fill: "none", stroke: `url(#nD${n})`, "stroke-width": 5 }, sis);
  const pfrente = el("g", {}, sis);
  const frente = el("g", {}, mundo);
  orbitas.forEach((o) => {
    o.rastro = [0, 1, 2, 3].map((k) => el("circle", { r: 5 - k, fill: k ? o.cor : "#FFFFFF", stroke: o.cor, "stroke-width": k ? 0 : 1.6, opacity: 1 - k * 0.22 }));
  });
  const parts = Array.from({ length: 18 }, (_, i) => {
    const t = 0.8 + Math.random() * 1.6;
    const r = fases ? 30 + ((i * 7) % 20) : 30 + Math.random() * 20;
    return { r, f: fases ? i * 0.349 + fases[1] : Math.random() * 6.28, claro: Math.random() < 0.5, c: el("circle", { r: t * 0.8 }) };
  });

  alvo.replaceChildren(svg);

  // ---------- estado (com transição suave de cor) ----------
  let estado = ESTADOS[inicial] ? inicial : "iniciando";
  let corAcc = rgb(ESTADOS[estado].acc);
  let corLuz = rgb(ESTADOS[estado].luz);
  let vel = ESTADOS[estado].vel;
  let nivel = 0;
  let nivelAlvo = 0;

  function pintar() {
    const a = hex(corAcc);
    const l = hex(corLuz);
    sd[0].setAttribute("stop-color", l);
    sd[1].setAttribute("stop-color", a);
    sd[2].setAttribute("stop-color", l);
    sb[1].setAttribute("stop-color", l);
    sb[2].setAttribute("stop-color", a);
    anel.setAttribute("stroke", l);
    parts.forEach((p) => p.c.setAttribute("fill", p.claro ? l : a));
  }
  pintar();

  function posicionar(dt, t) {
    orbitas.forEach((o, i) => {
      o.f += vel * 0.8 * (1.6 + i * 0.35) * dt;
      o.rastro.forEach((c, k) => {
        const f = o.f - k * 0.16;
        const lx = 82 * Math.cos(f);
        const ly = 30 * Math.sin(f);
        c.setAttribute("cx", (100 + lx * Math.cos(o.ang) - ly * Math.sin(o.ang)).toFixed(2));
        c.setAttribute("cy", (100 + lx * Math.sin(o.ang) + ly * Math.cos(o.ang)).toFixed(2));
        const pai = Math.sin(f) < 0 ? tras : frente;
        if (c.parentNode !== pai) pai.appendChild(c);
      });
    });
    parts.forEach((p) => {
      p.f += ((vel * dt * 24) / Math.pow(p.r, 1.5)) * 4.2;
      p.c.setAttribute("cx", (100 + p.r * Math.cos(p.f)).toFixed(2));
      p.c.setAttribute("cy", (100 + p.r * 0.23 * Math.sin(p.f)).toFixed(2));
      const pai = Math.sin(p.f) < 0 ? ptras : pfrente;
      if (p.c.parentNode !== pai) pai.appendChild(p.c);
    });
    // pulso: respiração lenta; falando, cadência de fala; ouvindo, segue o microfone
    let pulso = 1 + 0.015 * Math.sin(t * 1.6);
    if (estado === "falando") pulso += 0.05 * Math.abs(Math.sin(t * 7.3) * Math.sin(t * 2.9 + 1));
    pulso += nivel * 0.12;
    corpo.setAttribute("r", (23 * pulso).toFixed(2));
    anel.setAttribute("r", (25 * pulso).toFixed(2));
    anel.setAttribute("stroke-opacity", (0.55 + 0.45 * Math.sin(t * 2 * vel) ** 2).toFixed(2));
  }

  const reduzir = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  let antes = performance.now();
  let relogio = 0;
  function quadro(agora) {
    const dt = Math.min(0.05, (agora - antes) / 1000);
    antes = agora;
    relogio += dt;
    const alvoE = ESTADOS[estado] || ESTADOS.dormindo;
    const k = Math.min(1, dt * 4);
    corAcc = misturar(corAcc, rgb(alvoE.acc), k);
    corLuz = misturar(corLuz, rgb(alvoE.luz), k);
    vel += (alvoE.vel - vel) * Math.min(1, dt * 3);
    nivel += (nivelAlvo - nivel) * Math.min(1, dt * (nivelAlvo > nivel ? 18 : 6));
    pintar();
    posicionar(reduzir ? 0 : dt, reduzir ? 0 : relogio);
    requestAnimationFrame(quadro);
  }
  if (animar) requestAnimationFrame(quadro);
  else posicionar(0, 0);

  return {
    svg,
    definirEstado(novo) {
      estado = ESTADOS[novo] ? novo : "dormindo";
      if (estado !== "ouvindo") nivelAlvo = 0;
    },
    definirNivel(v) {
      nivelAlvo = estado === "ouvindo" ? Math.max(0, Math.min(1, v * 1.6)) : 0;
    },
  };
}

// compatibilidade com o app.js antigo
export function criarOrbe(alvo) {
  return criarNucleo(alvo);
}
