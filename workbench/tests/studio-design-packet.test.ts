import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync, readFileSync} from 'node:fs';
import {PacketInputError, PACKET_DIGEST_STATEMENT, canonicalJson, exportReviewPacket, preflightReviewPacket, printReviewPacket, recheckReviewPacket, sha256Utf8, commitReviewPacket} from '../src/studio-design/packet.ts';
import type {ReviewPacket} from '../src/studio-design/packet.ts';
import {SAMPLE_SENSITIVE, prototypeReviewDelivery} from '../src/studio-design/packet-example.ts';
import {prototypeRearLipDocument} from '../src/studio-design/revision-example.ts';
import {REAR_LIP_DEFINITION} from '../src/studio-design/revision-lip.ts';
import {acquireLock, createBaseline, saveDocument} from '../src/studio-design/revision.ts';

const fixture = (name: string) => new URL(`./fixtures/studio-packet/${name}`, import.meta.url);

function digestOf(value: unknown): string {
  return createHash('sha256').update(Buffer.from(canonicalJson(value), 'utf8')).digest('hex');
}

function parsedDelivery(bytes: Uint8Array): {body: Record<string, unknown>; digest: {value: string}; [key: string]: unknown} {
  return JSON.parse(new TextDecoder().decode(bytes)) as {body: Record<string, unknown>; digest: {value: string}};
}

function resign(envelope: {body: Record<string, unknown>; digest: {value: string}}): Uint8Array {
  envelope.digest.value = digestOf(envelope.body);
  return new TextEncoder().encode(canonicalJson(envelope));
}

function resignRow(row: Record<string, unknown>): void {
  const copy = {...row};
  delete copy.fingerprint;
  row.fingerprint = digestOf(copy);
}

function findRow(rows: unknown, name: string): Record<string, unknown> {
  assert.ok(Array.isArray(rows));
  const row = rows.find(item => item && typeof item === 'object' && (item as {name?: string}).name === name);
  assert.ok(row && typeof row === 'object');
  return row as Record<string, unknown>;
}

function codeOf(error: unknown): string {
  assert.ok(error instanceof PacketInputError);
  assert.equal(error.identityProven, false);
  assert.equal(error.physicalTruthProven, false);
  assert.equal(error.statement, PACKET_DIGEST_STATEMENT);
  return error.code;
}

const delivery = prototypeReviewDelivery();
const text = new TextDecoder().decode(delivery.bytes);

