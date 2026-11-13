import {readdirSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const tests = new URL('./', import.meta.url);
const files = readdirSync(tests).filter(name => /\.test\.(ts|mjs)$/.test(name)).sort();
// These suites keep their original strict QA entry points. A clean checkout
// has neither the bound artifacts nor authorization to start a live QA run.
const separateQa = new Map([
  ['config-panel.browser.test.mjs', 'Windows Task 14 native worker, owned browser loader and frozen inputs'],
  ['geometry-assets.browser.test.mjs', 'admitted native geometry publication and owned browser'],
  ['geometry-assets.test.mjs', 'Windows PowerShell process identity via rtk; full coverage also needs native geometry publication'],
  ['geometry-loader.browser.test.mjs', 'Task 16 native geometry, power receipt and owned browser'],
  ['native-display-assets.browser.test.mjs', 'pinned Qt display publication and owned browser'],
  ['native-display-assets.test.mjs', 'pinned Qt display publication and Windows PowerShell process identity via rtk'],
  ['native-display.browser.test.mjs', 'standalone Qt display component QA with a native publication and owned browser'],
  ['native-inspection.browser.test.mjs', 'standalone inspection QA with a bound native snapshot and owned browser'],
  ['native-observer-capture.browser.test.mjs', 'standalone H15 fixture requires its hash-bound supervisor and nonce'],
  ['native-scene-panel.browser.test.mjs', 'Task 16 pinned native display and geometry publications and owned browser'],
  ['native-session.browser.test.mjs', 'central Windows native worker context and an explicit owned QA case'],
  ['native-ui-integration.browser.test.mjs', 'central native UI QA; shipping Task 15 requires a bound one-shot grant and lease'],
  ['qt-row-render.browser.test.mjs', 'Windows rtk and a registered Chromium binary'],
  ['scene-tools.browser.test.mjs', 'Task 16 central native context, pinned publications and owned browser'],
  ['service-proxy.test.mjs', 'Windows pywin32/MinGW fixture and a built native worker'],
]);

const selected = [];
for (const name of files) {
  const reason = separateQa.get(name);
  if (reason) console.log(`SKIP QA file ${name}: ${reason}`);
  else selected.push(fileURLToPath(new URL(name, tests)));
}
console.log(`Separate QA files: ${separateQa.size} (not included in Node assertion counts below)`);
const result = spawnSync(process.execPath, ['--test', ...selected], {stdio: 'inherit'});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
