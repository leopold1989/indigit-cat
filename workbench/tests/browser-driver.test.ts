import test from 'node:test';
import assert from 'node:assert/strict';
import {browserCleanupConfirmed, browserTransport, ownedBrowserInventory, parseDevToolsActivePort, selectOwnedBrowser} from './browser-driver.mjs';

const powershell = {path: 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe',
  bytes: 42, sha256: 'a'.repeat(64)};
const context = {task16: {browserTransport: 'loopback'}, tools: {powershell}};

test('pipe remains the default; loopback requires an explicit Windows Task16 binding', () => {
  assert.equal(browserTransport({}, {task: 16}, 'win32'), 'pipe');
  assert.throws(() => browserTransport({}, context, 'win32'));
  assert.throws(() => browserTransport({browserTransport: 'pipe'}, context, 'win32'));
  assert.throws(() => browserTransport({browserTransport: null}, {task: 16}, 'win32'));
  if (process.platform === 'win32') {
    assert.equal(browserTransport({browserTransport: 'loopback'}, context, 'win32'), 'loopback');
  }
  assert.throws(() => browserTransport({browserTransport: 'loopback'}, context, 'linux'));
  assert.throws(() => browserTransport({browserTransport: 'loopback'}, {tools: {powershell}}, 'win32'));
  assert.throws(() => browserTransport({browserTransport: 'loopback'}, {task16: context.task16, tools: {}}, 'win32'));
  assert.throws(() => browserTransport({browserTransport: 'loopback'},
    {...context, tools: {powershell: {path: powershell.path}}}, 'win32'));
  assert.throws(() => browserTransport({browserTransport: 'loopback'},
    {...context, tools: {powershell: {...powershell, sha256: 'bad'}}}, 'win32'));
  assert.throws(() => browserTransport({browserTransport: 'public'}, context, 'win32'));
});

test('DevTools endpoint accepts only a bounded loopback port and browser route', () => {
  assert.deepEqual(parseDevToolsActivePort('41000\r\n/devtools/browser/abcd-1234\r\n'),
    {port: 41000, route: '/devtools/browser/abcd-1234'});
  for (const value of ['0\n/devtools/browser/abcd', '65536\n/devtools/browser/abcd',
    '12\n/devtools/page/abcd', '12\n/devtools/browser/abcd\nextra', 'NaN\n/devtools/browser/abcd'])
    assert.throws(() => parseDevToolsActivePort(value));
});

test('browser ownership requires one matching launcher, executable, profile and browser process', () => {
  const browser = 'C:\\Program Files\\Chrome\\chrome.exe', profile = 'C:\\owned\\profile-unique';
  const good = {ProcessId: 42, ParentProcessId: 41, ExecutablePath: browser,
    CommandLine: `chrome.exe --remote-debugging-port=0 --user-data-dir=${profile}`};
  assert.equal(selectOwnedBrowser([good], 41, browser, profile), good);
  for (const altered of [
    {...good, ParentProcessId: 99}, {...good, ExecutablePath: 'C:\\other.exe'},
    {...good, CommandLine: 'chrome.exe --remote-debugging-port=0'},
    {...good, CommandLine: good.CommandLine.replace(profile, profile + '-other')},
    {...good, CommandLine: good.CommandLine.replace('--remote-debugging-port=0', '--remote-debugging-port=01')},
    {...good, CommandLine: good.CommandLine + ' --type=renderer'},
  ]) assert.throws(() => selectOwnedBrowser([altered], 41, browser, profile));
  assert.throws(() => selectOwnedBrowser([good, {...good, ProcessId: 43}], 41, browser, profile));
  assert.throws(() => selectOwnedBrowser([good], 0, browser, profile));
});

test('cleanup tracks owned descendants even when command lines are unavailable', () => {
  const profile = 'C:\\owned\\profile-unique';
  const inventory = [
    {ProcessId: 41, ParentProcessId: 1, CommandLine: null},
    {ProcessId: 42, ParentProcessId: 41, CommandLine: `--user-data-dir=${profile}`},
    {ProcessId: 43, ParentProcessId: 42, CommandLine: null},
    {ProcessId: 44, ParentProcessId: 43, CommandLine: null},
    {ProcessId: 90, ParentProcessId: 3, CommandLine: null},
    {ProcessId: 91, ParentProcessId: 3, CommandLine: `--user-data-dir=${profile}`},
    {ProcessId: 92, ParentProcessId: 91, CommandLine: null},
  ];
  assert.deepEqual(ownedBrowserInventory(inventory, 41, 42, profile).map(row => row.ProcessId),
    [41, 42, 43, 44, 91, 92]);
  assert.throws(() => ownedBrowserInventory(inventory, 0, 42, profile));
});

test('cleanup never succeeds without an acknowledged close and verified owned resources', () => {
  const pipe = {rootExited: true, exitCode: 0, closeAcknowledged: true};
  assert.equal(browserCleanupConfirmed(pipe, 'pipe'), true);
  assert.equal(browserCleanupConfirmed({...pipe, closeAcknowledged: false}, 'pipe'), false);
  assert.equal(browserCleanupConfirmed({...pipe, forcedOwnedHandle: true}, 'pipe'), false);
  const loopback = {...pipe, browserPid: 42, portClosed: true, profileProcesses: []};
  assert.equal(browserCleanupConfirmed(loopback, 'loopback'), true);
  assert.equal(browserCleanupConfirmed({...loopback, browserPid: undefined}, 'loopback'), false);
  assert.equal(browserCleanupConfirmed({...loopback, portClosed: false}, 'loopback'), false);
  assert.equal(browserCleanupConfirmed({...loopback, profileProcesses: [{pid: 42}]}, 'loopback'), false);
  assert.equal(browserCleanupConfirmed({...loopback, inspectionError: 'failed'}, 'loopback'), false);
});
