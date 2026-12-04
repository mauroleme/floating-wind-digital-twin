// Leitura de campos do estado a partir das especificações dos extras do GLB e formatação dos valores.
//
// Uma especificação é «medida/campo», como em cad/MODELO_3D.md («plataforma/lastro_2»,
// «amarracao/tensao»). As etiquetas vêm do contexto da peça: a turbina da unidade onde está, a linha
// do nó amarracao_N, o cabo ou a profundidade dos objetos que a página desenha. Uma especificação pode
// fixar etiquetas com «|k=v»: «corrente_perfil/vel|prof=30».

let CONFIG = null;
export function usarConfig(config) { CONFIG = config; }

export function analisar(spec) {
  const [base, ...fixas] = spec.split('|');
  const [medida, campo] = base.split('/');
  const tags = {};
  for (const f of fixas) {
    const [k, v] = f.split('=');
    tags[k] = v;
  }
  return { medida, campo, tags };
}

// Etiquetas completas de uma especificação no contexto dado; null se faltar alguma.
export function etiquetas(spec, ctx) {
  const { medida, tags } = analisar(spec);
  const precisa = CONFIG.tags[medida] || [];
  const out = {};
  for (const k of precisa) {
    const v = tags[k] ?? ctx[k];
    if (v === undefined || v === null) return null;
    out[k] = String(v);
  }
  return out;
}

export function valor(estado, spec, ctx) {
  if (!estado) return undefined;
  const { medida, campo } = analisar(spec);
  const tags = etiquetas(spec, ctx);
  if (!tags) return undefined;
  let alvo = estado[medida];
  for (const k of CONFIG.tags[medida] || []) alvo = alvo ? alvo[tags[k]] : undefined;
  return alvo ? alvo[campo] : undefined;
}

export function descricao(spec) {
  const { medida, campo, tags } = analisar(spec);
  const d = (CONFIG.campos[medida] || {})[campo] || { nome: campo, unidade: '', casas: 1, tipo: 'num', fator: 1 };
  let nome = d.nome;
  if (tags.prof) nome += ` a ${tags.prof} m`;
  return Object.assign({}, d, { nome });
}

const numeros = {};
function nf(casas) {
  if (!numeros[casas]) numeros[casas] = new Intl.NumberFormat('pt-PT', { minimumFractionDigits: casas, maximumFractionDigits: casas });
  return numeros[casas];
}

export function formatarNumero(v, casas) {
  return nf(casas).format(v);
}

export function formatar(spec, v) {
  if (v === undefined || v === null || Number.isNaN(v)) return '—';
  const d = descricao(spec);
  if (d.tipo === 'estado') return CONFIG.estados[String(Math.round(v))] || String(v);
  if (d.tipo === 'int' && d.unidade === '') return CONFIG.alarmes[String(Math.round(v))] || String(v);
  const u = d.unidade ? (d.unidade === '°' ? '°' : ' ' + d.unidade) : '';
  return nf(d.casas).format(v * (d.fator || 1)) + u;
}

// Todas as especificações da mesma medida e etiquetas (para o «mais» do cartão).
export function irmaos(spec) {
  const { medida, tags } = analisar(spec);
  const fixas = Object.entries(tags).map(([k, v]) => `|${k}=${v}`).join('');
  return Object.keys(CONFIG.campos[medida] || {}).map(c => `${medida}/${c}${fixas}`);
}

function interpolarParagens(paragens, f, alvo) {
  const x = Math.max(0, Math.min(1, f));
  for (let i = 1; i < paragens.length; i++) {
    const [x1, c1] = paragens[i];
    const [x0, c0] = paragens[i - 1];
    if (x <= x1) {
      const g = (x - x0) / (x1 - x0);
      return alvo.setRGB(c0[0] + g * (c1[0] - c0[0]), c0[1] + g * (c1[1] - c0[1]), c0[2] + g * (c1[2] - c0[2]), 'srgb');
    }
  }
  const c = paragens[paragens.length - 1][1];
  return alvo.setRGB(c[0], c[1], c[2], 'srgb');
}

// Cor de 0 (verde) a 1 (vermelho), para o sensor de força. `alvo` é um THREE.Color.
const PARAGENS = [[0, [0.18, 0.75, 0.40]], [0.5, [0.98, 0.82, 0.20]], [0.8, [1.0, 0.50, 0.10]], [1, [0.90, 0.12, 0.12]]];

export function corEscala(f, alvo) {
  return interpolarParagens(PARAGENS, f, alvo);
}

// Escala térmica do modo temperatura (fase 4): a mesma para todas as peças, para se poderem comparar.
export const TEMPERATURA = { min: 10, max: 90 };
const TERMICA = [[0, [0.15, 0.25, 0.85]], [0.25, [0.10, 0.70, 0.95]], [0.45, [0.20, 0.80, 0.40]],
                 [0.65, [0.98, 0.85, 0.15]], [0.82, [1.0, 0.50, 0.08]], [1, [0.88, 0.10, 0.10]]];

export function corTemperatura(t, alvo) {
  return interpolarParagens(TERMICA, (t - TEMPERATURA.min) / (TEMPERATURA.max - TEMPERATURA.min), alvo);
}

// O gradiente da legenda, em CSS, com as mesmas paragens.
export function gradienteTemperatura() {
  const p = TERMICA.map(([x, c]) => `rgb(${c.map(v => Math.round(v * 255)).join(',')}) ${Math.round(x * 100)}%`);
  return `linear-gradient(to right, ${p.join(', ')})`;
}
