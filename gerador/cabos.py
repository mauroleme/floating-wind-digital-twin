"""Cabos dinâmicos (PLANO §3.2): potência, temperatura máxima (1.ª ordem, perdas ∝ I²) e curvatura no topo."""
import math

import numpy as np

from . import parametros as P


class Cabos:
    def __init__(self, t_agua, p_kw):
        self.t_max = {c: t_agua + self._aquecimento(c, f) for c, f in self._fluxos(p_kw).items()}
        self.p = self._fluxos(p_kw)
        self.curvatura = {c: P.CURVATURA_BASE for c in P.CABOS}
        c = np.asarray(P.CENTROS, float)
        # direção de cada cabo a partir da plataforma de onde sai (a exportação vai para sul, para terra)
        self._pontas = {"T1-T2": (0, 1), "T2-T3": (1, 2), "exportacao": (2, None)}
        self._dir = {"T1-T2": (c[1] - c[0]) / np.linalg.norm(c[1] - c[0]),
                     "T2-T3": (c[2] - c[1]) / np.linalg.norm(c[2] - c[1]),
                     "exportacao": np.array([0.0, -1.0])}

    @staticmethod
    def _fluxos(p_kw):
        return {"T1-T2": p_kw[0], "T2-T3": p_kw[0] + p_kw[1], "exportacao": float(np.sum(p_kw))}

    @staticmethod
    def _aquecimento(cabo, p):
        return P.DT_NOMINAL_CABO * (p / P.P_NOMINAL_CABO[cabo]) ** 2      # perdas ∝ I² ∝ P² a tensão constante

    def passo(self, dt, p_kw, deslocamento, pitch, heave, t_agua):
        self.p = self._fluxos(p_kw)
        for c, p in self.p.items():
            alvo = t_agua + self._aquecimento(c, p)
            self.t_max[c] += (alvo - self.t_max[c]) * (1 - math.exp(-dt / P.TAU_CABO[c]))
            i, j = self._pontas[c]
            # as pontas a aproximarem-se folgam a onda («lazy wave») e a curvatura no topo sobe
            aproxima = float(deslocamento[i] @ self._dir[c]) - (float(deslocamento[j] @ self._dir[c]) if j is not None else 0.0)
            pontas = [i] if j is None else [i, j]
            k = (P.CURVATURA_BASE * (1 + aproxima / 40.0)
                 + 0.002 * max(abs(pitch[q]) for q in pontas) + 0.001 * max(abs(heave[q]) for q in pontas))
            self.curvatura[c] = max(k, 0.005)

    def campos(self, c):
        return {"p_kw": self.p[c], "t_max": self.t_max[c], "curvatura": self.curvatura[c]}
