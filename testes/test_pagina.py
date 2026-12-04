"""A página 3D no Edge headless (Playwright, WebGL por software), servida pela API com a base real.

Corre duas vezes: com o GLB do PC (`web/modelos/unidade_flutuante.glb`) e com as formas simples
(`?modelo=formas`). Confirma que carrega sem erros na consola; que o modelo tem os nomes, as origens e
as medidas de cad/MODELO_3D.md; que a catenária da página é a do gerador e bate com a tensão do sensor;
que os cartões de clique, as vistas e a vista submersa funcionam; e os modos da nacelle da fase 4
(corte, translúcida, temperatura). Grava capturas em testes/capturas/. Não mede desempenho (com WebGL
por software não teria significado).
"""
import json
from pathlib import Path

import numpy as np
import pytest

from gerador import parametros as P
from gerador.catenaria import Catenaria, grandezas

pytestmark = pytest.mark.integracao
CAPTURAS = Path(__file__).resolve().parent / "capturas"
NOS_MODELO = ["coluna_1_torre", "coluna_2", "coluna_3", "estrutura", "amarracao_1", "amarracao_2", "amarracao_3",
              "turbina", "torre", "nacelle", "casca", "casca_corte", "chumaceira_principal", "trem_potencia",
              "rolamento_principal", "apoio_rolamento", "caixa_multiplicadora", "gerador", "ventilador_gerador",
              "veio_lento", "veio_principal", "flange_veio", "veio_rapido", "disco_travao", "acoplamento",
              "interior", "bastidor", "piso", "conversor", "armario_controlo", "coroa_yaw", "motor_yaw_1",
              "motor_yaw_4", "extintor_1", "grua_servico", "mastro_meteo", "mastro", "luzes_aviacao", "anemometro",
              "cata_vento", "rotor", "cubo", "pa_1", "pa_2", "pa_3", "pa", "pa_ponta", "placa_base", "coluna",
              "fairlead", "sensor_forca", "flange_torre", "plataforma_acesso",
              # parte submersa (3.ª versão do MODELO_3D.md)
              "lastro_1", "lastro_2", "lastro_3", "agua", "ancora_1", "ancora_2", "ancora_3", "ancora", "adcp",
              "armacao", "sensor", "cabo_dinamico", "suporte_cabo", "reforco_curvatura", "flutuadores",
              # mecanismos (fase 5, MODELO_3D.md «Mecanismos»)
              "coroa_pitch", "motor_pitch_1", "motor_pitch_3", "pinhao_pitch_1", "pinhao_pitch_2", "pinhao_pitch_3",
              "pinhao_yaw_1", "pinhao_yaw_4", "coroa_planetaria", "portador_satelites", "satelite_1", "satelite_3",
              "solar"]
# onde cada mecanismo tem de estar (o pai, ou um antepassado, e o que não pode estar acima dele)
HIERARQUIA = {"coroa_yaw": ("torre", "nacelle"), "pinhao_yaw_1": ("nacelle", None), "pinhao_pitch_1": ("rotor", "pa_1"),
              "motor_pitch_2": ("rotor", "pa_2"), "cubo": ("rotor", None), "portador_satelites": ("nacelle", "rotor"),
              "satelite_2": ("portador_satelites", None), "solar": ("nacelle", "portador_satelites"),
              "coroa_planetaria": ("trem_potencia", None)}


@pytest.fixture(scope="module", params=["glb", "formas"])
def pagina(api_real, edge, request):
    # o browser é o da sessão (conftest.edge): o Playwright síncrono não deixa abrir dois
    pg = edge.new_page(viewport={"width": 1500, "height": 900})
    pg.modelo = request.param
    pg.consola = []
    pg.on("console", lambda m: pg.consola.append((m.type, m.text)))
    pg.on("pageerror", lambda e: pg.consola.append(("pageerror", str(e))))
    pg.goto(api_real + ("?modelo=formas" if request.param == "formas" else ""), wait_until="load", timeout=60_000)
    pg.wait_for_function("window.__parque && (window.__parque.pronto || window.__parque.erros.length)", timeout=60_000)
    pg.wait_for_function("__parque.estadoAtual() !== null && __parque.quadros > 10", timeout=60_000)
    yield pg
    pg.close()


