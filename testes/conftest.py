import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


APP = Path(__file__).resolve().parents[1]


def pytest_configure(config):
    config.addinivalue_line("markers", "integracao: precisa do InfluxDB, do Grafana e do gerador em serviço")


@pytest.fixture(scope="session")
def servidor_estatico():
    """`python -m http.server` na raiz do repositório, sem API: é assim que o GitHub Pages serve as páginas."""
    import subprocess
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(porta), "--bind", "127.0.0.1"], cwd=APP,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{porta}/"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "index.html", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield url
    p.terminate()
    p.wait(10)


@pytest.fixture(scope="session")
def edge():
    """O Edge headless (WebGL por software), um para a sessão; cada teste abre as suas páginas."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True,
                              args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
        yield b
        b.close()


def servir(app):
    """Corre a app num uvicorn numa thread, numa porta livre de 127.0.0.1. Devolve (url, parar)."""
    import uvicorn
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning", access_log=False))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started, "o uvicorn não arrancou"

    def parar():
        srv.should_exit = True
        th.join(10)
    return f"http://127.0.0.1:{porta}/", parar


@pytest.fixture(scope="session")
def ficheiro_cenario_teste(tmp_path_factory):
    """Onde as APIs dos testes escrevem os pedidos de cenário: NUNCA o do gerador em serviço."""
    return tmp_path_factory.mktemp("cenario") / "cenario.json"


@pytest.fixture(scope="session")
def api_real(ficheiro_cenario_teste):
    """A API com a base real (para os testes de integração e da página); os cenários vão para um
    ficheiro temporário, que o gerador em serviço não lê."""
    from gerador.escrita import ler_credenciais
    try:
        urllib.request.urlopen(ler_credenciais()["INFLUX_URL"] + "/health", timeout=3)
    except OSError:
        pytest.skip("o InfluxDB não responde")
    from api.main import criar_app
    url, parar = servir(criar_app(ficheiro_cenario=ficheiro_cenario_teste))
    yield url
    parar()


class MarCalmo:
    """Mar sem ondas, para isolar a dinâmica das plataformas."""

    def cinematica(self, t):
        import numpy as np
        return np.zeros(3), np.zeros((3, 2)), np.zeros((3, 2))


@pytest.fixture
def mar_calmo():
    return MarCalmo()
