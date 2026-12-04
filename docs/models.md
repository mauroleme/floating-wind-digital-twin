# Physical models

Everything is **simulated**: generic values for an 8 MW-class turbine on a three-column semi-submersible,
plausible but not measured, and not taken from any real wind farm. The farm has 3 turbines of 8.4 MW,
820 m apart on a north–south line, in 95 m of water, about 18 km from the coast. All numbers live in
`gerador/parametros.py` (comments marked «PLANO» are values fixed by the project specification; the others
are generic choices). The simulator advances in steps of 1 s; `python -m gerador.estatistica 5` re-runs the
slow part over 5 simulated years with 10-minute steps to check the calibration.

## Wind (`gerador/metoceano.py`)

- **Slow wind** at hub height: a Gaussian process made of two Ornstein–Uhlenbeck components (synoptic,
  τ = 36 h, 75 % of the variance; mesoscale, τ = 4 h), mapped through its quantiles onto a **Weibull**
  distribution (k = 2, mean 8.0 m/s). The 10-minute means therefore follow the Weibull exactly, with a
  realistic persistence. A weak diurnal cycle (3 %) is added.
- **Gusts**: a first-order process with the standard deviation given by the turbulence intensity and the
  time scale L/v, with L = 340 m (Kaimal integral length scale, IEC 61400-1).
- **Direction**: prevailing from the north-north-west (330°), slow random walk (σ = 45°, τ = 18 h); strong
  wind veers towards the south-west.
- **Profile**: power law with α = 0.11 over the sea, to go from hub height to 10 m (for the waves).
- All processes use the exact discretisation of the Ornstein–Uhlenbeck process, so the same code works
  with steps of 1 s and of 10 min.

## Waves (`gerador/metoceano.py`, `gerador/ondas.py`)

- **Wind sea**: the fully developed significant wave height of Pierson–Moskowitz, Hs = 0.0225 · U₁₀²,
  approached with a lag (3 h to grow, 6 h to decay); peak period Tp = 5 · √Hs.
- **Swell** from the north-west (310°): log-normal Hs (median 1.3 m), Tp = 12 s.
- **Sea surface**: a sum of components drawn from two **JONSWAP** spectra (γ = 3.3 for the wind sea,
  5.0 for the swell), with directional spreading. Frequencies, spreads and phases are fixed; amplitudes and
  mean directions follow the met-ocean state every 30 s. At each platform they give the elevation, the
  surface slope and the horizontal water acceleration that excite the motions. The page draws the same
  wave field.

## Current and temperatures

- **Tide**: M2 period of 12.42 h with a 14.77-day spring–neap modulation (±40 %), 0.25 m/s, flooding
  towards 10°.
- **Wind drift**: 3 % of U₁₀ at the surface, deflected 20° to the right (Ekman), decaying with depth
  (15 m scale). The seabed profiler gives speed and direction at 10, 30, 50, 70 and 90 m.
- **Air and water temperature**: seasonal and daily cycles with small random variations.

## Turbine (`gerador/turbina.py`, `gerador/esteira.py`)

- **Power curve**: P = ½ ρ A (Cp·η) (v³ − v₀³) with Cp·η = 0.40, smoothed into the 8.4 MW rated power
  (P = Pn · x / (1 + x¹⁰)^(1/10)); cut-in 4 m/s, rated at about 12 m/s, cut-out when the 10-minute mean
  exceeds 25 m/s or a gust exceeds 32 m/s, restart below 20 m/s after 10 minutes.
- **Control**: rotor speed 5–12 rpm following the optimal tip-speed ratio (8), blade pitch at 0° below
  rated and rising above it (4 °/s), yaw following a 60 s filtered wind direction with an 8° dead band
  (0.3 °/s). Gearbox ratio 40.
- **Thrust**: Ct = 0.78 below rated, falling above it; it tilts the platform and pushes it downwind.
- **Wakes**: **Jensen** (top-hat) model with a decay constant k = 0.05, typical offshore, when the wind
  blows along the line of turbines.
- **States**: waiting for wind, producing, stopped by high wind, maintenance, fault.
- **Temperatures** (main bearing, gearbox, generator, converter, nacelle): first-order responses to the
  losses, which scale with power, on top of the air temperature (time constants from 15 min to 2 h).
- **Events**: random faults (about one every 12 days of production per turbine), scheduled maintenance,
  occasional water alarms in the columns.
- **Calibration**: over 5 simulated years the capacity factor is 36 % with a mean wind of 8.1 m/s.

## Platform (`gerador/plataforma.py`)

