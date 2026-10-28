"""One bounded native subset/refine attempt, on copied real cells only."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
import time

from .real_split_support import load_mesh,subset_mapping,write_set
from .mesh_audit import labels


POLY=('points','faces','owner','neighbour','boundary','cellZones','faceZones','pointZones')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')


def bare_copy(source,dest,system):
    (dest/'constant/polyMesh').mkdir(parents=True)
    shutil.copytree(system,dest/'system')
    for n in POLY:
        if (source/'constant/polyMesh'/n).exists():shutil.copyfile(source/'constant/polyMesh'/n,dest/'constant/polyMesh'/n)


def main(base,source):
    config=json.loads((base/'frozen-configuration.json').read_text())
    for n,expected in config['files'].items():
        if sha(base/n)!=expected:raise ValueError('input changed '+n)
    for n,expected in config['sourcePolyFiles'].items():
        if sha(source/'constant/polyMesh'/n)!=expected:raise ValueError('source mesh changed '+n)
    out=base/'native-run';out.mkdir(exist_ok=False)
    selection=json.loads((base/'inputs/selection.json').read_text())
    work=Path(tempfile.mkdtemp(prefix='vehicle-real-cell-local-'))
    full=work/'subset-work';before=work/'before';after=work/'after'
    start=time.monotonic();records=[]
    environment={'kernel':os.uname().release,'OpenFOAM':os.environ.get('WM_PROJECT_VERSION'),'FOAM_APPBIN':os.environ.get('FOAM_APPBIN'),'Python':sys.version,'budget':config['budgets'],'scratch':str(work)}
    write(out/'environment.json',environment)
    def limits():
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
        resource.setrlimit(resource.RLIMIT_CPU,(90,90))
        resource.setrlimit(resource.RLIMIT_FSIZE,(256*1024**2,256*1024**2))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    def execute(stage,app,case,args):
        remaining=300-(time.monotonic()-start)
        if remaining<=0:raise RuntimeError('total300s wall budget')
        command=['/usr/bin/time','-v','-o',str(out/(stage+'-resources.txt')),'timeout','--signal=TERM','--kill-after=3s',str(min(90,remaining))+'s',str(Path(os.environ['FOAM_APPBIN'])/app),'-case',str(case),*args]
        now=time.monotonic()
        with (out/(stage+'.log')).open('wb') as log:
            p=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,preexec_fn=limits,start_new_session=True)
        record={'stage':stage,'argv':command,'exitCode':p.returncode,'wall_s':time.monotonic()-now}
        records.append(record);write(out/(stage+'-exit.json'),record)
        print(json.dumps(record),flush=True)
        if sum(p.stat().st_size for p in out.glob('*.log'))>16*1024**2:raise RuntimeError('16MiB log budget')
        if p.returncode!=0:raise RuntimeError(stage+' native exit '+str(p.returncode))
    result={'execution':'failed','reason':None,'actual192Fixed':False,'sourceMeshModified':False,'wholeVehicleRemesh':'not_run','bodySwitches':'not_run','flow':'not_run','solverReady':False,'mapEligible':False}
    try:
        memory=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
        if memory<6*1024**3 or min(shutil.disk_usage('/tmp').free,shutil.disk_usage(base).free)<1024**3:raise RuntimeError('requires6GiB availableRAM/1GiBdisk')
        bare_copy(source,full,base/'inputs/system')
        write_set(full,'localDomain',selection['sourceLocalDomainCells'])
        write_set(full,'refineTargets',selection['sourceCoreCells'])
        execute('subsetMesh','subsetMesh',full,['-overwrite','localDomain'])
        mapping=subset_mapping(full,base)
        bare_copy(full,before,base/'inputs/system')
        write_set(before,'refineTargets',mapping['coreLocalCells'])
        execute('before-checkMesh','checkMesh',before,['-allGeometry','-allTopology','-meshQuality','-writeFields','(cellVolume cellDeterminant)'])
        text=(out/'before-checkMesh.log').read_text()
        if not all(s in text for s in ('Cell volumes OK.','Face vertices OK.','Boundary definition OK.')):raise RuntimeError('local extraction invalid baseline volume/topology')
        bare_copy(before,after,base/'inputs/system')
        write_set(after,'refineTargets',mapping['coreLocalCells'])
        execute('refineMesh','refineMesh',after,['-overwrite'])
        owner=labels(after/'constant/polyMesh/owner');neigh=labels(after/'constant/polyMesh/neighbour')
        count=max(owner+neigh)+1
        if count>10000:raise RuntimeError('refined local cell count exceeds10000')
        candidates=[]
        for p in after.rglob('cellMap'):
            values=labels(p)
            if len(values)==count and all(0<=c<len(mapping['localToSourceGlobalCell']) for c in values):candidates.append((p,values))
        if not candidates:raise RuntimeError('native ancestry map missing/invalid')
        if any(v!=candidates[0][1] for _,v in candidates):raise RuntimeError('ambiguous native ancestry maps')
        parents=candidates[0][1]
        children=Counter(parents)
        write(out/'ancestry.json',{'nativeMapPaths':[str(p.relative_to(after)) for p,_ in candidates],
             'newLocalToParentLocal':parents,'parentLocalToSourceGlobal':mapping['localToSourceGlobalCell'],
             'newLocalToSourceGlobal':[mapping['localToSourceGlobalCell'][c] for c in parents],
             'sourceCoreDescendantCounts':{str(mapping['localToSourceGlobalCell'][c]):children[c] for c in mapping['coreLocalCells']},
             'beforeCells':len(mapping['localToSourceGlobalCell']),'afterCells':count})
        execute('after-checkMesh','checkMesh',after,['-allGeometry','-allTopology','-meshQuality','-writeFields','(cellVolume cellDeterminant)'])
        result.update(execution='native_local_attempt_completed_pending_invariant_audit',reason=None)
    except (RuntimeError,ValueError,AssertionError) as error:
        result['reason']=str(error)
        print('STOP '+str(error),flush=True)
    finally:
        for name,path in [('subset-case',full),('before-case',before),('after-case',after)]:
            if path.exists():shutil.copytree(path,out/name)
        for n,expected in config['sourcePolyFiles'].items():
            if sha(source/'constant/polyMesh'/n)!=expected:result['sourceMeshModified']=True
        result.update(stages=records,wall_s=time.monotonic()-start,recording='sealed_after_copy')
        write(out/'result.json',result)
        write(out/'inventory.json',{str(p.relative_to(out)):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in out.rglob('*') if p.is_file() and p.name!='inventory.json'})
    print(json.dumps(result),flush=True)
    return 0 if result['execution']=='native_local_attempt_completed_pending_invariant_audit' else 6


if __name__=='__main__':sys.exit(main(Path(sys.argv[1]),Path(sys.argv[2])))
