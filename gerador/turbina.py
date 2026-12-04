"""As três turbinas: curva de potência, controlo (rotação, pitch, yaw), estados, temperaturas e vibração."""
import math

import numpy as np

from . import parametros as P
from .metoceano import de_azimute, ou, para_azimute


def curva_potencia(v):
    """Potência (kW) para um vento no rotor, com o joelho suave na passagem à nominal."""
    v = np.asarray(v, float)
    bruta = 0.5 * P.RHO_AR * P.AREA_ROTOR * P.CP_ETA * (v ** 3 - P.V_ZERO ** 3) / 1e3
    x = np.clip(bruta, 0.0, None) / P.P_NOMINAL
    return P.P_NOMINAL * x / (1 + x ** P.JOELHO) ** (1 / P.JOELHO)


def curva_pitch(v):
    """Pitch (graus) que segura a potência nominal acima do vento nominal; 0 abaixo."""
    e = np.clip(np.asarray(v, float) - P.V_NOMINAL, 0.0, None)
    return 1.53 * e + 3.5 * (1 - np.exp(-e / 0.6))


def curva_ct(v):
    v = np.asarray(v, float)
    return np.where(v <= P.V_NOMINAL, P.CT_NOMINAL, P.CT_NOMINAL * (P.V_NOMINAL / np.maximum(v, 1e-6)) ** 2.5)


def rpm_otimo(v):
    return np.clip(P.TSR * np.asarray(v, float) / P.RAIO * 60 / (2 * math.pi), P.RPM_MIN, P.RPM_MAX)


def _ema(x, alvo, dt, tau):
    return x + (alvo - x) * (1 - math.exp(-dt / tau))


