"""Cenário 2, a ligação rádio (PLANO_RADIO.md): a API devolve os valores de referência do §6.

A física é a de radio/fisica.py (do PC): aqui confirma-se que a API a chama com os argumentos certos,
junta as entradas do momento (Hs, maré, apontamento, tensões) e valida o pedido. Sem serviços: a API
corre numa thread com uma base falsa.
"""
import json
import math
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from api import radio as R
from api.main import criar_app
from conftest import servir
from radio import fisica as F

APP = Path(__file__).resolve().parents[1]
T_AMOSTRA = 1_796_340_000


class BaseFalsa:
    """O último segundo do cenário 1, só com o que o rádio usa."""

    def __init__(self):
        self.estado_ = {"t": T_AMOSTRA, "metoceano": {"hs": 3.2},
                        "plataforma": {"T2": {"roll": 1.5, "pitch": -2.0, "yaw": 1.0}},
                        "amarracao": {"T2": {"1": {"tensao": 1500.0}, "2": {"tensao": 900.0}, "3": {"tensao": 950.0}}}}

    def estado(self):
        return self.estado_


class BaseEmBaixo:
    def estado(self):
        raise ConnectionError("sem base")


@pytest.fixture(scope="module")
def http(tmp_path_factory):
    url, parar = servir(criar_app(BaseFalsa(), ficheiro_cenario=tmp_path_factory.mktemp("r") / "c.json"))
    yield url
    parar()


def _get(url, **q):
    try:
        with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _balanco(url, **q):
    s, r = _get(url + "api/radio/balanco", **q)
    assert s == 200, r
    return r


# §6: Hs 2,5 m, sem maré nem apontamento (as entradas do momento forçadas no pedido), k = 4/3
REFERENCIA = dict(hs=2.5, mare=0, apont=0)


def test_fisica_do_pc_passa():
    """Os testes do PC (radio/test_fisica.py), tal como ele os corre."""
    r = subprocess.run([sys.executable, "-I", "radio/test_fisica.py"], cwd=APP, capture_output=True, timeout=120)
    assert r.returncode == 0, r.stdout.decode(errors="replace")


def test_valores_de_referencia_do_plano(http):
    b = _balanco(http, tec="lora", sf=12, h_plat=100, h_costa=30, **REFERENCIA)
    assert b["horizonte_m"] / 1000 == pytest.approx(63.8, abs=0.05)
    assert b["perda_espaco_livre_db"] == pytest.approx(116.3, abs=0.05)
    assert b["sensibilidade_dbm"] == pytest.approx(-137.0, abs=0.05)
    assert b["tempo_no_ar_s"] * 1000 == pytest.approx(1155, abs=0.5)
    assert b["intervalo_min_s"] == pytest.approx(115.5, abs=0.05)
    assert b["margem_db"] == pytest.approx(42.7, abs=0.05) and b["fresnel"]["razao"] == pytest.approx(1.25, abs=0.005)
    assert not b["obstruido"] and not b["fora_do_modelo"]
    assert b["pacote"] == {"bytes": 12, "tensoes_kn": [1500.0, 900.0, 950.0], "intervalo_s": b["intervalo_min_s"]}
    s7 = _balanco(http, tec="lora", sf=7, h_plat=100, h_costa=30, **REFERENCIA)
    assert s7["sensibilidade_dbm"] == pytest.approx(-124.5, abs=0.05)
    assert s7["tempo_no_ar_s"] * 1000 == pytest.approx(41.2, abs=0.05) and s7["intervalo_min_s"] == pytest.approx(4.1, abs=0.05)
    # convés: margem larga mas Fresnel obstruído (resultado otimista)
    c = _balanco(http, tec="lora", sf=12, h_plat=15, h_costa=30, **REFERENCIA)
    assert c["margem_db"] == pytest.approx(37.0, abs=0.05) and c["fresnel"]["razao"] == pytest.approx(0.39, abs=0.005)
    assert c["obstruido"] and not c["fora_do_modelo"]
    for tec, margem in (("nbiot", 65.7), ("ltem", 57.4), ("lte", 39.3)):
        assert _balanco(http, tec=tec, h_plat=100, h_costa=30, **REFERENCIA)["margem_db"] == pytest.approx(margem, abs=0.05)
    # a meio de 20 km: bossa da Terra e raio de Fresnel (868 MHz)
    g = _balanco(http, tec="lora", d_km=20, **REFERENCIA)["geometria"]
    assert g["bossa_meio_m"] == pytest.approx(5.9, abs=0.05) and g["raio_fresnel_meio_m"] == pytest.approx(41.6, abs=0.05)


