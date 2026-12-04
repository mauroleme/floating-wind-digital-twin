import math

import numpy as np
import pytest

from gerador import parametros as P
from gerador.plataforma import Plataformas


def _periodo(sinal, dt):
    """Período médio a partir dos cruzamentos ascendentes do zero."""
    s = np.asarray(sinal)
    cruz = np.where((s[:-1] < 0) & (s[1:] >= 0))[0]
    assert len(cruz) >= 3
    return float(np.mean(np.diff(cruz))) * dt


def _correr(pl, mar, segundos, empuxo, registo=None):
    for s in range(segundos):
        pl.passo(float(s), 1.0, mar, empuxo, (0.0, 0.0), 0.0, 0.0)
        if registo is not None:
            registo.append(registo_fn(pl))


def registo_fn(pl):
    return pl.pos[1, 0], pl.heave[1], pl.ang[1, 1]


def test_afastamento_e_periodo_de_surge(mar_calmo):
    pl = Plataformas(np.random.default_rng(0))
    empuxo = np.tile([P.EMPUXO_NOMINAL, 0.0], (3, 1))       # para leste
    _correr(pl, mar_calmo, 2500, empuxo)
    assert pl.pos[1, 0] == pytest.approx(pl.afast_ref, abs=0.3)
    assert 8 < pl.afast_ref < 20                              # semi-submersível a ~100 m de fundo
    x_eq = pl.pos[1, 0]
    pl.pos[:, 0] += 2.0
    reg = []
    _correr(pl, mar_calmo, 600, empuxo, reg)
    assert _periodo([r[0] - x_eq for r in reg], 1.0) == pytest.approx(P.PERIODOS["surge"], rel=0.1)


def test_periodos_de_heave_e_pitch(mar_calmo):
    pl = Plataformas(np.random.default_rng(0))
    pl.heave[:] = 1.0
    pl.ang[:, 1] = math.radians(2.0)
    reg = []
    _correr(pl, mar_calmo, 200, np.zeros((3, 2)), reg)
    assert _periodo([r[1] for r in reg], 1.0) == pytest.approx(P.PERIODOS["heave"], rel=0.05)
    assert _periodo([r[2] for r in reg], 1.0) == pytest.approx(P.PERIODOS["pitch"], rel=0.05)


def test_vento_de_norte_empurra_para_sul_e_carrega_a_linha_3_de_noroeste(mar_calmo):
    pl = Plataformas(np.random.default_rng(0))
    empuxo = np.tile([0.0, -P.EMPUXO_NOMINAL], (3, 1))      # para sul
    _correr(pl, mar_calmo, 30, empuxo)
    assert pl.pos[1, 1] < -1                                  # sway para sul
    assert math.degrees(pl.ang[1, 0]) > 1                     # roll > 0: a torre inclina para sul
    _correr(pl, mar_calmo, 2500, empuxo)                      # assenta (a oscilação também é em x)
    t = pl.tensao[1]
    # equilíbrio: a linha 3 (noroeste) segura o sul; a 1 (leste) equilibra-lhe a parte para oeste; a 2 (sudoeste) folga
    assert t[2] > t[0] > t[1]


def test_fairleads_batem_com_o_modelo_3d():
    """As pontas dos sensores de força de cad/MODELO_3D.md, convertidas para (X, Y, Z) = (x, z, −y)."""
    modelo = np.array([[35.77, -14.0, 0.00], [-17.88, -14.0, 30.98], [-17.88, -14.0, -30.98]])
    f = Plataformas(np.random.default_rng(0)).fairleads
    gltf = np.column_stack([f[:, 0], f[:, 2], -f[:, 1]])
    np.testing.assert_allclose(gltf, modelo, atol=0.01)


def test_lastro_endireita_a_plataforma_sem_criar_agua(mar_calmo):
    pl = Plataformas(np.random.default_rng(0))
    empuxo = np.tile([P.EMPUXO_NOMINAL, 0.0], (3, 1))
    _correr(pl, mar_calmo, 120, empuxo)
    assert math.degrees(pl.incl_media[1, 1]) > 2              # antes do lastro: inclinada para leste
    _correr(pl, mar_calmo, 3600, empuxo)
    assert math.degrees(np.hypot(*pl.incl_media[1])) < P.LASTRO_LIGA
    assert pl.lastro[1, 0] < P.LASTRO_REPOUSO[0]               # tirou água da coluna de leste (a da torre)
    assert pl.lastro[1].sum() == pytest.approx(sum(P.LASTRO_REPOUSO), abs=1e-6)
