"""Corre o parque em tempo real e escreve no InfluxDB uma amostra por segundo (PLANO §1 e §4).

    python -m gerador [--preencher-horas H] [--semente N] [--segundos S] [--prefixo P] [--sem-escrita]

Continuidade: o estado completo da simulação (incluindo o gerador aleatório) é gravado a cada 60 s e
ao parar, em <raiz>\\estado\\gerador_estado.pkl. Ao arrancar, se esse estado tiver menos de
max(H, 10 min) e os parâmetros não tiverem mudado, a simulação continua dele: os segundos que reescreve
saem iguais aos que já estão na base e as séries não dão saltos. Senão, começa um estado novo (simula
30 min em silêncio para os osciladores e as temperaturas assentarem) e, com --preencher-horas, escreve
as últimas H horas a partir do último ponto da base, sem reescrever dados existentes.

Depois segue o relógio; se se atrasar (o computador suspendeu, por exemplo), recupera os segundos em falta.
Para parar de forma limpa, criar <raiz>\\estado\\gerador.parar (é o que faz infra\\parar.ps1).
O estado do processo vai para <raiz>\\estado\\gerador.json a cada 10 s.

Cenários (PLANO §3.3, cenarios.py): o gerador relê <raiz>\\estado\\cenario.json (cenario_<prefixo>.json
com --prefixo) sempre que muda, e diz no gerador.json o que está a aplicar. Sem prefixo, com
--semente ou --sem-escrita, não lê pedidos: a simulação fica reprodutível.
"""
import argparse
import hashlib
import json
import logging
import os
import pickle
import sys
import time
from datetime import datetime, timezone

from . import cenarios
from . import parametros as P
from .escrita import RAIZ, Escritor, ler_credenciais
from .parque import Parque

AQUECIMENTO = 1800
VERSAO_ESTADO = 1          # subir quando a estrutura das classes mudar de forma incompatível
log = logging.getLogger("gerador")


def assinatura_parametros():
    valores = sorted((k, repr(v)) for k, v in vars(P).items() if k.isupper())
    return hashlib.sha1(repr(valores).encode()).hexdigest()


def guardar_estado(pq, caminho):
    tmp = caminho.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        pickle.dump({"versao": VERSAO_ESTADO, "parametros": assinatura_parametros(), "parque": pq}, f,
                    protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, caminho)


def carregar_estado(caminho, agora, idade_maxima):
    """O Parque gravado, se servir para continuar; senão None (e diz porquê)."""
    if not caminho.exists():
        return None, "não há estado gravado"
    try:
        with open(caminho, "rb") as f:
            d = pickle.load(f)
    except Exception as e:                              # ficheiro de outra versão ou cortado a meio
        return None, f"estado gravado ilegível ({e.__class__.__name__})"
    if d.get("versao") != VERSAO_ESTADO or d.get("parametros") != assinatura_parametros():
        return None, "o estado gravado é de outra versão ou de outros parâmetros"
    pq = d["parque"]
    if not 0 <= agora - pq.t <= idade_maxima:
        return None, f"o estado gravado tem {agora - pq.t:.0f} s (máximo {idade_maxima:.0f})"
    return pq, f"continua do estado gravado de {_iso(pq.t)} ({agora - pq.t:.0f} s atrás)"


def _gravar_json(caminho, dados):
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, caminho)


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds")


