// A unidade flutuante (plataforma + turbina): o GLB do PC quando existir, senão formas simples com
// os MESMOS nomes, origens e pivôs de cad/MODELO_3D.md. A lógica da página só fala com os nós por
// nome, por isso o GLB entra sem mexer nela.
//
// Ligação peça → dados: cada nó leva em userData.dados a lista de campos («medida/campo»), que é o
// que o GLTFLoader põe lá a partir dos extras do glTF. Aqui as formas simples levam a tabela
// «Peça → dados» do MODELO_3D.md.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { anguloNacelle, RAD } from './eixos.js';

// ------------------------------------------------------------------ medidas do MODELO_3D.md
export const M = {
  raioColunas: 28.87, raioColuna: 5.0, colunaY0: -19.2, colunaY1: 11.0, placa: [16, 0.8, 16],
  angulosColunas: [0, 120, 240],            // a partir de +X, para +Z (coluna 2 em Z > 0, a sudoeste)
  vigaSupY: 9.0, vigaSupD: 2.0, vigaInfY: -17.5, vigaInfD: 2.4, diagonalD: 1.4,
  fairleadR: 35.77, fairleadY: -14.0,
  turbina: [28.87, 11.8, 0], torreBase: 7.0, torreTopo: 5.3, torreAltura: 89.72,
  nacelle: [0, 89.72, 0], rotor: [-6.33, 2.48, 0], inclinacao: 5, cone: 3, raizPa: 1.5,
  raioRotor: 82.0, pontaVermelha: 6.0,
  // casca 30 % maior (3.ª versão): x −2,98 a 11,23, y −1,30 a 5,01, z ±3,79, no referencial da nacelle
  casca: { x: [-2.98, 11.23], y: [-1.30, 5.01], z: 3.79 },
  // mastro assente no tejadilho (GLB 0b1bf2b, 4/12)
  anemometro: [5.20, 6.713, 0.8], cataVento: [5.20, 6.713, -0.8],
  // mecanismos (MODELO_3D.md, «Mecanismos», 4/12): dentes 96/12 no pitch, 120/12 no yaw, 96/36/24 no planetário
  planetario: { x: 8.8, largura: 0.6, modulo: 0.026 },  // raio do porta-satélites 30·m = 0,78 m, como no GLB
  pitch: { modulo: 0.0365, y: 0.35 },                     // coroa de 1,75 m à volta da raiz da pá
  yaw: { modulo: 0.044, y: -1.35 },                       // coroa de 2,64 m no topo da torre
  // parte submersa
  // (números do gerador, que o Fusion passou a usar a 3/12; a página põe as âncoras e o ADCP onde a API diz)
  raioLastro: 4.7, lastroRepouso: [6, 9, 9],
  ancoraRaio: 714.7, ancoraY: -95,
  adcp: [-120, -95, 0],
  cabo: { coluna: 0, y: -10 },              // sai da coluna 1 a −10 m, virado para +Z (turbina seguinte)
};
export const NOMES_COLUNAS = ['coluna_1_torre', 'coluna_2', 'coluna_3'];

// Mecanismos da fase 5 (MODELO_3D.md, «Mecanismos»): cada um roda em torno do seu eixo local, com o ângulo
// tirado dos dados. A coroa de pitch procura-se dentro de cada pá (prepararUnidade).
export const MECANISMOS = ['cubo', 'caixa_multiplicadora', 'motor_pitch_1', 'motor_pitch_2', 'motor_pitch_3',
  'pinhao_pitch_1', 'pinhao_pitch_2', 'pinhao_pitch_3', 'coroa_yaw', 'pinhao_yaw_1', 'pinhao_yaw_2', 'pinhao_yaw_3',
  'pinhao_yaw_4', 'coroa_planetaria', 'portador_satelites', 'satelite_1', 'satelite_2', 'satelite_3', 'solar'];
// razões de transmissão: pinhão de pitch −96/12, pinhão de yaw 120/12, satélites −96/36 (relativos ao
// porta-satélites), solar 1 + 96/24 (coroa planetária fixa, entrada pelo porta-satélites)
export const RAZOES = { pinhaoPitch: -8, pinhaoYaw: 10, satelite: -96 / 36, solar: 5 };

// Nós que a página mexe ou consulta. Os que faltarem num GLB ficam registados na consola (não é erro).
export const NOS = ['turbina', 'torre', 'nacelle', 'rotor', 'pa_1', 'pa_2', 'pa_3', 'veio_lento', 'veio_rapido',
  'anemometro', 'cata_vento', 'casca', 'casca_corte', 'interior', 'trem_potencia', 'mastro_meteo', 'estrutura',
  ...NOMES_COLUNAS, 'amarracao_1', 'amarracao_2', 'amarracao_3', 'lastro_1', 'lastro_2', 'lastro_3',
  'ancora_1', 'ancora_2', 'ancora_3', 'adcp', 'cabo_dinamico', ...MECANISMOS];

