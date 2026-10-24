import { spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const project = process.cwd();
const owned = mkdtempSync('C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-replay-diagnostic-');
const source = resolve('.omo/evidence/prototype-product-ten-rounds-20261023/r9/root-cli-attempt-1/legacy-sealed-bundle');
const study = join(owned, 'study');
cpSync(source, study, { recursive: true, errorOnExist: true, force: false });
const solver = 'C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/build/ten-rounds-baseline/vehicle_cli.exe';
const sdk = 'C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools';
const program = String.raw`
from dataclasses import asdict
import json
from pathlib import Path
import sys
from tools.design_study import replay
original = replay.run_process
def observed(*args, **kwargs):
    result = original(*args, **kwargs)
    value = asdict(result)
    value['environment'] = [[key, val] for key, val in value['environment'] if key in ('TEMP', 'TMP', 'TMPDIR')]
    print(json.dumps({'process': value}), flush=True)
    return result
replay.run_process = observed
result = replay.replay_study(Path(sys.argv[1]), Path(sys.argv[2]))
print(json.dumps({'state': result.state, 'consumed': result.invocations_consumed}), flush=True)
`;
const env = { ...process.env, PYTHONPATH:project, PYTHONDONTWRITEBYTECODE:'1', PYTHONIOENCODING:'utf-8', TMP:owned, TEMP:owned, TMPDIR:owned, PATH:sdk+'/qt/Tools/mingw1310_64/bin;'+sdk+'/qt/6.8.3/mingw_64/bin;'+process.env.PATH };
const argv = ['-c', program, study, solver];
const result = spawnSync('C:/Python312/python.exe', argv, { cwd:project, env, windowsHide:true, encoding:'utf8', timeout:120000 });
const receipt = { source, owned, study, argv, exitCode:result.status, error:result.error?.message, stdout:result.stdout, stderr:result.stderr, sourceStaticManifest:JSON.parse(readFileSync(join(source,'bundle.json'),'utf8')), cleanup:'owned diagnostic copy retained; direct synchronous child finished; original evidence untouched' };
writeFileSync(join(owned,'diagnostic.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({ owned,exitCode:result.status,stdout:result.stdout,stderr:result.stderr }));
