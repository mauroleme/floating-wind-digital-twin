"""Captura do painel do Grafana com o Edge em headless (Playwright), para a revisão da fase.

    python testes\\captura_painel.py [horas] [turbina]

Grava testes/capturas/painel_fase1.png. Não é um teste do pytest: precisa do Grafana e do gerador a
correr. A password do Grafana é lida das credenciais e só vai no cabeçalho do pedido.
"""
import base64
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gerador.escrita import ler_credenciais  # noqa: E402

DESTINO = Path(__file__).resolve().parent / "capturas" / "painel_fase1.png"


def main(horas="6", turbina="T2"):
    c = ler_credenciais()
    auth = base64.b64encode(f'admin:{c["GRAFANA_ADMIN_PASSWORD"]}'.encode()).decode()
    url = f'{c["GRAFANA_URL"]}/d/parque-eolico?orgId=1&from=now-{horas}h&to=now&var-turbina={turbina}&kiosk&refresh='
    DESTINO.parent.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        ctx = b.new_context(viewport={"width": 1600, "height": 1000}, extra_http_headers={"Authorization": "Basic " + auth})
        pg = ctx.new_page()
        erros = []
        pg.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
        pg.goto(url, wait_until="networkidle", timeout=60_000)
        # janela da altura da página: o Grafana desenha todos os painéis e a barra fixa não tapa nenhum
        altura = pg.evaluate("document.body.scrollHeight")
        pg.set_viewport_size({"width": 1600, "height": max(altura, 1000)})
        pg.reload(wait_until="networkidle", timeout=60_000)
        pg.wait_for_timeout(4000)
        pg.screenshot(path=str(DESTINO), full_page=True)
        sem_dados = pg.locator("text=No data").count()
        b.close()
    print(f"captura: {DESTINO} | painéis 'No data': {sem_dados} | erros na consola: {len(erros)}")
    for e in erros[:5]:
        print("  consola:", e[:200])


if __name__ == "__main__":
    main(*sys.argv[1:])
