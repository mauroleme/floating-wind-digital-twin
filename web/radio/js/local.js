// O que a API do rádio faz (api/radio.py), traduzido, para a página /radio funcionar sem servidor (GitHub
// Pages): valida o pedido, junta as entradas do momento (Hs, maré, apontamento e tensões, da gravação) e chama
// o fisica.js, que é a tradução do radio/fisica.py. Devolve os mesmos objetos que /api/radio/balanco e
// /api/radio/curva; os testes (test_fisica_js.py) comparam-nos com os da API.
import * as F from '../fisica.js';

export const TURBINA = 'T2';
export const D_COSTA_KM = 18.0;
export const K_INFINITO = 1e9;
const MARE_AMPLITUDE_M = 1.5;
const MARE_PERIODO_S = 12.42 * 3600;
const PAYLOAD_BYTES = 12;
const INTERVALO_CELULAR_S = 10.0;
const LIMITES = { h_m: [1.0, 200.0], k: [0.5, 100.0], d_km: [0.5, 100.0], hs: [0.0, 20.0], mare: [-5.0, 5.0],
                  apont: [0.0, 90.0] };
const YAGI = [['800–870 MHz', 800e6, 870e6, 10.0, 50.0], ['1800 MHz', 1710e6, 1880e6, 12.0, 35.0]];
const H_CONVES_MAX = 16.0;
const H_NACELLE_MIN = 95.0;

export const mare_m = t => MARE_AMPLITUDE_M * Math.cos(2 * Math.PI * t / MARE_PERIODO_S);

// erro = √(yaw² + el²), el = pitch·cos Δ + roll·sin Δ, com Δ = yaw (ver api/radio.py)
export function apontamento(roll, pitch, yaw) {
  const delta = yaw * Math.PI / 180;
  const el = pitch * Math.cos(delta) + roll * Math.sin(delta);
  return { erro_graus: Math.hypot(yaw, el), azimute_graus: yaw, elevacao_graus: el, delta_graus: yaw };
}

export function yagi(f_hz) {
  for (const [banda, f0, f1, g, hpbw] of YAGI) if (f0 <= f_hz && f_hz <= f1) return { banda, g_dbi: g, hpbw_graus: hpbw };
  throw new Error(`não há Yagi para ${f_hz / 1e6} MHz`);
}

export function montagem(antena, h_plat) {
  if (h_plat <= H_CONVES_MAX) return 'convés';
  if (h_plat < H_NACELLE_MIN) return 'torre';
  return antena === 'yagi' ? 'topo da torre' : 'nacelle';
}

class PedidoInvalido extends Error {}

function numero(nome, v, limites) {
  const x = typeof v === 'number' ? v : (String(v).trim() === '' ? NaN : Number(v));
  if (Number.isNaN(x)) throw new PedidoInvalido(`${nome} não é um número: ${v}`);
  if (!Number.isFinite(x)) throw new PedidoInvalido(`${nome} tem de ser finito`);
  const [lo, hi] = limites || LIMITES[nome] || [-Infinity, Infinity];
  if (!(lo <= x && x <= hi)) throw new PedidoInvalido(`${nome} fora de ${lo}–${hi}`);
  return x;
}

const vazio = v => v === null || v === undefined;

// q: os parâmetros do pedido (como no endereço da API: tec, sf, h_plat, h_costa, k, pol, antena, d_km, hs, mare, apont)
export function validar(q = {}) {
  const tec = q.tec ?? 'lora';
  if (!(tec in F.TECNOLOGIAS)) throw new PedidoInvalido(`tecnologia desconhecida: ${tec}`);
  const sf = Number(q.sf ?? 12);
  if (!Number.isInteger(sf)) throw new PedidoInvalido(`sf não é inteiro: ${q.sf}`);
  if (!(sf in F.SNR_LORA)) throw new PedidoInvalido('sf fora de 7–12');
  let k;
  if (vazio(q.k) || String(q.k).trim() === '') k = F.K_PADRAO;
  else if (['inf', 'infinito', '∞'].includes(String(q.k).trim().toLowerCase())) k = K_INFINITO;
  else k = numero('k', q.k);
  const pol = String(q.pol ?? 'V').trim().toUpperCase();
  if (pol !== 'V' && pol !== 'H') throw new PedidoInvalido('pol tem de ser V ou H');
  let antena = vazio(q.antena) || String(q.antena).trim() === '' ? 'omni' : String(q.antena).trim().toLowerCase();
  if (antena === 'diretiva') antena = 'yagi';
  if (antena !== 'omni' && antena !== 'yagi') throw new PedidoInvalido('antena tem de ser omni ou yagi');
  return {
    tec, sf, h_plat: numero('h_plat', q.h_plat ?? 100, LIMITES.h_m), h_costa: numero('h_costa', q.h_costa ?? 30, LIMITES.h_m),
    k, pol, antena, d: 1000.0 * numero('d_km', q.d_km ?? D_COSTA_KM),
    hs: vazio(q.hs) ? null : numero('hs', q.hs), mare: vazio(q.mare) ? null : numero('mare', q.mare),
    apont: vazio(q.apont) ? null : numero('apont', q.apont),
  };
}

// as entradas do cenário 1 num estado (o de /api/estado ou o da gravação), ou null
export function momento(estado) {
  try {
    const p = estado.plataforma[TURBINA], am = estado.amarracao[TURBINA];
    const m = { t: estado.t, hs: Number(estado.metoceano.hs), roll: Number(p.roll), pitch: Number(p.pitch),
                yaw: Number(p.yaw), tensoes_kn: [1, 2, 3].map(j => Number(am[String(j)].tensao)) };
    return [m.hs, m.roll, m.pitch, m.yaw, ...m.tensoes_kn].every(Number.isFinite) ? m : null;
  } catch {
    return null;
  }
}

