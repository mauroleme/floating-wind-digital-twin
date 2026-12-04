"""As três plataformas semi-submersíveis: 6 graus de liberdade, lastro ativo e amarrações.

- heave, roll, pitch e yaw são osciladores de 2.ª ordem com período natural próprio (PLANO §3.2),
  excitados pelas ondas e, no roll e no pitch, pelo momento do empuxo do rotor e do lastro;
- surge e sway (plano horizontal) são presos pelas três catenárias: a força de restituição é a soma
  das componentes horizontais das tensões, por isso o deslocamento e a tensão de cada linha saem da
  mesma conta. A massa (com a massa adicionada) é calibrada para o período de surge de ~100 s à
  volta do afastamento que o empuxo nominal provoca.
"""
import math

import numpy as np

from . import parametros as P
from .catenaria import Catenaria, grandezas, x_de_a
from .metoceano import ou

N_SUB = 4                       # subpassos por segundo


def rotacao(roll, pitch, yaw):
    """Matrizes R = Rz(yaw)·Ry(pitch)·Rx(roll), uma por plataforma (ângulos em rad)."""
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    R = np.empty((np.size(roll), 3, 3))
    R[:, 0, 0] = cy * cp
    R[:, 0, 1] = cy * sp * sr - sy * cr
    R[:, 0, 2] = cy * sp * cr + sy * sr
    R[:, 1, 0] = sy * cp
    R[:, 1, 1] = sy * sp * sr + cy * cr
    R[:, 1, 2] = sy * sp * cr - cy * sr
    R[:, 2, 0] = -sp
    R[:, 2, 1] = cp * sr
    R[:, 2, 2] = cp * cr
    return R


