"""Metoceano: vento, ondas, corrente e temperaturas (uma série para o parque).

O vento lento é um processo gaussiano (soma de duas escalas de Ornstein-Uhlenbeck) transformado
por quantis numa Weibull: a distribuição da média de 10 min sai exata, com a variação lenta que o
processo lhe dá. Por cima vêm as rajadas, com o desvio-padrão que a intensidade de turbulência pede.
Todos os processos usam a discretização exata, por isso o mesmo código serve para dt = 1 s e para
as simulações longas e rápidas de `estatistica.py`.
"""
import math
import time

import numpy as np

from . import parametros as P

ESCALA_WEIBULL = P.MEDIA_VENTO / math.gamma(1 + 1 / P.K_WEIBULL)


def ou(z, dt, tau, rng):
    """Ornstein-Uhlenbeck de média 0 e variância 1, discretização exata. Aceita arrays."""
    e = np.exp(-dt / np.asarray(tau, float))
    r = z * e + np.sqrt(1 - e * e) * rng.standard_normal(np.shape(z))
    return float(r) if np.ndim(r) == 0 else r


def weibull_de_normal(z):
    """Transforma uma N(0,1) na Weibull do vento, quantil a quantil."""
    cauda = max(0.5 * math.erfc(z / math.sqrt(2)), 1e-300)     # 1 − Φ(z), sem perder precisão
    return ESCALA_WEIBULL * (-math.log(cauda)) ** (1 / P.K_WEIBULL)


def hora_solar(t):
    return (t / 3600.0 - 0.6) % 24.0          # hora solar a ~8,8° W


def de_azimute(az):
    """Vetor (leste, norte) de um azimute em graus."""
    r = math.radians(az)
    return math.sin(r), math.cos(r)


def para_azimute(e, n):
    return math.degrees(math.atan2(e, n)) % 360.0


def _forcado(natural, forcamento, chave):
    """O valor natural misturado, pela ordem, com o alvo de cada cenário ativo que force esta grandeza."""
    v = natural
    for c, alvo, peso in forcamento or ():
        if c == chave:
            v += (alvo - v) * peso
    return v


