"""Valores de verificação da física do cenário 2 (calculados à mão em PLANO_RADIO.md §7).

Correr: python -I radio/test_fisica.py   (ou pytest radio/)
"""
import cmath
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fisica as F  # noqa: E402


def perto(a, b, tol):
    assert abs(a - b) <= tol, '%r != %r (tol %r)' % (a, b, tol)


def test_horizonte():
    perto(F.horizonte_radio_m(100, 30) / 1000, 63.79, 0.02)
    perto(F.horizonte_radio_m(15, 30) / 1000, 38.54, 0.02)


def test_bossa_e_fresnel():
    perto(F.bossa_terra_m(10e3, 10e3), 5.886, 0.002)
    perto(F.raio_fresnel_m(10e3, 10e3, 868.1e6), 41.56, 0.02)


def test_espaco_livre():
    perto(F.perda_espaco_livre_db(18e3, 868.1e6), 116.31, 0.02)


def test_reflexao_simetrica():
    g = F.geometria_reflexao(50, 50, 10e3)
    perto(g['d1'], 5e3, 1e-6)


def test_dois_raios_limite_terra_plana():
    # Terra quase plana (k enorme), mar liso, Γ = -1: |1 - e^{-jkΔ}| com Δ = 2·h1·h2/d
    h1, h2, f = 100.0, 30.0, 868.1e6
    kw = 2 * math.pi / F.comprimento_onda(f)
    for d in (5e3, 12e3, 18e3, 40e3):
        esperado = F.perda_espaco_livre_db(d, f) - 20 * math.log10(abs(1 - cmath.exp(-1j * kw * 2 * h1 * h2 / d)))
        perto(F.perda_dois_raios_db(h1, h2, d, f, k=1e9, hs_m=0.0, gamma=-1.0), esperado, 0.05)


def test_reflexao_rasante_no_mar():
    psi = math.radians(0.5)
    gv = F.coef_reflexao_mar(psi, 868.1e6, 'V')
    gh = F.coef_reflexao_mar(psi, 868.1e6, 'H')
    # vertical abaixo do pseudo-Brewster da água do mar (~5° em UHF): |Γv| ~ 0,84
    assert abs(gh) > 0.99 and 0.7 < abs(gv) < 0.95
    perto(abs(cmath.phase(gh)), math.pi, 0.05)


def test_rugosidade():
    psi = math.radians(0.4)
    perto(F.fator_rugosidade(psi, 868.1e6, 0.0), 1.0, 1e-12)
    a = F.fator_rugosidade(psi, 868.1e6, 2.5)
    b = F.fator_rugosidade(psi, 868.1e6, 8.0)
    assert 0.9 < a < 1.0 and b < a


def test_lora():
    perto(F.sensibilidade_lora_dbm(12), -137.03, 0.01)
    perto(F.sensibilidade_lora_dbm(7), -124.53, 0.01)
    perto(F.tempo_no_ar_lora_s(12, 7) * 1000, 41.216, 0.001)
    perto(F.tempo_no_ar_lora_s(12, 12) * 1000, 1155.072, 0.001)
    perto(F.taxa_lora_bps(7), 5468.75, 0.01)


def test_balanco_caso_base():
    r = F.balanco('lora', 18e3, 100, 30, sf=12)
    assert r['perda_dois_raios_db'] is not None and r['margem_db'] is not None
    assert r['fresnel']['razao'] > 0.6
    perto(r['intervalo_min_s'], 115.5, 0.1)


if __name__ == '__main__':
    falhas = 0
    for nome, fn in sorted(globals().items()):
        if nome.startswith('test_'):
            try:
                fn()
                print('ok   ', nome)
            except AssertionError as e:
                falhas += 1
                print('FALHA', nome, e)
    r = F.balanco('lora', 18e3, 100, 30, hs_m=2.5, sf=12)
    print('caso base LoRa SF12, 18 km, 100/30 m, Hs 2,5 m: espaço livre %.1f dB, dois raios %.1f dB, '
          'margem %.1f dB, Fresnel %.2f' % (r['perda_espaco_livre_db'], r['perda_dois_raios_db'],
                                            r['margem_db'], r['fresnel']['razao']))
    for tec in ('nbiot', 'ltem', 'lte'):
        r = F.balanco(tec, 18e3, 100, 30, hs_m=2.5)
        print('%-18s margem %.1f dB' % (r['tecnologia'], r['margem_db']))
    r = F.balanco('lora', 18e3, 15, 30, hs_m=2.5, sf=12)
    print('LoRa com a antena no convés (15 m): dois raios %.1f dB, margem %.1f dB, Fresnel %.2f' % (
        r['perda_dois_raios_db'], r['margem_db'], r['fresnel']['razao']))
    sys.exit(1 if falhas else 0)
