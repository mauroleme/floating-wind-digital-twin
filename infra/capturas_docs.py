"""Capturas para a documentação (docs/imagens/): as páginas como o GitHub Pages as serve, sem API.

    python infra/capturas_docs.py

Serve a raiz do repositório com `python -m http.server`, abre as páginas no Edge headless (Playwright, WebGL por
software) e grava PNG das vistas principais e um GIF curto da turbina (o GIF precisa do Pillow:
`python -m pip install pillow`). As páginas passam as gravações de web/dados/, por isso o painel diz «dados
gravados».
"""
import io
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
DESTINO = APP / "docs" / "imagens"
LARGURA, ALTURA = 1600, 900


def servidor():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(porta), "--bind", "127.0.0.1"], cwd=APP,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{porta}/"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "index.html", timeout=1)
            return p, url
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("o http.server não arrancou")


def abrir(navegador, url, var):
    pg = navegador.new_page(viewport={"width": LARGURA, "height": ALTURA})
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    pg.goto(url, wait_until="load", timeout=60_000)
    pg.wait_for_function(f"window.{var} && (window.{var}.pronto || window.{var}.erros.length)", timeout=60_000)
    pg.erros = erros
    return pg


def gravar(pg, nome, espera_ms=2500):
    pg.wait_for_timeout(espera_ms)
    pg.screenshot(path=str(DESTINO / f"{nome}.png"))
    print("  ", nome)


def gif(pg, nome, quadros=32, intervalo_ms=160, largura=720):
    from PIL import Image
    imagens = []
    for _ in range(quadros):
        im = Image.open(io.BytesIO(pg.screenshot()))
        im = im.resize((largura, round(largura * im.height / im.width)), Image.LANCZOS)
        imagens.append(im.convert("P", palette=Image.ADAPTIVE, colors=128))
        pg.wait_for_timeout(intervalo_ms)
    imagens[0].save(DESTINO / f"{nome}.gif", save_all=True, append_images=imagens[1:], duration=intervalo_ms,
                    loop=0, optimize=True)
    print("  ", f"{nome}.gif", f"{(DESTINO / f'{nome}.gif').stat().st_size / 1e6:.1f} MB")


def main():
    from playwright.sync_api import sync_playwright
    DESTINO.mkdir(parents=True, exist_ok=True)
    srv, url = servidor()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="msedge", headless=True,
                                  args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
            # ---------------------------------------------------------- o parque (cenário 1)
            pg = abrir(b, url + "web/", "__parque")
            pg.wait_for_function("__parque.estadoAtual() !== null && __parque.quadros > 10", timeout=60_000)
            gravar(pg, "parque", 4000)
            pg.evaluate("__parque.vista('turbina')")
            gravar(pg, "turbina", 3000)
            gif(pg, "turbina")
            pg.evaluate("__parque.casca('translucida'); __parque.vista('nacelle')")
            gravar(pg, "nacelle_translucida", 3000)
            pg.evaluate("__parque.temperatura(true)")
            gravar(pg, "nacelle_temperatura", 2000)
            pg.evaluate("__parque.temperatura(false); __parque.casca('inteira'); __parque.vista('submersa')")
            gravar(pg, "submersa", 3500)
            pg.click("[data-cenario='tempestade']")
            pg.evaluate("__parque.vista('turbina')")
            gravar(pg, "tempestade", 5000)
            assert not pg.erros, pg.erros
            pg.close()
            # ---------------------------------------------------------- a ligação rádio (cenário 2)
            pg = abrir(b, url + "web/radio/", "__radio")
            pg.wait_for_function("__radio.quadros > 10 && __radio.balanco && __radio.curva", timeout=60_000)
            gravar(pg, "radio_percurso", 3000)
            pg.click("[data-antena='yagi']")
            pg.click("[data-vista='plataforma']")
            gravar(pg, "radio_plataforma_yagi", 3000)
            pg.click("[data-antena='omni']")
            pg.click("[data-hplat='15']")
            pg.click("[data-vista='percurso']")
            gravar(pg, "radio_conves_obstruido", 3000)
            assert not pg.erros, pg.erros
            pg.close()
            b.close()
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
