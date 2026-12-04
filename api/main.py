"""A aplicação FastAPI: PLANO §5, mais /api/config (a geometria para a página).

| Pedido | Devolve |
|---|---|
| GET /                     | a página 3D (web/index.html) |
| GET /api/estado           | o último segundo completo de tudo (130 campos) |
| GET /api/historico        | série reduzida para os mini-gráficos |
| POST /api/cenario         | ativa um cenário (`nome`, `minutos`) ou acaba o atual (`nome=normal`) |
| GET /api/cenario          | o cenário que está a correr, os que há e o que o gerador aplicou |
| GET /api/radio/balanco    | cenário 2: balanço da ligação rádio plataforma → costa (radio/fisica.py) |
| GET /api/radio/curva      | cenário 2: perda × distância, espaço livre e dois raios |
| GET /radio/               | a página do cenário 2 (web/radio/) |
| GET /api/saude            | estado do gerador e da base |
| GET /api/config           | geometria, parâmetros e nomes dos campos (de gerador/parametros.py) |

Os cenários (PLANO §3.3, gerador/cenarios.py): a API escreve o pedido em <raiz>/estado/cenario.json e o
gerador lê-o. Qualquer pessoa que chegue à página na rede pode mudar o cenário: é uma demonstração com
dados simulados, e o pedido só aceita os nomes e as durações da lista.
"""
import mimetypes
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from gerador import cenarios
from gerador.escrita import RAIZ

from . import config as C
from . import radio as R
from .base import Base, SemDados, ler_estado_gerador, validar_historico

WEB = Path(__file__).resolve().parents[1] / "web"

# o registo do Windows pode dar text/plain aos .js, e os browsers recusam módulos assim
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/json", ".json")