def _erros(pg):
    return [f"{t}: {m}" for t, m in pg.consola if t in ("error", "pageerror")]


def _captura(pg, nome, tambem_formas=False, fase=4):
    """As capturas são as do GLB; das formas simples só as que servem para comparar."""
    if pg.modelo == "glb" or tambem_formas:
        CAPTURAS.mkdir(exist_ok=True)
        sufixo = "" if pg.modelo == "glb" else "_formas"
        pg.screenshot(path=str(CAPTURAS / f"fase{fase}_{nome}{sufixo}.png"))


def _titulos(pg):
    return pg.evaluate("[...document.querySelectorAll('.cartao .titulo')].map(e => e.textContent)")


def test_carrega_sem_erros_com_os_dados(pagina):
    info = pagina.evaluate("({erros: __parque.erros, faltam: __parque.faltam, origem: __parque.origemModelo,"
                           " faixa: document.getElementById('faixa-texto').textContent, modo: __parque.fonte.modo,"
                           " estado: document.getElementById('p-estado').textContent})")
    assert info["erros"] == [] and _erros(pagina) == []
    assert info["faltam"] == []
    assert info["origem"].startswith("GLB" if pagina.modelo == "glb" else "formas simples")
    assert info["faixa"] == "Parque eólico flutuante — demonstração com dados simulados"
    assert info["modo"] == "api"                                               # com a API: os dados ao vivo
    assert info["estado"].startswith("dados simulados")
    # desenha com ~2 s de atraso sobre o relógio, entre duas amostras (PLANO §5)
    atrasos = []
    for _ in range(6):
        atrasos.append(pagina.evaluate("Date.now() / 1000 - __parque.dados.tDesenho"))
        pagina.wait_for_timeout(500)
    assert 1.0 < min(atrasos) and max(atrasos) < 4.0, atrasos
    pagina.evaluate("__parque.vista('parque', true)")
    pagina.wait_for_timeout(1500)
    _captura(pagina, "parque")


