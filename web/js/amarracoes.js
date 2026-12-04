// As 9 amarrações: catenária do fairlead (que anda com a plataforma) à âncora (fixa no fundo),
// calculada com a mesma geometria e os mesmos parâmetros do gerador (api/config → gerador/parametros.py).
// O troço pousado no fundo cresce e encolhe quando a plataforma se afasta. O sensor de força é
// pintado pela tensão que o gerador escreveu.
import * as THREE from 'three';
import { aDe, forma, grandezas } from './catenaria.js';
import { posePlataforma } from './eixos.js';
import { corEscala } from './formato.js';
import { TuboDinamico } from './tubo.js';

const N = 48;
const RAIO = 0.5;                 // m, desenhada mais grossa que a corrente de 130 mm, para se ver

export class Amarracoes {
  constructor(cena, config, unidades) {
    this.config = config;
    this.L = config.linha.comprimento;
    this.w = config.linha.peso_n_m;
    this.prof = config.profundidade;
    this.linhas = [];
    const matLinha = new THREE.MeshStandardMaterial({ color: 0x3a3f44, roughness: 0.7, metalness: 0.6 });
    const matAncora = new THREE.MeshStandardMaterial({ color: 0x4d5257, roughness: 0.6, metalness: 0.7 });
    unidades.forEach((u, iu) => {
      config.fairleads.forEach((f, j) => {
        const local = new THREE.Vector3(f[0], f[2], -f[1]);
        const a = config.ancoras[iu][j];
        const ancora = new THREE.Vector3(a[0], -this.prof, -a[1]);
        const ctx = { turbina: u.turbina, linha: String(j + 1) };
        const tubo = new TuboDinamico(N + 1, RAIO, matLinha, 6);
        tubo.userData = { rotulo: `Amarração ${j + 1} (linha)`, contexto: ctx,
                          dados: ['amarracao/tensao', 'amarracao/angulo', 'amarracao/pousado'] };
        cena.add(tubo);
        // âncora do modelo (já passada para a cena) ou uma desenhada aqui; X local = radial, para fora
        const an = (u.ancoras && u.ancoras[j]) || this._ancora(matAncora);
        if (!an.parent) cena.add(an);
        const c = config.centros[iu];
        an.position.copy(ancora);
        an.rotation.set(0, Math.atan2(a[1] - c[1], a[0] - c[0]), 0);
        an.userData.rotulo = an.userData.rotulo || `Âncora ${j + 1}`;
        an.userData.contexto = ctx;
        if (!Array.isArray(an.userData.dados)) an.userData.dados = ['amarracao/tensao', 'amarracao/pousado'];
        this.linhas.push({ u, j, local, ancora, tubo, an, pontos: Array.from({ length: N + 1 }, () => new THREE.Vector3()),
                           forma: [], calculo: null });
      });
    });
    this._tmp = new THREE.Object3D();
    this._fw = new THREE.Vector3();
    this._cor = new THREE.Color();
  }

  _ancora(mat) {
    // só se o modelo não trouxer ancora_N: placa enterrada para fora, haste virada para a plataforma (−X)
    const g = new THREE.Group();
    const placa = new THREE.Mesh(new THREE.BoxGeometry(5, 0.4, 4), mat);
    placa.rotation.z = -0.35;
    placa.position.set(1.0, 0.4, 0);
    const haste = new THREE.Mesh(new THREE.BoxGeometry(4.5, 0.5, 0.5), mat);
    haste.position.set(-1.8, 0.6, 0);
    g.add(placa, haste);
    return g;
  }

  // Fairlead no mundo e catenária para uma pose; devolve {X, h, a, ...grandezas}.
  calcular(linha, matrizUnidade) {
    const fw = this._fw.copy(linha.local).applyMatrix4(matrizUnidade);
    const dx = fw.x - linha.ancora.x, dz = fw.z - linha.ancora.z;
    const X = Math.hypot(dx, dz), h = fw.y + this.prof;
    const a = aDe(X, h, this.L);
    return Object.assign(grandezas(a, h, this.L, this.w), { X, h, dx: dx / X, dz: dz / X, topo: fw.clone() });
  }

  atualizar(estado) {
    const limite = this.config.linha.t_limite_kn;
    for (const ln of this.linhas) {
      ln.u.raiz.updateMatrixWorld();
      const c = this.calcular(ln, ln.u.raiz.matrixWorld);
      ln.calculo = c;
      forma(c.X, c.h, c.a, this.L, N, ln.forma);
      for (let i = 0; i <= N; i++) {
        const [s, z] = ln.forma[i];
        // pousada, a linha fica em cima do fundo; no fairlead acaba exatamente no ponto do sensor
        ln.pontos[i].set(ln.ancora.x + s * c.dx, -this.prof + z + RAIO * (1 - z / c.h), ln.ancora.z + s * c.dz);
      }
      ln.tubo.atualizar(ln.pontos);
      const t = estado && estado.amarracao && estado.amarracao[ln.u.turbina]
        ? estado.amarracao[ln.u.turbina][String(ln.j + 1)] : null;
      for (const m of ln.u.sensores[ln.j]) {
        if (t) {
          corEscala(t.tensao / limite, m.material.color);
          if (m.material.emissive) m.material.emissive.copy(m.material.color).multiplyScalar(0.35);
        }
      }
    }
  }

  // Para os testes: com a pose de uma amostra (sem interpolação), a tensão que a página calcula
  // contra a que o gerador escreveu nessa mesma amostra.
  verificar(estado) {
    const out = [];
    for (const ln of this.linhas) {
      const T = ln.u.turbina;
      const i = this.config.turbinas.indexOf(T);
      posePlataforma(this._tmp, this.config.centros[i], estado.plataforma[T]);
      this._tmp.updateMatrixWorld(true);
      const c = this.calcular(ln, this._tmp.matrixWorld);
      const s = estado.amarracao[T][String(ln.j + 1)];
      out.push({ turbina: T, linha: ln.j + 1, sensor: s.tensao, pagina: c.tensao,
                 angulo_sensor: s.angulo, angulo_pagina: c.angulo, pousado_sensor: s.pousado, pousado_pagina: c.pousado });
    }
    return out;
  }
}
