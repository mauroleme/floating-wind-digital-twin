"""As páginas sem servidor (GitHub Pages): `python -m http.server` na raiz do repositório, sem API.

As duas páginas têm de abrir no Edge sem erros na consola e sem pedir nada a /api/: o parque passa as
gravações de web/dados/ (com o seletor de cenário e «dados gravados» no painel); a página do rádio calcula com o
fisica.js e dá os valores de referência do PLANO_RADIO §6. Confirma também que os caminhos do web/ são relativos
(o Pages serve em /<repositório>/), que os dados gravados cabem em 15 MB e que saem do código atual.
"""
import json
import re
from pathlib import Path

import pytest

from api import config as C

APP = Path(__file__).resolve().parents[1]
DADOS = APP / "web" / "dados"
TITULO = "Parque eólico flutuante — demonstração com dados simulados"


def _abrir(edge, url, var):
    pg = edge.new_page(viewport={"width": 1500, "height": 900})
    pg.consola, pg.pedidos = [], []
    pg.on("console", lambda m: pg.consola.append((m.type, m.text)))
    pg.on("pageerror", lambda e: pg.consola.append(("pageerror", str(e))))
    pg.on("request", lambda r: pg.pedidos.append(r.url))
    pg.goto(url, wait_until="load", timeout=60_000)
    if var:
        pg.wait_for_function(f"window.{var} && (window.{var}.pronto || window.{var}.erros.length)", timeout=60_000)
    return pg


def _erros(pg):
    return [f"{t}: {m}" for t, m in pg.consola if t in ("error", "pageerror")]


def test_raiz_encaminha_para_a_pagina(servidor_estatico, edge):
    assert (APP / ".nojekyll").is_file()
    pg = _abrir(edge, servidor_estatico, None)
    pg.wait_for_url("**/web/", timeout=15_000)
    pg.wait_for_function("window.__parque && window.__parque.pronto", timeout=60_000)
    assert _erros(pg) == []
    pg.close()


def test_parque_sem_api_passa_as_gravacoes(servidor_estatico, edge):
    pg = _abrir(edge, servidor_estatico + "web/", "__parque")
    pg.wait_for_function("__parque.estadoAtual() !== null && __parque.quadros > 10", timeout=60_000)
    info = pg.evaluate("""() => ({ erros: __parque.erros, modo: __parque.fonte.modo, origem: __parque.origemModelo,
        faixa: document.getElementById('faixa-texto').innerText, titulo: document.title,
        botoes: [...document.querySelectorAll('#cenarios [data-cenario]')].map(b => b.innerText),
        linha: document.querySelector('#cenarios .linha').hidden })""")
    assert info["erros"] == [] and _erros(pg) == []
    assert info["modo"] == "gravado" and info["origem"].startswith("GLB")
    assert info["faixa"] == TITULO and info["titulo"] == TITULO
    assert info["botoes"] == ["Normal", "Vento nominal", "Tempestade", "Calmaria"] and info["linha"]
    pg.wait_for_function("document.getElementById('p-estado').innerText.startsWith('dados gravados')", timeout=15_000)
    assert pg.inner_text("#c-estado").startswith("Normal: ")
    # outra gravação: a tempestade (turbinas paradas, mar de ~8 m)
    pg.click("[data-cenario='tempestade']")
    pg.wait_for_function("""(() => { const e = __parque.dados.ultima;
        return e && e.gravado.nome === 'tempestade' && e.metoceano.hs > 6 && e.parque.p_total < 100; })()""",
                         timeout=15_000)
    assert pg.inner_text("#c-estado").startswith("Tempestade: ")
    # o histórico dos cartões sai da gravação (até 20 min, a acabar agora)
    h = pg.evaluate("""() => __parque.fonte.historico({ medida: 'amarracao', campo: 'tensao', turbina: 'T2', linha: '1',
                                                        horas: 6, pontos: 240 })""")
    assert len(h["t"]) == 240 and h["janela_s"] == 5 and h["t"] == sorted(h["t"]) and all(v > 0 for v in h["v"])
    assert h["rotulo_curto"] == "−20 min"
    # a vista da turbina segue a plataforma com os dados gravados
    pg.evaluate("__parque.vista('turbina')")
    pg.wait_for_timeout(1800)
    assert not [u for u in pg.pedidos if "/api/" in u], "sem API não se pede nada a /api/"
    assert _erros(pg) == []
    pg.close()


