"""Cenário 2 (PLANO_RADIO.md): a ligação rádio plataforma → costa, para a página /radio.

A física é a de `radio/fisica.py`, que não se altera: aqui só se valida o pedido e se juntam as entradas
«do momento» que vêm do cenário 1 (PLANO_RADIO §3):
- Hs (`metoceano/hs`) → rugosidade do mar e crista das ondas na folga de Fresnel;
- pitch, roll e yaw da plataforma da T2 → erro de apontamento da antena diretiva (Yagi);
- maré η = 1,5·cos(2π t / 12,42 h) m, com t o instante da amostra → baixa a antena da costa;
- tensões das 3 amarrações da T2 → conteúdo dos pacotes (12 bytes).
Cada entrada pode ser forçada no pedido (hs=, mare=, apont=): é assim que os testes reproduzem o §6.

A página também funciona sem esta API (GitHub Pages): `web/radio/fisica.js` é a tradução do fisica.py e
`web/radio/js/local.js` a deste ficheiro. Uma mudança aqui tem de ir para lá (os testes comparam os dois).
"""
import math

from radio import fisica as F

TURBINA = "T2"
D_COSTA_KM = 18.0                  # a costa fica a leste (+X), PLANO_RADIO §1
K_INFINITO = 1e9                   # «k = ∞» (Terra plana para o rádio): o test_fisica.py usa 1e9 para o mesmo fim
MARE_AMPLITUDE_M = 1.5
MARE_PERIODO_S = 12.42 * 3600
PAYLOAD_BYTES = 12                 # 3 tensões de 4 bytes
INTERVALO_CELULAR_S = 10.0         # sem limite de ciclo de trabalho: um pacote a cada 10 s (escolha da página)
LIMITES = {"h_m": (1.0, 200.0), "k": (0.5, 100.0), "d_km": (0.5, 100.0),
           "hs": (0.0, 20.0), "mare": (-5.0, 5.0), "apont": (0.0, 90.0)}

# Antena da plataforma: a omni do fisica.py (3 dBi) ou uma Yagi, com o ganho e a abertura da banda.
# A Yagi vai sempre na torre, fixa à plataforma: a nacelle roda com o vento e desapontava-a.
YAGI = (  # (banda, f mínima e máxima em Hz, ganho em dBi, HPBW em graus)
    ("800–870 MHz", 800e6, 870e6, 10.0, 50.0),
    ("1800 MHz", 1710e6, 1880e6, 12.0, 35.0),
)
ANTENAS = ("omni", "yagi")
H_CONVES_MAX = 16.0                # até aqui o gateway fica num mastro no convés; acima, na torre
H_NACELLE_MIN = 95.0               # daqui para cima, o gateway com a omni está na nacelle e a Yagi no topo da torre


def mare_m(t):
    return MARE_AMPLITUDE_M * math.cos(2 * math.pi * t / MARE_PERIODO_S)


def apontamento(roll, pitch, yaw):
    """Erro de apontamento da Yagi (graus), fixa na torre e apontada à costa com a plataforma em repouso:

        erro = √(erro_az² + erro_el²),  erro_az = yaw,  erro_el = pitch·cos Δ + roll·sin Δ

    Δ é o azimute da costa no referencial da plataforma, medido a partir do eixo x da plataforma (o que o
    pitch inclina) no sentido dos ponteiros do relógio. A costa está a leste e o yaw > 0 roda a plataforma
    de leste para norte (convenção do gerador), logo Δ = yaw. Até ~10° de inclinação, a erro_el difere menos
    de 0,2° da inclinação exata da plataforma na direção da costa (teste em test_radio.py); com Δ = −yaw
    chegaria aos 2,7°."""
    delta = math.radians(yaw)
    el = pitch * math.cos(delta) + roll * math.sin(delta)
    return {"erro_graus": math.hypot(yaw, el), "azimute_graus": yaw, "elevacao_graus": el, "delta_graus": yaw}


def erro_apontamento_graus(roll, pitch, yaw):
    return apontamento(roll, pitch, yaw)["erro_graus"]


def yagi(f_hz):
    """A Yagi da banda de f_hz: {banda, g_dbi, hpbw_graus}."""
    for banda, f0, f1, g, hpbw in YAGI:
        if f0 <= f_hz <= f1:
            return {"banda": banda, "g_dbi": g, "hpbw_graus": hpbw}
    raise ValueError(f"não há Yagi para {f_hz / 1e6:g} MHz")


