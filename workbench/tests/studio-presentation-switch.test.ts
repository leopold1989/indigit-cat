import test from 'node:test';
import assert from 'node:assert/strict';
import {DesignEditor} from '../src/studio-design/editor.ts';
import {LIP_ENGINEERING_BODY_ID} from '../src/studio-design/lip-basis.ts';
import {DESIGN_SURFACE_MOUNT} from '../src/display-loader.ts';
import {DESIGN_BIND_REFUSAL, applyPresentationMount, presentationMountStep} from '../src/studio-presentation.ts';
import type {ShownPresentation} from '../src/studio-presentation.ts';

function shown(over: Partial<ShownPresentation> & Pick<ShownPresentation, 'object'>): ShownPresentation {
  return {
    presentation: 'design',
    designSurfaceId: DESIGN_SURFACE_MOUNT,
    engineeringBodyId: LIP_ENGINEERING_BODY_ID,
    ...over,
  };
}

test('design, native and I4 each describe the mount that is current', () => {
  const editor = new DesignEditor();
  const archive = JSON.stringify(editor.document);
  const design = presentationMountStep(shown({object: 'body', presentation: 'design'}));
  let notice = applyPresentationMount(editor, design);
  assert.equal(editor.partOpen, false);
  assert.equal(notice, DESIGN_BIND_REFUSAL);
  assert.match(notice, /已拒绝绑定/);
  assert.equal(JSON.stringify(editor.document), archive);

  const native = presentationMountStep(shown({object: 'body', presentation: 'native'}));
  notice = applyPresentationMount(editor, native);
  assert.equal(editor.partOpen, true);
  assert.equal(notice, '');
  assert.match(editor.diagnosticText, /已绑定原创车尾/);
  assert.equal(editor.diagnosticText.includes('造型展示'), false);
  assert.equal(JSON.stringify(editor.document), archive);

  notice = applyPresentationMount(editor, design);
  assert.equal(editor.partOpen, false);
  assert.equal(notice, DESIGN_BIND_REFUSAL);
  assert.match(editor.diagnosticText, /尚未绑定/);

  const engine = presentationMountStep(shown({object: 'engine', presentation: 'design'}));
  notice = applyPresentationMount(editor, engine);
  assert.equal(editor.partOpen, false);
  assert.equal(notice, '');
  assert.equal(editor.diagnosticText.includes('造型展示'), false);
  assert.equal(editor.diagnosticText.includes('已拒绝绑定'), false);

  const before = JSON.stringify(editor.document);
  const refused = presentationMountStep(shown({object: 'body', presentation: 'native', engineeringBodyId: 'other-car'}));
  notice = applyPresentationMount(editor, refused);
  assert.match(notice, /已拒绝绑定/);
  assert.equal(editor.partOpen, false);
  assert.equal(JSON.stringify(editor.document), before);
  editor.dispose();
});
