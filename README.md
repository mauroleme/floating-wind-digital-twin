# Floating wind farm — demonstration with simulated data

A 3D digital-twin demonstration of an offshore floating wind farm: **3 turbines of 8.4 MW on
semi-submersible platforms, about 18 km off the coast**. A Python simulator produces 130 measurements per
second (wind, waves, current, turbines, platform motions, mooring-line tensions, cables), and two Three.js
pages show them in 3D. The second page follows the data of the mooring-line load cells as they travel to
the shore by radio, with a link budget computed from first principles.

> **Simulated data, with no connection to any company or real wind farm.**

**Live demo (GitHub Pages, recorded data):**
- the wind farm: <https://mauroleme.github.io/floating-wind-digital-twin/>
- the radio link: <https://mauroleme.github.io/floating-wind-digital-twin/web/radio/>

The user interface and the code comments are in Portuguese; the documentation is in English
([versão portuguesa deste ficheiro](README.pt.md)).

![The wind farm](docs/imagens/parque.png)

| | |
|---|---|
| ![Turbine](docs/imagens/turbina.gif) | ![Nacelle, translucent](docs/imagens/nacelle_translucida.png) |
| ![Under water](docs/imagens/submersa.png) | ![Storm](docs/imagens/tempestade.png) |
| ![Radio link: path, Fresnel zone and link budget](docs/imagens/radio_percurso.png) | ![Radio link: gateway on the deck, Fresnel zone obstructed](docs/imagens/radio_conves_obstruido.png) |

## What it does

- **Wind farm page**: three floating units moving with the data in six degrees of freedom; rotors, blade
  pitch and nacelle yaw; mooring lines drawn as the catenary their tension gives them, with load cells
  coloured by tension; ballast, anchors, dynamic cables and a seabed current profile under the water;
  nacelle in cut-away, translucent and temperature modes, with the pitch system and planetary gearbox
  turning; click on any part for its live values and history.
- **Scenarios**: nominal wind, storm (turbines cut out, waves of 8 m, mooring lines near their limit),
  calm, maintenance of one turbine.
- **Radio link page**: line of sight and first Fresnel zone over a curved Earth (adjustable k-factor and
  vertical exaggeration), sea reflection with roughness, two-ray path loss, link budget for LoRa (SF7–12),
  NB-IoT, LTE-M and 4G, omni or Yagi antenna with the pointing error caused by the platform motion, duty
  cycle in real time, and the packets carrying the measured tensions.
- **Two ways to run**: the full stack (simulator → InfluxDB → FastAPI → pages, plus a Grafana dashboard),
  or the pages alone from any static server, playing back 20-minute recordings of each scenario and
  computing the radio link in the browser.

## Architecture

```
gerador/ (Python simulator) ──1 sample/s──▶ InfluxDB ◀── api/ (FastAPI) ──▶ web/ (Three.js pages)
                                               ▲
                                            Grafana (optional)

without a server:  web/dados/ (recordings + configuration)  +  web/radio/fisica.js  ──▶ web/
```

Details: [docs/architecture.md](docs/architecture.md).

## Physical models

- **Wind**: Weibull-distributed slow wind (two Ornstein–Uhlenbeck scales mapped by quantiles), gusts with
  the Kaimal length scale of IEC 61400-1, slowly turning direction, power-law profile over the sea.
- **Waves**: wind sea growing towards the Pierson–Moskowitz state with a lag, plus north-westerly swell;
  sea surface as a sum of JONSWAP components.
- **Current**: M2 tide with spring–neap modulation plus Ekman wind drift, decaying with depth.
- **Turbine**: generic 8.4 MW power curve (cut-in 4 m/s, rated ~12 m/s, cut-out 25 m/s), variable speed
  5–12 rpm, pitch and yaw control, thrust, Jensen wakes, first-order temperatures, faults and maintenance.
  Capacity factor over 5 simulated years: 36 %.
- **Platform**: second-order oscillators for heave, roll, pitch and yaw (20, 30, 30 and 60 s); surge and
  sway restrained by the mooring lines; active ballast.
- **Mooring lines**: inextensible catenary with a part lying on the seabed; tension, angle and grounded
  length from the platform offset; the page draws the same curve.
- **Radio**: spherical Earth (k·R), Fresnel clearance, two-ray model with the sea-water Fresnel coefficient,
  divergence and Miller–Brown roughness; LoRa sensitivity and time on air (Semtech), ETSI EIRP and duty-cycle
  limits, 3GPP maximum coupling loss for the cellular options.

Details and references: [docs/models.md](docs/models.md) and [docs/radio-link.md](docs/radio-link.md).
How to use the pages: [docs/user-guide.md](docs/user-guide.md).

## How it was built

```mermaid
flowchart LR
  ref["Photos · NREL OC4 · GrabCAD turbine"] --> fusion["Autodesk Fusion<br/>Python API scripts"]
  fusion --> glb["Meshes per body →<br/>binary glTF (numpy)"]
  fusion --> step["STEP AP214"]
  glb --> page["Three.js pages"]
  sim["Python simulator, 1 Hz"] --> influx[("InfluxDB")]
  influx --> api["FastAPI"] --> page
  influx --> grafana["Grafana"]
```

- The floating unit was modelled in **Autodesk Fusion** by Python scripts, with OC4 DeepCwind proportions
  and a GrabCAD turbine scaled to a 164 m rotor; every moving part is a component whose origin is its pivot.
