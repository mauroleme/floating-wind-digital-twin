"""Esteira entre turbinas, modelo de Jensen (PLANO §3.2): défice de velocidade em cada rotor."""
import math

import numpy as np

from . import parametros as P


def area_sobreposta(rw, r, d):
    """Área da interseção de dois círculos de raios rw e r com centros a distância d."""
    if d >= rw + r:
        return 0.0
    if d <= abs(rw - r):
        return math.pi * min(rw, r) ** 2
    a1 = rw * rw * math.acos((d * d + rw * rw - r * r) / (2 * d * rw))
    a2 = r * r * math.acos((d * d + r * r - rw * rw) / (2 * d * r))
    a3 = 0.5 * math.sqrt((-d + rw + r) * (d + rw - r) * (d - rw + r) * (d + rw + r))
    return a1 + a2 - a3


def deficits(dir_vento, ct, posicoes=P.CENTROS, k=P.K_ESTEIRA, raio=P.RAIO):
    """Fração de velocidade perdida em cada rotor (soma quadrática das esteiras que o tocam)."""
    pos = np.asarray(posicoes, float)
    para = math.radians(dir_vento + 180.0)
    w = np.array([math.sin(para), math.cos(para)])        # para onde o vento sopra
    n = len(pos)
    soma = np.zeros(n)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            d = pos[i] - pos[j]
            x = float(d @ w)
            if x <= 0:
                continue
            lateral = float(np.linalg.norm(d - x * w))
            rw = raio + k * x
            fracao = area_sobreposta(rw, raio, lateral) / (math.pi * raio * raio)
            soma[i] += ((1 - math.sqrt(1 - min(ct[j], 0.99))) * (raio / rw) ** 2 * fracao) ** 2
    return np.sqrt(soma)
