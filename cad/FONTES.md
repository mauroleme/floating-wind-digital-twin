# Fontes dos modelos 3D e das referências

Os ficheiros de terceiros não entram no git (ver `.gitignore`).

| Ficheiro | O que é | Autor / origem | Uso |
|---|---|---|---|
| `Wind Turbine - 90m HH - 120m Rotor Dia.stp` | turbina genérica (torre em 4 troços, nacelle, cubo, 3 pás) | JoostHeystek, [GrabCAD](https://grabcad.com/library/wind-turbine-146) | base da turbina, escalada × 1,37 |
| `NREL_Oc4_Semi_Submersible_Step.step` | plataforma semi-submersível OC4 DeepCwind | NREL OC4 | só referência de proporções |
| fotografias e ilustrações | parques flutuantes e nacelles em corte | vários | estilo da plataforma e do interior |

A geometria derivada da turbina do GrabCAD mantém os termos do autor; não está coberta pela licença MIT
do código.

## Modelo em STEP
`cad/step/unidade_flutuante.step` (AP214, 40 componentes, 85 corpos, coordenadas da unidade em metros) é a
unidade completa exportada do Fusion **sem** as peças derivadas da turbina do GrabCAD (torre, casca da
nacelle, cubo e pás) nem o fundo do mar. Para essas peças, descarregar o original no GrabCAD.
