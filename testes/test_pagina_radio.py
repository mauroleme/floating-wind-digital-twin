"""A página /radio (cenário 2, PLANO_RADIO.md) no Edge headless, servida pela API com a base real.

Corre com o GLB e com as formas simples. Confirma que abre sem erros na consola; que o painel mostra os
números da API; que os controlos mudam o pedido e a cena (Fresnel verde/vermelho, «fora do modelo»); que o
«i» mostra os limites; que um pacote vai dos sensores à costa; e que a cena bate com a geometria da API.
Grava capturas em testes/capturas/fase6_*.png.
"""
from pathlib import Path

import pytest

pytestmark = pytest.mark.integracao
CAPTURAS = Path(__file__).resolve().parent / "capturas"
FAIXA = "Demonstração — dados simulados; modelo de propagação simplificado (ver limites)"


@pytest.fixture(scope="module", params=["glb", "formas"])
def radio(api_real, edge, request):
    # o browser é o da sessão (conftest.edge): o Playwright síncrono não deixa abrir dois
    pg = edge.new_page(viewport={"width": 1500, "height": 900})
    pg.modelo = request.param
    pg.consola = []
    pg.on("console", lambda m: pg.consola.append((m.type, m.text)))
    pg.on("pageerror", lambda e: pg.consola.append(("pageerror", str(e))))
    pg.goto(api_real + "radio/" + ("?modelo=formas" if request.param == "formas" else ""), wait_until="load",
            timeout=60_000)
    pg.wait_for_function("window.__radio && (window.__radio.pronto || window.__radio.erros.length)", timeout=60_000)
    pg.wait_for_function("__radio.quadros > 10 && __radio.balanco && __radio.curva", timeout=60_000)
    yield pg
    pg.close()


def _erros(pg):
    return [f"{t}: {m}" for t, m in pg.consola if t in ("error", "pageerror")]


def _captura(pg, nome):
    if pg.modelo == "glb":
        CAPTURAS.mkdir(exist_ok=True)
        pg.screenshot(path=str(CAPTURAS / f"fase6_{nome}.png"))


def _esperar_balanco(pg, condicao):
    pg.wait_for_function(f"(b => b && ({condicao}))(__radio.balanco)", timeout=15_000)
    return pg.evaluate("__radio.balanco")


def test_abre_sem_erros_com_os_numeros_da_api(radio):
    info = radio.evaluate("""() => ({erros: __radio.erros, origem: __radio.origemModelo,
        faixa: document.getElementById('faixa').innerText, margem: document.getElementById('b-margem').innerText,
        b: __radio.balanco})""")
    assert info["erros"] == [] and _erros(radio) == []
    assert info["origem"].startswith("GLB" if radio.modelo == "glb" else "formas simples")
    assert FAIXA in info["faixa"]
    assert radio.evaluate("[__radio.fonte.modo, __radio.motor]") == ["api", "api"]    # com a API: ao vivo
    b = info["b"]
    assert b["tecnologia"] == "LoRa (EU868)" and b["sf"] == 12 and b["h_plat_m"] == 100
    assert info["margem"] == f"{b['margem_db']:.1f} dB".replace(".", ",")      # o painel mostra o da API
    assert b["entradas"]["fonte"]["hs"] == "dados"                                # Hs do cenário 1
    # o gráfico tem desenho (pixels não transparentes)
    pixeis = radio.evaluate("""() => { const c = document.querySelector('#grafico canvas');
        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0;
        for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++; return n; }""")
    assert pixeis > 2000
    radio.wait_for_timeout(800)
    _captura(radio, "percurso")


