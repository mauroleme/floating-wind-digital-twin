# Parque eólico flutuante — demonstração com dados simulados

Uma demonstração 3D, ao estilo de um gémeo digital, de um parque eólico offshore flutuante: **3 turbinas de
8,4 MW em plataformas semissubmersíveis, a cerca de 18 km da costa**. Um simulador em Python produz 130
medidas por segundo (vento, ondas, corrente, turbinas, movimento das plataformas, tensões das amarrações,
cabos) e duas páginas em Three.js mostram-nas em 3D. A segunda página segue os dados das células de carga
das amarrações no caminho até à costa, por rádio, com um balanço da ligação calculado a partir da física.

> **Dados simulados, sem ligação a nenhuma empresa nem a nenhum parque real.**

**Demonstração em linha (GitHub Pages, dados gravados):**
- o parque: <https://mauroleme.github.io/floating-wind-digital-twin/>
- a ligação rádio: <https://mauroleme.github.io/floating-wind-digital-twin/web/radio/>

A interface e os comentários do código estão em português; a documentação de `docs/` está em inglês
([English version of this file](README.md)).

![O parque](docs/imagens/parque.png)

| | |
|---|---|
| ![Turbina](docs/imagens/turbina.gif) | ![Nacelle translúcida](docs/imagens/nacelle_translucida.png) |
| ![Debaixo de água](docs/imagens/submersa.png) | ![Tempestade](docs/imagens/tempestade.png) |
| ![Ligação rádio: percurso, zona de Fresnel e balanço](docs/imagens/radio_percurso.png) | ![Ligação rádio: gateway no convés, zona de Fresnel obstruída](docs/imagens/radio_conves_obstruido.png) |

## O que faz

- **Página do parque**: três unidades flutuantes que se mexem com os dados nos seis graus de liberdade;
  rotores, passo das pás e yaw da nacelle; amarrações desenhadas com a catenária que a tensão lhes dá, com
  as células de carga pintadas pela tensão; debaixo de água, o lastro, as âncoras, os cabos dinâmicos e o
  perfil da corrente; nacelle em corte, translúcida ou pintada pela temperatura, com o sistema de passo e a
  caixa planetária a rodar; um clique numa peça mostra os valores atuais e o histórico.
- **Cenários**: vento nominal, tempestade (as turbinas param, ondas de 8 m, amarrações perto do limite),
  calmaria e manutenção de uma turbina.
- **Página da ligação rádio**: linha de vista e 1.ª zona de Fresnel sobre a Terra curva (fator k e exagero
  vertical ajustáveis), reflexão no mar com rugosidade, perda pelo modelo de dois raios, balanço da ligação
  para LoRa (SF7–12), NB-IoT, LTE-M e 4G, antena omni ou Yagi com o erro de apontamento que o movimento da
  plataforma lhe dá, ciclo de trabalho em tempo real e os pacotes com as tensões medidas.
- **Duas maneiras de correr**: a cadeia completa (simulador → InfluxDB → FastAPI → páginas, mais um painel
  do Grafana), ou só as páginas, a partir de qualquer servidor de ficheiros estáticos, com gravações de
  20 minutos de cada cenário e o rádio calculado no browser.

## Arquitetura

```
gerador/ (simulador em Python) ──1 amostra/s──▶ InfluxDB ◀── api/ (FastAPI) ──▶ web/ (páginas Three.js)
                                                   ▲
                                                Grafana (opcional)

sem servidor:  web/dados/ (gravações + configuração)  +  web/radio/fisica.js  ──▶ web/
```

Pormenores: [docs/architecture.md](docs/architecture.md).

## Modelos físicos

- **Vento**: vento lento com distribuição de Weibull (duas escalas de Ornstein-Uhlenbeck transformadas por
  quantis), rajadas com a escala de comprimento de Kaimal da IEC 61400-1, direção a rodar devagar, perfil
  em lei de potência sobre o mar.
- **Ondas**: mar de vento que cresce, com atraso, para o estado de Pierson-Moskowitz, mais ondulação de
  noroeste; superfície do mar como soma de componentes JONSWAP.
- **Corrente**: maré M2 com modulação quinzenal, mais a deriva do vento (Ekman), a diminuir com a
  profundidade.
