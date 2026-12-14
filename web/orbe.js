// AEGIS — orbe 3D (Three.js). Partículas numa esfera que respiram, reagem à voz
// e mudam de cor conforme o estado. Código original do projeto AEGIS.
import * as THREE from "three";

// v3.4: branco neon sobre o fundo preto (mais visível que as cores puras).
// aneis = traços externos, pontos = pontilhado, nucleo = orbe central.
// Cada estado só puxa o branco para um tom: aguardando branco puro, ouvindo
// esverdeado, pensando azulado, falando avermelhado. O nome do estado segue escrito
// abaixo do orbe, então ninguém depende só da cor.
const BRANCO = new THREE.Color("#FFFFFF");
const GELO = new THREE.Color("#E4EEFF");
const BRANCO_VERDE = new THREE.Color("#D9FFE9");
const BRANCO_AZUL = new THREE.Color("#D6E9FF");
const BRANCO_VERMELHO = new THREE.Color("#FFDCE3");
const CINZA = new THREE.Color("#A9B2C0");
const uma = (c) => ({ aneis: c, pontos: c, nucleo: c });
const CORES = {
  iniciando: uma(CINZA),
  dormindo: { aneis: GELO, pontos: BRANCO, nucleo: BRANCO },   // aguardando
  ouvindo: uma(BRANCO_VERDE),
  pensando: uma(BRANCO_AZUL),
  falando: uma(BRANCO_VERMELHO),
};
// agitação base, velocidade de rotação e "respiração" de cada estado
const PERFIL = {
  iniciando: { agit: 0.05, giro: 0.05, resp: 0.02 },
  dormindo: { agit: 0.08, giro: 0.08, resp: 0.035 },
  ouvindo: { agit: 0.16, giro: 0.15, resp: 0.02 },
  pensando: { agit: 0.22, giro: 0.6, resp: 0.05 },
  falando: { agit: 0.18, giro: 0.18, resp: 0.02 },
};

const RUIDO_GLSL = /* glsl */ `
  float hash(vec3 p) {
    p = fract(p * 0.3183099 + 0.1);
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }
  float ruido(vec3 x) {
    vec3 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x),
                   mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x),
                   mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
  }
`;