// rótulos das formas simples; o GLB traz os seus em extras.descricao (tabela PECAS de cad/gerar_glb_unidade.py)
const ROTULOS = {
  unidade_flutuante: 'Unidade flutuante', turbina: 'Turbina', torre: 'Torre', nacelle: 'Nacelle', casca: 'Nacelle',
  casca_corte: 'Nacelle', rotor: 'Rotor', cubo: 'Cubo', pa_1: 'Pá 1', pa_2: 'Pá 2', pa_3: 'Pá 3',
  veio_lento: 'Veio principal', veio_rapido: 'Veio rápido', gerador: 'Gerador', rolamento_principal: 'Rolamento principal',
  caixa_multiplicadora: 'Caixa multiplicadora', conversor: 'Conversor', interior: 'Interior da nacelle',
  coroa_yaw: 'Sistema de yaw', mastro_meteo: 'Mastro meteorológico', anemometro: 'Anemómetro', cata_vento: 'Cata-vento',
  coroa_pitch: 'Rolamento e coroa de pitch', coroa_planetaria: 'Coroa planetária (fixa)',
  portador_satelites: 'Porta-satélites (entrada da caixa)', solar: 'Solar (saída do andar planetário, 5×)',
  estrutura: 'Plataforma', coluna_1_torre: 'Coluna 1 (torre)', coluna_2: 'Coluna 2', coluna_3: 'Coluna 3',
  amarracao_1: 'Amarração 1', amarracao_2: 'Amarração 2', amarracao_3: 'Amarração 3', sensor_forca: 'Sensor de força',
  lastro_1: 'Lastro da coluna 1', lastro_2: 'Lastro da coluna 2', lastro_3: 'Lastro da coluna 3',
  ancora_1: 'Âncora 1', ancora_2: 'Âncora 2', ancora_3: 'Âncora 3', adcp: 'ADCP (perfil de corrente)',
  cabo_dinamico: 'Cabo dinâmico',
};
const ROTULOS_NUMERADOS = [
  [/^motor_yaw_(\d)$/, 'Motor de yaw'], [/^pinhao_yaw_(\d)$/, 'Pinhão de yaw'], [/^motor_pitch_(\d)$/, 'Motor de pitch'],
  [/^pinhao_pitch_(\d)$/, 'Pinhão de pitch'], [/^satelite_(\d)$/, 'Satélite', ' (caixa planetária)'],
];

export function rotulo(obj) {
  const n = obj.userData.name || obj.name;
  if (obj.userData.rotulo) return obj.userData.rotulo;
  if (obj.userData.descricao) return obj.userData.descricao;
  if (ROTULOS[n]) return ROTULOS[n];
  for (const [re, texto, fim = ''] of ROTULOS_NUMERADOS) {
    const m = re.exec(n);
    if (m) return `${texto} ${m[1]}${fim}`;
  }
  return n.replace(/_/g, ' ');
}

// Procura pelo nome original do glTF (userData.name; o three.js pode mudar o .name para o tornar único),
// preferindo nós sem malha: num GLB do Fusion o componente e o corpo podem ter o mesmo nome.
export function encontrar(raiz, nome) {
  let malha = null, no = null;
  raiz.traverse(o => {
    if (no) return;
    if ((o.userData.name || o.name) === nome) {
      if (o.isMesh) { if (!malha) malha = o; } else no = o;
    }
  });
  return no || malha;
}

// ------------------------------------------------------------------ materiais
const MAT = {
  amarelo: new THREE.MeshStandardMaterial({ color: 0xe2a917, roughness: 0.55, metalness: 0.15 }),
  amareloEscuro: new THREE.MeshStandardMaterial({ color: 0xb8860b, roughness: 0.6, metalness: 0.2 }),
  placa: new THREE.MeshStandardMaterial({ color: 0x5b5f63, roughness: 0.8, metalness: 0.3 }),
  branco: new THREE.MeshStandardMaterial({ color: 0xeef0f2, roughness: 0.45, metalness: 0.05 }),
  cinza: new THREE.MeshStandardMaterial({ color: 0x8a9096, roughness: 0.5, metalness: 0.5 }),
  aco: new THREE.MeshStandardMaterial({ color: 0x6f7880, roughness: 0.35, metalness: 0.8 }),
  verde: new THREE.MeshStandardMaterial({ color: 0x3f6f5a, roughness: 0.5, metalness: 0.4 }),
  azul: new THREE.MeshStandardMaterial({ color: 0x2f5d8a, roughness: 0.5, metalness: 0.3 }),
  vermelho: new THREE.MeshStandardMaterial({ color: 0xd0302a, roughness: 0.5, metalness: 0.1 }),
  laranja: new THREE.MeshStandardMaterial({ color: 0xff7a00, roughness: 0.4, metalness: 0.2 }),
  escuro: new THREE.MeshStandardMaterial({ color: 0x2b2f33, roughness: 0.6, metalness: 0.4 }),
  luz: new THREE.MeshStandardMaterial({ color: 0xff2a1a, emissive: 0xff2a1a, emissiveIntensity: 1.5 }),
  // o cubo é oco: vê-se por dentro quando fica translúcido
  cubo: new THREE.MeshStandardMaterial({ color: 0xeef0f2, roughness: 0.45, metalness: 0.05, side: THREE.DoubleSide }),
  dourado: new THREE.MeshStandardMaterial({ color: 0xc8a046, roughness: 0.35, metalness: 0.8 }),
};

// ------------------------------------------------------------------ ajudas
function no(nome, pai, pos = [0, 0, 0]) {
  const g = new THREE.Group();
  g.name = nome;
  g.userData.name = nome;
  g.position.set(pos[0], pos[1], pos[2]);
  pai.add(g);
  return g;
}

function malha(nome, geo, mat, pai, pos) {
  const m = new THREE.Mesh(geo, mat);
  m.name = nome;
  m.userData.name = nome;
  if (pos) m.position.set(pos[0], pos[1], pos[2]);
  pai.add(m);
  return m;
}

const EIXO_Y = new THREE.Vector3(0, 1, 0);
function cilindroEntre(nome, a, b, raio, mat, pai, lados = 16) {
  const d = new THREE.Vector3().subVectors(b, a);
  const m = malha(nome, new THREE.CylinderGeometry(raio, raio, d.length(), lados), mat, pai);
  m.position.copy(a).addScaledVector(d, 0.5);
  m.quaternion.setFromUnitVectors(EIXO_Y, d.normalize());
  return m;
}

