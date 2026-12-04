# Architecture

The project has two halves that share the same physics and the same data format:

- **with a server** (the full stack): a Python simulator writes one sample per second to InfluxDB, and a
  FastAPI service serves the two web pages and the live data;
- **without a server** (GitHub Pages, or any static file server): the same pages play back recordings of
  the simulator and compute the radio link in the browser.

```
                     ┌────────────────────────── with a server ──────────────────────────┐
  gerador/ (Python)  │  1 sample/s   ┌──────────┐        ┌──────────────────────────────┐ │
  wind, waves,  ─────┼──────────────▶│ InfluxDB │◀───────│ api/ (FastAPI)               │ │
  turbines,          │               └──────────┘        │  /api/estado, /api/historico │ │
  platforms,         │                     ▲             │  /api/cenario, /api/radio/…  │ │
  mooring lines      │                     │             │  + serves web/               │ │
                     │               ┌──────────┐        └──────────────┬───────────────┘ │
                     │               │ Grafana  │ (optional)            │                 │
                     │               └──────────┘                       │                 │
                     └──────────────────────────────────────────────────┼─────────────────┘
                                                                        ▼
                                                    web/ (Three.js pages in the browser)
                                                                        ▲
                     ┌─────────────────────── without a server ─────────┼─────────────────┐
                     │  web/dados/config.json          (geometry, parameters, field list)  │
                     │  web/dados/gravados/*.json      (20 min of each scenario, 1 sample/s)│
                     │  web/radio/fisica.js            (the radio physics, ported)          │
                     └────────────────────────────────────────────────────────────────────┘
```

## Components

| Folder | What it is |
|---|---|
| `gerador/` | The simulator (`python -m gerador`). One call to `Parque.passo()` advances 1 s and returns the sample: 25 series, 130 fields. All parameters and axis conventions are in `gerador/parametros.py`. |
| `api/` | FastAPI (`python -m api`): latest state, history, health, configuration, scenarios, radio link; also serves `web/`. |
| `radio/` | The radio-link physics (`fisica.py`, standard library only) and its tests. It is the reference: the API calls it, and `web/radio/fisica.js` is a line-by-line port. |
| `web/` | The two pages: the wind farm (`index.html`, `js/`) and the radio link (`radio/`). Three.js 0.170 is vendored in `web/vendor/` (no CDN). The 3D model of the floating unit is `web/modelos/unidade_flutuante.glb`. |
| `web/dados/` | The static data for server-less mode, produced by `infra/gravar_dados.py`. |
| `infra/` | Start/stop scripts (Windows), the Grafana dashboard generator, the bucket retention script, the recording and screenshot scripts. |
| `testes/` | pytest suite: physics, generator, API, and the pages in headless Edge (Playwright). |

## Data model

The simulator writes 7 InfluxDB measurements with tags for the turbine, the mooring line, the current-meter
depth and the cable:

| measurement | tags | fields |
|---|---|---|
| `metoceano` | — | wind speed and direction, turbulence intensity, Hs, Tp, wave direction, surface current, air and water temperature |
| `turbina` | `turbina` = T1, T2, T3 | power, rotor and generator speed, blade pitch, yaw, torque, state, 5 temperatures, tower vibration |
| `plataforma` | `turbina` | surge, sway, heave, roll, pitch, yaw, mean tilt, ballast level in the 3 columns, water alarm |
| `amarracao` | `turbina`, `linha` = 1, 2, 3 | fairlead tension, line angle, length lying on the seabed |
| `corrente_perfil` | `prof` = 10 … 90 m | current speed and direction (seabed current profiler) |
| `cabo` | `cabo` = T1-T2, T2-T3, export | power, maximum temperature (fibre-optic), curvature at the top |
| `parque` | — | total power, energy of the day, availability |

`/api/estado` returns the latest complete second as nested JSON (`estado.turbina.T2.p_kw`,
`estado.amarracao.T2["1"].tensao`, …). The recordings use the same shape, so the pages do not care where a
state came from. `api/esquema.py` lists every field with its name, unit, decimal places and type (number,
angle, integer or state code); the page reads that list from `/api/config`.

## Where the pages get their data (`web/js/fonte.js`)

When a page opens, it first reads `dados/config.json`, which exists in both modes. The API adds an
`X-Parque-Api` header to every response; a static server does not.

- **Header present** → the page asks `/api/config` and `/api/estado`. If the state answers, it is **live**:
  one request per second, interpolated with about 2 s of delay so the motion is smooth. The scenario
  buttons call `POST /api/cenario` and affect everybody watching, because there is one simulator.
- **No header, or no live state** → **recorded data**: the page loads `dados/gravados/indice.json` and the
  chosen recording, and plays it in a loop. The panel says «dados gravados» and the scenario buttons switch
  between the four recordings (normal, nominal wind, storm, calm), only in that browser. The history
  mini-charts of the click cards show the recording instead of the last 6 h.

Because the page never requests `/api/…` on a static server, the browser console stays clean.

The radio page adds one more decision: with a live API it asks `/api/radio/balanco` and `/api/radio/curva`
(Python physics); otherwise it calls `web/radio/js/local.js`, a port of `api/radio.py`, on top of
`web/radio/fisica.js`. The test `testes/test_fisica_js.py` keeps the two implementations equal (see
[radio-link.md](radio-link.md)).

## The recordings

`python infra/gravar_dados.py` runs the simulator in memory (no database), with a fixed seed:

1. 30 min of normal weather, so the oscillators and temperatures settle;
2. the scenario is switched on and left to establish itself (10–15 min: the storm takes 4 min to build up);
3. 20 min are recorded at 1 sample/s.

To loop without a jump, the last 30 s are blended into the 30 s that preceded the start. Each field is
stored as integers (value × scale, with one decimal place more than the display) in successive
differences: four 20-minute recordings take about 1.8 MB. The test suite checks that the files are
reproducible from the current code and that `config.json` matches the API.

## Server-less hosting

All paths in `web/` are relative (GitHub Pages serves the repository under `/<repository>/`). The root
`index.html` redirects to `web/`, and `.nojekyll` stops GitHub Pages from running Jekyll. The radio page
uses `<base href="../">`, which works both at `/radio/` (served by the API) and at `/web/radio/`.

## Conventions

- Simulator frame: x east, y north, z up (m); origin at the centre of the T2 platform, at mean sea level.
- Page and 3D model (glTF): X east, Y up, Z south, so a point (x, y, z) becomes (x, z, −y).
- Wind and waves: direction they come **from**, degrees from north, clockwise. Current: direction it goes **to**.
- Platform angles: roll about x (east), pitch about y (north), yaw about z, right-hand rule; pitch > 0
  tilts the tower to the east.

## Tests

`python -m pytest testes` runs everything. Tests marked `integracao` need InfluxDB, the simulator and the
API running and are skipped otherwise (`-m "not integracao"`). The page tests use Playwright with Microsoft
Edge in headless mode and software WebGL (`--use-angle=swiftshader`); they check that the pages load
without console errors and that the scene matches the numbers, not performance.
