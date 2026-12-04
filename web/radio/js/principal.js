// Página /radio (cenário 2): a ligação rádio dos sensores de força da T2 até à costa.
// Os números vêm da API (/api/radio/balanco e /api/radio/curva, que chamam radio/fisica.py); sem API (GitHub
// Pages), de local.js e fisica.js, a tradução dos mesmos ficheiros. A página só desenha. A plataforma mexe-se
// com os dados do cenário 1 (a API ou a gravação: fonte.js), como na página do parque.
// O endereço pode trazer o estado inicial (?tec=lora:7&d=30&antena=yagi&hplat=15...) e forçar as entradas do
// momento (?hs=2.5&mare=0&apont=0, como nos valores de referência). window.__radio expõe o estado aos testes.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { Dados } from '../../js/dados.js';
import { posePlataforma } from '../../js/eixos.js';
import { abrirFonte } from '../../js/fonte.js';
import { animarTurbina, carregarModelo, prepararUnidade } from '../../js/unidade.js';
import { CenaRadio, X_TORRE } from './cena.js';
import { Grafico } from './grafico.js';
import * as local from './local.js';

const D_COSTA_KM = 18;
const K = { '2/3': '0.6666666666666666', '4/3': '', inf: 'inf' };   // '' = o k = 4/3 exato do fisica.py
// s, só para se ver (o rádio leva µs); encurtam quando o intervalo entre pacotes é curto (SF7: 4,1 s)
const DURACAO_CABO = 1.6, DURACAO_RADIO = 3.2;
const R = window.__radio = { pronto: false, erros: [], quadros: 0, pedidos: 0,
                             pacotes: { enviados: 0, recebidos: 0, perdidos: 0, lista: [], proximo_ms: null } };
window.addEventListener('error', e => R.erros.push(String(e.message || e)));
window.addEventListener('unhandledrejection', e => R.erros.push(String(e.reason && e.reason.message || e.reason)));

const FORMATOS = {};
const nf = casas => FORMATOS[casas] || (FORMATOS[casas] = new Intl.NumberFormat('pt-PT',
  { minimumFractionDigits: casas, maximumFractionDigits: casas }));
const num = (v, casas = 1) => (v === null || v === undefined || !Number.isFinite(v)) ? '—' : nf(casas).format(v);
const sinal = (v, casas = 1) => (v > 0 ? '+' : '') + num(v, casas);
const mmss = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

// ------------------------------------------------------------------ estado dos controlos
const s = { tec: 'lora', sf: 12, h_plat: 100, h_costa: 30, k: '4/3', pol: 'V', antena: 'omni', exagero: 30,
            d_km: D_COSTA_KM, forcar: {} };
const D_KM = [10, 60];

// o endereço pode trazer o estado inicial (para abrir a página já assim) e forçar as entradas do momento
(() => {
  const u = new URLSearchParams(location.search);
  const tec = u.get('tec');
  if (tec && /^(lora:(7|8|9|10|11|12)|nbiot|ltem|lte)$/.test(tec)) {
    const [t, sf] = tec.split(':');
    s.tec = t;
    if (sf) s.sf = Number(sf);
  }
  const entre = (nome, lo, hi) => {
    const v = u.get(nome) === null ? NaN : Number(u.get(nome));
    return Number.isFinite(v) && v >= lo && v <= hi ? v : null;
  };
  const d = entre('d', D_KM[0], D_KM[1]);
  if (d !== null) s.d_km = d;
  const hp = entre('hplat', 5, 100), hc = entre('hcosta', 10, 100);
  if (hp !== null) s.h_plat = hp;
  if (hc !== null) s.h_costa = hc;
  if (['2/3', '4/3', 'inf'].includes(u.get('k'))) s.k = u.get('k');
  if (['V', 'H'].includes(u.get('pol'))) s.pol = u.get('pol');
  if (['omni', 'yagi'].includes(u.get('antena'))) s.antena = u.get('antena');
  for (const [nome, lo, hi] of [['hs', 0, 20], ['mare', -5, 5], ['apont', 0, 90]]) {
    const v = entre(nome, lo, hi);
    if (v !== null) s.forcar[nome] = v;
  }
})();