def test_distancia_30_km(http):
    """O controlo da distância (10 a 60 km). A 30 km, LoRa SF12 da nacelle: o modelo de dois raios dá 42,4 dB
    de margem, porque aí o raio refletido soma (+4,2 dB sobre o espaço livre); só com o espaço livre seriam
    38,3 dB (os 42,7 dB dos 18 km menos 20·log(30/18) = 4,4 dB)."""
    b = _balanco(http, tec="lora", sf=12, h_plat=100, h_costa=30, d_km=30, **REFERENCIA)
    assert b["d_m"] == 30000 and not b["fora_do_modelo"] and not b["obstruido"]
    assert b["margem_db"] == pytest.approx(42.4, abs=0.05)
    assert b["perda_espaco_livre_db"] == pytest.approx(120.8, abs=0.05)
    so_espaco_livre = b["margem_db"] + b["perda_dois_raios_db"] - b["perda_espaco_livre_db"]
    assert so_espaco_livre == pytest.approx(38.3, abs=0.05)
    d = F.balanco("lora", 30e3, 100, 30, hs_m=2.5, sf=12)
    assert b["margem_db"] == pytest.approx(d["margem_db"])
    # nos extremos do controlo: a 60 km, da nacelle ainda há linha de vista (horizonte 63,8 km); do convés não
    assert not _balanco(http, tec="lora", d_km=60, **REFERENCIA)["fora_do_modelo"]
    assert _balanco(http, tec="lora", h_plat=15, d_km=60, **REFERENCIA)["fora_do_modelo"]


def test_a_api_e_o_fisica_dao_o_mesmo(http):
    """A API só passa argumentos: com tudo forçado, o resultado é o do balanco() do fisica.py, campo a campo
    (a Yagi de 800–870 MHz: 10 dBi e HPBW de 50°)."""
    b = _balanco(http, tec="ltem", h_plat=60, h_costa=40, k="0.6667", pol="H", antena="yagi", d_km=25,
                 hs=4, mare=-1.2, apont=6)
    d = F.balanco("ltem", 25e3, 60, 40, k=0.6667, hs_m=4, mare_m=-1.2, sf=12, payload=12, g_plat_dbi=10,
                  erro_apont_graus=6, hpbw_plat_graus=50, pol="H")
    for chave, valor in d.items():
        assert b[chave] == (pytest.approx(valor) if not isinstance(valor, (dict, str)) else valor), chave
    # o gráfico: a perda máxima admissível é a perda de hoje mais a margem
    assert b["perda_max_db"] == pytest.approx(b["perda_dois_raios_db"] + b["margem_db"])
    assert b["perda_apontamento_db"] == pytest.approx(F.perda_apontamento_db(6, 50))


def test_antena_yagi(http):
    """Yagi de 10 dBi e 50° a 800–870 MHz, de 12 dBi e 35° a 1800 MHz, no topo da torre. No LoRa a EIRP fica
    nos 16,15 dBm (a P_tx baixa para 7,65 dBm) e a Yagi só rende +0,65 dB; nas celulares conta por inteiro."""
    omni = {t: _balanco(http, tec=t, **REFERENCIA) for t in ("lora", "nbiot", "ltem", "lte")}
    yagi = {t: _balanco(http, tec=t, antena="yagi", **REFERENCIA) for t in omni}
    assert omni["lora"]["antena"]["montagem"] == "nacelle" and omni["lora"]["antena"]["nome"] == "omni 3 dBi"
    for t, (g, hpbw) in {"lora": (10, 50), "nbiot": (10, 50), "ltem": (10, 50), "lte": (12, 35)}.items():
        a = yagi[t]["antena"]
        assert (a["g_dbi"], a["hpbw_graus"], yagi[t]["g_plataforma_dbi"], yagi[t]["hpbw_graus"]) == (g, hpbw, g, hpbw)
        assert a["montagem"] == "topo da torre" and a["nome"] == f"Yagi {g} dBi"
    lo = yagi["lora"]
    assert lo["eirp_dbm"] == pytest.approx(16.15) and lo["p_tx_dbm"] == pytest.approx(7.65)
    assert lo["antena"]["eirp_limitada"] and lo["antena"]["ganho_util_db"] == pytest.approx(0.65)
    assert lo["margem_db"] - omni["lora"]["margem_db"] == pytest.approx(0.65)
    assert not omni["lora"]["antena"]["eirp_limitada"] and omni["lora"]["eirp_dbm"] == pytest.approx(15.5)
    for t, ganho in (("nbiot", 7), ("ltem", 7), ("lte", 9)):
        assert not yagi[t]["antena"]["eirp_limitada"] and yagi[t]["antena"]["ganho_util_db"] == pytest.approx(ganho)
        assert yagi[t]["margem_db"] - omni[t]["margem_db"] == pytest.approx(ganho)
    # do convés, a Yagi vai num mastro no convés; a meio da torre, na torre
    assert _balanco(http, tec="lora", antena="yagi", h_plat=15, **REFERENCIA)["antena"]["montagem"] == "convés"
    assert _balanco(http, tec="lora", antena="yagi", h_plat=60, **REFERENCIA)["antena"]["montagem"] == "torre"
    # com o apontamento do momento: a perda é a do desapontamento na abertura da Yagi
    b = _balanco(http, tec="lte", antena="yagi")
    assert b["perda_apontamento_db"] == pytest.approx(F.perda_apontamento_db(b["entradas"]["erro_apontamento_graus"], 35))