def test_modelo_tem_os_nomes_e_as_medidas_do_modelo_3d(pagina):
    nomes = set(pagina.evaluate("__parque.nomes()"))
    assert not [n for n in NOS_MODELO if n not in nomes]
    # medidas no referencial da unidade, com a plataforma em repouso e a nacelle a 0, lidas dos vértices
    # (servem para o GLB e para as formas simples)
    r = pagina.evaluate("""() => {
        const u = __parque.unidades[1].raiz, V = u.position.constructor;
        const no = n => { let o = null; u.traverse(x => { if (!o && (x.userData.name || x.name) === n && !x.isMesh) o = x; }); return o; };
        const malhas = (raiz, nome) => { const s = []; raiz.traverse(x => { if (x.isMesh && (!nome || x.userData.name === nome)) s.push(x); }); return s; };
        const vertices = ms => { const out = []; for (const m of ms) { const p = m.geometry.attributes.position;
            for (let i = 0; i < p.count; i++) out.push(new V().fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld)); } return out; };
        const p0 = u.position.clone(), q0 = u.quaternion.clone(), nac = no('nacelle'), qn = nac.quaternion.clone();
        u.position.set(0, 0, 0); u.quaternion.set(0, 0, 0, 1); nac.quaternion.copy(nac.userData.q0); u.updateMatrixWorld(true);
        const mundo = n => no(n).getWorldPosition(new V()).toArray();
        // ponta do sensor de força: centro da face mais afastada do centro da plataforma
        const pontas = [1, 2, 3].map(i => {
            const vs = vertices(malhas(no('amarracao_' + i), 'sensor_forca'));
            const r = vs.map(v => Math.hypot(v.x, v.z)), rmax = Math.max(...r);
            const face = vs.filter((v, k) => r[k] > rmax - 0.03);
            return face.reduce((a, v) => a.add(v), new V()).multiplyScalar(1 / face.length).toArray();
        });
        // casca (as duas metades) no referencial da nacelle
        const n0 = nac.getWorldPosition(new V());
        const vc = vertices([...malhas(nac, 'casca'), ...malhas(nac, 'casca_corte')]).map(v => v.sub(n0));
        const lim = k => [Math.min(...vc.map(v => v.getComponent(k))), Math.max(...vc.map(v => v.getComponent(k)))];
        const out = {turbina: mundo('turbina'), nacelle: mundo('nacelle'), rotor: mundo('rotor'), pontas,
                     casca: [[0, 1, 2].map(k => lim(k)[0]), [0, 1, 2].map(k => lim(k)[1])],
                     anemometro: no('anemometro').position.toArray(), cata_vento: no('cata_vento').position.toArray()};
        u.position.copy(p0); u.quaternion.copy(q0); nac.quaternion.copy(qn); u.updateMatrixWorld(true);
        return out;
    }""")
    assert r["turbina"] == pytest.approx([28.87, 11.8, 0], abs=0.01)
    assert r["nacelle"] == pytest.approx([28.87, 101.52, 0], abs=0.01)
    assert r["rotor"] == pytest.approx([22.54, 104.0, 0], abs=0.01)          # centro do rotor do MODELO_3D.md
    # o sensor de força acaba nos pontos do MODELO_3D.md, que são os fairleads do gerador
    modelo = [(35.77, -14.0, 0.0), (-17.88, -14.0, 30.98), (-17.88, -14.0, -30.98)]
    np.testing.assert_allclose(np.array(r["pontas"]), np.array(modelo), atol=0.02)
    # casca 30 % maior; mastro meteorológico assente no tejadilho (GLB 0b1bf2b)
    np.testing.assert_allclose(np.array(r["casca"]), [[-2.98, -1.30, -3.79], [11.23, 5.01, 3.79]], atol=0.02)
    assert r["anemometro"] == pytest.approx([5.20, 6.71, 0.8], abs=0.01)
    assert r["cata_vento"] == pytest.approx([5.20, 6.71, -0.8], abs=0.01)
    # mecanismos: cada um no seu pai; uma coroa de pitch em cada pá
    h = pagina.evaluate("""nomes => {
        const u = __parque.unidades[1].raiz, nome = o => o.userData.name || o.name, out = {};
        for (const n of nomes) { let o = null; u.traverse(x => { if (!o && nome(x) === n) o = x; });
            const acima = []; for (let p = o && o.parent; p; p = p.parent) acima.push(nome(p)); out[n] = acima; }
        out.coroas_pitch = []; u.traverse(x => { if (nome(x) === 'coroa_pitch') {
            let p = x.parent; while (p && !/^pa_\\d$/.test(nome(p))) p = p.parent; out.coroas_pitch.push(p ? nome(p) : null); } });
        return out; }""", list(HIERARQUIA))
    for n, (pai, proibido) in HIERARQUIA.items():
        assert pai in h[n], (n, h[n])
        assert proibido is None or proibido not in h[n], (n, h[n])
    assert sorted(h["coroas_pitch"]) == ["pa_1", "pa_2", "pa_3"]


def test_pecas_do_fundo_ficam_onde_o_gerador_diz(pagina):
    from api.config import POSICAO_ADCP, ancoras
    r = pagina.evaluate("""() => {
        const out = {ancoras: [], adcp: [], lastro: []};
        for (const u of __parque.unidades) for (const a of u.ancoras)
            out.ancoras.push({p: a.position.toArray(), naCena: a.parent && a.parent.isScene});
        __parque.unidades[0].raiz.parent.traverse(o => { if ((o.userData.name || o.name) === 'adcp') out.adcp.push(o.position.toArray()); });
        const e = __parque.estadoAtual(), u = __parque.unidades[1];
        u.lastros.forEach((l, k) => out.lastro.push([l.scale.y * l.userData.alturaModelo, e.plataforma.T2['lastro_' + (k + 1)]]));
        return out;
    }""")
    esperado = [(x, -P.PROFUNDIDADE, -y) for plat in ancoras() for x, y in plat]
    assert all(a["naCena"] for a in r["ancoras"])                         # não se mexem com a plataforma
    np.testing.assert_allclose([a["p"] for a in r["ancoras"]], esperado, atol=1e-6)
    assert r["adcp"] == [pytest.approx([POSICAO_ADCP[0], -P.PROFUNDIDADE, -POSICAO_ADCP[1]])]   # só um ADCP
    for desenhado, dado in r["lastro"]:
        assert desenhado == pytest.approx(dado, abs=0.05)                    # o nível é o dos dados


