// A cena do cenário 2 (PLANO_RADIO §1–2): a T2 (o GLB do cenário 1), o mar sobre a Terra curva, a costa a
// 18 km a leste (+X) com o mastro, a cadeia sensor de força → cabo → gateway, e a geometria do rádio: linha
// de vista, 1.ª zona de Fresnel, raio refletido no mar e ponto de reflexão.
//
// Tudo fica dentro do grupo «mundo», cuja escala em Y é o exagero vertical (×1 a ×50): a curvatura da Terra,
// as alturas, as ondas e a zona de Fresnel crescem juntas, como num perfil de ligação.
// Referencial (o da página do parque): X = leste, Y = cima, Z = sul; origem no centro da T2, ao nível médio
// do mar. A superfície do mar é y = η − (x² + z²)/(2a), com a = k·R (plano tangente na T2) e η a maré.
// Os números (perdas, folga, ponto de reflexão) vêm da API (radio/fisica.py): aqui só se desenha.
import * as THREE from 'three';
import { paraCena } from '../../js/eixos.js';

export const X_TORRE = 28.87;           // a antena da plataforma está na coluna 1 (a da torre), a leste
const TORRE = { y0: 11.8, y1: 101.5, r0: 3.5, r1: 2.65 };
const CONVES = 11.3;                     // topo das colunas, onde corre o cabo
const H_CONVES_MAX = 16;                 // até aqui o gateway fica num mastro no convés; acima, na torre
const CHAO_COSTA = 4;                    // m acima do nível médio do mar
const N_ONDAS = 6;
const N_CRISTA = 120;
const N_CONTORNO = 96;
export const D_MAX_M = 60000;            // o controlo da distância vai de 10 a 60 km

// ------------------------------------------------------------------ curvatura e ondas nos shaders
// Junta ao vertex shader de um MeshStandardMaterial a curvatura da Terra (e, no mar, a maré e as ondas).
function comCurvatura(material, uniforms, ondas) {
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, uniforms);
    const decl = `uniform float uCurv;\nuniform float uEta;\n` + (ondas
      ? `uniform float uTempo;\nuniform vec4 uOndas[${N_ONDAS}];\nuniform float uFases[${N_ONDAS}];\n` : '');
    shader.vertexShader = decl + shader.vertexShader;
    // pm: a posição horizontal no mundo (a malha da costa desloca-se com a distância; o exagero só mexe em y)
    const pm = 'vec2 pm = (modelMatrix * vec4(position, 1.0)).xz;';
    if (ondas) {
      // ondas só perto da plataforma (a malha é fina aí); a amplitude apaga-se até aos 2,5 km
      shader.vertexShader = shader.vertexShader.replace('#include <beginnormal_vertex>', `
        ${pm}
        float ondaF = 1.0 - smoothstep(900.0, 2500.0, length(pm));
        float ondaH = 0.0; vec2 ondaG = vec2(0.0);
        for (int i = 0; i < ${N_ONDAS}; i++) {
          float fase = dot(uOndas[i].xy, pm) - uOndas[i].w * uTempo + uFases[i];
          ondaH += uOndas[i].z * cos(fase);
          ondaG += -uOndas[i].z * sin(fase) * uOndas[i].xy;
        }
        vec3 objectNormal = normalize(vec3(-ondaF * ondaG.x, 1.0, -ondaF * ondaG.y));`);
    }
    shader.vertexShader = shader.vertexShader.replace('#include <begin_vertex>', `
      ${ondas ? '' : pm}
      vec3 transformed = vec3(position);
      transformed.y += uEta - dot(pm, pm) * uCurv${ondas ? ' + ondaF * ondaH' : ''};`);
  };
}

