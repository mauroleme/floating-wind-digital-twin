# Radio link: platform → shore

The second page (`web/radio/`) shows how the data of the mooring-line load cells of turbine T2 reach the
shore, about 18 km to the east. It is a link-budget calculator drawn in 3D, fed by the same simulated data as
the wind farm: the sea state, the tide and the platform motion change the link from second to second.

## The chain

```
load cell on the mooring line (−14 m) → cable up the column → gateway (deck ~15 m, or tower top ~100 m)
→ radio over the sea → antenna on a 30 m mast on the coast, to the east
```

Salt water absorbs radio waves, so no sensor transmits from under the water: the load cells are wired to
the gateway.

![The path: line of sight, first Fresnel zone, sea reflection and link budget](imagens/radio_percurso.png)

![Gateway with the Yagi on the tower top: the note under the budget explains the EIRP limit](imagens/radio_plataforma_yagi.png)

## What the page shows

- The T2 platform (the same 3D model as the wind farm), the sea on a **curved Earth** with an adjustable
  vertical exaggeration (×1 to ×50), the coast and the mast.
- The **line of sight** and the **first Fresnel zone** (its outline in the vertical plane of the path, and a
  faint ellipsoid): green when the clearance is at least 0.6 of the zone radius, red otherwise.
- The **ray reflected on the sea** and the reflection point, the wave crests (Hs/2) and the point of
  minimum clearance.
- The **link budget**: transmit power, EIRP, antenna gains, cable losses, free-space and two-ray path loss,
  pointing loss, Fresnel clearance, radio horizon, received power, sensitivity and **margin** (green above
  10 dB, amber 0–10 dB, red below 0). For LoRa: time on air and minimum interval for the 1 % duty cycle.
- A **loss × distance** chart (free space against two rays, with the interference nulls) with the current
  point and the maximum loss the link tolerates.
- **Packets** travelling from the load cells to the gateway (pulses along the cables) and over the air
  (a wave train), carrying the three tensions of T2 (12 bytes). They follow the real duty-cycle limit in
  real time: one packet every 115.5 s with LoRa SF12, every 4.1 s with SF7, every 10 s for the cellular
  options. Changing technology does not shorten the wait.
- Controls: technology (LoRa SF7–12, NB-IoT, LTE-M, 4G), gateway height (presets: deck 15 m, nacelle
  100 m), mast height, distance to the coast (10–60 km, presets 18 and 30 km), Earth factor k (2/3, 4/3, ∞),
  polarisation (V/H), platform antenna (omni or Yagi).

## Physics

The reference is `radio/fisica.py` (Python, standard library only). The API (`api/radio.py`) only validates
the request and adds the inputs of the moment; without a server, `web/radio/fisica.js` and
`web/radio/js/local.js` are line-by-line ports of the two files.

- **Earth**: sphere of effective radius k·R (atmospheric refraction; k = 4/3 by default).
- **Radio horizon**: √(2·k·R·h₁) + √(2·k·R·h₂).
- **Fresnel clearance**: along 200 points of the path, the clearance between the line of sight and the sea
  (Earth bulge d₁d₂/2kR plus the wave crests at Hs/2), divided by the radius of the first Fresnel zone
  √(λ d₁ d₂ / d). Below 0.6 the result is optimistic (diffraction loss is missing).
- **Two-ray model**: direct ray plus a ray reflected at the specular point on the spherical sea (classical
  cubic solution), with
  - the Fresnel reflection coefficient of sea water (ε_r = 70, σ = 5 S/m, V or H polarisation),
  - the divergence factor of the curved Earth,
  - the Miller–Brown roughness factor exp(−u)·I₀(u), u = 8π²σh² sin²ψ / λ², with σh = Hs/4.
  Path loss = free-space loss − 20 log₁₀ |1 + D·ρ·Γ·e^(−jkΔ)|. Beyond the radio horizon the model returns
  *null* and the page says «fora do modelo» (out of the model).
- **Pointing loss** of a directional antenna: 12·(error/HPBW)² dB, capped at 25 dB (parabolic main lobe).
- **Inputs of the moment** (from the wind-farm data, last second):
  - Hs → sea roughness and wave crests;
  - tide η = 1.5·cos(2πt / 12.42 h) m, which lowers the coast antenna above the sea (the platform floats);
  - pointing error of the Yagi from the T2 platform motion (below);
  - the three tensions of T2 → packet content.
  For tests and demonstrations they can be forced: `hs=`, `mare=`, `apont=` (API) or the same names in the
  page address.

### Technologies

| | LoRa (EU868) | NB-IoT (band 20) | LTE-M (band 20) | 4G LTE (band 3) |
|---|---|---|---|---|
| Frequency | 868.1 MHz | 847 MHz | 847 MHz | 1747.5 MHz |
| Transmit power | 14 dBm, EIRP ≤ 16.15 dBm | 23 dBm | 23 dBm | 23 dBm |
| Receiver | sensitivity −174 + 10 log B + NF + SNR (125 kHz, NF 6 dB) | MCL 164 dB | MCL 155.7 dB | MCL 140.7 dB |
| Shore antenna | 8 dBi | 17 dBi (base station) | 17 dBi | 17 dBi |
| Packet interval | time on air / 1 % duty cycle | 10 s (page choice) | 10 s | 10 s |