def montagem(antena, h_plat):
    """Onde fica o gateway com esta antena e a esta altura (para o painel; a cena segue a mesma regra)."""
    if h_plat <= H_CONVES_MAX:
        return "convés"
    if h_plat < H_NACELLE_MIN:
        return "torre"
    return "topo da torre" if antena == "yagi" else "nacelle"


def _numero(nome, v, limites=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{nome} não é um número: {v!r}") from None
    if not math.isfinite(x):
        raise ValueError(f"{nome} tem de ser finito")
    lo, hi = limites or LIMITES.get(nome, (-math.inf, math.inf))
    if not lo <= x <= hi:
        raise ValueError(f"{nome} fora de {lo:g}–{hi:g}")
    return x


def validar(tec="lora", sf=12, h_plat=100.0, h_costa=30.0, k=None, pol="V", antena="omni", d_km=D_COSTA_KM,
            hs=None, mare=None, apont=None):
    """O pedido validado (dict), ou ValueError com a razão."""
    if tec not in F.TECNOLOGIAS:
        raise ValueError(f"tecnologia desconhecida: {tec!r} (há {', '.join(F.TECNOLOGIAS)})")
    try:
        sf_i = int(sf)
    except (TypeError, ValueError):
        raise ValueError(f"sf não é inteiro: {sf!r}") from None
    if sf_i not in F.SNR_LORA:
        raise ValueError("sf fora de 7–12")
    if k is None or str(k).strip() == "":
        kk = F.K_PADRAO
    elif str(k).strip().lower() in ("inf", "infinito", "∞"):
        kk = K_INFINITO
    else:
        kk = _numero("k", k)
    p = str(pol).strip().upper()
    if p not in ("V", "H"):
        raise ValueError("pol tem de ser V ou H")
    a = "omni" if antena is None or str(antena).strip() == "" else str(antena).strip().lower()
    if a == "diretiva":
        a = "yagi"
    if a not in ANTENAS:
        raise ValueError("antena tem de ser omni ou yagi")
    return {
        "tec": tec, "sf": sf_i, "h_plat": _numero("h_plat", h_plat, LIMITES["h_m"]),
        "h_costa": _numero("h_costa", h_costa, LIMITES["h_m"]), "k": kk, "pol": p, "antena": a,
        "d": 1000.0 * _numero("d_km", d_km),
        "hs": None if hs is None else _numero("hs", hs), "mare": None if mare is None else _numero("mare", mare),
        "apont": None if apont is None else _numero("apont", apont),
    }


def momento(estado):
    """As entradas do cenário 1 no último segundo (ou None se o estado não as tiver)."""
    try:
        p = estado["plataforma"][TURBINA]
        am = estado["amarracao"][TURBINA]
        return {"t": estado["t"], "hs": float(estado["metoceano"]["hs"]), "roll": float(p["roll"]),
                "pitch": float(p["pitch"]), "yaw": float(p["yaw"]),
                "tensoes_kn": [float(am[str(j)]["tensao"]) for j in (1, 2, 3)]}
    except (KeyError, TypeError, ValueError):
        return None


def _entradas(q, mom, agora):
    t = mom["t"] if mom else agora
    hs = q["hs"] if q["hs"] is not None else (mom["hs"] if mom else 0.0)
    mare = q["mare"] if q["mare"] is not None else mare_m(t)
    ap = apontamento(mom["roll"], mom["pitch"], mom["yaw"]) if mom and q["apont"] is None else None
    if q["apont"] is not None:
        erro = q["apont"]
    elif ap:
        erro = ap["erro_graus"]
    else:
        erro = 0.0
    fonte = {"hs": "pedido" if q["hs"] is not None else ("dados" if mom else "sem dados (0)"),
             "mare": "pedido" if q["mare"] is not None else "fórmula do plano",
             "apontamento": "pedido" if q["apont"] is not None else ("dados" if mom else "sem dados (0)")}
    return {"t": t, "hs_m": hs, "mare_m": mare, "erro_apontamento_graus": erro, "apontamento": ap,
            "plataforma": {c: mom[c] for c in ("roll", "pitch", "yaw")} if mom else None, "fonte": fonte}


def balanco(q, mom, agora):
    """balanco() do fisica.py com as entradas do momento e a antena escolhida, mais o que a página precisa
    para desenhar."""
    e = _entradas(q, mom, agora)
    t = F.TECNOLOGIAS[q["tec"]]
    f = t["f_hz"]
    d = q["d"]
    y = yagi(f) if q["antena"] == "yagi" else None
    gp = y["g_dbi"] if y else t["g_plataforma_dbi"]
    hp = y["hpbw_graus"] if y else None
    comum = dict(k=q["k"], hs_m=e["hs_m"], mare_m=e["mare_m"], sf=q["sf"], payload=PAYLOAD_BYTES, pol=q["pol"])
    r = F.balanco(q["tec"], d, q["h_plat"], q["h_costa"], g_plat_dbi=gp, hpbw_plat_graus=hp,
                  erro_apont_graus=e["erro_apontamento_graus"], **comum)
    # o que a ligação aguenta de perda de percurso (a linha do gráfico): a mesma conta do p_rx do fisica.py
    r["perda_max_db"] = (r["p_tx_dbm"] + gp + t["g_costa_dbi"] - t["cabos_db"]
                         - r["perda_apontamento_db"] - r["sensibilidade_dbm"])
    # o que a Yagi rende sobre a omni na P_rx, antes do desapontamento: no LoRa a EIRP está limitada
    # (16,15 dBm a 868 MHz) e a P_tx baixa o que o ganho sobe; nas celulares o ganho conta por inteiro
    if y:
        o = F.balanco(q["tec"], d, q["h_plat"], q["h_costa"], **comum)
        ganho_util = (r["p_tx_dbm"] + gp) - (o["p_tx_dbm"] + t["g_plataforma_dbi"])
    else:
        ganho_util = 0.0
    r.update({
        "g_plataforma_dbi": gp, "g_costa_dbi": t["g_costa_dbi"], "cabos_db": t["cabos_db"],
        "k": q["k"], "pol": q["pol"], "hpbw_graus": hp, "h_costa_m": q["h_costa"],
        "antena": {"tipo": q["antena"], "nome": f"Yagi {gp:g} dBi" if y else f"omni {gp:g} dBi",
                   "banda": y["banda"] if y else None, "g_dbi": gp, "hpbw_graus": hp,
                   "montagem": montagem(q["antena"], q["h_plat"]), "ganho_util_db": ganho_util,
                   "eirp_max_dbm": t.get("eirp_max_dbm"),
                   "eirp_limitada": "eirp_max_dbm" in t and r["p_tx_dbm"] < t["p_tx_dbm"] - 1e-9},
        "entradas": e,
        "geometria": {"a_m": q["k"] * F.R_TERRA, "lambda_m": F.comprimento_onda(f),
                      "reflexao": F.geometria_reflexao(q["h_plat"], r["h_costa_mar_m"], d, q["k"]),
                      "bossa_meio_m": F.bossa_terra_m(d / 2, d / 2, q["k"]),
                      "raio_fresnel_meio_m": F.raio_fresnel_m(d / 2, d / 2, f)},
        "fora_do_modelo": r["margem_db"] is None,
        "obstruido": r["fresnel"]["razao"] < 0.6,
        "pacote": {"bytes": PAYLOAD_BYTES, "tensoes_kn": mom["tensoes_kn"] if mom else None,
                   "intervalo_s": r["intervalo_min_s"] if q["tec"] == "lora" else INTERVALO_CELULAR_S},
    })
    return r


def curva(q, mom, agora):
    """curva_perda() do fisica.py (d de 0,5 a 60 km), com a mesma maré e o mesmo Hs do balanço."""
    e = _entradas(q, mom, agora)
    f = F.TECNOLOGIAS[q["tec"]]["f_hz"]
    h2 = q["h_costa"] - e["mare_m"]
    pts = F.curva_perda(q["h_plat"], h2, f, k=q["k"], hs_m=e["hs_m"], pol=q["pol"])
    return {"f_hz": f, "h_plat_m": q["h_plat"], "h_costa_mar_m": h2, "k": q["k"], "hs_m": e["hs_m"],
            "mare_m": e["mare_m"], "horizonte_m": F.horizonte_radio_m(q["h_plat"], h2, q["k"]),
            "d_m": [p[0] for p in pts], "espaco_livre_db": [p[1] for p in pts], "dois_raios_db": [p[2] for p in pts]}
