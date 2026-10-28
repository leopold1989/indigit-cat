"""POSIX serial mesh-only stage experiment; one attempt, shared frozen checkpoints."""
import datetime
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from .stage_compare import digest,gate,local_evidence,summary
from .stage_checkpoint import materialize


def write(path,value):path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def inventory(folder):return {str(p.relative_to(folder)):{'bytes':p.stat().st_size,'sha256':digest(p)} for p in sorted(folder.rglob('*')) if p.is_file()}


def main(base):
    frozen=json.loads((base/'frozen-run.json').read_text());budget=frozen['budget']
    root=Path(__file__).resolve().parents[2]
    for rel,expected in frozen['files'].items():
        if digest(base/rel)!=expected:raise ValueError('frozen input mismatch '+rel)
    for rel,expected in frozen['sourceFiles'].items():
        if digest(root/rel)!=expected:raise ValueError('frozen runner mismatch '+rel)
    out=base/'native-run';out.mkdir(exist_ok=False)
    appbin=Path(os.environ['FOAM_APPBIN']);start=time.monotonic();mesh_wall=budget['meshWallAlreadySpent_s'];check_wall=0.
    available=int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')))*1024
    before={'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'memoryAvailable_bytes':available,'scratchFree_bytes':shutil.disk_usage('/tmp').free,
            'archiveFree_bytes':shutil.disk_usage(base).free,'kernel':os.uname().release,'python':sys.version,'version':os.environ.get('WM_PROJECT_VERSION'),
            'appbin':str(appbin),'tools':{name:digest(appbin/name) for name in ('surfaceFeatureExtract','blockMesh','snappyHexMesh','checkMesh')},'budget':budget}
    write(out/'resources-before.json',before)
    state={'execution':'running','reason':None,'stages':[],'baselineGate':'not_run','A':'not_run','B':'not_run','flow':'not_run','solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'}
    write(out/'result.json',state)
    if available<budget['minimumAvailableMemoryBytes'] or min(before['scratchFree_bytes'],before['archiveFree_bytes'])<budget['minimumFreeBytes']:
        state.update(execution='blocked_resources',reason='predeclared memory/free disk minimum not available');write(out/'result.json',state);return 3
    work=Path(tempfile.mkdtemp(prefix='vehicle-stage-compare-'));write(out/'ownership.json',{'runnerPID':os.getpid(),'scratch':str(work),'frozenSha256':digest(base/'frozen-run.json')})
    old=base.parent/'fastback-fixed-ground-mesh-2'
    names=('points','faces','owner','neighbour','boundary')
    source_before={n:digest(old/'native-run/case/constant/polyMesh'/n) for n in names}
    write(out/'source-mesh-before.json',source_before)
    def persist():
        state.update(meshWall_s=mesh_wall,checkWall_s=check_wall,elapsedBeforeArchive_s=time.monotonic()-start);write(out/'result.json',state)
    def limits():
        resource.setrlimit(resource.RLIMIT_AS,(budget['virtualMemory_bytes'],)*2)
        resource.setrlimit(resource.RLIMIT_CPU,(1800,1800));resource.setrlimit(resource.RLIMIT_FSIZE,(budget['fileBytes'],)*2);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    def run(name,app,case,options,cap,mesh=True):
        nonlocal mesh_wall,check_wall
        log=out/(name+'.log');cmd=['/usr/bin/time','-v','-o',str(out/(name+'-resources.txt')),str(appbin/app),'-case',str(case),*options]
        if mesh and mesh_wall>=budget['meshWall_s']:raise RuntimeError('cumulative pure mesh budget exhausted')
        start_stage=time.monotonic();highest=0;offset=0;remainder='';reason=None;last_storage=0;storage=0
        print(json.dumps({'event':'start','stage':name,'meshWallAlready_s':mesh_wall,'cap_s':cap}),flush=True)
        with log.open('wb') as handle:
            child=subprocess.Popen(cmd,stdout=handle,stderr=subprocess.STDOUT,start_new_session=True,preexec_fn=limits)
            write(out/(name+'-ownership.json'),{'ownedProcessGroup':child.pid,'argv':cmd})
            while child.poll() is None:
                time.sleep(.25)
                with log.open('r',errors='replace') as incoming:
                    incoming.seek(offset);new=incoming.read();offset=incoming.tell()
                lines=(remainder+new).split('\n');remainder=lines.pop()
                for line in lines:
                    values=re.findall(r'\bcells:\s*(\d+)',line)+re.findall(r'Refined from \d+ to (\d+) cells',line)
                    highest=max([highest,*map(int,values)])
                elapsed=time.monotonic()-start_stage
                if elapsed-last_storage>=2:
                    storage=sum(p.stat().st_size for p in case.rglob('*') if p.is_file());last_storage=elapsed
                if elapsed>cap:reason='single stage wall limit exceeded'
                elif mesh and mesh_wall+elapsed>budget['meshWall_s']:reason='cumulative pure mesh 1800s limit exceeded'
                elif highest>budget['observedCells']:reason='observed mesh cell count exceeded limit'
                elif log.stat().st_size>budget['logBytes']:reason='stage log byte limit exceeded'
                elif storage>budget['caseBytes']:reason='stage case intermediate storage exceeded8GiB'
                if reason:
                    os.killpg(child.pid,signal.SIGTERM)
                    try:child.wait(timeout=3)
                    except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                    break
            code=child.wait()
        elapsed=time.monotonic()-start_stage
        if mesh:mesh_wall+=elapsed
        else:check_wall+=elapsed
        row={'stage':name,'tool':app,'argv':cmd,'exitCode':code,'wall_s':elapsed,'pureMesh':mesh,'stopReason':reason,'highestObservedCells':highest,'lastObservedCaseBytes':storage}
        state['stages'].append(row);write(out/(name+'-exit.json'),row);persist();print(json.dumps({'event':'end',**row}),flush=True)
        if code!=0 or reason:raise RuntimeError(name+': '+(reason or 'nonzero exit '+str(code)))
    def check(name,case):
        # Debug numeric times are retained, but this check addresses only the final constant mesh.
        quality=work/('quality-'+case.name)
        (quality/'constant').mkdir(parents=True)
        shutil.copytree(case/'constant/polyMesh',quality/'constant/polyMesh')
        shutil.copytree(case/'system',quality/'system')
        before={n:digest(case/'constant/polyMesh'/n) for n in names}
        run(name,'checkMesh',quality,['-allGeometry','-allTopology','-meshQuality','-writeFields','(cellVolume cellDeterminant)'],budget['eachCheck_s'],False)
        if before!={n:digest(quality/'constant/polyMesh'/n) for n in names}:raise RuntimeError('quality copy mesh changed')
        write(out/(name+'-quality-copy.json'),{'rawCase':case.name,'qualityCase':quality.name,'finalConstantMeshByteIdentical':True,'files':before,'numericIntermediateTimesExcludedFromThisFinalCheck':True})
        report=summary(out/(name+'.log'));write(out/(name+'-summary.json'),report)
        write(out/(name+'-local-evidence.json'),local_evidence(quality))
        print(json.dumps({'event':'native_quality','stage':name,**report}),flush=True)
    def branch(source,name,dictname):
        case=work/name;shutil.copytree(source,case)
        # Prove full checkpoint identity before the one declared dictionary replacement.
        source_inv=inventory(source);copy_inv=inventory(case)
        if source_inv!=copy_inv:raise RuntimeError('branch copy differs from checkpoint '+name)
        write(out/(name+'-inherited-inventory.json'),{'from':source.name,'files':source_inv,'allBytesIdenticalBeforeDictionaryReplacement':True})
        shutil.copyfile(base/'stage-dictionaries'/dictname,case/'system/snappyHexMeshDict');return case
    try:
        common=work/'common';shutil.copytree(base/'common-checkpoint',common)
        if inventory(common)!=inventory(base/'common-checkpoint'):raise RuntimeError('reused common checkpoint differs')
        write(out/'common-checkpoint-inventory.json',inventory(common))
        state['commonBackgroundReusedWithoutRerunningTools']=True
        on=work/'castellate-on';shutil.copytree(base/'castellate-on-checkpoint',on)
        state['completedCastellationReusedWithoutRerunningTool']=True
        check('castellate-on-check',on);write(out/'checkpoint-on-inventory.json',inventory(on))
        baseline=branch(on,'baseline','snap-baselineDict')
        run('baseline-snap','snappyHexMesh',baseline,['-overwrite'],budget['eachSnap_s'])
        normalized=work/'baseline-restart';write(out/'baseline-restart-receipt.json',materialize(baseline,out/'baseline-snap.log',normalized))
        check('baseline-check',normalized)
        comparison=gate(old/'native-run/case',work/'quality-baseline-restart',old/'native-run/checkMesh.log',out/'baseline-check.log')
        write(out/'baseline-reproduction.json',comparison);state['baselineGate']=comparison['status'];persist()
        print(json.dumps({'event':'baseline_gate',**comparison}),flush=True)
        if not comparison['passed']:raise RuntimeError('staged baseline did not reproduce frozen mesh2; A/B not run')
        b=branch(on,'B','snap-B-no-feature-splitDict')
        run('B-snap','snappyHexMesh',b,['-overwrite'],budget['eachSnap_s'])
        normalized=work/'B-restart';write(out/'B-restart-receipt.json',materialize(b,out/'B-snap.log',normalized))
        check('B-check',normalized);state['B']='executed';persist()
        off=branch(common,'castellate-off','castellate-offDict')
        run('castellate-off','snappyHexMesh',off,['-overwrite'],budget['eachCastellate_s'])
        normalized=work/'castellate-off-restart';write(out/'castellate-off-restart-receipt.json',materialize(off,out/'castellate-off.log',normalized))
        off=normalized;check('castellate-off-check',off)
        write(out/'checkpoint-off-inventory.json',inventory(off))
        a=branch(off,'A','snap-A-full-no-mergeDict')
        run('A-snap','snappyHexMesh',a,['-overwrite'],budget['eachSnap_s'])
        normalized=work/'A-restart';write(out/'A-restart-receipt.json',materialize(a,out/'A-snap.log',normalized))
        check('A-check',normalized);state['A']='executed';persist()
        state.update(execution='completed_controlled_comparison',reason=None)
    except Exception as exc:
        state.update(execution='stopped_with_evidence',reason=str(exc))
        print(json.dumps({'event':'stop','reason':str(exc)}),flush=True)
    finally:
        source_after={n:digest(old/'native-run/case/constant/polyMesh'/n) for n in names}
        write(out/'source-mesh-after.json',source_after);state['sourceMeshUnchanged']=source_before==source_after
        persist();archive_start=time.monotonic();dest=out/'cases';dest.mkdir()
        for case in sorted(work.iterdir()):
            if case.is_dir():
                print(json.dumps({'event':'archive_case','case':case.name}),flush=True)
                shutil.copytree(case,dest/case.name)
        write(out/'cases-inventory.json',inventory(dest))
        state.update(recording='sealed_after_copy',archiveWall_s=time.monotonic()-archive_start,totalWall_s=time.monotonic()-start)
        persist();print(json.dumps({'event':'final',**state}),flush=True)
    return 0 if state['execution']=='completed_controlled_comparison' else 6


if __name__=='__main__':sys.exit(main(Path(sys.argv[1])))
