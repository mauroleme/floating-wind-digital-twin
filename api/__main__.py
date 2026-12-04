"""Serve a API e a página: python -m api [--porta 8200] [--anfitriao 127.0.0.1]

Por omissão só responde nesta máquina (127.0.0.1); --anfitriao 0.0.0.0 abre-a à rede. Os valores por omissão
também podem vir das variáveis de ambiente PARQUE3D_PORTA e PARQUE3D_ANFITRIAO. O registo de acessos fica
desligado: a página pede o estado 1×/s.
"""
import argparse
import os

import uvicorn


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m api", description=__doc__.split("\n")[0])
    ap.add_argument("--porta", type=int, default=int(os.environ.get("PARQUE3D_PORTA", "8200")))
    ap.add_argument("--anfitriao", default=os.environ.get("PARQUE3D_ANFITRIAO", "127.0.0.1"))
    a = ap.parse_args(argv)
    uvicorn.run("api.main:app", host=a.anfitriao, port=a.porta, log_level="info", access_log=False)


if __name__ == "__main__":
    main()