// cilindro com o eixo no X local, de x0 a x1
function cilindroX(nome, x0, x1, raio, mat, pai, lados = 24) {
  const g = new THREE.CylinderGeometry(raio, raio, x1 - x0, lados);
  g.rotateZ(Math.PI / 2);
  g.translate((x0 + x1) / 2, 0, 0);
  return malha(nome, g, mat, pai);
}

function caixa(nome, tam, centro, mat, pai) {
  return malha(nome, new THREE.BoxGeometry(tam[0], tam[1], tam[2]), mat, pai, centro);
}

// anel (coroa sem dentes) em torno do Y, de raio r0 a r1, com a largura w
function geoAnel(r0, r1, w, lados = 48) {
  const perfil = [[r0, -w / 2], [r1, -w / 2], [r1, w / 2], [r0, w / 2], [r0, -w / 2]].map(([x, y]) => new THREE.Vector2(x, y));
  return new THREE.LatheGeometry(perfil, lados);
}

// Engrenagem de n dentes e módulo m (raio primitivo n·m/2), com o eixo no Y local (eixo 'y') ou no X ('x').
// Os dentes são caixas: por fora de um disco, ou por dentro de um anel (coroa de dentes interiores).
function geoEngrenagem(n, m, w, { eixo = 'y', interior = false, anel = 0.12 } = {}) {
  const r = n * m / 2, h = 1.2 * m, largura = Math.PI * m * 0.5;
  const partes = [interior ? geoAnel(r + h / 2, r + h / 2 + anel, w, Math.max(48, n))
                           : new THREE.CylinderGeometry(r - h / 2, r - h / 2, w, Math.max(24, n))];
  for (let k = 0; k < n; k++) {
    partes.push(new THREE.BoxGeometry(h, w, largura).translate(r, 0, 0).rotateY(2 * Math.PI * k / n));
  }
  const g = mergeGeometries(partes.map(p => p.index ? p.toNonIndexed() : p));
  if (eixo === 'x') g.rotateZ(-Math.PI / 2);
  return g;
}

function pontoColuna(anguloGraus, raio, y) {
  const a = anguloGraus * RAD;
  return new THREE.Vector3(raio * Math.cos(a), y, raio * Math.sin(a));
}

// Pá ao longo do Y local (raiz → ponta), corda no Z, espessura no X; de y0 a y1 metros da raiz.
function corda(y) {
  if (y < 2) return 3.2;
  if (y < 14) return 3.2 + (5.4 - 3.2) * (y - 2) / 12;
  return 5.4 + (1.0 - 5.4) * (y - 14) / (M.raioRotor - M.raizPa - 14);
}
function espessura(y) {
  if (y < 2) return 3.2;
  if (y < 14) return 3.2 + (1.9 - 3.2) * (y - 2) / 12;
  return 1.9 + (0.25 - 1.9) * (y - 14) / (M.raioRotor - M.raizPa - 14);
}
function torcao(y) {
  return y < 14 ? 12 * RAD : 12 * RAD * (1 - (y - 14) / (M.raioRotor - M.raizPa - 14));
}
function geometriaPa(y0, y1, segmentos) {
  const g = new THREE.CylinderGeometry(1, 1, y1 - y0, 14, segmentos);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const y = y0 + p.getY(i) + (y1 - y0) / 2;
    const c = corda(y), e = espessura(y), tw = torcao(y);
    const x = p.getX(i) * e / 2;
    const z = p.getZ(i) * c / 2 + 0.2 * (c - 3.2);
    p.setXYZ(i, x * Math.cos(tw) - z * Math.sin(tw), y, x * Math.sin(tw) + z * Math.cos(tw));
  }
  g.computeVertexNormals();
  return g;
}