def test_catenaria_da_pagina_e_a_do_gerador(pagina):
    casos = [(X, h) for X in (560.0, 610.0, 640.0, 655.0, 665.0) for h in (75.0, 81.0, 87.0)]
    js = pagina.evaluate("""casos => casos.map(([X, h]) => {
        const c = __parque.catenaria, L = %s, w = %s;
        const a = c.aDe(X, h, L);
        return Object.assign({a}, c.grandezas(a, h, L, w));
    })""" % (P.COMPRIMENTO_LINHA, P.PESO_LINHA), casos)
    tab = Catenaria.padrao().resolver([X for X, _ in casos], [h for _, h in casos])
    for k, ((X, h), r) in enumerate(zip(casos, js)):
        exato = grandezas(r["a"], h)                                          # a mesma fórmula, ao bit
        assert r["tensao"] == pytest.approx(float(exato["T"]) / 1e3, rel=1e-9)
        assert r["pousado"] == pytest.approx(float(exato["pousado"]), abs=1e-6)
        assert r["tensao"] == pytest.approx(tab["T"][k] / 1e3, rel=5e-3)     # contra a tabela do gerador


def test_forma_desenhada_bate_com_o_sensor(pagina):
    v = pagina.evaluate("__parque.verificarAmarracoes()")
    assert len(v) == 9
    erro = max(abs(x["pagina"] - x["sensor"]) / x["sensor"] for x in v)
    assert erro < 5e-3, v
    assert max(abs(x["pousado_pagina"] - x["pousado_sensor"]) for x in v) < 2.0
    assert max(abs(x["angulo_pagina"] - x["angulo_sensor"]) for x in v) < 0.3


def test_turbina_segue_os_dados(pagina):
    r = pagina.evaluate("""() => {
        const e = __parque.estadoAtual(), u = __parque.unidades[1];
        const n = u.nos.nacelle, q = n.userData.q0.clone().invert().multiply(n.quaternion);
        const ang = 2 * Math.atan2(q.y, q.w) * 180 / Math.PI;
        return {yaw: e.turbina.T2.yaw, plat: e.plataforma.T2.yaw, ang, x: u.raiz.position.x, surge: e.plataforma.T2.surge};
    }""")
    # nacelle a 0 ⇒ rotor para −X (oeste, 270°): ângulo = 270 − yaw − yaw da plataforma
    esperado = (270 - r["yaw"] - r["plat"]) % 360
    assert (r["ang"] - esperado + 180) % 360 - 180 == pytest.approx(0, abs=0.5)
    assert r["x"] == pytest.approx(r["surge"], abs=1e-6)                 # a T2 está na origem do parque
    # o rotor roda à velocidade dos dados: ângulo integrado = rpm·2π/60·Δt
    ler = "({a: __parque.unidades[1].anguloRotor, rpm: __parque.estadoAtual().turbina.T2.rpm_rotor, t: performance.now()})"
    a = pagina.evaluate(ler)
    pagina.wait_for_timeout(3000)
    b = pagina.evaluate(ler)
    rodou = (b["a"] - a["a"]) % (2 * np.pi)
    esperado = (a["rpm"] + b["rpm"]) / 2 * 2 * np.pi / 60 * (b["t"] - a["t"]) / 1000
    assert rodou == pytest.approx(esperado, rel=0.25, abs=0.02)


