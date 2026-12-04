"""Cenários da apresentação (PLANO §3.3, gerador/cenarios.py): o pedido, as rampas e o efeito no parque."""
import json
import math
import pickle
import re

import numpy as np
import pytest

from gerador import cenarios as C
from gerador import parametros as P
from gerador.__main__ import PedidoCenario
from gerador.parque import Parque

T0 = 1764763200.0          # 3/12/2026 12:00 UTC (como em test_parque.py)


def _parque(semente, aquecer=0):
    pq = Parque(T0, semente)
    for _ in range(aquecer):
        pq.passo()
    return pq


def test_peso_sobe_fica_e_desce():
    c = C.Cenario("calmaria", 1000.0, 1600.0)
    assert c.peso(999) == 0 and c.peso(1000) == 0
    assert 0 < c.peso(1030) < 1 and c.peso(1060) == 1 and c.peso(1600) == 1
    assert 0 < c.peso(1660) < 1 and c.peso(1720) == 0 and c.acabou(1720) and not c.acabou(1719)
    # na tempestade o vento entra em 90 s e o mar em 240 s
    t = C.Cenario("tempestade", 0.0, 600.0)
    assert t.peso(90, "v10") == 1 and t.peso(90, "hs_vento") < 0.35 and t.peso(240, "hs_vento") == 1
    assert t.rampas() == (240.0, 180.0) and t.acabou(780) and not t.acabou(779)
    # a manutenção começa e acaba no instante
    m = C.Cenario("manutencao_T2", 0.0, 60.0)
    assert C.resumo([m], 1)["fase"] == "ativo" and C.resumo([m], 60.5) is None


def test_pedido_valida_e_substitui(tmp_path):
    f = tmp_path / "cenario.json"
    for nome, minutos in [("furacao", 5), ("tempestade", 0.5), ("tempestade", 200), ("tempestade", math.nan)]:
        with pytest.raises(ValueError):
            C.pedir(f, nome, minutos, agora=0)
    assert not f.exists()
    C.pedir(f, "tempestade", 10, agora=1000)
    lista = C.pedir(f, "calmaria", 5, agora=1300)
    assert [(c.nome, c.inicio, c.fim) for c in lista] == [("tempestade", 1000, 1300), ("calmaria", 1300, 1600)]
    assert C.ler(f) == lista
    r = C.resumo(lista, 1330)
    assert (r["nome"], r["fase"], r["restante_s"]) == ("calmaria", "a entrar", 270)
    # «normal» acaba o atual, que sai com a rampa; os que já saíram esquecem-se
    lista = C.pedir(f, C.NORMAL, agora=1400)
    assert [(c.nome, c.fim) for c in lista] == [("tempestade", 1300), ("calmaria", 1400)]
    assert C.resumo(lista, 1450)["fase"] == "a sair" and C.resumo(lista, 1520) is None
    assert [c.nome for c in C.pedir(f, "nominal", 1, agora=5000)] == ["nominal"]
    for k in range(6):
        C.pedir(f, "nominal", 1, agora=6000 + k)
    assert len(C.ler(f)) == C.MAXIMO_NO_FICHEIRO
    # um ficheiro estragado não rebenta nada
    f.write_text("{não é json", encoding="utf-8")
    assert C.ler(f) == []
    f.write_text(json.dumps({"cenarios": [{"nome": "inventado", "inicio": 0, "fim": 1}]}), encoding="utf-8")
    assert C.ler(f) == []


def test_gerador_rele_o_pedido_quando_muda(tmp_path):
    f = tmp_path / "cenario.json"
    p = PedidoCenario(f)
    assert p.novo() == [] and p.novo() is None              # sem ficheiro: normal, uma vez
    C.pedir(f, "nominal", 5, agora=100)
    assert [c.nome for c in p.novo()] == ["nominal"] and p.novo() is None