export function criarOrbe(canvas) {
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch (e) {
    return null; // sem WebGL: a página usa o círculo em CSS
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

  const cena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.set(0, 0, 4.4);

  const grupo = new THREE.Group();
  cena.add(grupo);

  // ---------- partículas (esfera de Fibonacci) ----------
  const N = 2600;
  const pos = new Float32Array(N * 3);
  const sementes = new Float32Array(N);
  const ouro = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {
    const y = 1 - (i / (N - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    const th = ouro * i;
    pos.set([Math.cos(th) * r, y, Math.sin(th) * r], i * 3);
    sementes[i] = Math.random();
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("semente", new THREE.BufferAttribute(sementes, 1));

  const uniforms = {
    uTempo: { value: 0 },
    uNivel: { value: 0 },
    uAgit: { value: 0.08 },
    uCor: { value: CORES.iniciando.pontos.clone() },
    uCorN: { value: CORES.iniciando.nucleo.clone() },
    uEscala: { value: renderer.getPixelRatio() },
  };
  const matPontos = new THREE.ShaderMaterial({
    uniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    vertexShader: /* glsl */ `
      ${RUIDO_GLSL}
      uniform float uTempo, uNivel, uAgit, uEscala;
      attribute float semente;
      varying float vBrilho;
      void main() {
        vec3 p = position;
        float n = ruido(p * 2.2 + vec3(uTempo * 0.35));
        float onda = sin(p.y * 9.0 + uTempo * 3.0) * 0.5 + 0.5;
        float desloc = (n - 0.5) * uAgit * 2.0 + uNivel * (0.25 + 0.35 * onda);
        p *= 1.0 + desloc;
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        gl_PointSize = (1.9 + semente * 1.8 + uNivel * 3.0) * uEscala * (3.6 / -mv.z);
        vBrilho = 0.6 + n * 0.5 + uNivel * 0.6;
      }`,
    fragmentShader: /* glsl */ `
      uniform vec3 uCor;
      varying float vBrilho;
      void main() {
        float d = length(gl_PointCoord - 0.5);
        if (d > 0.5) discard;
        float a = smoothstep(0.5, 0.0, d);
        gl_FragColor = vec4(uCor * vBrilho, a * 0.9);
      }`,
  });
  grupo.add(new THREE.Points(geo, matPontos));

  // ---------- núcleo brilhante (fresnel) ----------
  const matNucleo = new THREE.ShaderMaterial({
    uniforms,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    vertexShader: /* glsl */ `
      varying vec3 vN, vV;
      void main() {
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vN = normalize(normalMatrix * normal);
        vV = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */ `
      uniform vec3 uCorN; uniform float uNivel;
      varying vec3 vN, vV;
      void main() {
        float f = pow(1.0 - max(dot(vN, vV), 0.0), 2.4);
        float centro = pow(max(dot(vN, vV), 0.0), 6.0) * (0.10 + uNivel * 0.5);
        gl_FragColor = vec4(uCorN, f * 0.7 + centro);
      }`,
  });
  const nucleo = new THREE.Mesh(new THREE.SphereGeometry(0.62, 48, 48), matNucleo);
  grupo.add(nucleo);

  // ---------- anéis de HUD ----------
  const aneis = [];
  function anel(raio, arcos, inclinacao, velocidade, opacidade) {
    const pts = [];
    arcos.forEach(([ini, fim]) => {
      const passos = 64;
      for (let k = 0; k < passos; k++) {
        const a0 = ini + ((fim - ini) * k) / passos;
        const a1 = ini + ((fim - ini) * (k + 1)) / passos;
        pts.push(new THREE.Vector3(Math.cos(a0) * raio, Math.sin(a0) * raio, 0));
        pts.push(new THREE.Vector3(Math.cos(a1) * raio, Math.sin(a1) * raio, 0));
      }
    });
    const mat = new THREE.LineBasicMaterial({ color: CORES.iniciando.aneis.clone(), transparent: true, opacity: opacidade, blending: THREE.AdditiveBlending });
    const linhas = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), mat);
    linhas.rotation.x = inclinacao;
    linhas.userData.vel = velocidade;
    cena.add(linhas);
    aneis.push(linhas);
  }
  const T = Math.PI * 2;
  anel(1.55, [[0, T * 0.22], [T * 0.3, T * 0.55], [T * 0.62, T * 0.9]], 1.25, 0.25, 0.8);
  anel(1.72, [[0, T * 0.08], [T * 0.25, T * 0.33], [T * 0.5, T * 0.58], [T * 0.75, T * 0.83]], 1.1, -0.4, 0.65);
  anel(1.9, [[0, T]], 1.35, 0.05, 0.3);
  anel(1.35, [[T * 0.1, T * 0.4], [T * 0.6, T * 0.85]], -0.4, 0.6, 0.45);

  // ---------- estado e animação ----------
  let estado = "iniciando";
  let nivelAlvo = 0;
  let nivel = 0;
  const alvoCor = { ...CORES.iniciando };
  const corAneis = CORES.iniciando.aneis.clone();
  const perfil = { ...PERFIL.iniciando };
  const relogio = new THREE.Clock();
  const reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function redimensionar() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // afasta a câmera para que os anéis (raio ~2) sempre caibam na menor dimensão
    const meiaFov = THREE.MathUtils.degToRad(camera.fov / 2);
    const raio = 2.0;   // margem pequena: o orbe ocupa mais da área
    const distV = raio / Math.tan(meiaFov);
    const distH = (raio * 1.15) / (Math.tan(meiaFov) * camera.aspect);   // folga dos lados: os anéis passam perto da câmera
    camera.position.z = Math.max(distV, distH);
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(redimensionar).observe(canvas);
  redimensionar();

  function quadro() {
    const dt = Math.min(relogio.getDelta(), 0.05);
    const t = relogio.elapsedTime;
    const alvo = PERFIL[estado] || PERFIL.dormindo;
    for (const k in perfil) perfil[k] += (alvo[k] - perfil[k]) * Math.min(1, dt * 3);

    // falando: o áudio sai pelo Python, então simulamos a cadência da fala
    let entrada = nivelAlvo;
    if (estado === "falando") {
      entrada = 0.28 + 0.22 * Math.abs(Math.sin(t * 7.3) * Math.sin(t * 2.9 + 1.0));
    } else if (estado !== "ouvindo" && estado !== "dormindo") {
      entrada = 0;
    }
    nivel += (entrada - nivel) * Math.min(1, dt * (entrada > nivel ? 18 : 6));

    const kc = Math.min(1, dt * 4);
    uniforms.uCor.value.lerp(alvoCor.pontos, kc);
    uniforms.uCorN.value.lerp(alvoCor.nucleo, kc);
    corAneis.lerp(alvoCor.aneis, kc);
    uniforms.uTempo.value = reduzir ? 0 : t;
    uniforms.uNivel.value = nivel;
    uniforms.uAgit.value = perfil.agit;

    const resp = 1 + Math.sin(t * 1.6) * perfil.resp;
    grupo.scale.setScalar(resp);
    if (!reduzir) {
      grupo.rotation.y += dt * perfil.giro;
      grupo.rotation.x = Math.sin(t * 0.3) * 0.15;
      aneis.forEach((a) => {
        a.rotation.z += dt * a.userData.vel * (estado === "pensando" ? 3 : 1);
      });
    }
    aneis.forEach((a) => a.material.color.copy(corAneis));

    renderer.render(cena, camera);
    requestAnimationFrame(quadro);
  }
  requestAnimationFrame(quadro);

  return {
    definirEstado(novo) {
      estado = novo;
      Object.assign(alvoCor, CORES[novo] || CORES.dormindo);
    },
    definirNivel(v) {
      nivelAlvo = Math.max(0, Math.min(1, v * 1.6)); // fala normal fica ~0.3-0.6
    },
  };
}
