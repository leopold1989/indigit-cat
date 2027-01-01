import assert from 'node:assert/strict';
import test from 'node:test';
import {applyStudioPanelVisibility, closeStudioMoreMenu} from '../src/studio-panel-visibility.ts';

const editorId = 'studio-editor';
function fixture(open = true) {
  const panels = [editorId, 'studio-groups', 'studio-mount-candidates', 'studio-mount-checks']
    .map(id => ({id, hidden: false}));
  const classes = new Set(['studio-more', 'studio-more-up']);
  const calls: string[] = [];
  const menu = {
    details: {open, classList: {remove(token: string) { calls.push('remove:' + token); classes.delete(token); }}},
    panel: {style: {maxHeight: '96px', right: '7px'}},
    trigger: {focus() { calls.push('focus'); }},
  };
  return {panels, classes, calls, menu, editor: panels[0]!};
}

for (const destination of ['studio-groups', 'studio-mount-candidates', 'studio-mount-checks']) {
  test(`open editor menu closes without taking focus when leaving for ${destination}`, () => {
    const {panels, classes, calls, menu, editor} = fixture();
    applyStudioPanelVisibility(panels, true, [destination], editorId, menu);
    assert.equal(editor.hidden, true);
    assert.equal(panels.find(p => p.id === destination)!.hidden, false);
    assert.equal(menu.details.open, false);
    assert.equal(classes.has('studio-more-up'), false);
    assert.deepEqual(menu.panel.style, {maxHeight: '', right: ''});
    assert.deepEqual(calls, ['remove:studio-more-up']);
    assert.equal(closeStudioMoreMenu(menu, true), false, 'hidden menu cannot consume the next Escape');
    assert.deepEqual(calls, ['remove:studio-more-up']);
  });
}

test('keeping the editor visible preserves the live disclosure across other panel changes', () => {
  const {panels, menu, calls, editor} = fixture();
  applyStudioPanelVisibility(panels, true, [editorId], editorId, menu);
  assert.equal(editor.hidden, false);
  assert.equal(menu.details.open, true);
  assert.deepEqual(menu.panel.style, {maxHeight: '96px', right: '7px'});
  assert.deepEqual(calls, []);
  applyStudioPanelVisibility(panels, false, [], editorId, menu);
  assert(panels.every(p => !p.hidden));
  assert.equal(menu.details.open, true);
  assert.deepEqual(calls, []);
});

test('an already closed menu is a no-op, including after showing the ordinary layout', () => {
  const {panels, calls, menu, editor} = fixture(false);
  applyStudioPanelVisibility(panels, true, ['studio-groups'], editorId, menu);
  assert.equal(editor.hidden, true);
  assert.equal(menu.details.open, false);
  assert.deepEqual(calls, []);
  applyStudioPanelVisibility(panels, false, [], editorId, menu);
  assert(panels.every(p => !p.hidden));
  assert.equal(menu.details.open, false);
  assert.deepEqual(calls, []);
});

test('visible-menu Escape closes and restores trigger focus exactly once', () => {
  const {menu, calls, classes} = fixture();
  assert.equal(closeStudioMoreMenu(menu, true), true);
  assert.equal(menu.details.open, false);
  assert.equal(classes.has('studio-more-up'), false);
  assert.deepEqual(menu.panel.style, {maxHeight: '', right: ''});
  assert.deepEqual(calls, ['remove:studio-more-up', 'focus']);
  assert.equal(closeStudioMoreMenu(menu, true), false);
  assert.deepEqual(calls, ['remove:studio-more-up', 'focus']);
});
