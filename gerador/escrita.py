"""Escrita no InfluxDB (line protocol, precisão de segundos) e leitura das credenciais.

A pasta de trabalho (estado do gerador, pedidos de cenário, credenciais) é a variável de ambiente
PARQUE3D_RAIZ, ou ~/parque3d (%USERPROFILE%\\parque3d no Windows) se não estiver definida.

A ligação ao InfluxDB vem de <raiz>/segredos/credenciais.env (linhas CHAVE=valor), se existir, e das
variáveis de ambiente com o mesmo nome, que têm prioridade: INFLUX_URL, INFLUX_ORG, INFLUX_BUCKET e
INFLUX_TOKEN. Sem nenhuma das duas, usa os valores por omissão (InfluxDB local, sem token).
"""
import logging
import math
import os
from pathlib import Path

import numpy as np
from influxdb_client import InfluxDBClient, WriteOptions
from influxdb_client.domain.write_precision import WritePrecision

RAIZ = Path(os.environ.get("PARQUE3D_RAIZ", Path.home() / "parque3d"))
CREDENCIAIS = RAIZ / "segredos" / "credenciais.env"
MEDIDAS = ("metoceano", "turbina", "plataforma", "amarracao", "corrente_perfil", "cabo", "parque")
log = logging.getLogger("gerador")


PADRAO = {"INFLUX_URL": "http://127.0.0.1:8086", "INFLUX_ORG": "demo", "INFLUX_BUCKET": "parque_eolico",
          "INFLUX_TOKEN": ""}


def ler_credenciais(caminho=CREDENCIAIS):
    """Os valores por omissão, por cima o ficheiro (se existir) e por cima as variáveis de ambiente."""
    out = dict(PADRAO)
    p = Path(caminho)
    if p.is_file():
        for linha in p.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                k, v = linha.split("=", 1)
                out[k.strip()] = v.strip()
    for k in PADRAO:
        if os.environ.get(k):
            out[k] = os.environ[k]
    return out


def _valor(v):
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return f"{int(v)}i"
    v = float(v)
    if not math.isfinite(v):
        raise ValueError(f"valor não finito: {v}")
    return f"{v:.6g}"


def linhas(amostra, t_s, prefixo=""):
    """Line protocol de uma amostra (lista de (measurement, tags, campos)) no instante t_s (s, UTC)."""
    for medida, tags, campos in amostra:
        etiquetas = "".join(f",{k}={v}" for k, v in sorted(tags.items()))
        valores = ",".join(f"{k}={_valor(v)}" for k, v in campos.items())
        yield f"{prefixo}{medida}{etiquetas} {valores} {int(t_s)}"


class Escritor:
    def __init__(self, cred, prefixo=""):
        self.bucket, self.org, self.prefixo = cred["INFLUX_BUCKET"], cred["INFLUX_ORG"], prefixo
        self.cliente = InfluxDBClient(url=cred["INFLUX_URL"], token=cred["INFLUX_TOKEN"], org=self.org, timeout=30_000)
        self.erros = 0
        self.api = self.cliente.write_api(
            write_options=WriteOptions(batch_size=5000, flush_interval=1000, jitter_interval=0,
                                       retry_interval=2000, max_retries=5, max_retry_delay=30_000),
            error_callback=self._erro)

    def _erro(self, _conf, _dados, excecao):
        self.erros += 1
        log.error("escrita falhou: %s", excecao)

    def escrever(self, amostra, t_s):
        self.api.write(bucket=self.bucket, org=self.org, record=list(linhas(amostra, t_s, self.prefixo)),
                       write_precision=WritePrecision.S)

    def ultimo_instante(self, horas):
        """Instante (s) do último ponto do parque nas últimas `horas`, ou None."""
        q = (f'from(bucket: "{self.bucket}") |> range(start: -{int(math.ceil(horas))}h) '
             f'|> filter(fn: (r) => r._measurement == "{self.prefixo}parque" and r._field == "p_total") |> last()')
        for tabela in self.cliente.query_api().query(q, org=self.org):
            for r in tabela.records:
                return int(r.get_time().timestamp())
        return None

    def fechar(self):
        self.api.close()
        self.cliente.close()