class Plataformas:
    def __init__(self, rng, cat=None):
        self.rng = rng
        self.cat = cat or Catenaria.padrao()
        self.centros = np.asarray(P.CENTROS, float)
        ang = np.radians(P.ANGULOS_COLUNAS)
        self.dir_linhas = np.stack([np.cos(ang), np.sin(ang)], axis=1)          # (3 linhas, 2)
        self.colunas = P.RAIO_COLUNAS * self.dir_linhas                          # centros das colunas
        self.fairleads = np.column_stack([P.RAIO_FAIRLEAD * self.dir_linhas,
                                          np.full(3, -P.PROF_FAIRLEAD)])         # (3, 3), referencial da plataforma
        h0 = P.PROFUNDIDADE - P.PROF_FAIRLEAD
        self.X0 = float(x_de_a(P.H_PRETENSAO / P.PESO_LINHA, h0))
        self.ancoras = (self.centros[:, None, :]
                        + (P.RAIO_FAIRLEAD + self.X0) * self.dir_linhas[None, :, :])   # (3 plat, 3 linhas, 2)

        # estado: surge/sway (m), heave (m), roll/pitch/yaw (rad) e as velocidades
        self.pos = np.zeros((3, 2))
        self.vel = np.zeros((3, 2))
        self.heave = np.zeros(3)
        self.dheave = np.zeros(3)
        self.ang = np.zeros((3, 3))
        self.dang = np.zeros((3, 3))
        self.lastro = np.tile(np.asarray(P.LASTRO_REPOUSO, float), (3, 1))
        self.incl_media = np.zeros((3, 2))           # (roll, pitch) médios, rad
        self.bombas = np.zeros(3, bool)
        self.zsd = rng.standard_normal((3, 2))       # deriva lenta
        self.zyaw = rng.standard_normal(3)

        self.massa, self.k_ref, self.afast_ref = self._calibrar_massa()
        self.amort = 2 * P.AMORTECIMENTO["surge"] * math.sqrt(self.k_ref * self.massa)
        self.w = {g: 2 * math.pi / P.PERIODOS[g] for g in ("heave", "roll", "pitch", "yaw")}
        self.alarme = np.zeros(3, int)
        self._atualizar_linhas()

    # a tabela da catenária (~4 MB) não vai para o estado gravado do gerador: refaz-se ao carregar
    def __getstate__(self):
        d = self.__dict__.copy()
        d["cat"] = None
        return d

    def __setstate__(self, d):
        self.__dict__.update(d)
        self.cat = Catenaria.padrao()

    # ------------------------------------------------------------------ amarrações
    def _geometria(self, pos, heave, ang):
        R = rotacao(ang[:, 0], ang[:, 1], ang[:, 2])
        fl = np.einsum("pij,lj->pli", R, self.fairleads)                         # (3 plat, 3 linhas, 3)
        fl[:, :, :2] += (self.centros + pos)[:, None, :]
        fl[:, :, 2] += heave[:, None]
        d = self.ancoras - fl[:, :, :2]
        X = np.linalg.norm(d, axis=2)
        h = P.PROFUNDIDADE + fl[:, :, 2]
        return X, h, d / X[:, :, None]

    def forca_amarracoes(self, pos, heave, ang):
        X, h, u = self._geometria(pos, heave, ang)
        a = self.cat.a_de(X, h).reshape(X.shape)
        return (P.PESO_LINHA * a[:, :, None] * u).sum(axis=1), X, h, a

    def _calibrar_massa(self):
        """Massa tal que o surge tenha o período do PLANO à volta do afastamento do empuxo nominal (para leste)."""
        z3, z33 = np.zeros(3), np.zeros((3, 3))

        def fx(d):
            pos = np.zeros((3, 2))
            pos[:, 0] = d
            return self.forca_amarracoes(pos, z3, z33)[0][1, 0]

        lo, hi = 0.0, 60.0
        for _ in range(60):                         # fx(d) + empuxo = 0
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fx(mid) + P.EMPUXO_NOMINAL > 0 else (lo, mid)
        d = (lo + hi) / 2
        k = -(fx(d + 0.25) - fx(d - 0.25)) / 0.5
        massa = k * (P.PERIODOS["surge"] / (2 * math.pi)) ** 2
        return massa, k, d

    def _atualizar_linhas(self):
        X, h, _ = self._geometria(self.pos, self.heave, self.ang)
        a = self.cat.a_de(X, h).reshape(X.shape)
        g = grandezas(a, h)
        self.tensao = g["T"] / 1e3                  # kN
        self.angulo_linha = g["angulo"]
        self.pousado = g["pousado"]

    # ------------------------------------------------------------------ passo
    def passo(self, t, dt, mar, empuxo, corrente, hs, dir_ondas, alarme=None):
        """empuxo: (3, 2) N no plano (leste, norte); corrente: (leste, norte) m/s à superfície."""
        h = dt / N_SUB
        corrente = np.asarray(corrente, float)
        para = math.radians(dir_ondas + 180.0)
        f_deriva = P.DERIVA_ONDAS * hs * hs * np.array([math.sin(para), math.cos(para)])
        dx, dy = self.colunas[:, 0], self.colunas[:, 1]
        peso = P.RHO_AGUA * P.G * P.AREA_COLUNA * (self.lastro - np.asarray(P.LASTRO_REPOUSO))
        m_lastro_y = (peso * dx).sum(axis=1)        # água a leste inclina para leste (pitch > 0)
        m_lastro_x = -(peso * dy).sum(axis=1)       # água a norte inclina para norte (roll < 0)
        s_pitch = (empuxo[:, 0] * P.BRACO_EMPUXO + m_lastro_y) / P.K_INCLINACAO
        s_roll = (-empuxo[:, 1] * P.BRACO_EMPUXO + m_lastro_x) / P.K_INCLINACAO
        for k in range(N_SUB):
            ts = t - dt + (k + 1) * h
            eta, incl, acel = mar.cinematica(ts)
            self.zsd = ou(self.zsd, h, 30.0, self.rng)
            self.zyaw = ou(self.zyaw, h, 40.0, self.rng)
            f_moor = self.forca_amarracoes(self.pos, self.heave, self.ang)[0]
            u = corrente - self.vel
            f_corr = 0.5 * P.RHO_AGUA * P.CD_ARRASTO * P.AREA_ARRASTO * np.linalg.norm(u, axis=1)[:, None] * u
            f_lenta = self.massa * P.DERIVA_LENTA * hs * hs * self.zsd
            a_h = (f_moor + empuxo + f_corr + f_deriva + f_lenta - self.amort * self.vel) / self.massa + acel
            self.vel += h * a_h
            self.pos += h * self.vel
            # heave, roll, pitch, yaw: osciladores com o alvo estático do momento
            alvo = np.column_stack([s_roll + incl[:, 1], s_pitch - incl[:, 0],
                                    math.radians(P.YAW_ONDAS * hs) * self.zyaw])
            w = np.array([self.w["roll"], self.w["pitch"], self.w["yaw"]])
            z = np.array([P.AMORTECIMENTO["roll"], P.AMORTECIMENTO["pitch"], P.AMORTECIMENTO["yaw"]])
            self.dang += h * (-2 * z * w * self.dang - w * w * (self.ang - alvo))
            self.ang += h * self.dang
            wh, zh = self.w["heave"], P.AMORTECIMENTO["heave"]
            self.dheave += h * (-2 * zh * wh * self.dheave - wh * wh * (self.heave - eta))
            self.heave += h * self.dheave

        # lastro ativo: média da inclinação, e bombas com histerese a passar água entre colunas
        f = 1 - math.exp(-dt / P.TAU_INCLINACAO)
        self.incl_media += (self.ang[:, :2] - self.incl_media) * f
        incl = np.degrees(np.hypot(self.incl_media[:, 0], self.incl_media[:, 1]))
        self.bombas = np.where(incl > P.LASTRO_LIGA, True, np.where(incl < P.LASTRO_DESLIGA, False, self.bombas))
        roll_m, pitch_m = self.incl_media[:, 0], self.incl_media[:, 1]
        sentido = -(pitch_m[:, None] * dx[None, :] - roll_m[:, None] * dy[None, :])   # soma zero por coluna
        maximo = np.abs(sentido).max(axis=1, keepdims=True)
        passo = np.where(maximo > 0, sentido / np.where(maximo > 0, maximo, 1), 0) * P.VEL_BOMBA * dt
        novo = self.lastro + passo * self.bombas[:, None]
        dentro = np.all((novo >= P.LASTRO_LIMITES[0]) & (novo <= P.LASTRO_LIMITES[1]), axis=1)
        self.lastro = np.where(dentro[:, None], novo, self.lastro)      # nos limites, a bomba pára
        if alarme is not None:
            self.alarme = np.asarray(alarme, int)
        self._atualizar_linhas()

    # ------------------------------------------------------------------ saída
    @property
    def taxa_pitch(self):
        """Velocidade angular de inclinação, graus/s (para a vibração da torre)."""
        return np.degrees(np.hypot(self.dang[:, 0], self.dang[:, 1]))

    def campos(self, i):
        roll, pitch, yaw = np.degrees(self.ang[i])
        return {
            "surge": self.pos[i, 0], "sway": self.pos[i, 1], "heave": self.heave[i],
            "roll": roll, "pitch": pitch, "yaw": yaw,
            "inclinacao": math.degrees(math.hypot(*self.incl_media[i])),
            "lastro_1": self.lastro[i, 0], "lastro_2": self.lastro[i, 1], "lastro_3": self.lastro[i, 2],
            "alarme_agua": int(self.alarme[i]),
        }

    def campos_linha(self, i, j):
        return {"tensao": self.tensao[i, j], "angulo": self.angulo_linha[i, j], "pousado": self.pousado[i, j]}
