# Modelo 3D da unidade flutuante (Fusion → GLB)

Documento Fusion: **Default Project › parque_flutuante › unidade_flutuante** (3/12/2026).
Uma unidade = plataforma + turbina; a página usa-a 3 vezes.

## Convenções
- Metros, **Y para cima**, mão direita (igual ao glTF/Three.js).
- Origem da unidade: centro do triângulo das colunas, **à linha de água**. É este o ponto que se move
  com surge/sway/heave/roll/pitch/yaw da plataforma.
- Com yaw da nacelle = 0, o rotor está virado para **−X**: o vento vem de −X.

## Hierarquia (nomes = nós do GLB)

| Nó | Origem (no pai) | Como se mexe | Corpos |
|---|---|---|---|
| `coluna_1_torre` | (0, 0, 0) | com a plataforma | `coluna` (centro em X = 28,87; Ø10 m; Y −19,2 a +11), `placa_base` (16 × 16 × 0,8 m) |
| `coluna_2`, `coluna_3` | (0, 0, 0) | com a plataforma | iguais, a 120° e 240° |
| `estrutura` | (0, 0, 0) | com a plataforma | `viga_sup_ij` (Y +9, Ø2), `viga_inf_ij` (Y −17,5, Ø2,4), `diagonal_ij` (Ø1,4), `flange_torre` |
| `amarracao_1..3` | (0, 0, 0) | com a plataforma | `fairlead`, `sensor_forca` (laranja) |
| `turbina` | (28,87, 11,8, 0) | com a plataforma | — |
| `turbina/torre` | (0, 0, 0) | fixa | cone Ø7,0 → Ø5,3 m, 89,72 m |
| `turbina/nacelle` | (0, 89,72, 0) | **yaw = rodar em torno do Y local** | `casca` (maciça por agora), `chumaceira_principal` |
| `…/nacelle/rotor` | (−6,33, 2,48, 0) | **rotação = rodar em torno do X local** (eixo do rotor, inclinado 5°) | `cubo` |
| `…/rotor/pa_1..3` | raiz da pá, a 1,5 m do eixo, de 120° em 120° | **pitch = rodar em torno do Y local** (raiz → ponta) | `pa` |

Dentro de `turbina/nacelle` (3/12, 2.ª versão):

| Nó | Origem | Como se mexe | Corpos |
|---|---|---|---|
| `nacelle` (corpos) | — | — | `casca` (metade de trás, oca, parede de 15 cm), **`casca_corte`** (metade da frente, Z > 0: esconder ou tornar transparente no modo corte), `chumaceira_principal` |
| `trem_potencia` | igual ao `rotor` (X = eixo do rotor) | fixo | `rolamento_principal`, `apoio_rolamento`, `caixa_multiplicadora`, `gerador`, `ventilador_gerador` |
| `veio_lento` | igual ao `rotor` | **roda com o rotor** (X local) | `veio_principal`, `flange_veio` |
| `veio_rapido` | igual ao `rotor` | **roda à rotação do gerador** (X local) | `veio_rapido`, `disco_travao`, `acoplamento` |
| `interior` | (0, 0, 0) | fixo | `bastidor`, `piso`, `conversor`, `armario_controlo`, `coroa_yaw`, `motor_yaw_1..4`, `extintor_1..2`, `grua_servico` |
| `mastro_meteo` | (0, 0, 0) | fixo | `mastro`, `luzes_aviacao` |
| `anemometro` | (5,20, 6,71, 0,8) | roda em torno do Y local, com o vento | `anemometro` |
| `cata_vento` | (5,20, 6,71, −0,8) | roda em torno do Y local, aponta a direção do vento | `cata_vento` |

A casca foi aumentada 30 % (3/12, 3.ª versão) para o interior caber e ficar mais perto de uma nacelle de
8 MW: x −2,98 a 11,23, y −1,30 a 5,01, z ±3,79 m (no referencial da nacelle).

As pás têm dois corpos: `pa` (branco) e `pa_ponta` (últimos 6 m, vermelho). Na coluna 1 há
`plataforma_acesso` e `guarda_corpo` (no nó `estrutura`).

### Peça → dados (para os cartões de clique; vai nos extras do GLB)

Resumo. A fonte da verdade é a tabela `PECAS` de `cad/gerar_glb_unidade.py`, que é o que entra no GLB
(lá o `veio_rapido` leva só `rpm_gerador` e o nó `nacelle` também leva dados).

| Peça | Campos |
|---|---|
| `rotor`, `veio_lento` | `turbina/rpm_rotor` |
| `pa_1..3` | `turbina/pitch` |
| `veio_rapido`, `gerador` | `turbina/rpm_gerador`, `turbina/t_gerador`, `turbina/p_kw` |
| `rolamento_principal` | `turbina/t_rolamento` |
| `caixa_multiplicadora` | `turbina/t_caixa` |
| `conversor` | `turbina/t_conversor` |
| `casca`, `interior` | `turbina/t_nacelle`, `turbina/estado` |
| `coroa_yaw`, `motor_yaw_*` | `turbina/yaw` |
| `anemometro`, `cata_vento` | `metoceano/vento`, `metoceano/dir_vento`, `metoceano/ti` |
| `torre` | `turbina/vib_torre` |
| `coluna_i` | `plataforma/lastro_i`, `plataforma/alarme_agua` |
| `estrutura` | `plataforma/surge … yaw`, `plataforma/inclinacao` |
| `amarracao_i` (`sensor_forca`) | `amarracao/tensao`, `angulo`, `pousado` (linha i) |

