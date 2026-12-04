"""Catenária de uma linha de amarração inextensível sobre fundo plano (sem atrito nem elasticidade).

X = distância horizontal fairlead–âncora (m); h = desnível entre a âncora e o fairlead (m);
a = H / w, com H a componente horizontal da tensão e w o peso submerso por metro.

- Com troço pousado (a <= a_lim):  Ls = sqrt(h² + 2ha);   X = L − Ls + a·asinh(Ls / a)
- Toda suspensa (a > a_lim):        sqrt(L² − h²) = 2a·sinh(X / 2a)
  a_lim = (L² − h²) / 2h é o ponto em que a linha deixa de tocar no fundo junto à âncora.

X(a) é crescente nos dois regimes; a tabela inverte-a por interpolação. A página (fase 2) desenha a
mesma curva com `forma()`, para a forma bater certo com a tensão do sensor.
"""
import numpy as np

from . import parametros as P

A_MIN, A_MAX = 2.0, 1.0e4       # m; a = 1e4 ⇒ H = 29 MN, muito acima de qualquer carga do modelo


def a_limite(h, L=P.COMPRIMENTO_LINHA):
    return (L * L - h * h) / (2 * h)


def x_de_a(a, h, L=P.COMPRIMENTO_LINHA):
    """Distância horizontal fairlead–âncora para um dado a = H/w."""
    a = np.asarray(a, float)
    h = np.asarray(h, float)
    a_lim = a_limite(h, L)
    ls = np.sqrt(h * h + 2 * h * np.minimum(a, a_lim))
    x_pousada = L - ls + a * np.arcsinh(ls / a)
    x_suspensa = 2 * a * np.arcsinh(np.sqrt(L * L - h * h) / (2 * a))
    return np.where(a <= a_lim, x_pousada, x_suspensa)


def grandezas(a, h, L=P.COMPRIMENTO_LINHA, w=P.PESO_LINHA):
    """Tensão no fairlead (N), as suas componentes, o ângulo com a horizontal e o troço pousado."""
    a = np.asarray(a, float)
    h = np.asarray(h, float)
    a_lim = a_limite(h, L)
    pousada = a <= a_lim
    ls = np.sqrt(h * h + 2 * h * np.minimum(a, a_lim))
    H = w * a
    # regime suspenso: L = 2a·cosh(m)·sinh(s/2), h = 2a·sinh(m)·sinh(s/2), com s = X/a
    s = x_de_a(a, h, L) / a
    u2 = np.arctanh(h / L) + s / 2
    V = np.where(pousada, w * ls, H * np.sinh(u2))
    return {
        "H": H,
        "V": V,
        "T": np.hypot(H, V),
        "angulo": np.degrees(np.arctan2(V, H)),
        "pousado": np.where(pousada, L - ls, 0.0),
    }


def forma(X, h, n=60, L=P.COMPRIMENTO_LINHA, w=P.PESO_LINHA):
    """Pontos (s, z) da linha: s = distância horizontal a partir da âncora, z = altura acima do fundo."""
    a = float(Catenaria.padrao().a_de([X], [h])[0])
    if a <= a_limite(h, L):
        ls = np.sqrt(h * h + 2 * h * a)
        x_toque = X - a * np.arcsinh(ls / a)
        u = np.linspace(0.0, np.arcsinh(ls / a), n)
        s = np.concatenate(([0.0], x_toque + a * u))
        z = np.concatenate(([0.0], a * (np.cosh(u) - 1)))
    else:
        sx = X / a
        u1 = np.arctanh(h / L) - sx / 2
        u = np.linspace(u1, u1 + sx, n)
        s = a * (u - u1)
        z = a * (np.cosh(u) - np.cosh(u1))
    return s, z


class Catenaria:
    """Tabela X(a, h) invertida: dá a = H/w a partir da geometria, para várias linhas de uma vez."""

    _padrao = None

    def __init__(self, L=P.COMPRIMENTO_LINHA, w=P.PESO_LINHA, h_min=50.0, h_max=110.0, dh=0.5, n=4000):
        self.L, self.w, self.dh = L, w, dh
        self.h = np.arange(h_min, h_max + dh / 2, dh)
        self.log_a = np.linspace(np.log(A_MIN), np.log(A_MAX), n)
        self.X = x_de_a(np.exp(self.log_a)[None, :], self.h[:, None], L)   # crescente em cada linha

    @classmethod
    def padrao(cls):
        if cls._padrao is None:
            cls._padrao = cls()
        return cls._padrao

    def a_de(self, X, h):
        X = np.atleast_1d(np.asarray(X, float)).ravel()
        h = np.atleast_1d(np.asarray(h, float)).ravel()
        fi = (np.clip(h, self.h[0], self.h[-1]) - self.h[0]) / self.dh
        i0 = np.minimum(fi.astype(int), len(self.h) - 2)
        f = fi - i0
        la = np.empty_like(X)
        for k in range(X.size):
            la0 = np.interp(X[k], self.X[i0[k]], self.log_a)
            la1 = np.interp(X[k], self.X[i0[k] + 1], self.log_a)
            la[k] = (1 - f[k]) * la0 + f[k] * la1
        return np.exp(la)

    def resolver(self, X, h):
        a = self.a_de(X, h)
        return grandezas(a, np.asarray(h, float).ravel(), self.L, self.w)