def test_entradas_do_momento(http):
    b = _balanco(http, tec="lora", antena="yagi")
    e = b["entradas"]
    assert e["hs_m"] == 3.2 and e["fonte"]["hs"] == "dados"                            # Hs do cenário 1
    assert e["mare_m"] == pytest.approx(1.5 * math.cos(2 * math.pi * T_AMOSTRA / (12.42 * 3600)))
    assert b["h_costa_mar_m"] == pytest.approx(30 - e["mare_m"])                       # a maré baixa a antena da costa
    # erro = √(yaw² + el²), el = pitch·cos Δ + roll·sin Δ, Δ = yaw (a costa a leste); a base falsa tem
    # roll 1,5°, pitch −2° e yaw 1°
    el = -2.0 * math.cos(math.radians(1.0)) + 1.5 * math.sin(math.radians(1.0))
    assert e["erro_apontamento_graus"] == pytest.approx(math.hypot(1.0, el))
    assert e["apontamento"] == pytest.approx({"erro_graus": math.hypot(1.0, el), "azimute_graus": 1.0,
                                              "elevacao_graus": el, "delta_graus": 1.0})
    assert R.erro_apontamento_graus(10, 0, 0) == 0 and R.erro_apontamento_graus(0, -3, 0) == pytest.approx(3)
    assert R.erro_apontamento_graus(0, 0, 4) == pytest.approx(4)
    assert b["perda_apontamento_db"] == pytest.approx(F.perda_apontamento_db(e["erro_apontamento_graus"], 50))
    assert _balanco(http, tec="lora")["perda_apontamento_db"] == 0                     # omni: sem perda


def test_apontamento_bate_com_a_rotacao_da_plataforma():
    """A elevação da fórmula (Δ = yaw) é a inclinação do plano da plataforma na direção da costa, com a rotação
    do gerador (R = Rz(yaw)·Ry(pitch)·Rx(roll)): até 8° de roll e pitch e 10° de yaw, difere menos de 0,2°.
    Com Δ = −yaw (o outro sentido) a diferença chegaria aos 2,7°."""
    import numpy as np
    from gerador.plataforma import rotacao
    rng = np.random.default_rng(3)
    pior = 0.0
    for _ in range(500):
        roll, pitch, yaw = rng.uniform(-8, 8), rng.uniform(-8, 8), rng.uniform(-10, 10)
        m = rotacao(np.radians([roll]), np.radians([pitch]), np.radians([yaw]))[0]
        costa = m.T @ np.array([1.0, 0.0, 0.0])          # a costa (a leste) no referencial da plataforma
        costa[2] = 0.0
        exata = math.degrees(math.asin((m @ (costa / np.linalg.norm(costa)))[2]))
        pior = max(pior, abs(abs(R.apontamento(roll, pitch, yaw)["elevacao_graus"]) - abs(exata)))
    assert pior < 0.2


def test_fora_da_linha_de_vista_e_k_infinito(http):
    f = _balanco(http, tec="lora", h_plat=15, h_costa=30, d_km=60, **REFERENCIA)
    assert f["fora_do_modelo"] and f["margem_db"] is None and f["perda_dois_raios_db"] is None
    assert f["geometria"]["reflexao"] is None
    plana = _balanco(http, tec="lora", k="inf", **REFERENCIA)
    assert plana["k"] == R.K_INFINITO and plana["geometria"]["bossa_meio_m"] < 1e-3


def test_curva(http):
    s, c = _get(http + "api/radio/curva", tec="lora", h_plat=15, h_costa=30, hs=2.5, mare=0)
    assert s == 200 and len(c["d_m"]) == 301
    assert c["d_m"][0] == 500 and c["d_m"][-1] == 60000
    assert c["horizonte_m"] / 1000 == pytest.approx(38.54, abs=0.02)
    assert all(v is None for d, v in zip(c["d_m"], c["dois_raios_db"]) if d > c["horizonte_m"])
    assert all(v is not None for d, v in zip(c["d_m"], c["dois_raios_db"]) if d < 0.95 * c["horizonte_m"])
    esperado = F.curva_perda(15, 30, F.TECNOLOGIAS["lora"]["f_hz"], hs_m=2.5)
    assert c["espaco_livre_db"] == pytest.approx([p[1] for p in esperado])


def test_pedidos_invalidos(http):
    for q in [dict(tec="wifi"), dict(sf=13), dict(sf="doze"), dict(h_plat=0), dict(h_plat="nan"), dict(h_costa=500),
              dict(k=0.1), dict(k="abc"), dict(pol="X"), dict(antena="painel"), dict(d_km=1000), dict(hs=-1),
              dict(apont=100)]:
        s, r = _get(http + "api/radio/balanco", **q)
        assert s == 400 and r["erro"], q
    assert _get(http + "api/radio/curva", tec="wifi")[0] == 400


def test_sem_base_a_fisica_corre_na_mesma(tmp_path):
    url, parar = servir(criar_app(BaseEmBaixo(), ficheiro_cenario=tmp_path / "c.json"))
    try:
        b = _balanco(url, tec="lora")
        assert b["margem_db"] is not None and b["entradas"]["fonte"]["hs"] == "sem dados (0)"
        assert b["pacote"]["tensoes_kn"] is None
    finally:
        parar()
