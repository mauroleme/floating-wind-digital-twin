// Física da ligação rádio plataforma → costa: tradução linha a linha de radio/fisica.py, para a página /radio
// funcionar sem servidor (GitHub Pages). A referência continua a ser o fisica.py: este ficheiro não tem
// física própria, e o teste testes/test_fisica_js.py compara os dois (tabela do PLANO_RADIO §6 e 200 casos
// aleatórios, diferença < 0,01 dB). Mesmos nomes, mesmas unidades (SI, dB e dBm), mesmas chaves nos objetos.
//
// Modelo: Terra esférica de raio efetivo k·R; dois raios (direto + refletido no mar, com o coeficiente de
// Fresnel da água do mar, o fator de divergência e o fator de rugosidade de Miller-Brown com σh = Hs/4);
// só vale com linha de vista: fora dela devolve null (zona de difração).

export const C = 299_792_458.0;
export const R_TERRA = 6_371_000.0;
export const K_PADRAO = 4.0 / 3.0;
export const EPS_MAR = 70.0;
export const SIGMA_MAR = 5.0;

// ---------------------------------------------------------------- números complexos (o cmath do Python)
const cx = (re, im = 0) => ({ re, im });
const soma = (a, b) => cx(a.re + b.re, a.im + b.im);
const sub = (a, b) => cx(a.re - b.re, a.im - b.im);
const mul = (a, b) => cx(a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re);
const div = (a, b) => {
  const d = b.re * b.re + b.im * b.im;
  return cx((a.re * b.re + a.im * b.im) / d, (a.im * b.re - a.re * b.im) / d);
};
const abs = a => Math.hypot(a.re, a.im);
function raiz(a) {                         // ramo principal, como cmath.sqrt
  if (a.re === 0 && a.im === 0) return cx(0, a.im);
  const m = Math.sqrt((Math.abs(a.re) + abs(a)) / 2);
  if (a.re >= 0) return cx(m, a.im / (2 * m));
  return cx(Math.abs(a.im) / (2 * m), a.im < 0 || Object.is(a.im, -0) ? -m : m);
}

// ---------------------------------------------------------------- geometria e propagação
export function comprimento_onda(f_hz) {
  return C / f_hz;
}

export function horizonte_radio_m(h1, h2, k = K_PADRAO) {
  const a = k * R_TERRA;
  return Math.sqrt(2 * a * h1) + Math.sqrt(2 * a * h2);
}

export function bossa_terra_m(d1, d2, k = K_PADRAO) {
  return d1 * d2 / (2 * k * R_TERRA);
}

export function raio_fresnel_m(d1, d2, f_hz, n = 1) {
  const lam = comprimento_onda(f_hz);
  return Math.sqrt(n * lam * d1 * d2 / (d1 + d2));
}

export function folga_fresnel(h1, h2, d, f_hz, k = K_PADRAO, mar_m = 0.0, n_pontos = 200) {
  let pior = null;
  for (let i = 1; i < n_pontos; i++) {
    const x = d * i / n_pontos;
    const linha = h1 + (h2 - h1) * x / d;
    const folga = linha - bossa_terra_m(x, d - x, k) - mar_m;
    const r = raio_fresnel_m(x, d - x, f_hz);
    const q = folga / r;
    if (pior === null || q < pior[0]) pior = [q, x, folga, r];
  }
  return { razao: pior[0], x_m: pior[1], folga_m: pior[2], raio_m: pior[3] };
}

export function perda_espaco_livre_db(d, f_hz) {
  return 20 * Math.log10(4 * Math.PI * d / comprimento_onda(f_hz));
}

export function geometria_reflexao(h1, h2, d, k = K_PADRAO) {
  const a = k * R_TERRA;
  const p = 2 / Math.sqrt(3) * Math.sqrt(a * (h1 + h2) + (d / 2) ** 2);
  const arg = Math.max(-1.0, Math.min(1.0, 2 * a * (h1 - h2) * d / p ** 3));
  const phi = Math.acos(arg);
  const d1 = d / 2 + p * Math.cos((Math.PI + phi) / 3);
  const d2 = d - d1;
  const h1l = h1 - d1 * d1 / (2 * a);
  const h2l = h2 - d2 * d2 / (2 * a);
  if (h1l <= 0 || h2l <= 0) return null;
  return { d1, d2, h1l, h2l,
           psi: Math.atan((h1l + h2l) / d),
           delta: 2 * h1l * h2l / d,
           divergencia: (1 + 2 * d1 * d2 / (a * (h1l + h2l))) ** -0.5 };
}

