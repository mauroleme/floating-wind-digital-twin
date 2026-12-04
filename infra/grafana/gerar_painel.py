"""Gera o painel do Grafana da fase 1: infra/grafana/parque_eolico.json.

    python infra\\grafana\\gerar_painel.py

O Grafana lê o JSON desta pasta por provisionamento (um ficheiro dashboards/*.yaml do Grafana com
path a apontar para infra/grafana) e relê-o em 30 s. Editar aqui e voltar a gerar; as alterações feitas na
interface do Grafana não se gravam. A fonte de dados tem de ter o uid «influx-parque» (InfluxDB, Flux).
"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1]))
from gerador import parametros as P  # noqa: E402

DS = {"type": "influxdb", "uid": "influx-parque"}
BUCKET = "parque_eolico"
TURBINA = 'r.turbina == "${turbina}"'


# ------------------------------------------------------------------ consultas Flux
def _base(medida, campos, filtro=None, fn="mean", escala=None):
    cond = " or ".join(f'r._field == "{c}"' for c in campos)
    extra = f" and {filtro}" if filtro else ""
    q = (f'from(bucket: "{BUCKET}")\n'
         f'  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n'
         f'  |> filter(fn: (r) => r._measurement == "{medida}" and ({cond}){extra})\n'
         f'  |> aggregateWindow(every: v.windowPeriod, fn: {fn}, createEmpty: false)\n')
    if escala is not None:
        q += f"  |> map(fn: (r) => ({{r with _value: float(v: r._value) * {float(escala)!r}}}))\n"   # literal decimal: float × int é erro em Flux
    return q


def _renomear(nomes):
    if not nomes:
        return ""
    pares = ", ".join(f'"{k}": "{v}"' for k, v in nomes.items())
    return f"  |> rename(columns: {{{pares}}})\n"


def serie(medida, campo, nome, filtro=None, fn="mean", escala=None):
    """Uma série com nome fixo."""
    return (_base(medida, [campo], filtro, fn, escala)
            + '  |> keep(columns: ["_time", "_value"])\n' + _renomear({"_value": nome}))


def por_tag(medida, campo, tag, filtro=None, fn="mean", escala=None, nomes=None):
    """Uma série por valor da tag (T1, T2, T3, linha 1, ...)."""
    return (_base(medida, [campo], filtro, fn, escala)
            + f'  |> keep(columns: ["_time", "_value", "{tag}"])\n  |> group()\n'
            + f'  |> pivot(rowKey: ["_time"], columnKey: ["{tag}"], valueColumn: "_value")\n'
            + _renomear(nomes))


def por_campo(medida, campos, nomes, filtro=None, fn="mean"):
    """Vários campos do mesmo measurement, um por série."""
    return (_base(medida, campos, filtro, fn)
            + '  |> keep(columns: ["_time", "_value", "_field"])\n  |> group()\n'
            + '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
            + _renomear(nomes))


# ------------------------------------------------------------------ painéis
_ids = iter(range(1, 1000))


def _alvos(consultas):
    return [{"refId": chr(65 + i), "datasource": DS, "query": q} for i, q in enumerate(consultas)]


PONTOS = [{"id": "custom.drawStyle", "value": "points"}, {"id": "custom.pointSize", "value": 2}]


def grafico(titulo, consultas, x, y, w, h=8, unidade=None, decimais=None, direita=None, limiares=None, descricao=None,
            pontos=None):
    """pontos: True (todas as séries) ou lista de nomes desenhados como pontos. É o caso dos ângulos,
    para a passagem 359° → 0° não traçar uma linha vertical."""
    defaults = {"custom": {"lineWidth": 1, "fillOpacity": 0, "showPoints": "never", "spanNulls": True}}
    if pontos is True:
        defaults["custom"].update(drawStyle="points", pointSize=2)
    if unidade:
        defaults["unit"] = unidade
    if decimais is not None:
        defaults["decimals"] = decimais
    if limiares:
        defaults["thresholds"] = {"mode": "absolute", "steps": limiares}
        defaults["custom"]["thresholdsStyle"] = {"mode": "line"}
        defaults["color"] = {"mode": "palette-classic"}
    overrides = []
    for nome, unid in (direita or {}).items():   # séries no eixo da direita, com a sua unidade
        overrides.append({"matcher": {"id": "byName", "options": nome}, "properties": [
            {"id": "custom.axisPlacement", "value": "right"}, {"id": "unit", "value": unid}]})
    for nome in (pontos if isinstance(pontos, (list, tuple)) else []):
        overrides.append({"matcher": {"id": "byName", "options": nome}, "properties": PONTOS})
    p = {"id": next(_ids), "type": "timeseries", "title": titulo, "datasource": DS,
         "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "fieldConfig": {"defaults": defaults, "overrides": overrides},
         "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                     "tooltip": {"mode": "multi", "sort": "none"}},
         "targets": _alvos(consultas)}
    if descricao:
        p["description"] = descricao
    return p


def numero(titulo, consulta, x, y, w=4, h=4, unidade=None, decimais=1, limiares=None):
    return {"id": next(_ids), "type": "stat", "title": titulo, "datasource": DS,
            "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "fieldConfig": {"defaults": {"unit": unidade, "decimals": decimais,
                                         "color": {"mode": "thresholds"},
                                         "thresholds": {"mode": "absolute",
                                                        "steps": limiares or [{"color": "blue", "value": None}]}},
                            "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "colorMode": "value", "graphMode": "area", "textMode": "auto", "justifyMode": "auto"},
            "targets": _alvos([consulta])}


def estados(titulo, consulta, mapa, x, y, w=24, h=5):
    # cor em modo «fixed»: com «thresholds», o state-timeline do Grafana 13.3 pinta pelos limiares e
    # ignora as cores do mapeamento (verificado a 3/12/2026; o stat aplica-as nos dois modos)
    return {"id": next(_ids), "type": "state-timeline", "title": titulo, "datasource": DS,
            "gridPos": {"x": x, "y": y, "w": w, "h": h},
            "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": "text"},
                                         "mappings": [{"type": "value", "options": {
                                             str(k): {"text": t, "color": c, "index": i}
                                             for i, (k, (t, c)) in enumerate(mapa.items())}}]},
                            "overrides": []},
            "options": {"showValue": "never", "mergeValues": True, "rowHeight": 0.8, "alignValue": "left",
                        "legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"},
                        "tooltip": {"mode": "single", "sort": "none"}},
            "targets": _alvos([consulta])}


def linha(titulo, y):
    return {"id": next(_ids), "type": "row", "title": titulo, "collapsed": False,
            "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []}


def faixa(y):
    return {"id": next(_ids), "type": "text", "title": "", "gridPos": {"x": 0, "y": y, "w": 24, "h": 2},
            "options": {"mode": "markdown", "content":
                        "### Parque eólico flutuante — demonstração com **dados simulados**\n"
                        "Valores genéricos de uma turbina de 8 MW e de uma semi-submersível de 3 colunas; não são dados reais."}}


# ------------------------------------------------------------------ o painel
def painel():
    T = {"T1": "T1", "T2": "T2", "T3": "T3"}
    cores_estado = {0: (P.ESTADOS[0], "blue"), 1: (P.ESTADOS[1], "green"), 2: (P.ESTADOS[2], "orange"),
                    3: (P.ESTADOS[3], "purple"), 4: (P.ESTADOS[4], "red")}
    tensao = [{"color": "green", "value": None}, {"color": "orange", "value": 0.8 * P.T_LIMITE},
              {"color": "red", "value": P.T_LIMITE}]
    ps = [faixa(0)]
    y = 2
    ps += [
        numero("Potência do parque", serie("parque", "p_total", "MW", escala=0.001), 0, y, unidade="megwatt"),
        numero("Energia hoje", serie("parque", "energia_dia", "MWh", fn="last"), 4, y, unidade="suffix: MWh"),
        numero("Disponibilidade hoje", serie("parque", "disponibilidade", "%", fn="last"), 8, y, unidade="percent",
               limiares=[{"color": "red", "value": None}, {"color": "orange", "value": 90}, {"color": "green", "value": 97}]),
        numero("Vento no cubo", serie("metoceano", "vento", "m/s"), 12, y, unidade="velocityms"),
        numero("Altura das ondas (Hs)", serie("metoceano", "hs", "Hs"), 16, y, unidade="lengthm"),
        numero("Corrente à superfície", serie("metoceano", "corrente", "m/s"), 20, y, unidade="velocityms", decimais=2),
    ]
    y += 4
    ps.append(linha("Turbinas", y))
    y += 1
    ps += [
        grafico("Potência ativa", [por_tag("turbina", "p_kw", "turbina", escala=0.001),
                                   serie("parque", "p_total", "parque", escala=0.001)], 0, y, 12,
                unidade="megwatt", decimais=2),
        # ângulos: fn last, nunca a média (a média de 359° e 1° dá 180°)
        grafico("Vento à altura do cubo (mastro)", [serie("metoceano", "vento", "vento"),
                                                    serie("metoceano", "dir_vento", "direção", fn="last")], 12, y, 12,
                unidade="velocityms", direita={"direção": "degree"}, pontos=["direção"]),
    ]
    y += 8
    ps += [
        grafico("Rotação do rotor", [por_tag("turbina", "rpm_rotor", "turbina")], 0, y, 8, unidade="rotrpm"),
        grafico("Pitch das pás", [por_tag("turbina", "pitch", "turbina")], 8, y, 8, unidade="degree"),
        grafico("Yaw da nacelle e direção do vento", [por_tag("turbina", "yaw", "turbina", fn="last"),
                                                      serie("metoceano", "dir_vento", "vento", fn="last")], 16, y, 8,
                unidade="degree", pontos=True),
    ]
    y += 8
    ps.append(estados("Estado das turbinas", por_tag("turbina", "estado", "turbina", fn="last"), cores_estado, 0, y))
    y += 5
    ps.append(linha("Metoceano", y))
    y += 1
    ps += [
        grafico("Ondas", [serie("metoceano", "hs", "Hs"), serie("metoceano", "tp", "Tp")], 0, y, 6,
                unidade="lengthm", direita={"Tp": "s"}),
        grafico("Direções (de onde vêm)", [serie("metoceano", "dir_vento", "vento", fn="last"),
                                          serie("metoceano", "dir_ondas", "ondas", fn="last")], 6, y, 6,
                unidade="degree", pontos=True),
        grafico("Perfil de corrente (ADCP)", [por_tag("corrente_perfil", "vel", "prof",
                                                      nomes={str(p): f"{p} m" for p in P.PROFUNDIDADES_ADCP})],
                12, y, 6, unidade="velocityms", decimais=2),
        grafico("Temperaturas do ar e da água", [serie("metoceano", "t_ar", "ar"), serie("metoceano", "t_agua", "água")],
                18, y, 6, unidade="celsius"),
    ]
    y += 8
    ps.append(linha("Plataforma ${turbina}", y))
    y += 1
    f = TURBINA
    ps += [
        grafico("Rotações", [por_campo("plataforma", ["roll", "pitch", "yaw"], None, f)], 0, y, 8, unidade="degree", decimais=2),
        grafico("Heave e inclinação média", [serie("plataforma", "heave", "heave", f),
                                             serie("plataforma", "inclinacao", "inclinação média", f)], 8, y, 8,
                unidade="lengthm", decimais=2, direita={"inclinação média": "degree"}),
        grafico("Surge (leste) e sway (norte)", [por_campo("plataforma", ["surge", "sway"], None, f)], 16, y, 8,
                unidade="lengthm", decimais=1),
    ]
    y += 8
    ps += [
        grafico("Lastro nas colunas", [por_campo("plataforma", ["lastro_1", "lastro_2", "lastro_3"],
                                                 {"lastro_1": "coluna 1 (torre)", "lastro_2": "coluna 2",
                                                  "lastro_3": "coluna 3"}, f)], 0, y, 8, unidade="lengthm", decimais=2),
        grafico("Tensão nas amarrações (fairlead)", [por_tag("amarracao", "tensao", "linha", f,
                                                             nomes={"1": "linha 1", "2": "linha 2", "3": "linha 3"})],
                8, y, 8, unidade="suffix: kN", decimais=0, limiares=tensao),
        grafico("Troço pousado no fundo", [por_tag("amarracao", "pousado", "linha", f,
                                                   nomes={"1": "linha 1", "2": "linha 2", "3": "linha 3"})],
                16, y, 8, unidade="lengthm", decimais=1),
    ]
    y += 8
    ps.append(estados("Alarme de água nas colunas e travessas",
                      por_tag("plataforma", "alarme_agua", "turbina", fn="max"),
                      {0: ("sem água", "green"), 1: ("ÁGUA", "red")}, 0, y, h=4))
    y += 4
    ps.append(linha("Turbina ${turbina} — nacelle", y))
    y += 1
    ps += [
        grafico("Temperaturas", [por_campo("turbina", ["t_rolamento", "t_caixa", "t_gerador", "t_conversor", "t_nacelle"],
                                           {"t_rolamento": "rolamento principal", "t_caixa": "caixa multiplicadora",
                                            "t_gerador": "gerador", "t_conversor": "conversor",
                                            "t_nacelle": "interior da nacelle"}, f)], 0, y, 12, unidade="celsius"),
        grafico("Binário no veio principal", [serie("turbina", "binario", "binário", f)], 12, y, 6,
                unidade="suffix: kN·m", decimais=0),
        grafico("Vibração da torre", [serie("turbina", "vib_torre", "vibração", f)], 18, y, 6,
                unidade="suffix: mm/s", decimais=2),
    ]
    y += 8
    cabos = {c: c for c in P.CABOS}
    ps.append(linha("Cabos", y))
    y += 1
    ps += [
        grafico("Potência nos cabos", [por_tag("cabo", "p_kw", "cabo", escala=0.001, nomes=cabos)], 0, y, 8,
                unidade="megwatt", decimais=2),
        grafico("Temperatura máxima (fibra ótica)", [por_tag("cabo", "t_max", "cabo")], 8, y, 8, unidade="celsius"),
        grafico("Curvatura no topo", [por_tag("cabo", "curvatura", "cabo")], 16, y, 8, unidade="suffix: 1/m", decimais=3),
    ]
    return {
        "uid": "parque-eolico", "title": "Parque eólico flutuante — dados simulados",
        "description": "Fase 1: o gerador escreve uma amostra por segundo. Dados simulados, não reais.",
        "tags": ["parque3d", "simulado"], "timezone": "browser", "editable": True, "graphTooltip": 1,
        "refresh": "5s", "time": {"from": "now-30m", "to": "now"},
        "timepicker": {"refresh_intervals": ["5s", "10s", "30s", "1m", "5m"]},
        "schemaVersion": 39, "version": 1,
        "templating": {"list": [{
            "name": "turbina", "label": "Turbina", "type": "custom", "query": "T1,T2,T3", "hide": 0,
            "multi": False, "includeAll": False,
            "current": {"text": "T1", "value": "T1", "selected": True},
            "options": [{"text": t, "value": t, "selected": t == "T1"} for t in T]}]},
        "panels": ps,
    }


if __name__ == "__main__":
    destino = AQUI / "parque_eolico.json"
    d = painel()
    destino.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"escrito {destino} ({len(d['panels'])} painéis)")
