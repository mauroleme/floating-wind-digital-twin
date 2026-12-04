// Monta a cena e liga-a aos dados: 3 unidades (GLB ou formas simples), mar, amarrações, cabos e ADCP,
// cartões de clique, painel do parque e as vistas. Os dados vêm da API, ao vivo, ou, sem ela (GitHub Pages),
// das gravações de web/dados/ (fonte.js). window.__parque expõe o estado aos testes.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { Adcp } from './adcp.js';
import { Amarracoes } from './amarracoes.js';
import { Ambiente } from './ambiente.js';
import { Cabos } from './cabos.js';
import * as catenaria from './catenaria.js';
import { Dados } from './dados.js';
import { PainelCenarios } from './cenarios.js';
import { paraCena, posePlataforma } from './eixos.js';
import { abrirFonte } from './fonte.js';
import { formatar, formatarNumero, gradienteTemperatura, TEMPERATURA, usarConfig } from './formato.js';
import { Interacao } from './interacao.js';
import { ModosNacelle } from './nacelle.js';
import { animarTurbina, carregarModelo, encontrar, NOMES_COLUNAS, prepararUnidade, RAZOES } from './unidade.js';

const REPOUSO = { surge: 0, sway: 0, heave: 0, roll: 0, pitch: 0, yaw: 0 };
const RUMOS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSO', 'SO', 'OSO', 'O', 'ONO', 'NO', 'NNO'];
const rumo = g => RUMOS[Math.round((((g % 360) + 360) % 360) / 22.5) % 16];

const P = window.__parque = { pronto: false, erros: [], quadros: 0 };
window.addEventListener('error', e => P.erros.push(String(e.message || e)));
window.addEventListener('unhandledrejection', e => P.erros.push(String(e.reason && e.reason.message || e.reason)));

// As âncoras e o ADCP vêm dentro da unidade (MODELO_3D.md, «Parte submersa») mas não se mexem com a
// plataforma: passam para a cena. Só fica um ADCP, o da T2. O cabo dinâmico de cada unidade é o que sai
// dela (T1 → T1-T2, T2 → T2-T3, T3 → exportação).
function fixarNoFundo(cena, config, unidades) {
  let adcp = null;
  for (const u of unidades) {
    u.ancoras = [1, 2, 3].map(j => {
      const n = u.nos[`ancora_${j}`];
      if (n) cena.add(n);
      return n || null;
    });
    if (u.nos.adcp) {
      if (u.turbina === 'T2' && !adcp) { adcp = u.nos.adcp; cena.add(adcp); }
      else u.nos.adcp.removeFromParent();
    }
    const sai = Object.entries(config.cabos.pontas).find(([, p]) => p[0] === u.turbina);
    if (u.nos.cabo_dinamico && sai) u.nos.cabo_dinamico.userData.contexto = { cabo: sai[0] };
  }
  return adcp;
}

