import {readFileSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {listMissingPracticeCategories} from './studio-evaluation-scorer.mjs';

const FIXTURE_ROOT = join(dirname(fileURLToPath(import.meta.url)), '../fixtures/studio-evaluation');

function readJson(name) {
  return JSON.parse(readFileSync(join(FIXTURE_ROOT, name), 'utf8'));
}

export function fixtureRoot() {
  return FIXTURE_ROOT;
}

export function loadPackManifest() {
  return readJson('pack-manifest.json');
}

export function loadPracticeSet() {
  return readJson('practice-set.json');
}

export function loadBlindEvaluatorPack() {
  return readJson('blind-evaluator-only.json');
}

export function loadPairingPlan() {
  return readJson('pairing-plan.json');
}

export function loadHumanTrialMaterials() {
  return {
    taskSheet: readJson('human-trial-task-sheet.json'),
    observationScript: readJson('human-trial-observation-script.json'),
  };
}

export function loadRegressionMaterials() {
  return {
    checklist: readJson('regression-checklist-g11.json'),
    decisionMethod: readJson('decision-method.json'),
  };
}

export function loadValidationTracks() {
  return readJson('validation-tracks.json');
}

/** Product-facing bundle: practice and protocols only (no blind answer key). */
export function exportPublicPracticePack() {
  const practice = loadPracticeSet();
  const {pairingPlan} = loadPairingPlan();
  const human = loadHumanTrialMaterials();
  const regression = loadRegressionMaterials();
  const tracks = loadValidationTracks();
  return {
    manifest: loadPackManifest(),
    practiceItems: practice.items,
    pairingPlan,
    humanTrial: human,
    regression,
    validationTracks: tracks,
  };
}

export function validatePracticeCoverage(practice = loadPracticeSet()) {
  const missing = listMissingPracticeCategories(practice.items);
  return {ok: missing.length === 0, missingCategories: missing};
}

export function blindAnswersAbsentFromPublicPack() {
  const pub = exportPublicPracticePack();
  const blob = JSON.stringify(pub);
  const blind = loadBlindEvaluatorPack();
  for (const item of blind.items ?? []) {
    for (const token of item.answerTokens ?? []) {
      if (blob.includes(token)) return {ok: false, leakedToken: token, itemId: item.id};
    }
  }
  return {ok: true};
}