"""Superfície do mar como soma de componentes JONSWAP (mar de vento + ondulação).

Frequências, desvios de direção e fases ficam fixos; as amplitudes e as direções médias seguem o
metoceano a cada 30 s. Dá, no centro de cada plataforma, a elevação, a inclinação da superfície e a
aceleração horizontal da água, que excitam os 6 graus de liberdade.
"""
import math

import numpy as np

from . import parametros as P

N_VENTO, N_ONDULACAO = 40, 30
INTERVALO_ATUALIZACAO = 30.0


def jonswap(w, dw, hs, tp, gama):
    """Densidade espectral S(ω) normalizada para dar exatamente Hs = 4·sqrt(m0)."""
    wp = 2 * math.pi / tp
    sigma = np.where(w <= wp, 0.07, 0.09)
    forma = w ** -5.0 * np.exp(-1.25 * (wp / w) ** 4) * gama ** np.exp(-((w - wp) ** 2) / (2 * sigma ** 2 * wp ** 2))
    m0 = float(np.sum(forma * dw))
    return forma * (hs / 4) ** 2 / m0 if m0 > 0 else forma * 0.0


def _grelha(rng, w_min, w_max, n):
    bordas = np.linspace(w_min, w_max, n + 1)
    dw = np.diff(bordas)
    w = bordas[:-1] + dw * rng.uniform(0.2, 0.8, n)       # frequências desencontradas: o sinal não se repete
    return w, dw


class Mar:
    def __init__(self, rng, centros, t0):
        wv, dwv = _grelha(rng, 0.30, 2.40, N_VENTO)
        wo, dwo = _grelha(rng, 0.25, 1.00, N_ONDULACAO)
        self.w = np.concatenate([wv, wo])
        self.dw = np.concatenate([dwv, dwo])
        self.vento = np.arange(self.w.size) < N_VENTO
        self.k = self.w ** 2 / P.G                             # águas profundas
        self.fase = rng.uniform(0, 2 * math.pi, self.w.size)
        self.desvio = np.concatenate([rng.normal(0, 20, N_VENTO), rng.normal(0, 6, N_ONDULACAO)])
        self.centros = np.asarray(centros, float)
        self.t0 = t0
        self.t_atualizado = -math.inf
        self.a = np.zeros(self.w.size)
        self.e = np.zeros((self.w.size, 2))                    # direção de propagação (leste, norte)
        cancel = np.exp(-(self.w / P.CORTE_CANCELAMENTO) ** 4)
        self._c_heave = cancel * np.exp(-self.k * P.PROF_ONDAS_HEAVE)
        self._c_incl = cancel * self.k
        self._c_acel = self.w ** 2 * np.exp(-self.k * P.PROF_ONDAS_SURGE)

    def atualizar(self, met, t, forcar=False):
        if not forcar and t - self.t_atualizado < INTERVALO_ATUALIZACAO:
            return
        self.t_atualizado = t
        v = self.vento
        s = np.empty(self.w.size)
        s[v] = jonswap(self.w[v], self.dw[v], met.hs_mar_vento, met.tp_vento, P.GAMA_VENTO)
        s[~v] = jonswap(self.w[~v], self.dw[~v], met.hs_ondulacao, met.tp_ondulacao, P.GAMA_ONDULACAO)
        self.a = np.sqrt(2 * s * self.dw)
        de_onde = np.where(v, met.dir_mar_vento, met.dir_ondulacao) + self.desvio
        para = np.radians(de_onde + 180.0)
        self.e = np.stack([np.sin(para), np.cos(para)], axis=1)

    def cinematica(self, t):
        """(η (3,), ∇η (3, 2), aceleração horizontal da água (3, 2)) no centro de cada plataforma."""
        fase = self.w * (t - self.t0) - (self.centros @ self.e.T) * self.k + self.fase
        c, s = np.cos(fase), np.sin(fase)
        eta = c @ (self.a * self._c_heave)
        incl = s @ ((self.a * self._c_incl)[:, None] * self.e)
        acel = -s @ ((self.a * self._c_acel)[:, None] * self.e)
        return eta, incl, acel
