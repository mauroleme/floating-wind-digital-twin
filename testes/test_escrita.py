import pytest

from gerador.escrita import linhas


def test_line_protocol():
    amostra = [("turbina", {"turbina": "T1"}, {"p_kw": 8256.87213, "estado": 1}),
               ("amarracao", {"turbina": "T2", "linha": "3"}, {"tensao": 1770.658}),
               ("parque", {}, {"p_total": 0.0})]
    assert list(linhas(amostra, 1764765000, "teste_")) == [
        "teste_turbina,turbina=T1 p_kw=8256.87,estado=1i 1764765000",
        "teste_amarracao,linha=3,turbina=T2 tensao=1770.66 1764765000",
        "teste_parque p_total=0 1764765000",
    ]


def test_valor_nao_finito_nao_se_escreve():
    with pytest.raises(ValueError):
        list(linhas([("parque", {}, {"p_total": float("nan")})], 0))
