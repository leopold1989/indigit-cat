import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const python = process.env.WORKBENCH_PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3');
const reference = fileURLToPath(new URL('./test_reference.py', import.meta.url));
const result = spawnSync(python, ['-B', reference], {stdio: 'inherit'});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