async function iniciar() {
  const fonte = await abrirFonte();
  const config = fonte.config;
  const gravado = fonte.modo === 'gravado';
  usarConfig(config);
  document.getElementById('faixa-texto').textContent = config.faixa;
  document.body.classList.toggle('gravado', gravado);

  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(innerWidth, innerHeight);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.95;
  document.getElementById('cena').append(renderer.domElement);
  const cena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, innerWidth / innerHeight, 1, 30000);
  const controlos = new OrbitControls(camera, renderer.domElement);
  controlos.enableDamping = true;
  controlos.minDistance = 6;
  controlos.maxDistance = 9000;

  const ambiente = new Ambiente(cena, config);
  const { modelo, origem } = await carregarModelo(config);
  const unidades = config.turbinas.map((T, i) => {
    const u = prepararUnidade(modelo, T);
    posePlataforma(u.raiz, config.centros[i], REPOUSO);
    cena.add(u.raiz);
    return u;
  });
  const faltam = [...new Set(unidades.flatMap(u => u.faltam))];
  if (faltam.length) console.warn('nós do MODELO_3D.md que não estão no modelo:', faltam.join(', '));
  const corpoAdcp = fixarNoFundo(cena, config, unidades);
  const amarracoes = new Amarracoes(cena, config, unidades);
  const cabos = new Cabos(cena, config, unidades);
  const adcp = new Adcp(cena, config, corpoAdcp);
  const dados = new Dados(config, fonte);
  dados.iniciar();
  let atual = null;
  const interacao = new Interacao({ renderer, camera, cena, config, estado: () => atual,
                                    historico: fonte.historico, gravado });

  // ------------------------------------------------------------------ modos da nacelle (fase 4)
  const modos = new ModosNacelle(unidades);
  const painelOpacidade = document.getElementById('opacidade');
  const cursor = painelOpacidade.querySelector('input');
  const legenda = document.getElementById('legenda');
  legenda.querySelector('.barra').style.background = gradienteTemperatura();
  legenda.querySelector('.min').textContent = `${TEMPERATURA.min} °C`;
  legenda.querySelector('.max').textContent = `${TEMPERATURA.max} °C`;
  function casca(modo) {
    modos.definirCasca(modo, cursor.value / 100);
    document.querySelectorAll('#vistas [data-casca]').forEach(b => b.classList.toggle('ativo', b.dataset.casca === modo));
    painelOpacidade.hidden = modo !== 'translucida';
  }
  function temperatura(sim) {
    // os componentes pintados estão dentro da casca: se estiver inteira, abre-a com o corte
    if (sim && modos.casca === 'inteira') casca('corte');
    modos.definirTemperatura(sim);
    document.getElementById('b-temperatura').classList.toggle('ativo', sim);
    legenda.hidden = !sim;
    interacao.preferir = sim ? (specs => specs.find(s => /^turbina\/t_/.test(s))) : null;
  }
  document.querySelectorAll('#vistas [data-casca]').forEach(b => b.addEventListener('click', () => casca(b.dataset.casca)));
  cursor.addEventListener('input', () => {
    modos.definirCasca('translucida', cursor.value / 100);
    painelOpacidade.querySelector('output').textContent = `${cursor.value} %`;
  });
  document.getElementById('b-temperatura').addEventListener('click', () => temperatura(!modos.temperatura));

  // ------------------------------------------------------------------ vistas
  let turbinaSel = 'T2', seguir = null, transicao = null;
  const unidadeDe = T => unidades[config.turbinas.indexOf(T)];
  // pontos no referencial da nacelle (rotor para −X, lado do corte em +Z): a vista acompanha o yaw
  const naNacelle = (u, x, y, z) => (u.nos.nacelle || u.raiz).localToWorld(new THREE.Vector3(x, y, z));
  const naUnidade = (u, x, y, z) => u.raiz.position.clone().add(new THREE.Vector3(x, y, z));
  const VISTAS = {
    parque: () => ({ pos: paraCena(-1650, -700, 520), alvo: paraCena(0, -60, 40), seguir: null }),
    turbina: u => ({ pos: naNacelle(u, -285, -40, 275), alvo: naNacelle(u, -5, -38, 0), seguir: u }),
    // de perto, do lado do corte (+Z): vê-se a nacelle toda, o cubo e o mastro
    nacelle: u => ({ pos: naNacelle(u, 3.5, 6.5, 21), alvo: naNacelle(u, 3.5, 1.5, 0), seguir: u }),
    submersa: u => ({ pos: naUnidade(u, -95, -36, 80), alvo: naUnidade(u, 5, -32, 0), seguir: u }),
  };
  function vista(nome, imediata = false) {
    const v = VISTAS[nome](unidadeDe(turbinaSel));
    seguir = v.seguir ? { u: v.seguir, ultima: v.seguir.raiz.position.clone() } : null;
    document.querySelectorAll('#vistas [data-vista]').forEach(b => b.classList.toggle('ativo', b.dataset.vista === nome));
    P.vistaAtual = nome;
    if (imediata) {
      camera.position.copy(v.pos); controlos.target.copy(v.alvo); transicao = null;
    } else {
      transicao = { t: 0, dur: 1.4, p0: camera.position.clone(), a0: controlos.target.clone(), p1: v.pos, a1: v.alvo };
    }
  }
  document.querySelectorAll('#vistas [data-vista]').forEach(b => b.addEventListener('click', () => {
    // «dentro da nacelle» (PLANO §2): se a casca estiver inteira, abre-a com o corte
    if (b.dataset.vista === 'nacelle' && modos.casca === 'inteira') casca('corte');
    vista(b.dataset.vista);
  }));
  document.querySelectorAll('#vistas [data-turbina]').forEach(b => b.addEventListener('click', () => {
    turbinaSel = b.dataset.turbina;
    document.querySelectorAll('#vistas [data-turbina]').forEach(x => x.classList.toggle('ativo', x === b));
    vista(P.vistaAtual === 'parque' ? 'turbina' : P.vistaAtual);
  }));
  controlos.addEventListener('start', () => { transicao = null; });
  vista('parque', true);

  // ------------------------------------------------------------------ painel do parque
  const painel = {
    p: document.getElementById('p-total'), e: document.getElementById('p-energia'),
    d: document.getElementById('p-disp'), v: document.getElementById('p-vento'), o: document.getElementById('p-ondas'),
    t: document.getElementById('p-turbinas'), s: document.getElementById('p-estado'),
  };
  const cenarios = new PainelCenarios(config, fonte, dados);
  let ultimoPainel = 0;
  function atualizarPainel(e) {
    const agora = performance.now();
    if (agora - ultimoPainel < 500) return;
    ultimoPainel = agora;
    // o cenário vem com o último estado pedido (tempo real), não com o interpolado (~2 s atrás)
    if (dados.ultima) cenarios.atualizar(dados.ultima.cenario, dados.ultima.cenario_em);
    if (dados.erro && !e) {
      painel.s.textContent = `sem ligação: ${dados.erro}`;
      painel.s.className = 'mal';
      return;
    }
    if (!e) return;
    const m = e.metoceano, pq = e.parque;
    painel.p.textContent = `${formatarNumero(pq.p_total / 1000, 1)} MW`;
    painel.e.textContent = formatar('parque/energia_dia', pq.energia_dia);
    painel.d.textContent = formatar('parque/disponibilidade', pq.disponibilidade);
    painel.v.textContent = `${formatar('metoceano/vento', m.vento)} de ${rumo(m.dir_vento)} (${Math.round(m.dir_vento)}°)`;
    painel.o.textContent = `Hs ${formatar('metoceano/hs', m.hs)} · Tp ${formatar('metoceano/tp', m.tp)} de ${rumo(m.dir_ondas)}`;
    painel.t.replaceChildren(...config.turbinas.map(T => {
      const t = e.turbina[T];
      const li = document.createElement('li');
      li.className = `estado-${t.estado}`;
      li.textContent = `${T} ${formatarNumero(t.p_kw / 1000, 1)} MW · ${formatar('turbina/estado', t.estado)}`;
      return li;
    }));
    const u = dados.ultima;
    const idade = u ? Math.max(0, Date.now() / 1000 - u.t) : null;
    if (dados.semDados) {
      painel.s.textContent = idade !== null ? `sem dados novos há ${Math.round(idade)} s` : 'à espera de dados';
      painel.s.className = 'mal';
    } else {
      const hora = new Date(e.t * 1000).toLocaleTimeString('pt-PT', { timeZone: 'Europe/Lisbon' });
      painel.s.textContent = `${gravado ? 'dados gravados' : 'dados simulados'} · ${hora}`;
      painel.s.className = '';
    }
  }

  // ------------------------------------------------------------------ debaixo de água
  let submersoAntes = null;
  function modoSubmerso(sim) {
    if (sim === submersoAntes) return;
    submersoAntes = sim;
    document.body.classList.toggle('submerso', sim);
    for (const u of unidades) {
      for (const malhas of u.colunas) {
        for (const m of malhas) {
          for (const mat of [m.material, m.userData._original]) {   // _original: se estiver realçada
            if (!mat) continue;
            mat.transparent = sim;
            mat.opacity = sim ? 0.28 : m.userData.opacidadeOriginal;
            mat.depthWrite = !sim;
            mat.needsUpdate = true;
          }
        }
      }
      for (const l of u.lastros) if (l) l.visible = sim;
    }
  }

  // ------------------------------------------------------------------ ciclo
  const relogio = new THREE.Clock();
  function quadro() {
    const dt = Math.min(relogio.getDelta(), 0.1);
    const e = dados.avancar(dt);
    atual = e;
    for (let i = 0; i < unidades.length; i++) {
      const u = unidades[i], T = u.turbina;
      const p = e && e.plataforma ? e.plataforma[T] : null;
      const t = e && e.turbina ? e.turbina[T] : null;
      posePlataforma(u.raiz, config.centros[i], p || REPOUSO);
      if (t) animarTurbina(u, t, dt, e.metoceano || null, p ? p.yaw : 0);
      // alarme de água: as colunas piscam a vermelho (e voltam ao normal uma vez, quando acaba)
      const alarme = Boolean(p && p.alarme_agua > 0);
      if (alarme || u.alarmeAntes) {
        const brilho = alarme ? 0.5 + 0.5 * Math.sin(performance.now() / 180) : 0;
        for (const malhas of u.colunas) for (const m of malhas) if (m.material.emissive) m.material.emissive.setRGB(0.8 * brilho, 0, 0);
      }
      u.alarmeAntes = alarme;
      if (p) u.lastros.forEach((l, k) => { if (l) l.scale.y = Math.max(0.05, p[`lastro_${k + 1}`]) / l.userData.alturaModelo; });
    }
    amarracoes.atualizar(e);
    cabos.atualizar(e);
    adcp.atualizar(e);
    modos.atualizar(e);

    if (transicao) {
      transicao.t += dt / transicao.dur;
      const f = transicao.t >= 1 ? 1 : (transicao.t < 0.5 ? 4 * transicao.t ** 3 : 1 - (-2 * transicao.t + 2) ** 3 / 2);
      camera.position.lerpVectors(transicao.p0, transicao.p1, f);
      controlos.target.lerpVectors(transicao.a0, transicao.a1, f);
      if (transicao.t >= 1) transicao = null;
    } else if (seguir) {
      const d = seguir.u.raiz.position.clone().sub(seguir.ultima);
      camera.position.add(d);
      controlos.target.add(d);
    }
    if (seguir) seguir.ultima.copy(seguir.u.raiz.position);
    controlos.update();
    ambiente.atualizar(dt, camera, e && e.metoceano);
    modoSubmerso(ambiente.submerso);
    interacao.atualizar();
    atualizarPainel(e);
    renderer.render(cena, camera);
    P.quadros++;
    requestAnimationFrame(quadro);
  }

  window.addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });

  Object.assign(P, {
    config, fonte, origemModelo: origem, faltam, unidades, dados, interacao, ambiente, amarracoes, cabos, catenaria,
    camera, controlos, vista, estadoAtual: () => atual, modos, casca, temperatura, cenarios, razoes: RAZOES,
    verificarAmarracoes: () => amarracoes.verificar(dados.ultima),
    // centro de um nó no ecrã (para os testes clicarem nele); «amarracao_1/sensor_forca» procura dentro
    projetar(T, caminho) {
      let o = unidadeDe(T).raiz;
      for (const nome of caminho.split('/')) o = o && encontrar(o, nome);
      if (!o) return null;
      const c = new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3()).project(camera);
      return { x: (c.x + 1) / 2 * innerWidth, y: (1 - c.y) / 2 * innerHeight, z: c.z };
    },
    mundo(T, nome) {
      const o = encontrar(unidadeDe(T).raiz, nome);
      return o ? o.getWorldPosition(new THREE.Vector3()).toArray() : null;
    },
    // nomes do modelo carregado (antes de as âncoras e o ADCP passarem para a cena)
    nomes() {
      const out = [];
      modelo.traverse(o => out.push(o.userData.name || o.name));
      return out;
    },
    colunas: NOMES_COLUNAS,
  });
  Object.defineProperty(P, 'submerso', { get: () => ambiente.submerso });
  document.getElementById('carregar').remove();
  document.getElementById('modelo').textContent = origem;
  requestAnimationFrame(quadro);
  P.pronto = true;
}

iniciar().catch(e => {
  P.erros.push(String(e && e.message || e));
  const c = document.getElementById('carregar');
  if (c) c.textContent = `Não foi possível arrancar: ${e && e.message || e}`;
  console.error(e);
});
