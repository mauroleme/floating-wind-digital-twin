"""Monta web/modelos/unidade_flutuante.glb a partir de cad/malhas/ (saída de exportar_malhas_unidade_fusion.py).

Uma ocorrência do Fusion = um nó (nome do componente, sem «:1»), com translação e rotação locais,
para a página rodar cada peça em torno do seu pivô (MODELO_3D.md). Cada corpo = um nó filho com malha.
Os extras «dados» e «descricao» vêm da tabela PECAS abaixo (igual à de MODELO_3D.md).
Unidades: o Fusion dá cm, o GLB fica em metros. Uso: python cad/gerar_glb_unidade.py
"""
import json
import math
import os
import struct
import sys

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
MALHAS = os.path.join(AQUI, 'malhas')
SAIDA = os.path.join(AQUI, '..', 'web', 'modelos', 'unidade_flutuante.glb')

TURB = 'turbina/'
MET = ['metoceano/vento', 'metoceano/dir_vento', 'metoceano/ti', 'metoceano/t_ar']
AMARR = ['amarracao/tensao', 'amarracao/angulo', 'amarracao/pousado']
PECAS = {
    'turbina': (['turbina/p_kw', 'turbina/estado'], 'Turbina'),
    'torre': (['turbina/vib_torre'], 'Torre'),
    'nacelle': (['turbina/t_nacelle', 'turbina/estado'], 'Nacelle'),
    'casca': (['turbina/t_nacelle', 'turbina/estado'], 'Nacelle'),
    'casca_corte': (['turbina/t_nacelle', 'turbina/estado'], 'Nacelle'),
    'interior': (['turbina/t_nacelle', 'turbina/estado'], 'Interior da nacelle'),
    'rotor': (['turbina/rpm_rotor'], 'Rotor'),
    'veio_lento': (['turbina/rpm_rotor'], 'Veio principal'),
    'pa_1': (['turbina/pitch'], 'Pá 1'),
    'pa_2': (['turbina/pitch'], 'Pá 2'),
    'pa_3': (['turbina/pitch'], 'Pá 3'),
    'veio_rapido': (['turbina/rpm_gerador'], 'Veio rápido'),
    'gerador': (['turbina/t_gerador', 'turbina/rpm_gerador', 'turbina/p_kw'], 'Gerador'),
    'rolamento_principal': (['turbina/t_rolamento'], 'Rolamento principal'),
    'caixa_multiplicadora': (['turbina/t_caixa'], 'Caixa multiplicadora'),
    'conversor': (['turbina/t_conversor'], 'Conversor'),
    'coroa_yaw': (['turbina/yaw'], 'Sistema de yaw'),
    'mastro_meteo': (MET, 'Mastro meteorológico'),
    'anemometro': (MET, 'Anemómetro'),
    'cata_vento': (MET, 'Cata-vento'),
    'estrutura': (['plataforma/surge', 'plataforma/sway', 'plataforma/heave', 'plataforma/roll',
                   'plataforma/pitch', 'plataforma/yaw', 'plataforma/inclinacao'], 'Plataforma'),
    'coluna_1_torre': (['plataforma/lastro_1', 'plataforma/alarme_agua'], 'Coluna 1 (torre)'),
    'coluna_2': (['plataforma/lastro_2', 'plataforma/alarme_agua'], 'Coluna 2'),
    'coluna_3': (['plataforma/lastro_3', 'plataforma/alarme_agua'], 'Coluna 3'),
    'lastro_1': (['plataforma/lastro_1'], 'Lastro da coluna 1'),
    'lastro_2': (['plataforma/lastro_2'], 'Lastro da coluna 2'),
    'lastro_3': (['plataforma/lastro_3'], 'Lastro da coluna 3'),
    'amarracao_1': (AMARR, 'Amarração 1'),
    'amarracao_2': (AMARR, 'Amarração 2'),
    'amarracao_3': (AMARR, 'Amarração 3'),
    'sensor_forca': (AMARR, 'Sensor de força'),
    'cabo_dinamico': (['cabo/p_kw', 'cabo/t_max', 'cabo/curvatura'], 'Cabo dinâmico'),
    'adcp': (['corrente_perfil/vel', 'corrente_perfil/dir'], 'ADCP (perfil de corrente)'),
    'ancora_1': ([], 'Âncora 1'),
    'ancora_2': ([], 'Âncora 2'),
    'ancora_3': ([], 'Âncora 3'),
}
for i in range(1, 5):
    PECAS['motor_yaw_%d' % i] = (['turbina/yaw'], 'Motor de yaw %d' % i)
    PECAS['pinhao_yaw_%d' % i] = (['turbina/yaw'], 'Pinhão de yaw %d' % i)
