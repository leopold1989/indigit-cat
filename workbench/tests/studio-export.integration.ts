import test from 'node:test';
import assert from 'node:assert/strict';
import childProcess, {spawnSync, type ChildProcess, type SpawnOptions} from 'node:child_process';
import {once} from 'node:events';
import {statSync} from 'node:fs';
import {mkdtemp, rm} from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {createStudioService, exporterCandidates, validateStudioPose} from '../studio-service.mjs';
import {readNativeDisplay} from '../src/display-loader.ts';
import {assembleStudio, disposeAssembly, packetInventory} from '../src/studio-assemble.ts';
import {hoodMatrix, matricesMatch} from '../src/studio-motion.ts';

const candidates = exporterCandidates();
const exporter = path.resolve(candidates.find((candidate: string) => statSync(candidate, {throwIfNoEntry: false})?.isFile()) ?? candidates[0]!);
const body = {object: 'body', mode: 0, phaseDeg: 30, hoodDeg: 0, electric: false, effects: false};

async function withService<T>(run: (service: Awaited<ReturnType<typeof createStudioService>>) => Promise<T>): Promise<T> {
  const cacheDir = await mkdtemp(path.join(tmpdir(), 'studio-it-'));
  const service = await createStudioService({executable: exporter, cacheDir});
  try { return await run(service); }
  finally { await service.dispose(); await rm(cacheDir, {recursive: true, force: true}); }
}

test('pose gate rejects producer-invalid combinations before export', async () => {
  assert.equal(validateStudioPose(body).hoodDeg, 0);
  await assert.rejects(async () => validateStudioPose({...body, mode: 2}), /独立 I4/);
  await assert.rejects(async () => validateStudioPose({...body, object: 'engine', hoodDeg: 32}), /机盖/);
  await assert.rejects(async () => validateStudioPose({...body, hoodDeg: 66}), /0–65/);
  await assert.rejects(async () => validateStudioPose({...body, effects: true}), /effects=false/);
  await assert.rejects(async () => validateStudioPose({...body, phaseDeg: Number.NaN}), /有限/);
});

test('native exporter rejects hood 66 and body cutaway with an explicit diagnostic', () => {
  const rejected = spawnSync(exporter, ['--output', path.join(tmpdir(), 'studio-should-not-exist'), '--surface', 'model-studio', '--object', 'body', '--mode', '2', '--phase-deg', '0', '--hood-deg', '66', '--electric', 'false', '--effects', 'false'], {encoding: 'utf8'});
  assert.equal(rejected.status, 2);
  assert.match(rejected.stderr, /display export rejected/);
});

