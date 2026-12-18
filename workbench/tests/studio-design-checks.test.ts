import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {acquireLock, apply, createBaseline, headContentIdentity, headRevision, setView} from '../src/studio-design/revision.ts';
import type {DesignRevision, FeatureDefinition} from '../src/studio-design/revision.ts';
import {REAR_LIP_DEFINITION} from '../src/studio-design/revision-lip.ts';
import {
  MASS_LIMIT_KG,
  REQUIRED_EVIDENCE,
  checkFields,
  exactMassKg,
  formatDisplayDecimal,
  screenRevision,
} from '../src/studio-design/checks.ts';
import type {
  AeroInput,
  ChecksReport,
  FastenerInput,
  MassPartInput,
  MotionInput,
  ScreenInput,
} from '../src/studio-design/checks.ts';

const auth = {holderId: 'designer', lockToken: 'edit-lock'};

function definition(): FeatureDefinition {
  return {
    id: 'screen-mark',
    parameters: {
      offsetM: {
        unit: 'm',
        min: 0,
        max: 2,
        explanation: '夹具长度，单位 m。只用于生成 G1 版本身份，不参与质量、间隙或气动推算。',
      },
    },
  };
}

function lockedDoc(offset = 0.2) {
  return acquireLock(createBaseline({
    originalId: 'screen-original-1',
    label: 'baseline',
    definitions: [definition()],
    features: [{
      featureId: 'mark-1',
      partId: 'fixture',
      definitionId: 'screen-mark',
      parameters: {offsetM: {value: offset, unit: 'm'}},
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '检查夹具。'},
  }), auth.holderId, auth.lockToken);
}

function revision(offset = 0.2): DesignRevision {
  return headRevision(lockedDoc(offset));
}

function solid(current: DesignRevision, patch: Partial<MassPartInput> = {}): MassPartInput {
  return {
    partId: 'panel-1',
    materialId: 'alum',
    volumeKind: 'solid-material',
    volumeM3: '0.001',
    volumeUnit: 'm3',
    volumeUncertaintyM3: null,
    densityKgPerM3: '2700',
    densityUnit: 'kg/m3',
    densityUncertaintyKgPerM3: null,
    source: 'assumed',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
    ...patch,
  };
}

function fastener(current: DesignRevision, massKg = '0.3', patch: Partial<Extract<FastenerInput, {present: true}>> = {}): FastenerInput {
  return {
    present: true,
    massKg,
    massUnit: 'kg',
    uncertaintyKg: null,
    source: 'assumed',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
    ...patch,
  };
}

function bound(current: DesignRevision, documentId: string) {
  return {documentId, revisionId: current.revisionId, contentIdentity: current.contentIdentity, source: 'measured' as const};
}

function tailgate(current: DesignRevision, clearanceM = '0.02'): MotionInput {
  return {
    kind: 'tailgate',
    hingeTrajectory: bound(current, 'hinge-1'),
    interferenceEnvelope: bound(current, 'envelope-1'),
    clearanceM,
    clearanceUnit: 'm',
    clearanceUncertaintyM: null,
    source: 'measured',
  };
}

function aero(current: DesignRevision, cdaM2 = '0.62', conditionId = 'cond-1'): AeroInput {
  return {
    kind: 'same-configuration',
    conditionId,
    cdaM2,
    cdaUnit: 'm2',
    cdaUncertaintyM2: null,
    source: 'estimated',
    revisionId: current.revisionId,
    contentIdentity: current.contentIdentity,
  };
}

function inputOf(current: DesignRevision, patch: Partial<ScreenInput> = {}): ScreenInput {
  return {
    conditionId: 'cond-1',
    parts: [solid(current)],
    fasteners: fastener(current),
    motion: {kind: 'absent'},
    aero: {kind: 'absent'},
    ...patch,
  };
}

function full(current: DesignRevision, patch: Partial<ScreenInput> = {}): ScreenInput {
  return inputOf(current, {motion: tailgate(current), aero: aero(current), ...patch});
}

function rebind(input: ScreenInput, current: DesignRevision): ScreenInput {
  const parts = input.parts.map(part => ({...part, revisionId: current.revisionId, contentIdentity: current.contentIdentity}));
  const fasteners = input.fasteners.present
    ? {...input.fasteners, revisionId: current.revisionId, contentIdentity: current.contentIdentity}
    : input.fasteners;
  let motion = input.motion;
  if (motion.kind === 'tailgate') {
    motion = {
      ...motion,
      hingeTrajectory: motion.hingeTrajectory ? {...motion.hingeTrajectory, revisionId: current.revisionId, contentIdentity: current.contentIdentity} : null,
      interferenceEnvelope: motion.interferenceEnvelope ? {...motion.interferenceEnvelope, revisionId: current.revisionId, contentIdentity: current.contentIdentity} : null,
    };
  }
  let aeroInput = input.aero;
  if (aeroInput.kind === 'same-configuration') {
    aeroInput = {...aeroInput, revisionId: current.revisionId, contentIdentity: current.contentIdentity};
  }
  return {...input, parts, fasteners, motion, aero: aeroInput};
}

function saved(report: ChecksReport): string {
  return JSON.stringify(report);
}

test('exact decimals hit 3 kg where binary float does not', () => {
  assert.equal(MASS_LIMIT_KG, '3');
  assert.equal(exactMassKg('0.001', '2700', '0.3'), '3');
  assert.equal(exactMassKg('0.001', '2700', '0'), '2.7');
  assert.equal(exactMassKg('0.1', '29', '0.1'), '3');
  assert.equal(exactMassKg('0.1', '0.2', '0'), '0.02');
  assert.equal(exactMassKg('0.0004', '2700', '0'), '1.08');
  assert.equal(exactMassKg('1e-3', '2700', '0.3'), null);
  assert.equal(exactMassKg('NaN', '2700', '0.3'), null);
  const binaryBoundary = Number('0.1') * Number('29') + Number('0.1');
  assert.equal(binaryBoundary <= 3, false);
  assert.equal(Object.is(0.1 * 0.2, 0.02), false);
  assert.equal(formatDisplayDecimal('3.004', 2), '3.00');
  assert.equal(formatDisplayDecimal('2.996', 2), '3.00');
  assert.equal(formatDisplayDecimal('3', 2), '3.00');
  assert.equal(formatDisplayDecimal('2.9', 2), '2.90');
});

test('0.001 m3 × 2700 kg/m3 + 0.3 kg is exactly 3 kg and meets the limit', () => {
  const current = revision();
  assert.match(current.revisionId, /^[0-9a-f]{64}$/);
  assert.match(current.contentIdentity, /^[0-9a-f]{64}$/);
  const report = screenRevision(current, inputOf(current));
  const mass = checkFields(report.current.mass);
  const decision = checkFields(report.current.massConstraint);
  assert.equal(report.schema, 'studio-design-checks-1');
  assert.equal(report.scientificStatus, 'unvalidated');
  assert.equal(report.massLimitKg, '3');
  assert.equal(report.massLimitComparison, '<=');
  assert.equal(report.revisionId, current.revisionId);
  assert.equal(report.contentIdentity, current.contentIdentity);
  assert.equal(mass.status, 'computable');
  assert.equal(mass.number, '3');
  assert.equal(mass.unit, 'kg');
  assert.equal(mass.invalidationReason, null);
  assert.equal(mass.basis.uncertainty?.low, '3');
  assert.equal(mass.basis.uncertainty?.high, '3');
  assert.equal(mass.basis.uncertainty?.unit, 'kg');
  assert.match(mass.basis.simplification, /外包络/);
  assert.match(mass.basis.simplification, /展示壳面/);
  assert.match(mass.basis.simplification, /≤ 3 kg/);
  assert.equal(mass.basis.scientificStatus, 'unvalidated');
  assert.deepEqual(mass.basis.units, ['m3', 'kg/m3', 'kg']);
  assert.equal(mass.basis.sources.some(item => item.role === 'fastener' && item.source === 'assumed'), true);
  assert.equal(decision.status, 'met');
  assert.equal(decision.number, '3');
  assert.equal(decision.unit, 'kg');
  assert.equal(decision.invalidationReason, null);
  assert.equal(decision.basis.sources.some(item => item.role === 'limit' && item.detail.includes('3 kg')), true);
  assert.equal(report.current.tailgateClearance.status, 'unknown');
  assert.equal(report.current.tailgateClearance.number, null);
  assert.equal(report.current.aero.status, 'unknown');
  assert.equal(report.current.aero.number, null);
  assert.equal(report.current.aero.requiredEvidence.includes(REQUIRED_EVIDENCE.sameConfigurationAero), true);
});

test('below, equal, and above the limit stay on the exact value', () => {
  const current = revision();
  const below = screenRevision(current, inputOf(current, {fasteners: fastener(current, '0.2')}));
  const equal = screenRevision(current, inputOf(current));
  const above = screenRevision(current, inputOf(current, {fasteners: fastener(current, '0.4')}));
  assert.equal(below.current.mass.number, '2.9');
  assert.equal(below.current.massConstraint.status, 'met');
  assert.equal(equal.current.mass.number, '3');
  assert.equal(equal.current.massConstraint.status, 'met');
  assert.equal(above.current.mass.number, '3.1');
  assert.equal(above.current.massConstraint.status, 'not-met');
  assert.equal(above.current.massConstraint.number, '3.1');
});

test('display rounding to 3.00 does not change the decision', () => {
  const current = revision();
  const over = screenRevision(current, inputOf(current, {fasteners: fastener(current, '0.304')}));
  const under = screenRevision(current, inputOf(current, {fasteners: fastener(current, '0.296')}));
  assert.equal(over.current.mass.number, '3.004');
  assert.equal(under.current.mass.number, '2.996');
  assert.equal(formatDisplayDecimal(over.current.mass.number ?? '', 2), '3.00');
  assert.equal(formatDisplayDecimal(under.current.mass.number ?? '', 2), '3.00');
  assert.equal(over.current.massConstraint.status, 'not-met');
  assert.equal(under.current.massConstraint.status, 'met');
  assert.notEqual(over.current.massConstraint.status, under.current.massConstraint.status);
});

test('binary float would reject 0.1 × 29 + 0.1, and the screen still meets 3 kg', () => {
  const current = revision();
  const report = screenRevision(current, inputOf(current, {
    parts: [solid(current, {volumeM3: '0.1', densityKgPerM3: '29'})],
    fasteners: fastener(current, '0.1'),
  }));
  assert.equal(Number('0.1') * Number('29') + Number('0.1') <= 3, false);
  assert.equal(report.current.mass.number, '3');
  assert.equal(report.current.massConstraint.status, 'met');
  assert.equal(report.scientificStatus, 'unvalidated');
});

test('an uncertainty interval that crosses 3 kg stays unknown', () => {
  const current = revision();
  const crossed = screenRevision(current, inputOf(current, {
    fasteners: fastener(current, '0.3', {uncertaintyKg: {low: '0.2', high: '0.4'}}),
  }));
  assert.equal(crossed.current.mass.status, 'computable');
  assert.equal(crossed.current.mass.number, '3');
  assert.equal(crossed.current.mass.basis.uncertainty?.low, '2.9');
  assert.equal(crossed.current.mass.basis.uncertainty?.high, '3.1');
  assert.equal(crossed.current.massConstraint.status, 'unknown');
  assert.equal(crossed.current.massConstraint.reasonCode, 'interval-crosses-limit');
  assert.equal(crossed.current.massConstraint.number, '3');
  assert.equal(formatDisplayDecimal('3', 2), '3.00');
  assert.notEqual(crossed.current.massConstraint.status, 'met');
  assert.equal(crossed.current.massConstraint.requiredEvidence.includes(REQUIRED_EVIDENCE.tighterMassInterval), true);

  const under = screenRevision(current, inputOf(current, {
    fasteners: fastener(current, '0.15', {uncertaintyKg: {low: '0.1', high: '0.2'}}),
  }));
  assert.equal(under.current.mass.number, '2.85');
  assert.equal(under.current.mass.basis.uncertainty?.low, '2.8');
  assert.equal(under.current.mass.basis.uncertainty?.high, '2.9');
  assert.equal(under.current.massConstraint.status, 'met');

  const over = screenRevision(current, inputOf(current, {
    fasteners: fastener(current, '0.45', {uncertaintyKg: {low: '0.4', high: '0.5'}}),
  }));
  assert.equal(over.current.mass.number, '3.15');
  assert.equal(over.current.mass.basis.uncertainty?.low, '3.1');
  assert.equal(over.current.mass.basis.uncertainty?.high, '3.2');
  assert.equal(over.current.massConstraint.status, 'not-met');
});

test('illegal numbers, missing parts, a shell, and a bounding box do not become zero', () => {
  const current = revision();
  const illegalValues = ['NaN', 'Infinity', '-0.1', '1e-3', '', '0.001 ', '1.', '.1', '00.1', '+1'];
  for (const volumeM3 of illegalValues) {
    const report = screenRevision(current, inputOf(current, {parts: [solid(current, {volumeM3})]}));
    assert.equal(report.current.mass.status, 'invalid', volumeM3);
    assert.equal(report.current.mass.number, null, volumeM3);
    assert.equal(report.current.mass.reasonCode, 'illegal-number', volumeM3);
    assert.equal(report.current.massConstraint.status, 'unknown');
    assert.equal(report.current.massConstraint.number, null);
    assert.notEqual(report.current.massConstraint.status, 'met');
  }
  const numeric = screenRevision(current, inputOf(current, {
    parts: [{...solid(current), volumeM3: 0.001} as MassPartInput],
  }));
  assert.equal(numeric.current.mass.number, null);
  assert.equal(numeric.current.mass.status, 'invalid');

  const missingFasteners = screenRevision(current, inputOf(current, {fasteners: {present: false}}));
  assert.equal(missingFasteners.current.mass.status, 'unknown');
  assert.equal(missingFasteners.current.mass.reasonCode, 'missing-fasteners');
  assert.equal(missingFasteners.current.mass.number, null);
  assert.notEqual(missingFasteners.current.mass.number, '2.7');
  assert.equal(missingFasteners.current.mass.requiredEvidence.includes(REQUIRED_EVIDENCE.fasteners), true);

  const explicitZero = screenRevision(current, inputOf(current, {fasteners: fastener(current, '0')}));
  assert.equal(explicitZero.current.mass.number, '2.7');
  assert.equal(explicitZero.current.massConstraint.status, 'met');

  const missingParts = screenRevision(current, inputOf(current, {parts: []}));
  assert.equal(missingParts.current.mass.status, 'unknown');
  assert.equal(missingParts.current.mass.reasonCode, 'missing-parts');
  assert.equal(missingParts.current.mass.number, null);

  const shell = screenRevision(current, inputOf(current, {parts: [solid(current, {volumeKind: 'display-shell'})]}));
  assert.equal(shell.current.mass.status, 'invalid');
  assert.equal(shell.current.mass.reasonCode, 'display-shell-not-solid');
  assert.equal(shell.current.mass.number, null);
  assert.notEqual(shell.current.mass.number, '3');

  const box = screenRevision(current, inputOf(current, {
    parts: [solid(current, {volumeKind: 'bounding-box', volumeM3: '0'})],
  }));
  assert.equal(box.current.mass.status, 'invalid');
  assert.equal(box.current.mass.reasonCode, 'bounding-box-not-material-volume');
  assert.equal(box.current.mass.number, null);
  assert.notEqual(box.current.mass.number, '0');
  assert.notEqual(box.current.mass.number, '0.3');

  const wrongUnit = screenRevision(current, inputOf(current, {parts: [solid(current, {volumeUnit: 'mm3'})]}));
  assert.equal(wrongUnit.current.mass.reasonCode, 'unit-mismatch');
  assert.equal(wrongUnit.current.mass.number, null);

  const unbound = screenRevision(current, inputOf(current, {parts: [solid(current, {revisionId: ''})]}));
  assert.equal(unbound.current.mass.reasonCode, 'volume-unbound');
  assert.equal(unbound.current.mass.number, null);

  const duplicate = screenRevision(current, inputOf(current, {parts: [solid(current), solid(current)]}));
  assert.equal(duplicate.current.mass.reasonCode, 'illegal-field');
  assert.equal(duplicate.current.mass.number, null);
});

test('a volume bound to another version is not used and does not erase a retained result', () => {
  const current = revision(0.2);
  const other = revision(0.4);
  assert.notEqual(current.contentIdentity, other.contentIdentity);
  const mismatched = screenRevision(current, inputOf(current, {parts: [solid(other)]}));
  assert.equal(mismatched.current.mass.status, 'invalid');
  assert.equal(mismatched.current.mass.reasonCode, 'version-mismatch');
  assert.equal(mismatched.current.mass.number, null);

  const prior = screenRevision(current, inputOf(current));
  const before = saved(prior);
  const next = screenRevision(current, inputOf(current, {parts: [solid(other)]}), prior);
  assert.equal(saved(prior), before);
  assert.equal(next.current.mass.status, 'invalid');
  assert.equal(next.current.mass.number, null);
  const retained = next.records.find(record => record.id === prior.current.mass.id);
  assert.equal(retained?.status, 'computable');
  assert.equal(retained?.disposition, 'retained');
  assert.equal(retained?.number, '3');
  assert.equal(retained?.invalidationReason, null);
  assert.equal(prior.current.mass.status, 'computable');
});

test('an input cannot rewrite the 3 kg threshold', () => {
  const current = revision();
  const report = screenRevision(current, {...inputOf(current), massLimitKg: '10'} as ScreenInput);
  assert.equal(report.massLimitKg, '3');
  assert.equal(report.current.mass.status, 'invalid');
  assert.equal(report.current.mass.reasonCode, 'illegal-field');
  assert.equal(report.current.mass.number, null);
  assert.equal(report.current.massConstraint.basis.sources.some(item => item.detail.includes('3 kg')), true);
});

test('two solids sum in decimal, and part order does not change the result', () => {
  const current = revision();
  const first = solid(current, {partId: 'part-a', volumeM3: '0.0004'});
  const second = solid(current, {partId: 'part-b', volumeM3: '0.0006'});
  const forward = screenRevision(current, inputOf(current, {parts: [first, second]}));
  const reverse = screenRevision(current, inputOf(current, {parts: [second, first]}), forward);
  assert.equal(forward.current.mass.number, '3');
  assert.equal(forward.current.massConstraint.status, 'met');
  assert.equal(reverse.current.mass, forward.current.mass);
});

test('tailgate clearance stays unknown until both same-version evidences exist', () => {
  const current = revision();
  const absent = screenRevision(current, inputOf(current));
  assert.equal(absent.current.tailgateClearance.status, 'unknown');
  assert.equal(absent.current.tailgateClearance.reasonCode, 'missing-tailgate-evidence');
  assert.equal(absent.current.tailgateClearance.requiredEvidence.includes(REQUIRED_EVIDENCE.hingeTrajectory), true);
  assert.equal(absent.current.tailgateClearance.requiredEvidence.includes(REQUIRED_EVIDENCE.interferenceEnvelope), true);
  assert.match(absent.current.tailgateClearance.basis.simplification, /机盖/);

  const noHinge = screenRevision(current, inputOf(current, {
    motion: {...tailgate(current), hingeTrajectory: null},
  }));
  assert.equal(noHinge.current.tailgateClearance.reasonCode, 'missing-hinge-trajectory');
  assert.equal(noHinge.current.tailgateClearance.number, null);
  assert.equal(noHinge.current.mass.number, '3');

  const noEnvelope = screenRevision(current, inputOf(current, {
    motion: {...tailgate(current), interferenceEnvelope: null},
  }));
  assert.equal(noEnvelope.current.tailgateClearance.reasonCode, 'missing-interference-envelope');
  assert.equal(noEnvelope.current.tailgateClearance.number, null);

  const hood = screenRevision(current, inputOf(current, {
    motion: {kind: 'hood-animation', animationId: 'hood-1', clearanceM: '0.01'} as MotionInput,
  }));
  assert.equal(hood.current.tailgateClearance.status, 'unknown');
  assert.equal(hood.current.tailgateClearance.reasonCode, 'hood-animation-is-not-tailgate');
  assert.equal(hood.current.tailgateClearance.number, null);
  assert.equal(JSON.stringify(hood.current.tailgateClearance).includes('0.01'), false);

  const known = screenRevision(current, inputOf(current, {motion: tailgate(current, '0.02')}));
  assert.equal(known.current.tailgateClearance.status, 'known');
  assert.equal(known.current.tailgateClearance.number, '0.02');
  assert.equal(known.current.tailgateClearance.unit, 'm');
  assert.equal(known.current.tailgateClearance.basis.sources.map(item => item.role).join(','), 'hinge-trajectory,interference-envelope');
});

test('aero evidence is not inferred from lip shape or from another condition', () => {
  const current = revision();
  const missing = screenRevision(current, inputOf(current));
  assert.equal(missing.current.aero.status, 'unknown');
  assert.equal(missing.current.aero.reasonCode, 'missing-aero-basis');
  assert.equal(missing.current.aero.number, null);

  const lip = screenRevision(current, inputOf(current, {
    aero: {kind: 'lip-shape', cdaM2: '0.99', heightM: '0.04', spanM: '1.2'} as AeroInput,
  }));
  assert.equal(lip.current.aero.status, 'unknown');
  assert.equal(lip.current.aero.reasonCode, 'lip-shape-is-not-cda');
  assert.equal(lip.current.aero.number, null);
  assert.equal(JSON.stringify(lip.current.aero).includes('0.99'), false);
  assert.equal(JSON.stringify(lip.current.aero).includes('0.04'), false);
  assert.equal(lip.current.mass.number, '3');
  assert.match(lip.current.aero.basis.simplification, /CdA/);

  const other = screenRevision(current, inputOf(current, {aero: aero(current, '0.62', 'cond-9')}));
  assert.equal(other.current.aero.status, 'unknown');
  assert.equal(other.current.aero.reasonCode, 'aero-configuration-mismatch');
  assert.equal(other.current.aero.number, null);

  const known = screenRevision(current, inputOf(current, {aero: aero(current)}));
  assert.equal(known.current.aero.status, 'known');
  assert.equal(known.current.aero.number, '0.62');
  assert.equal(known.current.aero.unit, 'm2');
  assert.match(known.current.aero.basis.sources[0]?.detail ?? '', /不是由尾唇外形推算/);
});

test('a bad mass channel does not blank a known clearance or aero result', () => {
  const current = revision();
  const report = screenRevision(current, full(current, {
    parts: [solid(current, {volumeKind: 'display-shell'})],
  }));
  assert.equal(report.current.mass.number, null);
  assert.equal(report.current.massConstraint.status, 'unknown');
  assert.equal(report.current.tailgateClearance.status, 'known');
  assert.equal(report.current.tailgateClearance.number, '0.02');
  assert.equal(report.current.aero.status, 'known');
  assert.equal(report.current.aero.number, '0.62');
});

test('material, volume, fastener, and source changes stale only the mass results', () => {
  const current = revision();
  const prior = screenRevision(current, full(current));
  const before = saved(prior);

  const material = screenRevision(current, full(current, {
    parts: [solid(current, {densityKgPerM3: '1000'})],
  }), prior);
  assert.equal(saved(prior), before);
  assert.equal(material.current.mass.number, '1.3');
  assert.equal(material.current.massConstraint.status, 'met');
  assert.equal(material.records.find(record => record.id === prior.current.mass.id)?.status, 'stale');
  assert.equal(material.records.find(record => record.id === prior.current.mass.id)?.invalidationCode, 'material-changed');
  assert.equal(material.records.find(record => record.id === prior.current.mass.id)?.number, '3');
  assert.match(material.records.find(record => record.id === prior.current.mass.id)?.invalidationReason ?? '', /材料/);
  assert.equal(material.records.find(record => record.id === prior.current.massConstraint.id)?.invalidationCode, 'material-changed');
  assert.equal(material.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(material.current.aero, prior.current.aero);

  const volume = screenRevision(current, full(current, {
    parts: [solid(current, {volumeM3: '0.002'})],
  }), prior);
  assert.equal(volume.current.mass.number, '5.7');
  assert.equal(volume.current.massConstraint.status, 'not-met');
  assert.equal(volume.records.find(record => record.id === prior.current.mass.id)?.invalidationCode, 'volume-changed');
  assert.equal(volume.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(volume.current.aero, prior.current.aero);

  const fastenersChanged = screenRevision(current, full(current, {fasteners: fastener(current, '0.4')}), prior);
  assert.equal(fastenersChanged.current.mass.number, '3.1');
  assert.equal(fastenersChanged.records.find(record => record.id === prior.current.mass.id)?.invalidationCode, 'fastener-changed');
  assert.equal(fastenersChanged.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(fastenersChanged.current.aero, prior.current.aero);

  const source = screenRevision(current, full(current, {
    fasteners: fastener(current, '0.3', {source: 'measured'}),
  }), prior);
  assert.equal(source.current.mass.number, '3');
  assert.equal(source.records.find(record => record.id === prior.current.mass.id)?.invalidationCode, 'source-changed');
  assert.equal(source.records.find(record => record.id === prior.current.massConstraint.id)?.invalidationCode, 'source-changed');
  assert.equal(source.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(source.current.aero, prior.current.aero);

  const clearanceSource = screenRevision(current, full(current, {
    motion: {...tailgate(current), source: 'calibrated'},
  }), prior);
  assert.equal(clearanceSource.current.mass, prior.current.mass);
  assert.equal(clearanceSource.current.massConstraint, prior.current.massConstraint);
  assert.equal(clearanceSource.current.aero, prior.current.aero);
  assert.equal(clearanceSource.records.find(record => record.id === prior.current.tailgateClearance.id)?.invalidationCode, 'source-changed');
  assert.equal(clearanceSource.current.tailgateClearance.number, '0.02');

  const removed = screenRevision(current, full(current, {fasteners: {present: false}}), prior);
  assert.equal(removed.current.mass.status, 'unknown');
  assert.equal(removed.current.mass.number, null);
  assert.equal(removed.records.find(record => record.id === prior.current.mass.id)?.status, 'stale');
  assert.equal(removed.records.find(record => record.id === prior.current.mass.id)?.invalidationCode, 'evidence-removed');
  assert.equal(removed.records.find(record => record.id === prior.current.mass.id)?.number, '3');
  assert.equal(removed.current.tailgateClearance, prior.current.tailgateClearance);
});

test('condition, hood motion, and lip shape stale only their own evidence', () => {
  const current = revision();
  const prior = screenRevision(current, full(current));

  const condition = screenRevision(current, full(current, {conditionId: 'cond-2'}), prior);
  assert.equal(condition.current.mass, prior.current.mass);
  assert.equal(condition.current.massConstraint, prior.current.massConstraint);
  assert.equal(condition.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(condition.current.aero.number, null);
  assert.equal(condition.current.aero.status, 'unknown');
  assert.equal(condition.records.find(record => record.id === prior.current.aero.id)?.invalidationCode, 'condition-changed');
  assert.equal(condition.records.find(record => record.id === prior.current.aero.id)?.number, '0.62');

  const hood = screenRevision(current, full(current, {
    motion: {kind: 'hood-animation', animationId: 'hood-1'} as MotionInput,
  }), prior);
  assert.equal(hood.current.mass, prior.current.mass);
  assert.equal(hood.current.aero, prior.current.aero);
  assert.equal(hood.current.tailgateClearance.status, 'unknown');
  assert.equal(hood.current.tailgateClearance.reasonCode, 'hood-animation-is-not-tailgate');
  assert.equal(hood.current.tailgateClearance.number, null);
  assert.equal(hood.records.find(record => record.id === prior.current.tailgateClearance.id)?.invalidationCode, 'evidence-removed');
  assert.equal(hood.records.find(record => record.id === prior.current.tailgateClearance.id)?.number, '0.02');

  const lip = screenRevision(current, full(current, {
    aero: {kind: 'lip-shape', heightM: '0.04'} as AeroInput,
  }), prior);
  assert.equal(lip.current.mass, prior.current.mass);
  assert.equal(lip.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(lip.current.aero.number, null);
  assert.equal(lip.current.aero.reasonCode, 'lip-shape-is-not-cda');
  assert.equal(lip.records.find(record => record.id === prior.current.aero.id)?.invalidationCode, 'evidence-removed');
  assert.equal(lip.records.find(record => record.id === prior.current.aero.id)?.number, '0.62');
  assert.equal(JSON.stringify(lip.current.aero).includes('0.04'), false);
});

test('a geometry change stales every bound result and keeps the old numbers', () => {
  const doc = lockedDoc(0.2);
  const before = headRevision(doc);
  const prior = screenRevision(before, full(before));
  const edited = apply(doc, {
    baseRevisionId: before.revisionId,
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'Grown',
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: '改变夹具长度。'},
    edits: [{featureId: 'mark-1', parameter: 'offsetM', value: 0.4, unit: 'm'}],
  });
  const after = headRevision(edited);
  assert.notEqual(after.contentIdentity, before.contentIdentity);
  const next = screenRevision(after, rebind(full(before, {
    parts: [solid(before, {volumeM3: '0.002'})],
  }), after), prior);
  assert.equal(next.current.mass.number, '5.7');
  assert.equal(next.current.massConstraint.status, 'not-met');
  for (const previous of [prior.current.mass, prior.current.massConstraint, prior.current.tailgateClearance, prior.current.aero]) {
    const stale = next.records.find(record => record.id === previous.id);
    assert.equal(stale?.status, 'stale');
    assert.equal(stale?.invalidationCode, 'geometry-changed');
    assert.equal(stale?.number, previous.number);
    assert.match(stale?.invalidationReason ?? '', /几何/);
  }
  assert.equal(next.current.tailgateClearance.status, 'known');
  assert.equal(next.current.aero.number, '0.62');
  assert.equal(prior.current.mass.status, 'computable');
});

test('camera, color, label, and a view change do not change physical results', () => {
  const doc = lockedDoc();
  const before = headRevision(doc);
  const prior = screenRevision(before, full(before));
  const viewed = setView(doc, {
    camera: {x: 4, y: -6, z: 1.5, targetX: 0, targetY: 0, targetZ: 0.8},
    hoverFeatureId: 'mark-1',
  });
  assert.equal(headRevision(viewed).revisionId, before.revisionId);
  assert.equal(headContentIdentity(viewed), before.contentIdentity);
  const again = screenRevision(headRevision(viewed), {
    ...full(before),
    presentation: {camera: {x: 9, y: 1, z: 1}, color: 'red', label: 'pretty'},
  }, prior);
  assert.equal(again.current.mass, prior.current.mass);
  assert.equal(again.current.massConstraint, prior.current.massConstraint);
  assert.equal(again.current.tailgateClearance, prior.current.tailgateClearance);
  assert.equal(again.current.aero, prior.current.aero);
  assert.equal(again.records.length, prior.records.length);

  const labeled = apply(viewed, {
    baseRevisionId: before.revisionId,
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'LabelOnly',
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: '只改标签。'},
    edits: [{featureId: 'mark-1', parameter: 'offsetM', value: 0.2, unit: 'm'}],
  });
  const after = headRevision(labeled);
  assert.equal(after.contentIdentity, before.contentIdentity);
  assert.notEqual(after.revisionId, before.revisionId);
  const moved = screenRevision(after, rebind(full(before), after), prior);
  assert.equal(moved.current.mass.number, prior.current.mass.number);
  assert.equal(moved.current.massConstraint.status, 'met');
  assert.equal(moved.current.tailgateClearance.number, '0.02');
  assert.equal(moved.current.aero.number, '0.62');
  assert.equal(moved.records.some(record => record.status === 'stale'), false);
  assert.equal(moved.current.mass.basis.revisionId, after.revisionId);
  assert.equal(moved.current.mass.invalidationReason, null);
  const retained = moved.records.find(record => record.id === prior.current.mass.id);
  assert.equal(retained?.status, 'computable');
  assert.equal(retained?.disposition, 'retained');
  assert.equal(retained?.number, '3');
  assert.equal(retained?.invalidationReason, null);
});

test('a lip edit does not carry the old mass forward or invent CdA', () => {
  const doc = acquireLock(createBaseline({
    originalId: 'original-sculpted-fastback-display-v1',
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
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '尾唇夹具，不提供质量。'},
  }), auth.holderId, auth.lockToken);
  const before = headRevision(doc);
  const prior = screenRevision(before, {
    ...inputOf(before),
    aero: {kind: 'lip-shape'} as AeroInput,
  });
  assert.equal(prior.current.mass.number, '3');
  assert.equal(prior.current.aero.number, null);
  assert.equal(prior.current.aero.reasonCode, 'lip-shape-is-not-cda');
  const edited = apply(doc, {
    baseRevisionId: before.revisionId,
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'Higher',
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: '只改唇高。'},
    edits: [{featureId: 'rear-lip-1', parameter: 'heightM', value: 0.025, unit: 'm'}],
  });
  const after = headRevision(edited);
  assert.notEqual(after.contentIdentity, before.contentIdentity);
  const carried = screenRevision(after, {
    ...inputOf(before),
    aero: {kind: 'lip-shape', heightM: '0.025'} as AeroInput,
  }, prior);
  assert.equal(carried.current.mass.status, 'invalid');
  assert.equal(carried.current.mass.reasonCode, 'version-mismatch');
  assert.equal(carried.current.mass.number, null);
  assert.equal(carried.records.find(record => record.id === prior.current.mass.id)?.status, 'stale');
  assert.equal(carried.records.find(record => record.id === prior.current.mass.id)?.number, '3');
  assert.equal(carried.records.find(record => record.id === prior.current.mass.id)?.invalidationCode, 'geometry-changed');
  assert.equal(carried.current.aero.number, null);
  assert.equal(carried.current.aero.reasonCode, 'lip-shape-is-not-cda');
  assert.equal(JSON.stringify(carried.current.aero).includes('0.025'), false);
  assert.equal(carried.scientificStatus, 'unvalidated');
});

test('the check module stays off the renderer, the solver, and the lip parameters', () => {
  const checks = readFileSync(new URL('../src/studio-design/checks.ts', import.meta.url), 'utf8');
  const decimal = readFileSync(new URL('../src/studio-design/checks-decimal.ts', import.meta.url), 'utf8');
  for (const source of [checks, decimal]) {
    for (const word of ['from \'three\'', 'studio-session', 'solver-worker', 'renderer.ts', 'revision-lip', 'parseFloat', 'toFixed', 'Number(']) {
      assert.equal(source.includes(word), false, word);
    }
  }
  assert.equal(checks.includes('./revision.ts'), true);
  assert.equal(checks.includes('.features'), false);
  assert.equal(checks.includes('heightM'), false);
  assert.equal(decimal.includes('<= 3') || checks.includes('≤ 3') || checks.includes('high ≤ 3'), true);
});