def _diferenca_angular(a, b):
    return (a - b + np.pi) % (2 * np.pi) - np.pi


def test_mecanismos_seguem_os_dados(pagina):
    """Cada mecanismo roda em torno do seu eixo local com o ângulo das razões do MODELO_3D.md."""
    r = pagina.evaluate("""() => {
        const u = __parque.unidades[1], n = u.nos, t = __parque.estadoAtual().turbina.T2;
        const ang = (no, eixo) => { const q = no.userData.q0.clone().invert().multiply(no.quaternion);
                                    return 2 * Math.atan2(q[eixo], q.w); };
        return {volta: u.voltaRotor, pitch: t.pitch, yaw: t.yaw, razoes: __parque.razoes, faltam: __parque.faltam,
                rotor: ang(n.rotor, 'x'), portador: ang(n.portador_satelites, 'x'), solar: ang(n.solar, 'x'),
                satelites: [1, 2, 3].map(k => ang(n['satelite_' + k], 'x')),
                pitch_pas: [1, 2, 3].map(k => ang(n['pa_' + k], 'y')),
                pinhoes_pitch: [1, 2, 3].map(k => ang(n['pinhao_pitch_' + k], 'y')),
                pinhoes_yaw: [1, 2, 3, 4].map(k => ang(n['pinhao_yaw_' + k], 'y')),
                ocos: u.ocos.map(m => m.userData.oco)};
    }""")
    assert r["faltam"] == []
    assert r["razoes"] == {"pinhaoPitch": -8, "pinhaoYaw": 10, "satelite": pytest.approx(-96 / 36), "solar": 5}
    rad = np.radians
    esperado = {"rotor": [r["volta"]], "portador": [r["volta"]], "solar": [5 * r["volta"]],
                "satelites": [-96 / 36 * r["volta"]] * 3, "pitch_pas": [rad(r["pitch"])] * 3,
                "pinhoes_pitch": [-8 * rad(r["pitch"])] * 3, "pinhoes_yaw": [10 * rad(r["yaw"])] * 4}
    for chave, valores in esperado.items():
        lidos = r[chave] if isinstance(r[chave], list) else [r[chave]]
        for lido, alvo in zip(lidos, valores):
            assert _diferenca_angular(lido, alvo) == pytest.approx(0, abs=1e-4), (chave, lido, alvo)
    assert set(r["ocos"]) == {"cubo", "caixa_multiplicadora"}


def test_cartoes_de_clique(pagina):
    pagina.evaluate("__parque.vista('submersa', true)")
    pagina.wait_for_timeout(1200)
    assert pagina.evaluate("__parque.submerso")
    _captura(pagina, "submersa")
    for caminho in ("coluna_2", "amarracao_2/sensor_forca"):
        xy = pagina.evaluate(f"__parque.projetar('T2', '{caminho}')")
        pagina.mouse.move(xy["x"], xy["y"])
        pagina.wait_for_timeout(250)
        assert not pagina.evaluate("document.getElementById('dica').hidden")
        pagina.mouse.click(xy["x"], xy["y"])
        pagina.wait_for_timeout(300)
    titulos = _titulos(pagina)
    # o sensor ou o início da linha que sai dele (conforme o ângulo): os mesmos dados da amarração 2
    assert titulos[0] == "Coluna 2" and (titulos[1].startswith("Amarração 2") or titulos[1] == "Sensor de força")
    assert len(titulos) == 2
    texto = pagina.locator(".cartao").nth(1).inner_text()
    assert "Tensão no fairlead" in texto and "kN" in texto
    pagina.locator(".cartao .mais").nth(1).click()
    pagina.wait_for_function("document.querySelectorAll('.cartao canvas').length >= 3", timeout=10_000)
    pagina.wait_for_timeout(1500)
    assert pagina.locator(".cartao .erro").count() == 0                  # os mini-gráficos têm histórico
    _captura(pagina, "cartoes")
    # um terceiro fecha o mais antigo; Esc fecha o último; clicar no vazio fecha todos
    pagina.evaluate("__parque.vista('nacelle', true)")
    pagina.wait_for_timeout(800)
    xy = pagina.evaluate("__parque.projetar('T2', 'casca_corte')")
    pagina.mouse.click(xy["x"], xy["y"])
    pagina.wait_for_timeout(300)
    titulos = _titulos(pagina)
    assert len(titulos) == 2 and titulos[1] == "Nacelle"
    pagina.keyboard.press("Escape")
    assert pagina.locator(".cartao").count() == 1
    pagina.evaluate("__parque.vista('parque', true)")
    pagina.wait_for_timeout(500)
    pagina.mouse.click(750, 110)                                        # céu: nada para clicar
    pagina.wait_for_timeout(300)
    assert pagina.locator(".cartao").count() == 0
    pagina.evaluate("__parque.vista('turbina', true)")
    pagina.wait_for_timeout(1200)
    _captura(pagina, "turbina")
    assert _erros(pagina) == []


