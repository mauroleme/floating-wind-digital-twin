// Céu com neblina, mar animado com a altura, o período e a direção das ondas dos dados, fundo e luz;
// e a passagem para debaixo de água (água que escurece e perde visibilidade com a profundidade).
import * as THREE from 'three';
import { direcaoAzimute } from './eixos.js';

const N_ONDAS = 16;
const G = 9.81;
// componentes do mar: frequência relativa ao pico e desvio da direção média (fixos, para não saltar)
const REL = [0.78, 0.85, 0.92, 0.98, 1.04, 1.11, 1.19, 1.28, 1.38, 1.5, 1.64, 1.8, 2.0, 2.25, 2.55, 2.9];
const DESVIO = [0, -22, 18, -8, 30, -35, 12, -15, 25, 5, -28, 40, -10, 20, -42, 33];

const VERT_MAR = /* glsl */`
#define N ${N_ONDAS}
uniform vec4 uOnda[N];      // (dir.x, dir.z, k, amplitude)
uniform float uFase[N];
varying vec3 vPos;
varying vec3 vNormal;
#include <fog_pars_vertex>
void main() {
  vec4 wp = modelMatrix * vec4(position, 1.0);
  float h = 0.0;
  vec2 grad = vec2(0.0);
  for (int i = 0; i < N; i++) {
    float th = uOnda[i].z * dot(uOnda[i].xy, wp.xz) - uFase[i];
    h += uOnda[i].w * cos(th);
    grad -= uOnda[i].w * uOnda[i].z * sin(th) * uOnda[i].xy;
  }
  wp.y += h;
  vPos = wp.xyz;
  vNormal = normalize(vec3(-grad.x, 1.0, -grad.y));
  vec4 mvPosition = viewMatrix * wp;
  gl_Position = projectionMatrix * mvPosition;
  #include <fog_vertex>
}`;

const FRAG_MAR = /* glsl */`
uniform vec3 uAgua;
uniform vec3 uHorizonte;
uniform vec3 uZenite;
uniform vec3 uSol;
uniform vec3 uDebaixo;
varying vec3 vPos;
varying vec3 vNormal;
#include <fog_pars_fragment>
void main() {
  vec3 n = normalize(vNormal);
  vec3 v = normalize(cameraPosition - vPos);
  vec3 cor;
  if (gl_FrontFacing) {
    float fres = 0.02 + 0.98 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
    vec3 r = reflect(-v, n);
    vec3 ceu = mix(uHorizonte, uZenite, clamp(r.y * 1.6, 0.0, 1.0));
    cor = mix(uAgua, ceu, fres);
    cor += vec3(1.0, 0.95, 0.85) * 0.5 * pow(max(dot(r, uSol), 0.0), 180.0);
  } else {
    float f = pow(max(dot(-n, v), 0.0), 3.0);
    cor = mix(uDebaixo * 0.5, uDebaixo * 1.8, f);
  }
  gl_FragColor = vec4(cor, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  #include <fog_fragment>
}`;

const VERT_CEU = /* glsl */`
varying vec3 vDir;
void main() {
  vDir = normalize(position);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`;