// ------------------------------------------------------------------ construção
export function construirUnidade() {
  const raiz = new THREE.Group();
  raiz.name = raiz.userData.name = 'unidade_flutuante';

  // colunas e placas da base
  const centros = M.angulosColunas.map(a => pontoColuna(a, M.raioColunas, 0));
  NOMES_COLUNAS.forEach((nome, i) => {
    const n = no(nome, raiz);
    const c = centros[i];
    const h = M.colunaY1 - M.colunaY0;
    malha('coluna', new THREE.CylinderGeometry(M.raioColuna, M.raioColuna, h, 48), MAT.amarelo, n,
          [c.x, (M.colunaY0 + M.colunaY1) / 2, c.z]);
    const placa = malha('placa_base', new THREE.BoxGeometry(...M.placa), MAT.placa, n,
                        [c.x, M.colunaY0 - M.placa[1] / 2, c.z]);
    placa.rotation.y = -M.angulosColunas[i] * RAD;
    n.userData.dados = [`plataforma/lastro_${i + 1}`, 'plataforma/alarme_agua'];
  });

  // estrutura: vigas superiores e inferiores, diagonais, flange da torre, plataforma de acesso
  const est = no('estrutura', raiz);
  est.userData.dados = ['plataforma/surge', 'plataforma/sway', 'plataforma/heave', 'plataforma/roll',
    'plataforma/pitch', 'plataforma/yaw', 'plataforma/inclinacao'];
  for (const [i, j] of [[0, 1], [1, 2], [0, 2]]) {
    const u = new THREE.Vector3().subVectors(centros[j], centros[i]).normalize();
    const ext = (y, k) => centros[k].clone().addScaledVector(u, k === i ? M.raioColuna : -M.raioColuna).setY(y);
    const s = `${i + 1}${j + 1}`;
    cilindroEntre(`viga_sup_${s}`, ext(M.vigaSupY, i), ext(M.vigaSupY, j), M.vigaSupD / 2, MAT.amarelo, est);
    cilindroEntre(`viga_inf_${s}`, ext(M.vigaInfY, i), ext(M.vigaInfY, j), M.vigaInfD / 2, MAT.amarelo, est);
    cilindroEntre(`diagonal_${s}`, ext(M.vigaInfY + 1.5, i), ext(M.vigaSupY - 1.0, j), M.diagonalD / 2, MAT.amarelo, est);
  }
  malha('flange_torre', new THREE.CylinderGeometry(4.1, 4.1, 0.8, 40), MAT.cinza, est,
        [M.turbina[0], M.colunaY1 + 0.4, 0]);
  caixa('plataforma_acesso', [5, 0.3, 9], [M.raioColunas + M.raioColuna + 2.5, M.colunaY1 - 0.15, 0], MAT.cinza, est);
  const gc = new THREE.Group();
  gc.name = gc.userData.name = 'guarda_corpo';
  est.add(gc);
  const xg = M.raioColunas + M.raioColuna;
  caixa('guarda_corpo', [5, 1.1, 0.08], [xg + 2.5, M.colunaY1 + 0.55, 4.5], MAT.amareloEscuro, gc);
  caixa('guarda_corpo', [5, 1.1, 0.08], [xg + 2.5, M.colunaY1 + 0.55, -4.5], MAT.amareloEscuro, gc);
  caixa('guarda_corpo', [0.08, 1.1, 9], [xg + 5, M.colunaY1 + 0.55, 0], MAT.amareloEscuro, gc);

  // amarrações: fairlead e sensor de força (ponta do sensor nos pontos do MODELO_3D.md)
  M.angulosColunas.forEach((a, i) => {
    const n = no(`amarracao_${i + 1}`, raiz);
    n.userData.dados = ['amarracao/tensao', 'amarracao/angulo', 'amarracao/pousado'];
    const r0 = M.raioColunas + M.raioColuna;
    const fl = caixa('fairlead', [1.4, 1.8, 1.8], [0, M.fairleadY, 0], MAT.escuro, n);
    fl.position.copy(pontoColuna(a, r0 + 0.5, M.fairleadY));
    fl.rotation.y = -a * RAD;
    cilindroEntre('sensor_forca', pontoColuna(a, r0 + 0.9, M.fairleadY), pontoColuna(a, M.fairleadR, M.fairleadY),
                  0.6, MAT.laranja, n, 20);
  });

  // turbina (os dados de cada nó são os da tabela PECAS de cad/gerar_glb_unidade.py, que é o que o GLB leva)
  const tur = no('turbina', raiz, M.turbina);
  tur.userData.dados = ['turbina/p_kw', 'turbina/estado'];
  const torre = no('torre', tur);
  torre.userData.dados = ['turbina/vib_torre'];
  malha('torre', new THREE.CylinderGeometry(M.torreTopo / 2, M.torreBase / 2, M.torreAltura, 48), MAT.branco, torre,
        [0, M.torreAltura / 2, 0]);
  // coroa de yaw: fixa no topo da torre, 120 dentes interiores; os pinhões da nacelle andam por dentro dela
  const coroaYaw = malha('coroa_yaw', geoEngrenagem(120, M.yaw.modulo, 0.3, { interior: true }), MAT.aco, torre,
                         [0, M.torreAltura + M.yaw.y, 0]);
  coroaYaw.userData.dados = ['turbina/yaw'];

  // nacelle: duas metades da casca (a de trás em Z < 0; a da frente, que o corte esconde, em Z > 0)
  const nac = no('nacelle', tur, M.nacelle);
  nac.userData.dados = ['turbina/t_nacelle', 'turbina/estado'];
  const C = M.casca;
  const cascaGeo = new THREE.BoxGeometry(C.x[1] - C.x[0], C.y[1] - C.y[0], C.z);
  const cx0 = (C.x[0] + C.x[1]) / 2, cy0 = (C.y[0] + C.y[1]) / 2;
  const casca = malha('casca', cascaGeo, MAT.branco, nac, [cx0, cy0, -C.z / 2]);
  const corte = malha('casca_corte', cascaGeo, MAT.branco, nac, [cx0, cy0, C.z / 2]);
  casca.userData.dados = corte.userData.dados = ['turbina/t_nacelle', 'turbina/estado'];
  const tilt = -M.inclinacao * RAD;
  // caixa do rolamento principal, onde o veio sai da frente da casca, no eixo do rotor
  const chum = cilindroX('chumaceira_principal', 1.0, 3.7, 1.9, MAT.cinza, nac);
  chum.position.set(M.rotor[0], M.rotor[1], 0);
  chum.rotation.z = tilt;

  // trem de potência e veios, com a origem e o eixo do rotor (x ao longo do veio, para trás)
  const trem = no('trem_potencia', nac, M.rotor);
  trem.rotation.z = tilt;
  const rol = cilindroX('rolamento_principal', 3.8, 5.0, 1.5, MAT.aco, trem);
  rol.userData.dados = ['turbina/t_rolamento'];
  caixa('apoio_rolamento', [1.6, 1.8, 3.2], [4.4, -1.8, 0], MAT.cinza, trem);
  const cx = cilindroX('caixa_multiplicadora', 7.0, 10.6, 1.8, MAT.verde, trem);
  cx.userData.dados = ['turbina/t_caixa'];
  // andar planetário (dentro da caixa, que fica translúcida no corte): coroa fixa de 96 dentes interiores,
  // entrada pelo porta-satélites (veio lento), 3 satélites de 36 e o solar de 24 a sair para o veio rápido
  const PL = M.planetario, rSat = 30 * PL.modulo;
  const coroaPl = malha('coroa_planetaria', geoEngrenagem(96, PL.modulo, PL.largura, { eixo: 'x', interior: true }),
                        MAT.aco, trem, [PL.x, 0, 0]);
  coroaPl.userData.dados = ['turbina/t_caixa'];
  const ger = cilindroX('gerador', 11.4, 14.6, 1.5, MAT.azul, trem);
  ger.userData.dados = ['turbina/t_gerador', 'turbina/rpm_gerador', 'turbina/p_kw'];
  cilindroX('ventilador_gerador', 14.6, 15.4, 0.9, MAT.escuro, trem);

  const vl = no('veio_lento', nac, M.rotor);
  vl.rotation.z = tilt;
  vl.userData.dados = ['turbina/rpm_rotor'];
  cilindroX('veio_principal', 0.8, 7.0, 0.6, MAT.aco, vl);
  cilindroX('flange_veio', 0.6, 0.9, 1.2, MAT.aco, vl);

  const ps = no('portador_satelites', nac, M.rotor);
  ps.rotation.z = tilt;
  ps.userData.dados = ['turbina/rpm_rotor'];
  const xa = PL.x - PL.largura / 2 - 0.08, xb = PL.x + PL.largura / 2 + 0.08;
  malha('portador', mergeGeometries([
    new THREE.CylinderGeometry(0.5, 0.5, xa - 7.0, 24).rotateZ(-Math.PI / 2).translate((7.0 + xa) / 2, 0, 0),
    new THREE.CylinderGeometry(rSat + 0.2, rSat + 0.2, 0.1, 32).rotateZ(-Math.PI / 2).translate(xa, 0, 0),
    geoAnel(0.25, rSat + 0.2, 0.1, 32).rotateZ(-Math.PI / 2).translate(xb, 0, 0),
  ].map(g => g.toNonIndexed())), MAT.aco, ps);
  for (let k = 0; k < 3; k++) {
    const a = k * 2 * Math.PI / 3;
    const s = no(`satelite_${k + 1}`, ps, [PL.x, rSat * Math.cos(a), rSat * Math.sin(a)]);
    s.userData.dados = ['turbina/rpm_rotor'];
    malha('satelite', geoEngrenagem(36, PL.modulo, PL.largura - 0.1, { eixo: 'x' }), MAT.dourado, s);
  }
  const sol = no('solar', nac, M.rotor);
  sol.rotation.z = tilt;
  sol.userData.dados = ['turbina/rpm_rotor', 'turbina/rpm_gerador'];
  malha('solar', mergeGeometries([
    geoEngrenagem(24, PL.modulo, PL.largura, { eixo: 'x' }).translate(PL.x, 0, 0),
    new THREE.CylinderGeometry(0.12, 0.12, 10.6 - PL.x, 12).rotateZ(-Math.PI / 2).translate((PL.x + 10.6) / 2, 0, 0).toNonIndexed(),
  ]), MAT.dourado, sol);

  const vr = no('veio_rapido', nac, M.rotor);
  vr.rotation.z = tilt;
  vr.userData.dados = ['turbina/rpm_gerador'];
  cilindroX('veio_rapido', 10.6, 11.4, 0.18, MAT.aco, vr, 12);
  const disco = cilindroX('disco_travao', 10.86, 10.94, 0.7, MAT.vermelho, vr, 32);
  disco.userData.rotulo = 'Disco do travão';
  cilindroX('acoplamento', 11.15, 11.4, 0.32, MAT.escuro, vr, 16);

  const int = no('interior', nac);
  int.userData.dados = ['turbina/t_nacelle', 'turbina/estado'];
  caixa('bastidor', [13.6, 0.5, 3.0], [4.1, -0.75, 0], MAT.cinza, int);
  caixa('piso', [13.9, 0.1, 7.2], [4.1, -1.2, 0], MAT.escuro, int);
  caixa('conversor', [1.6, 2.6, 1.0], [10.0, 0.1, -2.6], MAT.cinza, int).userData.dados = ['turbina/t_conversor'];
  caixa('armario_controlo', [1.2, 2.2, 0.8], [8.0, 0.0, 2.7], MAT.cinza, int);
  // motores de yaw e, por baixo de cada um, o seu pinhão (nó da nacelle, roda em Y), dentro da coroa da torre
  const ry = (120 - 12) * M.yaw.modulo / 2 / Math.SQRT2;
  [[ry, ry], [ry, -ry], [-ry, ry], [-ry, -ry]].forEach(([x, z], k) => {
    const mot = malha(`motor_yaw_${k + 1}`, new THREE.CylinderGeometry(0.25, 0.25, 1.0, 16), MAT.escuro, int, [x, -0.7, z]);
    mot.userData.dados = ['turbina/yaw'];
    const pin = no(`pinhao_yaw_${k + 1}`, nac, [x, M.yaw.y, z]);
    pin.userData.dados = ['turbina/yaw'];
    malha('pinhao', geoEngrenagem(12, M.yaw.modulo, 0.3), MAT.aco, pin);
  });
  malha('extintor_1', new THREE.CylinderGeometry(0.12, 0.12, 0.6, 12), MAT.vermelho, int, [10.6, -0.85, 3.2]);
  malha('extintor_2', new THREE.CylinderGeometry(0.12, 0.12, 0.6, 12), MAT.vermelho, int, [10.6, -0.85, -3.2]);
  caixa('grua_servico', [0.3, 0.3, 5.0], [9.8, 4.6, 0], MAT.amareloEscuro, int);

  // mastro meteorológico, anemómetro e cata-vento (em cima da casca, atrás)
  const mm = no('mastro_meteo', nac);
  mm.userData.dados = ['metoceano/vento', 'metoceano/dir_vento', 'metoceano/ti', 'metoceano/t_ar'];
  const xm = M.anemometro[0], ym = M.anemometro[1];
  malha('mastro', new THREE.CylinderGeometry(0.1, 0.12, ym + 0.9 - C.y[1], 10), MAT.cinza, mm,
        [xm, (C.y[1] + ym + 0.9) / 2, 0]);
  caixa('mastro', [0.12, 0.12, 1.8], [xm, ym - 0.15, 0], MAT.cinza, mm);
  malha('luzes_aviacao', new THREE.SphereGeometry(0.18, 12, 8), MAT.luz, mm, [xm, ym + 1.0, 0]);

  const an = no('anemometro', nac, M.anemometro);
  an.userData.dados = ['metoceano/vento', 'metoceano/dir_vento', 'metoceano/ti', 'metoceano/t_ar'];
  const partes = [new THREE.CylinderGeometry(0.03, 0.03, 0.5, 8).translate(0, 0.25, 0)];
  for (let k = 0; k < 3; k++) {
    const b = k * 2 * Math.PI / 3;
    partes.push(new THREE.BoxGeometry(0.4, 0.03, 0.03).translate(0.2, 0.45, 0).rotateY(b));
    partes.push(new THREE.SphereGeometry(0.1, 10, 6, 0, Math.PI).rotateY(Math.PI / 2).translate(0.42, 0.45, 0).rotateY(b));
  }
  malha('anemometro', mergeGeometries(partes), MAT.escuro, an);

  const cv = no('cata_vento', nac, M.cataVento);
  cv.userData.dados = ['metoceano/vento', 'metoceano/dir_vento', 'metoceano/ti', 'metoceano/t_ar'];
  malha('cata_vento', mergeGeometries([
    new THREE.CylinderGeometry(0.03, 0.03, 0.45, 8).translate(0, 0.22, 0),
    new THREE.BoxGeometry(1.1, 0.03, 0.03).translate(0.05, 0.45, 0),
    new THREE.ConeGeometry(0.07, 0.25, 10).rotateZ(Math.PI / 2).translate(-0.6, 0.45, 0),
    new THREE.BoxGeometry(0.35, 0.3, 0.02).translate(0.55, 0.45, 0),
  ]), MAT.escuro, cv);

  // rotor: origem e inclinação do eixo; rotação em torno do X local
  const rot = no('rotor', nac, M.rotor);
  rot.rotation.z = tilt;
  rot.userData.dados = ['turbina/rpm_rotor'];
  // cubo oco (casca fina, vista dos dois lados): fica translúcido no corte para se ver o pitch lá dentro
  const cubo = malha('cubo', mergeGeometries([
    new THREE.SphereGeometry(2.4, 32, 16).scale(1.5, 1, 1).translate(-1.2, 0, 0),
    new THREE.CylinderGeometry(2.2, 2.2, 2.6, 32, 1, true).rotateZ(Math.PI / 2).translate(0.2, 0, 0),
  ].map(g => g.toNonIndexed())), MAT.cubo, rot);
  cubo.userData.dados = ['turbina/rpm_rotor', 'turbina/pitch'];
  const L = M.raioRotor - M.raizPa;
  const geoPa = geometriaPa(0, L - M.pontaVermelha, 24);
  const geoPonta = geometriaPa(L - M.pontaVermelha, L, 3);
  // pitch: coroa de 96 dentes na raiz de cada pá (roda com ela); o pinhão de 12 e o motor ficam no rotor,
  // com o eixo paralelo ao da pá, do lado do nariz (−X local da pá), dentro do cubo
  const PT = M.pitch, rCoroa = 96 * PT.modulo / 2, rPinhao = 12 * PT.modulo / 2;
  const geoCoroaPitch = geoEngrenagem(96, PT.modulo, 0.25);
  const geoPinhaoPitch = geoEngrenagem(12, PT.modulo, 0.25);
  const qx = new THREE.Quaternion(), qz = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), M.cone * RAD);
  for (let k = 0; k < 3; k++) {
    const b = k * 120 * RAD;
    const pa = no(`pa_${k + 1}`, rot, [0, M.raizPa * Math.cos(b), M.raizPa * Math.sin(b)]);
    pa.quaternion.copy(qx.setFromAxisAngle(new THREE.Vector3(1, 0, 0), b)).multiply(qz);
    pa.userData.dados = ['turbina/pitch'];
    malha('pa', geoPa, MAT.branco, pa);
    malha('pa_ponta', geoPonta, MAT.vermelho, pa);
    malha('coroa_pitch', geoCoroaPitch, MAT.aco, pa, [0, PT.y, 0]).userData.dados = ['turbina/pitch'];
    const naPa = (x, y) => new THREE.Vector3(x, y, 0).applyQuaternion(pa.quaternion).add(pa.position).toArray();
    const pin = no(`pinhao_pitch_${k + 1}`, rot, naPa(-(rCoroa + rPinhao), PT.y));
    pin.quaternion.copy(pa.quaternion);
    pin.userData.dados = ['turbina/pitch'];
    malha('pinhao', geoPinhaoPitch, MAT.aco, pin);
    const mot = malha(`motor_pitch_${k + 1}`, new THREE.CylinderGeometry(0.2, 0.2, 0.8, 16), MAT.escuro, rot,
                      naPa(-(rCoroa + rPinhao), PT.y - 0.55));
    mot.quaternion.copy(pa.quaternion);
    mot.userData.dados = ['turbina/pitch'];
  }

  // ---------------------------------------------- parte submersa (MODELO_3D.md, «Parte submersa»)
  // lastro: origem no fundo da coluna; o corpo tem a altura do repouso do modelo e o nível é a escala em Y
  const matAgua = new THREE.MeshStandardMaterial({ color: 0x2f86d6, emissive: 0x0d3a66, transparent: true,
                                                   opacity: 0.85, roughness: 0.2 });
  M.angulosColunas.forEach((a, i) => {
    const c = pontoColuna(a, M.raioColunas, M.colunaY0);
    const n = no(`lastro_${i + 1}`, raiz, [c.x, c.y, c.z]);
    n.userData.dados = [`plataforma/lastro_${i + 1}`];
    const h = M.lastroRepouso[i];
    malha('agua', new THREE.CylinderGeometry(M.raioLastro, M.raioLastro, h, 40).translate(0, h / 2, 0), matAgua, n);
  });

  // âncoras de arrasto (fixas no fundo: a página tira-as da unidade); X local = direção radial, para fora
  const geoAncora = mergeGeometries([
    new THREE.BoxGeometry(5, 0.4, 4).rotateZ(-0.35).translate(1.0, 0.4, 0),
    new THREE.BoxGeometry(4.5, 0.5, 0.5).translate(-1.8, 0.6, 0),
  ]);
  M.angulosColunas.forEach((a, i) => {
    const p = pontoColuna(a, M.ancoraRaio, M.ancoraY);
    const n = no(`ancora_${i + 1}`, raiz, [p.x, p.y, p.z]);
    n.rotation.y = -a * RAD;
    malha('ancora', geoAncora, MAT.escuro, n);
  });

  // ADCP no fundo (fixo; a página usa um só, o da T2)
  const adcp = no('adcp', raiz, M.adcp);
  const pernas = [];
  for (let k = 0; k < 3; k++) {
    const b = k * 2 * Math.PI / 3;
    pernas.push(new THREE.CylinderGeometry(0.08, 0.08, 2.4, 8).rotateZ(0.35).translate(-0.4, 1.1, 0).rotateY(b));
  }
  pernas.push(new THREE.TorusGeometry(0.7, 0.06, 8, 24).rotateX(Math.PI / 2).translate(0, 2.0, 0));
  malha('armacao', mergeGeometries(pernas), new THREE.MeshStandardMaterial({ color: 0xf2c230, roughness: 0.5 }), adcp);
  malha('sensor', new THREE.CylinderGeometry(0.45, 0.55, 0.9, 20), MAT.escuro, adcp, [0, 2.5, 0]);

  // cabo dinâmico: sai da coluna 1 a −10 m, virado para +Z; o cabo em si é a página que o desenha
  const cd = no('cabo_dinamico', raiz);
  cd.userData.dados = ['cabo/p_kw', 'cabo/t_max', 'cabo/curvatura'];
  const c1 = pontoColuna(M.angulosColunas[M.cabo.coluna], M.raioColunas, M.cabo.y);
  caixa('suporte_cabo', [1.6, 1.6, 0.8], [c1.x, c1.y, c1.z + M.raioColuna + 0.4], MAT.cinza, cd);
  malha('reforco_curvatura', new THREE.CylinderGeometry(0.9, 0.35, 6, 16), MAT.escuro, cd,
        [c1.x, c1.y - 3.6, c1.z + M.raioColuna + 0.9]);
  malha('flutuadores', mergeGeometries(Array.from({ length: 9 }, (_, k) =>
    new THREE.CylinderGeometry(1.3, 1.3, 1.8, 16).rotateX(Math.PI / 2).translate(c1.x, -51, c1.z + 100 + 6 * k))),
    new THREE.MeshStandardMaterial({ color: 0xf2a01e, roughness: 0.5 }), cd);
  return raiz;
}