class PedidoCenario:
    """Segue o ficheiro do pedido de cenário: relê-o quando a data de modificação muda."""

    def __init__(self, caminho):
        self.caminho = caminho
        self.marca = None

    def novo(self):
        """A lista de cenários se o ficheiro mudou desde a última vez; senão None."""
        try:
            marca = self.caminho.stat().st_mtime_ns
        except OSError:
            marca = 0
        if marca == self.marca:
            return None
        try:
            lista = cenarios.de_json(self.caminho.read_text(encoding="utf-8")) if marca else []
        except FileNotFoundError:
            lista = []
        except OSError:                                 # a API a substituí-lo nesse instante: tenta no segundo seguinte
            return None
        self.marca = marca
        return lista


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m gerador", description=__doc__.split("\n")[0])
    ap.add_argument("--preencher-horas", type=float, default=0.0, help="escrever primeiro as últimas H horas")
    ap.add_argument("--semente", type=int, default=None, help="semente aleatória (reprodutível; ignora o estado gravado)")
    ap.add_argument("--segundos", type=float, default=None, help="parar ao fim de S segundos de relógio (testes)")
    ap.add_argument("--prefixo", default="", help="prefixo dos measurements (testes; não usa o estado gravado)")
    ap.add_argument("--sem-escrita", action="store_true", help="simular sem escrever na base")
    a = ap.parse_args(argv)
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    pasta = RAIZ / "estado"
    pasta.mkdir(parents=True, exist_ok=True)
    servico = not a.prefixo and a.semente is None and not a.sem_escrita   # só o gerador em serviço grava o estado
    nome = "gerador" if not a.prefixo else f"gerador_{a.prefixo}"
    parar, estado = pasta / f"{nome}.parar", pasta / f"{nome}.json"
    gravado = pasta / "gerador_estado.pkl"
    parar.unlink(missing_ok=True)

    esc = None if a.sem_escrita else Escritor(ler_credenciais(), a.prefixo)
    agora = int(time.time())
    pq = None
    if servico:
        pq, motivo = carregar_estado(gravado, agora, max(a.preencher_horas * 3600, 600))
        log.info(motivo)
    if pq is None:
        inicio = agora
        if a.preencher_horas > 0:
            inicio = agora - int(a.preencher_horas * 3600)
            if esc is not None:
                try:
                    ultimo = esc.ultimo_instante(a.preencher_horas + 1)
                except Exception as e:                  # base em baixo: preenche tudo e a escrita tenta de novo
                    log.warning("não consegui ler o último ponto (%s); preencho o intervalo todo", e)
                    ultimo = None
                if ultimo is not None:
                    inicio = max(inicio, ultimo + 1)
        pq = Parque(inicio - AQUECIMENTO - 1, a.semente)
        for _ in range(AQUECIMENTO):
            pq.passo()
    log.info("a escrever desde %s (%d s até agora); massa da plataforma %.3g kg", _iso(pq.t + 1), agora - pq.t, pq.plat.massa)

    # pedidos de cenário: só o gerador em serviço e os dos testes (com prefixo) os leem
    pedido = None
    if servico or a.prefixo:
        pedido = PedidoCenario(pasta / ("cenario.json" if not a.prefixo else f"cenario_{a.prefixo}.json"))
    pq.cenarios = ()

    def resumo_cenario():
        r = cenarios.resumo(pq.cenarios, pq.t)
        if r is not None:
            r["vento_medio"] = round(pq.met.v10, 2)        # o que o gerador está de facto a usar
            r["hs"] = round(pq.met.hs, 2)
        return r

    fim = time.time() + a.segundos if a.segundos else None
    escritos, t_estado, t_resumo, t_gravado, arranque = 0, 0.0, 0.0, time.time(), time.time()
    try:
        while True:
            novos = pedido.novo() if pedido else None
            if novos is not None:
                pq.cenarios = novos
                r = cenarios.resumo(novos)
                log.info("cenário: %s", f"{r['rotulo']} ({r['fase']}, até {_iso(r['fim'])})" if r else "normal")
                t_estado = 0.0                              # escreve já o gerador.json, com o cenário novo
            alvo = int(time.time())
            while pq.t < alvo:                          # preenchimento e recuperação de atrasos
                amostra = pq.passo()
                if esc is not None:
                    esc.escrever(amostra, pq.t)
                escritos += 1
            relogio = time.time()
            if servico and relogio - t_gravado >= 60:
                t_gravado = relogio
                guardar_estado(pq, gravado)
            if relogio - t_estado >= 10:
                t_estado = relogio
                _gravar_json(estado, {
                    "pid": os.getpid(), "arranque": _iso(arranque), "ultimo_instante": _iso(pq.t),
                    "atraso_s": round(relogio - pq.t, 1), "escritos": escritos,
                    "erros_escrita": esc.erros if esc else 0, "semente": a.semente, "prefixo": a.prefixo,
                    "cenario": resumo_cenario(),
                })
            if relogio - t_resumo >= 60:
                t_resumo = relogio
                m = pq.met
                log.info("P %.1f MW | vento %.1f m/s de %03.0f° | Hs %.1f m | estados %s | escritos %d | erros %d",
                         pq.tur.p.sum() / 1e3, m.v10, m.dir10, m.hs, list(map(int, pq.tur.estado)), escritos,
                         esc.erros if esc else 0)
            if parar.exists() or (fim is not None and relogio >= fim):
                break
            time.sleep(max(0.0, alvo + 1.02 - time.time()))
    except KeyboardInterrupt:
        pass
    finally:
        if esc is not None:
            esc.fechar()
        if servico:
            guardar_estado(pq, gravado)
        parar.unlink(missing_ok=True)
        log.info("parado: %d amostras escritas, %d erros de escrita", escritos, esc.erros if esc else 0)


if __name__ == "__main__":
    main()