const FRAG_CEU = /* glsl */`
uniform vec3 uHorizonte;
uniform vec3 uZenite;
varying vec3 vDir;
void main() {
  float y = max(vDir.y, 0.0);
  gl_FragColor = vec4(mix(uHorizonte, uZenite, pow(y, 0.55)), 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

function geometriaMar(n, S) {
  // grelha mais densa ao centro (a malha anda com a câmara)
  const pos = new Float32Array((n + 1) * (n + 1) * 3), idx = [];
  let k = 0;
  for (let j = 0; j <= n; j++) {
    for (let i = 0; i <= n; i++) {
      const u = 2 * i / n - 1, v = 2 * j / n - 1;
      pos[k++] = S * u * Math.abs(u); pos[k++] = 0; pos[k++] = S * v * Math.abs(v);
    }
  }
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const a = j * (n + 1) + i, c = a + n + 1;
      idx.push(a, c, a + 1, a + 1, c, c + 1);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), S * 1.5);
  return g;
}

function jonswap(w, wp, gama) {
  const s = w <= wp ? 0.07 : 0.09;
  const r = Math.exp(-((w - wp) ** 2) / (2 * s * s * wp * wp));
  return w ** -5 * Math.exp(-1.25 * (wp / w) ** 4) * gama ** r;
}

export class Ambiente {
  constructor(cena, config) {
    this.cena = cena;
    this.prof = config.profundidade;
    this.horizonte = new THREE.Color(0xcfd7dc);
    this.zenite = new THREE.Color(0x7e9bb3);
    this.aguaSup = new THREE.Color(0x2a7684);
    this.aguaFundo = new THREE.Color(0x03161d);
    this.nevoeiro = new THREE.FogExp2(this.horizonte.clone(), 0.00019);
    cena.fog = this.nevoeiro;
    cena.background = this.horizonte.clone();
    this.submerso = false;

    // luz: sol de sudoeste, alto; céu claro e mar escuro
    this.hemi = new THREE.HemisphereLight(0xe4ecf2, 0x37474f, 1.3);
    cena.add(this.hemi);
    this.sol = new THREE.DirectionalLight(0xfff0da, 2.4);
    this.dirSol = new THREE.Vector3(-0.41, 0.57, 0.71).normalize();
    this.sol.position.copy(this.dirSol).multiplyScalar(2000);
    cena.add(this.sol);

    this.ceu = new THREE.Mesh(new THREE.SphereGeometry(12000, 32, 16), new THREE.ShaderMaterial({
      vertexShader: VERT_CEU, fragmentShader: FRAG_CEU, side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: { uHorizonte: { value: this.horizonte }, uZenite: { value: this.zenite } },
    }));
    this.ceu.renderOrder = -10;
    this.ceu.raycast = () => {};
    cena.add(this.ceu);

    // mar
    this.ondas = Array.from({ length: N_ONDAS }, () => new THREE.Vector4());
    this.fases = new Array(N_ONDAS).fill(0).map((_, i) => (i * 2.399) % (2 * Math.PI));
    this.omegas = new Array(N_ONDAS).fill(0);
    this.parametrosMar = null;
    const uniformes = THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {
      uOnda: { value: this.ondas }, uFase: { value: this.fases },
      uAgua: { value: new THREE.Color(0x173f4d) }, uHorizonte: { value: this.horizonte },
      uZenite: { value: this.zenite }, uSol: { value: this.dirSol }, uDebaixo: { value: new THREE.Color(0x3d8f9a) },
    }]);
    uniformes.uOnda.value = this.ondas;           // o merge clona: manter as referências
    uniformes.uFase.value = this.fases;
    uniformes.uSol.value = this.dirSol;
    this.mar = new THREE.Mesh(geometriaMar(220, 7000), new THREE.ShaderMaterial({
      vertexShader: VERT_MAR, fragmentShader: FRAG_MAR, uniforms: uniformes, fog: true, side: THREE.DoubleSide,
    }));
    this.mar.raycast = () => {};
    this.mar.frustumCulled = false;
    cena.add(this.mar);

    // alvo invisível para clicar no mar (a malha animada não serve para o raycaster)
    this.alvoMar = new THREE.Mesh(new THREE.PlaneGeometry(40000, 40000).rotateX(-Math.PI / 2),
                                  new THREE.MeshBasicMaterial({ visible: false }));
    this.alvoMar.userData = { rotulo: 'Mar', dados: ['metoceano/hs', 'metoceano/tp', 'metoceano/dir_ondas',
      'metoceano/corrente', 'metoceano/t_agua'] };
    cena.add(this.alvoMar);

    // fundo
    const fundo = new THREE.Mesh(new THREE.PlaneGeometry(16000, 16000).rotateX(-Math.PI / 2),
                                 new THREE.MeshStandardMaterial({ color: 0x8c8466, roughness: 1, metalness: 0 }));
    fundo.position.y = -this.prof;
    fundo.raycast = () => {};
    cena.add(fundo);
    this.fundo = fundo;
    this.definirMar(1.5, 8, 300);
  }

  // Componentes JONSWAP (γ = 3,3) com a soma das variâncias igual a (Hs/4)²; direção de onde vêm.
  definirMar(hs, tp, dirDe) {
    const wp = 2 * Math.PI / Math.max(tp, 2);
    const pesos = REL.map((r, i) => {
      const dw = wp * ((REL[i + 1] ?? r * 1.12) - (REL[i - 1] ?? r / 1.12)) / 2;
      return jonswap(r * wp, wp, 3.3) * dw;
    });
    const soma = pesos.reduce((a, b) => a + b, 0);
    const d = new THREE.Vector3();
    for (let i = 0; i < N_ONDAS; i++) {
      const w = REL[i] * wp;
      direcaoAzimute(dirDe + 180 + DESVIO[i], d);
      const amp = Math.sqrt(2 * pesos[i] / soma) * Math.max(hs, 0.05) / 4;
      this.ondas[i].set(d.x, d.z, w * w / G, amp);
      this.omegas[i] = w;
    }
    this.parametrosMar = { hs, tp, dirDe };
  }

  atualizar(dt, camera, metoceano) {
    if (metoceano) {
      const p = this.parametrosMar;
      if (!p || Math.abs(metoceano.hs - p.hs) > 0.02 || Math.abs(metoceano.tp - p.tp) > 0.05 ||
          Math.abs(((metoceano.dir_ondas - p.dirDe + 540) % 360) - 180) > 1) {
        this.definirMar(metoceano.hs, metoceano.tp, metoceano.dir_ondas);
      }
    }
    for (let i = 0; i < N_ONDAS; i++) this.fases[i] = (this.fases[i] + this.omegas[i] * dt) % (2 * Math.PI);
    // o mar e o céu andam com a câmara (as ondas são calculadas em coordenadas do mundo)
    this.mar.position.set(Math.round(camera.position.x / 50) * 50, 0, Math.round(camera.position.z / 50) * 50);
    this.ceu.position.copy(camera.position);
    this._debaixoDeAgua(camera.position.y);
  }

  _debaixoDeAgua(y) {
    const sim = y < -0.3;
    const f = Math.min(1, Math.max(0, -y / this.prof));
    if (sim) {
      this.nevoeiro.color.copy(this.aguaSup).lerp(this.aguaFundo, f);
      this.nevoeiro.density = 0.0042 + 0.004 * f;
      this.cena.background.copy(this.nevoeiro.color);
      this.ceu.visible = false;
      this.sol.intensity = 1.2 * (1 - 0.6 * f);
      this.hemi.intensity = 0.9 * (1 - 0.5 * f);
    } else {
      this.nevoeiro.color.copy(this.horizonte);
      this.nevoeiro.density = 0.00019;
      this.cena.background.copy(this.horizonte);
      this.ceu.visible = true;
      this.sol.intensity = 2.4;
      this.hemi.intensity = 1.3;
    }
    this.submerso = sim;
  }
}