class Turbinas:
    def __init__(self, rng, met):
        self.rng = rng
        n = 3
        v = met.v10
        produz = P.V_ARRANQUE <= v < P.V_CORTE
        self.estado = np.full(n, 1 if produz else 0)
        self.parou_em = np.full(n, -math.inf)                  # instante da última saída da produção
        self.v = np.full(n, v)
        self.v_rot = np.full(n, v)
        self.v60 = np.full(n, v)
        self.v600 = np.full(n, v)
        self.g1 = rng.standard_normal(n)
        self.g2 = rng.standard_normal(n)
        self.zvib = rng.standard_normal(n)
        self.rampa = np.full(n, 1.0 if produz else 0.0)
        self.rpm = np.full(n, float(rpm_otimo(v)) if produz else 0.5)
        self.pitch = np.full(n, float(curva_pitch(v)) if produz else 90.0)
        self.p = np.full(n, float(curva_potencia(v)) if produz else 0.0)
        self.yaw = np.full(n, met.dir10)
        self.a_rodar = np.zeros(n, bool)
        self.dir_e, self.dir_n = de_azimute(met.dir10)
        self.ct = np.full(n, float(curva_ct(v)) if produz else P.CT_PARADA)
        self.empuxo = np.zeros((n, 2))
        frac = self.p / P.P_NOMINAL
        self.t_nacelle = met.t_ar + P.NACELLE_BASE + P.NACELLE_NOMINAL * frac
        self.temp = {c: self.t_nacelle + dt_nom * frac for c, (dt_nom, _) in P.TEMPERATURAS.items()}
        self.vib = np.full(n, 0.5)

    def passo(self, t, dt, met, deficit, eventos, taxa_plataforma):
        rng = self.rng
        # vento em cada rotor: livre × (1 − esteira) + rajadas (a esteira acrescenta turbulência)
        v_med = met.v10 * (1 - deficit)
        sigma = met.ti * met.v10 * (1 + 1.5 * deficit)
        tau1 = np.clip(P.ESCALA_TURBULENCIA / np.maximum(v_med, 1.0), 20.0, 300.0)
        self.g1 = ou(self.g1, dt, tau1, rng)
        self.g2 = ou(self.g2, dt, 4.0, rng)
        self.v = np.maximum(0.0, v_med + sigma * (math.sqrt(0.7) * self.g1 + math.sqrt(0.3) * self.g2))
        self.v_rot = _ema(self.v_rot, self.v, dt, 5.0)          # média no disco do rotor
        self.v60 = _ema(self.v60, self.v, dt, 60.0)
        self.v600 = _ema(self.v600, self.v, dt, 300.0)          # «média de 10 min»: τ = 300 s tem o mesmo atraso

        manut, falha = eventos.manutencao(t), eventos.falha(t)
        for i in range(3):
            e = self.estado[i]
            if manut[i]:
                e = 3
            elif falha[i]:
                e = 4
            elif e == 2:
                # rearma com a média de 10 min E a de 1 min abaixo do limite: depois de um corte por
                # rajada, a de 10 min ainda vem baixa e a turbina voltaria logo a «à espera de vento»
                e = 0 if self.v600[i] < P.V_REARME and self.v60[i] < P.V_REARME else 2
            elif self.v600[i] > P.V_CORTE or self.v_rot[i] > P.RAJADA_CORTE:
                e = 2
            elif e == 1:
                e = 0 if self.v60[i] < P.V_PARAGEM else 1
            else:                                                # 0, ou a sair de manutenção/falha
                pode = t - self.parou_em[i] >= P.TEMPO_RELIGAR
                e = 1 if pode and self.v60[i] >= P.V_ARRANQUE else 0
            if self.estado[i] == 1 and e != 1:
                self.parou_em[i] = t
            self.estado[i] = e
        produz = self.estado == 1

        # rotação, pitch e potência
        self.rampa = np.where(produz, np.minimum(1.0, self.rampa + dt / 60.0), np.maximum(0.0, self.rampa - dt / 20.0))
        inativo = np.where(self.estado == 3, 0.0, np.minimum(P.RPM_INATIVO, 0.08 * self.v_rot))
        rpm_alvo = np.where(produz, rpm_otimo(self.v_rot), inativo)
        self.rpm = _ema(self.rpm, rpm_alvo, dt, 8.0)
        pitch_alvo = np.where(produz, curva_pitch(self.v_rot), 90.0)
        self.pitch += np.clip(pitch_alvo - self.pitch, -P.VEL_PITCH * dt, P.VEL_PITCH * dt)
        atraso_pitch = np.clip(1 - (self.pitch - pitch_alvo) / 30.0, 0.0, 1.0)   # a arrancar, o pitch ainda vem a caminho
        p_alvo = np.where(produz, curva_potencia(self.v_rot) * self.rampa * atraso_pitch, 0.0)
        self.p = _ema(self.p, p_alvo, dt, 2.0)
        self.ct = np.where(produz, curva_ct(self.v_rot) * self.rampa + P.CT_PARADA * (1 - self.rampa), P.CT_PARADA)

        # yaw: segue a direção filtrada com banda morta; em manutenção fica preso
        f = 1 - math.exp(-dt / P.TAU_YAW)
        e, n = de_azimute(met.dir_vento)
        self.dir_e += (e - self.dir_e) * f
        self.dir_n += (n - self.dir_n) * f
        alvo = para_azimute(self.dir_e, self.dir_n)
        erro = (alvo - self.yaw + 180.0) % 360.0 - 180.0
        self.a_rodar = np.where(np.abs(erro) > P.BANDA_MORTA_YAW, True,
                                np.where(np.abs(erro) < 1.0, False, self.a_rodar)) & (self.estado != 3)
        self.yaw = (self.yaw + np.where(self.a_rodar, np.clip(erro, -P.VEL_YAW * dt, P.VEL_YAW * dt), 0.0)) % 360.0

        # empuxo no plano, para jusante do vento
        forca = 0.5 * P.RHO_AR * P.AREA_ROTOR * self.ct * self.v_rot ** 2
        pe, pn = de_azimute(alvo + 180.0)
        self.empuxo = np.column_stack([forca * pe, forca * pn])

        # temperaturas (1.ª ordem, perdas ∝ potência, sobre a nacelle que segue o ar) e vibração da torre
        frac = self.p / P.P_NOMINAL
        self.t_nacelle = _ema(self.t_nacelle, met.t_ar + P.NACELLE_BASE + P.NACELLE_NOMINAL * frac, dt, P.TAU_NACELLE)
        for c, (dt_nom, tau) in P.TEMPERATURAS.items():
            self.temp[c] = _ema(self.temp[c], self.t_nacelle + dt_nom * frac, dt, tau)
        self.zvib = ou(self.zvib, dt, 30.0, rng)
        vib = (0.25 + 1.1 * forca / P.EMPUXO_NOMINAL * (1 + 4 * met.ti)
               + 0.8 * np.asarray(taxa_plataforma) + 0.08 * self.zvib)
        self.vib = np.maximum(vib, 0.05)

    def campos(self, i):
        w = self.rpm[i] * 2 * math.pi / 60
        binario = self.p[i] / P.RENDIMENTO_TRANSMISSAO / w if w > 0.05 else 0.0      # kW / (rad/s) = kN·m
        return {
            "p_kw": self.p[i], "rpm_rotor": self.rpm[i], "rpm_gerador": self.rpm[i] * P.RAZAO_MULTIPLICADORA,
            "pitch": self.pitch[i], "yaw": self.yaw[i], "binario": binario, "estado": int(self.estado[i]),
            "t_rolamento": self.temp["t_rolamento"][i], "t_caixa": self.temp["t_caixa"][i],
            "t_gerador": self.temp["t_gerador"][i], "t_conversor": self.temp["t_conversor"][i],
            "t_nacelle": self.t_nacelle[i], "vib_torre": self.vib[i],
        }
