"""Read-only semantic reproduction gate for the installed OpenFOAM stage replay."""
import hashlib
import json
import math
from pathlib import Path
import re

from .mesh_audit import labels,list_body
from .local_diagnosis import area_vector,internal_determinant,rank
from .local_connectivity import shared_chain


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def summary(log):
    text=Path(log).read_text(errors='replace')
    def one(pattern,default=0):
        hit=re.search(pattern,text,re.M);return int(hit[1]) if hit else default
    return {'cells':one(r'^\s*cells:\s*(\d+)',None),'regions':one(r'Number of regions:\s*(\d+)',None),
            'bafflePairs':one(r'identical duplicate faces \(baffle faces\):\s*(\d+)'),
            'duplicateAnchors':one(r'duplicate \(not baffle\) faces found:\s*(\d+)'),
            'nonconsecutiveAnchors':one(r'faces with non-consecutive shared points:\s*(\d+)'),
            'conflictPoints':one(r'Writing (\d+) conflicting points'),
            'skewFaces':one(r'(\d+) highly skew faces'),
            'lowDetCells':one(r'Cells with small determinant[^\n]*number of cells:\s*(\d+)'),
            'concaveCells':one(r'Concave cells \(using face planes\) found, number of cells:\s*(\d+)'),
            'failedChecks':one(r'Failed (\d+) mesh checks'),
            'meshOK':'Mesh OK.' in text,'bodySharedEdge':bool(re.search(r'^\s*body\s+\d+\s+\d+\s+multiply connected',text,re.M))}


def payload(path):
    _,data=list_body(path);return re.sub(r'\s+','',data)


def patches(poly):
    text=(poly/'boundary').read_text()
    return [(name,*[re.search(r'\b'+key+r'\s+(\w+)\s*;',body)[1] for key in ('type','nFaces','startFace')])
            for name,body in re.findall(r'(\w+)\s*\{([^{}]+)\}',text) if 'nFaces' in body]


def points(poly):
    n,data=list_body(poly/'points');out=[tuple(map(float,row.split())) for row in re.findall(r'\(([^()]*)\)',data)]
    if len(out)!=n:raise ValueError('point count mismatch')
    return out


def gate(old_case,new_case,old_log,new_log):
    old,new=old_case/'constant/polyMesh',new_case/'constant/polyMesh'
    logs={'old':summary(old_log),'staged':summary(new_log)}
    same={name:payload(old/name)==payload(new/name) for name in ('faces','owner','neighbour')}
    same['patches']=patches(old)==patches(new)
    oldp,newp=points(old),points(new)
    error=max((math.dist(a,b) for a,b in zip(oldp,newp)),default=0.) if len(oldp)==len(newp) else None
    same['pointCount']=len(oldp)==len(newp);same['pointCoordinatesWithin1e-11m']=error is not None and error<=1e-11
    sets={}
    for name in ('cellDeterminant','skewFaces','edgeFaces','nonManifoldPoints','concaveCells','twoInternalFacesCells'):
        a,b=old/'sets'/name,new/'sets'/name
        aa=set(labels(a)) if a.exists() else set();bb=set(labels(b)) if b.exists() else set()
        sets[name]={'old':len(aa),'staged':len(bb),'sameIds':aa==bb}
    success=logs['old']==logs['staged'] and all(same.values()) and all(r['sameIds'] for r in sets.values())
    return {'status':'REPRODUCED' if success else 'NOT_REPRODUCED_STOP_AB','passed':success,'checkMesh':logs,'semanticEquality':same,
            'maxCorrespondingPointDifference_m':error,'sets':sets,'coordinateEqualityTolerance_m':1e-11,
            'scope':'numbering-preserving entire connectivity, coordinates, patches and native diagnostics; no scientific validation'}


def local_evidence(case):
    poly=case/'constant/polyMesh';pp=points(poly)
    n,body=list_body(poly/'faces');faces=[list(map(int,row.split())) for row in re.findall(r'\d+\(([^()]*)\)',body)]
    if len(faces)!=n:raise ValueError('face count mismatch')
    owner,neighbor=labels(poly/'owner'),labels(poly/'neighbour')
    patch={f:name for name,kind,size,start in patches(poly) for f in range(int(start),int(start)+int(size))}
    bad=set(labels(poly/'sets/cellDeterminant')) if (poly/'sets/cellDeterminant').exists() else set()
    cellfaces={c:[] for c in bad}
    for f,c in enumerate(owner):
        if c in bad:cellfaces[c].append(f)
        if f<len(neighbor) and neighbor[f] in bad:cellfaces[neighbor[f]].append(f)
    rows=[]
    for c,ff in cellfaces.items():
        ids=set(i for f in ff for i in faces[f]);a=[area_vector([pp[i] for i in faces[f]]) for f in ff if f<len(neighbor)]
        cen=[math.fsum(pp[i][k] for i in ids)/len(ids) for k in range(3)]
        rows.append({'cell0':c,'vertexMean_m':cen,'wheelQuadrant':('F' if cen[0]>0 else 'R')+('L' if cen[1]>0 else 'R'),
                     'internalFaces':sum(f<len(neighbor) for f in ff),'internalRank':rank(a),'internalDeterminant':internal_determinant(a)[0],
                     'patches':sorted(set(patch[f] for f in ff if f in patch)),
                     'points_m':[pp[i] for i in sorted(ids)],'faces':[{ 'face0':f,'pointIds':faces[f],'patch':patch.get(f),'owner':owner[f],'neighbor':neighbor[f] if f<len(neighbor) else None} for f in ff]})
    edge_ids=labels(poly/'sets/edgeFaces') if (poly/'sets/edgeFaces').exists() else []
    baffles=[];contained=[];nonconsecutive=[]
    for pos,i in enumerate(sorted(edge_ids)):
        a=faces[i];aa=set(a)
        for j in sorted(edge_ids)[pos+1:]:
            b=faces[j];common=aa&set(b);count=len(common)
            if count==len(a) or count==len(b):
                if len(a)==len(b):
                    rev=list(reversed(b));opposite=any(a==rev[k:]+rev[:k] for k in range(len(rev)))
                    baffles.append({'faceA':i,'faceB':j,'opposite':opposite,'patches':[patch.get(i),patch.get(j)],'points_m':[pp[k] for k in a]})
                else:contained.append((i,j))
            elif count>=2:
                x,y=shared_chain(a,common),shared_chain(b,common)
                if x is None or y is None or (x!=y and x!=list(reversed(y))):nonconsecutive.append((i,j))
    return {'nativeBadCellSetSize':len(bad),'lowDetCells':rows,'baffles':baffles,'containedPairs':contained,'nonconsecutivePairs':nonconsecutive,
            'edgeFaces':[{'face0':f,'pointIds':faces[f],'points_m':[pp[i] for i in faces[f]],'patch':patch.get(f)} for f in edge_ids],
            'scope':'native bad sets and explicit selected connectivity; absence here does not independently prove all surface intersections absent'}
