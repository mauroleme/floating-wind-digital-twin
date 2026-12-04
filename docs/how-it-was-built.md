# How it was built

This page follows the project from the reference material to the two web pages: how the 3D model was
made, how it reaches the browser, and how the simulated data travel from the simulator to the screen.

```mermaid
flowchart LR
  ref["References<br/>photos · NREL OC4 · GrabCAD turbine"] --> fusion["Models created in Autodesk Fusion"]
  fusion --> exp["cad/exportar_malhas_unidade_fusion.py<br/>one mesh per body"]
  exp --> glb["cad/gerar_glb_unidade.py<br/>binary glTF 2.0"]
  glb --> page["web/ pages<br/>Three.js + GLTFLoader"]
  fusion --> step["cad/step/<br/>STEP AP214"]
  sim["gerador/<br/>simulator, 1 Hz"] --> influx[("InfluxDB")]
  influx --> api["api/<br/>FastAPI"]
  influx --> grafana["Grafana"]
  api --> page
  fisica["radio/fisica.py"] --> api
  fisica -.->|"ported, tested"| js["web/radio/fisica.js"]
  rec["web/dados/<br/>recordings"] -.->|"GitHub Pages"| page
  js -.->|"GitHub Pages"| page
```

## 1. References

Nothing in the model comes from a real wind farm or a company. Four kinds of public material were used:

- **Photographs** of floating wind farms on three-column semi-submersible platforms, for the general look:
  the tower standing on one of the outer columns, the horizontal and diagonal bracing, the access platform,
  the colours.
