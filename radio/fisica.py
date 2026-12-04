"""Física da ligação rádio plataforma -> costa (cenário 2, página /radio).

Fonte da verdade para os números da página: a API chama estas funções; a página só desenha.
Python 3.10, só biblioteca padrão. Unidades SI (m, Hz) e dB/dBm, salvo indicação.

Modelo (limites em PLANO_RADIO.md §5):
- Terra esférica de raio efetivo k·R (refração atmosférica, k = 4/3 por omissão);
- dois raios: direto + refletido no mar, com coeficiente de Fresnel da água do mar,
  fator de divergência da Terra curva e fator de rugosidade de Miller-Brown (σh = Hs/4);
- só vale com linha de vista e folga de Fresnel; além disso devolve None (zona de difração).
"""
import cmath
import math

C = 299_792_458.0
R_TERRA = 6_371_000.0
K_PADRAO = 4.0 / 3.0
EPS_MAR = 70.0      # permitividade relativa da água do mar em UHF (ITU-R P.527, ordem de grandeza)
SIGMA_MAR = 5.0     # condutividade da água do mar, S/m


def comprimento_onda(f_hz):
    return C / f_hz


def horizonte_radio_m(h1, h2, k=K_PADRAO):
    """Distância máxima com linha de vista entre antenas a h1 e h2 m acima do mar."""
    a = k * R_TERRA
    return math.sqrt(2 * a * h1) + math.sqrt(2 * a * h2)


def bossa_terra_m(d1, d2, k=K_PADRAO):
    """Elevação da superfície do mar acima da corda, a d1 de uma ponta e d2 da outra."""
    return d1 * d2 / (2 * k * R_TERRA)


def raio_fresnel_m(d1, d2, f_hz, n=1):
    lam = comprimento_onda(f_hz)
    return math.sqrt(n * lam * d1 * d2 / (d1 + d2))


def folga_fresnel(h1, h2, d, f_hz, k=K_PADRAO, mar_m=0.0, n_pontos=200):
    """Pior razão folga / raio da 1.ª zona de Fresnel ao longo do percurso (>= 0,6: desimpedido).

    mar_m: altura a somar à superfície do mar (crista das ondas ~ Hs/2, maré).
    """
    pior = None
    for i in range(1, n_pontos):
        x = d * i / n_pontos
        linha = h1 + (h2 - h1) * x / d
        folga = linha - bossa_terra_m(x, d - x, k) - mar_m
        r = raio_fresnel_m(x, d - x, f_hz)
        q = folga / r
        if pior is None or q < pior[0]:
            pior = (q, x, folga, r)
    return {'razao': pior[0], 'x_m': pior[1], 'folga_m': pior[2], 'raio_m': pior[3]}


def perda_espaco_livre_db(d, f_hz):
    return 20 * math.log10(4 * math.pi * d / comprimento_onda(f_hz))


def geometria_reflexao(h1, h2, d, k=K_PADRAO):
    """Ponto de reflexão especular numa Terra esférica de raio k·R (solução clássica da cúbica).

    Devolve None se uma das antenas fica abaixo do plano tangente (sem linha de vista sobre o mar).
    """
    a = k * R_TERRA
    p = 2 / math.sqrt(3) * math.sqrt(a * (h1 + h2) + (d / 2) ** 2)
    arg = max(-1.0, min(1.0, 2 * a * (h1 - h2) * d / p ** 3))
    phi = math.acos(arg)
    d1 = d / 2 + p * math.cos((math.pi + phi) / 3)
    d2 = d - d1
    h1l = h1 - d1 * d1 / (2 * a)
    h2l = h2 - d2 * d2 / (2 * a)
    if h1l <= 0 or h2l <= 0:
        return None
    return {'d1': d1, 'd2': d2, 'h1l': h1l, 'h2l': h2l,
            'psi': math.atan((h1l + h2l) / d),
            'delta': 2 * h1l * h2l / d,
            'divergencia': (1 + 2 * d1 * d2 / (a * (h1l + h2l))) ** -0.5}


