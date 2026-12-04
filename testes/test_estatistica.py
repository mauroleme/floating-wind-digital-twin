"""Calibração do PLANO §3.2, numa simulação de 3 anos com passo de 10 min (~35 s)."""
import pytest

from gerador import parametros as P
from gerador.estatistica import simular


@pytest.fixture(scope="module")
def tres_anos():
    return simular(anos=3.0, semente=0)


def test_fator_de_capacidade_de_cerca_de_35_por_cento(tres_anos):
    assert 0.32 <= tres_anos["fator_capacidade"] <= 0.40


def test_vento_weibull_do_plano(tres_anos):
    assert tres_anos["vento_medio"] == pytest.approx(P.MEDIA_VENTO, abs=0.4)
    assert tres_anos["k_weibull_estimado"] == pytest.approx(P.K_WEIBULL, abs=0.15)


def test_perdas_e_paragens_plausiveis(tres_anos):
    assert 0.94 <= tres_anos["disponibilidade"] <= 0.99
    assert 0.005 <= tres_anos["perda_esteira"] <= 0.06
    assert tres_anos["horas_corte_por_ano"] < 200
