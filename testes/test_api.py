"""A API sem a base: esquema, montagem do estado, validação do histórico, geometria e a camada HTTP
(com uma base falsa)."""
import json
import math
import urllib.error
import urllib.request

import numpy as np
import pytest

from api import esquema as E
from api.base import SemDados, montar_estado, validar_historico
from api.config import ancoras, config, fairleads, modelos
from api.main import criar_app
from gerador import parametros as P
from gerador.catenaria import grandezas, x_de_a
from gerador.parque import Parque
from gerador.plataforma import Plataformas

from conftest import servir


@pytest.fixture(scope="module")
def amostra():
    return Parque(1_764_800_000, semente=3).passo()


def test_esquema_e_o_que_o_gerador_escreve(amostra):
    escrito = {(m, tuple(sorted(t.items())), c) for m, t, campos in amostra for c in campos}
    esperado = {(m, tuple(sorted(t.items())), c) for m, t in E.series() for c in E.CAMPOS[m]}
    assert escrito == esperado
    assert E.N_CAMPOS == 130 == len(escrito)


def _registos(amostra, t):
    return [(t, m, tags, c, v) for m, tags, campos in amostra for c, v in campos.items()]


def test_estado_e_o_ultimo_segundo_completo(amostra):
    regs = _registos(amostra, 100) + _registos(amostra, 101)[:60]          # o 101 ainda vai a meio
    e = montar_estado(regs)
    assert e["t"] == 100 and e["completo"]
    assert set(e["turbina"]) == set(P.TURBINAS)
    assert set(e["amarracao"]["T2"]) == {"1", "2", "3"}
    assert set(e["corrente_perfil"]) == {str(p) for p in P.PROFUNDIDADES_ADCP}
    assert isinstance(e["turbina"]["T1"]["estado"], int)
    n = (len(e["metoceano"]) + len(e["parque"])
         + sum(len(v) for m in ("turbina", "plataforma", "corrente_perfil", "cabo") for v in e[m].values())
         + sum(len(x) for v in e["amarracao"].values() for x in v.values()))
    assert n == 130


def test_estado_incompleto_vem_marcado(amostra):
    e = montar_estado(_registos(amostra, 7)[:50])
    assert e["t"] == 7 and not e["completo"]
    with pytest.raises(SemDados):
        montar_estado([])


@pytest.mark.parametrize("args", [
    ("turbina", "p_kw", 6, 300, {}),                                   # falta a turbina
    ("turbina", "p_kw", 6, 300, {"turbina": "T4"}),
    ("turbina", 'p_kw") |> drop(', 6, 300, {"turbina": "T1"}),         # nada entra no Flux sem estar na lista
    ("turbina\" or true", "p_kw", 6, 300, {"turbina": "T1"}),
    ("metoceano", "vento", 6, 300, {"turbina": "T1"}),                 # etiqueta a mais
    ("amarracao", "tensao", 6, 300, {"turbina": "T1", "linha": "4"}),
    ("parque", "p_total", 0, 300, {}),
    ("parque", "p_total", 6, 5, {}),
])
def test_historico_recusa_o_que_nao_esta_no_esquema(args):
    with pytest.raises(ValueError):
        validar_historico(*args)


def test_historico_aceita_o_que_esta():
    assert validar_historico("amarracao", "tensao", 6, 300, {"turbina": "T2", "linha": "3", "cabo": None})[2] == \
        {"turbina": "T2", "linha": "3"}


def test_ancoras_e_fairleads_sao_os_do_gerador():
    pl = Plataformas(np.random.default_rng(0))
    np.testing.assert_allclose(np.array(ancoras()), pl.ancoras, atol=1e-9)
    np.testing.assert_allclose(np.array(fairleads()), pl.fairleads, atol=1e-9)


def test_config_serve_a_pagina():
    c = json.loads(json.dumps(config(), ensure_ascii=False))
    assert c["simulado"] and "dados simulados" in c["faixa"]
    assert set(c["campos"]) == set(E.MEDIDAS)
    assert c["linha"]["comprimento"] == P.COMPRIMENTO_LINHA and c["profundidade"] == P.PROFUNDIDADE
    # em repouso, a catenária com estes números dá a pré-tensão do gerador
    X = math.dist(c["ancoras"][1][0], c["centros"][1]) - P.RAIO_FAIRLEAD
    h = P.PROFUNDIDADE - P.PROF_FAIRLEAD
    assert X == pytest.approx(float(x_de_a(P.H_PRETENSAO / P.PESO_LINHA, h)))
    assert float(grandezas(P.H_PRETENSAO / P.PESO_LINHA, h)["H"]) == pytest.approx(P.H_PRETENSAO)


def test_modelo_glb_so_quando_existe(tmp_path):
    assert modelos(tmp_path) == {"unidade": None}
    (tmp_path / "unidade_flutuante.glb").write_bytes(b"glTF")
    assert modelos(tmp_path) == {"unidade": "modelos/unidade_flutuante.glb"}


