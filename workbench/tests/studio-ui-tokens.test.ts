import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';

const css = readFileSync(new URL('../studio.css', import.meta.url), 'utf8');
const html = readFileSync(new URL('../studio.html', import.meta.url), 'utf8');
const main = readFileSync(new URL('../src/studio-main.ts', import.meta.url), 'utf8');

const allowedSpace = new Set([4, 8, 12, 16, 24, 32]);
const allowedType = new Set([12, 13, 14, 16, 18, 22, 28]);

test('studio styles drop the fluorescent focus accent and keep selected states neutral', () => {
  assert.doesNotMatch(css, /#d0f87c/i);
  assert.doesNotMatch(css, /--cyan\s*:/);
  assert.match(css, /--selected:\s*#3a3f45/);
  assert.match(css, /--selected-text:\s*#f1f4f6/);
  assert.match(css, /#studio-focus,\s*#studio-scope\s*\{[^}]*background:\s*transparent/);
  assert.match(css, /button\.studio-primary:enabled/);
  assert.match(css, /\.studio-banner\s*\{[^}]*max-width:\s*36em/);
  assert.match(css, /--layout-shift:\s*200ms/);
  assert.match(css, /@media \(prefers-reduced-motion:\s*reduce\)/);
});

test('studio spacing and type sizes stay on the declared scales', () => {
  const spaceTokens = [...css.matchAll(/--space-(\d+):\s*(\d+)px/g)];
  assert.ok(spaceTokens.length >= 6);
  for (const match of spaceTokens) {
    assert.equal(Number(match[1]), Number(match[2]));
    assert.ok(allowedSpace.has(Number(match[2])), match[0]);
  }
  const typeTokens = [...css.matchAll(/--text-(\d+):\s*(\d+)px/g)];
  assert.ok(typeTokens.length >= 7);
  for (const match of typeTokens) {
    assert.equal(Number(match[1]), Number(match[2]));
    assert.ok(allowedType.has(Number(match[2])), match[0]);
  }
  for (const match of css.matchAll(/font-size:\s*(\d+)px/g)) {
    assert.ok(allowedType.has(Number(match[1])), `font-size ${match[1]}px is off the type scale`);
  }
});

test('focus layout remembers preference, exits with Esc, and opens the lip group', () => {
  assert.match(html, /id="studio-focus"/);
  assert.match(main, /studio-focus-layout/);
  assert.match(main, /退出专注布局/);
  assert.match(main, /localStorage\.getItem\(FOCUS_LAYOUT_KEY\)/);
  assert.match(main, /activeTool = editorHost\.id/);
  assert.match(main, /event\.key === 'Escape'/);
  assert.match(main, /editingInProgress/);
  assert.match(main, /setFocusLayout\(false\)/);
});

test('lip panel keeps one primary action, a lock toggle, a more menu, and a custom file button', () => {
  assert.match(main, /studio-design-commit', '应用尺寸'/);
  assert.match(main, /classList\.add\('studio-primary'\)/);
  assert.match(main, /studio-design-lock/);
  assert.doesNotMatch(main, /studio-design-unlock/);
  assert.match(main, /studio-design-more/);
  assert.match(main, /studio-design-save/);
  assert.match(main, /studio-design-reopen/);
  assert.match(main, /studio-design-synthetic/);
  assert.match(main, /studio-design-bind/);
  assert.match(main, /studio-design-file-button/);
  assert.match(main, /studio-file-input/);
  assert.match(css, /input\.studio-file-input/);
  assert.match(css, /\.studio-more:not\(\[open\]\) \.studio-more-menu/);
  assert.match(main, /已锁定 · 点击释放/);
  assert.match(main, /moreGroup\('文件操作'/);
  assert.match(main, /moreGroup\('候选版本'/);
  assert.match(main, /moreGroup\('工程复核'/);
  assert.match(main, /studio-candidate-baseline/);
  assert.doesNotMatch(main, /editorHost\.append\([\s\S]*candidateActions/);
  assert.match(main, /restoreDimensionFields/);
  assert.match(main, /isStudioTypingTarget/);
  assert.match(css, /\.studio-more-up\[open\] \.studio-more-menu/);
  assert.match(html, /id="studio-scope-brief"/);
  assert.match(html, /科学状态 unvalidated/);
});

test('studio links are underlined and the status lamp breathes with reduced-motion fallback', () => {
  assert.match(css, /a \{[^}]*text-decoration:\s*underline/);
  assert.match(html, /id="studio-status-lamp"/);
  assert.match(css, /\.studio-status-lamp\s*\{[^}]*width:\s*8px/);
  assert.match(css, /animation:\s*studio-breathe 3\.6s ease-in-out infinite/);
  assert.match(css, /studio-status-lamp\[data-state="computing"\]/);
  assert.match(css, /animation:\s*studio-compute 0\.8s ease-in-out infinite/);
  assert.match(css, /@keyframes studio-breathe[\s\S]*opacity:\s*0\.35/);
  assert.match(css, /@keyframes studio-breathe[\s\S]*opacity:\s*0\.9/);
  assert.match(css, /prefers-reduced-motion:\s*reduce[\s\S]*\.studio-status-lamp[\s\S]*animation:\s*none/);
  assert.match(main, /lamp\.dataset\.state = computing \? 'computing' : 'idle'/);
  assert.match(css, /\.studio-focus #studio-rail \{[^}]*gap:\s*var\(--space-16\)/);
});