- **Turbina**: curva de potência genérica de 8,4 MW (arranque a 4 m/s, nominal a ~12 m/s, corte a 25 m/s),
  velocidade variável de 5 a 12 rpm, controlo de passo e de yaw, empuxo, esteira de Jensen, temperaturas de
  1.ª ordem, falhas e manutenção. Fator de capacidade em 5 anos simulados: 36 %.
- **Plataforma**: osciladores de 2.ª ordem para o heave, o roll, o pitch e o yaw (20, 30, 30 e 60 s); surge
  e sway presos pelas amarrações; lastro ativo.
- **Amarrações**: catenária inextensível com troço pousado no fundo; tensão, ângulo e comprimento pousado
  a partir do afastamento da plataforma; a página desenha a mesma curva.
- **Rádio**: Terra esférica (k·R), folga de Fresnel, modelo de dois raios com o coeficiente de Fresnel da
  água do mar, a divergência e a rugosidade de Miller-Brown; sensibilidade e tempo no ar do LoRa (Semtech),
  limites de EIRP e de ciclo de trabalho da ETSI, perda máxima de acoplamento (MCL) dos estudos do 3GPP
  para as celulares.

Pormenores e referências: [docs/models.md](docs/models.md) e [docs/radio-link.md](docs/radio-link.md).
Como usar as páginas: [docs/user-guide.md](docs/user-guide.md).

## Como foi feito

```mermaid
flowchart LR
  ref["Fotografias · NREL OC4 · turbina do GrabCAD"] --> fusion["Autodesk Fusion<br/>scripts da API em Python"]
  fusion --> glb["Malhas por corpo →<br/>glTF binário (numpy)"]
  fusion --> step["STEP AP214"]
  glb --> page["Páginas Three.js"]
  sim["Simulador em Python, 1 Hz"] --> influx[("InfluxDB")]
  influx --> api["FastAPI"] --> page
  influx --> grafana["Grafana"]
```

- A unidade flutuante foi modelada no **Autodesk Fusion** por scripts em Python, com as proporções da
  OC4 DeepCwind e uma turbina do GrabCAD escalada para um rotor de 164 m; cada peça móvel é um componente
  com a origem no seu pivô.
- Um script corrido dentro do Fusion exporta uma malha por corpo; o `cad/gerar_glb_unidade.py` escreve o
  **glTF binário** diretamente com numpy, um nó por componente, com os campos de dados de cada peça nos
  `extras` do glTF.
- A página 3D carrega-o com o `GLTFLoader` do Three.js, usa-o três vezes e anima cada nó com um só
  ângulo. Em `cad/step/` está um STEP (AP214) da unidade, sem as peças do GrabCAD.
- O simulador escreve 130 campos por segundo no **InfluxDB**; a **FastAPI** serve o último segundo, o
  histórico, os cenários e o balanço da ligação rádio (do `radio/fisica.py`), e também as páginas.
- No GitHub Pages, as mesmas páginas usam gravações e uma tradução para JavaScript da física do rádio,
  testada contra a de Python.

A história completa (em inglês): [docs/how-it-was-built.md](docs/how-it-was-built.md).

## Como correr

### Só as páginas (sem base de dados)

Qualquer servidor de ficheiros estáticos na raiz do repositório serve, como no GitHub Pages:

```bash
python -m http.server 8000
# e abrir http://127.0.0.1:8000/  (parque) e http://127.0.0.1:8000/web/radio/  (ligação rádio)
```

### A cadeia completa (Windows ou Linux)