# ------------------------------------------------------------------ fase 4: modos da nacelle
LER_CASCAS = """() => __parque.unidades.flatMap(u => u.cascas.map(m => ({
    turbina: u.turbina, nome: m.userData.casca, visivel: m.visible, opacidade: m.material.opacity,
    transparente: m.material.transparent, depthWrite: m.material.depthWrite, ordem: m.renderOrder,
    original: m.userData.aspeto})))"""


LER_OCOS = """() => __parque.unidades.flatMap(u => u.ocos.map(m => ({
    turbina: u.turbina, nome: m.userData.oco, visivel: m.visible, opacidade: m.material.opacity,
    transparente: m.material.transparent, depthWrite: m.material.depthWrite, ordem: m.renderOrder,
    original: m.userData.aspeto})))"""


def _casca_como_no_modelo(cascas):
    for c in cascas:
        a = c["original"]
        assert c["visivel"] and c["ordem"] == 0
        assert (c["opacidade"], c["transparente"], c["depthWrite"]) == (a["opacidade"], a["transparente"], a["depthWrite"])


def _ocos_translucidos(ocos, opacidade):
    """O cubo e a caixa multiplicadora, nas 3 turbinas, translúcidos e desenhados antes da casca."""
    assert {(o["turbina"], o["nome"]) for o in ocos} == {(T, n) for T in P.TURBINAS for n in ("cubo", "caixa_multiplicadora")}
    for o in ocos:
        assert o["visivel"] and o["transparente"] and not o["depthWrite"] and o["ordem"] == 5, o
        assert o["opacidade"] == pytest.approx(opacidade), o


def test_corte_mostra_o_interior(pagina):
    pagina.evaluate("__parque.casca('inteira'); __parque.temperatura(false)")
    _casca_como_no_modelo(pagina.evaluate(LER_CASCAS))
    pagina.locator("[data-vista=nacelle]").click()              # «dentro da nacelle»: abre com o corte
    pagina.wait_for_timeout(1800)
    assert pagina.evaluate("__parque.modos.casca") == "corte"
    cascas = pagina.evaluate(LER_CASCAS)
    assert len(cascas) == 6                                     # 2 metades × 3 turbinas
    assert all(c["visivel"] == (c["nome"] == "casca") for c in cascas)
    _ocos_translucidos(pagina.evaluate(LER_OCOS), 0.30)         # o cubo roda: fica translúcido em vez de cortado
    # o interior passa a ver-se e a clicar-se
    xy = pagina.evaluate("__parque.projetar('T2', 'gerador')")
    pagina.mouse.click(xy["x"], xy["y"])
    pagina.wait_for_timeout(300)
    assert _titulos(pagina) == ["Gerador"]
    assert "Temperatura do gerador" in pagina.locator(".cartao").inner_text()
    _captura(pagina, "corte", tambem_formas=True)
    pagina.keyboard.press("Escape")
    # o clique atravessa a caixa multiplicadora translúcida e chega ao andar planetário
    xy = pagina.evaluate("__parque.projetar('T2', 'satelite_1')")
    pagina.mouse.click(xy["x"], xy["y"])
    pagina.wait_for_timeout(300)
    titulos = _titulos(pagina)
    assert len(titulos) == 1 and titulos[0] != "Caixa multiplicadora", titulos
    assert titulos[0].startswith(("Satélite", "Porta-satélites", "Solar", "Coroa planetária")), titulos
    pagina.keyboard.press("Escape")
    pagina.evaluate("__parque.casca('inteira')")
    _casca_como_no_modelo(pagina.evaluate(LER_CASCAS))
    _casca_como_no_modelo(pagina.evaluate(LER_OCOS))
    assert _erros(pagina) == []