- A script inside Fusion exports one mesh per body; `cad/gerar_glb_unidade.py` writes the **binary glTF**
  itself with numpy, one node per component, with each part's data fields in the glTF `extras`.
- The 3D page loads it with Three.js's `GLTFLoader`, clones it three times and animates each node with one
  angle. A STEP (AP214) of the unit, without the GrabCAD parts, is in `cad/step/`.
- The simulator writes 130 fields per second to **InfluxDB**; **FastAPI** serves the latest second, the
  history, the scenarios and the radio link budget (from `radio/fisica.py`), and also the pages.
- On GitHub Pages the same pages use recordings and a JavaScript port of the radio physics, tested
  against the Python.

The whole story: [docs/how-it-was-built.md](docs/how-it-was-built.md).

## How to run

### Just the pages (no database)

Any static file server at the repository root works, as on GitHub Pages:

```bash
python -m http.server 8000
# then open http://127.0.0.1:8000/  (wind farm) and http://127.0.0.1:8000/web/radio/  (radio link)
```

### The full stack (Windows or Linux)

Requirements: Python 3.10 or newer, [InfluxDB 2.x](https://docs.influxdata.com/influxdb/v2/install/)
running locally, and optionally Grafana.

1. In InfluxDB, create the organisation `demo`, the bucket `parque_eolico` and a token that can read and
   write it.
2. Create a virtual environment and install the packages:

   ```bash
   python -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   python -m pip install -r infra/requirements.txt
   ```

3. Give the connection to the simulator and the API, either as environment variables or in
   `<work folder>/segredos/credenciais.env` (`KEY=value` lines; never commit it):

   ```bash
   export INFLUX_TOKEN=...            # Windows PowerShell: $env:INFLUX_TOKEN = "..."
   ```

4. Start the simulator (it fills the last hour first) and the API, in two terminals:

   ```bash
   python -m gerador --preencher-horas 1
   python -m api --porta 8200           # add --anfitriao 0.0.0.0 to open it to the network
   ```

5. Open <http://127.0.0.1:8200/> and <http://127.0.0.1:8200/radio/>; the API documentation is at
   `/api/docs`.

On Windows, `infra\arrancar.ps1` and `infra\parar.ps1` start and stop both as hidden background processes,
and `infra\arranque_automatico.ps1 -Instalar` (as administrator) creates a scheduled task that starts them
after a reboot.

**Grafana** (optional): add an InfluxDB (Flux) data source with uid `influx-parque`, and a dashboard
provider pointing to `infra/grafana/`; `python infra/grafana/gerar_painel.py` regenerates the dashboard.

### Configuration

| Variable | Default | Used by |
|---|---|---|
| `PARQUE3D_RAIZ` | `~/parque3d` (the Windows scripts: the folder above the repository) | simulator state, scenario requests, credentials file |
| `INFLUX_URL`, `INFLUX_ORG`, `INFLUX_BUCKET`, `INFLUX_TOKEN` | `http://127.0.0.1:8086`, `demo`, `parque_eolico`, — | simulator and API (override the credentials file) |
| `PARQUE3D_PORTA`, `PARQUE3D_ANFITRIAO` | `8200`, `127.0.0.1` | API |
| `PARQUE3D_PYTHON` | the `.venv`, then `python` on the PATH | Windows scripts |

### Tests

```bash
python -m playwright install msedge   # only if Microsoft Edge is not installed: the page tests use it, headless
python -m pytest testes -m "not integracao"   # without InfluxDB
python -m pytest testes                       # everything, with the full stack running
```

The suite covers the physics (`radio/test_fisica.py`), the simulator, the API, the JavaScript port of the
radio physics against the Python one, and both pages in headless Edge, with the API and from a static
server.

### Regenerating the static data and the screenshots

```bash
python infra/gravar_dados.py      # web/dados/: configuration and 20 min of each scenario (~1.8 MB)
python infra/capturas_docs.py     # docs/imagens/ (the GIF needs: python -m pip install pillow)
```

## Limitations

- Platform motions are decoupled linear oscillators and mooring lines are quasi-static catenaries: good for
  showing the behaviour, not for design.
- Aerodynamics is a power curve and a thrust coefficient; the wind is a point series with a simple wake
  model.
- The radio model is line of sight only: no diffraction, no evaporation duct, no fading statistics; the
  cellular options use 3GPP maximum coupling losses with an idealised base station.
- The recordings on GitHub Pages loop 20 minutes of each scenario; the live data need the full stack.
- Software WebGL works but is slow; a GPU makes the pages smooth.

## Credits

- 3D turbine: based on [«Wind Turbine»](https://grabcad.com/library/wind-turbine-146) by Joost, on GrabCAD,
  scaled and adapted for this project.
- [Three.js](https://threejs.org/) 0.170 (MIT licence), vendored in `web/vendor/three/`.
- [FastAPI](https://fastapi.tiangolo.com/), [InfluxDB](https://www.influxdata.com/),
  [Grafana](https://grafana.com/), [Playwright](https://playwright.dev/), NumPy, SciPy and pandas.

## Licence

The code is released under the [MIT licence](LICENSE). Third-party material keeps its own terms: Three.js
(MIT, see `web/vendor/three/LICENSE`) and the turbine model from GrabCAD on which the 3D model is based.