def coef_reflexao_mar(psi, f_hz, pol='V', eps_r=EPS_MAR, sigma=SIGMA_MAR):
    """Coeficiente de reflexão de Fresnel na água do mar lisa, ângulo rasante psi (rad)."""
    eps = complex(eps_r, -60 * sigma * comprimento_onda(f_hz))
    s, c2 = math.sin(psi), math.cos(psi) ** 2
    raiz = cmath.sqrt(eps - c2)
    if pol == 'H':
        return (s - raiz) / (s + raiz)
    return (eps * s - raiz) / (eps * s + raiz)


def _i0(x):
    soma, termo, n = 1.0, 1.0, 1
    while True:
        termo *= (x / 2) ** 2 / (n * n)
        soma += termo
        if termo < 1e-14 * soma:
            return soma
        n += 1


def fator_rugosidade(psi, f_hz, hs_m):
    """Miller-Brown: rho = exp(-u)·I0(u), u = 8π²σh²sin²ψ/λ², com σh = Hs/4."""
    u = 8 * math.pi ** 2 * (hs_m / 4) ** 2 * math.sin(psi) ** 2 / comprimento_onda(f_hz) ** 2
    if u > 50:
        return 1 / math.sqrt(2 * math.pi * u)
    return math.exp(-u) * _i0(u)


def perda_dois_raios_db(h1, h2, d, f_hz, k=K_PADRAO, hs_m=0.0, pol='V', gamma=None):
    """Perda de percurso (dB) com raio direto + refletido no mar. None fora da linha de vista.

    gamma: força um coeficiente de reflexão (para testes); por omissão usa o da água do mar.
    """
    g = geometria_reflexao(h1, h2, d, k)
    if g is None:
        return None
    gam = coef_reflexao_mar(g['psi'], f_hz, pol) if gamma is None else gamma
    rho = fator_rugosidade(g['psi'], f_hz, hs_m)
    kw = 2 * math.pi / comprimento_onda(f_hz)
    campo = 1 + g['divergencia'] * rho * gam * cmath.exp(-1j * kw * g['delta'])
    return perda_espaco_livre_db(d, f_hz) - 20 * math.log10(max(abs(campo), 1e-6))


def perda_apontamento_db(erro_graus, hpbw_graus):
    """Perda de ganho por desapontamento de uma antena diretiva (lóbulo principal parabólico)."""
    if not hpbw_graus:
        return 0.0
    return min(12.0 * (erro_graus / hpbw_graus) ** 2, 25.0)


# ---------------------------------------------------------------- tecnologias
SNR_LORA = {7: -7.5, 8: -10.0, 9: -12.5, 10: -15.0, 11: -17.5, 12: -20.0}


def sensibilidade_lora_dbm(sf, bw_hz=125e3, nf_db=6.0):
    return -174 + 10 * math.log10(bw_hz) + nf_db + SNR_LORA[sf]


