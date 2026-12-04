// Cabos dinâmicos em «lazy wave» (PLANO §2, cad/MODELO_3D.md): saem da coluna 1 a −10 m (o ponto anda
// com a plataforma), descem ao vale a −68 m, sobem ao arco a −50 m sobre os flutuadores e tocam o fundo
// a ~220 m; entre os pontos de toque, seguem pelo fundo. A corcova sobe quando a curvatura no topo
// (dados) sobe, isto é, quando as pontas se aproximam.
//
// O modelo tem a saída virada para +Z (sul, a turbina seguinte). A chegada à turbina seguinte não está
// no modelo; aqui é a mesma forma ao espelho, na mesma coluna, virada para −Z.
import * as THREE from 'three';
import { paraCena, pontoNaUnidade } from './eixos.js';
import { TuboDinamico } from './tubo.js';

const N = 60;
const RAIO = 0.45;
const N_FLUTUADORES = 9;
const Y_SAIDA = -10;
// perfil a partir do ponto de saída: [distância horizontal (m), cota (m)]
const PERFIL = [[22, -38], [62, -68], [115, -50], [170, -84], [220, null]];
const NOMES = { 'T1-T2': 'Cabo T1–T2', 'T2-T3': 'Cabo T2–T3', exportacao: 'Cabo de exportação' };

export class Cabos {
  constructor(cena, config, unidades) {
    this.config = config;
    this.prof = config.profundidade;
    this.k0 = 0.04;
    const porTurbina = Object.fromEntries(unidades.map(u => [u.turbina, u]));
    const centro = T => {
      const c = config.centros[config.turbinas.indexOf(T)];
      return paraCena(c[0], c[1], 0);
    };
    const matCabo = new THREE.MeshStandardMaterial({ color: 0x1f2326, roughness: 0.6, metalness: 0.2 });
    const matFlut = new THREE.MeshStandardMaterial({ color: 0xf2a01e, roughness: 0.5, metalness: 0.1 });
    const geoFlut = new THREE.CylinderGeometry(1.3, 1.3, 1.8, 16);
    const rCol = config.colunas.raio, aCol1 = config.colunas.angulos[0], rFace = config.colunas.diametro / 2 + 0.6;
    this.secoes = [];
    for (const nome of config.cabos.nomes) {
      const [de, para] = config.cabos.pontas[nome];
      const dados = { rotulo: NOMES[nome], contexto: { cabo: nome }, dados: ['cabo/p_kw', 'cabo/t_max', 'cabo/curvatura'] };
      const toques = [];
      // a saída (sentido da rota) e, se houver turbina do outro lado, a chegada (sentido contrário)
      const rota = para ? centro(para).sub(centro(de)).normalize()
                        : paraCena(config.cabos.exportacao_para[0], config.cabos.exportacao_para[1], 0).normalize();
      for (const [T, d] of [[de, rota], para ? [para, rota.clone().negate()] : null].filter(Boolean)) {
        // ponto de saída na face da coluna 1 virada para a rota, no referencial da unidade
        const suspensao = pontoNaUnidade(rCol, aCol1, Y_SAIDA).addScaledVector(d, rFace);
        const base = centro(T).add(suspensao).setY(0);
        const em = (dist, y) => base.clone().addScaledVector(d, dist).setY(y);
        const curva = new THREE.CatmullRomCurve3([new THREE.Vector3(),
          ...PERFIL.map(([dist, y]) => em(dist, y === null ? -this.prof + RAIO : y))], false, 'centripetal');
        const tubo = new TuboDinamico(N, RAIO, matCabo, 8);
        tubo.userData = dados;
        cena.add(tubo);
        const flut = [];
        for (let k = 0; k < N_FLUTUADORES; k++) {
          const f = new THREE.Mesh(geoFlut, matFlut);
          f.userData = Object.assign({}, dados, { rotulo: `${NOMES[nome]} — flutuadores` });
          cena.add(f);
          flut.push(f);
        }
        this.secoes.push({ nome, unidade: porTurbina[T], suspensao, curva, arco: curva.points[3].y, tubo, flut,
                           pontos: Array.from({ length: N }, () => new THREE.Vector3()) });
        toques.push(curva.points[curva.points.length - 1].clone());
      }
      // troço no fundo, fixo
      const fim = toques.length === 2 ? toques[1] : toques[0].clone().addScaledVector(rota, 4000);
      const fundo = new TuboDinamico(2, RAIO, matCabo, 8);
      fundo.atualizar([toques[0], fim]);
      fundo.userData = dados;
      cena.add(fundo);
    }
    this._t = new THREE.Vector3();
    this._y = new THREE.Vector3(0, 1, 0);
  }

  atualizar(estado) {
    for (const s of this.secoes) {
      const c = s.curva;
      s.unidade.raiz.updateMatrixWorld();
      c.points[0].copy(s.suspensao).applyMatrix4(s.unidade.raiz.matrixWorld);
      const k = estado && estado.cabo && estado.cabo[s.nome] ? estado.cabo[s.nome].curvatura : this.k0;
      c.points[3].y = s.arco + Math.max(-8, Math.min(15, (k / this.k0 - 1) * 12));
      c.updateArcLengths();
      for (let i = 0; i < N; i++) c.getPointAt(i / (N - 1), s.pontos[i]);
      s.tubo.atualizar(s.pontos);
      s.flut.forEach((f, i) => {
        const u = 0.40 + 0.20 * i / (N_FLUTUADORES - 1);
        c.getPointAt(u, f.position);
        c.getTangentAt(u, this._t);
        f.quaternion.setFromUnitVectors(this._y, this._t);
      });
    }
  }
}