// ------------------------------------------------------------------ carregar
// O GLB do PC quando existe; «?modelo=formas» no endereço força as formas simples (testes, comparação).
export async function carregarModelo(config) {
  const url = config.modelos && config.modelos.unidade;
  const forcarFormas = new URLSearchParams(location.search).get('modelo') === 'formas';
  if (url && !forcarFormas) {
    try {
      const g = await new GLTFLoader().loadAsync(url);
      return { modelo: g.scene, origem: `GLB (${url})` };
    } catch (e) {
      console.warn('GLB da unidade não carregou; uso as formas simples:', e);
    }
  }
  return { modelo: construirUnidade(), origem: 'formas simples' };
}

// Campos do nó com dados mais próximo (a peça ou um antepassado), como nos cartões.
function dadosDe(obj) {
  for (let p = obj; p; p = p.parent) if (Array.isArray(p.userData.dados) && p.userData.dados.length) return p.userData.dados;
  return [];
}

// Material próprio desta unidade (no GLB os materiais são partilhados) e o aspeto original guardado,
// para os modos da nacelle voltarem sempre ao modelo.
function guardar(o) {
  if (o.userData.aspeto) return;
  o.material = o.material.clone();
  o.userData.aspeto = { cor: o.material.color.clone(), opacidade: o.material.opacity,
                        transparente: o.material.transparent, depthWrite: o.material.depthWrite };
}

