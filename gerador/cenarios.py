"""Cenários para a apresentação (PLANO §3.3): forçam o metoceano, ou param a T2, durante N minutos e
depois voltam ao normal.

O pedido chega pela API, que o escreve em <raiz>/estado/cenario.json; o gerador relê esse ficheiro
sempre que muda. O ficheiro guarda o cenário atual e os anteriores que ainda estão a sair, cada um com
o início e o fim em segundos desde 1970. O gerador não guarda nada do cenário no seu estado: refaz tudo
a partir do ficheiro, por isso um reinício a meio continua igual.

Como se força: o valor natural, que continua a evoluir por baixo, mistura-se com o alvo do cenário com
um peso que sobe em RAMPA_ENTRADA segundos, fica em 1 até ao fim e desce em RAMPA_SAIDA segundos. Os
cenários do ficheiro aplicam-se pela ordem: quando um substitui outro, o anterior sai enquanto o novo
entra, sem saltos. Só se forçam as grandezas «de fundo» (vento médio, mar de vento e ondulação); as
rajadas, a direção, a corrente e tudo o que as turbinas e as plataformas fazem continuam a sair da
simulação.

Os valores dos cenários não estão em parametros.py de propósito: mudá-los não invalida o estado
gravado do gerador (que é assinado pelos parâmetros), e não são parâmetros do parque.
"""
import json
import math
import os
import time
from dataclasses import dataclass

import numpy as np

from . import parametros as P

RAMPA_ENTRADA = 60.0            # s até o cenário estar todo aplicado
RAMPA_SAIDA = 120.0             # s, depois do fim, até voltar ao normal
MINUTOS = (1.0, 120.0)          # duração que a API aceita
MINUTOS_PADRAO = 10.0
NORMAL = "normal"               # o pedido que acaba o cenário atual (com a rampa de saída)
MAXIMO_NO_FICHEIRO = 4


def hs_mar_de_vento(v_cubo):
    """Hs do mar de vento totalmente desenvolvido para um vento à altura do cubo (como no metoceano)."""
    u10 = v_cubo / (P.ALTURA_CUBO / 10.0) ** P.ALFA_PERFIL
    return P.HS_COEF * u10 ** 2


# metoceano: v10 = vento médio à altura do cubo (m/s); hs_vento e hs_ondulacao = Hs das duas partes do mar
CENARIOS = {
    "nominal": {
        "rotulo": "Vento nominal",
        "descricao": "vento de 14 m/s, acima do nominal: as três turbinas à potência nominal",
        "metoceano": {"v10": 14.0, "hs_vento": hs_mar_de_vento(14.0)},
    },
    "tempestade": {
        "rotulo": "Tempestade",
        "descricao": "vento de 34 m/s e ondas de 8 m: as turbinas param por vento forte e as amarrações "
                     "chegam perto do limite",
        "metoceano": {"v10": 34.0, "hs_vento": 7.6, "hs_ondulacao": 2.5},
        # o vento chega em 1,5 min (as rajadas cortam as turbinas ao fim de ~1–2 min); o mar cresce em 4 min,
        # mais devagar que o período do surge (100 s): em degrau, a plataforma passava do ponto e as
        # linhas ficavam esticadas (catenária inextensível ⇒ picos de 29 MN na simulação de calibração)
        "rampas": {"v10": (90.0, 120.0), "hs_vento": (240.0, 180.0), "hs_ondulacao": (240.0, 180.0)},
    },
    "calmaria": {
        "rotulo": "Calmaria",
        "descricao": "vento de 1,5 m/s e mar quase chão: as turbinas param à espera de vento",
        "metoceano": {"v10": 1.5, "hs_vento": 0.1, "hs_ondulacao": 0.4},
    },
    "manutencao_T2": {
        "rotulo": "Manutenção da T2",
        "descricao": "a T2 pára para manutenção (pás em bandeira, rotor travado); o tempo segue normal",
        "manutencao": "T2",
    },
}


def _suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


@dataclass(frozen=True)
class Cenario:
    nome: str
    inicio: float
    fim: float

    @property
    def definicao(self):
        return CENARIOS[self.nome]

    def rampas(self, chave=None):
        """(entrada, saída) em s para uma grandeza; sem chave, as mais longas do cenário."""
        d = self.definicao
        if "metoceano" not in d:
            return 0.0, 0.0                         # a manutenção começa e acaba no instante
        r = d.get("rampas", {})
        if chave is not None:
            return r.get(chave, (RAMPA_ENTRADA, RAMPA_SAIDA))
        todas = [r.get(k, (RAMPA_ENTRADA, RAMPA_SAIDA)) for k in d["metoceano"]]
        return max(e for e, _ in todas), max(s for _, s in todas)

    def peso(self, t, chave=None):
        """0 antes do início, sobe na rampa de entrada, 1 até ao fim, desce na rampa de saída."""
        if t < self.inicio:
            return 0.0
        entrada, saida = self.rampas(chave)
        subida = _suave((t - self.inicio) / entrada) if entrada > 0 else 1.0
        if t <= self.fim:
            return subida
        descida = 1.0 - _suave((t - self.fim) / saida) if saida > 0 else 0.0
        return min(subida, descida)

    def acabou(self, t):
        return t >= self.fim + self.rampas()[1]

    def para_json(self):
        return {"nome": self.nome, "inicio": self.inicio, "fim": self.fim}