def test_gerador_aplica_o_pedido_do_seu_ficheiro():
    """O gerador (processo à parte, com prefixo e sem escrever na base) lê o pedido e diz o que aplica."""
    import subprocess
    import sys
    from pathlib import Path

    from gerador.escrita import RAIZ
    prefixo = "teste_cen_"
    pedido = RAIZ / "estado" / f"cenario_{prefixo}.json"
    estado = RAIZ / "estado" / f"gerador_{prefixo}.json"
    estado.unlink(missing_ok=True)
    try:
        C.pedir(pedido, "manutencao_T2", 5)
        r = subprocess.run([sys.executable, "-m", "gerador", "--prefixo", prefixo, "--sem-escrita", "--segundos", "2"],
                           cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=180)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "da T2 (ativo" in r.stdout                        # (sem acentos: a consola é cp1252)
        assert re.search(r"estados \[\d, 3, \d\]", r.stdout), r.stdout   # a T2 em manutenção
        c = json.loads(estado.read_text(encoding="utf-8"))["cenario"]
        assert c["nome"] == "manutencao_T2" and c["fase"] == "ativo"
    finally:
        pedido.unlink(missing_ok=True)
        estado.unlink(missing_ok=True)


def test_tempestade_corta_as_turbinas_e_leva_as_amarracoes_perto_do_limite():
    # a semente e o aquecimento da calibração da fase 5 (RELATORIO_FASE_5.md)
    pq = _parque(3, aquecer=1800)
    t0 = pq.t
    pq.cenarios = [C.Cenario("tempestade", t0, t0 + 600)]
    corte, tensoes = None, []
    for k in range(1, 601):
        pq.passo()
        if corte is None and (pq.tur.estado == 2).all():
            corte = k
        if k > 240:
            tensoes.append(pq.plat.tensao.max())
    assert corte is not None and corte < 150                 # paradas por vento forte em menos de 2,5 min
    assert pq.met.hs == pytest.approx(8.0, abs=0.05) and pq.met.v10 == pytest.approx(34.0)
    assert pq.tur.p.sum() < 1e-6 and (pq.tur.pitch == 90).all()
    assert 0.5 * P.T_LIMITE < max(tensoes) < P.T_LIMITE      # perto do limite, sem o passar
    # depois do fim e das rampas: nada forçado, e as turbinas voltam a produzir quando o vento acalma
    for _ in range(180):
        pq.passo()
    assert pq.met.forcamento is None and pq.met.v10 < 20
    for _ in range(900):
        pq.passo()
    assert (pq.tur.estado != 2).all()


def test_calmaria_nominal_e_manutencao():
    pq = _parque(3)
    pq.cenarios = [C.Cenario("calmaria", pq.t, pq.t + 400)]
    for _ in range(400):
        pq.passo()
    assert (pq.tur.estado == 0).all() and pq.tur.p.sum() < 1
    assert pq.met.hs == pytest.approx(math.hypot(0.1, 0.4), abs=0.01)

    pq = _parque(3)
    pq.cenarios = [C.Cenario("nominal", pq.t, pq.t + 300)]
    for _ in range(300):
        pq.passo()
    assert pq.met.v10 == pytest.approx(14.0) and pq.tur.p.sum() > 0.95 * 3 * P.P_NOMINAL

    pq = _parque(4)
    pq.cenarios = [C.Cenario("manutencao_T2", pq.t, pq.t + 120)]
    for _ in range(119):
        pq.passo()
    assert list(pq.tur.estado == 3) == [False, True, False] and pq.tur.rpm[1] < 0.1
    assert pq.amostra()[-1][2]["disponibilidade"] < 100
    pq.passo()
    assert pq.tur.estado[1] != 3                             # no fim: sai da manutenção


def test_estado_gravado_antes_da_fase_5_continua_a_carregar():
    pq = _parque(5)
    pq.passo()
    for obj, nome in [(pq, "cenarios"), (pq.met, "forcamento"), (pq.eventos, "manutencao_forcada"),
                      (pq.met, "hs_mar_vento")]:
        obj.__dict__.pop(nome, None)                         # como num pickle da fase 4
    b = pickle.loads(pickle.dumps(pq))
    assert b.cenarios == () and b.met.forcamento is None and b.eventos.manutencao_forcada is None
    assert b.passo() == pq.passo()
    assert np.isfinite(b.met.hs_mar_vento)