def test_translucida_com_cursor(pagina):
    pagina.evaluate("__parque.vista('nacelle', true)")
    pagina.locator("[data-casca=translucida]").click()
    pagina.wait_for_timeout(600)
    assert pagina.locator("#opacidade").is_visible()
    cascas = pagina.evaluate(LER_CASCAS)
    # as duas metades a ~30 %, depois das opacas e sem escrever no depth buffer (PLANO §2)
    assert all(c["visivel"] and c["transparente"] and not c["depthWrite"] and c["ordem"] == 10 for c in cascas)
    assert all(c["opacidade"] == pytest.approx(0.30) for c in cascas)
    _ocos_translucidos(pagina.evaluate(LER_OCOS), 0.30)
    pagina.locator("#opacidade input").fill("55")
    pagina.wait_for_timeout(300)
    assert all(c["opacidade"] == pytest.approx(0.55) for c in pagina.evaluate(LER_CASCAS))
    _ocos_translucidos(pagina.evaluate(LER_OCOS), 0.55)
    assert pagina.locator("#opacidade output").inner_text() == "55 %"
    pagina.locator("#opacidade input").fill("30")
    pagina.wait_for_timeout(1200)
    _captura(pagina, "translucida")
    pagina.locator("[data-casca=inteira]").click()
    pagina.wait_for_timeout(300)
    assert not pagina.locator("#opacidade").is_visible()
    _casca_como_no_modelo(pagina.evaluate(LER_CASCAS))
    _casca_como_no_modelo(pagina.evaluate(LER_OCOS))


def test_temperatura_pinta_as_pecas(pagina):
    pagina.evaluate("__parque.vista('nacelle', true); __parque.casca('inteira')")
    pagina.mouse.move(5, 300)                                   # sem realce do rato
    pagina.locator("#b-temperatura").click()
    pagina.wait_for_timeout(800)
    assert pagina.evaluate("__parque.modos.casca") == "corte"   # as peças estão lá dentro: abre a casca
    assert pagina.locator("#legenda").is_visible()
    pecas = pagina.evaluate("""() => { const e = __parque.estadoAtual(), u = __parque.unidades[1];
        return u.pecasNacelle.map(m => ({nome: m.userData.name, spec: m.userData.temperatura,
            cor: m.material.color.toArray(), esperada: __parque.modos.corDe(m, e, 'T2').toArray()})); }""")
    por_nome = {p["nome"]: p for p in pecas}
    assert por_nome["gerador"]["spec"] == "turbina/t_gerador"
    assert por_nome["caixa_multiplicadora"]["spec"] == "turbina/t_caixa"
    assert por_nome["conversor"]["spec"] == "turbina/t_conversor"
    assert por_nome["rolamento_principal"]["spec"] == "turbina/t_rolamento"
    assert por_nome["veio_principal"]["spec"] is None                     # sem temperatura: cinzento
    for p in pecas:                                                        # cada peça tem a cor da sua temperatura
        np.testing.assert_allclose(p["cor"], p["esperada"], atol=0.03, err_msg=p["nome"])
    # a dica do rato mostra a temperatura da peça
    xy = pagina.evaluate("__parque.projetar('T2', 'gerador')")
    pagina.mouse.move(xy["x"], xy["y"])
    pagina.wait_for_timeout(400)
    assert "Temperatura do gerador" in pagina.locator("#dica").inner_text()
    _captura(pagina, "temperatura", tambem_formas=True)
    pagina.mouse.move(5, 300)
    pagina.locator("#b-temperatura").click()
    pagina.wait_for_timeout(400)
    assert not pagina.locator("#legenda").is_visible()
    voltou = pagina.evaluate("""() => __parque.unidades.flatMap(u => u.pecasNacelle.map(m =>
        m.material.color.equals(m.userData.aspeto.cor)))""")
    assert all(voltou)                                                     # as cores do modelo voltam
    pagina.evaluate("__parque.casca('inteira')")
    assert _erros(pagina) == []


