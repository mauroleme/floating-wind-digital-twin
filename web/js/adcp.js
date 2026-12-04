// ADCP no fundo e o perfil de corrente: uma seta por profundidade (10, 30, 50, 70 e 90 m), com o
// comprimento pela velocidade e a direção para onde a água vai.
import * as THREE from 'three';
import { anguloParaAzimute, paraCena } from './eixos.js';
import { corEscala } from './formato.js';

const M_POR_MS = 60;            // comprimento da seta por m/s

export class Adcp {
  // corpo: o nó «adcp» do modelo, já na cena (MODELO_3D.md); sem ele, desenha um aqui
  constructor(cena, config, corpo = null) {
    const [x, y] = config.adcp.posicao;
    const prof = config.profundidade;
    const base = paraCena(x, y, -prof);
    const todos = config.adcp.profundidades.flatMap(p => [`corrente_perfil/vel|prof=${p}`, `corrente_perfil/dir|prof=${p}`]);

    if (!corpo) {
      corpo = new THREE.Group();
      corpo.add(new THREE.Mesh(new THREE.CylinderGeometry(0.9, 1.2, 2.4, 3),
                               new THREE.MeshStandardMaterial({ color: 0xf2c230, roughness: 0.5 })));
      corpo.children[0].position.y = 1.2;
      cena.add(corpo);
    }
    corpo.position.copy(base);
    corpo.rotation.set(0, 0, 0);
    Object.assign(corpo.userData, { rotulo: 'ADCP (perfil de corrente)', contexto: {}, dados: todos });
    this.corpo = corpo;

    // feixe: linha fina até à superfície
    const feixe = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, prof - 3, 6),
                                 new THREE.MeshBasicMaterial({ color: 0x9fe8ff, transparent: true, opacity: 0.35 }));
    feixe.position.copy(base).setY(-prof / 2 + 1.5);
    feixe.raycast = () => {};
    cena.add(feixe);

    const haste = new THREE.CylinderGeometry(0.35, 0.35, 1, 10).rotateZ(-Math.PI / 2).translate(0.5, 0, 0);
    const ponta = new THREE.ConeGeometry(1.4, 4, 16).rotateZ(-Math.PI / 2).translate(2, 0, 0);
    this.setas = config.adcp.profundidades.map(p => {
      const g = new THREE.Group();
      g.position.copy(base).setY(-p);
      const m = new THREE.MeshStandardMaterial({ color: 0x66d0ff, roughness: 0.4, emissive: 0x113344 });
      const h = new THREE.Mesh(haste, m);
      const c = new THREE.Mesh(ponta, m);
      g.add(h, c);
      g.userData = { rotulo: `Corrente a ${p} m`, contexto: { prof: String(p) },
                     dados: ['corrente_perfil/vel', 'corrente_perfil/dir'] };
      cena.add(g);
      return { prof: String(p), g, h, c, m };
    });
  }

  atualizar(estado) {
    const perfil = estado && estado.corrente_perfil;
    if (!perfil) return;
    for (const s of this.setas) {
      const v = perfil[s.prof];
      if (!v) continue;
      const L = Math.max(2, v.vel * M_POR_MS);
      s.h.scale.set(L, 1, 1);
      s.c.position.x = L;
      s.g.rotation.y = anguloParaAzimute(v.dir);
      corEscala(v.vel / 0.8, s.m.color);
    }
  }
}
