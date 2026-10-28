"""POSIX runner for exactly two native analytic fixtures, no snappy/flow invocation."""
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


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,data):path.write_text(json.dumps(data,indent=2)+'\n')


def main(base):
    config=json.loads((base/'frozen-configuration.json').read_text())
    for name,expected in config['files'].items():
        if sha(base/name)!=expected:raise ValueError('frozen input changed '+name)
    out=base/'native-run'
    out.mkdir(exist_ok=False)
    memory=int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')))*1024
    write(out/'environment.json',{'OpenFOAM':os.environ.get('WM_PROJECT_VERSION'),'FOAM_APPBIN':os.environ.get('FOAM_APPBIN'),'kernel':os.uname().release,'Python':sys.version,'MemAvailable_bytes':memory,'tmpFree_bytes':shutil.disk_usage('/tmp').free,'budget':config['budget']})
    if memory<2*1024**3 or shutil.disk_usage('/tmp').free<64*1024**2:
        write(out/'result.json',{'execution':'blocked_resources','wholeVehicleMesh':'not_run','flow':'not_run'})
        return 3
    work=Path(tempfile.mkdtemp(prefix='vehicle-local-mechanism-'))
    started=time.monotonic()
    records=[]
    def limits():
        resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
        resource.setrlimit(resource.RLIMIT_CPU,(30,30))
        resource.setrlimit(resource.RLIMIT_FSIZE,(32*1024**2,32*1024**2))
    aborted=False
    for name in ('one-layer','two-layers'):
        case=work/name
        shutil.copytree(base/'frozen-cases'/name,case)
        target=out/name
        target.mkdir()
        try:
            for app,options in [('blockMesh',[]),('checkMesh',['-allGeometry','-allTopology','-meshQuality','-writeFields','(cellVolume cellDeterminant)'])]:
                remaining=120-(time.monotonic()-started)
                if remaining<=0:raise TimeoutError('total120s wall limit')
                argv=['/usr/bin/time','-v','-o',str(target/(app+'-resources.txt')),'timeout','--signal=TERM','--kill-after=3s',str(min(30,remaining))+'s',str(Path(os.environ['FOAM_APPBIN'])/app),'-case',str(case),*options]
                before=time.monotonic()
                with (target/(app+'.log')).open('wb') as log:
                    native=subprocess.run(argv,stdout=log,stderr=subprocess.STDOUT,preexec_fn=limits,start_new_session=True)
                record={'case':name,'tool':app,'argv':argv,'exitCode':native.returncode,'wall_s':time.monotonic()-before}
                records.append(record)
                write(target/(app+'-exit.json'),record)
                if native.returncode!=0:raise RuntimeError(f'{app} exited {native.returncode}')
                if sum(p.stat().st_size for p in out.rglob('*.log'))>4*1024**2:raise RuntimeError('4MiB log budget exceeded')
                poly=case/'constant/polyMesh'
                if app=='blockMesh':
                    shutil.copytree(poly,target/'after-blockMesh-polyMesh')
                    write(target/'mesh-before-check.json',{n:sha(poly/n) for n in ('points','faces','owner','neighbour','boundary')})
                else:
                    after={n:sha(poly/n) for n in ('points','faces','owner','neighbour','boundary')}
                    if after!=json.loads((target/'mesh-before-check.json').read_text()):raise RuntimeError('checkMesh changed mesh bytes')
                    write(target/'mesh-after-check.json',after)
        except (RuntimeError,TimeoutError) as error:
            write(target/'failure.json',{'reason':str(error)})
            aborted=True
        finally:
            shutil.copytree(case,target/'case')
        if aborted:break
    result={'execution':'native_stages_completed_pending_invariant_audit' if not aborted else 'failed',
            'wall_s':time.monotonic()-started,'stages':records,'bodySwitches':'not_run_pending_decision',
            'wholeVehicleMesh':'not_run','flow':'not_run','solverReady':False,'mapEligible':False,'independentReview':'not_run'}
    write(out/'result.json',result)
    write(out/'inventory.json',{str(p.relative_to(out)):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in out.rglob('*') if p.is_file() and p.name!='inventory.json'})
    print(json.dumps(result))
    return 6 if aborted else 0


if __name__=='__main__':sys.exit(main(Path(sys.argv[1])))
