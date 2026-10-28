"""Freeze two tiny native geometry/connection controls, never a vehicle mesh."""
import difflib
import json
from pathlib import Path
import shutil

from .package import ROOT,sha,write_json

BASE=ROOT/'car-data/body-refinement/diagnostics/fastback-local-mechanism-tests-1'
OLD=ROOT/'car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-2'


def header(name,body):
    return 'FoamFile\n{ version 2.0; format ascii; class dictionary; object '+name+'; }\n'+body+'\n'


def main():
    BASE.mkdir(parents=True,exist_ok=False)
    for name,nz in [('one-layer',1),('two-layers',2)]:
        case=BASE/'frozen-cases'/name
        (case/'system').mkdir(parents=True)
        (case/'constant').mkdir()
        for file in ('controlDict','fvSchemes','fvSolution','meshQualityDict'):
            shutil.copyfile(OLD/'frozen-case/system'/file,case/'system'/file)
        mesh=header('blockMeshDict',f'''scale 1;
vertices ((0 0 0) (.08 0 0) (.08 .08 0) (0 .08 0) (0 0 .0125) (.08 0 .0125) (.08 .08 .0125) (0 .08 .0125));
blocks (hex (0 1 2 3 4 5 6 7) (4 4 {nz}) simpleGrading (1 1 1));
edges ();
boundary
(
 lowerWall {{ type wall; faces ((0 3 2 1)); }}
 upperWall {{ type wall; faces ((4 5 6 7)); }}
 sideX0 {{ type patch; faces ((0 4 7 3)); }}
 sideX1 {{ type patch; faces ((1 2 6 5)); }}
 sideY0 {{ type patch; faces ((0 1 5 4)); }}
 sideY1 {{ type patch; faces ((3 7 6 2)); }}
);
mergePatchPairs ();''')
        (case/'system/blockMeshDict').write_text(mesh,encoding='ascii',newline='\n')
    a=(BASE/'frozen-cases/one-layer/system/blockMeshDict').read_text()
    b=(BASE/'frozen-cases/two-layers/system/blockMeshDict').read_text()
    (BASE/'single-variable.diff').write_text(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='one-layer/blockMeshDict',tofile='two-layers/blockMeshDict')),encoding='utf-8')
    proposal=BASE/'body-switch-plan-NOT-RUN'
    proposal.mkdir()
    original=(OLD/'frozen-case/system/snappyHexMeshDict').read_text()
    key='castellatedMesh true; snap true; addLayers false;'
    common=original.replace(key,key+'\ndebugFlags (mesh intersections featureSeeds attraction);',1)
    variants={'baseline':common,'A-no-merge':common.replace(key,key+'\nmergePatchFaces false;',1),
              'B-no-split':common.replace('nFaceSplitInterval 5;','nFaceSplitInterval -1;',1)}
    for name,text in variants.items():
        (proposal/(name+'-snappyHexMeshDict')).write_text(text,encoding='ascii',newline='\n')
        if name!='baseline':
            diff=''.join(difflib.unified_diff(common.splitlines(True),text.splitlines(True),fromfile='baseline',tofile=name))
            (proposal/(name+'.diff')).write_text(diff,encoding='utf-8',newline='\n')
    write_json(proposal/'plan.json',{'execution':'not_run_pending_decision','reason':'same pre-snap/castellated state and per-face lineage absent; full pipeline required for actual4 baffle mechanism',
        'sourceFrozenRunSha256':sha(OLD/'frozen-run.json'),'files':{p.name:sha(p) for p in proposal.iterdir() if p.is_file()},
        'caseOrder':['baseline','A-no-merge','B-no-split'],'sameGeometryAndQuality':True,
        'estimatedWall_s':[600,900],'hardCumulativeWall_s':1800,'perCaseWall_s':600,'perCaseVirtualMemory_bytes':6*1024**3,
        'observedCellStop':1500000,'perCaseIntermediateStorageStop_bytes':8*1024**3,'minimumDiskFree_bytes':30*1024**3,
        'noRunsAuthorizedByThisFile':True})
    config={'schema':'native-local-mechanism-test-1','identity':'fastback-local-mechanism-tests-1','provenance':'assumed','origin':'analytic_fixture','frame':'x_y_z_right_handed_z_up','unit':'m',
            'vehicleGeometry':False,'externalBounds_m':[[0,0,0],[.08,.08,.0125]],'expectedTotalVolume_m3':.00008,
            'cases':{'one-layer':{'cells':16,'Nz':1,'expectedFullCheck':'fail_internal_determinant','expectedCellVolume_m3':.000005},
                     'two-layers':{'cells':32,'Nz':2,'expectedFullCheck':'Mesh OK','expectedCellVolume_m3':.0000025}},
            'invariants':['external bounds/physical wall planes and patch types unchanged','total volume and each boundary area unchanged','matching internal faces with one owner and one neighbour','no nonmanifold connections; one region; no other mesh errors'],
            'budget':{'cases':2,'processes':1,'totalWall_s':120,'stageWall_s':30,'stageCPU_s':30,'virtualMemory_bytes':1024**3,'log_bytes':4*1024**2,'file_bytes':32*1024**2},
            'qualityDictSha256':sha(OLD/'frozen-case/system/meshQualityDict'),'bodySwitchesExecution':'not_run_pending_decision',
            'files':{str(p.relative_to(BASE)).replace('\\','/'):sha(p) for p in (BASE/'frozen-cases').rglob('*') if p.is_file()},
            'solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'}
    write_json(BASE/'frozen-configuration.json',config)
    print(json.dumps({'frozenConfigSha256':sha(BASE/'frozen-configuration.json'),'cases':['one-layer','two-layers'],'bodySwitches':'NOT_RUN'}))


if __name__=='__main__':
    main()