def test_radio_sem_api_da_os_valores_de_referencia(servidor_estatico, edge):
    pg = _abrir(edge, servidor_estatico + "web/radio/?hs=2.5&mare=0&apont=0", "__radio")
    pg.wait_for_function("__radio.quadros > 10 && __radio.balanco && __radio.curva", timeout=60_000)
    info = pg.evaluate("""() => ({ erros: __radio.erros, motor: __radio.motor, gravado: __radio.gravado,
        margem: document.getElementById('b-margem').innerText, entradas: document.getElementById('b-entradas').innerText,
        b: __radio.balanco })""")
    assert info["erros"] == [] and _erros(pg) == []
    assert info["motor"] == "local" and info["gravado"] == "Normal"
    assert info["margem"] == "42,7 dB" and "dados gravados (Normal)" in info["entradas"]
    b = info["b"]
    assert b["pacote"]["tensoes_kn"] and all(t > 0 for t in b["pacote"]["tensoes_kn"])     # da gravação
    assert b["horizonte_m"] / 1000 == pytest.approx(63.8, abs=0.05) and b["fresnel"]["razao"] == pytest.approx(1.25, abs=0.005)
    assert b["perda_espaco_livre_db"] == pytest.approx(116.3, abs=0.05)
    assert b["sensibilidade_dbm"] == pytest.approx(-137.0, abs=0.05) and b["intervalo_min_s"] == pytest.approx(115.5, abs=0.05)
    # os outros casos do §6, pelo mesmo caminho dos pedidos da página
    calc = lambda **q: pg.evaluate("q => __radio.calcular(q).then(r => r.b)", q)   # noqa: E731
    s7 = calc(sf=7)
    assert s7["sensibilidade_dbm"] == pytest.approx(-124.5, abs=0.05)
    assert s7["tempo_no_ar_s"] * 1000 == pytest.approx(41.2, abs=0.05) and s7["intervalo_min_s"] == pytest.approx(4.1, abs=0.05)
    c = calc(h_plat=15)
    assert c["margem_db"] == pytest.approx(37.0, abs=0.05) and c["fresnel"]["razao"] == pytest.approx(0.39, abs=0.005)
    assert c["obstruido"]
    for tec, margem in (("nbiot", 65.7), ("ltem", 57.4), ("lte", 39.3)):
        assert calc(tec=tec)["margem_db"] == pytest.approx(margem, abs=0.05)
    g = calc(d_km=20)["geometria"]
    assert g["bossa_meio_m"] == pytest.approx(5.9, abs=0.05) and g["raio_fresnel_meio_m"] == pytest.approx(41.6, abs=0.05)
    assert calc(d_km=30)["margem_db"] == pytest.approx(42.4, abs=0.05)
    # a Yagi: no LoRa a EIRP fica nos 16,15 dBm; a página diz que é a Yagi no topo da torre
    pg.click("[data-antena='yagi']")
    pg.wait_for_function("__radio.balanco.antena.tipo === 'yagi'", timeout=15_000)
    y = pg.evaluate("__radio.balanco")
    assert y["eirp_dbm"] == pytest.approx(16.15) and y["antena"]["ganho_util_db"] == pytest.approx(0.65)
    tabela, nota = pg.inner_text("#b-tabela"), pg.inner_text("#b-nota")
    assert "Yagi 10 dBi · 50°" in tabela and "16,15 dBm" in tabela
    assert "Yagi no topo da torre" in nota and "limitada a 16,15 dBm" in nota and "quase não melhora" in nota
    assert pg.evaluate("__radio.cena.antenaDiretiva.visible && !__radio.cena.antenaOmni.visible")
    assert not [u for u in pg.pedidos if "/api/" in u], "sem API não se pede nada a /api/"
    assert _erros(pg) == []
    pg.close()


