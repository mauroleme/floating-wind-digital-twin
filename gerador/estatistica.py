"""Simulação longa e rápida (passo de 10 min) para verificar a calibração do PLANO §3.2.

Usa as mesmas classes do gerador (metoceano, eventos, esteira, curva de potência), sem a dinâmica
de segundo a segundo, que não muda as médias. Dá o fator de capacidade, a distribuição do vento,
as perdas por esteira e a disponibilidade.

    python -m gerador.estatistica [anos]
"""
import sys

import numpy as np

from . import parametros as P
from .esteira import deficits
from .eventos import Eventos
from .metoceano import Metoceano
from .turbina import curva_ct, curva_potencia


def simular(anos=3.0, dt=600.0, semente=0, t0=1735689600.0):
    rng = np.random.default_rng(semente)
    met = Metoceano(rng, t0)
    ev = Eventos(rng, t0)
    n = int(anos * 365.25 * 86400 / dt)
    produz = np.zeros(3, bool)
    corte = False
    ct = np.full(3, P.CT_PARADA)
    v10 = np.empty(n)
    soma_p = soma_sem_esteira = soma_disp = 0.0
    horas_corte = 0.0
    t = t0
    for k in range(n):
        t += dt
        met.passo(t, dt)
        ev.passo(t, dt, produz)
        v10[k] = met.v10
        v = met.v10 * (1 - deficits(met.dir10, ct))
        corte = met.v10 >= P.V_REARME if corte else met.v10 > P.V_CORTE
        disponivel = ~(ev.manutencao(t) | ev.falha(t))
        produz = disponivel & (not corte) & (v >= P.V_ARRANQUE)
        p = np.where(produz, curva_potencia(v), 0.0)
        ct = np.where(produz, curva_ct(v), P.CT_PARADA)
        soma_p += p.sum()
        soma_sem_esteira += np.where(produz, curva_potencia(met.v10), 0.0).sum()
        soma_disp += disponivel.sum()
        horas_corte += corte * dt / 3600
    cv = v10.std() / v10.mean()
    return {
        "anos": anos,
        "fator_capacidade": soma_p / (3 * n * P.P_NOMINAL),
        "perda_esteira": 1 - soma_p / soma_sem_esteira,
        "disponibilidade": soma_disp / (3 * n),
        "vento_medio": float(v10.mean()),
        "k_weibull_estimado": float(cv ** -1.086),
        "horas_corte_por_ano": horas_corte / anos,
        "gwh_por_ano": soma_p * dt / 3.6e9 / anos,      # kW·s → GWh
    }


if __name__ == "__main__":
    r = simular(float(sys.argv[1]) if len(sys.argv) > 1 else 3.0)
    for k, v in r.items():
        print(f"{k:22s} {v:.4f}")
