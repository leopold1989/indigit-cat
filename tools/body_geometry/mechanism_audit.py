"""Audit actual tiny native cases against frozen analytic invariants."""
from collections import Counter,defaultdict,deque
import json
import math
import re

from .package import write_json
from .mechanism_prepare import BASE
from .mesh_audit import list_body,labels
from .local_diagnosis import area_vector,internal_determinant,rank
from .engineering import sub,dot


def field(path,n):
    text=path.read_text()
    match=re.search(r'internalField\s+nonuniform\s+List<scalar>\s+(\d+)\s*\((.*?)\)\s*;',text,re.S)
    if match:
        values=list(map(float,match[2].split()))
        assert len(values)==int(match[1])==n
        return values
    match=re.search(r'internalField\s+uniform\s+([^;]+);',text)
    assert match, path
    return [float(match[1])]*n


def analyze(name):
    case=BASE/'native-run'/name/'case'
    poly=case/'constant/polyMesh'
    n,text=list_body(poly/'points')
    points=[tuple(map(float,row.split())) for row in re.findall(r'\(([^()]*)\)',text)]
    assert len(points)==n
    n,text=list_body(poly/'faces')
    faces=[list(map(int,row.split())) for row in re.findall(r'\d+\(([^()]*)\)',text)]
    assert len(faces)==n
    owner,neighbor=labels(poly/'owner'),labels(poly/'neighbour')
    cells=max(owner+neighbor)+1
    cf=defaultdict(list)
    adjacency=defaultdict(set)
    for f,c in enumerate(owner):cf[c].append(f)
    for f,c in enumerate(neighbor):
        assert c!=owner[f]
        cf[c].append(f)
        adjacency[c].add(owner[f]);adjacency[owner[f]].add(c)
    seen={0};q=deque([0])
    while q:
        for c in adjacency[q.popleft()]-seen:
            seen.add(c);q.append(c)
    assert len(seen)==cells
    centers={c:tuple(math.fsum(points[i][k] for i in set(j for f in ff for j in faces[f]))/len(set(j for f in ff for j in faces[f])) for k in range(3)) for c,ff in cf.items()}
    areas=[area_vector([points[i] for i in ff]) for ff in faces]
    for f in range(len(neighbor)):
        assert dot(areas[f],sub(centers[neighbor[f]],centers[owner[f]]))>0
    boundary={}
    for patch,section in re.findall(r'(\w+)\s*\{([^{}]+)\}',(poly/'boundary').read_text()):
        start=re.search(r'\bstartFace\s+(\d+)',section)
        size=re.search(r'\bnFaces\s+(\d+)',section)
        kind=re.search(r'\btype\s+(\w+)',section)
        if not start or not size:continue
        ids=range(int(start[1]),int(start[1])+int(size[1]))
        for f in ids:
            center=tuple(sum(points[i][k] for i in faces[f])/len(faces[f]) for k in range(3))
            assert dot(areas[f],sub(center,centers[owner[f]]))>0
        boundary[patch]={'type':kind[1],'area_m2':math.fsum(math.hypot(*areas[f]) for f in ids)}
    volumes=field(case/'constant/cellVolume',cells)
    native_det=field(case/'constant/cellDeterminant',cells)
    calculated=[internal_determinant([areas[f] for f in cf[c] if f<len(neighbor)])[0] for c in range(cells)]
    ranks=[rank([areas[f] for f in cf[c] if f<len(neighbor)]) for c in range(cells)]
    assert min(volumes)>0
    assert max(abs(a-b) for a,b in zip(calculated,native_det))<1e-12
    interface=[f for f in range(len(neighbor)) if all(abs(points[i][2]-.00625)<1e-14 for i in faces[f])]
    assert len({tuple(sorted(points[i] for i in ids)) for ids in faces})==len(faces)
    log=(BASE/'native-run'/name/'checkMesh.log').read_text()
    boxes={str(c):[[min(points[i][k] for f in cf[c] for i in faces[f]) for k in range(3)],[max(points[i][k] for f in cf[c] for i in faces[f]) for k in range(3)]] for c in range(cells)}
    return {'cells':cells,'internalFaces':len(neighbor),'connectedRegions':1,'boundary':boundary,
            'bounds_m':[[min(p[k] for p in points) for k in range(3)],[max(p[k] for p in points) for k in range(3)]],
            'totalVolume_m3':math.fsum(volumes),'nativeVolumes_m3':volumes,'nativeInternalDeterminants':native_det,'internalRanks':ranks,
            'rankCounts':dict(Counter(ranks)),'sharedHorizontalInterfaceFaces':len(interface),
            'horizontalInterfaceArea_m2':math.fsum(math.hypot(*areas[f]) for f in interface),
            'maximumDeterminantRecomputeDifference':max(abs(a-b) for a,b in zip(calculated,native_det)),
            'cellBounds_m':boxes,'MeshOK':'Mesh OK.' in log,'failedCheckCount':int(re.search(r'Failed (\d+) mesh checks',log)[1]) if 'Failed ' in log else 0}