def test_com_api_mas_sem_dados_ao_vivo_passa_as_gravacoes(edge, tmp_path):
    """Há API, mas /api/estado não responde (base em baixo): as páginas passam às gravações e dizem-no, e o
    rádio calcula no browser, com as entradas da gravação."""
    from api.main import criar_app
    from conftest import servir

    class BaseEmBaixo:
        def estado(self):
            raise ConnectionError("sem base")

    url, parar = servir(criar_app(BaseEmBaixo(), ficheiro_cenario=tmp_path / "c.json"))
    try:
        pg = _abrir(edge, url, "__parque")
        pg.wait_for_function("__parque.estadoAtual() !== null", timeout=60_000)
        assert pg.evaluate("[__parque.erros, __parque.fonte.modo, __parque.fonte.api]") == [[], "gravado", True]
        pg.wait_for_function("document.getElementById('p-estado').innerText.startsWith('dados gravados')", timeout=15_000)
        pg.close()
        pg = _abrir(edge, url + "radio/?hs=2.5&mare=0&apont=0", "__radio")
        pg.wait_for_function("__radio.balanco && __radio.quadros > 5", timeout=60_000)
        r = pg.evaluate("[__radio.erros, __radio.fonte.modo, __radio.motor, __radio.balanco.margem_db]")
        assert r[:3] == [[], "gravado", "local"] and r[3] == pytest.approx(42.7, abs=0.05)
        # o único erro na consola é o 503 do /api/estado, que é verdade: o servidor está lá e não tem dados
        assert all("503" in m for t, m in pg.consola if t == "error")
        pg.close()
    finally:
        parar()


def test_caminhos_relativos_no_web():
    """O Pages serve o repositório em /<repositório>/: nada no web/ pode começar por «/»."""
    absoluto = re.compile(r"""(?:href|src)\s*=\s*["']/|fetch\(\s*[`'"]/|import\s[^;]*?from\s+['"]/|url\(\s*['"]?/""")
    achados = []
    for f in (APP / "web").rglob("*"):
        if f.suffix in (".html", ".js", ".css") and "vendor" not in f.parts:
            for i, linha in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if absoluto.search(linha):
                    achados.append(f"{f.relative_to(APP)}:{i}: {linha.strip()}")
    assert achados == []


def test_dados_gravados_cabem_e_vem_do_codigo_atual():
    indice = json.loads((DADOS / "gravados" / "indice.json").read_text(encoding="utf-8"))
    assert [c["nome"] for c in indice["cenarios"]] == ["normal", "nominal", "tempestade", "calmaria"]
    assert all(c["n"] >= 1100 for c in indice["cenarios"])                    # ~20 min de cada
    total = sum(f.stat().st_size for f in DADOS.rglob("*") if f.is_file())
    assert total < 15e6
    # o config.json é o da API de hoje (se o gerador ou a API mudarem: python infra/gravar_dados.py)
    assert json.loads((DADOS / "config.json").read_text(encoding="utf-8")) == json.loads(json.dumps(C.config()))
    # e a gravação sai igual do gerador de hoje (a mais curta de calcular: a calmaria)
    import importlib.util
    spec = importlib.util.spec_from_file_location("gravar_dados", APP / "infra" / "gravar_dados.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    gravado = json.loads((DADOS / "gravados" / "calmaria.json").read_text(encoding="utf-8"))
    assert g.gravar("calmaria", indice["minutos"], indice["semente"]) == gravado