def tempo_no_ar_lora_s(payload, sf, bw_hz=125e3, cr=1, preambulo=8, crc=True, cabecalho_explicito=True):
    """Semtech AN1200.13. cr=1 -> 4/5. Otimização de baixa taxa ligada quando T_símbolo > 16 ms."""
    t_sym = 2 ** sf / bw_hz
    de = 1 if t_sym > 0.016 else 0
    ih = 0 if cabecalho_explicito else 1
    num = 8 * payload - 4 * sf + 28 + 16 * (1 if crc else 0) - 20 * ih
    n = 8 + max(math.ceil(num / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return (preambulo + 4.25) * t_sym + n * t_sym


def taxa_lora_bps(sf, bw_hz=125e3, cr=1):
    return sf * (4 / (4 + cr)) / (2 ** sf / bw_hz)


# Ligação ascendente (sensor -> costa). Para as celulares usa-se o MCL dos estudos 3GPP:
# a ligação fecha se  perda - G_tx - G_rx + perdas_cabos <= MCL  (MCL entre portas de antena).
TECNOLOGIAS = {
    'lora': {'nome': 'LoRa (EU868)', 'f_hz': 868.1e6, 'p_tx_dbm': 14.0, 'eirp_max_dbm': 16.15,
             'ciclo_trabalho': 0.01, 'g_plataforma_dbi': 3.0, 'g_costa_dbi': 8.0, 'cabos_db': 3.0},
    'nbiot': {'nome': 'NB-IoT (banda 20)', 'f_hz': 847e6, 'p_tx_dbm': 23.0, 'mcl_db': 164.0,
              'taxa_bps': 60e3, 'g_plataforma_dbi': 3.0, 'g_costa_dbi': 17.0, 'cabos_db': 3.0},
    'ltem': {'nome': 'LTE-M (banda 20)', 'f_hz': 847e6, 'p_tx_dbm': 23.0, 'mcl_db': 155.7,
             'taxa_bps': 1e6, 'g_plataforma_dbi': 3.0, 'g_costa_dbi': 17.0, 'cabos_db': 3.0},
    'lte': {'nome': '4G LTE (banda 3)', 'f_hz': 1747.5e6, 'p_tx_dbm': 23.0, 'mcl_db': 140.7,
            'taxa_bps': 50e6, 'g_plataforma_dbi': 3.0, 'g_costa_dbi': 17.0, 'cabos_db': 3.0},
}


def balanco(tec, d, h_plat, h_costa, k=K_PADRAO, hs_m=0.0, mare_m=0.0, sf=12, payload=12,
            g_plat_dbi=None, g_costa_dbi=None, erro_apont_graus=0.0, hpbw_plat_graus=None, pol='V'):
    """Balanço da ligação ascendente plataforma -> costa.

    h_plat: altura da antena acima do mar (a plataforma flutua: não muda com a maré).
    h_costa: altura da antena acima do nível médio; a maré (mare_m) reduz-lhe a altura sobre o mar.
    Devolve None nos campos de perda/margem quando o percurso sai do modelo de dois raios.
    """
    t = TECNOLOGIAS[tec]
    f = t['f_hz']
    gp = t['g_plataforma_dbi'] if g_plat_dbi is None else g_plat_dbi
    gc = t['g_costa_dbi'] if g_costa_dbi is None else g_costa_dbi
    h2 = h_costa - mare_m
    perda = perda_dois_raios_db(h_plat, h2, d, f, k, hs_m, pol)
    l_apont = perda_apontamento_db(erro_apont_graus, hpbw_plat_graus)
    r = {'tecnologia': t['nome'], 'f_hz': f, 'd_m': d, 'h_plat_m': h_plat, 'h_costa_mar_m': h2,
         'horizonte_m': horizonte_radio_m(h_plat, h2, k),
         'fresnel': folga_fresnel(h_plat, h2, d, f, k, mar_m=hs_m / 2),
         'perda_espaco_livre_db': perda_espaco_livre_db(d, f), 'perda_dois_raios_db': perda,
         'perda_apontamento_db': l_apont}
    if tec == 'lora':
        p_tx = min(t['p_tx_dbm'], t['eirp_max_dbm'] - gp + t['cabos_db'] / 2)
        s = sensibilidade_lora_dbm(sf)
        toa = tempo_no_ar_lora_s(payload, sf)
        r.update({'p_tx_dbm': p_tx, 'eirp_dbm': p_tx + gp - t['cabos_db'] / 2, 'sensibilidade_dbm': s,
                  'sf': sf, 'tempo_no_ar_s': toa, 'intervalo_min_s': toa / t['ciclo_trabalho'],
                  'taxa_bps': taxa_lora_bps(sf)})
    else:
        p_tx = t['p_tx_dbm']
        s = p_tx - t['mcl_db']
        r.update({'p_tx_dbm': p_tx, 'eirp_dbm': p_tx + gp - t['cabos_db'] / 2, 'sensibilidade_dbm': s,
                  'mcl_db': t['mcl_db'], 'taxa_bps': t['taxa_bps']})
    if perda is None:
        r.update({'p_rx_dbm': None, 'margem_db': None})
    else:
        p_rx = p_tx + gp + gc - t['cabos_db'] - perda - l_apont
        r.update({'p_rx_dbm': p_rx, 'margem_db': p_rx - s})
    return r


def curva_perda(h_plat, h_costa, f_hz, k=K_PADRAO, hs_m=0.0, d_min=500.0, d_max=60000.0, n=300, pol='V'):
    """Pontos (d, espaço livre, dois raios ou None) para o gráfico da página."""
    out = []
    for i in range(n + 1):
        d = d_min + (d_max - d_min) * i / n
        out.append((d, perda_espaco_livre_db(d, f_hz), perda_dois_raios_db(h_plat, h_costa, d, f_hz, k, hs_m, pol)))
    return out