function entradas(q, mom, agora) {
  const t = mom ? mom.t : agora;
  const hs = q.hs !== null ? q.hs : (mom ? mom.hs : 0.0);
  const mare = q.mare !== null ? q.mare : mare_m(t);
  const ap = mom && q.apont === null ? apontamento(mom.roll, mom.pitch, mom.yaw) : null;
  const erro = q.apont !== null ? q.apont : (ap ? ap.erro_graus : 0.0);
  const fonte = { hs: q.hs !== null ? 'pedido' : (mom ? 'dados' : 'sem dados (0)'),
                  mare: q.mare !== null ? 'pedido' : 'fórmula do plano',
                  apontamento: q.apont !== null ? 'pedido' : (mom ? 'dados' : 'sem dados (0)') };
  return { t, hs_m: hs, mare_m: mare, erro_apontamento_graus: erro, apontamento: ap,
           plataforma: mom ? { roll: mom.roll, pitch: mom.pitch, yaw: mom.yaw } : null, fonte };
}

const fmt = x => String(Number(x.toPrecision(6)));      // o «:g» do Python, para os nomes das antenas

export function balanco(q, mom, agora) {
  const e = entradas(q, mom, agora);
  const t = F.TECNOLOGIAS[q.tec];
  const f = t.f_hz, d = q.d;
  const y = q.antena === 'yagi' ? yagi(f) : null;
  const gp = y ? y.g_dbi : t.g_plataforma_dbi;
  const hp = y ? y.hpbw_graus : null;
  const comum = { k: q.k, hs_m: e.hs_m, mare_m: e.mare_m, sf: q.sf, payload: PAYLOAD_BYTES, pol: q.pol };
  const r = F.balanco(q.tec, d, q.h_plat, q.h_costa, { ...comum, g_plat_dbi: gp, hpbw_plat_graus: hp,
                                                       erro_apont_graus: e.erro_apontamento_graus });
  r.perda_max_db = r.p_tx_dbm + gp + t.g_costa_dbi - t.cabos_db - r.perda_apontamento_db - r.sensibilidade_dbm;
  let ganhoUtil = 0.0;
  if (y) {
    const o = F.balanco(q.tec, d, q.h_plat, q.h_costa, comum);
    ganhoUtil = (r.p_tx_dbm + gp) - (o.p_tx_dbm + t.g_plataforma_dbi);
  }
  Object.assign(r, {
    g_plataforma_dbi: gp, g_costa_dbi: t.g_costa_dbi, cabos_db: t.cabos_db,
    k: q.k, pol: q.pol, hpbw_graus: hp, h_costa_m: q.h_costa,
    antena: { tipo: q.antena, nome: y ? `Yagi ${fmt(gp)} dBi` : `omni ${fmt(gp)} dBi`, banda: y ? y.banda : null,
              g_dbi: gp, hpbw_graus: hp, montagem: montagem(q.antena, q.h_plat), ganho_util_db: ganhoUtil,
              eirp_max_dbm: t.eirp_max_dbm ?? null,
              eirp_limitada: 'eirp_max_dbm' in t && r.p_tx_dbm < t.p_tx_dbm - 1e-9 },
    entradas: e,
    geometria: { a_m: q.k * F.R_TERRA, lambda_m: F.comprimento_onda(f),
                 reflexao: F.geometria_reflexao(q.h_plat, r.h_costa_mar_m, d, q.k),
                 bossa_meio_m: F.bossa_terra_m(d / 2, d / 2, q.k),
                 raio_fresnel_meio_m: F.raio_fresnel_m(d / 2, d / 2, f) },
    fora_do_modelo: r.margem_db === null,
    obstruido: r.fresnel.razao < 0.6,
    pacote: { bytes: PAYLOAD_BYTES, tensoes_kn: mom ? mom.tensoes_kn : null,
              intervalo_s: q.tec === 'lora' ? r.intervalo_min_s : INTERVALO_CELULAR_S },
  });
  return r;
}

export function curva(q, mom, agora) {
  const e = entradas(q, mom, agora);
  const f = F.TECNOLOGIAS[q.tec].f_hz;
  const h2 = q.h_costa - e.mare_m;
  const pts = F.curva_perda(q.h_plat, h2, f, q.k, e.hs_m, 500.0, 60000.0, 300, q.pol);
  return { f_hz: f, h_plat_m: q.h_plat, h_costa_mar_m: h2, k: q.k, hs_m: e.hs_m, mare_m: e.mare_m,
           horizonte_m: F.horizonte_radio_m(q.h_plat, h2, q.k),
           d_m: pts.map(p => p[0]), espaco_livre_db: pts.map(p => p[1]), dois_raios_db: pts.map(p => p[2]) };
}

// como um pedido à API: params é o mesmo que iria no endereço; erro de validação → {erro} com estado 400
export function pedido(caminho, params, estado) {
  try {
    const q = validar(params);
    const mom = estado ? momento(estado) : null;
    const agora = Date.now() / 1000;
    return { ok: true, corpo: caminho === 'curva' ? curva(q, mom, agora) : balanco(q, mom, agora) };
  } catch (e) {
    if (e instanceof PedidoInvalido) return { ok: false, corpo: { erro: e.message } };
    throw e;
  }
}
