import numpy as np
import pytest

from gerador import parametros as P
from gerador.catenaria import Catenaria, a_limite, forma, grandezas, x_de_a


def test_tabela_inverte_x_de_a():
    h = np.array([80.0, 75.3, 88.8, 80.0])
    a = np.array([150.0, 800.0, 2500.0, 5000.0])      # pousadas e uma suspensa
    np.testing.assert_allclose(Catenaria.padrao().a_de(x_de_a(a, h), h), a, rtol=3e-3)


def test_regimes_encostam_no_limite():
    h = 80.0
    al = a_limite(h)
    assert x_de_a(al * (1 - 1e-7), h) == pytest.approx(float(x_de_a(al * (1 + 1e-7), h)), abs=1e-3)
    g1, g2 = grandezas(al * (1 - 1e-7), h), grandezas(al * (1 + 1e-7), h)
    assert float(g1["T"]) == pytest.approx(float(g2["T"]), rel=1e-4)
    assert float(g1["pousado"]) == pytest.approx(0.0, abs=1e-2)


def test_pousada_tensao_e_peso_vezes_a_mais_h():
    a, h = 300.0, 80.0
    g = grandezas(a, h)
    assert float(g["T"]) == pytest.approx(P.PESO_LINHA * (a + h))
    assert float(g["pousado"]) == pytest.approx(P.COMPRIMENTO_LINHA - np.sqrt(h * h + 2 * h * a))


def test_afastar_aumenta_a_tensao_e_encurta_o_pousado():
    X = np.linspace(640.0, 695.0, 111)
    g = Catenaria.padrao().resolver(X, np.full_like(X, 80.0))
    assert np.all(np.diff(g["T"]) > 0)
    assert np.all(np.diff(g["pousado"]) <= 1e-9)
    assert np.all(np.diff(g["angulo"]) < 0)            # a linha fica mais deitada quando estica


@pytest.mark.parametrize("X", [660.0, 690.0, 694.8])    # a última está toda suspensa
def test_forma_liga_a_ancora_ao_fairlead_com_o_comprimento_da_linha(X):
    s, z = forma(X, 80.0, n=400)
    assert (s[0], z[0]) == (0.0, 0.0)
    assert s[-1] == pytest.approx(X, abs=0.05)
    assert z[-1] == pytest.approx(80.0, abs=0.05)
    assert np.hypot(np.diff(s), np.diff(z)).sum() == pytest.approx(P.COMPRIMENTO_LINHA, rel=2e-3)
