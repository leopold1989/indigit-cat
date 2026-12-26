/**
 * Browser evidence for the bracket example.
 * The mounted /studio page is still the rear-lip integration. This file does not
 * invent a screenshot when Chrome or DISPLAY is missing, and it does not treat a
 * headless page as visual acceptance.
 */
import {access, mkdir, writeFile} from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';

import {studioEvidenceDir} from './studio-evidence-dir.mjs';

const evidenceDir = studioEvidenceDir('G12');
const chromeBins = ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'];

async function chromeBin() {
  for (const bin of chromeBins) {
    try {
      await access(bin);
      return bin;
    } catch {
      /* try the next installed browser */
    }
  }
  return null;
}

test('bracket browser screenshots stay NOT_RUN without Chrome and a display', async () => {
  const bin = await chromeBin();
  const display = process.env.DISPLAY;
  const report = {
    objectKind: 'mount-bracket',
    carObjectKind: 'car-rear-lip',
    entry: '/studio',
    browser: bin ? 'present' : 'NOT_RUN',
    screenshot: 'NOT_RUN',
    screenshotReason: !bin
      ? 'No Chrome or Chromium binary was found. The offline bracket test remains the engineering check.'
      : !display
        ? 'DISPLAY is unset. A headless DOM check is not a visual acceptance screenshot.'
        : 'studio.html still mounts the rear-lip integration. A page screenshot would not show the bracket selector.',
    bracketPage: 'NOT_RUN',
    nativeDisplay: 'NOT_RUN',
    humanTrial: 'NOT_RUN',
    realDualModel: 'NOT_RUN',
    scientificValidation: 'unvalidated',
    studyIdentity: 'N/A',
    offlineEvidence: [
      `${evidenceDir}/bracket-demo.json`,
      `${evidenceDir}/object-kinds.json`,
    ],
  };
  await mkdir(evidenceDir, {recursive: true});
  await writeFile(`${evidenceDir}/browser-report.json`, `${JSON.stringify(report, null, 2)}\n`);
  assert.equal(report.screenshot, 'NOT_RUN');
  assert.equal(report.scientificValidation, 'unvalidated');
  assert.equal(report.humanTrial, 'NOT_RUN');
  assert.equal(report.realDualModel, 'NOT_RUN');
  if (!bin || !display) assert.equal(report.browser === 'NOT_RUN' || report.screenshot === 'NOT_RUN', true);
});