// grelha no plano XZ, com os nós dados (para ser fina perto da plataforma e larga ao longe)
function grelha(xs, zs, altura = () => 0) {
  const pos = new Float32Array(xs.length * zs.length * 3), idx = [];
  let k = 0;
  for (const z of zs) for (const x of xs) { pos[k++] = x; pos[k++] = altura(x, z); pos[k++] = z; }
  const n = xs.length;
  for (let j = 0; j < zs.length - 1; j++) {
    for (let i = 0; i < n - 1; i++) {
      const a = j * n + i, b = a + 1, c = a + n, d = c + 1;
      idx.push(a, c, b, b, c, d);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

function passos(a, b, passo) {
  const out = [];
  for (let x = a; x < b; x += passo) out.push(x);
  return out;
}

// ------------------------------------------------------------------ a cena
export class CenaRadio {
  constructor(cena, dCostaM) {
    this.cena = cena;
    this.d = dCostaM;
    this.xCosta = X_TORRE + dCostaM;      // o mastro: a distância horizontal entre as antenas é d
    this.mundo = new THREE.Group();
    this.mundo.name = 'mundo';
    cena.add(this.mundo);
    this.a = 4 / 3 * 6371000;
    this.eta = 0;
    this.hs = 0;
    this.uniforms = { uCurv: { value: 1 / (2 * this.a) }, uEta: { value: 0 }, uTempo: { value: 0 },
                      uOndas: { value: Array.from({ length: N_ONDAS }, () => new THREE.Vector4()) },
                      uFases: { value: Array.from({ length: N_ONDAS }, (_, i) => i * 2.39) } };
    this.uniformsTerra = { uCurv: this.uniforms.uCurv, uEta: { value: 0 } };
    this._mar();
    this._costa();
    this._radio();
  }

  _mar() {
    // até aos 63 km: a costa pode ir de 10 a 60 km (controlo da distância); por baixo da terra não se vê
    const xs = [...passos(-30000, -7000, 1500), ...passos(-7000, -1200, 150), ...passos(-1200, 1200, 20),
                ...passos(1200, 22000, 150), ...passos(22000, X_TORRE + D_MAX_M + 3000, 1000)];
    const zs = [...passos(-40000, -9000, 1500), ...passos(-9000, -1200, 200), ...passos(-1200, 1200, 20),
                ...passos(1200, 9000, 200), ...passos(9000, 40000, 1500), 40000];
    const mat = new THREE.MeshStandardMaterial({ color: 0x1f5f86, roughness: 0.3, metalness: 0.05,
                                                 transparent: true, opacity: 0.84 });
    comCurvatura(mat, this.uniforms, true);
    this.mar = new THREE.Mesh(grelha(xs, zs), mat);
    this.mar.name = 'mar';
    this.mar.renderOrder = -1;
    this.mar.frustumCulled = false;            // a curvatura desloca os vértices no shader
    this.mundo.add(this.mar);
  }

  _costa() {
    // a terra é desenhada à volta da sua origem (o mastro) e desloca-se com a distância
    const x0 = -120;                            // linha de costa, 120 m a oeste do mastro
    const xs = [...passos(x0 - 60, x0 + 200, 10), ...passos(x0 + 200, x0 + 7000, 200)];
    const zs = [...passos(-40000, -9000, 1500), ...passos(-9000, 9001, 250), ...passos(10500, 40001, 1500)];
    const altura = x => Math.min(CHAO_COSTA, -1.5 + (x - x0 + 60) * 0.06) + (x > x0 + 400 ? (x - x0 - 400) * 0.004 : 0);
    const mat = new THREE.MeshStandardMaterial({ color: 0x8c9a6a, roughness: 0.95, flatShading: true });
    comCurvatura(mat, this.uniformsTerra, false);
    this.terra = new THREE.Mesh(grelha(xs, zs, altura), mat);
    this.terra.name = 'costa';
    this.terra.frustumCulled = false;
    this.terra.position.x = this.xCosta;
    this.mundo.add(this.terra);
    // mastro de treliça simplificado e a antena (painel virado a oeste)
    this.mastro = new THREE.Group();
    this.mastro.name = 'mastro_costa';
    const aco = new THREE.MeshStandardMaterial({ color: 0xb8c0c6, metalness: 0.6, roughness: 0.4 });
    this._mastroCorpo = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.6, 1, 8).translate(0, 0.5, 0), aco);
    this.mastro.add(this._mastroCorpo);
    this.antenaCosta = new THREE.Mesh(new THREE.BoxGeometry(0.3, 1.6, 0.6),
                                      new THREE.MeshStandardMaterial({ color: 0xf2f2f2, roughness: 0.5 }));
    this.antenaCosta.name = 'antena_costa';
    this.mastro.add(this.antenaCosta);
    this.mundo.add(this.mastro);
  }

  _radio() {
    // cada linha nasce com o número de pontos que vai ter (o setFromPoints reaproveita o buffer)
    const linha = (cor, tracejado = false, n = 2) => {
      const g = new THREE.BufferGeometry().setFromPoints(Array.from({ length: n }, (_, i) => new THREE.Vector3(i, 0, 0)));
      const m = tracejado ? new THREE.LineDashedMaterial({ color: cor, dashSize: 120, gapSize: 80 })
                          : new THREE.LineBasicMaterial({ color: cor });
      const l = new THREE.Line(g, m);
      l.frustumCulled = false;
      this.mundo.add(l);
      return l;
    };
    this.vista = linha(0x3ddc84);
    this.vista.name = 'linha_de_vista';
    this.refletido = linha(0xffa94d, true, 3);
    this.refletido.name = 'raio_refletido';
    this.crista = linha(0x9fe0ff, true, N_CRISTA + 1);
    this.crista.name = 'crista_das_ondas';
    this.folga = linha(0xffe066);
    this.folga.name = 'folga_minima';
    // a 1.ª zona de Fresnel: o elipsoide quase transparente e, bem visível, o seu contorno no plano vertical
    // do percurso (o corte que interessa: é aí que o mar e a curvatura da Terra a podem tocar)
    this.fresnel = new THREE.Mesh(new THREE.SphereGeometry(1, 64, 24),
      new THREE.MeshBasicMaterial({ color: 0x3ddc84, transparent: true, opacity: 0.06, depthWrite: false,
                                    side: THREE.DoubleSide }));
    this.fresnel.name = 'zona_de_fresnel';
    this.fresnel.renderOrder = 5;
    this.mundo.add(this.fresnel);
    this.contorno = linha(0x3ddc84, false, 2 * (N_CONTORNO + 1));
    this.contorno.name = 'contorno_de_fresnel';
    this.contorno.material.transparent = true;
    this.contorno.material.opacity = 0.75;
    this.pontoReflexao = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.5, 32),
      new THREE.MeshBasicMaterial({ color: 0xffa94d }));
    this.pontoReflexao.name = 'ponto_de_reflexao';
    this.mundo.add(this.pontoReflexao);
  }

  // ---------------------------------------------------------------- a plataforma: cabo e gateway
  // u: a unidade preparada (unidade.js); config: /api/config. A cadeia fica no referencial da unidade, por
  // isso balança com a plataforma.
  ligarUnidade(u, config) {
    this.u = u;
    const raiz = u.raiz;
    const centro = a => paraCena(config.colunas.raio * Math.cos(a * Math.PI / 180),
                                 config.colunas.raio * Math.sin(a * Math.PI / 180), 0);
    this.colunas = config.colunas.angulos.map(centro);
    this.sensores = config.fairleads.map(([x, y, z]) => paraCena(x, y, z));
    const laranja = new THREE.MeshStandardMaterial({ color: 0xff8a1f, emissive: 0x8a3300, roughness: 0.5 });
    this.marcasSensor = this.sensores.map((p, i) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(0.9, 16, 10), laranja);
      m.name = `sensor_${i + 1}`;
      m.position.copy(p);
      raiz.add(m);
      return m;
    });
    this.matCabo = new THREE.MeshStandardMaterial({ color: 0xffb02e, emissive: 0x5a3000, roughness: 0.6 });
    this.cabos = new THREE.Group();
    this.cabos.name = 'cabos_dos_sensores';
    raiz.add(this.cabos);
    this.gateway = new THREE.Group();
    this.gateway.name = 'gateway';
    const caixa = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.7, 0.6),
                                 new THREE.MeshStandardMaterial({ color: 0x5e6b73, roughness: 0.6, metalness: 0.3 }));
    caixa.position.y = -0.9;
    this.gateway.add(caixa);
    const branco = new THREE.MeshStandardMaterial({ color: 0xf5f5f5, roughness: 0.4 });
    this.antenaOmni = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 1.6, 10), branco);
    // a Yagi: barra apontada à costa (+X) com 7 elementos (refletor, dipolo e diretores), na polarização
    // escolhida; fica fixa à plataforma, no topo da torre (não na nacelle, que roda com o vento). Não está à
    // escala: a 868 MHz os elementos têm ~17 cm.
    this.antenaDiretiva = new THREE.Group();
    this.antenaDiretiva.name = 'yagi';
    this.antenaDiretiva.add(new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 1.7, 8).rotateZ(Math.PI / 2).translate(0.85, 0, 0), branco));
    this.elementosYagi = new THREE.Group();
    for (let i = 0; i < 7; i++) {
      const comp = i === 0 ? 0.78 : i === 1 ? 0.7 : 0.62 - 0.03 * i;
      const e = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, comp, 6), branco);
      e.position.x = 0.08 + i * 0.26;
      this.elementosYagi.add(e);
    }
    this.antenaDiretiva.add(this.elementosYagi);
    this.antenaDiretiva.add(new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.12, 0.12).translate(-0.06, 0, 0), branco));
    this.gateway.add(this.antenaOmni, this.antenaDiretiva);
    raiz.add(this.gateway);
    this.antenaPlataforma = new THREE.Object3D();         // o ponto da antena, para a linha de vista
    this.gateway.add(this.antenaPlataforma);
  }

  _raioTorre(h) {
    const f = Math.min(1, Math.max(0, (h - TORRE.y0) / (TORRE.y1 - TORRE.y0)));
    return TORRE.r0 + (TORRE.r1 - TORRE.r0) * f;
  }

  // Põe o gateway à altura h (m acima do mar) e refaz os cabos: cada sensor sobe pela sua coluna até ao
  // convés, as das colunas 2 e 3 vêm pelo convés até à coluna 1, e um cabo só sobe até ao gateway.
  // Acima do convés o gateway fica na face leste da torre, à altura h (a 100 m, no topo da torre, junto à
  // nacelle). A Yagi vai sempre aí, fixa à plataforma; pol: a polarização dá a orientação dos elementos.
  definirPlataforma(h, diretiva, pol = 'V') {
    if (!this.u) return;
    const noConves = h <= H_CONVES_MAX;
    const xg = noConves ? X_TORRE + 5.7 : X_TORRE + this._raioTorre(h) + 0.45;
    this.gateway.position.set(xg, h, 0);
    this.antenaOmni.visible = !diretiva;
    this.antenaDiretiva.visible = Boolean(diretiva);
    this.elementosYagi.rotation.x = pol === 'H' ? Math.PI / 2 : 0;
    const juncao = new THREE.Vector3(X_TORRE + 5.2, CONVES, 0);
    const rotas = this.sensores.map((s, i) => {
      const c = this.colunas[i];
      const fora = new THREE.Vector3(s.x - c.x, 0, s.z - c.z).normalize().multiplyScalar(5.15).add(c);
      const pts = [s.clone(), fora.clone().setY(s.y), fora.clone().setY(CONVES)];
      if (i > 0) pts.push(c.clone().setY(CONVES), this.colunas[0].clone().setY(CONVES));
      pts.push(juncao.clone());
      return pts;
    });
    const subida = noConves
      ? [juncao.clone(), new THREE.Vector3(xg, CONVES, 0), new THREE.Vector3(xg, h - 1.2, 0)]
      : [juncao.clone(), new THREE.Vector3(X_TORRE + TORRE.r0 + 0.1, TORRE.y0 + 0.2, 0),
         new THREE.Vector3(X_TORRE + this._raioTorre(h) + 0.1, h - 1.2, 0)];
    this.rotas = rotas.map(r => [...r, ...subida.slice(1)]);       // sensor → gateway, para os impulsos
    for (const c of [...this.cabos.children]) { c.geometry.dispose(); this.cabos.remove(c); }
    for (const pts of [...rotas, subida]) {
      const caminho = new THREE.CurvePath();
      for (let k = 0; k < pts.length - 1; k++) caminho.add(new THREE.LineCurve3(pts[k], pts[k + 1]));
      this.cabos.add(new THREE.Mesh(new THREE.TubeGeometry(caminho, pts.length * 8, 0.4, 6, false), this.matCabo));
    }
  }

  // ponto ao longo da rota do sensor i (0..1), no mundo da cena (para os impulsos de dados)
  pontoNaRota(i, f, alvo = new THREE.Vector3()) {
    const r = this.rotas[i];
    const comp = [];
    let total = 0;
    for (let k = 0; k < r.length - 1; k++) { const l = r[k].distanceTo(r[k + 1]); comp.push(l); total += l; }
    let falta = f * total;
    for (let k = 0; k < comp.length; k++) {
      if (falta <= comp[k] || k === comp.length - 1) {
        alvo.lerpVectors(r[k], r[k + 1], Math.min(1, falta / comp[k]));
        return this.u.raiz.localToWorld(alvo);
      }
      falta -= comp[k];
    }
    return alvo;
  }

  // ---------------------------------------------------------------- o que vem da API e dos dados
  yMar(x, z = 0) {
    return this.eta - (x * x + z * z) / (2 * this.a);
  }

  // a costa (terra e mastro) à distância d da antena da plataforma
  definirDistancia(dM) {
    this.d = dM;
    this.xCosta = X_TORRE + dM;
    this.terra.position.x = this.xCosta;
  }

  // b: o balanço da API (/api/radio/balanco); a distância é a dele, para a cena e a física baterem
  definirRadio(b) {
    this.b = b;
    if (b.d_m !== this.d) this.definirDistancia(b.d_m);
    this.a = b.geometria.a_m;
    this.eta = b.entradas.mare_m;
    this.hs = b.entradas.hs_m;
    this.uniforms.uCurv.value = 1 / (2 * this.a);
    this.uniforms.uEta.value = this.eta;
    const yc = CHAO_COSTA - this.xCosta * this.xCosta / (2 * this.a);
    this.mastro.position.set(this.xCosta, yc, 0);
    this._mastroCorpo.scale.y = Math.max(1, b.h_costa_m - CHAO_COSTA);
    this.antenaCosta.position.set(-0.3, b.h_costa_m - CHAO_COSTA, 0);
    const cor = b.fora_do_modelo || b.obstruido ? 0xff5a4e : 0x3ddc84;
    this.vista.material.color.setHex(cor);
    this.fresnel.material.color.setHex(cor);
    this.contorno.material.color.setHex(cor);
  }

  // ondas do cenário 1 (só para se verem perto da plataforma; a física usa o Hs da API)
  definirOndas(hs, tp, dirDe) {
    const lista = this.uniforms.uOndas.value;
    const a = (hs / 4) * Math.sqrt(2 / N_ONDAS);
    for (let i = 0; i < N_ONDAS; i++) {
      const T = tp * (0.75 + 0.5 * i / (N_ONDAS - 1));
      const w = 2 * Math.PI / T, k = w * w / 9.81;
      const az = (dirDe + 180 + (i - (N_ONDAS - 1) / 2) * 12) * Math.PI / 180;   // para onde vão
      lista[i].set(k * Math.sin(az), -k * Math.cos(az), a, w);
    }
  }

  // ponto da antena da plataforma e da costa, no referencial do mundo (sem o exagero)
  antenas() {
    const A = this.mundo.worldToLocal(this.antenaPlataforma.getWorldPosition(new THREE.Vector3()));
    const B = new THREE.Vector3(this.xCosta - 0.3, this.mastro.position.y + this.antenaCosta.position.y, 0);
    return { A, B };
  }

  // a cada quadro: a linha de vista e a zona de Fresnel seguem a antena da plataforma, que balança
  atualizar(dt, exagero) {
    this.mundo.scale.y = exagero;
    this.mundo.updateMatrixWorld(true);
    this.uniforms.uTempo.value += dt;
    if (!this.b || !this.u) return;
    const { A, B } = this.antenas();
    const pos = (l, pts) => {
      l.geometry.setFromPoints(pts);
      if (l.material.isLineDashedMaterial) l.computeLineDistances();
    };
    pos(this.vista, [A, B]);
    const L = A.distanceTo(B);
    const raio = Math.sqrt(this.b.geometria.lambda_m * L) / 2;      // r(x) = sqrt(λ·x·(L−x)/L) ao longo do eixo
    this.fresnel.position.copy(A).add(B).multiplyScalar(0.5);
    this.fresnel.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), B.clone().sub(A).normalize());
    this.fresnel.scale.set(L / 2, raio, raio);
    // contorno: r(t) = sqrt(λ·L·t·(1−t)) para cima e para baixo da linha de vista, no plano vertical
    const u = B.clone().sub(A).normalize();
    const n = new THREE.Vector3(0, 1, 0).addScaledVector(u, -u.y).normalize();
    const lam = this.b.geometria.lambda_m, volta = [];
    for (let i = 0; i <= N_CONTORNO; i++) {
      const t = i / N_CONTORNO, r = Math.sqrt(lam * L * t * (1 - t));
      volta.push(A.clone().addScaledVector(u, L * t).addScaledVector(n, r));
    }
    for (let i = N_CONTORNO; i >= 0; i--) {
      const t = i / N_CONTORNO, r = Math.sqrt(lam * L * t * (1 - t));
      volta.push(A.clone().addScaledVector(u, L * t).addScaledVector(n, -r));
    }
    pos(this.contorno, volta);
    const x0 = A.x;
    const r = this.b.geometria.reflexao;
    this.refletido.visible = this.pontoReflexao.visible = Boolean(r);
    if (r) {
      const P = new THREE.Vector3(x0 + r.d1, this.yMar(x0 + r.d1), 0);
      pos(this.refletido, [A, P, B]);
      this.pontoReflexao.position.copy(P);
      this.pontoReflexao.scale.set(12, 1 / exagero, 12);
    }
    const crista = [];
    for (let i = 0; i <= N_CRISTA; i++) {
      const x = x0 + this.d * i / N_CRISTA;
      crista.push(new THREE.Vector3(x, this.yMar(x) + this.hs / 2, 0));
    }
    pos(this.crista, crista);
    const f = this.b.fresnel;
    const xf = x0 + f.x_m;
    const yLinha = A.y + (B.y - A.y) * (xf - A.x) / (B.x - A.x);
    pos(this.folga, [new THREE.Vector3(xf, this.yMar(xf) + this.hs / 2, 0), new THREE.Vector3(xf, yLinha, 0)]);
    this.pontoFolga = new THREE.Vector3(xf, (this.yMar(xf) + this.hs / 2 + yLinha) / 2, 0);
    this.pontoMeio = this.fresnel.position.clone();
    this.pontoReflexaoMundo = r ? this.pontoReflexao.position.clone() : null;
  }

  // de um ponto do mundo (sem exagero) para a cena (com exagero)
  naCena(p) {
    return this.mundo.localToWorld(p.clone());
  }
}