# ------------------------------------------------------------------ fase 5: mecanismos e cenários
def test_capturas_dos_mecanismos(pagina):
    """Vistas de perto do cubo (pitch) e da caixa (andar planetário), com o corte: para o relatório."""
    pagina.evaluate("__parque.vista('nacelle', true); __parque.casca('corte')")
    pagina.mouse.move(100, 620)                                  # em cima do painel: sem dica nem realce
    for nome, pos, alvo in [("cubo_pitch", (-10.5, 4.5, 7.5), (-6.3, 2.4, 0)),
                            ("planetario", (3.0, 3.2, 5.2), (2.5, 2.2, 0))]:
        pagina.evaluate("""([pos, alvo]) => {
            const P = __parque, nac = P.unidades[1].nos.nacelle, V = P.camera.position.constructor;
            P.camera.position.copy(nac.localToWorld(new V(...pos))); P.controlos.target.copy(nac.localToWorld(new V(...alvo)));
            P.controlos.update(); }""", [list(pos), list(alvo)])
        pagina.wait_for_timeout(700)
        _captura(pagina, nome, tambem_formas=True, fase=5)
    pagina.evaluate("__parque.casca('inteira'); __parque.vista('parque', true)")
    assert _erros(pagina) == []


def test_cenarios_pelos_botoes(pagina, ficheiro_cenario_teste):
    """Os botões pedem o cenário à API. Aqui a API dos testes escreve num ficheiro temporário, que o gerador
    em serviço não lê: o efeito no parque está nos testes de test_cenarios.py."""
    botoes = pagina.evaluate("[...document.querySelectorAll('#cenarios [data-cenario]')].map(b => b.textContent)")
    assert botoes == ["Vento nominal", "Tempestade", "Calmaria", "Manutenção da T2"]
    assert pagina.locator("#c-minutos").input_value() == "10"
    pagina.locator("#c-minutos").select_option("5")
    pagina.locator("[data-cenario=tempestade]").click()
    pagina.wait_for_function("document.getElementById('c-estado').textContent.startsWith('Tempestade')", timeout=5000)
    texto = pagina.locator("#c-estado").inner_text()
    assert "a chegar" in texto and ("faltam 5:00" in texto or "faltam 4:5" in texto), texto
    gravado = json.loads(ficheiro_cenario_teste.read_text(encoding="utf-8"))["cenarios"][-1]
    assert gravado["nome"] == "tempestade" and gravado["fim"] - gravado["inicio"] == pytest.approx(300)
    # o estado que a página pede de segundo a segundo traz o cenário: todas as páginas abertas o veem
    pagina.wait_for_function("(__parque.dados.ultima || {}).cenario && __parque.dados.ultima.cenario.nome === 'tempestade'",
                             timeout=5000)
    assert pagina.locator("[data-cenario=tempestade]").get_attribute("class") == "ativo"
    if pagina.modelo == "glb":
        pagina.locator("#painel").screenshot(path=str(CAPTURAS / "fase5_painel_cenarios.png"))
    pagina.locator("#c-normal").click()
    pagina.wait_for_function("document.getElementById('c-estado').textContent.includes('a voltar ao normal')", timeout=5000)
    assert pagina.locator("[data-cenario=tempestade]").get_attribute("class") in (None, "")
    assert _erros(pagina) == []
