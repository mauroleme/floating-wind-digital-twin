"""Leitura do InfluxDB para a API: o último segundo completo, as séries reduzidas e a saúde.

Os pedidos chegam já validados contra o esquema (`esquema.py`): nada do que o browser manda entra
no Flux sem estar numa lista fechada.
"""
import json
import threading
import time
from datetime import datetime, timezone

from influxdb_client import InfluxDBClient

from gerador.escrita import RAIZ, ler_credenciais

from . import esquema as E

CACHE_ESTADO_S = 0.5            # vários browsers a pedir 1×/s não multiplicam as consultas
JANELA_ULTIMO = "2m"            # até onde se procura o último segundo escrito


class SemDados(Exception):
    pass


def _epoch(dt):
    return int(dt.replace(tzinfo=dt.tzinfo or timezone.utc).timestamp())


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def montar_estado(registos):
    """Agrupa registos (t, medida, tags, campo, valor) pelo segundo e devolve o mais recente que
    tem os 130 campos; se nenhum estiver completo, o mais recente, marcado como incompleto."""
    por_t = {}
    for t, medida, tags, campo, valor in registos:
        if medida not in E.CAMPOS or campo not in E.CAMPOS[medida]:
            continue
        por_t.setdefault(t, []).append((medida, tags, campo, valor))
    if not por_t:
        raise SemDados("nenhum dado no intervalo")
    completos = [t for t, v in por_t.items() if len(v) >= E.N_CAMPOS]
    t = max(completos) if completos else max(por_t)
    out = {"t": t, "iso": _iso(t), "completo": bool(completos)}
    for medida, tags, campo, valor in por_t[t]:
        nomes = E.TAGS[medida]
        alvo = out.setdefault(medida, {})
        for n in nomes:
            alvo = alvo.setdefault(str(tags.get(n)), {})
        if E.CAMPOS[medida][campo]["tipo"] in ("int", "estado"):
            valor = int(valor)
        alvo[campo] = valor
    return out