// Malhas da nacelle para os modos da fase 4: a casca (corte e translúcido) e as peças que o modo
// temperatura pinta ou acinzenta. Fora ficam o rotor e o mastro meteorológico, que o modo temperatura não toca.
function malhasDaNacelle(nos) {
  const cascas = [];
  for (const n of ['casca', 'casca_corte']) {
    if (nos[n]) nos[n].traverse(o => { if (o.isMesh) { guardar(o); o.userData.casca = n; cascas.push(o); } });
  }
  const pecas = [];
  if (nos.nacelle) {
    const fora = new Set(['rotor', 'mastro_meteo', 'anemometro', 'cata_vento'].map(n => nos[n]).filter(Boolean));
    const visitar = o => {
      if (fora.has(o)) return;
      if (o.isMesh && !o.userData.casca) {
        guardar(o);
        o.userData.temperatura = dadosDe(o).find(s => /^turbina\/t_/.test(s)) || null;
        pecas.push(o);
      }
      o.children.forEach(visitar);
    };
    visitar(nos.nacelle);
  }
  return { cascas, pecas };
}

// Peças ocas que ficam translúcidas nos modos Corte e Translúcida, como a casca: o cubo (roda, por isso
// não se corta) e a caixa multiplicadora (para se ver o andar planetário).
function malhasOcas(nos) {
  const ocos = [];
  for (const n of ['cubo', 'caixa_multiplicadora']) {
    if (nos[n]) nos[n].traverse(o => { if (o.isMesh) { guardar(o); o.userData.oco = n; ocos.push(o); } });
  }
  return ocos;
}