def test_controlos_mudam_o_pedido_e_a_cena(radio):
    cor = ("() => ['vista', 'fresnel', 'contorno'].map(n => __radio.cena[n].material.color.getHex())")
    assert radio.evaluate(cor) == [0x3DDC84] * 3                                # nacelle: desimpedido
    radio.select_option("#c-tec", "nbiot")
    b = _esperar_balanco(radio, "b.tecnologia.startsWith('NB-IoT')")
    assert b["mcl_db"] == 164 and "MCL" in radio.inner_text("#b-tabela")
    radio.click("[data-hplat='15']")
    b = _esperar_balanco(radio, "b.h_plat_m === 15")
    assert b["obstruido"] and not b["fora_do_modelo"]
    radio.wait_for_timeout(300)
    assert radio.evaluate(cor) == [0xFF5A4E] * 3                                # convés: Fresnel obstruído
    assert "otimista" in radio.inner_text("#b-aviso")
    radio.wait_for_timeout(600)
    _captura(radio, "conves_obstruido")
    # k = 2/3, gateway a 5 m e mastro a 10 m: o horizonte fica aquém dos 18 km
    radio.click("[data-k='2/3']")
    radio.fill("#c-hplat", "5")
    radio.fill("#c-hcosta", "10")
    b = _esperar_balanco(radio, "b.h_plat_m === 5 && b.h_costa_m === 10 && b.k < 0.7")
    assert b["fora_do_modelo"] and b["margem_db"] is None
    assert "fora do modelo" in radio.inner_text("#b-margem")
    # Yagi: 10 dBi e 50° a 800–870 MHz, no topo da torre (a nacelle roda com o vento); o balanço leva o
    # desapontamento do momento e, nas celulares, o ganho conta por inteiro (+7 dB sobre a omni)
    radio.click("[data-k='4/3']")
    radio.click("[data-hplat='100']")
    radio.fill("#c-hcosta", "30")
    radio.click("[data-antena='yagi']")
    assert radio.is_visible("#o-antena") and "Yagi 10 dBi · HPBW 50°" in radio.inner_text("#o-antena")
    b = _esperar_balanco(radio, "b.hpbw_graus === 50 && b.h_plat_m === 100 && b.h_costa_m === 30 && b.k > 1")
    assert b["perda_apontamento_db"] >= 0 and "erro" in radio.inner_text("#b-tabela")
    assert b["antena"]["montagem"] == "topo da torre" and b["antena"]["ganho_util_db"] == pytest.approx(7)
    assert "Yagi no topo da torre" in radio.inner_text("#b-nota") and "conta por inteiro" in radio.inner_text("#b-nota")
    assert radio.evaluate("__radio.cena.antenaDiretiva.visible && !__radio.cena.antenaOmni.visible")
    radio.select_option("#c-tec", "lte")                       # a Yagi de 1800 MHz: 12 dBi e 35°
    b = _esperar_balanco(radio, "b.tecnologia.startsWith('4G') && b.hpbw_graus === 35")
    assert b["g_plataforma_dbi"] == 12 and "Yagi 12 dBi · HPBW 35°" in radio.inner_text("#o-antena")
    radio.select_option("#c-tec", "lora:12")                   # no LoRa, a EIRP fica nos 16,15 dBm
    b = _esperar_balanco(radio, "b.sf === 12 && b.tecnologia.startsWith('LoRa') && b.hpbw_graus === 50")
    assert b["eirp_dbm"] == pytest.approx(16.15) and b["antena"]["eirp_limitada"]
    assert "16,15 dBm" in radio.inner_text("#b-tabela") and "quase não melhora" in radio.inner_text("#b-nota")
    radio.wait_for_timeout(600)
    _captura(radio, "yagi")
    radio.click("[data-antena='omni']")
    _esperar_balanco(radio, "b.sf === 12 && b.hpbw_graus === null && b.tecnologia.startsWith('LoRa')")
    assert _erros(radio) == []


