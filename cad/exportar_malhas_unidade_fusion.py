"""Exporta as malhas da unidade flutuante a partir do Fusion, com a hierarquia e os pivôs.

Corre dentro do Fusion (Utilities › Scripts and Add-Ins), com o documento «unidade_flutuante» ativo.
Escreve em cad/malhas/: manifesto.json (árvore de ocorrências, matrizes locais, corpos, cores) e, por
corpo, <id>.pos / <id>.nrm (float32, cm) e <id>.idx (uint32). Depois: python cad/gerar_glb_unidade.py.

Fica de fora o que a página desenha sozinha (ver MODELO_3D.md): o fundo do mar, as correntes e o cabo.
"""
import json
import os
from array import array

import adsk.core
import adsk.fusion

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'malhas') if '__file__' in globals() \
    else os.path.join(os.environ.get('PARQUE_CAD', os.getcwd()), 'malhas')
EXCLUIR_COMPONENTES = {'fundo_mar'}
EXCLUIR_CORPOS = {'corrente', 'cabo'}


def cor(ap):
    p = ap.appearanceProperties.itemById('opaque_albedo') if ap else None
    if p:
        c = adsk.core.ColorProperty.cast(p).value
        return [c.red, c.green, c.blue]
    return [200, 200, 200]


def run(_context: str):
    app = adsk.core.Application.get()
    if app.activeDocument.name.split(' ')[0] != 'unidade_flutuante':
        raise RuntimeError('documento ativo inesperado: ' + app.activeDocument.name)
    des = adsk.fusion.Design.cast(app.activeProduct)
    os.makedirs(OUT, exist_ok=True)
    n = {'corpos': 0, 'triangulos': 0}

    def corpos(comp):
        lista = []
        for b in comp.bRepBodies:
            if b.name in EXCLUIR_CORPOS or not b.isLightBulbOn:
                continue
            calc = b.meshManager.createMeshCalculator()
            calc.setQuality(adsk.fusion.TriangleMeshQualityOptions.NormalQualityTriangleMesh)
            mesh = calc.calculate()
            fid = 'm%03d' % n['corpos']
            for ext, tipo, dados in (('pos', 'f', mesh.nodeCoordinatesAsFloat),
                                     ('nrm', 'f', mesh.normalVectorsAsFloat),
                                     ('idx', 'I', mesh.nodeIndices)):
                with open(os.path.join(OUT, fid + '.' + ext), 'wb') as fh:
                    array(tipo, dados).tofile(fh)
            lista.append({'nome': b.name, 'id': fid, 'cor': cor(b.appearance),
                          'material': b.appearance.name if b.appearance else 'padrao',
                          'vertices': mesh.nodeCount, 'triangulos': mesh.triangleCount})
            n['corpos'] += 1
            n['triangulos'] += mesh.triangleCount
        return lista

    def no(occ):
        c = occ.component
        m = occ.transform2
        return {'nome': c.name,
                'matriz': [m.getCell(r, k) for k in range(4) for r in range(4)],
                'corpos': corpos(c),
                'filhos': [no(c.occurrences.item(i)) for i in range(c.occurrences.count)
                           if c.occurrences.item(i).component.name not in EXCLUIR_COMPONENTES]}

    root = des.rootComponent
    arvore = {'nome': 'unidade_flutuante',
              'matriz': [1.0 if r == k else 0.0 for k in range(4) for r in range(4)],
              'corpos': corpos(root),
              'filhos': [no(root.occurrences.item(i)) for i in range(root.occurrences.count)
                         if root.occurrences.item(i).component.name not in EXCLUIR_COMPONENTES]}
    with open(os.path.join(OUT, 'manifesto.json'), 'w', encoding='utf-8') as fh:
        json.dump(arvore, fh, ensure_ascii=False, indent=1)
    print('exportado: %d corpos, %d triangulos -> %s' % (n['corpos'], n['triangulos'], OUT))