class Metoceano:
    # cenários da apresentação (gerador/cenarios.py): [(grandeza, alvo, peso)], ou None. Atributo de classe para os
    # estados gravados antes da fase 5 continuarem a carregar.
    forcamento = None

    def __init__(self, rng, t):
        self.rng = rng
        z = rng.standard_normal
        self.z1, self.z2, self.zd, self.zti = z(4)              # vento lento, direção, turbulência
        self.g1, self.g2, self.gd = z(3)                          # rajadas e direção no mastro
        self.zhs, self.ztp, self.zds = z(3)                       # ondulação
        self.ztar, self.ztag = z(2)                               # temperaturas
        self.zadcp = z((len(P.PROFUNDIDADES_ADCP), 2))            # ruído do ADCP (leste, norte)
        self.fase_mare = rng.uniform(0, 2 * math.pi)
        self._derivar_vento(t)
        self.hs_vento = P.HS_COEF * self.u10 ** 2                 # começa em equilíbrio com o vento
        self.mar_e, self.mar_n = de_azimute(self.dir10)
        self._derivar(t)

    # ------------------------------------------------------------------ passo
    def passo(self, t, dt):
        rng = self.rng
        self.z1 = ou(self.z1, dt, P.TAU_VENTO_SINOTICO, rng)
        self.z2 = ou(self.z2, dt, P.TAU_VENTO_MESO, rng)
        self.zd = ou(self.zd, dt, P.TAU_DIR, rng)
        self.zti = ou(self.zti, dt, 6 * 3600, rng)
        tau_rajada = min(max(P.ESCALA_TURBULENCIA / max(self.v10, 1.0), 20.0), 300.0)
        self.g1 = ou(self.g1, dt, tau_rajada, rng)
        self.g2 = ou(self.g2, dt, 4.0, rng)
        self.gd = ou(self.gd, dt, 20.0, rng)
        self.zhs = ou(self.zhs, dt, 30 * 3600, rng)
        self.ztp = ou(self.ztp, dt, 30 * 3600, rng)
        self.zds = ou(self.zds, dt, 48 * 3600, rng)
        self.ztar = ou(self.ztar, dt, 12 * 3600, rng)
        self.ztag = ou(self.ztag, dt, 5 * 86400, rng)
        self.zadcp = ou(self.zadcp, dt, 120.0, rng)
        self._derivar_vento(t)
        # mar de vento: cresce e decai para o equilíbrio com horas de atraso; a direção segue o vento
        hs_eq = P.HS_COEF * self.u10 ** 2
        tau = P.TAU_ONDAS_SUBIDA if hs_eq > self.hs_vento else P.TAU_ONDAS_DESCIDA
        self.hs_vento += (hs_eq - self.hs_vento) * (1 - math.exp(-dt / tau))
        f = 1 - math.exp(-dt / 3600.0)
        e, n = de_azimute(self.dir10)
        self.mar_e += (e - self.mar_e) * f
        self.mar_n += (n - self.mar_n) * f
        self._derivar(t)

    # ------------------------------------------------------------------ grandezas derivadas
    def _derivar_vento(self, t):
        z = math.sqrt(P.PESO_SINOTICO) * self.z1 + math.sqrt(1 - P.PESO_SINOTICO) * self.z2
        diario = 1 + P.CICLO_DIARIO * math.sin(2 * math.pi * (hora_solar(t) - 10) / 24)
        self.v10 = _forcado(weibull_de_normal(z) * diario, self.forcamento, "v10")   # média de ~10 min, no cubo
        self.u10 = self.v10 / (P.ALTURA_CUBO / 10.0) ** P.ALFA_PERFIL
        tempestade = min(max((z - 1.0) / 1.5, 0.0), 1.0)          # o vento forte vem de sudoeste
        prevalecente = P.DIR_PREDOMINANTE + (P.DIR_TEMPESTADE - P.DIR_PREDOMINANTE) * tempestade
        self.dir10 = (prevalecente + P.DESVIO_DIR * self.zd) % 360.0
        ti = (0.045 + 0.35 / (self.v10 + 3.0)) * math.exp(0.15 * self.zti)
        self.ti = min(max(ti, 0.03), 0.25)

    def _derivar(self, t):
        # mastro meteorológico: vento com rajadas, 1 amostra por segundo
        g = math.sqrt(0.7) * self.g1 + math.sqrt(0.3) * self.g2
        self.vento = max(0.0, self.v10 + self.ti * self.v10 * g)
        self.dir_vento = (self.dir10 + math.degrees(0.8 * self.ti * self.gd)) % 360.0

        # ondas: mar de vento + ondulação de noroeste. hs_mar_vento é o que se vê (com os cenários);
        # hs_vento é o estado que cresce e decai com o vento
        self.hs_mar_vento = _forcado(self.hs_vento, self.forcamento, "hs_vento")
        self.tp_vento = max(2.5, P.TP_COEF * math.sqrt(self.hs_mar_vento))
        self.dir_mar_vento = para_azimute(self.mar_e, self.mar_n)
        self.hs_ondulacao = _forcado(P.HS_ONDULACAO * math.exp(P.SIGMA_LN_ONDULACAO * self.zhs),
                                     self.forcamento, "hs_ondulacao")
        self.tp_ondulacao = min(max(P.TP_ONDULACAO + 1.5 * self.ztp, 9.0), 16.0)
        self.dir_ondulacao = (P.DIR_ONDULACAO + 12.0 * self.zds) % 360.0
        self.hs = math.hypot(self.hs_mar_vento, self.hs_ondulacao)
        if self.hs_mar_vento >= self.hs_ondulacao:
            self.tp, self.dir_ondas = self.tp_vento, self.dir_mar_vento
        else:
            self.tp, self.dir_ondas = self.tp_ondulacao, self.dir_ondulacao

        # corrente: maré (com modulação quinzenal) + deriva do vento, a decair com a profundidade
        amp = P.AMP_MARE * (1 + P.MODULACAO_QUINZENAL * math.cos(2 * math.pi * t / P.PERIODO_QUINZENAL))
        mare = amp * math.sin(2 * math.pi * t / P.PERIODO_MARE + self.fase_mare)
        me, mn = de_azimute(P.EIXO_MARE)
        de, dn = de_azimute(self.dir10 + 180.0 + P.DESVIO_EKMAN)
        deriva = P.DERIVA_VENTO * self.u10
        self.corrente_vetor = (mare * me + deriva * de, mare * mn + deriva * dn)
        self.corrente = math.hypot(*self.corrente_vetor)
        self.perfil = []
        for k, prof in enumerate(P.PROFUNDIDADES_ADCP):
            f_mare = ((P.PROFUNDIDADE - prof) / P.PROFUNDIDADE) ** (1 / 7)
            f_vento = math.exp(-prof / P.ESCALA_PROF_VENTO)
            e = mare * me * f_mare + deriva * de * f_vento + 0.02 * self.zadcp[k, 0]
            n = mare * mn * f_mare + deriva * dn * f_vento + 0.02 * self.zadcp[k, 1]
            self.perfil.append((prof, math.hypot(e, n), para_azimute(e, n)))

        # temperaturas: ciclo anual, ciclo diário do ar e variação lenta
        doy = time.gmtime(t).tm_yday
        self.t_agua = 16.0 - 2.5 * math.cos(2 * math.pi * (doy - 45) / 365.25) + 0.3 * self.ztag
        self.t_ar = (14.5 - 4.0 * math.cos(2 * math.pi * (doy - 30) / 365.25)
                     + 1.5 * math.sin(2 * math.pi * (hora_solar(t) - 9) / 24) + 1.5 * self.ztar)

    def campos(self):
        return {
            "vento": self.vento, "dir_vento": self.dir_vento, "ti": self.ti,
            "hs": self.hs, "tp": self.tp, "dir_ondas": self.dir_ondas,
            "corrente": self.corrente, "t_ar": self.t_ar, "t_agua": self.t_agua,
        }