def test_distancia_desloca_a_costa_e_recalcula(radio):
    """O controlo da distância: «30 km» pede o balanço a 30 km, a costa e o mastro vão para lá, e o painel e
    o gráfico mostram o novo ponto. (O valor a 30 km com as entradas do plano está em test_radio.py.)"""
    assert radio.evaluate("__radio.balanco.d_m") == 18000
    radio.click("[data-d='30']")
    b = _esperar_balanco(radio, "b.d_m === 30000")
    radio.wait_for_timeout(300)
    r = radio.evaluate("""() => { const c = __radio.cena, { A, B } = c.antenas();
        return { d: c.d, costa: c.xCosta, terra: c.terra.position.x, mastro: c.mastro.position.x, dist: B.x - A.x,
                 titulo: document.getElementById('b-titulo').textContent, margem: document.getElementById('b-margem').innerText,
                 deslizador: document.getElementById('c-d').value, saida: document.getElementById('o-d').textContent }; }""")
    assert r["d"] == 30000 and r["terra"] == r["mastro"] == r["costa"]
    assert r["dist"] == pytest.approx(30000, abs=30)                             # o surge mexe uns metros
    assert r["titulo"].endswith("30 km") and r["deslizador"] == "30" and r["saida"] == "30 km"
    assert r["margem"] == f"{b['margem_db']:.1f} dB".replace(".", ",")
    assert 38 < b["margem_db"] < 46 and b["perda_espaco_livre_db"] == pytest.approx(120.8, abs=0.05)
    radio.wait_for_timeout(600)
    _captura(radio, "30km")
    radio.fill("#c-d", "60")                                                    # no fim do controlo
    _esperar_balanco(radio, "b.d_m === 60000")
    radio.click("[data-d='18']")
    _esperar_balanco(radio, "b.d_m === 18000")
    assert _erros(radio) == []


def test_limites_no_i(radio):
    assert not radio.is_visible("#limites")
    radio.click("#b-i")
    texto = radio.inner_text("#limites")
    for frase in ("Só linha de vista", "fora do modelo", "conduta de evaporação", "desvanecimento",
                  "MCL", "164 dB", "155,7 dB", "140,7 dB", "17 dBi", "margem real é menor"):
        assert frase in texto, frase
    _captura(radio, "limites")
    radio.keyboard.press("Escape")
    assert not radio.is_visible("#limites")
    radio.click("#ver-limites")
    assert radio.is_visible("#limites")
    radio.click("#limites .fechar")
    assert not radio.is_visible("#limites")


def test_pacotes_respeitam_o_ciclo_de_trabalho(radio):
    """Tempo real: cada pacote começa um intervalo do ciclo de 1 % depois do anterior (SF7: 4,1 s; SF12:
    115,5 s), e mudar de tecnologia não encurta a espera. Numa página nova, com SF7 antes do 1.º pacote."""
    pg = radio.context.browser.new_page(viewport={"width": 1500, "height": 900})
    pg.consola = []
    pg.on("console", lambda m: pg.consola.append((m.type, m.text)))
    pg.on("pageerror", lambda e: pg.consola.append(("pageerror", str(e))))
    try:
        # a página abre já em SF7 (?tec=lora:7): o 1.º pacote é SF7, sem corrida com a mudança de tecnologia
        url = radio.url + ("&" if "?" in radio.url else "?") + "tec=lora:7"
        pg.goto(url, wait_until="load", timeout=60_000)
        pg.wait_for_function("window.__radio && __radio.pronto", timeout=60_000)
        assert pg.input_value("#c-tec") == "lora:7"
        b7 = _esperar_balanco(pg, "b.sf === 7")
        pg.wait_for_function("__radio.pacotes.lista.length >= 4", timeout=30_000)
        lista = pg.evaluate("__radio.pacotes.lista")
        assert all(p["rotulo"] == "SF7" for p in lista)
        intervalo = b7["intervalo_min_s"]
        assert intervalo == pytest.approx(4.12, abs=0.01)
        for a, b in zip(lista, lista[1:]):
            assert b["desde_s"] == pytest.approx(intervalo, abs=1e-6)                    # o calendário
            assert (b["real_ms"] - a["real_ms"]) / 1000 == pytest.approx(intervalo, abs=0.35)   # o relógio do browser
        pg.wait_for_function("document.querySelectorAll('#registo li').length >= 3", timeout=10_000)
        linhas = pg.eval_on_selector_all("#registo li", "ls => ls.map(l => l.textContent)")
        assert all(" SF7 " in l and "kN" in l for l in linhas)
        assert any("+4,1 s" in l for l in linhas), linhas
        # no ar, o pacote é um trem de onda (senoide com envolvente) ao longo da linha de vista
        pg.wait_for_function("!document.querySelector('.etiqueta.pacote').hidden && __radio.onda.visible", timeout=10_000)
        assert "linhas 1–3" in pg.inner_text(".etiqueta.pacote")
        assert pg.evaluate("__radio.onda.geometry.attributes.position.count") > 500
        pg.wait_for_timeout(500)
        if radio.modelo == "glb":
            pg.screenshot(path=str(CAPTURAS / "fase6_pacote.png"))
        # SF12: o pacote seguinte ainda vem 4,1 s depois do último SF7; o próximo, só 115,5 s depois.
        # (conta-se a partir de o balanço SF12 chegar: um pacote que saia antes disso ainda é SF7, e bem)
        pg.select_option("#c-tec", "lora:12")
        b12 = _esperar_balanco(pg, "b.sf === 12")
        n = len(pg.evaluate("__radio.pacotes.lista"))
        pg.wait_for_function(f"__radio.pacotes.lista.length > {n}", timeout=15_000)
        ultimo = pg.evaluate("__radio.pacotes.lista.at(-1)")
        assert ultimo["rotulo"] == "SF12" and ultimo["desde_s"] == pytest.approx(intervalo, abs=1e-6)
        proximo = pg.evaluate("__radio.pacotes.proximo_ms")
        assert (proximo - ultimo["t_ms"]) / 1000 == pytest.approx(b12["intervalo_min_s"], abs=1e-6)
        assert b12["intervalo_min_s"] == pytest.approx(115.5, abs=0.05)
        assert "1 pacote a cada 115,5 s" in pg.inner_text("#r-proximo")
        enviados = pg.evaluate("__radio.pacotes.enviados")
        pg.wait_for_timeout(8000)
        assert pg.evaluate("__radio.pacotes.enviados") == enviados                     # nada antes dos 115,5 s
        assert "próximo em 1:" in pg.inner_text("#r-proximo")
        assert _erros(pg) == []
    finally:
        pg.close()


