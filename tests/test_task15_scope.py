"""The recovered Task15 rows are review data, never native acceptance proof."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from tools import task15_scope


class Task15ScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(__file__).resolve().parents[1]
        cls.fixture = json.loads((cls.root / task15_scope.FIXTURE).read_bytes())
        cls.contract = json.loads((cls.root / task15_scope.CONTRACT).read_bytes())

    def test_actual_evidence_matches_all_frozen_task15_fields(self) -> None:
        report = task15_scope.inspect(self.root)
        self.assertEqual(report['counts'], {'rows': 157, 'rejectionDomains': 376, 'totalSlots': 533})
        self.assertEqual(report['status'], 'derived_review_only')
        self.assertFalse(report['acceptanceAuthority'])
        self.assertFalse(report['runtimeEvidence'])
        self.assertEqual(report['scientificStatus'], 'unvalidated')
        self.assertEqual(report['provenance']['fixture']['sha256'], task15_scope.FIXTURE_SHA256)
        self.assertEqual(report['provenance']['fixtureGenerator']['sha256'], task15_scope.GENERATOR_SHA256)
        self.assertTrue(all(item['status'] in {'not_delivered', 'present_unverified'}
                            for item in report['provenance']['originalInputs'].values()))
        self.assertEqual(len(report['rows']), 157)

    def test_changed_feature_source_or_numeric_type_is_rejected(self) -> None:
        for field in ('feature', 'source', 'numeric_type'):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.contract)
                row = next(row for row in changed['rows'] if 15 in row['tasks'])
                if field == 'feature':
                    row['feature'] += ' changed'
                elif field == 'source':
                    row['source']['anchor'] += ' changed'
                else:
                    row['source']['line'] = float(row['source']['line'])
                with self.assertRaisesRegex(task15_scope.ScopeError, 'field differs'):
                    task15_scope.derive_rows(self.fixture, changed)

    def test_reordered_removed_or_duplicated_rows_are_rejected(self) -> None:
        for mutation in ('reorder', 'remove', 'duplicate'):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(self.contract)
                indexes = [index for index, row in enumerate(changed['rows']) if 15 in row['tasks']]
                if mutation == 'reorder':
                    first, second = indexes[:2]
                    changed['rows'][first], changed['rows'][second] = changed['rows'][second], changed['rows'][first]
                elif mutation == 'remove':
                    changed['rows'][indexes[0]]['tasks'].remove(15)
                else:
                    changed['rows'].append(copy.deepcopy(changed['rows'][indexes[0]]))
                with self.assertRaises(task15_scope.ScopeError):
                    task15_scope.derive_rows(self.fixture, changed)

    def test_changed_domains_and_duplicate_fixture_domains_are_rejected(self) -> None:
        changed = copy.deepcopy(self.contract)
        row = next(row for row in changed['rows'] if 15 in row['tasks'])
        row['rejectionDomains'][0] = 'invented-domain'
        with self.assertRaisesRegex(task15_scope.ScopeError, 'field differs'):
            task15_scope.derive_rows(self.fixture, changed)
        fixture = copy.deepcopy(self.fixture)
        row = fixture['scope']['rows'][0]
        row['rejectionDomains'][0] = row['rejectionDomains'][-1]
        with self.assertRaisesRegex(task15_scope.ScopeError, 'rejectionDomains'):
            task15_scope.derive_rows(fixture, self.contract)

    def test_pinned_input_hash_and_duplicate_json_keys_are_enforced(self) -> None:
        with self.assertRaisesRegex(task15_scope.ScopeError, 'hash mismatch'):
            task15_scope._read(self.root, task15_scope.FIXTURE, '0' * 64)
        with self.assertRaisesRegex(task15_scope.ScopeError, 'duplicate JSON key'):
            task15_scope._json(b'{"row":1,"row":2}', 'fixture')
        for value in (b'NaN', b'Infinity', b'1e309', b'-1e309'):
            with self.subTest(value=value), self.assertRaisesRegex(task15_scope.ScopeError, 'non-finite JSON'):
                task15_scope._json(b'{"value":' + value + b'}', 'fixture')

    def test_review_copy_cannot_replace_checkout_evidence_or_existing_files(self) -> None:
        scope = task15_scope.inspect(self.root)
        with self.assertRaisesRegex(task15_scope.ScopeError, 'outside the checkout'):
            task15_scope.write_review_copy(self.root, self.root / task15_scope.ORIGINAL_SCOPE, scope)
        with tempfile.TemporaryDirectory(prefix='task15-scope-') as directory:
            output = Path(directory) / 'derived-review.json'
            task15_scope.write_review_copy(self.root, output, scope)
            self.assertEqual(json.loads(output.read_bytes()), scope)
            with self.assertRaises(FileExistsError):
                task15_scope.write_review_copy(self.root, output, scope)

    def test_matrix_preflight_screens_both_files_without_granting_authority(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task15-matrix-inputs-') as directory:
            root, scope, inventory = self.matrix_fixture(Path(directory))
            recorded = self.recorded(root)
            result = task15_scope.screen_original_inputs(root, recorded)
            self.assertEqual(result['domainScope']['sha256'], recorded['domainScope'])
            self.assertEqual(result['taskInventory']['sha256'], recorded['taskInventory'])
            self.assertNotIn('acceptanceAuthority', result)
            self.assertNotIn('runtimeAuthorized', result)
            self.assertEqual(len(scope['rows']), 157)
            self.assertEqual(len(inventory['rows15']), 157)

    def test_recorded_original_identities_come_from_the_handoff_registration(self) -> None:
        card = self.root / 'codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104'
        registration = json.loads((card / 'matrix-identities.json').read_bytes())
        by_path = {Path(row['restoreRelativePath']): row for row in registration['files']}
        for name, relative in (('domainScope', task15_scope.ORIGINAL_SCOPE),
                               ('taskInventory', task15_scope.ORIGINAL_INVENTORY)):
            row = by_path[relative]
            self.assertEqual(task15_scope.ORIGINAL_SHA256[name], row['sha256'])
            copy_bytes = (self.root / row['repositoryPath']).read_bytes()
            self.assertEqual(hashlib.sha256(copy_bytes).hexdigest(), row['sha256'])
            self.assertEqual(len(copy_bytes), row['bytes'])

    def test_rebuilt_untagged_matrices_need_an_independent_original_identity(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task15-matrix-inputs-') as directory:
            root, _, _ = self.matrix_fixture(Path(directory))
            with self.assertRaisesRegex(task15_scope.ScopeError, 'identity mismatch'):
                task15_scope.screen_original_inputs(root)
            with self.assertRaisesRegex(task15_scope.ScopeError, 'identity missing'):
                task15_scope.screen_original_inputs(root, {'domainScope': None, 'taskInventory': None})
            wrong = self.recorded(root)
            wrong['taskInventory'] = '0' * 64
            with self.assertRaisesRegex(task15_scope.ScopeError, 'identity mismatch: taskInventory'):
                task15_scope.screen_original_inputs(root, wrong)
            with self.assertRaisesRegex(task15_scope.ScopeError, 'identity missing: domainScope'):
                task15_scope.screen_original_inputs(root, {'domainScope': 'ABC', 'taskInventory': wrong['domainScope']})

    @staticmethod
    def recorded(root: Path) -> dict[str, str]:
        return {
            'domainScope': task15_scope._read(root, task15_scope.ORIGINAL_SCOPE)[1]['sha256'],
            'taskInventory': task15_scope._read(root, task15_scope.ORIGINAL_INVENTORY)[1]['sha256'],
        }

    def test_matrix_preflight_refuses_missing_or_derived_inputs(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task15-matrix-inputs-') as directory:
            root, scope, _ = self.matrix_fixture(Path(directory))
            (root / task15_scope.ORIGINAL_INVENTORY).unlink()
            with self.assertRaises(OSError):
                task15_scope.screen_original_inputs(root)
            self.write_matrix(root, task15_scope.ORIGINAL_INVENTORY, {'rows15': scope['rows']})
            scope.update(status='derived_review_only', acceptanceAuthority=False, runtimeEvidence=False)
            self.write_matrix(root, task15_scope.ORIGINAL_SCOPE, scope)
            with self.assertRaisesRegex(task15_scope.ScopeError, 'review-only'):
                task15_scope.screen_original_inputs(root)

    def test_matrix_preflight_refuses_drift_duplicates_and_cross_file_mismatch(self) -> None:
        for mutation in ('scope', 'duplicate', 'missing', 'feature', 'source'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory(prefix='task15-matrix-inputs-') as directory:
                root, scope, inventory = self.matrix_fixture(Path(directory))
                if mutation == 'scope':
                    scope['rows'][0]['rejectionDomains'][0] = 'invented-domain'
                elif mutation == 'duplicate':
                    inventory['rows15'][1] = copy.deepcopy(inventory['rows15'][0])
                elif mutation == 'missing':
                    inventory['rows15'].pop()
                elif mutation == 'feature':
                    inventory['rows15'][0]['feature'] += ' changed'
                else:
                    inventory['rows15'][0]['source']['anchor'] += ' changed'
                self.write_matrix(root, task15_scope.ORIGINAL_SCOPE, scope)
                self.write_matrix(root, task15_scope.ORIGINAL_INVENTORY, inventory)
                with self.assertRaises(task15_scope.ScopeError):
                    task15_scope.screen_original_inputs(root)

    @staticmethod
    def write_matrix(root: Path, relative: Path, value: dict) -> None:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, ensure_ascii=True), encoding='utf-8')

    def matrix_fixture(self, root: Path) -> tuple[Path, dict, dict]:
        for relative in (task15_scope.FIXTURE, task15_scope.CONTRACT):
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.root / relative, target)
        scope = {'rows': copy.deepcopy(self.fixture['scope']['rows'])}
        inventory = {'rows15': [{key: copy.deepcopy(row[key]) for key in ('id', 'feature', 'domain', 'source')}
                                for row in scope['rows']]}
        self.write_matrix(root, task15_scope.ORIGINAL_SCOPE, scope)
        self.write_matrix(root, task15_scope.ORIGINAL_INVENTORY, inventory)
        return root, scope, inventory


if __name__ == '__main__':
    unittest.main()