def criar_app(base=None, ficheiro_cenario=None):
    """base: a ligação ao InfluxDB (os testes passam uma falsa); ficheiro_cenario: onde escrever os pedidos
    de cenário (por omissão o que o gerador em serviço lê)."""
    app = FastAPI(title="Parque eólico flutuante — dados simulados", docs_url="/api/docs",
                  openapi_url="/api/openapi.json", redoc_url=None)
    estado_base = {"base": base}
    ficheiro = Path(ficheiro_cenario) if ficheiro_cenario else RAIZ / "estado" / "cenario.json"
    trinco = threading.Lock()                   # dois pedidos ao mesmo tempo não se pisam no ficheiro

    def _cenario():
        """O cenário que está a correr e quando foi lido (a página ignora leituras mais velhas do que a que
        já mostra: um /api/estado pedido antes de um clique pode chegar depois da resposta ao clique)."""
        agora = time.time()
        return {"cenario": cenarios.resumo(cenarios.ler(ficheiro), agora), "cenario_em": round(agora, 3)}

    def _base():
        if estado_base["base"] is None:
            estado_base["base"] = Base()
        return estado_base["base"]

    @app.middleware("http")
    async def sem_cache(request, call_next):
        resposta = await call_next(request)
        if not request.url.path.startswith("/vendor/"):
            resposta.headers["Cache-Control"] = "no-cache"
        # a página lê este cabeçalho em dados/config.json para saber que há API (web/js/fonte.js): sem ele
        # (GitHub Pages, python -m http.server) não pede /api/..., e a consola fica sem 404
        resposta.headers["X-Parque-Api"] = "1"
        return resposta

    @app.get("/api/estado")
    def estado():
        try:
            return dict(_base().estado(), **_cenario())
        except SemDados as e:
            return JSONResponse({"erro": str(e)}, status_code=503)
        except Exception as e:                  # noqa: BLE001 - a página mostra «sem ligação à base»
            return JSONResponse({"erro": f"base indisponível ({e.__class__.__name__})"}, status_code=503)

    @app.get("/api/historico")
    def historico(medida: str, campo: str, horas: float = 6.0, pontos: int = 300,
                  turbina: Optional[str] = None, linha: Optional[str] = None,
                  prof: Optional[str] = None, cabo: Optional[str] = None):
        try:
            args = validar_historico(medida, campo, horas, pontos,
                                     {"turbina": turbina, "linha": linha, "prof": prof, "cabo": cabo})
        except ValueError as e:
            return JSONResponse({"erro": str(e)}, status_code=400)
        m, c, tags, h, p = args
        try:
            return _base().historico(m, c, tags, h, p)
        except Exception as e:                  # noqa: BLE001
            return JSONResponse({"erro": f"base indisponível ({e.__class__.__name__})"}, status_code=503)

    @app.post("/api/cenario")
    async def pedir_cenario(request: Request, nome: Optional[str] = None, minutos: Optional[float] = None):
        """`nome` e `minutos` no endereço (?nome=tempestade&minutos=10) ou num corpo JSON."""
        if (request.headers.get("content-type") or "").startswith("application/json"):
            try:
                corpo = await request.json()
            except ValueError:
                return JSONResponse({"erro": "o corpo não é JSON"}, status_code=400)
            if not isinstance(corpo, dict):
                return JSONResponse({"erro": "o corpo tem de ser um objeto JSON"}, status_code=400)
            nome, minutos = corpo.get("nome", nome), corpo.get("minutos", minutos)
        if not isinstance(nome, str):
            return JSONResponse({"erro": "falta o nome do cenário"}, status_code=400)
        try:
            minutos = cenarios.MINUTOS_PADRAO if minutos is None else float(minutos)
            with trinco:
                agora = time.time()
                lista = cenarios.pedir(ficheiro, nome, minutos, agora)
        except (ValueError, TypeError) as e:
            return JSONResponse({"erro": str(e)}, status_code=400)
        return {"cenario": cenarios.resumo(lista, agora), "cenario_em": round(agora, 3)}

    @app.get("/api/cenario")
    def ver_cenario():
        return {**_cenario(), **cenarios.descrever(), "gerador": ler_estado_gerador().get("cenario")}

    # ------------------------------------------------------------------ cenário 2: ligação rádio (PLANO_RADIO §4)
    def _momento():
        """As entradas do cenário 1 no último segundo; sem base, None (a física corre na mesma, com 0)."""
        try:
            return R.momento(_base().estado())
        except Exception:                       # noqa: BLE001 - a página do rádio não depende da base
            return None

    def _radio(funcao, pedido):
        try:
            q = R.validar(**pedido)
        except ValueError as e:
            return JSONResponse({"erro": str(e)}, status_code=400)
        return funcao(q, _momento(), time.time())

    @app.get("/api/radio/balanco")
    def radio_balanco(tec: str = "lora", sf: str = "12", h_plat: str = "100", h_costa: str = "30",
                      k: Optional[str] = None, pol: str = "V", antena: str = "omni",
                      d_km: str = str(R.D_COSTA_KM), hs: Optional[str] = None, mare: Optional[str] = None,
                      apont: Optional[str] = None):
        """balanco() do radio/fisica.py com Hs, maré e apontamento do momento (forçáveis com hs=, mare=, apont=);
        antena=omni (3 dBi) ou yagi (10 dBi e 50° a 800–870 MHz, 12 dBi e 35° a 1800 MHz)."""
        return _radio(R.balanco, dict(tec=tec, sf=sf, h_plat=h_plat, h_costa=h_costa, k=k, pol=pol, antena=antena,
                                      d_km=d_km, hs=hs, mare=mare, apont=apont))

    @app.get("/api/radio/curva")
    def radio_curva(tec: str = "lora", h_plat: str = "100", h_costa: str = "30", k: Optional[str] = None,
                    pol: str = "V", hs: Optional[str] = None, mare: Optional[str] = None):
        """curva_perda() do radio/fisica.py, de 0,5 a 60 km."""
        return _radio(R.curva, dict(tec=tec, h_plat=h_plat, h_costa=h_costa, k=k, pol=pol, hs=hs, mare=mare))

    @app.get("/api/saude")
    def saude():
        s = _base().saude()
        return JSONResponse(s, status_code=200 if s["ok"] else 503)

    @app.get("/api/config")
    def config():
        return C.config()

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app


app = criar_app()