# ------------------------------------------------------------------ HTTP, com uma base falsa
class BaseFalsa:
    def __init__(self, amostra):
        self.amostra = amostra
        self.pedidos = []

    def estado(self):
        return dict(montar_estado(_registos(self.amostra, 1_764_800_000)), idade_s=0.5)

    def historico(self, medida, campo, tags, horas, pontos=300):
        self.pedidos.append((medida, campo, tags, horas, pontos))
        return {"medida": medida, "campo": campo, "tags": tags, "t": [1, 2], "v": [3.0, 4.0]}

    def saude(self):
        return {"ok": True}


@pytest.fixture(scope="module")
def http(amostra, tmp_path_factory):
    base = BaseFalsa(amostra)
    ficheiro = tmp_path_factory.mktemp("api") / "cenario.json"      # nunca o do gerador em serviço
    url, parar = servir(criar_app(base, ficheiro_cenario=ficheiro))
    yield url, base, ficheiro
    parar()


def _pedir(url, metodo="GET", corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    cab = {"Content-Type": "application/json"} if corpo is not None else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=cab, method=metodo),
                                    timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_http_estado_config_e_pagina(http):
    url, _, _ = http
    s, _, corpo = _pedir(url + "api/estado")
    assert s == 200 and json.loads(corpo)["completo"]
    s, _, corpo = _pedir(url + "api/config")
    c = json.loads(corpo)
    assert s == 200 and c["turbinas"] == list(P.TURBINAS)
    assert [d["nome"] for d in c["cenarios"]["disponiveis"]] == ["nominal", "tempestade", "calmaria", "manutencao_T2"]
    s, h, corpo = _pedir(url)
    assert s == 200 and b"importmap" in corpo and h["Cache-Control"] == "no-cache"
    s, h, _ = _pedir(url + "vendor/three/build/three.module.js")
    assert s == 200 and h["Content-Type"].startswith("text/javascript")       # módulos ES recusam text/plain
    assert "Cache-Control" not in h


def test_http_historico_valida_antes_de_consultar(http):
    url, base, _ = http
    s, _, corpo = _pedir(url + "api/historico?medida=turbina&campo=p_kw&turbina=T9")
    assert s == 400 and "turbina" in json.loads(corpo)["erro"]
    assert not base.pedidos
    s, _, corpo = _pedir(url + "api/historico?medida=amarracao&campo=tensao&turbina=T1&linha=2&horas=2")
    assert s == 200 and json.loads(corpo)["v"] == [3.0, 4.0]
    assert base.pedidos == [("amarracao", "tensao", {"turbina": "T1", "linha": "2"}, 2.0, 300)]


def test_http_cenarios(http):
    url, _, ficheiro = http
    # pedidos inválidos: nada se escreve
    for consulta, corpo in [("?nome=furacao", None), ("?nome=tempestade&minutos=0", None),
                            ("?nome=tempestade&minutos=121", None), ("", None), ("", ["tempestade"]),
                            ("", {"nome": "tempestade", "minutos": "muitos"}), ("", {"nome": 3})]:
        s, _, r = _pedir(url + "api/cenario" + consulta, "POST", corpo)
        assert s == 400 and json.loads(r)["erro"], (consulta, corpo)
    assert not ficheiro.exists()
    s, _, r = _pedir(url + "api/cenario")
    assert s == 200 and json.loads(r)["cenario"] is None
    # no endereço e em JSON; o segundo substitui o primeiro, que fica a sair
    s, _, r = _pedir(url + "api/cenario?nome=tempestade&minutos=5", "POST")
    c = json.loads(r)["cenario"]
    assert s == 200 and c["nome"] == "tempestade" and c["fase"] == "a entrar"
    assert c["fim"] - c["inicio"] == pytest.approx(300)
    s, _, r = _pedir(url + "api/cenario", "POST", {"nome": "manutencao_T2"})
    c = json.loads(r)["cenario"]
    assert s == 200 and c["rotulo"] == "Manutenção da T2" and c["restante_s"] == pytest.approx(600, abs=2)
    gravados = json.loads(ficheiro.read_text(encoding="utf-8"))["cenarios"]
    assert [g["nome"] for g in gravados] == ["tempestade", "manutencao_T2"]
    assert gravados[0]["fim"] == pytest.approx(gravados[1]["inicio"])      # o anterior acabou ali
    # o estado leva o cenário (a página mostra-o sem outro pedido)
    s, _, r = _pedir(url + "api/estado")
    assert json.loads(r)["cenario"]["nome"] == "manutencao_T2"
    # «normal» acaba-o: passa a sair (a manutenção não tem rampa, sai já)
    s, _, r = _pedir(url + "api/cenario", "POST", {"nome": "normal"})
    assert s == 200
    s, _, r = _pedir(url + "api/cenario")
    v = json.loads(r)
    assert v["cenario"] is None or v["cenario"]["fase"] == "a sair"
    assert v["minutos"] == [1.0, 120.0] and len(v["disponiveis"]) == 4