// os parâmetros do pedido (o endereço da API, ou o local.js sem API)
function parametros(curva = false) {
  const q = { tec: s.tec, h_plat: s.h_plat, h_costa: s.h_costa, pol: s.pol };
  if (K[s.k]) q.k = K[s.k];
  if ('hs' in s.forcar) q.hs = s.forcar.hs;
  if ('mare' in s.forcar) q.mare = s.forcar.mare;
  if (!curva) {
    q.d_km = s.d_km;
    if (s.tec === 'lora') q.sf = s.sf;
    if (s.antena === 'yagi') q.antena = 'yagi';
    if ('apont' in s.forcar) q.apont = s.forcar.apont;
  }
  return q;
}

// ------------------------------------------------------------------ painel do balanço
function margemClasse(m) {
  if (m === null || m === undefined) return 'mau';
  return m > 10 ? 'bom' : m >= 0 ? 'aviso' : 'mau';
}

function mostrarBalanco(b) {
  const lora = s.tec === 'lora';
  const a = b.antena;
  document.getElementById('b-titulo').textContent =
    `Balanço da ligação · plataforma → costa, ${num(b.d_m / 1000, b.d_m % 1000 ? 1 : 0)} km`;
  const linhas = [
    ['seccao', 'Emissor (plataforma)'],
    ['Tecnologia', `${b.tecnologia}${lora ? ` · SF${b.sf}` : ''} · ${num(b.f_hz / 1e6, 1)} MHz`],
    ['Potência de emissão (P_tx)', `${num(b.p_tx_dbm)} dBm`],
    ['EIRP', `${num(b.eirp_dbm, 2)} dBm` + (a.eirp_limitada ? ' <small class="aviso">(limite)</small>' : '')],
    ['Antena da plataforma', `${a.nome}${a.hpbw_graus ? ` · ${num(a.hpbw_graus, 0)}°` : ''}`],
    ['Ganho da antena da costa', `${num(b.g_costa_dbi, 0)} dBi`],
    ['Perdas nos cabos (total)', `${num(b.cabos_db)} dB`],
    ['seccao', 'Percurso'],
    ['Perda em espaço livre', `${num(b.perda_espaco_livre_db)} dB`],
    ['Perda com o mar (dois raios)', b.perda_dois_raios_db === null ? 'fora do modelo' : `${num(b.perda_dois_raios_db)} dB`],
    ['Desapontamento da Yagi', b.hpbw_graus
      ? `${num(b.perda_apontamento_db, 2)} dB <small>(erro ${num(b.entradas.erro_apontamento_graus, 1)}°)</small>` : '— (omni)'],
    ['Folga de Fresnel (pior ponto)', `<span class="${b.obstruido ? 'mau' : 'bom'}">${num(b.fresnel.razao, 2)}</span>`
      + ` <small>a ${num(b.fresnel.x_m / 1000, 1)} km</small>`],
    ['Horizonte rádio', `${num(b.horizonte_m / 1000, 1)} km`],
    ['seccao', 'Recetor (costa)'],
    ['Potência recebida (P_rx)', b.p_rx_dbm === null ? '—' : `${num(b.p_rx_dbm)} dBm`],
    ['Sensibilidade', `${num(b.sensibilidade_dbm)} dBm${b.mcl_db ? ` <small>(P_tx − MCL ${num(b.mcl_db)})</small>` : ''}`],
    ['destaque', 'Margem', b.margem_db === null ? '<span class="mau">fora do modelo</span>'
      : `<span class="${margemClasse(b.margem_db)}">${num(b.margem_db)} dB</span>`],
  ];
  if (a.tipo === 'yagi') {
    linhas.splice(linhas.findIndex(l => l[0] === 'Antena da plataforma') + 1, 0,
      ['Ganho útil sobre a omni', `<span class="${a.ganho_util_db < 1 ? 'aviso' : 'bom'}">${sinal(a.ganho_util_db, 1)} dB</span>`]);
  }
  // onde está a antena e, com a Yagi, porque é que o ganho conta (ou não)
  let nota = `Gateway ${MONTAGEM[a.montagem]}.`;
  if (a.tipo === 'yagi') {
    nota += a.eirp_limitada
      ? ` No LoRa a EIRP está limitada a ${num(a.eirp_max_dbm, 2)} dBm: a P_tx baixa para ${num(b.p_tx_dbm, 1)} dBm`
        + ` e a Yagi quase não melhora a ligação (${sinal(a.ganho_util_db, 1)} dB).`
      : ` Sem limite de EIRP no terminal: o ganho da Yagi conta por inteiro (${sinal(a.ganho_util_db, 0)} dB).`;
  }
  document.getElementById('b-nota').textContent = nota;
  if (lora) {
    linhas.push(['seccao', 'LoRa: 12 bytes por pacote'],
                ['Tempo no ar', `${num(b.tempo_no_ar_s * 1000, 1)} ms`],
                ['Intervalo mínimo (ciclo de 1 %)', `${num(b.intervalo_min_s, 1)} s`],
                ['Débito', `${num(b.taxa_bps, 0)} bit/s`]);
  } else {
    linhas.push(['Débito', b.taxa_bps >= 1e6 ? `${num(b.taxa_bps / 1e6, 0)} Mbit/s` : `${num(b.taxa_bps / 1e3, 0)} kbit/s`]);
  }
  document.getElementById('b-tabela').innerHTML = linhas.map(l => {
    if (l[0] === 'seccao') return `<tr class="seccao"><td colspan="2">${l[1]}</td></tr>`;
    if (l[0] === 'destaque') return `<tr class="destaque"><td>${l[1]}</td><td id="b-margem">${l[2]}</td></tr>`;
    return `<tr><td>${l[0]}</td><td>${l[1]}</td></tr>`;
  }).join('');
  const aviso = document.getElementById('b-aviso');
  if (b.fora_do_modelo) {
    aviso.innerHTML = '<span class="mau">Fora da linha de vista: fora do modelo (seria preciso a difração).</span>';
  } else if (b.obstruido) {
    aviso.innerHTML = '<span class="aviso">Zona de Fresnel obstruída (folga &lt; 0,6): o resultado é otimista.</span>';
  } else {
    aviso.innerHTML = b.margem_db < 10
      ? '<span class="aviso">Margem abaixo de 10 dB: sem folga para o desvanecimento.</span>'
      : '<span class="bom">Linha de vista e 1.ª zona de Fresnel desimpedidas.</span>';
  }
  const e = b.entradas;
  const origem = R.gravado ? ` · dados gravados (${R.gravado})` : '';
  document.getElementById('b-entradas').textContent =
    `Agora: Hs ${num(e.hs_m, 1)} m · maré ${sinal(e.mare_m, 1)} m` + (e.fonte.hs === 'dados' ? '' : ` (${e.fonte.hs})`) + origem;
  const ap = e.apontamento;
  document.getElementById('b-entradas').title = e.plataforma
    ? `plataforma: pitch ${num(e.plataforma.pitch, 1)}°, roll ${num(e.plataforma.roll, 1)}°, yaw ${num(e.plataforma.yaw, 1)}°`
      + (ap ? `; apontamento da Yagi: azimute ${num(ap.azimute_graus, 1)}°, elevação ${num(ap.elevacao_graus, 1)}°` : '')
      + `; antena da costa a ${num(b.h_costa_mar_m, 1)} m do mar` : '';
}