- **Heave, roll, pitch and yaw** are second-order oscillators with their own natural periods (heave 20 s,
  roll and pitch 30 s, yaw 60 s) and damping ratios (10–15 %), excited by the waves, and roll and pitch also
  by the rotor thrust moment and the ballast.
- **Surge and sway** are held by the three mooring lines: the restoring force is the sum of the horizontal
  components of the line tensions, so the offset and the tension of each line come from the same
  calculation. The mass (with added mass) is tuned for a surge period of about 100 s. Mean wave drift
  (∝ Hs²), slow drift at the surge resonance and current drag are included.
- **Active ballast**: water is pumped between the three columns to correct the mean tilt slowly (switches
  on above 1°, off below 0.3°).

## Mooring lines (`gerador/catenaria.py`)

Each line is an inextensible **catenary** on a flat seabed (chain, 2.9 kN/m submerged, 700 m long,
anchor at 95 m), with a horizontal pretension of 700 kN. With a = H/w (horizontal tension over weight per
metre) and h the height of the fairlead above the anchor:

- part of the line on the seabed: Ls = √(h² + 2ha), X = L − Ls + a·asinh(Ls/a);
- fully suspended: √(L² − h²) = 2a·sinh(X/2a).

The horizontal distance X grows with a in both regimes, so a table inverts it. Tension, line angle and
length on the seabed come out of the platform offset. The page draws the **same** curve with the same
parameters (`web/js/catenaria.js`), so the shape always matches the value of the load cell. The colour scale
goes up to 7.5 MN (about the breaking load of a 130 mm R3 chain over a safety factor of 1.7); the storm
brings the most loaded lines close to it.

## Dynamic cables (`gerador/cabos.py`)

Inter-array cables T1–T2 and T2–T3 and the export cable, in a lazy-wave shape with buoyancy modules.
Temperature is a first-order response to losses proportional to the square of the current (35 °C above the
water at rated power); the curvature at the top follows the platform motion.

## Scenarios (`gerador/cenarios.py`)

The presentation scenarios force the "background" quantities (mean wind, wind sea and swell) while gusts,
direction, current and everything the turbines and platforms do keep coming from the simulation. A weight
rises over a ramp, stays at 1 and falls back at the end:

| Scenario | Target | What happens |
|---|---|---|
| Nominal wind | 14 m/s | the three turbines at rated power |
| Storm | 34 m/s, Hs ≈ 8 m | turbines cut out, the mooring lines get close to the limit; the sea builds up over 4 min so the platform does not jerk the lines |
| Calm | 1.5 m/s, almost flat sea | turbines wait for wind |
| Maintenance of T2 | — | T2 stops with the blades feathered |

## Limitations

- Platform motions are decoupled linear oscillators, not a radiation–diffraction model (no hydrodynamic
  coefficients, no coupling between degrees of freedom, no second-order wave loads beyond a simple drift).
- Mooring lines are quasi-static and inextensible: no line dynamics, no elasticity, no seabed friction.
- The aerodynamics is a power curve and a thrust coefficient, not blade-element momentum; no controller
  for platform-pitch damping.
- The wind field is a single point series with a Jensen wake; no spatial turbulence.
- Temperatures and cable models are first-order and only qualitative.

## References

- IEC 61400-1, *Wind energy generation systems – Part 1: Design requirements* (Kaimal turbulence model).
- IEC 61400-3-1, *Design requirements for fixed offshore wind turbines* (wind profile over the sea).
- Hasselmann, K. et al. (1973). *Measurements of wind-wave growth and swell decay during the Joint North
  Sea Wave Project (JONSWAP)*. Deutsche Hydrographische Zeitschrift, A8(12).
- Pierson, W. J. & Moskowitz, L. (1964). A proposed spectral form for fully developed wind seas.
  *Journal of Geophysical Research*, 69(24).
- Jensen, N. O. (1983). *A note on wind generator interaction*. Risø-M-2411; Katić, I., Højstrup, J. &
  Jensen, N. O. (1986). A simple model for cluster efficiency. *EWEC'86*.
- Faltinsen, O. M. (1990). *Sea Loads on Ships and Offshore Structures*. Cambridge University Press.
- Irvine, H. M. (1981). *Cable Structures*. MIT Press.
- Robertson, A. et al. (2014). *Definition of the Semisubmersible Floating System for Phase II of OC4*.
  NREL/TP-5000-60601 (proportions of the semi-submersible).
- Burton, T. et al. (2011). *Wind Energy Handbook*, 2nd ed. Wiley.