def test_cena_bate_com_a_api_e_as_vistas(radio):
    # lido logo a seguir a um quadro (um balanço novo pode chegar entre dois quadros)
    r = radio.evaluate("""() => new Promise(fim => requestAnimationFrame(() => {
        const c = __radio.cena, b = c.b, { A, B } = c.antenas();
        fim({ b, h_costa: B.y - c.yMar(B.x), h_plat: A.y - c.yMar(A.x), dist: B.x - A.x,
              raio: c.fresnel.scale.y, L: A.distanceTo(B),
              reflexao: c.pontoReflexaoMundo ? c.pontoReflexaoMundo.x - A.x : null });
    }))""")
    b = r["b"]
    assert r["h_costa"] == pytest.approx(b["h_costa_mar_m"], abs=0.01)          # a maré baixa a antena da costa
    assert r["h_plat"] == pytest.approx(b["h_plat_m"], abs=4)                   # a plataforma balança com as ondas
    assert r["dist"] == pytest.approx(18000, abs=30)                             # o surge mexe uns metros
    assert r["raio"] == pytest.approx((b["geometria"]["lambda_m"] * r["L"]) ** 0.5 / 2, rel=1e-6)
    assert r["reflexao"] == pytest.approx(b["geometria"]["reflexao"]["d1"], abs=1e-3)
    for nome, exagero in (("plataforma", 1), ("costa", 1), ("percurso", 30)):
        radio.evaluate(f"__radio.vista('{nome}')")
        radio.wait_for_timeout(900)
        assert radio.evaluate("__radio.cena.mundo.scale.y") == exagero
        if nome != "percurso":
            _captura(radio, nome)
    radio.fill("#c-exagero", "50")
    radio.wait_for_timeout(300)
    assert radio.evaluate("__radio.cena.mundo.scale.y") == 50
    assert radio.inner_text("#vistas .exagero output") == "×50"
    radio.wait_for_timeout(600)
    _captura(radio, "percurso_x50")
    radio.fill("#c-exagero", "30")
    assert _erros(radio) == []
