"""O que a página precisa de saber do parque, tirado de gerador/parametros.py (fonte única).

Tudo no referencial do gerador: x para leste, y para norte, z para cima. A página converte para
(X, Y, Z) = (x, z, −y). As âncoras saem da mesma conta que o gerador faz (Plataformas.__init__), para
a catenária desenhada bater certo com a tensão do sensor.
"""
import math
from pathlib import Path

from gerador import cenarios
from gerador import parametros as P
from gerador.catenaria import x_de_a

from . import esquema as E

# o título das páginas e do Grafana
TITULO = "Parque eólico flutuante — demonstração com dados simulados"

# ADCP no fundo, 120 m a oeste da T2, onde o cad/MODELO_3D.md o põe ((−120, −100, 0) na unidade)
POSICAO_ADCP = (-120.0, 0.0)

# O GLB da unidade (feito no PC, PLANO §6): se existir, a página usa-o; senão, as formas simples.
MODELOS = Path(__file__).resolve().parents[1] / "web" / "modelos"
GLB_UNIDADE = "unidade_flutuante.glb"


def modelos(pasta=MODELOS):
    return {"unidade": f"modelos/{GLB_UNIDADE}" if (pasta / GLB_UNIDADE).is_file() else None}


def ancoras():
    """(3 plataformas, 3 linhas, 2): posição horizontal das âncoras, como em Plataformas.__init__."""
    h0 = P.PROFUNDIDADE - P.PROF_FAIRLEAD
    x0 = float(x_de_a(P.H_PRETENSAO / P.PESO_LINHA, h0))
    out = []
    for cx, cy in P.CENTROS:
        out.append([[cx + (P.RAIO_FAIRLEAD + x0) * math.cos(math.radians(a)),
                     cy + (P.RAIO_FAIRLEAD + x0) * math.sin(math.radians(a))] for a in P.ANGULOS_COLUNAS])
    return out


def fairleads():
    """(3 linhas, 3): ponta do sensor de força no referencial da plataforma."""
    return [[P.RAIO_FAIRLEAD * math.cos(math.radians(a)), P.RAIO_FAIRLEAD * math.sin(math.radians(a)),
             -P.PROF_FAIRLEAD] for a in P.ANGULOS_COLUNAS]


def config():
    return {
        "simulado": True,
        "faixa": TITULO,
        "eixos": "gerador: x leste, y norte, z cima; página/GLB: (X, Y, Z) = (x, z, −y)",
        "turbinas": list(P.TURBINAS),
        "centros": [list(c) for c in P.CENTROS],
        "profundidade": P.PROFUNDIDADE,
        "colunas": {"raio": P.RAIO_COLUNAS, "angulos": list(P.ANGULOS_COLUNAS), "diametro": P.DIAMETRO_COLUNA},
        "fairleads": fairleads(),
        "ancoras": ancoras(),
        "linha": {"comprimento": P.COMPRIMENTO_LINHA, "peso_n_m": P.PESO_LINHA, "t_limite_kn": P.T_LIMITE},
        "lastro": {"repouso": list(P.LASTRO_REPOUSO), "limites": list(P.LASTRO_LIMITES)},
        "rotor": {"diametro": P.DIAMETRO, "altura_cubo": P.ALTURA_CUBO,
                  "razao_multiplicadora": P.RAZAO_MULTIPLICADORA},
        "cabos": {"nomes": list(P.CABOS), "pontas": {"T1-T2": ["T1", "T2"], "T2-T3": ["T2", "T3"],
                                                     "exportacao": ["T3", None]},
                  "exportacao_para": [0.0, -1.0], "p_nominal_kw": dict(P.P_NOMINAL_CABO)},
        "adcp": {"posicao": list(POSICAO_ADCP), "profundidades": list(P.PROFUNDIDADES_ADCP)},
        "p_nominal_kw": P.P_NOMINAL,
        "estados": E.ESTADOS,
        "alarmes": E.ALARMES,
        "campos": E.CAMPOS,
        "tags": {m: list(t) for m, t in E.TAGS.items()},
        "modelos": modelos(),
        "cenarios": cenarios.descrever(),
    }
