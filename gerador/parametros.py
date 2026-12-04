"""Parâmetros do parque simulado: fonte única para o gerador (e, na fase 2, para a API e a página).

Tudo genérico: uma turbina da classe de 8 MW e uma semi-submersível de 3 colunas. NÃO são valores de
nenhum parque real. Os marcados «PLANO» vêm da especificação do projeto; os restantes são escolhas genéricas
razoáveis (docs/modelos.md).

Convenções
----------
- Parque: x para leste, y para norte, z para cima, em metros; origem no centro da plataforma da T2,
  ao nível médio do mar.
- Vento e ondas: direção DE ONDE VÊM, em graus a partir do norte, no sentido dos ponteiros.
- Corrente: direção PARA ONDE VAI, idem.
- Yaw da turbina: azimute para onde o rotor está virado (igual à direção do vento quando alinhado).
- Plataforma: surge = deslocamento para leste, sway = para norte, heave = para cima (m), a partir
  do repouso sem cargas. roll em torno de x (leste), pitch em torno de y (norte), yaw em torno de z,
  pela regra da mão direita, em graus: pitch > 0 inclina a torre para leste, roll > 0 inclina-a
  para sul, yaw > 0 roda de leste para norte (anti-horário visto de cima).
- Página e GLB (glTF, Y para cima, mão direita; cad/MODELO_3D.md): X = leste, Y = cima, Z = sul.
  Um ponto (x, y, z) daqui fica em (X, Y, Z) = (x, z, −y). A geometria da plataforma segue o modelo
  do Fusion: torre na coluna 1, a leste (X = 28,87); colunas 2 e 3 a sudoeste e a noroeste.
"""
import math

G = 9.81
RHO_AR = 1.225
RHO_AGUA = 1025.0
FUSO = "Europe/Lisbon"          # para a energia do dia e a disponibilidade, que voltam a zero à meia-noite

# ---------------------------------------------------------------- parque
TURBINAS = ("T1", "T2", "T3")
AFASTAMENTO = 820.0             # m entre plataformas: 5 diâmetros (PLANO §9: por decidir)
CENTROS = ((0.0, AFASTAMENTO), (0.0, 0.0), (0.0, -AFASTAMENTO))   # T1 a norte, T3 a sul
PROFUNDIDADE = 95.0             # m, fundo plano com as âncoras (PLANO)

# ---------------------------------------------------------------- vento (PLANO: Weibull k ≈ 2, média 8–9 m/s)
K_WEIBULL = 2.0
MEDIA_VENTO = 8.0               # m/s à altura do cubo: o fundo do intervalo do PLANO dá o fator de capacidade de ~36 %
TAU_VENTO_SINOTICO = 36 * 3600  # s; a variação lenta é a soma de duas escalas
TAU_VENTO_MESO = 4 * 3600
PESO_SINOTICO = 0.75            # fração da variância
CICLO_DIARIO = 0.03             # amplitude relativa (fraco, PLANO)
DIR_PREDOMINANTE = 330.0        # graus; nortada
DIR_TEMPESTADE = 220.0          # o vento forte roda para sudoeste
DESVIO_DIR = 45.0               # graus, desvio-padrão da direção lenta
TAU_DIR = 18 * 3600
ESCALA_TURBULENCIA = 340.0      # m, comprimento integral (Kaimal, IEC) ⇒ τ = L / v
ALFA_PERFIL = 0.11              # perfil de potência sobre o mar, para passar do cubo para 10 m

# ---------------------------------------------------------------- ondas (PLANO: mar de vento com atraso + ondulação de NW, JONSWAP)
HS_COEF = 0.0225                # Hs totalmente desenvolvida = HS_COEF · U10² (Pierson-Moskowitz)
TAU_ONDAS_SUBIDA = 3 * 3600
TAU_ONDAS_DESCIDA = 6 * 3600
TP_COEF = 5.0                   # Tp do mar de vento = TP_COEF · sqrt(Hs)
HS_ONDULACAO = 1.3              # m, mediana (log-normal)
SIGMA_LN_ONDULACAO = 0.4
TP_ONDULACAO = 12.0             # s
DIR_ONDULACAO = 310.0           # graus, noroeste (PLANO)
GAMA_VENTO = 3.3                # JONSWAP
GAMA_ONDULACAO = 5.0

