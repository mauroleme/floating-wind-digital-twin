"""O parque inteiro: um passo de simulação devolve a amostra desse segundo, no esquema do PLANO §4."""
from datetime import datetime

import numpy as np

from . import parametros as P
from .cabos import Cabos
from .catenaria import Catenaria
from .cenarios import aplicar as aplicar_cenarios
from .esteira import deficits
from .eventos import FUSO, Eventos
from .metoceano import Metoceano
from .ondas import Mar
from .plataforma import Plataformas
from .turbina import Turbinas


class Parque:
    # cenários da apresentação (lista de gerador.cenarios.Cenario), postos pelo gerador a partir do
    # ficheiro do pedido. Atributo de classe para os estados gravados antes da fase 5 continuarem a carregar.
    cenarios = ()

    def __init__(self, t, semente=None):
        self.rng = np.random.default_rng(semente)
        self.t = float(t)
        self.met = Metoceano(self.rng, self.t)
        self.mar = Mar(self.rng, P.CENTROS, self.t)
        self.mar.atualizar(self.met, self.t, forcar=True)
        self.eventos = Eventos(self.rng, self.t)
        self.tur = Turbinas(self.rng, self.met)
        self.plat = Plataformas(self.rng, Catenaria.padrao())
        self.cab = Cabos(self.met.t_agua, self.tur.p)
        self.dia = datetime.fromtimestamp(self.t, FUSO).date()
        self.energia_dia = 0.0          # MWh desde a meia-noite (hora de Lisboa)
        self.seg_disponivel = 0.0
        self.seg_total = 0.0
        self.deficit = np.zeros(3)

    def passo(self, dt=1.0):
        t = self.t + dt
        met, tur, plat = self.met, self.tur, self.plat
        aplicar_cenarios(self, self.cenarios, t)
        met.passo(t, dt)
        self.mar.atualizar(met, t)
        self.eventos.passo(t, dt, tur.estado == 1)
        self.deficit = deficits(met.dir10, tur.ct)
        tur.passo(t, dt, met, self.deficit, self.eventos, plat.taxa_pitch)
        plat.passo(t, dt, self.mar, tur.empuxo, met.corrente_vetor, met.hs, met.dir_ondas, self.eventos.alarme(t))
        self.cab.passo(dt, tur.p, plat.pos, np.degrees(plat.ang[:, 1]), plat.heave, met.t_agua)

        dia = datetime.fromtimestamp(t, FUSO).date()
        if dia != self.dia:
            self.dia, self.energia_dia, self.seg_disponivel, self.seg_total = dia, 0.0, 0.0, 0.0
        self.energia_dia += float(tur.p.sum()) * dt / 3.6e6       # kW·s → MWh
        parados = self.eventos.manutencao(t) | self.eventos.falha(t)
        self.seg_disponivel += float((~parados).sum()) * dt
        self.seg_total += 3 * dt
        self.t = t
        return self.amostra()

    def amostra(self):
        """Lista de (measurement, tags, campos) do instante atual: 25 pontos, 130 campos."""
        met, tur, plat = self.met, self.tur, self.plat
        out = [("metoceano", {}, met.campos())]
        for i, nome in enumerate(P.TURBINAS):
            out.append(("turbina", {"turbina": nome}, tur.campos(i)))
            out.append(("plataforma", {"turbina": nome}, plat.campos(i)))
            for j in range(3):
                out.append(("amarracao", {"turbina": nome, "linha": str(j + 1)}, plat.campos_linha(i, j)))
        for prof, vel, direcao in met.perfil:
            out.append(("corrente_perfil", {"prof": str(prof)}, {"vel": vel, "dir": direcao}))
        for c in P.CABOS:
            out.append(("cabo", {"cabo": c}, self.cab.campos(c)))
        disp = 100.0 * self.seg_disponivel / self.seg_total if self.seg_total else 100.0
        out.append(("parque", {}, {"p_total": float(tur.p.sum()), "energia_dia": self.energia_dia,
                                   "disponibilidade": disp}))
        return out
