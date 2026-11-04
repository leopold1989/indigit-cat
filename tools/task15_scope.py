"""Compare the handoff's copied Task15 scope with the tracked parity contract.

The resulting scope is a derived review aid, not the missing original file and
not authority to run or accept a native UI scenario.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from typing import Any


FIXTURE = Path(
    'codex', 'tasks', 'copilot-three-qt-20261103', 'evidence', '27',
    '27f0b3d8aad6593d8392f973a89a3d0d31133c557c5605dc259987dc9e6aa181.json'
)
FIXTURE_SHA256 = '27f0b3d8aad6593d8392f973a89a3d0d31133c557c5605dc259987dc9e6aa181'
GENERATOR = Path(
    'codex', 'tasks', 'copilot-three-qt-20261103', 'evidence', '0b',
    '0b14ce880cd2a690e88d00919b5838e4ab9ab09b325784137a81f1bfda4b7b9d.mjs'
)
GENERATOR_SHA256 = '0b14ce880cd2a690e88d00919b5838e4ab9ab09b325784137a81f1bfda4b7b9d'
CONTRACT = Path('workbench', 'contracts', 'qt-parity-v1.json')
ORIGINAL_SCOPE = Path(
    '.omo', 'evidence', 'three-qt-full', 'core-20261102T065702Z', 'task-15', 'original-row-scope.json'
)
ORIGINAL_INVENTORY = Path(
    '.omo', 'ulw-execute', 'three-qt-complete-physics-platform-20261031',
    'assignments', 'tasks14-15-source-scope.json'
)
# Raw-byte identities recorded by the handoff owner in
# codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/matrix-identities.json;
# content that merely matches the copied rows is still not accepted as original.
ORIGINAL_SHA256: dict[str, str | None] = {
    'domainScope': '727e131271326012edcf06e254674455a31e62cc7afeb1964f84c40bdbc62a24',
    'taskInventory': '58f0780bedc81b6dbfe0d6f99626617373ecebfa6c8d7bc3db312195d9b58462',
}
ROW_FIELDS = frozenset({
    'id', 'feature', 'domain', 'models', 'source', 'native', 'assertions', 'rejectionDomains', 'tasks',
})


class ScopeError(ValueError):
    """A missing or inconsistent source cannot yield a recovery candidate."""


def _read(root: Path, relative: Path, expected: str | None = None) -> tuple[bytes, dict[str, Any]]:
    target = (root / relative).resolve(strict=True)
    if not target.is_relative_to(root) or not target.is_file():
        raise ScopeError(f'input is not a regular file inside the checkout: {relative}')
    raw = target.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ScopeError(f'input hash mismatch: {relative}')
    return raw, {'path': str(relative), 'bytes': len(raw), 'sha256': digest}


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ScopeError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise ScopeError(f'non-finite JSON value: {value}')


def _float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ScopeError(f'non-finite JSON value: {value}')
    return number


def _json(raw: bytes, label: str) -> Any:
    try:
        return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite, parse_float=_float)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ScopeError(f'invalid {label} JSON: {error}') from error


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _tasks(row: dict[str, Any]) -> list[int]:
    tasks = row.get('tasks')
    if (not isinstance(tasks, list) or not tasks or any(type(task) is not int for task in tasks)
            or len(tasks) != len(set(tasks))):
        raise ScopeError(f'invalid task assignment: {row.get("id")}')
    return tasks


def derive_rows(fixture: Any, contract: Any) -> list[dict[str, Any]]:
    """Require the copied original rows to match every common contract field."""
    if (not isinstance(fixture, dict) or not isinstance(fixture.get('scope'), dict)
            or not isinstance(fixture['scope'].get('rows'), list)):
        raise ScopeError('fixture scope rows are missing')
    if not isinstance(contract, dict) or not isinstance(contract.get('rows'), list):
        raise ScopeError('parity contract rows are missing')
    rows = fixture['scope']['rows']
    if len(rows) != 157 or any(not isinstance(row, dict) for row in rows):
        raise ScopeError('fixture must contain exactly 157 Task15 rows')

    original_ids: set[str] = set()
    for row in rows:
        row_id = row.get('id')
        if (set(row) != ROW_FIELDS or not isinstance(row_id, str)
                or not re.fullmatch(r'QTP-\d{4}', row_id) or row_id in original_ids):
            raise ScopeError('fixture row fields or identity are invalid')
        original_ids.add(row_id)
        if 15 not in _tasks(row):
            raise ScopeError(f'fixture row is not assigned to Task15: {row_id}')
        for field in ('models', 'rejectionDomains'):
            values = row[field]
            if (not isinstance(values, list) or not values
                    or any(not isinstance(value, str) or not value for value in values)
                    or len(values) != len(set(values))):
                raise ScopeError(f'invalid {field}: {row_id}')
    if sum(len(row['rejectionDomains']) for row in rows) != 376:
        raise ScopeError('fixture must contain exactly 376 rejection-domain obligations')

    contract_ids: set[str] = set()
    task_rows: list[dict[str, Any]] = []
    for row in contract['rows']:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or row['id'] in contract_ids:
            raise ScopeError('parity contract row identity is invalid or duplicated')
        contract_ids.add(row['id'])
        if 15 in _tasks(row):
            task_rows.append(row)
    if [row['id'] for row in task_rows] != [row['id'] for row in rows]:
        raise ScopeError('Task15 row identities or order differ from the copied scope')
    for original, current in zip(rows, task_rows, strict=True):
        for field in ROW_FIELDS:
            if field not in current or _canonical(original[field]) != _canonical(current[field]):
                raise ScopeError(f'Task15 field differs: {original["id"]} {field}')
    return rows


def screen_original_inputs(root: Path, expected: dict[str, str | None] | None = None) -> dict[str, dict[str, Any]]:
    """Screen the two historical paths against recorded original identities; not authority."""
    expected = ORIGINAL_SHA256 if expected is None else expected
    root = root.resolve(strict=True)
    scope_raw, scope_binding = _read(root, ORIGINAL_SCOPE)
    inventory_raw, inventory_binding = _read(root, ORIGINAL_INVENTORY)
    scope = _json(scope_raw, 'domain scope')
    inventory = _json(inventory_raw, 'task inventory')
    for document in (scope, inventory):
        if not isinstance(document, dict):
            raise ScopeError('matrix input must be an object')
        if (document.get('status') == 'derived_review_only'
                or document.get('acceptanceAuthority') is False
                or document.get('runtimeEvidence') is False):
            raise ScopeError('review-only matrix input cannot replace an original')
    fixture_raw, _ = _read(root, FIXTURE, FIXTURE_SHA256)
    contract_raw, _ = _read(root, CONTRACT)
    contract = _json(contract_raw, 'parity contract')
    reference = derive_rows(_json(fixture_raw, 'fixture'), contract)
    rows = derive_rows({'scope': scope}, contract)
    if _canonical(rows) != _canonical(reference):
        raise ScopeError('domain scope differs from the copied historical rows')
    assigned = inventory.get('rows15')
    if not isinstance(assigned, list) or len(assigned) != 157 or any(not isinstance(row, dict) for row in assigned):
        raise ScopeError('task inventory must contain exactly 157 Task15 rows')
    by_id = {row['id']: row for row in rows}
    seen: set[str] = set()
    for row in assigned:
        row_id = row.get('id')
        if not isinstance(row_id, str) or row_id not in by_id or row_id in seen:
            raise ScopeError('task inventory contains a missing or duplicated row identity')
        seen.add(row_id)
        for field in ('feature', 'domain', 'source'):
            if field not in row or _canonical(row[field]) != _canonical(by_id[row_id][field]):
                raise ScopeError(f'task inventory differs from domain scope: {row_id} {field}')
    for binding, relative in ((scope_binding, ORIGINAL_SCOPE), (inventory_binding, ORIGINAL_INVENTORY)):
        binding['path'] = relative.as_posix()
    result = {'domainScope': scope_binding, 'taskInventory': inventory_binding}
    for name, binding in result.items():
        digest = expected.get(name)
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ScopeError(f'handoff-recorded original identity missing: {name}')
        if binding['sha256'] != digest:
            raise ScopeError(f'original identity mismatch: {name}')
    return result


def inspect(root: Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    fixture_raw, fixture = _read(root, FIXTURE, FIXTURE_SHA256)
    _, generator = _read(root, GENERATOR, GENERATOR_SHA256)
    contract_raw, contract = _read(root, CONTRACT)
    rows = derive_rows(_json(fixture_raw, 'fixture'), _json(contract_raw, 'parity contract'))
    originals = {}
    for name, relative in (('domainScope', ORIGINAL_SCOPE), ('taskInventory', ORIGINAL_INVENTORY)):
        originals[name] = {
            'path': str(relative),
            'status': 'present_unverified' if (root / relative).is_file() else 'not_delivered',
        }
    return {
        'schema': 'task15-derived-scope-review-1',
        'status': 'derived_review_only',
        'acceptanceAuthority': False,
        'runtimeEvidence': False,
        'scientificStatus': 'unvalidated',
        'provenance': {
            'fixture': fixture,
            'fixtureGenerator': generator,
            'parityContract': contract,
            'originalInputs': originals,
            'qualification': 'Embedded pure-test copy, compared with the tracked contract; not original file bytes or a native UI observation.',
        },
        'counts': {'rows': len(rows), 'rejectionDomains': 376, 'totalSlots': 533},
        'rows': rows,
    }


def write_review_copy(root: Path, output: Path, scope: dict[str, Any]) -> None:
    root = root.resolve(strict=True)
    target = output.resolve()
    if target.is_relative_to(root):
        raise ScopeError('derived review copy must be outside the checkout and its original evidence paths')
    with target.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(scope, stream, ensure_ascii=True, indent=2, allow_nan=False)
        stream.write('\n')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, help='new derived review copy outside the checkout')
    args = parser.parse_args(argv)
    try:
        scope = inspect(args.root)
        if args.output is not None:
            write_review_copy(args.root, args.output, scope)
        summary = {key: value for key, value in scope.items() if key != 'rows'}
        if args.output is not None:
            summary['reviewCopy'] = str(args.output.resolve())
        print(json.dumps(summary, ensure_ascii=True))
    except (ScopeError, OSError) as error:
        print(json.dumps({'status': 'ERROR', 'reason': str(error)}, ensure_ascii=True), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
