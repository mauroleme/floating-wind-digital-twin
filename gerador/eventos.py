"""Eventos (PLANO §3.2): falhas de turbina, manutenção programada e alarmes de água nas colunas."""
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from . import parametros as P

FUSO = ZoneInfo(P.FUSO)


class Eventos:
    # manutenção pedida por um cenário (gerador/cenarios.py): fim por turbina (s), ou None. Atributo de
    # classe para os estados gravados antes da fase 5 continuarem a carregar.
    manutencao_forcada = None

    def __init__(self, rng, t):
        self.rng = rng
        self.falha_ate = np.zeros(3)
        self.manutencao_ate = np.zeros(3)
        self.alarme_ate = np.zeros(3)
        agora = datetime.fromtimestamp(t, FUSO)
        # a decisão das 08:00 de hoje já passou se arrancarmos depois dessa hora
        self.ultimo_dia = agora.date() if agora.hour >= 8 else agora.date() - timedelta(days=1)

    def passo(self, t, dt, a_produzir):
        rng = self.rng
        agora = datetime.fromtimestamp(t, FUSO)
        if agora.hour >= 8 and agora.date() != self.ultimo_dia:
            self.ultimo_dia = agora.date()
            for i in rng.permutation(3):                  # no máximo uma turbina em manutenção
                if not (self.manutencao_ate > t).any() and rng.random() < P.PROB_MANUTENCAO_DIA:
                    self.manutencao_ate[i] = t + rng.uniform(*P.DURACAO_MANUTENCAO)
        p_falha = 1 - math.exp(-P.TAXA_FALHA * dt)
        p_alarme = 1 - math.exp(-P.TAXA_ALARME_AGUA * dt)
        for i in range(3):
            if a_produzir[i] and self.falha_ate[i] <= t and rng.random() < p_falha:
                self.falha_ate[i] = t + rng.uniform(*P.DURACAO_FALHA)
            if self.alarme_ate[i] <= t and rng.random() < p_alarme:
                self.alarme_ate[i] = t + rng.uniform(*P.DURACAO_ALARME_AGUA)

    def manutencao(self, t):
        m = self.manutencao_ate > t
        if self.manutencao_forcada is not None:
            m = m | (self.manutencao_forcada > t)
        return m

    def falha(self, t):
        return self.falha_ate > t

    def alarme(self, t):
        return (self.alarme_ate > t).astype(int)
