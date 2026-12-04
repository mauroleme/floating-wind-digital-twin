"""Integração com o que está a correr nesta máquina: InfluxDB, Grafana e o gerador em serviço.

Saltam (skip) se o InfluxDB não responder. Não imprimem segredos.
"""
import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from gerador.escrita import MEDIDAS, RAIZ, ler_credenciais

APP = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.integracao


@pytest.fixture(scope="module")
def cred():
    c = ler_credenciais()
    try:
        urllib.request.urlopen(c["INFLUX_URL"] + "/health", timeout=3)
    except OSError:
        pytest.skip("o InfluxDB não responde")
    return c


@pytest.fixture(scope="module")
def cliente(cred):
    from influxdb_client import InfluxDBClient
    with InfluxDBClient(url=cred["INFLUX_URL"], token=cred["INFLUX_TOKEN"], org=cred["INFLUX_ORG"]) as c:
        yield c


def _contar(cliente, flux):
    return {r.values.get("_measurement", ""): r.get_value() for t in cliente.query_api().query(flux) for r in t.records}


def test_gerador_escreve_os_130_campos_por_segundo(cred, cliente):
    prefixo = "teste_"
    r = subprocess.run([sys.executable, "-m", "gerador", "--prefixo", prefixo, "--preencher-horas", "0.01",
                        "--segundos", "3", "--semente", "5"], cwd=APP, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    try:
        base = (f'from(bucket: "{cred["INFLUX_BUCKET"]}") |> range(start: -1h) '
                f'|> filter(fn: (r) => r._measurement =~ /^{prefixo}/)')
        por_medida = _contar(cliente, base + ' |> group(columns: ["_measurement"]) |> count()')
        instantes = _contar(cliente, base + ' |> filter(fn: (r) => r._measurement == "teste_parque" and '
                                            'r._field == "p_total") |> count()')[f"{prefixo}parque"]
        assert instantes >= 36                                         # 0,01 h de preenchimento
        assert set(por_medida) == {prefixo + m for m in MEDIDAS}
        assert sum(por_medida.values()) == 130 * instantes
    finally:
        agora = datetime.now(timezone.utc)
        for m in MEDIDAS:
            cliente.delete_api().delete(agora - timedelta(hours=2), agora + timedelta(minutes=1),
                                        f'_measurement="{prefixo}{m}"', bucket=cred["INFLUX_BUCKET"], org=cred["INFLUX_ORG"])


def test_retencao_de_30_dias(cred):
    q = urllib.parse.urlencode({"name": cred["INFLUX_BUCKET"], "org": cred["INFLUX_ORG"]})
    req = urllib.request.Request(f'{cred["INFLUX_URL"]}/api/v2/buckets?{q}',
                                 headers={"Authorization": "Token " + cred["INFLUX_OPERATOR_TOKEN"]})
    b = json.load(urllib.request.urlopen(req, timeout=10))["buckets"][0]
    assert [r["everySeconds"] for r in b["retentionRules"]] == [30 * 86400]


def test_gerador_em_servico_segue_o_relogio(cred, cliente):
    estado = json.loads((RAIZ / "estado" / "gerador.json").read_text(encoding="utf-8"))
    ultimo = datetime.fromisoformat(estado["ultimo_instante"])
    assert datetime.now(timezone.utc) - ultimo < timedelta(seconds=30), "o gerador não está a correr"
    assert estado["erros_escrita"] == 0
    n = _contar(cliente, f'from(bucket: "{cred["INFLUX_BUCKET"]}") |> range(start: -60s) '
                         '|> filter(fn: (r) => r._measurement == "parque" and r._field == "p_total") |> count()')
    assert n.get("parque", 0) >= 50                                    # ~1 por segundo


def _grafana(cred, caminho, corpo=None):
    auth = base64.b64encode(f'admin:{cred["GRAFANA_ADMIN_PASSWORD"]}'.encode()).decode()
    req = urllib.request.Request(cred["GRAFANA_URL"] + caminho, method="POST" if corpo else "GET",
                                 data=json.dumps(corpo).encode() if corpo else None,
                                 headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"erro_http": e.code, "corpo": e.read().decode(errors="replace")}


def test_painel_do_grafana_tem_dados_em_todos_os_graficos(cred):
    d = _grafana(cred, "/api/dashboards/uid/parque-eolico")
    assert d["meta"]["provisioned"]
    alvos = [(p["title"], t) for p in d["dashboard"]["panels"] for t in p.get("targets", [])]
    assert len(alvos) >= 30
    vazios = []
    for titulo, t in alvos:
        q = t["query"].replace("${turbina}", "T2")
        r = _grafana(cred, "/api/ds/query", {"from": "now-10m", "to": "now", "queries": [
            {"refId": "A", "datasource": t["datasource"], "query": q, "intervalMs": 2000, "maxDataPoints": 300}]})
        res = r.get("results", {}).get("A", {})
        linhas = sum(len(f["data"]["values"][0]) for f in res.get("frames", []) if f["data"]["values"])
        if res.get("error") or linhas == 0:
            vazios.append(f'{titulo}: {res.get("error") or r.get("corpo") or "sem dados"}')
    assert not vazios, "\n".join(vazios)