# ---------------------------------------------------------------- corrente (PLANO: maré de 12,4 h + parte do vento)
AMP_MARE = 0.25                 # m/s
PERIODO_MARE = 12.42 * 3600     # s
PERIODO_QUINZENAL = 14.77 * 86400
MODULACAO_QUINZENAL = 0.4
EIXO_MARE = 10.0                # graus: a enchente vai para 10°, a vazante para 190°
DERIVA_VENTO = 0.03             # fração de U10 à superfície
DESVIO_EKMAN = 20.0             # graus à direita do vento
ESCALA_PROF_VENTO = 15.0        # m, decaimento da parte do vento com a profundidade
PROFUNDIDADES_ADCP = (10, 30, 50, 70, 90)

# ---------------------------------------------------------------- turbina (PLANO: arranque 4, nominal ~12, corte 25 m/s; 5–12 rpm)
P_NOMINAL = 8400.0              # kW
DIAMETRO = 164.0                # m (PLANO)
RAIO = DIAMETRO / 2
AREA_ROTOR = math.pi * RAIO ** 2
ALTURA_CUBO = 104.0             # m acima do nível médio: centro do rotor no modelo 3D (cad/MODELO_3D.md)
CP_ETA = 0.40                   # Cp × rendimento ⇒ nominal a ~12 m/s
V_ZERO = 3.0                    # m/s, a curva corta o zero aqui (dá 190 kW aos 4 m/s)
JOELHO = 10.0                   # suavidade da passagem à potência nominal
V_ARRANQUE = 4.0
V_PARAGEM = 3.5                 # pára abaixo disto (média de 60 s)
V_CORTE = 25.0                  # média de 10 min
RAJADA_CORTE = 32.0             # m/s no rotor
V_REARME = 20.0                 # volta a arrancar abaixo disto (média de 10 min)
TEMPO_RELIGAR = 600.0           # s parada antes de voltar a arrancar (evita ligar e desligar com vento à volta dos 4 m/s)
RPM_MIN, RPM_MAX = 5.0, 12.0
TSR = 8.0                       # razão de velocidade de ponta ótima
RPM_INATIVO = 1.0               # máximo, em bandeira
RAZAO_MULTIPLICADORA = 40.0     # caixa de média velocidade
RENDIMENTO_TRANSMISSAO = 0.94
CT_NOMINAL = 0.78               # coeficiente de empuxo abaixo do nominal
CT_PARADA = 0.05
K_ESTEIRA = 0.05                # Jensen, valor de mar
VEL_PITCH = 4.0                 # graus/s
VEL_YAW = 0.3                   # graus/s
BANDA_MORTA_YAW = 8.0           # graus
TAU_YAW = 60.0                  # s, filtro da direção que o yaw segue
# temperaturas: (aquecimento à potência nominal em °C, constante de tempo em s), acima da nacelle
TEMPERATURAS = {
    "t_rolamento": (22.0, 7200.0),
    "t_caixa": (38.0, 3600.0),
    "t_gerador": (55.0, 2400.0),
    "t_conversor": (28.0, 900.0),
}
NACELLE_BASE, NACELLE_NOMINAL, TAU_NACELLE = 6.0, 9.0, 1800.0

ESTADOS = {0: "à espera de vento", 1: "a produzir", 2: "parada: vento forte",
           3: "manutenção", 4: "falha"}

# ---------------------------------------------------------------- eventos (PLANO: paragens, manutenção, alarmes)
TAXA_FALHA = 1 / (12 * 86400)           # por segundo, por turbina a produzir
DURACAO_FALHA = (1 * 3600, 12 * 3600)
PROB_MANUTENCAO_DIA = 1 / 30            # às 08:00, por turbina, se nenhuma outra estiver parada
DURACAO_MANUTENCAO = (6 * 3600, 10 * 3600)
TAXA_ALARME_AGUA = 1 / (20 * 86400)     # por segundo, por plataforma
DURACAO_ALARME_AGUA = (600, 2400)