Cable losses: 3 dB in total. LoRa time on air follows Semtech AN1200.13 (coding rate 4/5, 8-symbol
preamble, CRC, low-data-rate optimisation above 16 ms per symbol). For the cellular options the link closes
when path loss − gains + cable losses ≤ MCL (maximum coupling loss between antenna ports, from the 3GPP
studies).

### Platform antenna

- **Omni**, 3 dBi (default).
- **Yagi**: 10 dBi and HPBW 50° at 800–870 MHz; 12 dBi and HPBW 35° at 1800 MHz. It is always mounted on
  the **tower top**, fixed to the platform and pointed at the coast: on the nacelle it would turn with the
  wind. With the "nacelle (100 m)" preset the Yagi goes to the tower top at the same height.
- **Pointing error** from the platform motion:
  error = √(az² + el²), az = platform yaw, el = pitch·cos Δ + roll·sin Δ, where Δ is the azimuth of the
  coast in the platform frame, measured from the platform x axis (the axis that pitch tilts), clockwise.
  The coast is to the east and yaw > 0 turns the platform from east to north, so Δ = yaw. Up to ~10° of tilt
  this elevation differs by less than 0.2° from the exact tilt of the platform plane towards the coast
  (tested against the rotation matrix of the simulator).
- **LoRa**: the EIRP is limited to 16.15 dBm (25 mW ERP, ETSI EN 300 220), so with the Yagi the transmit
  power drops to 7.65 dBm and the gain improves the received power by only **+0.65 dB**. **Cellular**:
  there is no EIRP limit at the terminal, so the gain counts in full (+7 dB at 847 MHz, +9 dB at 1747.5 MHz).

## Reference values

With Hs = 2.5 m, no tide, no pointing error and k = 4/3 (the tests check all of them, through the API and
through the server-less page):

| Case | Value |
|---|---|
| Radio horizon, 100 m / 30 m | 63.8 km |
| Earth bulge at mid-path, 20 km | 5.9 m |
| First Fresnel zone radius at mid-path, 20 km, 868 MHz | 41.6 m |
| Free-space loss, 18 km, 868 MHz | 116.3 dB |
| LoRa sensitivity SF12 / SF7 (125 kHz, NF 6 dB) | −137.0 / −124.5 dBm |
| Time on air, 12 bytes, SF7 / SF12 | 41.2 ms / 1155 ms (minimum interval at 1 %: 4.1 s / 115.5 s) |
| LoRa SF12, gateway at 100 m → mast 30 m, 18 km | margin 42.7 dB, Fresnel clearance 1.25 |
| LoRa SF12, gateway on the deck at 15 m | margin 37.0 dB but clearance 0.39 (obstructed: optimistic) |
| NB-IoT / LTE-M / 4G margins (gateway at 100 m) | 65.7 / 57.4 / 39.3 dB |
| LoRa SF12 at 30 km (gateway at 100 m) | margin 42.4 dB (two rays); 38.3 dB with free space only |

At 30 km the reflected ray arrives in phase with the direct one and adds about 4 dB (the lobe between 20 and
35 km in the chart); that is why the two-ray margin is higher than the free-space one.

Reading: from the tower top the LoRa link at 18 km has a wide margin; from the deck the Fresnel zone is
obstructed by the Earth's curvature and the waves, and the link needs height (or a cellular network from
shore).

## Limits of the model (the «i» on the page)

- **Line of sight only.** With a Fresnel clearance below 0.6 the result is optimistic (diffraction is
  missing); beyond the horizon the page says «fora do modelo».
- **No evaporation duct** (frequent over the Atlantic; it extends the range) and **no statistical
  fading**: a margin of at least 10 dB is recommended.
- **Cellular by MCL** with a 17 dBi base-station antenna; real base stations are down-tilted towards land,
  so at sea the real margin is smaller.

## JavaScript port and tests

`testes/test_fisica_js.py` runs `fisica.js` and `local.js` in headless Edge and compares them with the
Python:

- the reference table above;
- 200 random link budgets (technology, distance, heights, k, Hs, tide, SF, polarisation, gain, pointing
  error): every dB quantity within 0.01 dB, and the out-of-model cases identical;
- three complete loss curves (301 points);
- 60 random requests through `local.js` against `api/radio.py`, object by object.

`radio/test_fisica.py` holds the hand-checked values of the physics itself (`python -I radio/test_fisica.py`).

## References

- ITU-R P.527, *Electrical characteristics of the surface of the Earth* (sea-water permittivity and
  conductivity).
- ITU-R P.453, *The radio refractive index* (effective Earth radius, k-factor).
- ITU-R P.526, *Propagation by diffraction* (Fresnel zones; what the model leaves out).
- Miller, A. R., Brown, R. M. & Vegh, E. (1984). New derivation for the rough-surface reflection coefficient
  and for the distribution of sea-wave elevations. *IEE Proceedings H*, 131(2).
- Beckmann, P. & Spizzichino, A. (1963). *The Scattering of Electromagnetic Waves from Rough Surfaces*.
  Pergamon (divergence factor, specular reflection).
- Parsons, J. D. (2000). *The Mobile Radio Propagation Channel*, 2nd ed. Wiley (two-ray model).
- Semtech AN1200.13, *LoRa Modem Designer's Guide* (time on air); Semtech SX1276 datasheet (SNR limits).
- ETSI EN 300 220-2, *Short Range Devices operating in the 25 MHz to 1 000 MHz range* (EIRP and duty cycle
  in the 868 MHz band).
- 3GPP TR 45.820 (NB-IoT) and TR 36.888 (LTE-M): coverage targets and maximum coupling loss.