// ------------------------------------------------------------------ ligar uma cópia à página
const qTmp = new THREE.Quaternion();
const EX = new THREE.Vector3(1, 0, 0), EY = new THREE.Vector3(0, 1, 0);
const VOLTA = 2 * Math.PI;
const mod = (a, m) => ((a % m) + m) % m;

export function girar(obj, eixo, angulo) {
  if (!obj) return;
  obj.quaternion.copy(obj.userData.q0).multiply(qTmp.setFromAxisAngle(eixo, angulo));
}

// Um quadro da turbina: yaw da nacelle, rotor e veios, pitch, mecanismos (MODELO_3D.md, «Mecanismos») e
// sensores do mastro. t = turbina[T] interpolada; met = metoceano (ou null); yawPlataforma em graus.
// O ângulo do rotor acumula-se sem dar a volta (voltaRotor), porque as engrenagens o multiplicam por
// razões não inteiras: tirar-lhe as voltas faria saltar os satélites.
export function animarTurbina(u, t, dt, met, yawPlataforma) {
  const n = u.nos;
  girar(n.nacelle, EY, anguloNacelle(t.yaw, yawPlataforma));
  u.voltaRotor += t.rpm_rotor * VOLTA / 60 * dt;
  u.anguloRotor = mod(u.voltaRotor, VOLTA);
  u.anguloRapido = mod(u.anguloRapido + t.rpm_gerador * VOLTA / 60 * dt, VOLTA);
  girar(n.rotor, EX, u.anguloRotor);
  girar(n.veio_lento, EX, u.anguloRotor);
  girar(n.veio_rapido, EX, u.anguloRapido);
  girar(n.portador_satelites, EX, u.anguloRotor);
  const sat = mod(RAZOES.satelite * u.voltaRotor, VOLTA);
  for (let k = 1; k <= 3; k++) girar(n[`satelite_${k}`], EX, sat);
  girar(n.solar, EX, mod(RAZOES.solar * u.voltaRotor, VOLTA));
  for (let k = 1; k <= 3; k++) {
    girar(n[`pa_${k}`], EY, t.pitch * RAD);
    girar(n[`pinhao_pitch_${k}`], EY, mod(RAZOES.pinhaoPitch * t.pitch * RAD, VOLTA));
  }
  for (let k = 1; k <= 4; k++) girar(n[`pinhao_yaw_${k}`], EY, mod(RAZOES.pinhaoYaw * t.yaw * RAD, VOLTA));
  if (met) {
    u.anguloAnemometro = (u.anguloAnemometro + 1.5 * met.vento * dt) % VOLTA;
    girar(n.anemometro, EY, -u.anguloAnemometro);
    girar(n.cata_vento, EY, (t.yaw - met.dir_vento) * RAD);
  }
}