# ---------------------------------------------------------------------- ficheiro do pedido
def de_json(texto):
    """Os cenários de um texto do ficheiro (lista, pela ordem em que se aplicam); [] se não servir."""
    try:
        d = json.loads(texto)
        out = []
        for c in d.get("cenarios", []):
            if c["nome"] in CENARIOS:
                out.append(Cenario(c["nome"], float(c["inicio"]), float(c["fim"])))
        return out
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


def ler(caminho):
    """Os cenários do ficheiro; [] se não houver ou não servir."""
    try:
        return de_json(caminho.read_text(encoding="utf-8"))
    except OSError:
        return []


def _gravar(caminho, cenarios):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cenarios": [c.para_json() for c in cenarios]}, indent=1), encoding="utf-8")
    for tentativa in range(20):                 # no Windows, falha se o gerador estiver a ler nesse instante
        try:
            os.replace(tmp, caminho)
            return
        except PermissionError:
            if tentativa == 19:
                raise
            time.sleep(0.05)


def pedir(caminho, nome, minutos=MINUTOS_PADRAO, agora=None):
    """Ativa um cenário (ou acaba o atual, com nome = NORMAL) e grava o ficheiro. Devolve a lista nova.

    Levanta ValueError se o nome ou os minutos não servirem."""
    if nome != NORMAL and nome not in CENARIOS:
        raise ValueError(f"cenário desconhecido: {nome!r} (há {', '.join(CENARIOS)} e {NORMAL})")
    minutos = float(minutos)
    if not (math.isfinite(minutos) and MINUTOS[0] <= minutos <= MINUTOS[1]):
        raise ValueError(f"minutos fora de {MINUTOS[0]:g}–{MINUTOS[1]:g}")
    agora = time.time() if agora is None else float(agora)
    # os que estavam ativos acabam agora (saem com a rampa); os que já saíram esquecem-se
    lista = [Cenario(c.nome, c.inicio, min(c.fim, agora)) for c in ler(caminho) if not c.acabou(agora)]
    if nome != NORMAL:
        lista.append(Cenario(nome, agora, agora + 60.0 * minutos))
    lista = lista[-MAXIMO_NO_FICHEIRO:]
    _gravar(caminho, lista)
    return lista


def resumo(cenarios, agora=None):
    """O cenário que se vê agora (o último do ficheiro, se ainda não tiver saído), para a API e a página."""
    agora = time.time() if agora is None else float(agora)
    if not cenarios or cenarios[-1].acabou(agora):
        return None
    c = cenarios[-1]
    if agora >= c.fim:
        fase = "a sair"
    elif agora < c.inicio + c.rampas()[0]:
        fase = "a entrar"
    else:
        fase = "ativo"
    return {"nome": c.nome, "rotulo": c.definicao["rotulo"], "fase": fase, "inicio": c.inicio, "fim": c.fim,
            "restante_s": round(max(0.0, c.fim - agora), 1), "peso": round(c.peso(agora), 3)}


# ---------------------------------------------------------------------- aplicar à simulação
def aplicar(parque, cenarios, t):
    """Antes de cada passo: diz ao metoceano o que forçar e aos eventos que turbina está parada."""
    forcar = []
    parada = np.zeros(len(P.TURBINAS))
    for c in cenarios:
        d = c.definicao
        for chave, alvo in d.get("metoceano", {}).items():
            w = c.peso(t, chave)
            if w > 0:
                forcar.append((chave, alvo, w))
        if "manutencao" in d and c.inicio <= t < c.fim:
            i = P.TURBINAS.index(d["manutencao"])
            parada[i] = max(parada[i], c.fim)
    parque.met.forcamento = forcar or None
    parque.eventos.manutencao_forcada = parada if parada.any() else None


def descrever():
    """A lista para a página (/api/config)."""
    return {"disponiveis": [{"nome": n, "rotulo": d["rotulo"], "descricao": d["descricao"]}
                            for n, d in CENARIOS.items()],
            "minutos": list(MINUTOS), "minutos_padrao": MINUTOS_PADRAO,
            "rampa_entrada_s": RAMPA_ENTRADA, "rampa_saida_s": RAMPA_SAIDA}
