// Tubo de raio constante que muda de forma a cada quadro sem criar geometria nova (amarrações e cabos).
import * as THREE from 'three';

const CIMA = new THREE.Vector3(0, 1, 0), LADO = new THREE.Vector3(1, 0, 0);
const t = new THREE.Vector3(), n = new THREE.Vector3(), b = new THREE.Vector3(), q = new THREE.Vector3();

export class TuboDinamico extends THREE.Mesh {
  constructor(nPontos, raio, material, lados = 6) {
    const g = new THREE.BufferGeometry();
    const nv = nPontos * (lados + 1);
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(nv * 3), 3));
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(nv * 3), 3));
    const idx = [];
    for (let i = 0; i < nPontos - 1; i++) {
      for (let j = 0; j < lados; j++) {
        const a = i * (lados + 1) + j, c = a + lados + 1;
        idx.push(a, c, a + 1, a + 1, c, c + 1);
      }
    }
    g.setIndex(idx);
    super(g, material);
    this.nPontos = nPontos;
    this.raio = raio;
    this.lados = lados;
    this.frustumCulled = false;
  }

  // pontos: array de THREE.Vector3 (pelo menos 2; se forem menos que nPontos, os últimos repetem-se)
  atualizar(pontos) {
    const pos = this.geometry.attributes.position.array;
    const nor = this.geometry.attributes.normal.array;
    const m = pontos.length;
    let k = 0;
    for (let i = 0; i < this.nPontos; i++) {
      const p = pontos[Math.min(i, m - 1)];
      const a = pontos[Math.max(Math.min(i, m - 1) - 1, 0)];
      const c = pontos[Math.min(Math.min(i, m - 1) + 1, m - 1)];
      t.subVectors(c, a);
      if (t.lengthSq() < 1e-12) t.set(1, 0, 0);
      t.normalize();
      n.crossVectors(t, Math.abs(t.y) > 0.99 ? LADO : CIMA).normalize();
      b.crossVectors(n, t);
      for (let j = 0; j <= this.lados; j++) {
        const ang = 2 * Math.PI * j / this.lados;
        q.copy(n).multiplyScalar(Math.cos(ang)).addScaledVector(b, Math.sin(ang));
        nor[k] = q.x; nor[k + 1] = q.y; nor[k + 2] = q.z;
        pos[k] = p.x + this.raio * q.x; pos[k + 1] = p.y + this.raio * q.y; pos[k + 2] = p.z + this.raio * q.z;
        k += 3;
      }
    }
    this.geometry.attributes.position.needsUpdate = true;
    this.geometry.attributes.normal.needsUpdate = true;
    this.geometry.computeBoundingSphere();
    this.geometry.computeBoundingBox();
  }
}