export function prepararUnidade(modelo, turbina) {
  const raiz = modelo.clone(true);
  raiz.userData.turbina = turbina;
  raiz.userData.unidade = true;
  const nos = {}, faltam = [];
  for (const n of NOS) {
    nos[n] = encontrar(raiz, n);
    if (nos[n]) nos[n].userData.q0 = nos[n].quaternion.clone();
    else faltam.push(n);
  }
  // a coroa de pitch é um corpo dentro de cada pá (roda com ela: a página não lhe mexe)
  for (let k = 1; k <= 3; k++) {
    if (nos[`pa_${k}`] && !encontrar(nos[`pa_${k}`], 'coroa_pitch')) faltam.push(`pa_${k}/coroa_pitch`);
  }
  // materiais próprios onde a página muda cor ou transparência (no GLB os materiais são partilhados)
  const sensores = [1, 2, 3].map(i => {
    const am = nos[`amarracao_${i}`];
    const s = am ? encontrar(am, 'sensor_forca') : null;
    const malhas = [];
    if (s) s.traverse(o => { if (o.isMesh) { o.material = o.material.clone(); malhas.push(o); } });
    return malhas;
  });
  const colunas = NOMES_COLUNAS.map(n => {
    const malhas = [];
    if (nos[n]) nos[n].traverse(o => {
      if (o.isMesh) {
        o.material = o.material.clone();
        o.userData.opacidadeOriginal = o.material.opacity;
        malhas.push(o);
      }
    });
    return malhas;
  });
  // lastro: o nível dos dados é a escala em Y sobre a altura com que o corpo vem desenhado
  raiz.updateMatrixWorld(true);
  const lastros = [1, 2, 3].map(i => {
    const n = nos[`lastro_${i}`];
    if (!n) return null;
    const b = new THREE.Box3().setFromObject(n);
    n.userData.alturaModelo = Math.max(0.1, b.max.y - b.min.y);
    n.visible = false;                      // só se vê debaixo de água, com as colunas transparentes
    return n;
  });
  // os flutuadores do modelo estão na forma de repouso; a página desenha os seus ao longo da curva dos dados
  const flut = nos.cabo_dinamico ? encontrar(nos.cabo_dinamico, 'flutuadores') : null;
  if (flut) flut.visible = false;
  const { cascas, pecas } = malhasDaNacelle(nos);
  const ocos = malhasOcas(nos);
  return { raiz, nos, faltam, sensores, colunas, lastros, cascas, pecasNacelle: pecas, ocos, turbina,
           voltaRotor: 0, anguloRotor: 0, anguloRapido: 0, anguloAnemometro: 0 };
}