// devolve um complexo {re, im}
export function coef_reflexao_mar(psi, f_hz, pol = 'V', eps_r = EPS_MAR, sigma = SIGMA_MAR) {
  const eps = cx(eps_r, -60 * sigma * comprimento_onda(f_hz));
  const s = Math.sin(psi), c2 = Math.cos(psi) ** 2;
  const r = raiz(sub(eps, cx(c2)));
  if (pol === 'H') return div(sub(cx(s), r), soma(cx(s), r));
  const es = mul(eps, cx(s));
  return div(sub(es, r), soma(es, r));
}

function _i0(x) {
  let soma_ = 1.0, termo = 1.0, n = 1;
  for (;;) {
    termo *= (x / 2) ** 2 / (n * n);
    soma_ += termo;
    if (termo < 1e-14 * soma_) return soma_;
    n += 1;
  }
}

export function fator_rugosidade(psi, f_hz, hs_m) {
  const u = 8 * Math.PI ** 2 * (hs_m / 4) ** 2 * Math.sin(psi) ** 2 / comprimento_onda(f_hz) ** 2;
  if (u > 50) return 1 / Math.sqrt(2 * Math.PI * u);
  return Math.exp(-u) * _i0(u);
}

// gamma: força um coeficiente de reflexão (número real ou {re, im}), como no fisica.py
export function perda_dois_raios_db(h1, h2, d, f_hz, k = K_PADRAO, hs_m = 0.0, pol = 'V', gamma = null) {
  const g = geometria_reflexao(h1, h2, d, k);
  if (g === null) return null;
  const gam = gamma === null ? coef_reflexao_mar(g.psi, f_hz, pol) : (typeof gamma === 'number' ? cx(gamma) : gamma);
  const rho = fator_rugosidade(g.psi, f_hz, hs_m);
  const kw = 2 * Math.PI / comprimento_onda(f_hz);
  const fase = kw * g.delta;
  const campo = soma(cx(1), mul(cx(g.divergencia * rho), mul(gam, cx(Math.cos(fase), -Math.sin(fase)))));
  return perda_espaco_livre_db(d, f_hz) - 20 * Math.log10(Math.max(abs(campo), 1e-6));
}

export function perda_apontamento_db(erro_graus, hpbw_graus) {
  if (!hpbw_graus) return 0.0;
  return Math.min(12.0 * (erro_graus / hpbw_graus) ** 2, 25.0);
}

// ---------------------------------------------------------------- tecnologias
export const SNR_LORA = { 7: -7.5, 8: -10.0, 9: -12.5, 10: -15.0, 11: -17.5, 12: -20.0 };

export function sensibilidade_lora_dbm(sf, bw_hz = 125e3, nf_db = 6.0) {
  return -174 + 10 * Math.log10(bw_hz) + nf_db + SNR_LORA[sf];
}

export function tempo_no_ar_lora_s(payload, sf, bw_hz = 125e3, cr = 1, preambulo = 8, crc = true, cabecalho_explicito = true) {
  const t_sym = 2 ** sf / bw_hz;
  const de = t_sym > 0.016 ? 1 : 0;
  const ih = cabecalho_explicito ? 0 : 1;
  const num = 8 * payload - 4 * sf + 28 + 16 * (crc ? 1 : 0) - 20 * ih;
  const n = 8 + Math.max(Math.ceil(num / (4 * (sf - 2 * de))) * (cr + 4), 0);
  return (preambulo + 4.25) * t_sym + n * t_sym;
}

export function taxa_lora_bps(sf, bw_hz = 125e3, cr = 1) {
  return sf * (4 / (4 + cr)) / (2 ** sf / bw_hz);
}

