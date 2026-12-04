# User guide

Two pages, in Portuguese, for any recent browser (Edge, Chrome, Firefox; a GPU helps but is not required):

- **the wind farm** (`web/`, or `/` when served by the API);
- **the radio link** (`web/radio/`, or `/radio/`), linked from the top-right corner of the first page.

The data are **simulated**: a program computes, second by second, the wind, the waves, the currents and the
behaviour of three 8.4 MW turbines on floating semi-submersible platforms, about 18 km off the coast. There
is no connection to any real wind farm or company. The values are plausible but were not measured.

## Live or recorded

- **With a server** the pages show the simulator live («dados simulados · hh:mm:ss» in the panel). The
  scenario buttons change the simulation for everybody watching, because there is a single simulator.
- **Without a server** (GitHub Pages) the pages play back 20 minutes of each scenario in a loop
  («dados gravados»). The scenario buttons choose which recording plays, only in your browser.

## The wind farm

![Turbine view](imagens/turbina.png)

![Nacelle painted by temperature](imagens/nacelle_temperatura.png)

What you see: three turbines on floating platforms, each held to the seabed (95 m) by three mooring lines
and connected by electrical cables. Everything moves with the data:

- the platforms heave, roll and pitch with the waves, and drift with wind and current;
- the nacelle turns to the wind (yaw), the rotor spins at the computed speed and the blades change pitch;
- the mooring lines take the catenary shape their tension gives them, and their load cells change colour;
- below the water: ballast level inside the columns, anchors, dynamic cables with buoyancy modules and a
  current profile measured by a seabed profiler.

The panel in the lower-left corner shows the total power, the energy of the day, the availability, wind,
waves and the state of each turbine, and the scenario controls.

### Controls

- **Mouse**: drag to rotate, wheel to zoom, right button to pan. On a touch screen: one finger rotates,
  two fingers zoom and pan.
- **Views** (top bar): **Parque** (whole farm), **Turbina**, **Nacelle** (close up, inside) and
  **Submersa** (under water). **T1**, **T2**, **T3** choose the turbine. Moving the camera below the water
  line also switches to the underwater look.
- **Nacelle shell**: **Inteira** (closed), **Corte** (half of the cover removed) or **Translúcida**
  (see-through, with an opacity slider). In the cut and translucent modes the hub and the gearbox also
  become see-through, showing the blade-pitch system and the planetary gears turning.
- **Temperatura** paints the nacelle components by temperature (10 to 90 °C).
- **Cards**: hovering highlights a part; a click opens a card with its current values (turbine, rotor,
  nacelle components, platform, columns, mooring lines and their load cells, anchors, cables, sea,
  met mast, current profiler). «mais» adds the other fields and small history charts. Esc or a click on
  empty space closes it; at most two cards are open.
- **Scenarios**: **Vento nominal** (14 m/s, all turbines at rated power), **Tempestade** (34 m/s, waves of
  about 8 m: the turbines stop for high wind and the mooring lines approach their limit), **Calmaria**
  (1.5 m/s, flat sea), and, with the live server, **Manutenção da T2** and the duration in minutes. When
  the time is up the farm returns to normal weather by itself.
- `?modelo=formas` in the address replaces the detailed 3D model by simple shapes.

## The radio link

The page shows how the tension measurements of the three mooring lines of T2 reach the coast: by cable up
to a gateway on the platform, then by radio over the sea to a mast on the coast. See
[radio-link.md](radio-link.md) for the physics.

- **Views**: **Percurso** (side view of the whole path, with vertical exaggeration so the Earth's
  curvature and the Fresnel zone are visible), **Plataforma** and **Costa**. The «escala vertical» slider
  goes from ×1 to ×50.
- **Left panel**: technology, gateway height (deck or nacelle presets), mast height, distance to the coast
  (10–60 km), Earth factor k, polarisation and platform antenna (omni or Yagi).
- **Right panel**: the link budget, with the margin in colour and a line saying where the gateway is and,
  with the Yagi, why its gain matters or not.
- **Chart**: path loss against distance, with the current point.
- **Packets**: the list in the lower-left corner shows each packet with its time, technology, interval
  since the previous one, received power and the three tensions. They follow the duty-cycle limit in real
  time, so with LoRa SF12 there is one every 115.5 s.
- **«i» / «ver limites»**: the limits of the propagation model.
- The address can set the initial state, for example
  `web/radio/?tec=lora:7&d=30&antena=yagi&hplat=15`, and can force the inputs of the moment:
  `?hs=2.5&mare=0&apont=0` reproduces the reference values (margin 42.7 dB).

| Parameter | Values |
|---|---|
| `tec` | `lora:7` … `lora:12`, `nbiot`, `ltem`, `lte` |
| `d` | distance to the coast, 10–60 km |
| `hplat`, `hcosta` | gateway (5–100 m) and mast (10–100 m) heights |
| `k` | `2/3`, `4/3`, `inf` |
| `pol` | `V`, `H` |
| `antena` | `omni`, `yagi` |
| `hs`, `mare`, `apont` | force Hs (m), tide (m) and pointing error (°) |
| `cenario` | without a server: which recording drives the platform (`normal`, `nominal`, `tempestade`, `calmaria`) |
