import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const testsDir = path.dirname(fileURLToPath(import.meta.url));

function pagePredicate(source) {
  const start = source.indexOf('function candidateHasCaptureEntry(');
  assert.notEqual(start, -1, 'capture page is missing candidateHasCaptureEntry');
  const end = source.indexOf('\n}', start);
  assert.notEqual(end, -1, 'candidateHasCaptureEntry has no closing brace');
  const declaration = source.slice(start, end + 2);
  return new Function(`${declaration}\nreturn candidateHasCaptureEntry;`)();
}

test('the capture page accepts the compiled StudioView method and rejects a class without it', async () => {
  const html = await readFile(path.join(testsDir, 'studio-review-capture.html'), 'utf8');
  const candidateHasCaptureEntry = pagePredicate(html);
  const uses = html.split('candidateHasCaptureEntry(').length - 1;
  assert.equal(uses, 2);
  assert.equal(html.includes('typeof viewModule.captureReviewFrame'), false);

  const viewModule = await import(pathToFileURL(path.join(testsDir, '../dist/studio-view.js')).href);
  assert.equal(typeof viewModule.captureReviewFrame, 'undefined');
  assert.equal(typeof viewModule.StudioView, 'function');
  assert.equal(typeof viewModule.StudioView.prototype.captureReviewFrame, 'function');
  assert.equal(candidateHasCaptureEntry(viewModule), true);

  assert.equal(candidateHasCaptureEntry({StudioView: class StudioView {}}), false);
  assert.equal(candidateHasCaptureEntry({StudioView: function StudioView() {}}), false);
  assert.equal(candidateHasCaptureEntry({
    captureReviewFrame() {},
    StudioView: class StudioView {},
  }), false);
  assert.equal(candidateHasCaptureEntry({
    StudioView: class StudioView { captureReviewFrame() {} },
  }), true);
  assert.equal(candidateHasCaptureEntry({}), false);
  assert.equal(candidateHasCaptureEntry(null), false);
});
