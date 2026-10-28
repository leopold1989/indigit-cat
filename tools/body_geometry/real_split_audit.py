"""Read final native local cut, ancestry and geometry invariants; never repair."""
from collections import Counter,defaultdict,deque
import json
import math
from pathlib import Path
import re

from .package import write_json
from .package import ROOT
from .real_split_prepare import BASE
from .real_split_support import load_mesh
from .mesh_audit import labels,list_body
from .mechanism_audit import field
from .local_diagnosis import area_vector,internal_determinant,rank
from .engineering import sub,dot
from .local_connectivity import shared_chain


def face_connections(mesh):
    point_faces=defaultdict(list)
    for f,ids in enumerate(mesh['faces']):
        for i in ids:point_faces[i].append(f)
    pairs=Counter()
    for ff in point_faces.values():
        for pos,a in enumerate(ff):
            for b in ff[pos+1:]:pairs[(min(a,b),max(a,b))]+=1
    equal=contained=nonconsecutive=0
    for (i,j),n in pairs.items():
        if n<2:continue
        a,b=mesh['faces'][i],mesh['faces'][j];common=set(a)&set(b)
        if n==len(a) or n==len(b):
            if len(a)==len(b):equal+=1
            else:contained+=1
        else:
            aa,bb=shared_chain(a,common),shared_chain(b,common)
            if aa is None or bb is None or (aa!=bb and aa!=list(reversed(bb))):nonconsecutive+=1
    return {'samePointSetFacePairs':equal,'containedPointSetPairs':contained,'nonconsecutiveSharedPointPairs':nonconsecutive}


def semantic(path,name):
    if name=='points':
        n,t=list_body(path);v=[tuple(map(float,row.split())) for row in re.findall(r'\(([^()]*)\)',t)];assert len(v)==n;return v
    if name=='faces':
        n,t=list_body(path);v=[tuple(map(int,row.split())) for row in re.findall(r'\d+\(([^()]*)\)',t)];assert len(v)==n;return v
    if name in ('owner','neighbour'):return labels(path)
    text=path.read_text()
    return [(n,re.sub(r'\s+','',body)) for n,body in re.findall(r'(\w+)\s*\{([^{}]+)\}',text) if 'nFaces' in body]


def native_field_time(case):
    final=case/'constant/polyMesh'
    times=[p for p in case.iterdir() if p.is_dir() and (p/'cellVolume').exists() and (p/'cellDeterminant').exists()]
    times.sort(key=lambda p:float(p.name) if p.name!='constant' else -1,reverse=True)
    numeric=sorted([p for p in case.iterdir() if p.is_dir() and re.fullmatch(r'[0-9.]+',p.name)],key=lambda p:float(p.name),reverse=True)
    for time in times:
        sources={}
        for name in ('points','faces','owner','neighbour','boundary'):
            choices=[time/'polyMesh'/name] if time.name=='constant' else [p/'polyMesh'/name for p in numeric if float(p.name)<=float(time.name)]+[final/name]
            path=next((p for p in choices if p.exists()),None)
            if path is None:break
            sources[name]=path
        if len(sources)==5 and all(semantic(path,n)==semantic(final/n,n) for n,path in sources.items()):
            return time,{n:str(p.relative_to(case)) for n,p in sources.items()}
    raise ValueError('no native fields proven to refer to final constant mesh')


def analyze(case):
    points,faces,owner,neighbor,cf=load_mesh(case)
    n=max(owner+neighbor)+1
    time,sources=native_field_time(case)
    vols,dets=field(time/'cellVolume',n),field(time/'cellDeterminant',n)
    areas=[area_vector([points[i] for i in ids]) for ids in faces]
    patch={};boundary={}
    for name,body in re.findall(r'(\w+)\s*\{([^{}]+)\}',(case/'constant/polyMesh/boundary').read_text()):
        start=re.search(r'\bstartFace\s+(\d+)',body);size=re.search(r'\bnFaces\s+(\d+)',body);kind=re.search(r'\btype\s+(\w+)',body)
        if not start or not size:continue
        ids=list(range(int(start[1]),int(start[1])+int(size[1])))
        for f in ids:patch[f]=name
        boundary[name]={'type':kind[1],'faces':ids,'area_m2':math.fsum(math.hypot(*areas[f]) for f in ids),
                       'areaVector_m2':[math.fsum(areas[f][k] for f in ids) for k in range(3)]}
    ranks={c:rank([areas[f] for f in ff if f<len(neighbor)]) for c,ff in cf.items()}
    calc={c:internal_determinant([areas[f] for f in ff if f<len(neighbor)])[0] for c,ff in cf.items()}
    error=max(abs(calc[c]-dets[c]) for c in cf)
    adjacency=defaultdict(set)
    for f,b in enumerate(neighbor):adjacency[owner[f]].add(b);adjacency[b].add(owner[f])
    remaining=set(cf);regions=0
    while remaining:
        regions+=1;q=[remaining.pop()]
        while q:
            for c in adjacency[q.pop()]&remaining:remaining.remove(c);q.append(c)
    return {'points':points,'faces':faces,'owner':owner,'neighbor':neighbor,'cf':cf,'areas':areas,'boundary':boundary,'patch':patch,'volumes':vols,'dets':dets,'ranks':ranks,
            'regions':regions,'fieldTime':time.name,'fieldMeshSources':sources,'detRecomputeMaxError':error}


