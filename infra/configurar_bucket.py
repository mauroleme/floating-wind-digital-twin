"""Põe a retenção do bucket em 30 dias (PLANO §4), para a base não crescer sem limite. Idempotente.

    python infra\\configurar_bucket.py

Usa o INFLUX_OPERATOR_TOKEN das credenciais: o token do bucket só lê e escreve dados. Os pontos com
mais de 30 dias passam a ser apagados pelo InfluxDB (grupos de shards de 1 dia).
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gerador.escrita import ler_credenciais  # noqa: E402

RETENCAO = 30 * 86400
GRUPO_SHARDS = 86400


def pedido(c, metodo, caminho, corpo=None):
    req = urllib.request.Request(c["INFLUX_URL"] + caminho, method=metodo,
                                 data=None if corpo is None else json.dumps(corpo).encode())
    req.add_header("Authorization", "Token " + c["INFLUX_OPERATOR_TOKEN"])
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


def regras(b):
    return [(r.get("everySeconds"), r.get("shardGroupDurationSeconds")) for r in b.get("retentionRules", [])]


def main():
    c = ler_credenciais()
    q = urllib.parse.urlencode({"name": c["INFLUX_BUCKET"], "org": c["INFLUX_ORG"]})
    b = pedido(c, "GET", f"/api/v2/buckets?{q}")["buckets"][0]
    print(f"bucket {b['name']} ({b['id']}): antes {regras(b)}")
    if regras(b) != [(RETENCAO, GRUPO_SHARDS)]:
        b = pedido(c, "PATCH", f"/api/v2/buckets/{b['id']}", {"retentionRules": [
            {"type": "expire", "everySeconds": RETENCAO, "shardGroupDurationSeconds": GRUPO_SHARDS}]})
    print(f"bucket {b['name']} ({b['id']}): agora {regras(b)}  (30 dias = {RETENCAO} s)")


if __name__ == "__main__":
    main()
