"""Grava os ficheiros estáticos que as páginas usam quando não há API (GitHub Pages, python -m http.server):

    python infra/gravar_dados.py [--minutos 20] [--semente 7]

- web/dados/config.json: o que a API dá em /api/config (api/config.py), tal e qual;
- web/dados/gravados/<cenário>.json: ~20 min de cada cenário (normal, vento nominal, tempestade e calmaria),
  uma amostra por segundo, com o gerador (gerador/) a correr em memória. Não escreve na base nem toca no
  gerador em serviço; com a mesma semente sai sempre igual.
- web/dados/gravados/indice.json: a lista dos cenários gravados.

Cada cenário começa com 30 min de tempo normal (os osciladores e as temperaturas assentam), depois liga o
cenário e espera que ele se estabeleça (a tempestade leva 4 min a crescer); só então grava. A página passa a
gravação em ciclo: para a volta não dar um salto, os últimos 30 s fundem-se com os 30 s que vieram antes do
início (no fim da volta, o valor é o do segundo anterior ao início).

Formato (pequeno, para o repositório): uma coluna por campo, com o valor × escala arredondado a inteiro e
guardado em diferenças sucessivas. A escala vem das casas decimais do esquema (api/esquema.py) mais uma.
"""
import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from api import config as C  # noqa: E402
from api import esquema as E  # noqa: E402
from gerador import cenarios  # noqa: E402
from gerador.parque import Parque  # noqa: E402

DESTINO = APP / "web" / "dados"
AQUECIMENTO_S = 1800
FUSAO_S = 30
INICIO = datetime(2026, 6, 21, 10, 30, tzinfo=timezone.utc)      # gravação a meio do dia (temperaturas, energia)
GRAVACOES = {   # nome: (rótulo, descrição, segundos para o cenário se estabelecer)
    "normal": ("Normal", "o tempo do próprio gerador: vento e mar a variar à volta da média", 0),
    "nominal": (cenarios.CENARIOS["nominal"]["rotulo"], cenarios.CENARIOS["nominal"]["descricao"], 600),
    "tempestade": (cenarios.CENARIOS["tempestade"]["rotulo"], cenarios.CENARIOS["tempestade"]["descricao"], 900),
    "calmaria": (cenarios.CENARIOS["calmaria"]["rotulo"], cenarios.CENARIOS["calmaria"]["descricao"], 600),
}


def colunas():
    """(medida, caminho das tags, campo, tipo, escala) de cada um dos 130 campos, pela ordem do esquema."""
    out = []
    for medida, tags in E.series():
        caminho = "/".join(tags[n] for n in E.TAGS[medida])
        for campo, d in E.CAMPOS[medida].items():
            escala = 1 if d["tipo"] in ("int", "estado") else round(10 ** (d["casas"] + 1) * d["fator"])
            out.append((medida, caminho, campo, d["tipo"], escala))
    return out


def valores(amostra):
    """{(medida, caminho, campo): valor} de uma amostra do gerador."""
    out = {}
    for medida, tags, campos in amostra:
        caminho = "/".join(str(tags[n]) for n in E.TAGS[medida])
        for campo, v in campos.items():
            out[(medida, caminho, campo)] = float(v)
    return out


def fundir(a, b, w, tipo):
    """Valor a caminho de b com peso w (0 → a, 1 → b)."""
    if tipo in ("int", "estado"):
        return b if w >= 0.5 else a
    if tipo == "ang":
        return (a + w * (((b - a + 540.0) % 360.0) - 180.0)) % 360.0
    return a + w * (b - a)


def gravar(nome, minutos, semente):
    rotulo, descricao, estabelecer = GRAVACOES[nome]
    t0 = INICIO.timestamp()
    pq = Parque(t0 - AQUECIMENTO_S - estabelecer - FUSAO_S - 1, semente)
    for _ in range(AQUECIMENTO_S):
        pq.passo()
    if nome != "normal":
        pq.cenarios = (cenarios.Cenario(nome, pq.t, pq.t + 10 ** 7),)
    for _ in range(estabelecer):
        pq.passo()
    antes = [valores(pq.passo()) for _ in range(FUSAO_S)]
    n = int(round(minutos * 60))
    serie = [valores(pq.passo()) for _ in range(n)]
    cols = colunas()
    for j in range(FUSAO_S):                       # os últimos 30 s vão dar ao segundo antes do início
        k = n - FUSAO_S + j
        w = (j + 1) / FUSAO_S
        w = w * w * (3 - 2 * w)
        serie[k] = {c[:3]: fundir(serie[k][c[:3]], antes[j][c[:3]], w, c[3]) for c in cols}
    dados = []
    for medida, caminho, campo, tipo, escala in cols:
        q = [int(round(s[(medida, caminho, campo)] * escala)) for s in serie]
        dados.append([medida, caminho, campo, escala, [q[0]] + [q[i] - q[i - 1] for i in range(1, n)]])
    return {"versao": 1, "nome": nome, "rotulo": rotulo, "descricao": descricao, "n": n, "dt_s": 1,
            "semente": semente, "inicio": datetime.fromtimestamp(t0, timezone.utc).isoformat(timespec="seconds"),
            "colunas": dados}


def resumo(g):
    """Médias de controlo (para o relatório e para os testes)."""
    def media(medida, caminho, campo):
        for m, c, k, escala, d in g["colunas"]:
            if (m, c, k) == (medida, caminho, campo):
                acc, soma = 0, 0
                for x in d:
                    acc += x
                    soma += acc
                return soma / len(d) / escala
        raise KeyError(campo)
    return {"vento": round(media("metoceano", "", "vento"), 2), "hs": round(media("metoceano", "", "hs"), 2),
            "p_mw": round(media("parque", "", "p_total") / 1000, 2)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--minutos", type=float, default=20.0)
    ap.add_argument("--semente", type=int, default=7)
    a = ap.parse_args(argv)
    pasta = DESTINO / "gravados"
    pasta.mkdir(parents=True, exist_ok=True)
    (DESTINO / "config.json").write_text(json.dumps(C.config(), ensure_ascii=False, separators=(",", ":")),
                                         encoding="utf-8")
    indice = []
    for nome in GRAVACOES:
        g = gravar(nome, a.minutos, a.semente)
        f = pasta / f"{nome}.json"
        f.write_text(json.dumps(g, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        r = resumo(g)
        indice.append({"nome": nome, "rotulo": g["rotulo"], "descricao": g["descricao"], "ficheiro": f"{nome}.json",
                       "n": g["n"], "bytes": f.stat().st_size, "medias": r})
        print(f"{nome}: {g['n']} s, {f.stat().st_size / 1e6:.2f} MB, médias {r}")
    (pasta / "indice.json").write_text(json.dumps({"versao": 1, "semente": a.semente, "minutos": a.minutos,
                                                   "cenarios": indice}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    total = sum(f.stat().st_size for f in DESTINO.rglob("*") if f.is_file())
    print(f"total em {DESTINO.relative_to(APP)}: {total / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