test('model-studio packets expose the existing body, cabin, bay and I4 motions', async () => {
  await withService(async service => {
    const closed = await service.exportPose(body);
    const open = await service.exportPose({...body, hoodDeg: 32});
    const again = await service.exportPose(body);
    const engine = await service.exportPose({object: 'engine', mode: 2, phaseDeg: 90, hoodDeg: 0, electric: false, effects: true});
    const electric = await service.exportPose({...body, hoodDeg: 32, electric: true});
    assert.equal(again.cache, 'hit');
    assert.equal(again.trust.displayAssetHash, closed.trust.displayAssetHash);
    const read = async (entry: typeof closed) => readNativeDisplay(async name => new Uint8Array(name === 'display.json' ? entry.manifest : entry.binary), entry.trust);
    const closedPacket = await read(closed), openPacket = await read(open), enginePacket = await read(engine), electricPacket = await read(electric);
    for (const packet of [closedPacket, openPacket, enginePacket, electricPacket]) {
      assert.equal(packet.solverReady, false);
      assert.equal(packet.mapEligible, false);
      assert.equal(packet.scientificStatus, 'UNKNOWN');
      assert.equal(packet.engineeringBodyId, 'original-sculpted-fastback-engineering-v2');
      assert.equal(packet.surface, 'model-studio');
    }
    const closedParts = packetInventory(closedPacket).components;
    const openParts = packetInventory(openPacket).components;
    assert.ok((closedParts.hood?.visibleBatches ?? 0) > 0);
    assert.ok((closedParts.interior?.visibleBatches ?? 0) > 0);
    assert.ok((closedParts.glass?.visibleBatches ?? 0) > 0);
    assert.ok((closedParts.wheel?.visibleBatches ?? 0) > 0);
    assert.equal(closedParts['engine-bay']?.visibleBatches, 0);
    assert.equal(closedParts['engine-moving']?.visibleBatches, 0);
    assert.ok((openParts['engine-bay']?.visibleBatches ?? 0) > 0);
    assert.ok((openParts['engine-moving']?.visibleBatches ?? 0) > 0);
    assert.ok((openParts['hood-supports']?.visibleBatches ?? 0) > 0);
    assert.ok((openParts['hood-inner']?.visibleBatches ?? 0) > 0);
    assert.equal(closedParts.door, undefined);
    const suspension = openPacket.groups.find(group => group.id === 'suspension');
    assert.equal(suspension?.status, 'unavailable');
    assert.deepEqual(Object.keys(packetInventory(enginePacket).components).sort(), ['engine-moving', 'engine-static']);
    assert.equal(enginePacket.mode, 2);
    assert.ok(packetInventory(electricPacket).components['electric-bay']);
    assert.equal(packetInventory(electricPacket).components['engine-bay'], undefined);
    const closedDraw = assembleStudio(closedPacket);
    const closedHood = closedDraw.parts.find(part => part.component === 'hood');
    disposeAssembly(closedDraw);
    const openDraw = assembleStudio(openPacket);
    const openHood = openDraw.parts.find(part => part.component === 'hood');
    assert.ok(closedHood && openHood);
    assert.ok(closedHood.vertexCount > 100 && openHood.vertexCount > 100);
    assert.ok(matricesMatch(openHood.matrix, hoodMatrix(32)));
    assert.ok(openDraw.parts.some(part => part.component === 'engine-moving' && part.visible && part.vertexCount > 0));
    disposeAssembly(openDraw);
    const hidden = assembleStudio(closedPacket);
    const hiddenMoving = hidden.parts.find(part => part.component === 'engine-moving');
    assert.equal(hiddenMoving?.visible, false);
    assert.ok((hiddenMoving?.vertexCount ?? 0) > 0);
    disposeAssembly(hidden);
    const supports = await service.exportPart({pose: {...body, hoodDeg: 32}, component: 'hood-supports'});
    const moving = await service.exportPart({pose: {object: 'engine', mode: 2, phaseDeg: 90, hoodDeg: 0, electric: false, effects: true}, component: 'engine-moving'});
    assert.ok(supports.elapsedMs < 200, 'hood supports export regressed: ' + supports.elapsedMs);
    assert.ok(moving.elapsedMs < 200, 'engine-moving export regressed: ' + moving.elapsedMs);
    assert.ok(supports.binary.length < 100000, 'supports packet grew: ' + supports.binary.length);
    assert.ok(moving.binary.length < 8000000, 'moving packet grew past a component export: ' + moving.binary.length);
  });
});

type WindowsProcess = {
  ProcessId: number;
  ParentProcessId: number;
  ExecutablePath: string | null;
  CommandLine: string | null;
};

function windowsProcessSnapshot(cancelledPid: number, witnessPid: number): WindowsProcess[] {
  const snapshot = spawnSync('powershell.exe', ['-NoLogo', '-NoProfile', '-NonInteractive', '-Command', [
    "$ErrorActionPreference = 'Stop'",
    '[Console]::OutputEncoding = [Text.UTF8Encoding]::new()',
    '$rows = @(Get-CimInstance Win32_Process | Where-Object {',
    '  $_.ProcessId -eq [int]$env:STUDIO_CANCEL_PID -or $_.ProcessId -eq [int]$env:STUDIO_WITNESS_PID -or $_.Name -eq $env:STUDIO_EXPORT_NAME',
    '} | Select-Object ProcessId, ParentProcessId, ExecutablePath, CommandLine)',
    'ConvertTo-Json -InputObject $rows -Compress',
  ].join('\n')], {
    encoding: 'utf8', windowsHide: true, timeout: 15000, env: {...process.env,
      STUDIO_CANCEL_PID: String(cancelledPid), STUDIO_WITNESS_PID: String(witnessPid), STUDIO_EXPORT_NAME: path.basename(exporter)},
  });
  assert.ifError(snapshot.error);
  assert.equal(snapshot.status, 0, snapshot.stderr);
  const rows: WindowsProcess[] = JSON.parse(snapshot.stdout);
  assert.ok(Array.isArray(rows));
  return rows;
}

