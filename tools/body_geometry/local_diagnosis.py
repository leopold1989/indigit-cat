"""REQ-048 read-only extraction and local area-tensor/connection diagnostics."""
from collections import Counter,defaultdict
import json
import math
from pathlib import Path

from .engineering import cross,dot,sub
from .mesh_audit import labels,list_body
from .package import ROOT,sha,write_json
import re

BASE=ROOT/'car-data/body-refinement/diagnostics/fastback-mesh2-local-diagnosis'
SOURCE=ROOT/'car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-2'


def determinant(m):
    return (m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])
            -m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])
            +m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]))


def area_vector(points):
    origin=points[0]
    terms=[cross(sub(a,origin),sub(b,origin)) for a,b in zip(points,points[1:]+points[:1])]
    return tuple(math.fsum(t[k] for t in terms)/2 for k in range(3))


def internal_determinant(areas):
    if not areas:
        return 0.,[[0.]*3 for _ in range(3)]
    average=math.fsum(math.hypot(*a) for a in areas)/len(areas)
    normalized=[[x/average for x in a] for a in areas]
    tensor=[[math.fsum(a[i]*a[j] for a in normalized) for j in range(3)] for i in range(3)]
    return abs(determinant(tensor))/8,tensor


def all_face_determinant(areas):
    total=math.fsum(math.hypot(*a) for a in areas)
    tensor=[[math.fsum(a[i]*a[j]/math.hypot(*a) for a in areas)/total for j in range(3)] for i in range(3)]
    return determinant(tensor)/0.037037037037037


def rank(vectors):
    rows=[list(v) for v in vectors]
    scale=max((abs(x) for row in rows for x in row),default=0.)
    if not scale:
        return 0
    rows=[[x/scale for x in row] for row in rows]
    result=0
    for col in range(3):
        pivot=max(range(result,len(rows)),key=lambda i:abs(rows[i][col]),default=None)
        if pivot is None or abs(rows[pivot][col])<1e-10:
            continue
        rows[result],rows[pivot]=rows[pivot],rows[result]
        value=rows[result][col]
        rows[result]=[x/value for x in rows[result]]
        for i in range(result+1,len(rows)):
            factor=rows[i][col]
            rows[i]=[x-factor*y for x,y in zip(rows[i],rows[result])]
        result+=1
    return result