export const TECNOLOGIAS = {
  lora: { nome: 'LoRa (EU868)', f_hz: 868.1e6, p_tx_dbm: 14.0, eirp_max_dbm: 16.15,
          ciclo_trabalho: 0.01, g_plataforma_dbi: 3.0, g_costa_dbi: 8.0, cabos_db: 3.0 },
  nbiot: { nome: 'NB-IoT (banda 20)', f_hz: 847e6, p_tx_dbm: 23.0, mcl_db: 164.0,
           taxa_bps: 60e3, g_plataforma_dbi: 3.0, g_costa_dbi: 17.0, cabos_db: 3.0 },
  ltem: { nome: 'LTE-M (banda 20)', f_hz: 847e6, p_tx_dbm: 23.0, mcl_db: 155.7,
          taxa_bps: 1e6, g_plataforma_dbi: 3.0, g_costa_dbi: 17.0, cabos_db: 3.0 },
  lte: { nome: '4G LTE (banda 3)', f_hz: 1747.5e6, p_tx_dbm: 23.0, mcl_db: 140.7,
         taxa_bps: 50e6, g_plataforma_dbi: 3.0, g_costa_dbi: 17.0, cabos_db: 3.0 },
};

// os argumentos com nome do Python vão num objeto: balanco('lora', 18e3, 100, 30, { hs_m: 2.5, sf: 12 })
export function balanco(tec, d, h_plat, h_costa, {
  k = K_PADRAO, hs_m = 0.0, mare_m = 0.0, sf = 12, payload = 12, g_plat_dbi = null, g_costa_dbi = null,
  erro_apont_graus = 0.0, hpbw_plat_graus = null, pol = 'V',
} = {}) {
  const t = TECNOLOGIAS[tec];
  const f = t.f_hz;
  const gp = g_plat_dbi === null ? t.g_plataforma_dbi : g_plat_dbi;
  const gc = g_costa_dbi === null ? t.g_costa_dbi : g_costa_dbi;
  const h2 = h_costa - mare_m;
  const perda = perda_dois_raios_db(h_plat, h2, d, f, k, hs_m, pol);
  const l_apont = perda_apontamento_db(erro_apont_graus, hpbw_plat_graus);
  const r = { tecnologia: t.nome, f_hz: f, d_m: d, h_plat_m: h_plat, h_costa_mar_m: h2,
              horizonte_m: horizonte_radio_m(h_plat, h2, k),
              fresnel: folga_fresnel(h_plat, h2, d, f, k, hs_m / 2),
              perda_espaco_livre_db: perda_espaco_livre_db(d, f), perda_dois_raios_db: perda,
              perda_apontamento_db: l_apont };
  let p_tx, s;
  if (tec === 'lora') {
    p_tx = Math.min(t.p_tx_dbm, t.eirp_max_dbm - gp + t.cabos_db / 2);
    s = sensibilidade_lora_dbm(sf);
    const toa = tempo_no_ar_lora_s(payload, sf);
    Object.assign(r, { p_tx_dbm: p_tx, eirp_dbm: p_tx + gp - t.cabos_db / 2, sensibilidade_dbm: s,
                       sf, tempo_no_ar_s: toa, intervalo_min_s: toa / t.ciclo_trabalho, taxa_bps: taxa_lora_bps(sf) });
  } else {
    p_tx = t.p_tx_dbm;
    s = p_tx - t.mcl_db;
    Object.assign(r, { p_tx_dbm: p_tx, eirp_dbm: p_tx + gp - t.cabos_db / 2, sensibilidade_dbm: s,
                       mcl_db: t.mcl_db, taxa_bps: t.taxa_bps });
  }
  if (perda === null) {
    Object.assign(r, { p_rx_dbm: null, margem_db: null });
  } else {
    const p_rx = p_tx + gp + gc - t.cabos_db - perda - l_apont;
    Object.assign(r, { p_rx_dbm: p_rx, margem_db: p_rx - s });
  }
  return r;
}

export function curva_perda(h_plat, h_costa, f_hz, k = K_PADRAO, hs_m = 0.0, d_min = 500.0, d_max = 60000.0, n = 300, pol = 'V') {
  const out = [];
  for (let i = 0; i < n + 1; i++) {
    const d = d_min + (d_max - d_min) * i / n;
    out.push([d, perda_espaco_livre_db(d, f_hz), perda_dois_raios_db(h_plat, h_costa, d, f_hz, k, hs_m, pol)]);
  }
  return out;
}