function sameWindowsPath(actual: string | null | undefined, expected: string): boolean {
  return !!actual && path.win32.normalize(actual).toLowerCase() === path.win32.normalize(expected).toLowerCase();
}

function isWindowsExport(row: WindowsProcess, output: string): boolean {
  if (!sameWindowsPath(row.ExecutablePath, exporter)) return false;
  const args = row.CommandLine?.match(/"[^"]*"|[^ \t]+/g)?.map(arg => arg.replace(/^"|"$/g, '')) ?? [];
  const flag = args.indexOf('--output');
  return flag >= 0 && sameWindowsPath(args[flag + 1], output);
}

test('cancel does not leave the exporter running, and a later pose still loads', async t => {
  await withService(service => withService(async other => {
    const controller = new AbortController();
    const children = new Map<string, ChildProcess>();
    const originalSpawn = childProcess.spawn;
    const liveAtAbort: number[] = [];
    let startError: unknown;
    const spawn = t.mock.method(childProcess, 'spawn', (file: string, args: readonly string[], options: SpawnOptions) => {
      const child = originalSpawn(file, args, options);
      const angle = args[args.indexOf('--hood-deg') + 1];
      if (file === exporter && (angle === '65' || angle === '15')) {
        child.once('spawn', () => {
          children.set(angle, child);
          if (children.size !== 2) return;
          try {
            for (const running of children.values()) {
              assert.ok(running.pid);
              process.kill(running.pid, 0);
              liveAtAbort.push(running.pid);
            }
          } catch (error) { startError = error; }
          finally { controller.abort(); }
        });
        child.once('error', () => controller.abort());
      }
      return child;
    });
    syncBuiltinESMExports();
    try {
      const cancelled = assert.rejects(service.exportPose({...body, hoodDeg: 65}, controller.signal),
        {code: 'cancelled', message: /取消/});
      const [, otherResult] = await Promise.all([cancelled, other.exportPose({...body, hoodDeg: 15})]);
      assert.equal(startError, undefined);
      assert.equal(liveAtAbort.length, 2);
      const child = children.get('65')!;
      const unrelated = children.get('15')!;
      assert.notEqual(child.pid, unrelated.pid);
      assert.equal(child.spawnfile, exporter);
      assert.deepEqual(child.spawnargs.slice(3), [
        '--surface', 'model-studio', '--object', 'body', '--mode', '0', '--phase-deg', '30', '--hood-deg', '65',
        '--electric', 'false', '--awd', 'false', '--neutral-track', 'true', '--structure', 'false',
        '--effects', 'false', '--appearance', 'A', '--presentation', 'native',
      ]);
      assert.equal(child.spawnargs[1], '--output');
      const output = child.spawnargs[2]!;
      assert.equal(path.dirname(path.dirname(output)), path.resolve(tmpdir()));
      assert.equal(path.basename(output), 'out');
      assert.equal(child.signalCode, 'SIGKILL');
      assert.equal(unrelated.exitCode, 0);
      assert.equal(otherResult.hoodDegrees, 15);
      assert.equal(statSync(path.dirname(output), {throwIfNoEntry: false}), undefined);

      // The witness carries the same path and output arguments but is a different executable.
      const witness = originalSpawn(process.execPath, ['-e', 'setInterval(() => {}, 1000)', '--', exporter, '--output', output],
        {stdio: 'ignore', windowsHide: true});
      const closed = once(witness, 'close');
      try {
        await once(witness, 'spawn');
        if (process.platform === 'win32') {
          const inventory = windowsProcessSnapshot(child.pid!, witness.pid!);
          const found = inventory.find(row => row.ProcessId === witness.pid);
          assert.ok(found && sameWindowsPath(found.ExecutablePath, process.execPath));
          assert.equal(found.ParentProcessId, process.pid);
          assert.ok(found.CommandLine?.includes(exporter) && found.CommandLine.includes(output));
          assert.equal(isWindowsExport(found, output), false);
          assert.ok(!inventory.some(row => isWindowsExport(row, output)), 'cancelled export still owns its output');
          assert.ok(!inventory.some(row => row.ProcessId === child.pid && sameWindowsPath(row.ExecutablePath, exporter)),
            'cancelled exporter PID is still running');
          t.diagnostic(JSON.stringify({observer: 'Win32_Process', witnessPid: found.ProcessId,
            witnessExecutable: found.ExecutablePath, witnessHasExportArguments: true, ownedExporterCount: 0}));
        } else {
          // A build shell or a concurrent export can mention this binary. Check
          // the cancelled PID and the owner of this specific output instead.
          assert.throws(() => process.kill(child.pid!, 0), {code: 'ESRCH'});
          const live = spawnSync('ps', ['-A', '-ww', '-o', 'pid=,args='], {encoding: 'utf8'});
          assert.ifError(live.error);
          assert.equal(live.status, 0, live.stderr);
          const commands = live.stdout.trim().split(/\n/).map(line => line.trim());
          const signature = exporter + ' --output ' + output;
          assert.ok(commands.some(line => line.startsWith(witness.pid + ' ') && line.includes(signature)),
            'process list did not show the unrelated witness with matching arguments');
          assert.ok(!commands.some(line => line.replace(/^\d+\s+/, '').startsWith(signature + ' ')),
            'cancelled export still owns its output');
        }
      } finally {
        witness.kill();
        await closed;
      }
      const loaded = await service.exportPose({...body, hoodDeg: 5});
      assert.equal(loaded.solverReady, false);
      assert.equal(loaded.pose.hoodDeg, 5);
      const packet = await readNativeDisplay(async name => new Uint8Array(name === 'display.json' ? loaded.manifest : loaded.binary), loaded.trust);
      assert.equal(packet.hoodDegrees, 5);
      t.diagnostic(JSON.stringify({aliveAtAbort: liveAtAbort, cancelledPid: child.pid, cancelledSignal: child.signalCode,
        executable: child.spawnfile, argv: child.spawnargs.slice(1), otherPid: unrelated.pid, otherExit: unrelated.exitCode,
        outputRemoved: true, restartedHoodDegrees: packet.hoodDegrees}));
    } finally {
      spawn.mock.restore();
      syncBuiltinESMExports();
    }
  }));
});

