import math

import numpy as np
import pytest

from gerador import parametros as P
from gerador.parque import Parque
from gerador.turbina import curva_potencia

T0 = 1764763200.0          # 3/12/2026 12:00 UTC: longe da meia-noite de Lisboa

# o esquema do PLANO §4
ESQUEMA = {
    "metoceano": ((), ("vento", "dir_vento", "ti", "hs", "tp", "dir_ondas", "corrente", "t_ar", "t_agua")),
    "turbina": (("turbina",), ("p_kw", "rpm_rotor", "rpm_gerador", "pitch", "yaw", "binario", "estado",
                               "t_rolamento", "t_caixa", "t_gerador", "t_conversor", "t_nacelle", "vib_torre")),
    "plataforma": (("turbina",), ("surge", "sway", "heave", "roll", "pitch", "yaw", "inclinacao",
                                  "lastro_1", "lastro_2", "lastro_3", "alarme_agua")),
    "amarracao": (("linha", "turbina"), ("tensao", "angulo", "pousado")),
    "corrente_perfil": (("prof",), ("vel", "dir")),
    "cabo": (("cabo",), ("p_kw", "t_max", "curvatura")),
    "parque": ((), ("p_total", "energia_dia", "disponibilidade")),
}


def test_amostra_segue_o_esquema_do_plano():
    a = Parque(T0, semente=3).passo()
    assert len(a) == 25
    assert sum(len(c) for _, _, c in a) == 130
    for medida, tags, campos in a:
        etiquetas, nomes = ESQUEMA[medida]
        assert tuple(sorted(tags)) == etiquetas
        assert tuple(campos) == nomes
        assert all(math.isfinite(float(v)) for v in campos.values())
    vistos = {(m, tuple(sorted(t.items()))) for m, t, _ in a}
    assert len(vistos) == 25                                   # nenhuma série repetida


def test_estado_gravado_continua_sem_salto(tmp_path):
    from gerador.__main__ import carregar_estado, guardar_estado
    a = Parque(T0, semente=5)
    for _ in range(100):
        a.passo()
    guardar_estado(a, tmp_path / "e.pkl")
    b, motivo = carregar_estado(tmp_path / "e.pkl", a.t + 30, 600)
    assert b is not None, motivo
    assert (tmp_path / "e.pkl").stat().st_size < 1_000_000        # sem a tabela da catenária
    for _ in range(50):
        assert a.passo() == b.passo()                              # continua exatamente igual
    assert carregar_estado(tmp_path / "e.pkl", a.t + 3600, 600)[0] is None   # velho demais


def test_mesma_semente_mesmos_dados():
    a, b, c = Parque(T0, semente=7), Parque(T0, semente=7), Parque(T0, semente=8)
    for _ in range(50):
        sa, sb, sc = a.passo(), b.passo(), c.passo()
    assert sa == sb and sa != sc


@pytest.fixture(scope="module")
def duas_horas():
    pq = Parque(T0, semente=11)
    pq.met.z1 = pq.met.z2 = 0.3        # vento a meio da curva (~9 m/s), para haver produção a testar
    pq.met._derivar_vento(pq.t)
    pq.tur.__init__(pq.rng, pq.met)
    reg = {"p": [], "p_curva": [], "amostras": []}
    e0 = pq.energia_dia
    for _ in range(7200):
        a = pq.passo()
        reg["amostras"].append(a)
        prod = pq.tur.estado == 1
        reg["p"].append(np.where(prod, pq.tur.p, np.nan))
        reg["p_curva"].append(np.where(prod, curva_potencia(pq.met.v10 * (1 - pq.deficit)), np.nan))
    reg["energia"] = pq.energia_dia - e0
    return reg


def test_duas_horas_dentro_dos_limites_fisicos(duas_horas):
    for a in duas_horas["amostras"][::60]:
        for medida, tags, c in a:
            if medida == "turbina":
                assert 0 <= c["p_kw"] <= P.P_NOMINAL * 1.001
                assert 0 <= c["rpm_rotor"] <= P.RPM_MAX + 0.5 and 0 <= c["pitch"] <= 90
                assert c["estado"] in P.ESTADOS
            elif medida == "plataforma":
                assert abs(c["pitch"]) < 15 and abs(c["roll"]) < 15 and abs(c["heave"]) < 10
                assert all(P.LASTRO_LIMITES[0] <= c[f"lastro_{k}"] <= P.LASTRO_LIMITES[1] for k in (1, 2, 3))
            elif medida == "amarracao":
                assert 0 < c["tensao"] < 2 * P.T_LIMITE and 0 <= c["pousado"] <= P.COMPRIMENTO_LINHA
            elif medida == "parque":
                assert 0 <= c["disponibilidade"] <= 100


def test_energia_do_dia_e_o_integral_da_potencia(duas_horas):
    p_total = [next(c["p_total"] for m, _, c in a if m == "parque") for a in duas_horas["amostras"]]
    assert duas_horas["energia"] == pytest.approx(sum(p_total) / 3.6e6, rel=1e-9)


def test_potencia_media_bate_com_a_curva(duas_horas):
    p, pc = np.array(duas_horas["p"]), np.array(duas_horas["p_curva"])
    assert np.isfinite(p).sum() > 3 * 3600                    # houve produção a sério
    assert np.nanmean(p) == pytest.approx(np.nanmean(pc), rel=0.08)
