"""Freeze authorized upstream replay; no native meshing is executed here."""
import json
from pathlib import Path
import shutil
import subprocess
from .package import ROOT,sha,write_json

BASE=ROOT/'car-data/body-refinement/diagnostics/fastback-upstream-stage-compare-1'
SOURCE=BASE.parent/'fastback-fixed-ground-mesh-2'
PLAN=BASE.parent/'fastback-real-cell-split-1/body-stage-plan-NOT-RUN'

def main():
    BASE.mkdir(exist_ok=False)
    old=json.loads((SOURCE/'frozen-run.json').read_text())
    for rel,expected in old['files'].items():
        if sha(SOURCE/rel)!=expected:raise ValueError('source input changed '+rel)
    plan=json.loads((PLAN/'plan.json').read_text())
    for rel,expected in plan['files'].items():
        if sha(PLAN/rel)!=expected:raise ValueError('prepared plan changed '+rel)
    shutil.copytree(SOURCE/'frozen-case',BASE/'frozen-case')
    shutil.copytree(PLAN,BASE/'stage-dictionaries')
    shutil.copyfile(SOURCE/'frozen-run.json',BASE/'source-frozen-run.json')
    (BASE/'git-status-before.txt').write_text(subprocess.check_output(['git','status','--short'],cwd=ROOT,text=True),encoding='utf-8')
    config={'identity':'fastback-upstream-stage-compare-1','requirement':'REQ-051','design':'DES-052','sourceGeometryId':old['geometryId'],
            'sourceConfigId':old['configId'],'provenance':'assumed','origin':'simulation','frame':'B: X forward,Y left,Z up','units':'SI',
            'ground':'fixed wall, original independent contact-skirt geometry unchanged','wheels':'fixed walls',
            'gitHead':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'budget':{'meshWall_s':1800,'eachCommon_s':30,'eachCastellate_s':90,'eachSnap_s':500,'eachCheck_s':90,
                      'virtualMemory_bytes':6*1024**3,'observedCells':1500000,'caseBytes':8*1024**3,'minimumFreeBytes':30*1024**3,
                      'minimumAvailableMemoryBytes':8*1024**3,'logBytes':64*1024**2,'fileBytes':1024**3},
            'baselineGate':'full numbering-preserving connectivity, points <=1e-11m, patches, native diagnostic counts and bad set IDs; unexplained mismatch stops AB',
            'variants':{'baseline':'mergePatchFaces=true,nFaceSplitInterval=5','B':'same checkpoint as baseline; nFaceSplitInterval=-1 only',
                        'A':'common background shared; independent mergePatchFaces=false castellation+snap; split=5'},
            'noPosthocRefineMesh':True,'flow':'not_run','scientificState':'unvalidated','solverReady':False,'mapEligible':False,'independentReview':'not_run',
            'files':{p.relative_to(BASE).as_posix():sha(p) for folder in ('frozen-case','stage-dictionaries') for p in (BASE/folder).rglob('*') if p.is_file()},
            'sourceFiles':{p.relative_to(ROOT).as_posix():sha(p) for p in [Path(__file__),ROOT/'tools/body_geometry/stage_compare.py',ROOT/'tools/body_geometry/stage_compare_run.py']}}
    write_json(BASE/'frozen-run.json',config)
    print(json.dumps({'base':str(BASE),'frozenSha256':sha(BASE/'frozen-run.json'),'files':len(config['files'])}))

if __name__=='__main__':main()
