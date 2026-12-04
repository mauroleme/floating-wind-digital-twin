"""web/radio/fisica.js (a física da página sem servidor) contra radio/fisica.py, que é a referência.

O fisica.js é a tradução do fisica.py e o local.js a do api/radio.py. Corre-se o JavaScript no Edge (o browser
das páginas), servido pelo `python -m http.server`, e compara-se com o Python:
- a tabela do PLANO_RADIO §6;
- 200 balanços aleatórios (tecnologia, distância, alturas, k, Hs, maré, SF, polarização, ganho e desapontamento):
  todas as grandezas em dB a menos de 0,01 dB, e os «fora do modelo» (None/null) nos mesmos casos;
- curvas de perda inteiras (301 pontos);
- o local.js contra o api/radio.py, objeto a objeto, com as mesmas entradas do momento.
"""
import json
import math
import random

import pytest

from api import radio as R
from radio import fisica as F

TOL_DB = 0.01
CHAVES_DB = ("perda_espaco_livre_db", "perda_dois_raios_db", "perda_apontamento_db", "p_tx_dbm", "eirp_dbm",
             "sensibilidade_dbm", "p_rx_dbm", "margem_db")


@pytest.fixture(scope="module")
def js(servidor_estatico, edge):
    pg = edge.new_page()
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto(servidor_estatico + "web/radio/fisica.js")
    pg.evaluate("""async () => {
        window.F = await import(new URL('/web/radio/fisica.js', location.href).href);
        window.L = await import(new URL('/web/radio/js/local.js', location.href).href);
    }""")
    pg.erros = erros
    yield pg
    assert erros == []
    pg.close()


def _js_balanco(pg, casos):
    return pg.evaluate("casos => casos.map(c => F.balanco(c.tec, c.d, c.h_plat, c.h_costa, c.op))", casos)


def _py_balanco(c):
    return F.balanco(c["tec"], c["d"], c["h_plat"], c["h_costa"], **c["op"])


def _comparar(py, js, onde):
    for k in CHAVES_DB:
        if k not in py:
            continue
        a, b = py[k], js[k]
        assert (a is None) == (b is None), f"{onde}: {k} {a} != {b}"
        if a is not None:
            assert abs(a - b) < TOL_DB, f"{onde}: {k} {a} != {b}"
    assert abs(py["horizonte_m"] - js["horizonte_m"]) < 1e-6 * py["horizonte_m"]
    assert abs(py["fresnel"]["razao"] - js["fresnel"]["razao"]) < 1e-9
    for k in ("tempo_no_ar_s", "intervalo_min_s", "taxa_bps"):
        if k in py:
            assert js[k] == pytest.approx(py[k], rel=1e-12), f"{onde}: {k}"


def test_valores_de_referencia_do_plano(js):
    """PLANO_RADIO §6, calculado pelo fisica.js."""
    v = js.evaluate("""() => ({
        horizonte: F.horizonte_radio_m(100, 30) / 1000, bossa: F.bossa_terra_m(10e3, 10e3),
        fresnel: F.raio_fresnel_m(10e3, 10e3, 868.1e6), espaco_livre: F.perda_espaco_livre_db(18e3, 868.1e6),
        s12: F.sensibilidade_lora_dbm(12), s7: F.sensibilidade_lora_dbm(7),
        toa7: F.tempo_no_ar_lora_s(12, 7) * 1000, toa12: F.tempo_no_ar_lora_s(12, 12) * 1000,
        base: F.balanco('lora', 18e3, 100, 30, { hs_m: 2.5, sf: 12 }),
        sf7: F.balanco('lora', 18e3, 100, 30, { hs_m: 2.5, sf: 7 }),
        conves: F.balanco('lora', 18e3, 15, 30, { hs_m: 2.5, sf: 12 }),
        nbiot: F.balanco('nbiot', 18e3, 100, 30, { hs_m: 2.5 }).margem_db,
        ltem: F.balanco('ltem', 18e3, 100, 30, { hs_m: 2.5 }).margem_db,
        lte: F.balanco('lte', 18e3, 100, 30, { hs_m: 2.5 }).margem_db })""")
    assert v["horizonte"] == pytest.approx(63.8, abs=0.05)
    assert v["bossa"] == pytest.approx(5.9, abs=0.05) and v["fresnel"] == pytest.approx(41.6, abs=0.05)
    assert v["espaco_livre"] == pytest.approx(116.3, abs=0.05)
    assert v["s12"] == pytest.approx(-137.0, abs=0.05) and v["s7"] == pytest.approx(-124.5, abs=0.05)
    assert v["toa7"] == pytest.approx(41.2, abs=0.05) and v["toa12"] == pytest.approx(1155, abs=0.5)
    assert v["sf7"]["intervalo_min_s"] == pytest.approx(4.1, abs=0.05)
    assert v["base"]["intervalo_min_s"] == pytest.approx(115.5, abs=0.05)
    assert v["base"]["margem_db"] == pytest.approx(42.7, abs=0.05) and v["base"]["fresnel"]["razao"] == pytest.approx(1.25, abs=0.005)
    assert v["conves"]["margem_db"] == pytest.approx(37.0, abs=0.05) and v["conves"]["fresnel"]["razao"] == pytest.approx(0.39, abs=0.005)
    assert (v["nbiot"], v["ltem"], v["lte"]) == (pytest.approx(65.7, abs=0.05), pytest.approx(57.4, abs=0.05),
                                                 pytest.approx(39.3, abs=0.05))
    # e os mesmos números que o fisica.py, a menos de 0,01 dB
    for nome, kw in (("base", dict(sf=12)), ("sf7", dict(sf=7)), ("conves", dict(sf=12))):
        h = 15 if nome == "conves" else 100
        _comparar(F.balanco("lora", 18e3, h, 30, hs_m=2.5, **kw), v[nome], nome)
    assert abs(v["espaco_livre"] - F.perda_espaco_livre_db(18e3, 868.1e6)) < 1e-9