Em coordenadas da unidade: base da torre a Y = 11,8 m; centro do rotor em (22,54, 104,0, 0);
rotor de 164 m (escala 1,3554 do modelo do GrabCAD), cone das pás 3°, ponta mais baixa a 22 m da água.

## Mecanismos (4/12)

Todas as rotações são em torno do eixo local indicado; os ângulos derivam dos dados.

| Nó / corpo | Onde | Roda | Ângulo |
|---|---|---|---|
| `cubo` (corpo, agora oco, parede 12 cm) | `rotor` | com o rotor | — (translúcido nos modos Translúcida e Corte) |
| `coroa_pitch` (corpo) | cada `pa_i` | com a pá | pitch |
| `motor_pitch_1..3` (corpos) | `rotor` | fixos no cubo | — |
| `pinhao_pitch_1..3` (nós) | `rotor`, eixo paralelo ao da pá | Y local | −pitch × 8 (coroa 96 / pinhão 12) |
| `coroa_yaw` (corpo, 120 dentes interiores) | **`torre`** (fixa) | — | — |
| `pinhao_yaw_1..4` (nós) | `nacelle`, sob cada motor | Y local | yaw × 10 (120 / 12) |
| `coroa_planetaria` (corpo, 96 dentes interiores) | `trem_potencia` | fixa | — |
| `portador_satelites` (nó) | `nacelle`, referencial do rotor | X local | ângulo do rotor |
| `satelite_1..3` (nós, 36 dentes) | dentro de `portador_satelites` | X local | −(96/36) × ângulo do rotor = −2,667 × |
| `solar` (nó, 24 dentes + veio de saída) | `nacelle`, referencial do rotor | X local | 5 × ângulo do rotor (1 + 96/24) |

A `caixa_multiplicadora` fica translúcida nos modos Translúcida e Corte, para se ver o andar planetário.
`anemometro` (3 conchas) e `cata_vento` (seta para −X, cauda em +X) foram detalhados; nós e pivôs iguais.

## Parte submersa (3/12)

| Nó | Origem | Mexe-se com a plataforma? | Vai para o GLB? | Corpos / notas |
|---|---|---|---|---|
| `lastro_1..3` | fundo da coluna (x, −19,2, z) | sim | sim | `agua` (Ø9,4 m). Nível = escala em Y a partir da origem. Repouso (gerador): coluna 1 = 6 m, colunas 2 e 3 = 9 m |
| `amarracao_i/corrente` | — | topo sim, fundo não | **não** (referência) | catenária em repouso; a página recalcula a forma com a tensão |
| `ancora_1..3` | ponto da âncora no fundo, X = direção radial | **não, fixas** | sim | âncora de arrasto meio enterrada |
| `cabo_dinamico` | — | topo sim, fundo não | `flutuadores`, `reforco_curvatura`, `suporte_cabo` sim; `cabo` **não** (referência) | sai da coluna 1 a −10 m, virado para +Z (turbina seguinte), «lazy wave»: fundo da curva a −68 m, arco a −50 m sobre os flutuadores, toca o fundo a ~220 m |
| `adcp` | (−120, −95, 0) | **não, fixo** | sim | `armacao`, `sensor` |
| `fundo_mar` | — | não | **não** (a página faz o seu) | quadrado de 1,5 km a −95 m, só para ver no Fusion |

**Catenária em repouso** (números do gerador, que mandam; o Fusion foi acertado por eles a 3/12): a = H/w = 241 m,
comprimento 700 m, fairlead a −14 m, fundo a −95 m → 213,3 m suspensos (192,2 m na horizontal), 486,7 m pousados,
âncora a 714,7 m do centro da plataforma. A página deve usar as mesmas equações: com a plataforma afastada, a tensão e a forma mudam juntas.

## Saída das amarrações (ponta do sensor de força)

| Linha | Ponto (m) | Direção radial |
|---|---|---|
| 1 | (35,77, −14,0, 0,00) | 0° |
| 2 | (−17,88, −14,0, 30,98) | 120° |
| 3 | (−17,88, −14,0, −30,98) | 240° |

As amarrações saem destes pontos, na direção radial, até às âncoras no fundo (cerca de 95 m de profundidade).
A forma é calculada na página (catenária).

## Medidas
Os 50 m entre centros de colunas são típicos das plataformas semi-submersíveis de três colunas. O resto foi estimado a partir da
fotografia ou escolhido como genérico para uma turbina de 8 MW.

## Notas do Fusion (para quem refizer por script)
- Um documento «Part» só aceita um componente: mudar `designIntent` para Hybrid e usar modelação direta.
- `addExistingComponent` num componente encaixado coloca a ocorrência no sítio errado. Usar
  `addNewComponent` com uma cópia do corpo.
- A caixa envolvente de uma ocorrência rodada fica larga (metros). Não serve para verificar cópias.

## Exportar para GLB

1. Fusion com o documento `unidade_flutuante` ativo → correr `cad/exportar_malhas_unidade_fusion.py`
   (escreve `cad/malhas/`, fora do git).
2. `python cad/gerar_glb_unidade.py` → `web/modelos/unidade_flutuante.glb`. Os extras `dados` e `descricao`
   vêm da tabela `PECAS` desse script. O fundo do mar, as correntes e o cabo não entram.
