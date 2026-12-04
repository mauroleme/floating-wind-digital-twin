// Modos da nacelle (PLANO §2, fase 4), nas três turbinas ao mesmo tempo:
// - corte: esconde a casca_corte (a metade da frente, Z > 0) e deixa ver o interior; o cubo e a caixa
//   multiplicadora ficam translúcidos (fase 5), para se verem o pitch e o andar planetário;
// - translúcida: as duas metades da casca a ~30 % (cursor), desenhadas depois das peças opacas e sem
//   escrever no depth buffer, para se verem os veios a rodar lá dentro sem artefactos;
// - temperatura: pinta cada componente do interior pela temperatura dos seus dados (o primeiro campo
//   turbina/t_* de userData.dados, como nos cartões) numa escala térmica única; os componentes sem
//   temperatura ficam cinzentos. A casca não se pinta (taparia tudo com a cor do ar da nacelle).
// Funciona com o GLB e com as formas simples: só usa nomes e dados.
import * as THREE from 'three';
import { corTemperatura, valor } from './formato.js';

const CINZA = new THREE.Color(0x9aa3a8);

// o material que se vê e, se a peça estiver realçada pelo rato, o que volta quando o realce sai
function materiais(m) {
  return [m.material, m.userData._original].filter(Boolean);
}

export class ModosNacelle {
  constructor(unidades) {
    this.unidades = unidades;
    this.casca = 'inteira';
    this.opacidade = 0.3;
    this.temperatura = false;
    this._cor = new THREE.Color();
    this._ultimo = 0;
  }

  // modo: 'inteira' | 'corte' | 'translucida'. Nos dois últimos, as peças ocas (o cubo, que roda e por
  // isso não se corta, e a caixa multiplicadora, com o andar planetário) ficam também translúcidas, à
  // mesma opacidade, desenhadas antes da casca.
  definirCasca(modo, opacidade = this.opacidade) {
    this.casca = modo;
    this.opacidade = Math.max(0.05, Math.min(1, opacidade));
    const transl = modo === 'translucida';
    const abrir = transl || modo === 'corte';
    for (const u of this.unidades) {
      for (const m of u.ocos || []) {
        const a = m.userData.aspeto;
        m.renderOrder = abrir ? 5 : 0;
        for (const mat of materiais(m)) {
          mat.transparent = abrir || a.transparente;
          mat.opacity = abrir ? this.opacidade : a.opacidade;
          mat.depthWrite = abrir ? false : a.depthWrite;
          mat.needsUpdate = true;
        }
      }
      for (const m of u.cascas) {
        const a = m.userData.aspeto;
        m.visible = !(modo === 'corte' && m.userData.casca === 'casca_corte');
        m.renderOrder = transl ? 10 : 0;
        for (const mat of materiais(m)) {
          mat.transparent = transl || a.transparente;
          mat.opacity = transl ? this.opacidade : a.opacidade;
          mat.depthWrite = transl ? false : a.depthWrite;
          mat.needsUpdate = true;
        }
      }
    }
  }

  definirTemperatura(sim) {
    this.temperatura = sim;
    this._ultimo = 0;
    if (sim) return;
    for (const u of this.unidades) {
      for (const m of u.pecasNacelle) {
        for (const mat of materiais(m)) mat.color.copy(m.userData.aspeto.cor);
      }
    }
  }

  // Cor que uma peça tem no modo temperatura (para os testes compararem com a que está desenhada).
  corDe(m, estado, turbina, alvo = new THREE.Color()) {
    const s = m.userData.temperatura;
    const t = s ? valor(estado, s, { turbina }) : undefined;
    return t === undefined ? alvo.copy(CINZA) : corTemperatura(t, alvo);
  }

  // A cada quadro; as cores mudam 4 vezes por segundo (as temperaturas variam em minutos).
  atualizar(estado) {
    if (!this.temperatura || !estado) return;
    const agora = performance.now();
    if (agora - this._ultimo < 250) return;
    this._ultimo = agora;
    for (const u of this.unidades) {
      for (const m of u.pecasNacelle) {
        this.corDe(m, estado, u.turbina, this._cor);
        for (const mat of materiais(m)) mat.color.copy(this._cor);
      }
    }
  }
}