test('studio HTTP entry serves the page and an admitted engine packet', async () => {
  process.env.PORT = '0';
  const {startStudioServer} = await import('../studio-server.mjs');
  const started = await startStudioServer();
  try {
    const page = await fetch(started.url + '/studio');
    assert.equal(page.status, 200);
    assert.match(await page.text(), /科学验收 EXCLUDED/);
    const status = await fetch(started.url + '/api/studio/status');
    const health = await status.json() as {exporter: string; scientificValidation: string; solverReady: boolean};
    assert.equal(health.exporter, 'ready');
    assert.equal(health.scientificValidation, 'excluded');
    assert.equal(health.solverReady, false);
    const display = await fetch(started.url + '/api/studio/display', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({object: 'engine', mode: 1, phaseDeg: 180, hoodDeg: 0, electric: false, effects: false})});
    assert.equal(display.status, 200);
    const admission = await display.json() as {solverReady: boolean; baseUrl: string; trust: {displayAssetHash: string}; mode: number};
    assert.equal(admission.solverReady, false);
    assert.equal(admission.mode, 1);
    const binary = await fetch(started.url + admission.baseUrl + 'display.bin');
    assert.equal(binary.status, 200);
    assert.ok((await binary.arrayBuffer()).byteLength > 1000);
    const missing = await fetch(started.url + '/api/studio/packets/' + 'ab'.repeat(32) + '/display.json');
    assert.equal(missing.status, 404);
  } finally {
    await new Promise(resolve => started.server.close(resolve));
    await started.studio.dispose();
  }
});
