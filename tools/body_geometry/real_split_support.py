"""Exact coordinate/face-cycle signatures and native ancestry support, no repair."""
import hashlib
import json
from pathlib import Path
import re

from .mesh_audit import labels,list_body


def load_mesh(case,selected=None):
    poly=Path(case)/'constant/polyMesh'
    n,text=list_body(poly/'points')
    points=[tuple(map(float,row.split())) for row in re.findall(r'\(([^()]*)\)',text)]
    assert len(points)==n
    n,text=list_body(poly/'faces')
    faces=[list(map(int,row.split())) for row in re.findall(r'\d+\(([^()]*)\)',text)]
    assert len(faces)==n
    owner,neighbor=labels(poly/'owner'),labels(poly/'neighbour')
    cf={}
    for f,c in enumerate(owner):
        if selected is None or c in selected:cf.setdefault(c,[]).append(f)
    for f,c in enumerate(neighbor):
        if selected is None or c in selected:cf.setdefault(c,[]).append(f)
    return points,faces,owner,neighbor,cf


def canonical_face(pp):
    pp=[tuple(0. if x==0 else x for x in p) for p in pp]
    reverse=list(reversed(pp))
    return min(tuple(q[k:]+q[:k]) for q in (pp,reverse) for k in range(len(q)))


def signature(points,faces,faceids):
    cycles=sorted(canonical_face([points[i] for i in faces[f]]) for f in faceids)
    return hashlib.sha256(json.dumps(cycles,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def write_set(case,name,ids):
    path=Path(case)/'constant/polyMesh/sets'/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text('FoamFile\n{ version 2.0; format ascii; class cellSet; location "constant/polyMesh/sets"; object '+name+'; }\n'+str(len(ids))+'\n(\n'+'\n'.join(map(str,ids))+'\n)\n',encoding='ascii')


def subset_mapping(case,base):
    expected=json.loads((Path(base)/'inputs/source-cell-signatures.json').read_text())
    lookup={row['signature']:int(c) for c,row in expected.items()}
    assert len(lookup)==len(expected),'ambiguous source cell signature'
    points,faces,owner,neighbor,cf=load_mesh(case)
    mapping=[]
    for c in range(max(owner+neighbor)+1):
        sig=signature(points,faces,cf[c])
        if sig not in lookup:raise ValueError('native subset changed cell surface signature or unmatched cell '+str(c))
        mapping.append(lookup[sig])
    assert len(mapping)==len(expected) and len(set(mapping))==len(mapping),'subset coverage differs'
    core=set(json.loads((Path(base)/'inputs/selection.json').read_text())['sourceCoreCells'])
    local=[i for i,g in enumerate(mapping) if g in core]
    assert len(local)==192
    result={'localToSourceGlobalCell':mapping,'coreLocalCells':local,'signatureMethod':'all cyclic face coordinate rings up to reversal; exact float roundtrip; unique bijection','verified':True}
    (Path(base)/'native-run/subset-mapping.json').write_text(json.dumps(result,indent=2)+'\n')
    write_set(case,'refineTargets',local)
    return result