- **Proportions** of the **OC4 DeepCwind** semi-submersible, the public reference design from NREL
  (Robertson et al., 2014, NREL/TP-5000-60601; see [models.md](models.md#references)). The columns stand 28.87 m from
  the centre, 50 m apart, as in OC4, and the draft and freeboard are close to its values (19.2 m and 11 m
  here). The OC4 geometry itself was used only as a reference for proportions; the model was drawn from
  scratch.
- **The turbine** is based on [«Wind Turbine»](https://grabcad.com/library/wind-turbine-146) by Joost, on
  GrabCAD (90 m hub height, 120 m rotor in the original), scaled up to a **164 m rotor** and adapted: new
  hollow nacelle shell with an interior, hub with a pitch system, blades split at the tip for the red
  marking.
- **Generic values for an 8 MW-class turbine**: 8.4 MW rated power, hub at 104 m above the water, rotor
  speed 5–12 rpm, a nacelle of about 14 × 6 × 8 m, rotor tilt 5° and blade cone 3°, lowest blade tip
  22 m above the water.

## 2. Modelling in Autodesk Fusion

The floating unit (platform + turbine) was modeled in **Autodesk Fusion**, both by hand and with the help of 
Python scripts that use the **Fusion API** (`adsk.core`, `adsk.fusion`), run from *Scripts and Add-Ins*. 
When script is used, each part is created as a component with its bodies at known coordinates, so the model 
can be changed by editing numbers and running the script again. The page uses the same unit three times.

**Conventions**: metres, **Y up**, right-handed, the same as glTF and Three.js, so nothing has to be
converted later. The origin is the centre of the column triangle, at the waterline: it is the point that
moves with the platform's surge, sway, heave, roll, pitch and yaw. With nacelle yaw 0 the rotor faces −X.

**Hierarchy.** Component names become node names in the 3D file, and the page finds the parts by name:

```text
unidade_flutuante
├── coluna_1_torre, coluna_2, coluna_3    columns Ø10 m, heave plates 16 × 16 m
├── estrutura                             upper beams, lower pontoons, diagonals, access platform
├── amarracao_1..3                        fairlead and load cell of each mooring line
├── lastro_1..3                           ballast water, scaled in height with the ballast level
├── ancora_1..3, cabo_dinamico, adcp      fixed to the seabed or hanging below the platform
└── turbina                               on top of column 1, 11.8 m above the water
    ├── torre                             89.72 m cone, Ø7.0 → Ø5.3 m, carries the yaw ring
    └── nacelle                           yaw: turns about its local Y
        ├── casca, casca_corte            shell, in two halves for the cut-away view
        ├── trem_potencia                 main bearing, gearbox, generator (fixed)
        ├── veio_lento, veio_rapido       main shaft and high-speed shaft (turn about local X)
        ├── interior, mastro_meteo        frame, converter, cabinets, crane; met mast
        ├── anemometro, cata_vento        turn with the wind
        └── rotor                         turns about local X (the shaft axis, tilted 5°)
            └── pa_1..3                   pitch: each blade turns about its local Y (root → tip)
```

**Pivots.** Every part that moves is a component whose **origin is its pivot** and whose local axis is
its rotation axis. The page then animates a part by setting a single angle on a single node: no offsets,
no extra matrices.

**Mechanisms.** The gears have real tooth counts, and their speeds follow from them:

| Part | Turns with | Angle |
|---|---|---|
| pitch pinions (`pinhao_pitch_1..3`) | the hub | −8 × pitch (ring of 96 teeth, pinion of 12) |
| yaw pinions (`pinhao_yaw_1..4`) | the nacelle | 10 × yaw (ring of 120 teeth on the tower, pinion of 12) |
| planet carrier (`portador_satelites`) | the rotor | rotor angle |
| planets (`satelite_1..3`, 36 teeth) | the carrier | −96/36 = −2.667 × rotor angle |
| sun (`solar`, 24 teeth) | the output shaft | (1 + 96/24) = 5 × rotor angle |

Under the water there are the ballast in each column, three drag anchors, the dynamic cable in a
«lazy wave» shape with its buoyancy modules, and a current profiler on the seabed. The mooring chains,
the cable itself and the seabed exist in Fusion only as a reference: the page computes and draws them
from the data (the chains as catenaries whose shape follows the tension).

A few lessons from driving Fusion by script: a *Part* document accepts a single component (switch the
design intent to *Hybrid* and use direct modelling); `addExistingComponent` on a nested component places
the occurrence in the wrong spot, so parts are copied with `addNewComponent` and a copy of the body; and
the bounding box of a rotated occurrence is loose, so it cannot be used to check copies.

## 3. From CAD to the browser

```mermaid
flowchart LR
  A["Fusion document<br/>unidade_flutuante"] -->|"exportar_malhas_unidade_fusion.py<br/>(runs inside Fusion)"| B["cad/malhas/<br/>manifesto.json + .pos .nrm .idx"]
  B -->|"gerar_glb_unidade.py<br/>(numpy)"| C["web/modelos/<br/>unidade_flutuante.glb"]
  C -->|"GLTFLoader"| D["Three.js scene<br/>3 units"]
```

**`cad/exportar_malhas_unidade_fusion.py`** runs inside Fusion with the document open. It walks the
occurrence tree from the root and, for every visible body, asks Fusion's mesh calculator for a triangle
mesh (normal quality). Each body becomes three raw binary files in `cad/malhas/`: positions and normals as
float32 (Fusion works in centimetres) and triangle indices as uint32. A `manifesto.json` keeps the tree:
for each occurrence its name, its 4 × 4 matrix relative to the parent, and its bodies with their colour
(the albedo of the Fusion appearance) and appearance name. What the page draws by itself (the seabed, the
chains, the cable) is left out.

**`cad/gerar_glb_unidade.py`** uses only numpy and the standard library, and writes the **binary glTF 2.0**
file itself, without a 3D library or a converter:

- **one node per Fusion occurrence**, named after the component, with the translation (centimetres →
  metres) and the rotation (a quaternion computed from the matrix) relative to its parent, which keeps
  every pivot exactly where it was modelled;
- **one child node per body**, with a mesh of positions, normals and indices;
- **materials** in the glTF metallic-roughness model: the colour converted from sRGB to linear, steel and
  gold-coloured appearances metallic, the rest matte;
- **`extras`** on the nodes that show data: a description and the list of fields to display (for example
  `pa_1` → `turbina/pitch`, `gerador` → `turbina/t_gerador`, `turbina/rpm_gerador`, `turbina/p_kw`). The
  table lives in the script (`PECAS`);
- the file layout by hand: a 12-byte header, a JSON chunk and a binary chunk, each padded to 4 bytes.

At the end the script checks that every node the page looks for exists. The result is about 2.5 MB:
133 nodes, 91 meshes, 14 materials and about 69 000 triangles.

**In the page**, Three.js's `GLTFLoader` reads the file. It turns each glTF node into an `Object3D` with the
same name and pivot, and copies the `extras` into `userData`; a click on any part walks up to the nearest
node with `userData.dados` and shows those fields with their live values and history. The page clones
the unit three times and, every frame, sets the platform motion on the root and one angle on each moving
node (yaw, rotor, pitch, gears). If the file cannot be loaded, or with `?modelo=formas` in the address, the
page builds the same hierarchy from simple shapes.

## 4. The STEP file

`cad/step/unidade_flutuante.step` is the whole unit exported from Fusion as **STEP AP214**: 40
components and 85 bodies, in the unit's coordinates, in metres. It leaves out the parts derived from the
GrabCAD turbine (tower, nacelle shell, hub and blades), which keep their author's terms; download the
original from GrabCAD for those. It also leaves out the seabed.

It opens in [FreeCAD](https://www.freecad.org/) (*File → Open*) or, without installing anything, in the
[Autodesk Viewer](https://viewer.autodesk.com/) in the browser.

## 5. The data: simulator → InfluxDB → API → page

```mermaid
flowchart LR
  G["gerador/<br/>Parque.passo(), 1 s"] -->|"line protocol<br/>130 fields/s"| I[("InfluxDB<br/>bucket parque_eolico")]
  I -->|"Flux"| A["api/ (FastAPI)"]
  I -->|"Flux"| F["Grafana"]
  A -->|"JSON, 1×/s"| P["web/ page"]
```

**The simulator** (`gerador/`, `python -m gerador`) runs the physical models described in
[models.md](models.md). Each call to `Parque.passo()` advances one second and returns one sample: 25
series and 130 fields (wind, waves, current, three turbines, three platforms, nine mooring lines, the
current profile, three cables and the farm totals). It keeps pace with the clock and, on start, can fill
the last hours so the charts are not empty.

**InfluxDB** is a **time-series database**: it stores values stamped with a time, it is built to append
new points quickly and to answer questions over time ranges («the last value», «the mean every minute for
the last 6 hours»), and it deletes old data by itself. Its vocabulary:

- **bucket**: the database, with its retention period. Here `parque_eolico` keeps **30 days**
  (`infra/configurar_bucket.py`), about 11 million values a day;
- **measurement**: the equivalent of a table, here one per subsystem (`turbina`, `plataforma`,
  `amarracao`, …; the full list is in [architecture.md](architecture.md));
- **tags**: indexed labels that say which object a value belongs to (`turbina=T2`, `linha=1`);
- **fields**: the values themselves (`p_kw`, `pitch`, `tensao`);
- **timestamp**: here in whole seconds, one sample per second (1 Hz).

The simulator writes in **line protocol**, one line per measurement and tag set, through the official
Python client, in batches:

```text
turbina,turbina=T2 p_kw=8400,rpm_rotor=11.8,pitch=3.2 1781872200
```

The API reads with **Flux**, InfluxDB's query language. The latest state is the last complete second; the
history for a mini-chart is reduced to about 300 points by the database itself:

```text
from(bucket: "parque_eolico") |> range(start: -6h)
  |> filter(fn: (r) => r._measurement == "turbina" and r._field == "p_kw" and r.turbina == "T2")
  |> aggregateWindow(every: 72s, fn: mean, createEmpty: false)
```

**Grafana** reads InfluxDB directly, with its own Flux queries: it does not go through the API. Its
dashboard is a JSON file generated by `infra/grafana/gerar_painel.py`.

## 6. FastAPI, for those who have never used it

[FastAPI](https://fastapi.tiangolo.com/) is a Python framework for web APIs. You write ordinary functions
and put a decorator on them with the HTTP method and the path. FastAPI reads the function's parameters
(with their type hints) from the query string, checks and converts them, calls the function and sends
the returned dictionary back as JSON:

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/api/radio/curva")
def radio_curva(tec: str = "lora", h_plat: str = "100", h_costa: str = "30"):
    ...                                   # GET /api/radio/curva?tec=lora&h_plat=100
    return {"d_km": [...], "perda_db": [...]}   # a dict becomes JSON
```

It also writes the documentation by itself: `/api/docs` lists every endpoint and lets you try it in the
browser.

FastAPI does not listen on a port by itself. That is the job of **uvicorn**, an ASGI server: it accepts the
HTTP connections and hands each request to the app. `python -m api` (in `api/__main__.py`) just starts
uvicorn with the app from `api/main.py`, on port 8200 and on `127.0.0.1` unless told otherwise.

The endpoints that exist:

| Method | Path | Returns | Used by |
|---|---|---|---|
| GET | `/api/estado` | the latest complete second: all 130 fields as nested JSON, plus the running scenario | the wind-farm page, once per second |
| GET | `/api/historico?medida=…&campo=…&horas=6&pontos=300` (+ `turbina`, `linha`, `prof`, `cabo`) | one field over the last hours, reduced to at most `pontos` points | the history chart of the click cards |
| POST | `/api/cenario?nome=…&minutos=…` (or a JSON body) | starts a scenario, or ends it with `nome=normal`; returns the scenario now running | the scenario buttons |
| GET | `/api/cenario` | the running scenario, the ones available, and what the simulator has applied | checks and tests |
| GET | `/api/radio/balanco?tec=…&sf=…&h_plat=…&h_costa=…&antena=…&d_km=…` (+ `k`, `pol`, `hs`, `mare`, `apont`) | the radio link budget, with the current wave height, tide and pointing error | the radio page |
| GET | `/api/radio/curva?tec=…&h_plat=…&h_costa=…` (+ `k`, `pol`, `hs`, `mare`) | path loss against distance from 0.5 to 60 km: free space and two-ray | the radio page chart |
| GET | `/api/saude` | the state of the simulator and of the database (503 if something is wrong) | monitoring |
| GET | `/api/config` | geometry, parameters and the list of fields with names, units and decimals | both pages, on start |
| GET | `/api/docs` | the interactive documentation | people |
| GET | `/`, `/radio/`, any other path | the files of `web/`: the two pages, scripts, 3D model, recordings | the browser |

**The page asks once per second.** `web/js/dados.js` calls `fetch('api/estado')` every second, keeps the
last samples and draws the scene about 2 s behind the newest one, interpolating between samples so the
motion stays smooth. The scenario buttons send a `POST /api/cenario`; the API writes the request to a small
file that the simulator reads, because they are two separate processes, and there is one simulator for
everybody watching.

**The radio endpoints call `radio/fisica.py`.** `api/radio.py` checks and converts the query, takes the
current wave height, tide and platform motion from the latest state (the motion gives the antenna pointing
error), chooses the antenna gain and beamwidth (omni or Yagi) and then calls `balanco()` or `curva_perda()`
from `radio/fisica.py`.

**The same app serves the pages.** The last line of `criar_app()` mounts the `web/` folder as static files
at `/`, after the API routes: a request to `/api/…` reaches a function, anything else is a file. A small
middleware adds `Cache-Control: no-cache` and an `X-Parque-Api` header to every response; the page looks
for that header to know that there is a live API behind it (see section 8).

## 7. The radio link

`radio/fisica.py` is the **source of truth** for the radio physics: Earth curvature, Fresnel zone, sea
reflection, two-ray loss, LoRa sensitivity and time on air, EIRP and duty-cycle limits. It uses only the
Python standard library and has its own tests (`radio/test_fisica.py`). The model and its references are
in [radio-link.md](radio-link.md).

GitHub Pages cannot run Python, so the radio page carries a **JavaScript port**: `web/radio/fisica.js`
translates `fisica.py` line by line (including the complex arithmetic of the reflection coefficient), and
`web/radio/js/local.js` translates `api/radio.py`. `testes/test_fisica_js.py` loads the JavaScript in Edge
and compares it with the Python: the reference values in [radio-link.md](radio-link.md), 200 random link
budgets (every quantity in dB within 0.01 dB), whole loss curves, and `local.js` against `api/radio.py`.
A change to the physics is made in Python first; the test fails until the port follows.

## 8. GitHub Pages, without a server

On GitHub Pages there is no API and no database. The pages decide at start (`web/js/fonte.js`): they read
`dados/config.json`, which exists in both cases, and look for the `X-Parque-Api` header. Without it, they
never request `/api/…`:

- the wind-farm page plays back **recordings**: 20 minutes of each scenario (normal, nominal wind, storm,
  calm), generated by `infra/gravar_dados.py` from the same simulator with a fixed seed, stored as
  delta-encoded integers (about 1.8 MB in total) and looped without a visible jump;
- the radio page computes the link in the browser with `fisica.js` and `local.js`.

All paths in `web/` are relative, the root `index.html` redirects to `web/`, and `.nojekyll` stops GitHub
Pages from processing the files. Details in [architecture.md](architecture.md).

## 9. Tests

The tests use **pytest**. The simulator, the catenary, the API (with a fake database) and the radio physics
are tested in Python. The pages are tested in Microsoft Edge without a window, driven by
**[Playwright](https://playwright.dev/python/)**, with software WebGL: the tests open each page with the
API and from `python -m http.server`, check that the console has no errors, that nothing asks for `/api/…`
on the static server, that the scene follows the numbers (a platform pitch, a tension, a scenario button)
and that the radio page shows the reference values. Tests marked `integracao` need the full stack
(InfluxDB, simulator and API) and are skipped without it:

```bash
python -m pytest testes -m "not integracao"
```
