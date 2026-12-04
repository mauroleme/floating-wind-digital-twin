from types import SimpleNamespace

import numpy as np
import pytest

from gerador import parametros as P
from gerador.turbina import Turbinas, curva_ct, curva_pitch, curva_potencia, rpm_otimo

PN = P.P_NOMINAL


def test_curva_de_potencia_do_plano():
    assert curva_potencia(3.0) == 0                          # nada abaixo do arranque
    assert 150 < curva_potencia(4.0) < 250                   # arranque a 4 m/s
    assert curva_potencia(12.0) > 0.95 * PN                  # nominal a ~12 m/s
    assert curva_potencia(12.5) > 0.98 * PN
    assert curva_potencia(20.0) == pytest.approx(PN, rel=1e-3)
    v = np.linspace(2, 30, 500)
    p = curva_potencia(v)
    assert np.all(np.diff(p) >= 0) and p.max() <= PN


def test_pitch_rotacao_e_empuxo():
    assert curva_pitch(8.0) == 0 and curva_pitch(P.V_NOMINAL) == 0
    assert 8 < curva_pitch(18.0) < 15 and 20 < curva_pitch(25.0) < 26
    assert rpm_otimo(3.0) == P.RPM_MIN and rpm_otimo(20.0) == P.RPM_MAX
    assert curva_ct(8.0) == P.CT_NOMINAL and curva_ct(25.0) < 0.2


class Eventos:
    def __init__(self):
        self.manut = np.zeros(3, bool)

    def manutencao(self, t):
        return self.manut

    def falha(self, t):
        return np.zeros(3, bool)


def _correr(tur, met, ev, segundos, t0=0.0):
    for s in range(segundos):
        tur.passo(t0 + s, 1.0, met, np.zeros(3), ev, np.zeros(3))


def test_estados_arranque_corte_rearme_e_paragem():
    met = SimpleNamespace(v10=8.0, ti=0.05, dir_vento=330.0, dir10=330.0, t_ar=15.0)
    tur = Turbinas(np.random.default_rng(1), met)
    ev = Eventos()
    _correr(tur, met, ev, 600, t0=0)
    assert list(tur.estado) == [1, 1, 1]
    assert np.all(tur.pitch < 1) and np.all((tur.rpm >= P.RPM_MIN) & (tur.rpm <= P.RPM_MAX))
    assert tur.p.mean() == pytest.approx(float(curva_potencia(8.0)), rel=0.2)

    met.v10 = 27.0                                           # tempestade: corte pela média de 10 min
    _correr(tur, met, ev, 900, t0=600)
    assert list(tur.estado) == [2, 2, 2]
    assert np.all(tur.p < 1) and np.all(tur.pitch > 80)

    met.v10 = 15.0                                           # rearme abaixo de 20 m/s
    _correr(tur, met, ev, 1500, t0=1500)
    assert list(tur.estado) == [1, 1, 1]
    assert np.all(tur.p > 0.9 * PN) and np.all(tur.pitch > 3)

    met.v10 = 2.0                                            # calmaria
    _correr(tur, met, ev, 300, t0=3000)
    assert list(tur.estado) == [0, 0, 0] and np.all(tur.p < 1)

    met.v10 = 8.0                                            # o vento volta, mas espera 10 min parada
    _correr(tur, met, ev, 300, t0=3300)
    assert list(tur.estado) == [0, 0, 0]
    _correr(tur, met, ev, 600, t0=3600)
    assert list(tur.estado) == [1, 1, 1]


def test_manutencao_para_trava_o_rotor_e_o_yaw():
    met = SimpleNamespace(v10=10.0, ti=0.05, dir_vento=330.0, dir10=330.0, t_ar=15.0)
    tur = Turbinas(np.random.default_rng(2), met)
    ev = Eventos()
    _correr(tur, met, ev, 120)
    ev.manut[1] = True
    yaw = tur.yaw[1]
    met.dir_vento = 30.0                                     # o vento roda 60°
    _correr(tur, met, ev, 900, t0=120)
    assert tur.estado[1] == 3 and tur.p[1] < 1 and tur.rpm[1] < 0.01
    assert tur.yaw[1] == yaw                                 # preso
    assert abs((tur.yaw[0] - 30.0 + 180) % 360 - 180) < P.BANDA_MORTA_YAW   # as outras seguiram o vento