class Base:
    def __init__(self, cred=None):
        self.cred = cred or ler_credenciais()
        self.bucket, self.org = self.cred["INFLUX_BUCKET"], self.cred["INFLUX_ORG"]
        self.cliente = InfluxDBClient(url=self.cred["INFLUX_URL"], token=self.cred["INFLUX_TOKEN"],
                                      org=self.org, timeout=10_000)
        self._lock = threading.Lock()
        self._cache = (0.0, None)

    def fechar(self):
        self.cliente.close()

    def _consulta(self, flux):
        return self.cliente.query_api().query(flux, org=self.org)

    # ------------------------------------------------------------------ estado
    def ultimo_instante(self):
        q = (f'from(bucket: "{self.bucket}") |> range(start: -{JANELA_ULTIMO}) '
             '|> filter(fn: (r) => r._measurement == "parque" and r._field == "p_total") |> last()')
        for tabela in self._consulta(q):
            for r in tabela.records:
                return _epoch(r.get_time())
        return None

    def _ler_estado(self):
        t = self.ultimo_instante()
        if t is None:
            raise SemDados(f"sem dados nos últimos {JANELA_ULTIMO} (o gerador está a correr?)")
        medidas = ", ".join(f'"{m}"' for m in E.MEDIDAS)
        q = (f'from(bucket: "{self.bucket}") |> range(start: {t - 1}, stop: {t + 1}) '
             f'|> filter(fn: (r) => contains(value: r._measurement, set: [{medidas}]))')
        regs = []
        for tabela in self._consulta(q):
            for r in tabela.records:
                v = r.values
                medida = v["_measurement"]
                tags = {n: v.get(n) for n in E.TAGS.get(medida, ())}
                regs.append((_epoch(r.get_time()), medida, tags, v["_field"], r.get_value()))
        return montar_estado(regs)

    def estado(self):
        with self._lock:
            quando, valor = self._cache
            agora = time.time()
            if valor is None or agora - quando > CACHE_ESTADO_S:
                valor = self._ler_estado()
                self._cache = (agora, valor)
        return dict(valor, idade_s=round(time.time() - valor["t"], 1))

    # ------------------------------------------------------------------ histórico
    def historico(self, medida, campo, tags, horas, pontos=300):
        """Série reduzida a ~`pontos` janelas. Argumentos já validados por validar_historico()."""
        segundos = int(round(horas * 3600))
        janela = max(1, segundos // pontos)
        tipo = E.CAMPOS[medida][campo]["tipo"]
        fn = {"num": "mean", "ang": "last", "int": "max", "estado": "last"}[tipo]
        filtro = " and ".join([f'r._measurement == "{medida}"', f'r._field == "{campo}"']
                              + [f'r.{k} == "{v}"' for k, v in sorted(tags.items())])
        q = (f'from(bucket: "{self.bucket}") |> range(start: -{segundos}s) |> filter(fn: (r) => {filtro}) '
             f'|> aggregateWindow(every: {janela}s, fn: {fn}, createEmpty: false) '
             '|> keep(columns: ["_time", "_value"])')
        ts, vs = [], []
        for tabela in self._consulta(q):
            for r in tabela.records:
                ts.append(_epoch(r.get_time()))
                vs.append(r.get_value())
        ordem = sorted(range(len(ts)), key=ts.__getitem__)
        return {"medida": medida, "campo": campo, "tags": tags, "horas": horas, "janela_s": janela,
                "t": [ts[i] for i in ordem], "v": [vs[i] for i in ordem]}

    # ------------------------------------------------------------------ saúde
    def saude(self):
        out = {"ok": True, "simulado": True}
        try:
            base_ok = bool(self.cliente.ping())
        except Exception as e:                       # noqa: BLE001 - a saúde nunca rebenta
            base_ok, out["base_erro"] = False, e.__class__.__name__
        out["base"] = {"ok": base_ok}
        if base_ok:
            try:
                t = self.ultimo_instante()
                out["dados"] = {"ok": t is not None and time.time() - t < 30,
                                "ultimo": _iso(t) if t else None,
                                "idade_s": round(time.time() - t, 1) if t else None}
            except Exception as e:                   # noqa: BLE001
                out["dados"] = {"ok": False, "erro": e.__class__.__name__}
        else:
            out["dados"] = {"ok": False}
        out["gerador"] = ler_estado_gerador()
        out["ok"] = out["base"]["ok"] and out["dados"]["ok"] and out["gerador"]["ok"]
        return out


def ler_estado_gerador(pasta=None):
    """O que o gerador escreve a cada 10 s em <raiz>/estado/gerador.json (sem segredos)."""
    caminho = (pasta or RAIZ / "estado") / "gerador.json"
    if not caminho.exists():
        return {"ok": False, "erro": "não há estado do gerador"}
    idade = time.time() - caminho.stat().st_mtime
    try:
        d = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"ok": False, "erro": e.__class__.__name__}
    return {"ok": idade < 30 and d.get("erros_escrita", 0) == 0, "estado_ha_s": round(idade, 1),
            "ultimo_instante": d.get("ultimo_instante"), "atraso_s": d.get("atraso_s"),
            "erros_escrita": d.get("erros_escrita"), "arranque": d.get("arranque"), "cenario": d.get("cenario")}


def validar_historico(medida, campo, horas, pontos, tags):
    """Devolve (medida, campo, tags, horas, pontos) válidos ou levanta ValueError com a razão."""
    if medida not in E.CAMPOS:
        raise ValueError(f"medida desconhecida: {medida!r}")
    if campo not in E.CAMPOS[medida]:
        raise ValueError(f"campo desconhecido em {medida}: {campo!r}")
    if not 0.01 <= horas <= 24 * 30:
        raise ValueError("horas fora de 0,01–720")
    if not 10 <= pontos <= 2000:
        raise ValueError("pontos fora de 10–2000")
    precisa = E.TAGS[medida]
    dados = {k: v for k, v in tags.items() if v is not None}
    for k in dados:
        if k not in precisa:
            raise ValueError(f"{medida} não tem a etiqueta {k!r}")
    for k in precisa:
        if k not in dados:
            raise ValueError(f"{medida} precisa de {k}")
        if dados[k] not in E.VALORES_TAGS[k]:
            raise ValueError(f"{k} inválido: {dados[k]!r}")
    return medida, campo, dados, float(horas), int(pontos)
