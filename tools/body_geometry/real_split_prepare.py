"""Freeze the192 real mesh2 cells plus exactly two face-neighbor rings."""
import json
from pathlib import Path
import shutil

from .package import ROOT,sha,write_json
from .mesh_audit import labels

BASE=ROOT/'car-data/body-refinement/diagnostics/fastback-real-cell-split-1'
SOURCE=ROOT/'car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-2'


def main():
    BASE.mkdir(parents=True,exist_ok=False)
    poly=SOURCE/'native-run/case/constant/polyMesh'
    owner,neighbor=labels(poly/'owner'),labels(poly/'neighbour')
    core=set(labels(poly/'sets/cellDeterminant'))
    assert len(core)==192
    selected=set(core)
    frontier=set(core)
    rings=[]
    for _ in range(2):
        following=set()
        for a,b in zip(owner,neighbor):
            if a in frontier:following.add(b)
            if b in frontier:following.add(a)
        following-=selected
        selected|=following
        frontier=following
        rings.append(sorted(following))
    if len(selected)>4000:raise ValueError('finite halo exceeds4000-cellpreflightlimit')
    inputs=BASE/'inputs'
    inputs.mkdir()
    write_json(inputs/'selection.json',{'sourceCoreCells':sorted(core),'faceNeighborRings':rings,'sourceLocalDomainCells':sorted(selected),'ringCount':2})
    system=inputs/'system'
    system.mkdir()
    for name in ('controlDict','fvSchemes','fvSolution','meshQualityDict'):
        shutil.copyfile(SOURCE/'frozen-case/system'/name,system/name)
    (system/'refineMeshDict').write_text('''FoamFile
{ version 2.0; format ascii; class dictionary; object refineMeshDict; }
set refineTargets;
coordinateSystem global;
globalCoeffs { tan1 (1 0 0); tan2 (0 0 1); }
directions (tan2);
useHexTopology false;
geometricCut true;
writeMesh true;
''',encoding='ascii',newline='\n')
    config={'schema':'real-cell-local-split-1','identity':'fastback-real-cell-split-1','provenance':'assumed',
            'sourceGeometryId':json.loads((SOURCE/'frozen-run.json').read_text())['geometryId'],
            'sourceMeshInventorySha256':sha(SOURCE/'native-run/output-inventory.json'),'sourceCaseRelative':'fastback-fixed-ground-mesh-2/native-run/case',
            'sourceCoreCellCount':192,'domainCellCount':len(selected),'haloRings':2,'haloMaxCells':4000,
            'direction_B':[0,0,1],'method':'installed refineMesh geometricCut, global tan2; non-hex topology; one attempt',
            'preserve':['original physical patch names/type/position/area','local exposed-fluid boundary geometry','native total and parent-child volumes','conforming oriented faces','original source mesh bytes'],
            'artificialBoundary':'oldInternalFaces; explicitly truncated fluid boundary, not a new physical wall',
            'qualityRule':'full unchanged checkMesh and per-core native determinant/rank; classify artificial halo boundary effects, never waive failure',
            'budgets':{'processes':1,'virtualMemory_bytes':3*1024**3,'totalWall_s':300,'stageWall_s':90,'stageCPU_s':90,'maxRefinedLocalCells':10000,'log_bytes':16*1024**2,'singleFile_bytes':256*1024**2},
            'sourcePolyFiles':{n:sha(poly/n) for n in ('points','faces','owner','neighbour','boundary')},
            'files':{str(p.relative_to(BASE)).replace('\\','/'):sha(p) for p in inputs.rglob('*') if p.is_file()},
            'bodySwitchRuns':'not_run','thirdWholeVehicleMesh':'not_run','flow':'not_run','solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'}
    write_json(BASE/'frozen-configuration.json',config)
    print(json.dumps({'coreCells':192,'haloRingSizes':list(map(len,rings)),'localDomainCells':len(selected),'frozenConfigSha256':sha(BASE/'frozen-configuration.json')}))


if __name__=='__main__':main()
