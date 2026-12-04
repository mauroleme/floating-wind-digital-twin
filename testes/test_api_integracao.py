"""A API contra a base real (com o gerador em serviço) e o serviço em 0.0.0.0:8200."""
import json
import socket
import time
import urllib.request

import pytest

pytestmark = pytest.mark.integracao


def _json(url):
    with urllib.request.urlopen(url, timeout=15) as r:
        return r.status, json.load(r)


def test_estado_tem_os_130_campos_e_e_recente(api_real):
    s, e = _json(api_real + "api/estado")
    assert s == 200 and e["completo"]
    assert e["idade_s"] < 15, "o último segundo completo é velho: o gerador está a correr?"
    assert e["turbina"]["T2"]["estado"] in range(5)
    assert 0 < e["amarracao"]["T1"]["1"]["tensao"] < 5000


def test_estado_avanca_um_segundo_de_cada_vez(api_real):
    t0 = _json(api_real + "api/estado")[1]["t"]
    time.sleep(2.2)
    t1 = _json(api_real + "api/estado")[1]["t"]
    assert 1 <= t1 - t0 <= 4


def test_historico_das_ultimas_6_horas(api_real):
    s, h = _json(api_real + "api/historico?medida=amarracao&campo=tensao&turbina=T3&linha=1&horas=6&pontos=240")
    assert s == 200 and len(h["t"]) >= 200 and h["janela_s"] == 90
    assert h["t"] == sorted(h["t"]) and all(v > 0 for v in h["v"])
    s, h = _json(api_real + "api/historico?medida=metoceano&campo=dir_vento&horas=1")
    assert s == 200 and all(0 <= v < 360 for v in h["v"])                 # ângulos: último valor, não a média


def test_saude(api_real):
    s, d = _json(api_real + "api/saude")
    assert s == 200 and d["ok"] and d["base"]["ok"] and d["gerador"]["ok"] and d["dados"]["idade_s"] < 15


def test_servico_na_porta_8200_responde_na_rede():
    """O serviço arrancado por infra/arrancar.ps1, pelo endereço desta máquina na rede (como outro computador o vê)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))                           # UDP não envia nada: só escolhe a interface de saída
        ip = s.getsockname()[0]
    s, d = _json(f"http://{ip}:8200/api/saude")
    assert s == 200 and d["ok"]
    with urllib.request.urlopen(f"http://{ip}:8200/", timeout=15) as r:
        assert b"importmap" in r.read()