test('canonical bytes and an independent SHA-256 agree', () => {
  assert.equal(canonicalJson({b: 1, a: '一致性'}), '{"a":"一致性","b":1}');
  assert.equal(sha256Utf8(''), 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
  assert.equal(createHash('sha256').update(Buffer.from('', 'utf8')).digest('hex'), sha256Utf8(''));
  const sample = canonicalJson({note: '一致性'});
  assert.equal(createHash('sha256').update(Buffer.from(sample, 'utf8')).digest('hex'), sha256Utf8(sample));
  const body = parsedDelivery(delivery.bytes).body;
  const independent = digestOf(body);
  assert.equal(independent, delivery.packet.digest.value);
  assert.equal(text.startsWith('{"body":'), true);
  assert.equal(text.includes('"exportedAt"'), false);
  assert.equal(text.includes('"timestamp"'), false);
  assert.equal(text.includes('"createdAt"'), false);
});

test('a delivery round-trips, states the digest limit, and a second local recheck reports its runtime', () => {
  const first = recheckReviewPacket(delivery.bytes);
  const second = recheckReviewPacket(delivery.bytes, {externalDigest: delivery.packet.digest.value});
  assert.equal(first.consistent, true);
  assert.equal(first.identityProven, false);
  assert.equal(first.physicalTruthProven, false);
  assert.equal(first.statement, PACKET_DIGEST_STATEMENT);
  assert.equal(first.runtime.serviceRequired, false);
  assert.equal(first.runtime.accountRequired, false);
  assert.equal(second.externalMatch, true);
  assert.equal(second.identityProven, false);
  assert.deepEqual(new TextEncoder().encode(canonicalJson(first.packet)), delivery.bytes);
  assert.deepEqual(encodeAgain(), delivery.bytes);
  assert.equal(second.runtime.node, process.version);
  console.log(`SECOND_CHECK node=${second.runtime.node} platform=${second.runtime.platform} arch=${second.runtime.arch} elapsedMs=${second.elapsedMs} serviceRequired=false accountRequired=false`);
  assert.equal(delivery.packet.schema, 'studio-design-packet-1');
  assert.equal(delivery.packet.kind, 'studio-design-review-delivery');
  assert.equal(delivery.packet.distinctFrom, 'native-research-recording-v2');
  assert.equal(delivery.packet.body.review.schema, 'studio-design-review-1');
  assert.equal(delivery.packet.body.checks.schema, 'studio-design-checks-1');
  assert.equal(delivery.packet.body.original.designSchema, 'studio-design-revision-1');
  assert.equal(delivery.packet.body.checks.revisionId, delivery.packet.body.original.headRevisionId);
  assert.deepEqual(delivery.packet.body.lineage.map(row => `${String(row.label)}:${String(row.written)}`), [
    'baseline:true', 'A:false', 'B:false', 'C:true',
  ]);
  const mass = delivery.packet.body.numbers.find(row => row.kind === 'mass');
  const aero = delivery.packet.body.numbers.find(row => row.kind === 'aero');
  assert.equal(mass?.value, '3');
  assert.equal(mass?.unit, 'kg');
  assert.equal(aero?.status, 'unknown');
  assert.equal(aero?.value, null);
  const decision = delivery.packet.body.decisions.find(row => row.kind === 'synthesize');
  assert.equal(decision?.shapeFromId, 'A');
  assert.equal(decision?.otherFromId, 'B');
  assert.equal(decision?.label, 'C');
  assert.equal(text.includes('edit-lock'), false);
  assert.equal(text.includes('不是厂家规格'), true);
});

function encodeAgain(): Uint8Array {
  const again = prototypeReviewDelivery();
  return again.bytes;
}

test('print keeps the conclusion limits and the open items on one page', () => {
  const page = delivery.page;
  assert.equal(printReviewPacket(delivery.bytes), page);
  for (const part of ['结论边界', '未决项', '未知项', '谱系', '逐项核查方法', 'unvalidated', 'not-approved', PACKET_DIGEST_STATEMENT, '≤ 3 kg', '不是原生研究包', '页 1/1', '表面粗糙度未知', 'aero']) {
    assert.equal(page.includes(part), true, part);
  }
  assert.equal(page.includes('\f'), false);
  assert.ok(page.split('\n').length <= 120, `print lines ${page.split('\n').length}`);
  assert.equal(page.includes(SAMPLE_SENSITIVE.privatePath), false);
  assert.equal(page.includes(SAMPLE_SENSITIVE.modelInput), false);
});

test('an independent external digest mismatch is refused', () => {
  assert.throws(() => recheckReviewPacket(delivery.bytes, {externalDigest: '11'.repeat(32)}), (error: unknown) => {
    assert.equal(codeOf(error), 'external-digest-mismatch');
    assert.equal(error instanceof Error && error.message.includes('不能证明身份或物理真实性'), true);
    return true;
  });
});

test('replacing the content and the embedded digest together still does not prove identity', () => {
  const envelope = parsedDelivery(delivery.bytes);
  const numbers = envelope.body.numbers;
  const height = findRow(numbers, 'heightM');
  height.value = 0.026;
  resignRow(height);
  const forged = resign(envelope);
  const report = recheckReviewPacket(forged);
  assert.equal(report.consistent, true);
  assert.equal(report.identityProven, false);
  assert.equal(report.physicalTruthProven, false);
  assert.equal(report.statement, PACKET_DIGEST_STATEMENT);
  assert.notEqual(report.digest, delivery.packet.digest.value);
  const writes: Uint8Array[] = [];
  assert.throws(() => commitReviewPacket(forged, data => writes.push(data), {externalDigest: delivery.packet.digest.value}), (error: unknown) => {
    assert.equal(codeOf(error), 'partial-write');
    assert.equal(error instanceof PacketInputError && error.causeCode, 'external-digest-mismatch');
    return true;
  });
  assert.equal(writes.length, 0);
});

test('a stale embedded digest, a tampered row, a wrong unit, and a forged identity flag are refused', () => {
  const stale = parsedDelivery(delivery.bytes);
  stale.body.statement = `${PACKET_DIGEST_STATEMENT}x`;
  assert.throws(() => recheckReviewPacket(new TextEncoder().encode(canonicalJson(stale))), (error: unknown) => {
    assert.equal(codeOf(error), 'digest-mismatch');
    return true;
  });

  const tampered = parsedDelivery(delivery.bytes);
  const tamperedHeight = findRow(tampered.body.numbers, 'heightM');
  tamperedHeight.value = 0.099;
  const tamperedBytes = resign(tampered);
  assert.throws(() => recheckReviewPacket(tamperedBytes), (error: unknown) => {
    assert.equal(codeOf(error), 'tampered-row');
    return true;
  });

  const units = parsedDelivery(delivery.bytes);
  const unitRow = findRow(units.body.numbers, 'heightM');
  unitRow.unit = 'mm';
  resignRow(unitRow);
  assert.throws(() => recheckReviewPacket(resign(units)), (error: unknown) => {
    assert.equal(codeOf(error), 'wrong-unit');
    return true;
  });

  const claimed = parsedDelivery(delivery.bytes);
  const limits = claimed.body.limits as Record<string, unknown>;
  limits.identityProven = true;
  assert.throws(() => recheckReviewPacket(resign(claimed)), (error: unknown) => {
    assert.equal(codeOf(error), 'tampered-row');
    return true;
  });

  const unlocked = parsedDelivery(delivery.bytes);
  const lock = unlocked.body.lock as Record<string, unknown>;
  lock.token = 'edit-lock';
  resignRow(lock);
  assert.throws(() => recheckReviewPacket(resign(unlocked)), (error: unknown) => {
    assert.equal(codeOf(error), 'tampered-row');
    return true;
  });
});

test('a missing field and a truncated packet are refused in full', () => {
  const missing = parsedDelivery(delivery.bytes);
  delete missing.body.original;
  assert.throws(() => recheckReviewPacket(resign(missing)), (error: unknown) => {
    assert.equal(codeOf(error), 'missing-entry');
    return true;
  });
  const cut = delivery.bytes.slice(0, Math.floor(delivery.bytes.byteLength / 2));
  assert.throws(() => recheckReviewPacket(cut), (error: unknown) => {
    assert.equal(codeOf(error), 'truncated');
    return true;
  });
  const prefix = readFileSync(fixture('truncated-prefix.json'));
  assert.throws(() => recheckReviewPacket(prefix), (error: unknown) => {
    assert.equal(codeOf(error), 'truncated');
    return true;
  });
  assert.throws(() => printReviewPacket(cut), (error: unknown) => {
    assert.equal(codeOf(error), 'truncated');
    return true;
  });
});

test('the wrong version, including a native research manifest, is refused', () => {
  const native = parsedDelivery(delivery.bytes);
  native.schema = 'vehicle-experiment-manifest-1';
  native.body.schema = 'vehicle-experiment-manifest-1';
  assert.throws(() => recheckReviewPacket(resign(native)), (error: unknown) => {
    assert.equal(codeOf(error), 'wrong-version');
    return true;
  });
  assert.throws(() => exportReviewPacket({
    document: delivery.document,
    review: delivery.review,
    checks: {...delivery.checks, revisionId: 'ab'.repeat(32)},
  }), (error: unknown) => {
    assert.equal(codeOf(error), 'wrong-version');
    return true;
  });
  assert.equal(existsSync('/tmp/studio-packet-partial.json'), false);
});

test('private paths, keys, external data, withheld model input, and unlicensed geometry stay out', () => {
  const sensitive = JSON.parse(readFileSync(fixture('sensitive-drop.json'), 'utf8')) as typeof SAMPLE_SENSITIVE;
  assert.deepEqual(sensitive, SAMPLE_SENSITIVE);
  for (const secret of [
    sensitive.privatePath,
    sensitive.keyValue,
    sensitive.externalUrl,
    sensitive.modelInput,
    sensitive.unlicensedGeometryId,
    sensitive.unlicensedContentIdentity,
    sensitive.geometryByteSentinel,
    'edit-lock',
  ]) {
    assert.equal(text.includes(secret), false, secret);
  }
  assert.equal(text.includes(sensitive.licensedGeometryId), true);
  const omissions = new Map(delivery.packet.body.omissions.map(row => [row.kind, row.count]));
  assert.equal(omissions.get('private-path'), 1);
  assert.equal(omissions.get('key'), 2);
  assert.equal(omissions.get('external-data'), 1);
  assert.equal(omissions.get('model-input'), 1);
  assert.equal(omissions.get('unlicensed-geometry'), 1);
  const allowed = prototypeReviewDelivery({allowModelInput: true});
  const allowedText = new TextDecoder().decode(allowed.bytes);
  assert.equal(allowedText.includes(SAMPLE_SENSITIVE.modelInput), true);
  const allowedPreflight = preflightReviewPacket(allowed.bytes, allowed.document);
  assert.equal(allowedPreflight.executed, false);
  assert.equal(allowed.packet.body.texts.some(row => row.role === 'model-input' && row.executed === false), true);
});

test('script-like sample text is kept as data and is not executed', () => {
  const script = readFileSync(fixture('script-sample.txt'), 'utf8').trim();
  const sentinel = 'PACKET_SCRIPT_SENTINEL';
  const scripted = prototypeReviewDelivery({summary: script});
  const scriptedText = new TextDecoder().decode(scripted.bytes);
  assert.equal(scriptedText.includes('<script'), true);
  assert.equal(scriptedText.includes('writeFileSync'), true);
  assert.equal(scriptedText.includes('/tmp/studio-packet-should-not-exist'), false);
  const calls: unknown[] = [];
  const previous = globalThis.fetch;
  globalThis.fetch = ((...args: unknown[]) => {
    calls.push(args);
    throw new Error('network');
  }) as typeof fetch;
  try {
    const preflight = preflightReviewPacket(scripted.bytes, scripted.document);
    assert.equal(preflight.executed, false);
    assert.deepEqual(preflight.openedResources, []);
    assert.ok(preflight.scriptLikeText.length > 0);
    assert.equal(preflight.originalPreserved, true);
    assert.equal(preflight.overwritten, false);
    recheckReviewPacket(scripted.bytes);
  } finally {
    globalThis.fetch = previous;
  }
  assert.equal(calls.length, 0);
  assert.equal((globalThis as Record<string, unknown>)[sentinel], undefined);
  assert.equal(existsSync('/tmp/studio-packet-should-not-exist'), false);
});

test('preflight does not overwrite an existing original, and a partial write is refused', () => {
  const before = saveDocument(delivery.document);
  const head = delivery.document.headRevisionId;
  const same = preflightReviewPacket(delivery.bytes, delivery.document);
  assert.equal(saveDocument(delivery.document), before);
  assert.equal(delivery.document.headRevisionId, head);
  assert.equal(same.sameOriginal, true);
  assert.equal(same.overwritten, false);
  assert.equal(same.executed, false);
  const other = acquireLock(createBaseline({
    originalId: 'other-original-1',
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: 'rear-lip-1',
      partId: 'rear-deck',
      definitionId: 'rear-lip',
      parameters: {
        heightM: {value: 0.02, unit: 'm'},
        spanM: {value: 1.1, unit: 'm'},
        angleRad: {value: Math.PI / 18, unit: 'rad'},
        filletM: {value: 0.002, unit: 'm'},
      },
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '另一份原稿。'},
  }), 'designer', 'edit-lock');
  const otherBefore = saveDocument(other);
  const kept = preflightReviewPacket(delivery.bytes, other);
  assert.equal(saveDocument(other), otherBefore);
  assert.equal(kept.originalPreserved, true);
  assert.equal(kept.sameOriginal, false);
  assert.equal(kept.workingOriginalId, 'other-original-1');
  assert.equal(other.headRevisionId, headRevisionOf(other));

  const writes: Uint8Array[] = [];
  const cut = delivery.bytes.slice(0, 40);
  assert.throws(() => commitReviewPacket(cut, data => writes.push(data)), (error: unknown) => {
    assert.equal(codeOf(error), 'partial-write');
    return true;
  });
  assert.equal(writes.length, 0);
  commitReviewPacket(delivery.bytes, data => writes.push(data));
  assert.equal(writes.length, 1);
  assert.deepEqual(writes[0], delivery.bytes);
});