for i in range(1, 4):
    PECAS['motor_pitch_%d' % i] = (['turbina/pitch'], 'Motor de pitch %d' % i)
    PECAS['pinhao_pitch_%d' % i] = (['turbina/pitch'], 'Pinhão de pitch %d' % i)
    PECAS['satelite_%d' % i] = (['turbina/rpm_rotor'], 'Satélite %d (caixa planetária)' % i)
PECAS.update({
    'cubo': (['turbina/rpm_rotor', 'turbina/pitch'], 'Cubo'),
    'coroa_pitch': (['turbina/pitch'], 'Rolamento e coroa de pitch'),
    'portador_satelites': (['turbina/rpm_rotor'], 'Porta-satélites (entrada da caixa)'),
    'solar': (['turbina/rpm_rotor', 'turbina/rpm_gerador'], 'Solar (saída do andar planetário, 5×)'),
    'coroa_planetaria': (['turbina/t_caixa'], 'Coroa planetária (fixa)'),
})

METAL = ('aco', 'dourado')


def srgb_para_linear(c255):
    c = c255 / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def quaternio(m):
    """Matriz 3x3 de rotação (linhas) -> quaternião glTF [x, y, z, w]."""
    t = m[0][0] + m[1][1] + m[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [(m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, 0.25 * s]
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2
        q = [0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s, (m[2][1] - m[1][2]) / s]
    elif m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2
        q = [(m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s, (m[0][2] - m[2][0]) / s]
    else:
        s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2
        q = [(m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s, (m[1][0] - m[0][1]) / s]
    n = math.sqrt(sum(v * v for v in q))
    return [v / n for v in q]


def main():
    with open(os.path.join(MALHAS, 'manifesto.json'), encoding='utf-8') as fh:
        arvore = json.load(fh)
    g = {'asset': {'version': '2.0', 'generator': 'gerar_glb_unidade.py'},
         'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [], 'meshes': [], 'materials': [],
         'accessors': [], 'bufferViews': [], 'buffers': []}
    binario = bytearray()
    materiais = {}

    def vista(dados, alvo):
        off = len(binario)
        binario.extend(dados)
        while len(binario) % 4:
            binario.append(0)
        g['bufferViews'].append({'buffer': 0, 'byteOffset': off, 'byteLength': len(dados), 'target': alvo})
        return len(g['bufferViews']) - 1

    def material(nome, cor):
        chave = (nome, tuple(cor))
        if chave not in materiais:
            metal = nome.startswith(METAL)
            g['materials'].append({'name': nome, 'pbrMetallicRoughness': {
                'baseColorFactor': [srgb_para_linear(c) for c in cor] + [1.0],
                'metallicFactor': 0.6 if metal else 0.05, 'roughnessFactor': 0.4 if metal else 0.6}})
            materiais[chave] = len(g['materials']) - 1
        return materiais[chave]

    def extras(nome):
        if nome in PECAS:
            dados, desc = PECAS[nome]
            e = {'descricao': desc}
            if dados:
                e['dados'] = dados
            return e
        return None

    def malha(corpo):
        base = os.path.join(MALHAS, corpo['id'])
        pos = np.fromfile(base + '.pos', dtype='<f4').reshape(-1, 3) / 100.0
        nrm = np.fromfile(base + '.nrm', dtype='<f4').reshape(-1, 3)
        idx = np.fromfile(base + '.idx', dtype='<u4')
        acc = []
        for arr, tipo, alvo, comp in ((pos.astype('<f4'), 'VEC3', 34962, 5126),
                                      (nrm.astype('<f4'), 'VEC3', 34962, 5126),
                                      (idx, 'SCALAR', 34963, 5125)):
            bv = vista(arr.tobytes(), alvo)
            a = {'bufferView': bv, 'componentType': comp, 'count': int(arr.shape[0]), 'type': tipo}
            if arr is not idx and tipo == 'VEC3' and len(acc) == 0:
                a['min'] = [float(v) for v in pos.min(axis=0)]
                a['max'] = [float(v) for v in pos.max(axis=0)]
            g['accessors'].append(a)
            acc.append(len(g['accessors']) - 1)
        g['meshes'].append({'name': corpo['nome'], 'primitives': [{
            'attributes': {'POSITION': acc[0], 'NORMAL': acc[1]}, 'indices': acc[2],
            'material': material(corpo['material'], corpo['cor'])}]})
        return len(g['meshes']) - 1

    def no(item):
        i = len(g['nodes'])
        n = {'name': item['nome']}
        g['nodes'].append(n)
        m = item['matriz']  # coluna a coluna (como o glTF)
        rot = [[m[0], m[4], m[8]], [m[1], m[5], m[9]], [m[2], m[6], m[10]]]
        t = [m[12] / 100.0, m[13] / 100.0, m[14] / 100.0]
        if any(abs(v) > 1e-9 for v in t):
            n['translation'] = t
        q = quaternio(rot)
        if abs(q[3] - 1.0) > 1e-9:
            n['rotation'] = q
        e = extras(item['nome'])
        if e:
            n['extras'] = e
        filhos = []
        for corpo in item['corpos']:
            j = len(g['nodes'])
            cn = {'name': corpo['nome'], 'mesh': malha(corpo)}
            ec = extras(corpo['nome'])
            if ec:
                cn['extras'] = ec
            g['nodes'].append(cn)
            filhos.append(j)
        for f in item['filhos']:
            filhos.append(no(f))
        if filhos:
            n['children'] = filhos
        return i

    no(arvore)
    g['buffers'].append({'byteLength': len(binario)})
    js = json.dumps(g, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    while len(js) % 4:
        js += b' '
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    total = 12 + 8 + len(js) + 8 + len(binario)
    with open(SAIDA, 'wb') as fh:
        fh.write(struct.pack('<4sII', b'glTF', 2, total))
        fh.write(struct.pack('<I4s', len(js), b'JSON'))
        fh.write(js)
        fh.write(struct.pack('<I4s', len(binario), b'BIN\x00'))
        fh.write(binario)
    nomes = [n['name'] for n in g['nodes']]
    print('GLB: %s (%.2f MB), %d nós, %d malhas, %d materiais' % (
        os.path.normpath(SAIDA), total / 1e6, len(g['nodes']), len(g['meshes']), len(g['materials'])))
    faltam = [p for p in ('turbina', 'nacelle', 'rotor', 'pa_1', 'pa_2', 'pa_3', 'veio_lento', 'veio_rapido',
                          'anemometro', 'cata_vento', 'coluna_1_torre', 'coluna_2', 'coluna_3',
                          'amarracao_1', 'amarracao_2', 'amarracao_3', 'sensor_forca', 'casca_corte',
                          'lastro_1', 'ancora_1', 'adcp', 'cubo', 'coroa_pitch', 'motor_pitch_1',
                          'pinhao_pitch_1', 'pinhao_pitch_2', 'pinhao_pitch_3', 'coroa_yaw', 'pinhao_yaw_1',
                          'pinhao_yaw_4', 'portador_satelites', 'satelite_1', 'satelite_3', 'solar',
                          'coroa_planetaria') if p not in nomes]
    print('nós que a página procura e faltam:', faltam or 'nenhum')
    return 0 if not faltam else 1


if __name__ == '__main__':
    sys.exit(main())
