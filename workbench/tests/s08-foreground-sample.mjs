#!/usr/bin/env node
/**
 * Foreground Vessel sampling entry for GT405-S08.
 * Records the required fields and marks invalid samples.
 * This script never invents GPU names, visibility, timestamps or a passing 60 Hz result.
 *
 * Usage:
 *   node tests/s08-foreground-sample.mjs --out <evidence-dir>
 *
 * Without DISPLAY, Chrome and a visible 1920x1080 canvas the run is NOT_RUN.
 */
import {createHash} from 'node:crypto';
import {mkdir, writeFile} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {resolve} from 'node:path';
import {spawnSync} from 'node:child_process';

const args = process.argv.slice(2);
function flag(name, fallback = '') {
  const index = args.indexOf(name);
  return index >= 0 ? String(args[index + 1] ?? '') : fallback;
}

const outDir = resolve(flag('--out', process.env.S08_EVIDENCE || '/data1/gt405/S08-evidence'));
const display = process.env.DISPLAY || '';
const chromeCandidates = [
  process.env.CHROME_PATH,
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/usr/bin/chrome',
].filter(Boolean);

function findChrome() {
  for (const candidate of chromeCandidates) {
    if (candidate && existsSync(candidate)) return candidate;
  }
  const which = spawnSync('which', ['google-chrome', 'chromium', 'chromium-browser', 'chrome'], {encoding: 'utf8'});
  const found = which.stdout.split('\n').map(line => line.trim()).find(Boolean);
  return found || '';
}

const chrome = findChrome();
const required = {
  canvas: {width: 1920, height: 1080, devicePixelRatio: 1},
  warmupMs: 5000,
  sampleMs: 30000,
  scenes: ['single-car-orbit', 'ab-dual-replay', 'studio-hood'],
  runsPerScene: 3,
  targetHz: 60,
  medianMs: 16.7,
  p95Ms: 20,
};

const checklist = [
  'Foreground Vessel window, not a background tab.',
  'Canvas 1920x1080, devicePixelRatio 1, record the actual drawing buffer size.',
  'Record GPU from WEBGL_debug_renderer_info, browser version, refresh rate.',
  'Record document.visibilityState and document.hasFocus() from the live page.',
  'Warm up 5 s, then sample 30 s. Do not reuse a single frame.',
  'Three scenes, three runs each: single-car orbit, A/B dual replay, Studio hood.',
  'Keep raw frame intervals. Median and P95 come from those samples.',
  'Mark a sample invalid when the page is hidden, the canvas size is wrong, or timestamps are missing.',
  'Do not treat Node fake time, software GL, reduced resolution or this no-display host as the target measurement.',
  '60 Hz target is median ~16.7 ms and P95 <= 20 ms. If unmet, write unmet. Draw count is not GPU time.',
];

const replay = [
  'cd workbench',
  'npm ci --ignore-scripts --no-audit --no-fund',
  'npm run build',
  'npm start',
  'Open Vessel at 1920x1080 DPR 1.',
  'Single-car orbit: load design A, orbit the product camera, keep the page visible.',
  'A/B dual replay: load native A/B sculpted displays on the main workbench compare view.',
  'Studio hood: /studio design A, hood 0 then 65, same camera.',
  'node tests/s08-foreground-sample.mjs --out <evidence-dir>',
  'Camera approach/recede: Studio hero, user distance from >8.5 m to <6.5 m and back; record draw counts; frames NOT_RUN without Vessel.',
];

function invalidReason() {
  if (!display) return 'DISPLAY is unset. Foreground Vessel 1920x1080 timing is NOT_RUN.';
  if (!chrome) return 'Chrome is not installed. Foreground Vessel 1920x1080 timing is NOT_RUN.';
  return 'This entry records a checklist only until a foreground page posts live samples. No samples were collected.';
}

const report = {
  issue: 'GT405-S08',
  status: 'NOT_RUN',
  reason: invalidReason(),
  host: {
    display,
    chrome: chrome || null,
    node: process.version,
  },
  required,
  checklist,
  replay,
  samples: [],
  invalidSamples: [],
  calculation: {
    median: 'Sort raw frame intervals ascending; median is the middle value, or the mean of the two middle values.',
    p95: 'Sort raw frame intervals ascending; P95 is the value at index ceil(0.95 * n) - 1.',
    worst: 'Maximum raw frame interval.',
    validity: 'A sample is invalid if visibilityState is not visible, canvas size is not 1920x1080 at DPR 1, or the interval is missing or non-finite.',
  },
  verdict: 'NOT_RUN',
  note: 'Draw count is not GPU time. This file does not claim a 60 Hz pass.',
};

await mkdir(outDir, {recursive: true});
const path = resolve(outDir, 'foreground-sample.json');
const body = JSON.stringify(report, null, 2);
await writeFile(path, body);
const sha = createHash('sha256').update(body).digest('hex');
console.log(JSON.stringify({wrote: path, status: report.status, reason: report.reason, sha256: sha}, null, 2));
if (report.status !== 'NOT_RUN') process.exitCode = 1;