function headRevisionOf(doc: {headRevisionId: string}): string {
  return doc.headRevisionId;
}

test('written A/B/C lineage from the revision example stays distinct from the native package', () => {
  const doc = prototypeRearLipDocument();
  const packet = exportReviewPacket({document: doc});
  assert.deepEqual(packet.body.lineage.map(row => row.label), ['baseline', 'A', 'B', 'C']);
  assert.equal(packet.body.original.headLabel, 'C');
  const encodedBytes = packetBytes(packet);
  recheckReviewPacket(encodedBytes);
  const encoded = new TextDecoder().decode(encodedBytes);
  assert.equal(encoded.includes('demo-geometry'), false);
  assert.equal(encoded.includes('targetX'), false);
  assert.equal(encoded.includes('edit-lock'), false);
  assert.equal(encoded.includes('vehicle-experiment-manifest'), false);
  assert.equal(packet.body.unknowns.some(row => row.id === 'checks-absent'), true);
  assert.equal(packet.body.decisions[0]?.kind, 'no-review');
});

function packetBytes(packet: ReviewPacket): Uint8Array {
  return new TextEncoder().encode(canonicalJson(packet));
}

test('the checked-in example matches a fresh export, and the module does not open files or a network', () => {
  const saved = readFileSync(fixture('minimal-delivery.json'));
  assert.deepEqual(saved, Buffer.from(delivery.bytes));
  const source = readFileSync(new URL('../src/studio-design/packet.ts', import.meta.url), 'utf8');
  const example = readFileSync(new URL('../src/studio-design/packet-example.ts', import.meta.url), 'utf8');
  for (const file of [source, example]) {
    assert.equal(file.includes("from 'node:fs'"), false);
    assert.equal(file.includes("from 'fs'"), false);
    assert.equal(file.includes("from 'node:child_process'"), false);
    assert.equal(file.includes("from 'three'"), false);
  }
  assert.equal(source.includes('revision-lip'), false);
  assert.equal(source.includes('fetch('), false);
});
