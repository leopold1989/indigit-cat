"""POSIX-only bounded runner for mesh-2 explicitly frozen diagnostic mesh, no flow solver."""
import datetime
import hashlib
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


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')


def main(base):
    frozen=json.loads((base/'frozen-run.json').read_text())
    for name,expected in frozen['files'].items():
        if digest(base/name)!=expected:
            raise ValueError('frozen input hash mismatch '+name)
    out=base/'native-run'
    out.mkdir(exist_ok=False)  # No retry/resume or second attempt.
    available=int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')))*1024
    disk=shutil.disk_usage('/tmp').free
    resources={'startUTC':datetime.datetime.now(datetime.UTC).isoformat(),'MemAvailable_bytes':available,
               'tmpFree_bytes':disk,'archiveFree_bytes':shutil.disk_usage(base).free,
               'OpenFOAMVersion':os.environ.get('WM_PROJECT_VERSION'),'FOAM_APPBIN':os.environ.get('FOAM_APPBIN'),
               'runnerPython':sys.version,'kernel':os.uname().release,'budget':frozen['budget']}
    write(out/'resources-before.json',resources)
    result={'execution':'running','reason':None,'stages':[],'flowExecution':'not_run',
            'solverReady':False,'mapEligible':False,'scientificState':'unvalidated','lastValidState':'frozen_inputs_only'}
    if available<8*1024**3 or min(disk,resources['archiveFree_bytes'])<5*1024**3:
        result['reason']='insufficient predeclared memory/disk resources'
        write(out/'result.json',result)
        return 3
    work=Path(tempfile.mkdtemp(prefix='vehicle-fastback-static-mesh-'))
    case=work/'case'
    shutil.copytree(base/'frozen-case',case)
    write(out/'ownership.json',{'runnerPID':os.getpid(),'scratch':str(work),'case':str(case),'frozenRunSha256':digest(base/'frozen-run.json')})
    started=time.monotonic()
    deadline=started+600
    def limits():
        resource.setrlimit(resource.RLIMIT_AS,(6*1024**3,6*1024**3))
        resource.setrlimit(resource.RLIMIT_CPU,(600,600))
        resource.setrlimit(resource.RLIMIT_FSIZE,(1024**3,1024**3))
    for stage,options in [('surfaceFeatureExtract',[]),('blockMesh',[]),('snappyHexMesh',['-overwrite']),('checkMesh',['-allGeometry','-allTopology','-meshQuality'])]:
        app=Path(os.environ['FOAM_APPBIN'])/stage
        logfile=out/(stage+'.log')
        command=['/usr/bin/time','-v','-o',str(out/(stage+'-resources.txt')),str(app),'-case',str(case),*options]
        offset=0
        text_remainder=''
        highest=0
        reason=None
        before=time.monotonic()
        with logfile.open('wb') as log:
            child=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,preexec_fn=limits)
            write(out/(stage+'-ownership.json'),{'ownedWrapperPID':child.pid,'ownedProcessGroup':child.pid,'argv':command})
            while child.poll() is None:
                time.sleep(.2)
                with logfile.open('r',errors='replace') as incoming:
                    incoming.seek(offset)
                    new=incoming.read()
                    offset=incoming.tell()
                complete=(text_remainder+new).split('\n')
                text_remainder=complete.pop()
                for line in complete:
                    values=re.findall(r'\bcells:\s*(\d+)',line)
                    values+=re.findall(r'Refined from \d+ to (\d+) cells',line)
                    highest=max([highest,*map(int,values)])
                if time.monotonic()>=deadline:
                    reason='600 second total wall budget exceeded'
                elif sum(p.stat().st_size for p in out.glob('*.log'))>64*1024**2:
                    reason='64 MiB combined log budget exceeded'
                elif highest>1500000:
                    reason='observed cell count exceeded 1500000 stop line'
                if reason:
                    os.killpg(child.pid,signal.SIGTERM)
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid,signal.SIGKILL)
                        child.wait()
                    break
            code=child.wait()
        record={'stage':stage,'argv':command,'wrapperExitCode':code,'stopReason':reason,
                'wall_s':time.monotonic()-before,'highestObservedCells':highest}
        result['stages'].append(record)
        write(out/(stage+'-exit.json'),record)
        print(json.dumps(record),flush=True)
        write(out/'result.json',result)
        if code!=0 or reason:
            result.update(execution='failed',reason=reason or f'{stage} nonzero exit {code}')
            break
        if stage=='blockMesh':
            shutil.copytree(case/'constant/polyMesh',out/'background-polyMesh')
            result['lastValidState']='background_mesh_generated_not_quality_certified'
        if stage=='snappyHexMesh':
            result['lastValidState']='snapped_mesh_written_pending_checkMesh'
        if stage=='checkMesh':
            report=logfile.read_text(errors='replace')
            if 'Mesh OK.' not in report or 'Failed ' in report or not re.search(r'Number of regions:\s*1\b',report):
                result.update(execution='failed',reason='checkMesh body did not establish Mesh OK and single fluid region')
            else:
                boundary=(case/'constant/polyMesh/boundary').read_text()
                names=['ground','body','wheel_FL','wheel_FR','wheel_RL','wheel_RR','upstream','downstream','sideLeft','sideRight','ceiling']
                missing=[name for name in names if not re.search(r'\b'+name+r'\s*\{[^}]*\bnFaces\s+[1-9]\d*\s*;',boundary)]
                if missing:
                    result.update(execution='failed',reason='missing required boundaries '+repr(missing))
                else:
                    result.update(execution='completed_diagnostic_mesh',reason=None,lastValidState='checkMesh_software_scope_passed')
    # Archive the complete final/failed case in this same WSL invocation.
    shutil.copytree(case,out/'case')
    result['wall_s']=time.monotonic()-started
    result['recording']='sealed_after_copy'
    result['inputFrozenRunSha256']=digest(base/'frozen-run.json')
    write(out/'result.json',result)
    write(out/'output-inventory.json',{'files':{str(p.relative_to(out)):{'bytes':p.stat().st_size,'sha256':digest(p)} for p in out.rglob('*') if p.is_file() and p.name!='output-inventory.json'}})
    print(json.dumps(result),flush=True)
    return 0 if result['execution']=='completed_diagnostic_mesh' else 6


if __name__=='__main__':
    sys.exit(main(Path(sys.argv[1])))