const MONTAGEM = { 'convés': 'num mastro no convés', torre: 'na torre', nacelle: 'na nacelle',
                   'topo da torre': 'com a Yagi no topo da torre, fixa à plataforma (na nacelle, rodaria com o vento)' };

// ------------------------------------------------------------------ arranque
async function iniciar() {
  const fonte = await abrirFonte();
  const config = fonte.config;
  R.fonte = fonte;
  R.gravado = fonte.modo === 'gravado' ? fonte.gravacao.atual.rotulo : null;
  // a física: a API, se houver API e dados ao vivo; senão o local.js (com as entradas da gravação)
  R.motor = 'local';
  if (fonte.modo === 'api') {
    try {
      const r = await fetch('api/radio/balanco?tec=lora', { cache: 'no-store' });
      if (r.ok) R.motor = 'api';
    } catch { /* fica o local */ }
  }
  const renderer = new THREE.WebGLRenderer({ antialias: true, logarithmicDepthBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(innerWidth, innerHeight);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  document.getElementById('cena').append(renderer.domElement);
  const cena = new THREE.Scene();
  cena.background = new THREE.Color(0xa9c6da);
  cena.fog = new THREE.Fog(0xa9c6da, 60000, 200000);
  cena.add(new THREE.HemisphereLight(0xe8f4ff, 0x40525e, 1.2));
  const sol = new THREE.DirectionalLight(0xffffff, 1.7);
  sol.position.set(-3000, 6000, 4000);
  cena.add(sol);
  const camera = new THREE.PerspectiveCamera(42, innerWidth / innerHeight, 0.5, 300000);
  const controlos = new OrbitControls(camera, renderer.domElement);
  controlos.enableDamping = true;
  controlos.maxDistance = 60000;

  const cr = new CenaRadio(cena, D_COSTA_KM * 1000);
  const { modelo, origem } = await carregarModelo(config);
  const u = prepararUnidade(modelo, 'T2');
  // nesta página não há amarrações nem cabos dinâmicos desenhados: as peças do fundo não fazem falta
  for (const n of ['ancora_1', 'ancora_2', 'ancora_3', 'adcp', 'cabo_dinamico']) if (u.nos[n]) u.nos[n].visible = false;
  cr.mundo.add(u.raiz);
  cr.ligarUnidade(u, config);
  const dados = new Dados(config, fonte);
  dados.iniciar();
  const grafico = new Grafico(document.querySelector('#grafico canvas'));

  // ---------------------------------------------------------------- pedidos (à API ou ao local.js)
  async function obter(caminho, params) {
    if (R.motor === 'local') {
      const { ok, corpo } = local.pedido(caminho, params, dados.ultima);
      return { ok, b: corpo };
    }
    const r = await fetch(`api/radio/${caminho}?${new URLSearchParams(params)}`, { cache: 'no-store' });
    return { ok: r.ok, b: await r.json(), status: r.status };
  }
  let balanco = null, curva = null, nB = 0, nC = 0;
  async function pedirBalanco() {
    const id = ++nB;
    R.pedidos++;
    try {
      const { ok, b, status } = await obter('balanco', parametros());
      if (!ok) throw new Error(b.erro || `HTTP ${status}`);
      if (id !== nB) return;                        // chegou outro pedido depois deste
      balanco = b;
      R.balanco = b;
      const dAntes = cr.d;
      cr.definirRadio(b);
      if (cr.d !== dAntes && R.vistaAtual !== 'plataforma') vista(R.vistaAtual, true);   // a costa mudou de sítio
      mostrarBalanco(b);
      grafico.definir(null, b);
    } catch (e) {
      document.getElementById('b-aviso').innerHTML = `<span class="mau">sem resposta${R.motor === 'api' ? ' da API' : ''}: ${e.message}</span>`;
    }
  }
  async function pedirCurva() {
    const id = ++nC;
    try {
      const { ok, b: c } = await obter('curva', parametros(true));
      if (!ok || id !== nC) return;
      curva = c;
      R.curva = c;
      grafico.definir(c, null);
    } catch (e) { /* o próximo pedido tenta outra vez */ }
  }
  let espera = null;
  function mudou() {
    clearTimeout(espera);
    espera = setTimeout(() => { pedirBalanco(); pedirCurva(); }, 120);
    cr.definirPlataforma(s.h_plat, s.antena === 'yagi', s.pol);
  }
  setInterval(pedirBalanco, 2000);                   // Hs, maré e apontamento do momento
  setInterval(pedirCurva, 30000);

  // ---------------------------------------------------------------- controlos
  const $ = id => document.getElementById(id);
  const ativar = (sel, valor, atributo) => document.querySelectorAll(sel).forEach(b =>
    b.classList.toggle('ativo', b.dataset[atributo] === valor));
  $('c-tec').addEventListener('change', e => {
    const [tec, sf] = e.target.value.split(':');
    s.tec = tec;
    if (sf) s.sf = Number(sf);
    antena();                     // a Yagi da banda: 800–870 MHz ou 1800 MHz
    // o pacote seguinte NÃO se antecipa: o ciclo de trabalho conta desde o último pacote enviado
    mudou();
  });
  const altura = (v) => {
    s.h_plat = Number(v);
    $('c-hplat').value = s.h_plat;
    $('o-hplat').textContent = `${s.h_plat} m`;
    mudou();
  };
  $('c-hplat').addEventListener('input', e => altura(e.target.value));
  document.querySelectorAll('[data-hplat]').forEach(b => b.addEventListener('click', () => altura(b.dataset.hplat)));
  $('c-hcosta').addEventListener('input', e => {
    s.h_costa = Number(e.target.value);
    $('o-hcosta').textContent = `${s.h_costa} m`;
    mudou();
  });
  // distância à costa: a física é a da API (d_km); a costa e o mastro mudam quando chega o balanço novo
  const distancia = v => {
    s.d_km = Math.min(D_KM[1], Math.max(D_KM[0], Number(v)));
    $('c-d').value = s.d_km;
    $('o-d').textContent = `${s.d_km} km`;
    mudou();
  };
  $('c-d').addEventListener('input', e => distancia(e.target.value));
  document.querySelectorAll('[data-d]').forEach(b => b.addEventListener('click', () => distancia(b.dataset.d)));
  document.querySelectorAll('[data-k]').forEach(b => b.addEventListener('click', () => {
    s.k = b.dataset.k; ativar('[data-k]', s.k, 'k'); mudou();
  }));
  document.querySelectorAll('[data-pol]').forEach(b => b.addEventListener('click', () => {
    s.pol = b.dataset.pol; ativar('[data-pol]', s.pol, 'pol'); mudou();
  }));
  const antena = () => {
    ativar('[data-antena]', s.antena, 'antena');
    const y = local.yagi(s.tec === 'lte' ? 1747.5e6 : 850e6);
    $('o-antena').hidden = s.antena !== 'yagi';
    $('o-antena').textContent = `Yagi ${y.g_dbi} dBi · HPBW ${y.hpbw_graus}° (${y.banda}), no topo da torre`;
  };
  document.querySelectorAll('[data-antena]').forEach(b => b.addEventListener('click', () => {
    s.antena = b.dataset.antena; antena(); mudou();
  }));
  const exagero = v => {
    s.exagero = Number(v);
    $('c-exagero').value = s.exagero;
    document.querySelector('#vistas .exagero output').textContent = `×${s.exagero}`;
  };
  $('c-exagero').addEventListener('input', e => exagero(e.target.value));
  const limites = $('limites');
  const abrirLimites = ev => { if (ev) ev.preventDefault(); limites.hidden = !limites.hidden; };
  $('b-i').addEventListener('click', abrirLimites);
  $('ver-limites').addEventListener('click', abrirLimites);
  limites.querySelector('.fechar').addEventListener('click', () => { limites.hidden = true; });
  window.addEventListener('keydown', e => { if (e.key === 'Escape') limites.hidden = true; });

  // ---------------------------------------------------------------- vistas (cada uma com o seu exagero)
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const VISTAS = {
    // de lado, a sul, mais longe quanto maior a distância; o percurso fica entre os dois painéis
    percurso: { exagero: 30, f: E => {
      const d = cr.d, xm = X_TORRE + 0.572 * d;
      return { pos: V(xm, 900 + E * 45, 1.64 * d), alvo: V(xm, E * 30, 0) };
    } },
    plataforma: { exagero: 1, f: () => ({ pos: V(-150, 75, 215), alvo: V(24, Math.min(60, s.h_plat * 0.45), 0) }) },
    costa: { exagero: 1, f: () => ({ pos: V(cr.xCosta - 330, 85, 330), alvo: V(cr.xCosta - 40, 12, 0) }) },
  };
  function vista(nome, manterExagero = false) {
    const v = VISTAS[nome];
    if (!manterExagero) exagero(v.exagero);
    cr.mundo.scale.y = s.exagero;
    const { pos, alvo } = v.f(s.exagero);
    camera.position.copy(pos);
    controlos.target.copy(alvo);
    controlos.update();
    R.vistaAtual = nome;
    document.querySelectorAll('[data-vista]').forEach(b => b.classList.toggle('ativo', b.dataset.vista === nome));
  }
  document.querySelectorAll('[data-vista]').forEach(b => b.addEventListener('click', () => vista(b.dataset.vista)));

  // ---------------------------------------------------------------- etiquetas no ecrã
  const camada = $('etiquetas');
  const etiqueta = (texto, classe = '') => {
    const el = document.createElement('div');
    el.className = `etiqueta ${classe}`;
    el.textContent = texto;
    camada.append(el);
    return el;
  };
  const tmp = new THREE.Vector3();
  function colocar(el, pontoCena, dy = -6) {
    if (!pontoCena) { el.hidden = true; return; }
    tmp.copy(pontoCena).project(camera);
    const fora = tmp.z > 1 || Math.abs(tmp.x) > 1.05 || Math.abs(tmp.y) > 1.05;
    el.hidden = fora;
    if (!fora) {
      el.style.left = `${(tmp.x + 1) / 2 * innerWidth}px`;
      el.style.top = `${(1 - tmp.y) / 2 * innerHeight + dy}px`;
    }
  }
  const et = {
    sensor: etiqueta('sensores (−14 m) · por cabo'),
    gateway: etiqueta('gateway'), costa: etiqueta('costa'), reflexao: etiqueta('reflexão no mar'),
    folga: etiqueta('folga'),
  };
  et.sensor.title = 'debaixo de água o rádio não passa: os sensores de força sobem por cabo até ao gateway';

  // ---------------------------------------------------------------- pacotes
  const textura = (() => {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const g = c.getContext('2d');
    const gr = g.createRadialGradient(32, 32, 2, 32, 32, 30);
    gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.35, 'rgba(127,211,255,0.95)'); gr.addColorStop(1, 'rgba(127,211,255,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  })();
  const brilho = (tamanho, cor = 0xffffff) => {
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: textura, color: cor, depthTest: false, transparent: true,
                                                            sizeAttenuation: false }));
    sp.scale.set(tamanho, tamanho, 1);
    sp.renderOrder = 20;
    sp.visible = false;
    cena.add(sp);
    return sp;
  };
  const impulsos = [0, 1, 2].map(() => brilho(0.012, 0xffc46b));
  // o pacote no ar: um trem de onda (senoide com envolvente) a ir pela linha de vista. O comprimento de onda
  // não está à escala (λ = 34,5 cm a 868 MHz): o trem tem sempre o mesmo tamanho no ecrã.
  const onda = new THREE.Mesh(new THREE.BufferGeometry(),
    new THREE.MeshBasicMaterial({ color: 0x7dffb0, transparent: true, depthTest: false }));
  onda.renderOrder = 20;
  onda.frustumCulled = false;
  onda.visible = false;
  cena.add(onda);
  const CICLOS = 7, N_ONDA = 160;
  function desenharOnda(A, B, f, cor, opacidade) {
    const L = A.distanceTo(B), u = B.clone().sub(A).normalize();
    const n = new THREE.Vector3(0, 1, 0).addScaledVector(u, -u.y).normalize();
    const centro = A.clone().addScaledVector(u, L * f);
    const dist = camera.position.distanceTo(centro);
    const comp = Math.min(0.18 * dist, 0.45 * L), amp = 0.02 * dist;
    const pts = [];
    for (let i = 0; i <= N_ONDA; i++) {
      const t = i / N_ONDA, s = (t - 0.5) * comp;
      const env = Math.sin(Math.PI * t) ** 2;
      const y = amp * env * Math.sin(2 * Math.PI * (CICLOS * t - 3 * performance.now() / 1000));
      pts.push(centro.clone().addScaledVector(u, s).addScaledVector(n, y));
    }
    onda.geometry.dispose();
    onda.geometry = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), N_ONDA, 0.0022 * dist, 5, false);
    onda.material.color.setHex(cor);
    onda.material.opacity = opacidade;
    onda.visible = true;
    return centro;
  }
  const etPacote = etiqueta('', 'pacote');
  etPacote.hidden = true;
  // Pacotes em TEMPO REAL: cada um começa, no mínimo, um intervalo do ciclo de trabalho depois do anterior
  // (LoRa: tempo no ar / 1 % = 115,5 s em SF12, 4,1 s em SF7; celulares: 10 s). O intervalo é o do pacote
  // enviado, e mudar de tecnologia não o encurta. A animação cabe sempre dentro do intervalo, para não o
  // atrasar.
  let pacote = null, proximoPacote = null, ultimo = null;
  const registo = document.querySelector('#registo ul');
  const rotuloTec = b => (s.tec === 'lora' ? `SF${b.sf}` : b.tecnologia.split(' ')[0]);
  function enviar(tEnvio) {
    const b = balanco;
    const tens = b && b.pacote.tensoes_kn;
    const intervalo = b ? b.pacote.intervalo_s : 10;
    proximoPacote = tEnvio + 1000 * intervalo;
    if (!tens) return;
    const perdido = b.margem_db === null || b.margem_db < 0;
    const desde = ultimo ? (tEnvio - ultimo.t) / 1000 : null;
    const cabo = Math.min(DURACAO_CABO, 0.25 * intervalo), ar = Math.min(DURACAO_RADIO, 0.55 * intervalo);
    pacote = { t0: tEnvio, tens, perdido, p_rx: b.p_rx_dbm, rotulo: rotuloTec(b), desde, cabo, ar,
               hora: new Date(Date.now() - (performance.now() - tEnvio)) };
    ultimo = { t: tEnvio, intervalo };
    R.pacotes.lista.push({ t_ms: tEnvio, real_ms: performance.now(), rotulo: pacote.rotulo, intervalo_s: intervalo,
                           desde_s: desde });
    etPacote.textContent = `linhas 1–3: ${tens.map(t => num(t, 0)).join(' · ')} kN`;
    etPacote.title = `${b.pacote.bytes} bytes` + (s.tec === 'lora' ? `, SF${b.sf}, ${num(b.tempo_no_ar_s * 1000, 0)} ms no ar` : '');
    etPacote.classList.toggle('perdido', false);
    R.pacotes.enviados++;
  }
  function chegou(p) {
    const li = document.createElement('li');
    const hora = p.hora.toLocaleTimeString('pt-PT', { timeZone: 'Europe/Lisbon' });
    const desde = p.desde === null ? '1.º' : `+${num(p.desde, 1)} s`;
    li.textContent = `${hora} ${p.rotulo} ${desde} · ` + (p.perdido ? 'perdido (sem margem)'
      : `${num(p.p_rx, 1)} dBm · ${p.tens.map(t => num(t, 0)).join('/')} kN`);
    li.className = p.perdido ? 'perdido' : '';
    registo.prepend(li);
    while (registo.children.length > 5) registo.lastChild.remove();
    if (p.perdido) R.pacotes.perdidos++; else R.pacotes.recebidos++;
  }
  function animarPacote(agora) {
    const prox = $('r-proximo');
    if (proximoPacote === null && balanco) proximoPacote = agora + 2500;
    R.pacotes.proximo_ms = proximoPacote;
    if (proximoPacote !== null) {
      const falta = Math.max(0, (proximoPacote - agora) / 1000);
      const b = balanco;
      prox.textContent = b && !b.pacote.tensoes_kn ? 'sem dados do cenário 1: sem pacotes'
        : `próximo em ${mmss(falta)} · tempo real · ${b ? `${rotuloTec(b)}: 1 pacote a cada ${num(b.pacote.intervalo_s, 1)} s` : ''}`
          + (s.tec === 'lora' ? ' (ciclo de 1 %)' : '');
      if (agora >= proximoPacote) {
        if (pacote) chegou(pacote);                     // (não acontece: a animação cabe no intervalo)
        // à hora marcada (sem deriva); se a página esteve parada, a partir de agora (sem rajadas a recuperar)
        enviar(agora - proximoPacote < 1000 ? proximoPacote : agora);
      }
    }
    if (!pacote) { impulsos.forEach(i => { i.visible = false; }); onda.visible = false; etPacote.hidden = true; return; }
    const t = (agora - pacote.t0) / 1000;
    if (t < pacote.cabo) {                              // pelos cabos, dos sensores ao gateway
      impulsos.forEach((sp, i) => { sp.visible = true; cr.pontoNaRota(i, t / pacote.cabo, sp.position); });
      onda.visible = false;
      etPacote.hidden = true;
      return;
    }
    impulsos.forEach(i => { i.visible = false; });
    const f = (t - pacote.cabo) / pacote.ar;
    if (f >= 1 || (pacote.perdido && f > 0.6)) { chegou(pacote); pacote = null; onda.visible = false; return; }
    const { A, B } = cr.antenas();
    const perdeu = pacote.perdido && f > 0.35;
    const centro = desenharOnda(cr.naCena(A), cr.naCena(B), f, pacote.perdido ? 0xff5a4e : 0x1fd36a,
                                pacote.perdido ? Math.max(0, 1 - f / 0.6) : 1);
    etPacote.classList.toggle('perdido', perdeu);
    if (perdeu) etPacote.textContent = 'pacote perdido: sem margem';
    colocar(etPacote, centro, -24);
  }

  // ---------------------------------------------------------------- ciclo
  const relogio = new THREE.Clock();
  let ultimoOndas = 0;
  function quadro() {
    const dt = Math.min(relogio.getDelta(), 0.1);
    const agora = performance.now();
    const e = dados.avancar(dt);
    if (e && e.plataforma && e.turbina) {
      const p = e.plataforma.T2, t = e.turbina.T2;
      posePlataforma(u.raiz, config.centros[1], p);
      u.raiz.position.y += cr.eta;                   // a plataforma flutua: sobe e desce com a maré
      animarTurbina(u, t, dt, e.metoceano || null, p.yaw);
      if (e.metoceano && agora - ultimoOndas > 1000) {
        ultimoOndas = agora;
        cr.definirOndas(e.metoceano.hs, e.metoceano.tp, e.metoceano.dir_ondas);
      }
    }
    cr.atualizar(dt, s.exagero);
    animarPacote(agora);
    controlos.update();
    if (balanco) {
      const { A, B } = cr.antenas();
      colocar(et.gateway, cr.naCena(A), -10);
      et.gateway.textContent = `gateway ${s.h_plat} m`;
      colocar(et.costa, cr.naCena(B), -10);
      et.costa.textContent = `costa ${s.h_costa} m`;
      colocar(et.sensor, cr.marcasSensor[0].getWorldPosition(new THREE.Vector3()), -8);
      colocar(et.reflexao, cr.pontoReflexaoMundo ? cr.naCena(cr.pontoReflexaoMundo) : null, 26);
      colocar(et.folga, cr.pontoFolga ? cr.naCena(cr.pontoFolga) : null, -18);
      et.folga.textContent = `folga ${num(balanco.fresnel.razao, 2)}`;
      et.folga.title = `folga mínima: ${num(balanco.fresnel.razao, 2)} × raio da 1.ª zona de Fresnel (${num(balanco.fresnel.raio_m, 0)} m)`;
    }
    renderer.render(cena, camera);
    R.quadros++;
    requestAnimationFrame(quadro);
  }

  window.addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
    grafico.desenhar();
  });

  Object.assign(R, { config, origemModelo: origem, unidade: u, cena: cr, camera, controlos, dados, estado: s, vista,
                     grafico, pedirBalanco, pedirCurva, definirExagero: exagero, onda,
                     // o mesmo caminho dos pedidos da página, com outros parâmetros (para os testes)
                     calcular: params => obter('balanco', { ...parametros(), ...params }) });
  // controlos com o estado inicial (pode vir do endereço)
  $('c-tec').value = s.tec === 'lora' ? `lora:${s.sf}` : s.tec;
  $('c-d').value = s.d_km;
  $('o-d').textContent = `${s.d_km} km`;
  $('c-hplat').value = s.h_plat;
  $('o-hplat').textContent = `${s.h_plat} m`;
  $('c-hcosta').value = s.h_costa;
  $('o-hcosta').textContent = `${s.h_costa} m`;
  ativar('[data-k]', s.k, 'k');
  ativar('[data-pol]', s.pol, 'pol');
  antena();
  // o local.js precisa da primeira amostra (chega em ~1 s) para o Hs, o apontamento e as tensões
  if (R.motor === 'local') for (let i = 0; i < 40 && !dados.ultima; i++) await new Promise(r => setTimeout(r, 50));
  cr.definirDistancia(s.d_km * 1000);
  cr.definirPlataforma(s.h_plat, s.antena === 'yagi', s.pol);
  vista('percurso');
  await Promise.all([pedirBalanco(), pedirCurva()]);
  document.getElementById('carregar').remove();
  requestAnimationFrame(quadro);
  R.pronto = true;
}

iniciar().catch(e => {
  R.erros.push(String(e && e.message || e));
  const c = document.getElementById('carregar');
  if (c) c.textContent = `Não foi possível arrancar: ${e && e.message || e}`;
  console.error(e);
});