def main():
    BASE.mkdir(parents=True,exist_ok=False)
    poly=SOURCE/'native-run/case/constant/polyMesh'
    n,text=list_body(poly/'points')
    points=[tuple(map(float,row.split())) for row in re.findall(r'\(([^()]*)\)',text)]
    assert len(points)==n
    n,text=list_body(poly/'faces')
    faces=[list(map(int,row.split())) for row in re.findall(r'\d+\(([^()]*)\)',text)]
    assert len(faces)==n
    owner,neighbor=labels(poly/'owner'),labels(poly/'neighbour')
    patches=json.loads((SOURCE/'analysis/mesh-audit.json').read_text())['patches']
    patch={i:p['name'] for p in patches for i in range(p['startFace'],p['startFace']+p['nFaces'])}
    sets={name:labels(poly/'sets'/name) for name in ('cellDeterminant','skewFaces','edgeFaces','nonManifoldPoints')}
    selected_cells=set(sets['cellDeterminant'])
    interesting=set(sets['skewFaces'])|set(sets['edgeFaces'])
    conflict=set(sets['nonManifoldPoints'])
    for f,ids in enumerate(faces):
        if f in interesting or conflict.intersection(ids):
            selected_cells.add(owner[f])
            if f<len(neighbor):
                selected_cells.add(neighbor[f])
    cf=defaultdict(list)
    for f,ids in enumerate(faces):
        if owner[f] in selected_cells:
            cf[owner[f]].append((f,1))
        if f<len(neighbor) and neighbor[f] in selected_cells:
            cf[neighbor[f]].append((f,-1))
    used_faces=set(f for rows in cf.values() for f,_ in rows)
    used_points=set(i for f in used_faces for i in faces[f])
    local={'schema':'extracted-local-mesh-1','points_m':{str(i):points[i] for i in sorted(used_points)},
           'faces':{str(f):{'points':faces[f],'owner':owner[f],'neighbor':neighbor[f] if f<len(neighbor) else None,'patch':patch.get(f,'internal')} for f in sorted(used_faces)},
           'cells':{str(c):rows for c,rows in sorted(cf.items())},'sets':sets,
           'sourceFiles':{n:sha(poly/n) for n in ('points','faces','owner','neighbour','boundary')},
           'note':'IDs are source mesh2 global labels; no topology or coordinates modified'}
    write_json(BASE/'local-mesh.json',local)
    results=[]
    for cell in sets['cellDeterminant']:
        records=[]
        allareas,internal=[],[]
        ids=set(i for f,_ in cf[cell] for i in faces[f])
        center=tuple(math.fsum(points[i][k] for i in ids)/len(ids) for k in range(3))
        volume=0.
        for f,sign in cf[cell]:
            pp=[points[i] for i in faces[f]]
            area=area_vector(pp)
            allareas.append(area)
            if f<len(neighbor):
                internal.append(area)
            p0=sub(pp[0],center)
            volume+=sign*math.fsum(dot(p0,cross(sub(pp[i],center),sub(pp[i+1],center)))/6 for i in range(1,len(pp)-1))
            records.append({'face0':f,'patch':patch.get(f,'internal'),'otherCell':neighbor[f] if sign==1 and f<len(neighbor) else owner[f] if sign==-1 else None,'outwardSign':sign,'areaVector_m2':area})
        internal_det,tensor=internal_determinant(internal)
        wallnames=sorted({r['patch'] for r in records if r['patch']!='internal'})
        results.append({'cell0':cell,'vertexMean_m':center,'patches':wallnames,'internalFaceCount':len(internal),
                        'internalAreaRank':rank(internal),'internalAreaTensor':tensor,'internalDeterminant':internal_det,
                        'allFaceDeterminant':all_face_determinant(allareas),'fanSignedVolume_m3':volume,'faces':records})
    write_json(BASE/'cell-mechanism.json',{'schema':'cell-area-mechanism-1','cells':results,
               'internalRankCounts':dict(Counter(r['internalAreaRank'] for r in results)),
               'internalFaceCountCounts':dict(Counter(r['internalFaceCount'] for r in results)),
               'internalDeterminantRange':[min(r['internalDeterminant'] for r in results),max(r['internalDeterminant'] for r in results)],
               'allFaceDeterminantRange':[min(r['allFaceDeterminant'] for r in results),max(r['allFaceDeterminant'] for r in results)],
               'fanSignedVolumeRange_m3':[min(r['fanSignedVolume_m3'] for r in results),max(r['fanSignedVolume_m3'] for r in results)]})
    write_json(BASE/'selection.json',{'cellIds':sorted(selected_cells),'skewFaceIds':sets['skewFaces'],'determinantCellIds':sets['cellDeterminant'],'patches':patches})
    with (BASE/'local-preview.obj').open('x',encoding='ascii',newline='\n') as out:
        mapping={i:j+1 for j,i in enumerate(sorted(used_points))}
        for i in sorted(used_points):
            out.write('v '+' '.join(format(x,'.17g') for x in points[i])+'\n')
        for f in sorted(used_faces):
            out.write('g '+patch.get(f,'internal')+'\n')
            out.write('f '+' '.join(str(mapping[i]) for i in faces[f])+'\n')
    print(json.dumps({'selectedCells':len(selected_cells),'localFaces':len(used_faces),'localPoints':len(used_points),
                      'internalRankCounts':dict(Counter(r['internalAreaRank'] for r in results)),
                      'internalFaceCounts':dict(Counter(r['internalFaceCount'] for r in results)),
                      'allFaceDeterminantRange':[min(r['allFaceDeterminant'] for r in results),max(r['allFaceDeterminant'] for r in results)],
                      'fanVolumeRange_m3':[min(r['fanSignedVolume_m3'] for r in results),max(r['fanSignedVolume_m3'] for r in results)]}))


if __name__=='__main__':
    main()