def main():
    one,two=analyze('one-layer'),analyze('two-layers')
    for name in one['boundary']:
        assert one['boundary'][name]['type']==two['boundary'][name]['type']
        assert abs(one['boundary'][name]['area_m2']-two['boundary'][name]['area_m2'])<1e-12
    assert one['bounds_m']==two['bounds_m']==[[0.,0.,0.],[.08,.08,.0125]]
    assert abs(one['totalVolume_m3']-two['totalVolume_m3'])<1e-15
    assert abs(one['totalVolume_m3']-.00008)<1e-15
    assert one['cells']==16 and two['cells']==32
    assert one['failedCheckCount']==1 and not one['MeshOK']
    assert max(abs(v) for v in one['nativeInternalDeterminants'])<1e-15 and one['rankCounts']=={2:16}
    assert two['MeshOK'] and two['failedCheckCount']==0 and min(two['nativeInternalDeterminants'])>=.001 and two['rankCounts']=={3:32}
    assert two['sharedHorizontalInterfaceFaces']==16 and abs(two['horizontalInterfaceArea_m2']-.0064)<1e-12
    nesting=[]
    for parent,b in one['cellBounds_m'].items():
        children=[c for c,v in two['cellBounds_m'].items() if all(abs(v[t][k]-b[t][k])<1e-12 for t in range(2) for k in range(2))]
        assert len(children)==2
        assert abs(sum(two['nativeVolumes_m3'][int(c)] for c in children)-one['nativeVolumes_m3'][int(parent)])<1e-15
        nesting.append({'parentCell':int(parent),'childCells':list(map(int,children))})
    result={'status':'native_analytic_mechanism_supported','one-layer':one,'two-layers':two,'parentChildNesting':nesting,
            'externalShapeBoundaryAndVolumeUnchanged':True,'faceMatchingAndOrientationChecked':True,
            'bodySwitchTest':'not_run_missing_pre_snap_input_pending_decision','actual192CellsFixed':False,'wholeVehicleMesh':'not_run','flow':'not_run',
            'solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'}
    write_json(BASE/'native-invariant-audit.json',result)
    print(json.dumps({'status':result['status'],'before':{'cells':one['cells'],'failedChecks':one['failedCheckCount'],'determinants':sorted(set(one['nativeInternalDeterminants']))},
                      'after':{'cells':two['cells'],'MeshOK':two['MeshOK'],'detRange':[min(two['nativeInternalDeterminants']),max(two['nativeInternalDeterminants'])]},
                      'totalVolume_m3':one['totalVolume_m3'],'newConformingInternalFaces':two['sharedHorizontalInterfaceFaces'],'externalShapeUnchanged':True}))


if __name__=='__main__':main()
