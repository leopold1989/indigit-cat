import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

process.env.TASK15_ADAPTER_SOURCE_UNIT = '1';
const {captureTask15Matrices, requireTask15MatrixSnapshot, ShippingInputError} =
  await import('./native-ui-integration.browser.test.mjs');
const fixture = JSON.parse(await readFile(fileURLToPath(new URL(
  '../../codex/tasks/copilot-three-qt-20261103/evidence/27/27f0b3d8aad6593d8392f973a89a3d0d31133c557c5605dc259987dc9e6aa181.json',
  import.meta.url))));
const scope = {rows: fixture.scope.rows};
const inventory = {rows15: scope.rows.map(({id, feature, domain, source}) => ({id, feature, domain, source}))};
const bytes = value => Buffer.from(JSON.stringify(value));

test('Task15 captures both synthetic matrix files as immutable input bytes', () => {
  const rawScope = bytes(scope), rawInventory = bytes(inventory);
  const snapshot = captureTask15Matrices(rawScope, rawInventory);
  assert.equal(snapshot.rows.length, 157);
  assert.equal(snapshot.rows.reduce((n, row) => n + row.rejectionDomains.length, 0), 376);
  assert.doesNotThrow(() => requireTask15MatrixSnapshot(snapshot, snapshot.inputs));
  rawScope.fill(0);
  rawInventory.fill(0);
  assert.equal(JSON.parse(snapshot.scopeBytes).rows[0].id, scope.rows[0].id);
  assert.equal(JSON.parse(snapshot.inventoryBytes).rows15[0].id, inventory.rows15[0].id);
});

test('Task15 refuses malformed, derived, duplicate, or inconsistent matrix inputs', () => {
  const invalid = [
    [Buffer.from('not JSON'), bytes(inventory)],
    [bytes({...scope, status: 'derived_review_only', acceptanceAuthority: false}), bytes(inventory)],
    [bytes(scope), bytes({rows15: inventory.rows15.slice(1)})],
    [bytes(scope), bytes({rows15: [inventory.rows15[0], inventory.rows15[0], ...inventory.rows15.slice(2)]})],
    [bytes(scope), bytes({rows15: [{...inventory.rows15[0], feature: 'changed'}, ...inventory.rows15.slice(1)]})],
    [bytes(scope), bytes({rows15: [{...inventory.rows15[0], source: {file: 'changed'}}, ...inventory.rows15.slice(1)]})],
    [bytes({rows: [{...scope.rows[0], rejectionDomains: ['display-only', 'display-only']}, ...scope.rows.slice(1)]}), bytes(inventory)],
  ];
  for (const [domain, assigned] of invalid) {
    assert.throws(() => captureTask15Matrices(domain, assigned), ShippingInputError);
  }
});

test('Task15 source card must contain each exact pre-launch matrix hash once', () => {
  const snapshot = captureTask15Matrices(bytes(scope), bytes(inventory));
  assert.doesNotThrow(() => requireTask15MatrixSnapshot(snapshot, snapshot.inputs));
  assert.doesNotThrow(() => requireTask15MatrixSnapshot(snapshot, snapshot.inputs, true));
  for (const inputs of [
    snapshot.inputs.slice(0, 1),
    [...snapshot.inputs, snapshot.inputs[0]],
    [{...snapshot.inputs[0], sha256: '0'.repeat(64)}, snapshot.inputs[1]],
    [{...snapshot.inputs[0], bytes: snapshot.inputs[0].bytes + 1}, snapshot.inputs[1]],
  ]) assert.throws(() => requireTask15MatrixSnapshot(snapshot, inputs), ShippingInputError);
  assert.throws(() => requireTask15MatrixSnapshot(snapshot,
    snapshot.inputs.map(({path, sha256}) => ({path, sha256})), true), ShippingInputError);
});

test('Task15 rejects valid-looking matrix changes after Python preflight', () => {
  const registered = captureTask15Matrices(bytes(scope), bytes(inventory)).inputs;
  const changed = structuredClone(scope);
  changed.rows[0].rejectionDomains[0] = 'invented-domain';
  const captured = captureTask15Matrices(bytes(changed), bytes(inventory));
  assert.throws(() => requireTask15MatrixSnapshot(captured, registered, true), ShippingInputError);
});