Requisitos: Python 3.10 ou mais recente, [InfluxDB 2.x](https://docs.influxdata.com/influxdb/v2/install/)
a correr nesta máquina e, se se quiser, o Grafana.

1. No InfluxDB, criar a organização `demo`, o bucket `parque_eolico` e um token que o leia e escreva.
2. Criar um ambiente virtual e instalar os pacotes:

   ```bash
   python -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   python -m pip install -r infra/requirements.txt
   ```

3. Dar a ligação ao simulador e à API, em variáveis de ambiente ou em
   `<pasta de trabalho>/segredos/credenciais.env` (linhas `CHAVE=valor`; nunca no repositório):

   ```bash
   export INFLUX_TOKEN=...            # Windows PowerShell: $env:INFLUX_TOKEN = "..."
   ```

4. Arrancar o simulador (que preenche primeiro a última hora) e a API, em dois terminais:

   ```bash
   python -m gerador --preencher-horas 1
   python -m api --porta 8200           # com --anfitriao 0.0.0.0 fica aberta à rede
   ```

5. Abrir <http://127.0.0.1:8200/> e <http://127.0.0.1:8200/radio/>; a documentação da API está em
   `/api/docs`.

No Windows, `infra\arrancar.ps1` e `infra\parar.ps1` arrancam e param os dois como processos escondidos, e
`infra\arranque_automatico.ps1 -Instalar` (como administrador) cria uma tarefa agendada que os arranca
depois de um reboot.

**Grafana** (opcional): uma fonte de dados InfluxDB (Flux) com o uid `influx-parque` e um fornecedor de
painéis a apontar para `infra/grafana/`; `python infra/grafana/gerar_painel.py` refaz o painel.

### Configuração

| Variável | Por omissão | Quem a usa |
|---|---|---|
| `PARQUE3D_RAIZ` | `~/parque3d` (nos scripts de Windows: a pasta acima do repositório) | estado do simulador, pedidos de cenário, ficheiro das credenciais |
| `INFLUX_URL`, `INFLUX_ORG`, `INFLUX_BUCKET`, `INFLUX_TOKEN` | `http://127.0.0.1:8086`, `demo`, `parque_eolico`, — | simulador e API (sobrepõem-se ao ficheiro das credenciais) |
| `PARQUE3D_PORTA`, `PARQUE3D_ANFITRIAO` | `8200`, `127.0.0.1` | API |
| `PARQUE3D_PYTHON` | o `.venv`, depois o `python` do PATH | scripts de Windows |

### Testes

```bash
python -m playwright install msedge          # só sem o Microsoft Edge instalado: os testes das páginas usam-no, sem janela
python -m pytest testes -m "not integracao"  # sem o InfluxDB
python -m pytest testes                      # tudo, com a cadeia completa a correr
```

Os testes cobrem a física (`radio/test_fisica.py`), o simulador, a API, a tradução em JavaScript da física
do rádio contra a de Python, e as duas páginas no Edge, com a API e a partir de um servidor estático.

### Voltar a gerar os dados estáticos e as capturas

```bash
python infra/gravar_dados.py      # web/dados/: configuração e 20 min de cada cenário (~1,8 MB)
python infra/capturas_docs.py     # docs/imagens/ (o GIF precisa de: python -m pip install pillow)
```

## Limitações

- Os movimentos da plataforma são osciladores lineares desacoplados e as amarrações são catenárias
  quase-estáticas: servem para mostrar o comportamento, não para projetar.
- A aerodinâmica é uma curva de potência e um coeficiente de empuxo; o vento é uma série num ponto, com um
  modelo de esteira simples.
- O modelo de rádio é só de linha de vista: sem difração, sem conduta de evaporação e sem estatística de
  desvanecimento; as celulares usam a MCL do 3GPP com uma estação base idealizada.
- No GitHub Pages as gravações repetem 20 minutos de cada cenário; os dados ao vivo precisam da cadeia
  completa.
- O WebGL por software funciona, mas devagar; com uma placa gráfica as páginas ficam fluidas.

## Créditos

- Turbina 3D: a partir de [«Wind Turbine»](https://grabcad.com/library/wind-turbine-146), de Joost, no
  GrabCAD, escalada e adaptada para este projeto.
- [Three.js](https://threejs.org/) 0.170 (licença MIT), copiado para `web/vendor/three/`.
- [FastAPI](https://fastapi.tiangolo.com/), [InfluxDB](https://www.influxdata.com/),
  [Grafana](https://grafana.com/), [Playwright](https://playwright.dev/), NumPy, SciPy e pandas.

## Licença

O código está sob a [licença MIT](LICENSE). O material de terceiros mantém os seus termos: o Three.js (MIT,
ver `web/vendor/three/LICENSE`) e o modelo da turbina do GrabCAD em que o modelo 3D se baseia.
