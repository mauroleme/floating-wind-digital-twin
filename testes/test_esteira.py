import math

import numpy as np
import pytest

from gerador import parametros as P
from gerador.esteira import deficits


def test_vento_de_norte_alinha_as_tres():
    d = deficits(0.0, np.full(3, P.CT_NOMINAL))
    base = 1 - math.sqrt(1 - P.CT_NOMINAL)
    a820 = base * (P.RAIO / (P.RAIO + P.K_ESTEIRA * P.AFASTAMENTO)) ** 2
    a1640 = base * (P.RAIO / (P.RAIO + P.K_ESTEIRA * 2 * P.AFASTAMENTO)) ** 2
    assert d[0] == 0                                          # T1 está a montante
    assert d[1] == pytest.approx(a820)
    assert d[2] == pytest.approx(math.hypot(a820, a1640))    # soma quadrática das duas esteiras


def test_vento_de_leste_nao_tem_esteira():
    assert np.all(deficits(90.0, np.full(3, P.CT_NOMINAL)) == 0)


def test_turbinas_paradas_quase_nao_fazem_esteira():
    assert deficits(0.0, np.full(3, P.CT_PARADA)).max() < 0.02
