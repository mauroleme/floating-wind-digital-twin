"""Esquema da base (PLANO §4) e o que a página precisa de saber de cada campo.

`CAMPOS[medida][campo]` dá o nome, a unidade, as casas decimais e o tipo:
- "num": interpola-se linearmente; no histórico, média;
- "ang": ângulo em graus (0–360); interpola-se pelo arco mais curto; no histórico, o último valor
  (a média de 359° e 1° daria 180°);
- "int": inteiro (alarme); não se interpola; no histórico, o máximo da janela;
- "estado": código do estado da turbina (parametros.ESTADOS); não se interpola; no histórico, o último.
`fator` multiplica o valor só para mostrar (a turbulência está em fração e mostra-se em %).
"""
from gerador import parametros as P

MEDIDAS = ("metoceano", "turbina", "plataforma", "amarracao", "corrente_perfil", "cabo", "parque")

TAGS = {
    "metoceano": (),
    "turbina": ("turbina",),
    "plataforma": ("turbina",),
    "amarracao": ("turbina", "linha"),
    "corrente_perfil": ("prof",),
    "cabo": ("cabo",),
    "parque": (),
}

VALORES_TAGS = {
    "turbina": tuple(P.TURBINAS),
    "linha": ("1", "2", "3"),
    "prof": tuple(str(p) for p in P.PROFUNDIDADES_ADCP),
    "cabo": tuple(P.CABOS),
}


def _c(nome, unidade="", casas=1, tipo="num", fator=1.0):
    return {"nome": nome, "unidade": unidade, "casas": casas, "tipo": tipo, "fator": fator}


CAMPOS = {
    "metoceano": {
        "vento": _c("Vento no cubo", "m/s", 1),
        "dir_vento": _c("Vento vem de", "°", 0, "ang"),
        "ti": _c("Intensidade de turbulência", "%", 1, fator=100.0),
        "hs": _c("Altura significativa (Hs)", "m", 2),
        "tp": _c("Período de pico (Tp)", "s", 1),
        "dir_ondas": _c("Ondas vêm de", "°", 0, "ang"),
        "corrente": _c("Corrente à superfície", "m/s", 2),
        "t_ar": _c("Temperatura do ar", "°C", 1),
        "t_agua": _c("Temperatura da água", "°C", 1),
    },
    "turbina": {
        "p_kw": _c("Potência ativa", "kW", 0),
        "rpm_rotor": _c("Rotação do rotor", "rpm", 2),
        "rpm_gerador": _c("Rotação do gerador", "rpm", 0),
        "pitch": _c("Pitch das pás", "°", 1),
        "yaw": _c("Yaw (rotor virado para)", "°", 0, "ang"),
        "binario": _c("Binário no veio lento", "kN·m", 0),
        "estado": _c("Estado", "", 0, "estado"),
        "t_rolamento": _c("Temperatura do rolamento principal", "°C", 1),
        "t_caixa": _c("Temperatura da caixa multiplicadora", "°C", 1),
        "t_gerador": _c("Temperatura do gerador", "°C", 1),
        "t_conversor": _c("Temperatura do conversor", "°C", 1),
        "t_nacelle": _c("Temperatura dentro da nacelle", "°C", 1),
        "vib_torre": _c("Vibração da torre", "mm/s", 2),
    },
    "plataforma": {
        "surge": _c("Surge (para leste)", "m", 2),
        "sway": _c("Sway (para norte)", "m", 2),
        "heave": _c("Heave (para cima)", "m", 2),
        "roll": _c("Roll (> 0 inclina para sul)", "°", 2),
        "pitch": _c("Pitch (> 0 inclina para leste)", "°", 2),
        "yaw": _c("Yaw (> 0 anti-horário)", "°", 2),
        "inclinacao": _c("Inclinação média", "°", 2),
        "lastro_1": _c("Lastro na coluna 1", "m", 2),
        "lastro_2": _c("Lastro na coluna 2", "m", 2),
        "lastro_3": _c("Lastro na coluna 3", "m", 2),
        "alarme_agua": _c("Alarme de água", "", 0, "int"),
    },
    "amarracao": {
        "tensao": _c("Tensão no fairlead", "kN", 0),
        "angulo": _c("Ângulo da linha com a horizontal", "°", 1),
        "pousado": _c("Comprimento pousado no fundo", "m", 1),
    },
    "corrente_perfil": {
        "vel": _c("Velocidade", "m/s", 2),
        "dir": _c("Vai para", "°", 0, "ang"),
    },
    "cabo": {
        "p_kw": _c("Potência", "kW", 0),
        "t_max": _c("Temperatura máxima (fibra ótica)", "°C", 1),
        "curvatura": _c("Curvatura no topo", "1/m", 3),
    },
    "parque": {
        "p_total": _c("Potência do parque", "kW", 0),
        "energia_dia": _c("Energia do dia", "MWh", 1),
        "disponibilidade": _c("Disponibilidade do dia", "%", 1),
    },
}

ESTADOS = {str(k): v for k, v in P.ESTADOS.items()}
ALARMES = {"0": "sem água", "1": "ÁGUA DETETADA"}


def series():
    """Todas as séries (medida, tags) que o gerador escreve: 25."""
    out = []
    for m in MEDIDAS:
        nomes = TAGS[m]
        combinacoes = [{}]
        for n in nomes:
            combinacoes = [dict(c, **{n: v}) for c in combinacoes for v in VALORES_TAGS[n]]
        out.extend((m, c) for c in combinacoes)
    return out


N_CAMPOS = sum(len(CAMPOS[m]) for m, _ in series())          # 130