# ---------------------------------------------------------------- plataforma (PLANO: 3 colunas a ~50 m; heave ~20 s, pitch/roll ~30 s, surge ~100 s)
LADO_COLUNAS = 50.0
RAIO_COLUNAS = LADO_COLUNAS / math.sqrt(3)
DIAMETRO_COLUNA = 10.0
# graus a partir de leste, anti-horário: coluna 1 (torre) a leste, 2 a sudoeste, 3 a noroeste. É a ordem
# do modelo 3D (linha 2 em X = −17,88, Z = +30,98, com Z = sul)
ANGULOS_COLUNAS = (0.0, 240.0, 120.0)
PROF_FAIRLEAD = 14.0                    # m abaixo do nível médio: ponta do sensor de força no modelo 3D
RAIO_FAIRLEAD = 35.77                   # m do centro da plataforma, idem
PERIODOS = {"heave": 20.0, "roll": 30.0, "pitch": 30.0, "yaw": 60.0, "surge": 100.0}
AMORTECIMENTO = {"heave": 0.15, "roll": 0.10, "pitch": 0.10, "yaw": 0.10, "surge": 0.08}
K_INCLINACAO = 1.9e9            # N·m/rad: o empuxo nominal inclinaria 5° sem lastro
BRACO_EMPUXO = ALTURA_CUBO + 10.0
PROF_ONDAS_HEAVE = 10.0         # m, profundidade a que se lê a pressão das ondas (placas da base)
PROF_ONDAS_SURGE = 10.0
CORTE_CANCELAMENTO = 1.1        # rad/s: as ondas mais curtas que o afastamento das colunas anulam-se
AREA_ARRASTO = 900.0            # m², área submersa vista pela corrente
CD_ARRASTO = 1.0
DERIVA_ONDAS = 1.0e4            # N/m²: força média de deriva = DERIVA_ONDAS · Hs²
DERIVA_LENTA = 1.2e-6           # m/s² por m² de Hs²: excitação de deriva lenta (ressonância do surge)
YAW_ONDAS = 0.25                # graus de yaw por metro de Hs (desvio-padrão)
# lastro ativo: corrige devagar a inclinação média passando água entre colunas
LASTRO_REPOUSO = (6.0, 9.0, 9.0)        # m; a coluna da torre leva menos
LASTRO_LIMITES = (1.0, 16.0)
AREA_COLUNA = math.pi * (DIAMETRO_COLUNA / 2) ** 2
VEL_BOMBA = 0.01                # m/s de nível
LASTRO_LIGA, LASTRO_DESLIGA = 1.0, 0.3   # graus de inclinação média
TAU_INCLINACAO = 120.0          # s, média da inclinação

# ---------------------------------------------------------------- amarrações (PLANO: catenária com troço pousado, âncoras a ~95 m)
PESO_LINHA = 2.9e3              # N/m submerso (corrente de 130 mm, genérica)
COMPRIMENTO_LINHA = 700.0       # m
H_PRETENSAO = 700e3             # N, componente horizontal em repouso ⇒ 0,93 MN no fairlead e 13 m de afastamento ao empuxo nominal
# kN, limite para as cores (página e Grafana): ~ carga de rotura de uma corrente R3 de 130 mm (≈ 12,7 MN)
# a dividir por um fator de segurança de 1,7. Calibrado na fase 5 com o cenário «tempestade» (Hs 8 m,
# 34 m/s): picos de 4,9 a 6,8 MN em 5 sementes, ou seja, perto do limite sem o passar (PLANO §3.3).
T_LIMITE = 7500.0

# ---------------------------------------------------------------- cabos (PLANO: 1.ª ordem, perdas ∝ I²)
CABOS = ("T1-T2", "T2-T3", "exportacao")
# potência que cada cabo leva: T1-T2 a da T1; T2-T3 a da T1 + T2; a exportação, a do parque (sai da T3 para sul)
P_NOMINAL_CABO = {"T1-T2": 20000.0, "T2-T3": 20000.0, "exportacao": 30000.0}   # kW
DT_NOMINAL_CABO = 35.0          # °C acima da água, à potência nominal do cabo
TAU_CABO = {"T1-T2": 5400.0, "T2-T3": 5400.0, "exportacao": 10800.0}
CURVATURA_BASE = 0.04           # 1/m no topo (raio de 25 m), em repouso

# ---------------------------------------------------------------- derivadas
# vento em que a curva sem joelho chega à potência nominal (~11,8 m/s) e o empuxo correspondente (~1,4 MN)
V_NOMINAL = (P_NOMINAL * 1e3 / (0.5 * RHO_AR * AREA_ROTOR * CP_ETA) + V_ZERO ** 3) ** (1 / 3)
EMPUXO_NOMINAL = 0.5 * RHO_AR * AREA_ROTOR * CT_NOMINAL * V_NOMINAL ** 2