def test_200_casos_aleatorios(js):
    rng = random.Random(20261204)
    casos = []
    for _ in range(200):
        tec = rng.choice(list(F.TECNOLOGIAS))
        op = {"k": rng.choice([2 / 3, 4 / 3, 1e9, rng.uniform(0.5, 3.0)]), "hs_m": rng.uniform(0, 8),
              "mare_m": rng.uniform(-2, 2), "sf": rng.randint(7, 12), "pol": rng.choice("VH")}
        if rng.random() < 0.5:
            op.update(g_plat_dbi=rng.choice([10.0, 12.0]), hpbw_plat_graus=rng.choice([35.0, 50.0]),
                      erro_apont_graus=rng.uniform(0, 30))
        casos.append({"tec": tec, "d": rng.uniform(500, 60000), "h_plat": rng.uniform(1, 200),
                      "h_costa": rng.uniform(3, 200), "op": op})
    res = _js_balanco(js, casos)
    fora = 0
    for i, (c, b) in enumerate(zip(casos, res)):
        p = _py_balanco(c)
        fora += p["margem_db"] is None
        _comparar(p, b, f"caso {i}: {json.dumps(c)}")
    assert 10 < fora < 190, "os casos têm de cobrir dentro e fora da linha de vista"


def test_curvas_de_perda(js):
    for h1, h2, f, k, hs, pol in ((100, 30, 868.1e6, 4 / 3, 2.5, "V"), (15, 30, 847e6, 2 / 3, 0.0, "H"),
                                  (60, 80, 1747.5e6, 1e9, 6.0, "V")):
        py = F.curva_perda(h1, h2, f, k, hs, pol=pol)
        jsr = js.evaluate("a => F.curva_perda(...a)", [h1, h2, f, k, hs, 500.0, 60000.0, 300, pol])
        assert len(jsr) == len(py) == 301
        for (d, el, dr), (dj, elj, drj) in zip(py, jsr):
            assert dj == pytest.approx(d) and abs(el - elj) < TOL_DB
            assert (dr is None) == (drj is None) and (dr is None or abs(dr - drj) < TOL_DB)


def _iguais(a, b, caminho=""):
    """O objeto do api/radio.py e o do local.js: as mesmas chaves e os mesmos valores."""
    if isinstance(a, dict):
        assert isinstance(b, dict) and set(a) == set(b), f"{caminho}: chaves {set(a) ^ set(b)}"
        for k in a:
            _iguais(a[k], b[k], f"{caminho}.{k}")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), caminho
        for i, (x, y) in enumerate(zip(a, b)):
            _iguais(x, y, f"{caminho}[{i}]")
    elif isinstance(a, bool) or a is None or isinstance(a, str):
        assert a == b, f"{caminho}: {a!r} != {b!r}"
    else:
        assert b == pytest.approx(a, rel=1e-9, abs=1e-9), f"{caminho}: {a!r} != {b!r}"


def test_local_js_e_api_radio_py_dao_o_mesmo(js):
    rng = random.Random(7)
    agora = 1_796_340_000.0
    casos = []
    for i in range(60):
        q = {"tec": rng.choice(list(F.TECNOLOGIAS)), "sf": rng.randint(7, 12), "h_plat": round(rng.uniform(5, 100), 1),
             "h_costa": round(rng.uniform(10, 100), 1), "k": rng.choice(["", "0.6666666666666666", "inf", "2.5"]),
             "pol": rng.choice("VH"), "antena": rng.choice(["omni", "yagi"]), "d_km": round(rng.uniform(10, 60), 1)}
        if rng.random() < 0.3:
            q.update(hs=round(rng.uniform(0, 6), 2), mare=round(rng.uniform(-1.5, 1.5), 2), apont=round(rng.uniform(0, 20), 1))
        mom = None if i % 7 == 0 else {
            "t": agora - rng.uniform(0, 5e4), "hs": rng.uniform(0, 8), "roll": rng.uniform(-6, 6),
            "pitch": rng.uniform(-6, 6), "yaw": rng.uniform(-4, 4), "tensoes_kn": [rng.uniform(300, 3000) for _ in range(3)]}
        casos.append({"q": q, "mom": mom})
    res = js.evaluate("""([casos, agora]) => casos.map(c => {
        const q = L.validar(c.q);
        return { b: L.balanco(q, c.mom, agora), c: L.curva(q, c.mom, agora) };
    })""", [casos, agora])
    for i, (c, r) in enumerate(zip(casos, res)):
        q = R.validar(**c["q"])
        _iguais(json.loads(json.dumps(R.balanco(q, c["mom"], agora))), r["b"], f"caso {i} balanço")
        _iguais(json.loads(json.dumps(R.curva(q, c["mom"], agora))), r["c"], f"caso {i} curva")
    # pedidos inválidos: o local.js recusa os mesmos que a API
    for q in [dict(tec="wifi"), dict(sf=13), dict(h_plat=0), dict(k=0.1), dict(pol="X"), dict(antena="painel"),
              dict(d_km=1000), dict(hs=-1), dict(apont=100)]:
        with pytest.raises(ValueError):
            R.validar(**q)
        assert js.evaluate("q => L.pedido('balanco', q, null).ok", q) is False, q
    # o apontamento: a mesma fórmula
    assert js.evaluate("() => L.apontamento(1.5, -2, 1)") == pytest.approx(R.apontamento(1.5, -2.0, 1.0))
    assert math.isclose(js.evaluate("() => L.mare_m(1796340000)"), R.mare_m(1796340000), rel_tol=1e-12)