def main():
    config=json.loads((BASE/'frozen-configuration.json').read_text())
    mapping=json.loads((BASE/'native-run/subset-mapping.json').read_text())
    ancestry=json.loads((BASE/'native-run/ancestry.json').read_text())
    control=BASE/'quality-3d-control'
    corrected=(control/'after-exit.txt').exists() and (control/'after-exit.txt').read_text().strip()=='0'
    case_root=control if corrected else BASE/'native-run'
    before=analyze(case_root/'before-case');after=analyze(case_root/'after-case')
    parents=ancestry['newLocalToParentLocal'];assert len(parents)==len(after['volumes'])
    children=defaultdict(list)
    for child,parent in enumerate(parents):children[parent].append(child)
    tol=config['geometryEqualityTolerances']
    def equal(a,b,relative,absolute):return abs(a-b)<=max(absolute,relative*max(abs(a),abs(b)))
    parent_rows=[]
    for parent,ids in children.items():
        old=before['volumes'][parent];new=math.fsum(after['volumes'][c] for c in ids)
        parent_rows.append({'parentLocal':parent,'sourceGlobal':mapping['localToSourceGlobalCell'][parent],'childrenLocal':ids,'nativeBefore_m3':old,'sumNativeAfter_m3':new,
                            'difference_m3':new-old,'relativeDifference':abs(new-old)/abs(old),'preserved':equal(old,new,tol['relativeVolume'],tol['absoluteVolume_m3'])})
    core=set(mapping['coreLocalCells']);core_children=[c for c,p in enumerate(parents) if p in core]
    boundary=[]
    for name,row in before['boundary'].items():
        other=after['boundary'].get(name)
        old=row['area_m2'];new=other['area_m2'] if other else None
        boundary.append({'patch':name,'typeBefore':row['type'],'typeAfter':other['type'] if other else None,'areaBefore_m2':old,'areaAfter_m2':new,
                         'relativeAreaDifference':abs(new-old)/old if old and new is not None else 0,
                         'areaPreserved':other is not None and equal(old,new,tol['relativeArea'],tol['absoluteArea_m2']),
                         'areaVectorDifference_m2':[other['areaVector_m2'][k]-row['areaVector_m2'][k] for k in range(3)] if other else None})
    bpoints={i for f in before['patch'] for i in before['faces'][f]};apoints={after['points'][i] for f in after['patch'] for i in after['faces'][f]}
    old_missing=[before['points'][i] for i in bpoints if before['points'][i] not in apoints]
    old_error=max((min(math.dist(p,q) for q in apoints) for p in old_missing),default=0.)
    new_internal=[]
    for f,neighbor in enumerate(after['neighbor']):
        owner=after['owner'][f]
        if parents[owner]==parents[neighbor] and parents[owner] in core:
            area=after['areas'][f];length=math.hypot(*area)
            new_internal.append({'face0':f,'parentLocal':parents[owner],'owner':owner,'neighbor':neighbor,'areaVector_m2':area,'normalZAlignment':abs(area[2])/length})
    native_before=(case_root/'before-checkMesh.log').read_text();native_after=(case_root/'after-checkMesh.log').read_text()
    after_sets={n:set(labels(case_root/'after-case/constant/polyMesh/sets'/n)) for n in ('cellDeterminant','concaveCells','skewFaces') if (case_root/'after-case/constant/polyMesh/sets'/n).exists()}
    warnings=list(map(int,re.findall(r'Found loop on cell (\d+)',(BASE/'native-run/refineMesh.log').read_text())))
    core_rows=[r for r in parent_rows if r['parentLocal'] in core]
    reference=BASE/'provenance/source-selected-values.json'
    if not reference.exists():
        reference=ROOT/'car-data/body-refinement/diagnostics/fastback-mesh2-local-diagnosis/native-fields/selected-values.json'
    source_native=json.loads(reference.read_text())['fields']['cellVolume']
    source_core_error=max(abs(before['volumes'][p]-source_native[str(mapping['localToSourceGlobalCell'][p])])/source_native[str(mapping['localToSourceGlobalCell'][p])] for p in core)
    total_before=math.fsum(before['volumes']);total_after=math.fsum(after['volumes'])
    overall=(all(r['preserved'] for r in parent_rows) and all(r['areaPreserved'] and r['typeBefore']==r['typeAfter'] for r in boundary)
             and equal(total_before,total_after,tol['relativeVolume'],tol['absoluteVolume_m3']) and min(after['volumes'])>0 and
             all(len(children[p])>=2 for p in core) and all(after['dets'][c]>=.001 for c in core_children) and 'Mesh OK.' in native_after)
    report={'status':'LOCAL_INVARIANTS_AND_QUALITY_PASSED' if overall else 'LOCAL_ATTEMPT_FAILED_INVARIANTS_OR_QUALITY',
            'beforeCells':len(before['volumes']),'afterCells':len(after['volumes']),'beforeRegions':before['regions'],'afterRegions':after['regions'],
            'artificialBoundaryCorrectedTo3DPatchOnCheckCopies':corrected,
            'sourceCoreCells':len(core),'coreDescendants':len(core_children),'coreChildCountHistogram':dict(Counter(len(children[p]) for p in core)),
            'coreBeforeNativeDetRange':[min(before['dets'][c] for c in core),max(before['dets'][c] for c in core)],
            'coreAfterNativeDetRange':[min(after['dets'][c] for c in core_children),max(after['dets'][c] for c in core_children)],
            'coreAfterNativeDetBelow001':sum(after['dets'][c]<.001 for c in core_children),'coreAfterRankCounts':dict(Counter(after['ranks'][c] for c in core_children)),
            'allAfterPositiveVolumes':min(after['volumes'])>0,'nativeTotalBefore_m3':total_before,'nativeTotalAfter_m3':total_after,
            'nativeTotalRelativeDifference':abs(total_after-total_before)/total_before,'totalVolumePreserved':equal(total_before,total_after,tol['relativeVolume'],tol['absoluteVolume_m3']),
            'allParentVolumesPreserved':all(r['preserved'] for r in parent_rows),'failedCoreParentVolumes':sum(not r['preserved'] for r in core_rows),
            'maximumCoreParentRelativeVolumeDifference':max(r['relativeDifference'] for r in core_rows),
            'sourceFullMeshToSubsetCoreMaximumRelativeNativeVolumeDifference':source_core_error,
            'allFailedParentVolumeCount':sum(not r['preserved'] for r in parent_rows),
            'failedHaloParentVolumes':sum(not r['preserved'] for r in parent_rows if r['parentLocal'] not in core),
            'boundaryComparisons':boundary,'oldBoundaryVertexMaxChange_m':old_error,'oldBoundaryVerticesPreserved':old_error<=tol['originalCoordinate_m'],
            'newSameParentInternalFaces':new_internal,'nativeFieldTimes':{'before':before['fieldTime'],'after':after['fieldTime']},
            'effectiveFieldMeshSources':{'before':before['fieldMeshSources'],'after':after['fieldMeshSources']},
            'detRecomputeError':{'before':before['detRecomputeMaxError'],'after':after['detRecomputeMaxError']},
            'nativeBeforeFailedCounts':list(map(int,re.findall(r'Failed (\d+) mesh checks',native_before))),
            'nativeAfterFailedCounts':list(map(int,re.findall(r'Failed (\d+) mesh checks',native_after))),
            'beforeFaceConnections':face_connections(before),'afterFaceConnections':face_connections(after),
            'afterCoreSmallDeterminantSetCount':len(after_sets.get('cellDeterminant',set())&set(core_children)),
            'afterHaloSmallDeterminantSetCount':len(after_sets.get('cellDeterminant',set())-set(core_children)),
            'afterCoreConcaveCells':len(after_sets.get('concaveCells',set())&set(core_children)),
            'afterHaloConcaveCells':len(after_sets.get('concaveCells',set())-set(core_children)),
            'unexpectedCutWarningEntries':len(warnings),'unexpectedCutWarningUniqueParents':len(set(warnings)),
            'unexpectedCutWarningCoreParents':len(set(warnings)&core),'unexpectedCutWarningHaloParents':len(set(warnings)-core),
            'unexpectedCutWarningParentLocals':sorted(set(warnings)),
            'unexpectedCutWarningSourceGlobals':[mapping['localToSourceGlobalCell'][c] for c in sorted(set(warnings))],
            'parentChildVolumes':parent_rows,'positionScope':'old boundary vertices checked; new interpolation over nonplanar polygons is not certified by this alone',
            'actual192Fixed':overall,'sourceMeshModified':False,'bodySwitches':'not_run','wholeVehicleRemesh':'not_run','flow':'not_run','solverReady':False,'mapEligible':False,'independentReview':'not_run'}
    write_json(BASE/'invariant-audit.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('parentChildVolumes','newSameParentInternalFaces','effectiveFieldMeshSources')},indent=2))


if __name__=='__main__':main()
