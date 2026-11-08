"""Real candidate QA orchestration. Printed verdict words are never proof.

SIZE_OK: the approved four-file boundary assigns the registry, binding checks,
process receipts and five scenario adapters to this single Python entrypoint.
Only standard-library dependencies; actual cases remain in their product tests.
"""
# noqa: SIZE_OK
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -B tools/three_qa.py --list
from __future__ import annotations

import argparse
import copy
import csv
import ctypes
from datetime import datetime, timezone
import functools
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import struct
import time
import unittest
from typing import Final, TypedDict
import uuid
import zlib

ROOT: Final = Path(__file__).resolve().parents[1]
if __package__ in (None, ''):
    sys.path.insert(0, str(ROOT))
    tools_spec = importlib.util.find_spec('tools')
    if (tools_spec is None or not tools_spec.submodule_search_locations
            or Path(tools_spec.submodule_search_locations[0]).resolve() != (ROOT / 'tools').resolve()):
        raise RuntimeError('Repository tools package is shadowed; remove the conflicting import path')

from tools.mcp_lab.json_types import JsonObject

PYTHON: Final = Path('C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe')
NODE: Final = Path('C:/Program Files/nodejs/node.exe')
EXCLUDED: Final = {'.git', '.omo', 'node_modules', 'dist', '__pycache__', '.venv', 'qt', 'llvm',
                   'build', 'build-linux', 'external-cfd', 'experiments', '.pytest_cache'}
SOURCE_DIRS: Final = ('src', 'include', 'adapters', 'tests', 'tools', 'qml', 'workbench', 'docs', '.github', '.codex')
NATIVE_SUFFIXES: Final = {'.cpp', '.hpp', '.h', '.cmake', '.in', '.qrc', '.qml'}
LABELS: Final = (
    'baseline', 'qt-parity', 'geometry-baseline', 'native-session', 'api-contract', 'qa-harness',
    'engineering-body', 'shared-assembly', 'native-worker', 'durable-records', 'same-origin-http',
    'numerical-verification', 'native-client', 'configuration', 'telemetry', 'scene-tools',
    'engine-studio', 'paired-report', 'engineering-export', 'controlled-cfd-runtime', 'cfd-profile',
    'wind-fields', 'record-pool', 'performance-accessibility', 'authorized-runtime', 'three-grid-cfd',
    'six-component-loads', 'aeromap-replay', 'bounded-assessment', 'http-mcp', 'qt-parity-corpus',
    'scientific-evidence', 'reproducible-package', 'browser-e2e', 'feature-map', 'final-candidate')
BROWSER_TASKS: Final = frozenset({7, 8, 13, 14, 15, 16, 17, 18, 22, 23, 24, 28, 31, 33, 34, 35})
HTTP_TASKS: Final = frozenset({11, 13, 14, 15, 16, 18, 23, 28, 30, 31, 33, 34, 36})
WORKER_HAPPY_TESTS: Final = (
    'test_cli_equivalence_when_models_powertrains_grades_match',
    'test_dynamic_and_pair_when_approved_inputs_are_used',
    'test_idempotency_when_commands_and_acks_are_retried',
    'test_protocol_lifecycle_when_real_peer_persists_each_batch',
    'test_configuration_readback_when_native_road_and_defaults_are_consumed',
    'test_native_spatial_and_numeric_ports_when_samples_are_committed',
    'test_configuration_identity_when_trusted_windows_paths_are_long_or_unicode',
    'test_recording_v2_when_snapshot_zero_sign_matches_native_csv',
    'test_recording_v2_when_true_dynamic_accepted_status_precedes_control_pause',
)
WORKER_FAILURE_TESTS: Final = (
    'test_configuration_replacement_when_generation_is_stale',
    'test_failure_when_long_registered_config_is_changed_or_removed',
    'test_failure_when_ack_is_forged_or_out_of_order',
    'test_failure_when_initial_sample_is_replaced_before_ack',
    'test_failure_when_launch_registration_is_invalid',
    'test_failure_when_native_rejects_fuel_inventory',
    'test_failure_when_native_step_exceeds_actual_batch_deadline',
    'test_failure_when_ndjson_is_malformed_or_eof',
    'test_failure_when_pending_prefix_is_advanced_replaced_or_closed',
    'test_failure_when_process_is_killed_or_stdin_lost_with_pending_samples',
    'test_failure_when_registered_config_bytes_change',
    'test_failure_when_replay_cache_is_exhausted',
    'test_failure_when_sequences_or_limits_are_invalid',
    'test_failure_when_untrusted_fields_or_sequence_conflicts_arrive',
)
RECORD_HAPPY_TESTS: Final = (
    'test_two_batches_seal_reopen_exact_originals_and_initial_sample',
    'test_exact_ack_hashes_predecessor_and_idempotent_retry',
    'test_native_samplesjson_bytes_bound_before_ack_without_projection',
    'test_capacity_and_short_barrier_keep_all_public_samples',
    'test_captured_native_coordinates_preserve_original_bytes',
)
VERIFICATION_HAPPY_TESTS: Final = (
    'HappyTests.test_constant_force_known_solution_when_unsaturated',
    'HappyTests.test_closed_10s_when_both_powertrains_coast',
    'HappyTests.test_grade_solution_when_downhill_from_rest',
    'HappyTests.test_axle_power_when_unequal_speeds_and_weighted_shaft',
    'HappyTests.test_dynamic_ports_inventory_when_actual_net_axle_power',
    'HappyTests.test_trial_quadrature_when_accepted_and_rejected',
    'HappyTests.test_trial_quadrature_when_stage_rate_is_linear',
    'HappyTests.test_replay_when_same_records_is_reproducibility_only',
    'HappyTests.test_convergence_when_smooth_monotone_terminal_outputs',
    'HappyTests.test_native_csv_when_hash_header_and_frozen_identity_match',
)
VERIFICATION_FAILURE_TESTS: Final = (
    'FailureTests.test_configuration_when_boolean_or_nonfinite_parameter',
    'FailureTests.test_native_csv_when_stale_hash_mixed_schema_or_duplicate_header',
    'FailureTests.test_native_model_when_manifest_missing_mixed_boolean_or_unknown',
    'FailureTests.test_dynamic_ports_when_front_torque_is_nonzero',
    'FailureTests.test_dynamic_rear_power_when_both_axle_sum_is_coherent',
    'FailureTests.test_wrong_dimension_frame_and_point_when_torque_metadata_mutated',
    'FailureTests.test_duplicate_force_when_contact_is_applied_twice',
    'FailureTests.test_wrong_aero_sign_when_tailwind_force_flipped',
    'FailureTests.test_wrong_axle_source_when_legacy_no_slip_power_substituted',
    'FailureTests.test_wrong_energy_and_heat_when_recorded_residual_hidden',
    'FailureTests.test_duplicate_time_and_generation_when_accepted_step_repeated',
    'FailureTests.test_fuel_recommit_when_inventory_and_trial_mutated',
    'FailureTests.test_rejected_trial_when_any_energy_side_effect_committed',
    'FailureTests.test_missing_source_when_unavailable_is_never_zero',
    'FailureTests.test_bad_number_when_bool_nan_and_infinity',
    'FailureTests.test_wrong_native_version_when_generic_identity_substituted',
    'FailureTests.test_native_package_when_submitted_to_unchanged_generic_verifier',
    'FailureTests.test_nonmonotone_and_roundoff_when_refinement_looks_small',
    'FailureTests.test_convergence_when_identity_event_or_grid_differs',
    'FailureTests.test_replay_when_mutated_position_or_exact_time',
)
VERIFICATION_NATIVE_HAPPY_TESTS: Final = (
    'test_legacy_when_constant_force_and_closed_10s',
    'test_convergence_when_real_h_h2_h4',
    'test_extended_when_actual_axle_speeds',
    'test_dynamic_when_accepted_grid_ports_inventory',
)
VERIFICATION_NATIVE_FAILURE_TESTS: Final = (
    'test_reject_when_torque_metadata_and_force_mutated',
    'test_reject_when_dynamic_front_rear_generation_and_fuel_mutated',
    'test_reject_when_real_refinement_is_nonmonotone',
)
SERVICE_HAPPY_TESTS: Final = (
    'test_happy_http_lifecycle_when_native_ack_commits_and_cancel_replays',
    'test_happy_queue_and_completion_when_single_native_slot_is_occupied',
    'test_happy_export_when_real_native_ready_prefix_and_bytes_are_downloaded',
)
SERVICE_FAILURE_TESTS: Final = (
    'test_failure_auth_paths_nonfinite_and_body_when_no_native_launch_authorized',
    'test_failure_crash_timeout_restart_when_native_identity_becomes_unknown',
    'test_failure_idempotency_conflict_busy_and_stale_when_slot_held',
    'test_failure_resource_override_when_registered_limits_are_frozen',
    'test_failure_timeout_when_native_job_exceeds_its_frozen_wall_budget',
)


class FileBinding(TypedDict):
    path: str
    sha256: str
    bytes: int


class TestObservation(TypedDict):
    name: str
    assertions: int
    outcome: str


class QaError(RuntimeError):
    """An explicit QA failure with a stable code and retained explanation."""
    def __init__(self, reason: str, code: str = 'FAIL') -> None:
        self.code = code
        super().__init__(reason)


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')


def identity(path: Path) -> FileBinding:
    raw = path.read_bytes()
    return {'path': str(path.resolve()), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def require_file(binding: FileBinding) -> None:
    path = Path(binding['path'])
    if not path.is_absolute() or not path.is_file() or identity(path) != binding or binding['bytes'] <= 0:
        raise QaError('missing, empty or stale file: ' + str(path))


def require_task15_tool(binding: FileBinding, name: str) -> Path:
    if (not isinstance(binding, dict) or set(binding) != {'path', 'sha256', 'bytes'}
            or type(binding['path']) is not str or type(binding['bytes']) is not int or binding['bytes'] <= 0
            or type(binding['sha256']) is not str or re.fullmatch('[a-f0-9]{64}', binding['sha256']) is None):
        raise QaError('Task15 registered ' + name + ' binding is invalid')
    path = Path(binding['path'])
    if not path.is_absolute() or path.suffix.lower() != '.exe':
        raise QaError('Task15 registered ' + name + ' must be an absolute executable')
    require_file(binding)
    return path.resolve()


def require_task15_interpreter(binding: FileBinding, running: Path) -> Path:
    expected = require_task15_tool(binding, 'Python')
    if not running.is_absolute() or running.resolve() != expected:
        raise QaError('Task15 running interpreter differs from the registered Python')
    return expected


def require_bindings(value) -> None:
    """Recheck every declared file binding in a context or native build receipt."""
    match value:  # noqa: MATCH_OK -- open JSON metadata includes non-binding leaves.
        case dict() if {'path', 'sha256', 'bytes'} <= value.keys():
            require_file(value)
        case dict():
            for child in value.values():
                require_bindings(child)
        case list():
            for child in value:
                require_bindings(child)
        case _:
            return  # Non-binding context metadata.


def owned_path(owner: Path, target: Path) -> Path:
    resolved = target.resolve()
    if not target.is_absolute() or not resolved.is_relative_to(owner.resolve()) or resolved == owner.resolve():
        raise QaError('path outside owned root: ' + str(target))
    return resolved


def source_inventory(root: Path) -> dict[str, str]:
    """Hash source bytes, including untracked source; prune generated/SDK trees."""
    files = [p for p in root.iterdir() if p.is_file() and not p.name.startswith('.')]
    for name in SOURCE_DIRS:
        for directory, children, names in os.walk(root / name):
            children[:] = sorted(n for n in children if n not in EXCLUDED)
            files.extend(Path(directory) / n for n in sorted(names) if not n.endswith(('.pyc', '.obj', '.exe', '.dll')))
    return {p.relative_to(root).as_posix(): identity(p)['sha256'] for p in sorted(files)}


def native_inventory(root: Path) -> dict[str, str]:
    return {name: digest for name, digest in source_inventory(root).items()
            if Path(name).suffix in NATIVE_SUFFIXES or name in ('CMakeLists.txt', 'CMakePresets.json')}


def require_sources(root: Path, expected: dict[str, str]) -> None:
    actual = source_inventory(root)
    if not expected or actual != expected:
        changed = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
        raise QaError('candidate source inventory changed: ' + ', '.join(changed[:20]))


def require_native_sources(root: Path, expected: dict[str, str]) -> None:
    if not expected or native_inventory(root) != expected:
        raise QaError('native build source inventory differs from current primary candidate')



def require_task15_native_sources(root: Path, recipe: JsonObject) -> None:
    """Keep the exact qualified producer proof separate from current repository drift."""
    origin = root / '.omo/evidence/three-qt-full/native-signed-zero-repair-20261103T063030Z'
    proof = recipe.get('qualifiedProducer')
    if not isinstance(proof, dict) or not proof:
        raise QaError('Task15 qualified producer proof is required; generic Release metadata is not authorization')
    pins = (
        ('packet', 'native-build-unit.packet.json', '693ed93881f0b544a1640042e254558d85b34af800ed37c74ef52b9f7663448f'),
        ('configureReceipt', 'new-grant-attempt-001/configure.receipt.json', '1d616641cf7401611b4247fc666c31c1e4d17c4e203ed6f8a2d16ac9cdbb894f'),
        ('buildReceipt', 'new-grant-attempt-001/build.receipt.json', '26dfa0ba828b99c0530862f457f3f8c12cd57a424903255b5b56711848078fea'),
        ('binaryManifest', 'new-grant-attempt-001/binary-bindings.json', '4f294ded81b3000cdf84243a46c1f91c57bd712c73fef6a1f2de4a41a64a97cf'),
    )
    for key, name, expected in pins:
        binding = proof[key]
        if Path(binding['path']).resolve() != (origin / name).resolve() or binding['sha256'] != expected:
            raise QaError('Task15 historical producer proof substituted: ' + key)
    require_bindings(proof)
    packet = json.loads(Path(proof['packet']['path']).read_bytes())
    records = packet['nativeSourceBindings']
    producer = {row['path']: row['sha256'] for row in records}
    if len(records) != 171 or len(producer) != 171 or recipe['sources'] != producer:
        raise QaError('Task15 requires the exact saved171 producer list; no subset or historical207 claim')
    snapshot = json.loads(Path(proof['sourceRecordSnapshot']['path']).read_bytes())
    if (snapshot['originalPacket'] != proof['packet'] or snapshot['originalRecords'] != records
            or snapshot['historicalRecordsModified'] is not False):
        raise QaError('Task15 historical producer snapshot differs from the saved packet')
    for row in records:
        current = identity(root / row['path'])
        if (current['sha256'], current['bytes']) != (row['sha256'], row['bytes']):
            raise QaError('Task15 qualified native/header source changed: ' + row['path'])
    receipts = {}
    for key, label in (('configureReceipt', 'configure'), ('buildReceipt', 'build')):
        receipt = json.loads(Path(proof[key]['path']).read_bytes())
        command = next(command for command in packet['commands'] if command['label'] == label)
        if (receipt['packetSha256'] != proof['packet']['sha256'] or receipt['argv'] != command['argv']
                or receipt['exitCode'] != 0 or receipt['cleanupConfirmed'] is not True):
            raise QaError('Task15 historical configure/build scope differs: ' + label)
        receipts[label] = receipt
    argv = receipts['build']['argv']
    targets = argv[argv.index('--target') + 1:]
    manifest = json.loads(Path(proof['binaryManifest']['path']).read_bytes())
    binaries = {Path(item['path']).stem: item for item in manifest}
    if (len(manifest) != 5 or len(binaries) != 5 or len(targets) != 5 or set(targets) != set(binaries)
            or recipe['binaries'] != binaries):
        raise QaError('Task15 requires exactly the historical five-target argv and binary manifest')
    for binding in binaries.values():
        require_file(binding)
    build_root = Path(recipe['buildRoot']).resolve()
    if Path(argv[argv.index('--build') + 1]).resolve() != build_root:
        raise QaError('Task15 current metadata does not belong to the qualified build root')
    inventory_binding = recipe['currentNativeInventory']
    require_file(inventory_binding)
    inventory = json.loads(Path(inventory_binding['path']).read_bytes())
    if (len(inventory) != 207 or not producer.keys() <= inventory.keys()
            or len(inventory.keys() - producer.keys()) != 36):
        raise QaError('Task15 current207 inventory must independently cover the full repository')
    require_native_sources(root, inventory)
    metadata = recipe['currentMetadata']
    scope = json.loads(Path(proof['buildScope']['path']).read_bytes())
    historical, observed = scope['historicalEvidence'], scope['currentOnlyMetadata']
    if (historical['configureArgv'] != receipts['configure']['argv'] or historical['buildArgv'] != argv
            or historical['exactRequestedTargets'] != targets
            or observed['globalCurrentInventory'] != inventory_binding
            or metadata['historicalCompileCommandsShaClaim'] is not False
            or observed['compileCommands']['historicallyCapturedHashAvailable'] is not False):
        raise QaError('Task15 producer/current metadata scope was conflated')
    for key, name, digest_key in (('compileCommands', 'compile_commands.json', 'compileCommandsSha256'),
                                  ('cmakeCache', 'CMakeCache.txt', 'cmakeCacheSha256')):
        binding, captured = metadata[key], observed[key]
        if (Path(binding['path']).resolve() != build_root / name or captured['live'] != binding
                or binding['sha256'] != recipe[digest_key]
                or (captured['snapshot']['sha256'], captured['snapshot']['bytes']) != (binding['sha256'], binding['bytes'])):
            raise QaError('Task15 current-only metadata binding differs: ' + key)
        require_file(binding)
        require_file(captured['snapshot'])


TASK14_RELEASE_RECEIPT_SHA256: Final = '1737f29bd079005c5957c913b71432fae9155877a24d13dc85533660e7487bca'
TASK14_RELEASE_WORKER_SHA256: Final = '32a6b85c503224bc2d1d83762bedec783ccfdc819d0f9968c9d4ce3e2ee467b8'


def require_task14_release(root: Path, binding: FileBinding) -> str:
    """Admit only the user-pinned reference Release, with unchanged native source content."""
    require_file(binding)
    if binding['sha256'] != TASK14_RELEASE_RECEIPT_SHA256:
        raise QaError('Task14 reference Release receipt is not the authorized receipt-v2')
    recipe = json.loads(Path(binding['path']).read_bytes())
    origin = root.parent / 'vehicle-three-reference'
    if Path(recipe['sourceRoot']).resolve() != origin.resolve():
        raise QaError('Task14 reference Release has a foreign source origin')
    require_native_sources(origin, recipe['sources'])
    current = native_inventory(root)
    if current.keys() != recipe['sources'].keys():
        raise QaError('Task14 reference Release native source inventory changed')
    for name in current:
        if (root / name).read_bytes().replace(b'\r\n', b'\n') != (origin / name).read_bytes().replace(b'\r\n', b'\n'):
            raise QaError('Task14 reference Release native source content changed: ' + name)
    worker = recipe['binaries']['vehicle_workbench_worker']
    expected = origin / '.omo/build/repair-20261101T110827Z/20-runtime-completion/native/vehicle_workbench_worker.exe'
    if Path(worker['path']).resolve() != expected.resolve() or worker['sha256'] != TASK14_RELEASE_WORKER_SHA256:
        raise QaError('Task14 reference Release worker path or identity changed')
    require_bindings(recipe)
    return str(expected.resolve())


def registry() -> list:
    return [{'task': task, 'name': f'task-{task}.{case}', 'case': case, 'label': label,
             'surfaces': ['native' if task in {3, 4, 7, 8, 9, 19, 26, 27} else 'contract']
                         + (['browser'] if task in BROWSER_TASKS else [])
                         + (['http'] if task in HTTP_TASKS else []),
             'status': availability(task)[0]}
            for task, label in enumerate(LABELS, 1) for case in ('happy', 'failure')]


def availability(task: int) -> tuple[str, int]:
    return ('IMPLEMENTED', 0) if 1 <= task <= 5 or task in (7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 19, 20, 25) else ('NOT_IMPLEMENTED', 3)


def worker_test_names(case: str) -> tuple[str, ...]:
    """Pin the actual native subprocess methods, with no discovery fallback."""
    names = WORKER_HAPPY_TESTS if case == 'happy' else WORKER_FAILURE_TESTS
    return tuple('tests.workbench_worker_test.WorkerTest.' + name for name in names)


def record_test_names(case: str) -> tuple[str, ...]:
    """Select actual storage tests, keeping happy and rejection cases disjoint."""
    from tests.workbench_service.test_records import RecordsTests
    return tuple('tests.workbench_service.test_records.RecordsTests.' + name
                 for name in unittest.defaultTestLoader.getTestCaseNames(RecordsTests)
                 if (name in RECORD_HAPPY_TESTS) == (case == 'happy'))


def verification_test_names(case: str) -> tuple[str, ...]:
    """Pin both the approved checker corpus and fresh native acceptance methods."""
    unit = VERIFICATION_HAPPY_TESTS if case == 'happy' else VERIFICATION_FAILURE_TESTS
    native = VERIFICATION_NATIVE_HAPPY_TESTS if case == 'happy' else VERIFICATION_NATIVE_FAILURE_TESTS
    return (tuple('tests.workbench_service.test_verification.' + name for name in unit)
            + tuple('tests.workbench_service.test_verification_native.NativeTests.' + name for name in native))


def service_test_names(case: str) -> tuple[str, ...]:
    """Select the actual loopback HTTP/native/store scenarios, without fixtures."""
    names = SERVICE_HAPPY_TESTS if case == 'happy' else SERVICE_FAILURE_TESTS
    return tuple('tests.workbench_service.test_http_api.HttpTests.' + name for name in names)


def studio_test_names(task: int, case: str) -> tuple[str, ...]:
    """Select actual artifact assertions without allowing empty/unknown partitions."""
    match task:  # noqa: MATCH_OK -- external integer routing has an explicit refusal.
        case 7: module, cls = 'studio_geometry_qa_test', 'GeometryTests'
        case 8: module, cls = 'studio_assembly_qa_test', 'AssemblyTests'
        case _: raise QaError('studio adapter only owns tasks 7 and 8')
    resolve_case(task, case)
    suite = unittest.defaultTestLoader.loadTestsFromName('tests.' + module + '.' + cls)
    return tuple(test.id() for test in suite if test._testMethodName.startswith('test_' + case + '_'))


def resolve_case(task: int, case: str) -> str:
    aliases = {(1, 'baseline'): 'happy', (1, 'identity-mismatch'): 'failure',
               (3, 'geometry-baseline'): 'happy', (3, 'neutral-as-studio'): 'failure'}
    case = aliases.get((task, case), case)
    if task not in range(1, 37) or case not in ('happy', 'failure'):
        raise QaError(f'unknown scenario: task={task}, case={case!r}', 'UNKNOWN_SCENARIO')
    return case


def png_valid(raw: bytes) -> bool:
    """Check complete 8-bit RGB/RGBA, noninterlaced CDP PNGs using stdlib only."""
    if len(raw) < 57 or raw[:8] != b'\x89PNG\r\n\x1a\n' or raw[8:16] != b'\x00\x00\x00\rIHDR':
        return False
    width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', raw[16:29])
    if width <= 0 or height <= 0 or depth != 8 or color not in (2, 6) or (compression, filtering, interlace) != (0, 0, 0):
        return False
    offset, payload = 8, bytearray()
    ended = False
    while offset + 12 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], 'big')
        end = offset + 12 + size
        if end > len(raw):
            return False
        kind, data = raw[offset + 4:offset + 8], raw[offset + 8:end - 4]
        if zlib.crc32(raw[offset + 4:end - 4]) != int.from_bytes(raw[end - 4:end], 'big'):
            return False
        if kind == b'IDAT':
            payload.extend(data)
        if kind == b'IEND':
            ended = size == 0 and end == len(raw)
            break
        offset = end
    if not ended or not payload:
        return False
    stride = width * (3 if color == 2 else 4) + 1
    expected = stride * height
    try:
        decoder = zlib.decompressobj()
        pixels = decoder.decompress(payload, expected + 1)
    except (zlib.error, OverflowError):
        return False
    return (decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
            and len(pixels) == expected and all(value <= 4 for value in pixels[::stride]))


def verdict(result) -> str:
    """Revalidate evidence bytes as well as process, test and assertion outcomes."""
    if result.get('exitCode') != 0 or result.get('timedOut') is not False or result.get('cleanup', {}).get('confirmed') is not True:
        return 'FAIL'
    assertions, tests = result.get('assertions', []), result.get('tests', [])
    if not assertions or not tests or any(a.get('passed') is not True for a in assertions):
        return 'FAIL'
    if any(c.get('exitCode') != c.get('expectedExit', 0) or c.get('timedOut') or c.get('ownedJobActiveAfterCleanup') != 0
           for c in result.get('commands', [])):
        return 'FAIL'
    if any(t.get('outcome') != 'passed' or type(t.get('assertions')) is not int or t['assertions'] <= 0 for t in tests):
        return 'FAIL'
    artifacts = result.get('artifacts', [])
    if not artifacts:
        return 'FAIL'
    try:
        for artifact in artifacts:
            require_file(artifact)
        if result.get('ui'):
            require_file(result['screenshot'])
            raw = Path(result['screenshot']['path']).read_bytes()
            if not png_valid(raw):
                return 'FAIL'
    except (QaError, OSError, KeyError, TypeError):
        return 'FAIL'
    return 'PASS'


def tap_tests(raw: str) -> list[TestObservation]:
    """Read completed TAP outcomes; this deliberately does NOT count assertions."""
    lines = raw.splitlines()
    records = [re.fullmatch(r'ok (\d+) - (.+)', line) for line in lines if line.startswith('ok ')]
    plans = [re.fullmatch(r'1\.\.(\d+)', line) for line in lines if line.startswith('1..')]
    if (not records or any(r is None for r in records) or len(plans) != 1 or plans[0] is None
            or int(plans[0][1]) != len(records) or any(re.search(r'^ok .*#\s*(SKIP|TODO)\b|^not ok|^Bail out!', line, re.I) for line in lines)):
        raise QaError('missing/failed/skipped/zero Node TAP assertions')
    if [int(r[1]) for r in records] != list(range(1, len(records) + 1)):
        raise QaError('incomplete TAP test sequence')
    return [{'name': r[2], 'outcome': 'passed'} for r in records]


def node_acceptance(raw: str, directory: Path) -> TestObservation:
    outcomes = tap_tests(raw)
    files = sorted(directory.glob('assertions-*.json'))
    if not files:
        raise QaError('missing actual Node assertion instrumentation')
    total = 0
    for file in files:
        counts = json.loads(file.read_text(encoding='utf-8'))
        methods = counts['methodCounts']
        if counts['schema'] != 'node-assert-method-calls-1' or counts['exitCode'] != 0 or not methods:
            raise QaError('zero assertions or failed instrumented Node process')
        if any(type(n) is not int or n <= 0 for n in methods.values()) or counts['total'] != sum(methods.values()):
            raise QaError('invalid actual Node assertion counts')
        total += counts['total']
    if total <= 0:
        raise QaError('zero executed Node assertions')
    write_json(directory / 'tap-outcomes.json', outcomes)
    return {'name': f'fixed Node corpus ({len(outcomes)} completed TAP outcomes)', 'assertions': total, 'outcome': 'passed'}


def native_client_acceptance(directory: Path, case: str) -> list[TestObservation]:
    """Require fresh browser behavior, complete PNGs and independent journal audits."""
    result = json.loads((directory / 'result.json').read_bytes())
    checks = json.loads((directory / 'assertions.json').read_bytes())
    images = json.loads((directory / 'images.json').read_bytes())
    cleanup = json.loads((directory / 'cleanup.json').read_bytes())
    if (result['case'] != case or result['status'] != 'PASS' or not checks
            or result['behaviorAssertions'] != len(checks) or any(c['passed'] is not True for c in checks)
            or cleanup['confirmed'] is not True or cleanup['profileRemoved'] is not True):
        raise QaError('native client browser behavior/cleanup is incomplete')
    if not images or result['screenshotChecks'] != len(images):
        raise QaError('native client has no current screenshot evidence')
    for image in images:
        target = owned_path(directory, Path(image['path']))
        require_file({key: image[key] for key in ('path', 'sha256', 'bytes')})
        raw = target.read_bytes()
        if not png_valid(raw) or tuple(struct.unpack('>II', raw[16:24])) != (image['width'], image['height']):
            raise QaError('native client screenshot is incomplete or mislabeled')
    audits = sorted(directory.glob('*.audit.json'))
    rows = [{'name': f'task13 {case} browser behavior', 'assertions': len(checks), 'outcome': 'passed'}]
    if not audits or len(audits) != len(result['runIds']):
        raise QaError('native client missing real run journal audits')
    run_ids = []
    for file in audits:
        audit = json.loads(file.read_bytes())
        run_ids.append(audit['runId'])
        if not audit['assertions'] or any(c['passed'] is not True for c in audit['assertions']):
            raise QaError('native client actual journal audit failed')
        rows.append({'name': audit['runId'] + ' native P/ACK/SQLite',
                     'assertions': len(audit['assertions']), 'outcome': 'passed'})
    if sorted(run_ids) != sorted(result['runIds']):
        raise QaError('native client journal audit run identities differ')
    return rows


def run_unittest(suite: unittest.TestSuite) -> list[TestObservation]:
    """Count executed TestCase assertion calls, including assertRaises contexts."""
    rows: list[TestObservation] = []
    class Result(unittest.TextTestResult):
        def startTest(self, test):
            self.count = 0
            self.restores = []
            for name in dir(test):
                method = getattr(test, name)
                if name.startswith('assert') and callable(method):
                    @functools.wraps(method)
                    def measured(*args, _method=method, **kwargs):
                        self.count += 1
                        return _method(*args, **kwargs)
                    self.restores.append((name, method))
                    setattr(test, name, measured)
            self.outcome = 'passed'
            super().startTest(test)
        def addFailure(self, test, err):
            self.outcome = 'failed'
            super().addFailure(test, err)
        def addError(self, test, err):
            self.outcome = 'failed'
            super().addError(test, err)
        def addSkip(self, test, reason):
            self.outcome = 'skipped'
            super().addSkip(test, reason)
        def addExpectedFailure(self, test, err):
            self.outcome = 'expected-failure'
            super().addExpectedFailure(test, err)
        def addUnexpectedSuccess(self, test):
            self.outcome = 'unexpected-success'
            super().addUnexpectedSuccess(test)
        def addSubTest(self, test, subtest, err):
            if err is not None:
                self.outcome = 'failed'
            super().addSubTest(test, subtest, err)
        def stopTest(self, test):
            rows.append({'name': test.id(), 'assertions': self.count, 'outcome': self.outcome})
            for name, method in self.restores:
                setattr(test, name, method)
            super().stopTest(test)
    unittest.TextTestRunner(stream=sys.stderr, verbosity=2, resultclass=Result).run(suite)
    return rows


def drive_mappings() -> dict[str, str]:
    if os.name != 'nt':
        return {}
    mappings = {}
    for drive in ('R:', 'V:'):
        buffer = ctypes.create_unicode_buffer(32768)
        if not ctypes.windll.kernel32.QueryDosDeviceW(drive, buffer, len(buffer)):
            raise QaError('cannot verify occupied mapping ' + drive)
        mappings[drive] = buffer.value
    return mappings


def process_creation(handle: int) -> str:
    """Read exact Windows creation FILETIME from the already owned process handle."""
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    pointer = ctypes.POINTER(ctypes.c_uint64)
    api.GetProcessTimes.argtypes = [ctypes.c_void_p, pointer, pointer, pointer, pointer]
    api.GetProcessTimes.restype = ctypes.c_int
    created, exited, kernel, user = (ctypes.c_uint64() for _ in range(4))
    if not api.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)):
        raise ctypes.WinError(ctypes.get_last_error())
    return str(created.value)


def require_studio(native) -> None:
    if 'include/vehicle/neutral_body.hpp' in native.get('sourceHashes', {}) or native.get('master') != 'studio_geometry.hpp' or native.get('solverReady') is not True:
        raise QaError('neutral or unknown source cannot be admitted as engineering studio geometry')


class OwnedJob:
    """Windows x64 Job Object; assign suspended root before any child can spawn."""
    def __init__(self, memory_bytes: int | None = None) -> None:
        if memory_bytes is not None and memory_bytes not in (2147483648, TASK15_HARNESS_JOB_MEMORY_BYTES):
            raise QaError('Current shipping Job memory must be the original2GiB bound or the registered Task15 harness bound')
        from ctypes import wintypes
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            raise QaError('owned process adapter requires the pinned Windows x64 host')
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        signatures = {'CreateJobObjectW': ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
                      'SetInformationJobObject': ([wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
                      'AssignProcessToJobObject': ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
                      'QueryInformationJobObject': ([wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p], wintypes.BOOL),
                      'TerminateJobObject': ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
                      'CloseHandle': ([wintypes.HANDLE], wintypes.BOOL)}
        for name, (arguments, result) in signatures.items():
            function = getattr(self.api, name)
            function.argtypes, function.restype = arguments, result
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION is 144 bytes on this fixed x64
        # reference host; BasicLimitInformation.LimitFlags is at offset16.
        limits = ctypes.create_string_buffer(144)
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000 | (0x200 if memory_bytes is not None else 0)
        if memory_bytes is not None:
            ctypes.c_uint64.from_buffer(limits, 120).value = memory_bytes
        if not self.api.SetInformationJobObject(self.handle, 9, limits, len(limits)):
            self.api.CloseHandle(self.handle)
            raise ctypes.WinError(ctypes.get_last_error())

        if memory_bytes is not None:
            observed = ctypes.create_string_buffer(144)
            if not self.api.QueryInformationJobObject(self.handle, 9, observed, len(observed), None):
                self.api.CloseHandle(self.handle)
                raise ctypes.WinError(ctypes.get_last_error())
            flags = ctypes.c_uint32.from_buffer(observed, 16).value
            if (flags & 0x2200) != 0x2200 or ctypes.c_uint64.from_buffer(observed, 120).value != memory_bytes:
                self.api.CloseHandle(self.handle)
                raise QaError('Owned Job limit flags or memory readback differ')

    def __enter__(self):
        return self

    def attach(self, child: subprocess.Popen) -> None:
        if not self.api.AssignProcessToJobObject(self.handle, int(child._handle)):
            child.kill()
            child.wait(timeout=5)
            raise ctypes.WinError(ctypes.get_last_error())
        resume = ctypes.WinDLL('ntdll').NtResumeProcess
        resume.argtypes, resume.restype = [ctypes.c_void_p], ctypes.c_long
        if resume(int(child._handle)) != 0:
            self.stop()
            child.wait(timeout=5)
            raise QaError('cannot resume owned suspended process')

    def birth(self, child: subprocess.Popen) -> str:
        """Read creation time from the retained owned handle, including after exit."""
        return process_creation(int(child._handle))

    def active(self) -> int:
        accounting = ctypes.create_string_buffer(48)
        if not self.api.QueryInformationJobObject(self.handle, 1, accounting, len(accounting), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.c_uint32.from_buffer(accounting, 40).value

    def stop(self) -> None:
        if not self.api.TerminateJobObject(self.handle, 124):
            raise ctypes.WinError(ctypes.get_last_error())
        deadline = time.monotonic() + 5
        while self.active() and time.monotonic() < deadline:
            time.sleep(.02)
        if self.active():
            raise QaError('owned Job still has active processes after bounded termination')

    def settle(self) -> int:
        """Allow Windows exit accounting/owned helper shutdown at most five seconds."""
        deadline = time.monotonic() + 5
        while self.active() and time.monotonic() < deadline:
            time.sleep(.02)
        return self.active()

    def __exit__(self, exception_type, exception, traceback) -> None:
        self.api.CloseHandle(self.handle)


def validate_source_gate(context: JsonObject, gate: JsonObject) -> dict[str, str]:
    """Approve only the exact three adapter hashes reviewed for this candidate."""
    names = {'tools/three_qa.py', 'tools/three_qa_native_ui.py', 'workbench/tests/native-ui-integration.browser.test.mjs'}
    accepted = gate.get('acceptedSources')
    if gate.get('verdict') != 'SOURCE_APPROVE' or not isinstance(accepted, dict) or accepted.keys() != names:
        raise QaError('Current source gate verdict/exact adapter hash set required')
    current = context['candidate']['sources']
    for name in names:
        if not isinstance(accepted[name], str) or re.fullmatch('[a-f0-9]{64}', accepted[name]) is None or accepted[name] != current.get(name):
            raise QaError('Source gate candidate mismatch: ' + name)
    return accepted


TASK15_PHASE_PREFIX = 'current-candidate-task15-acceptance-'
TASK15_MAX_WINDOW_S = 4 * 3600
# Former checkpoints stay unusable even if a host clock is wrong.
TASK15_HISTORICAL_CLOCKS = frozenset({'2026-11-02T08:21:37.711Z', '2026-11-03T09:14:37.158Z'})
TASK15_GRANT_REQUEST_ID = 'task15-windows-b747c83a-84aa-47ea-87f3-64145b11c735'
# EXEC-REV-009: the Node harness tree (Node, Chromium, Qt client, service) shares one Job; 2 GiB commit is too
# small for it. Other Task15 commands and each native worker keep the original 2 GiB bound.
TASK15_HARNESS_JOB_MEMORY_BYTES = 34359738368
TASK15_FROZEN_RUNTIME = {
    'nativeWorkers': 16, 'applicationWorkers': 7, 'admissionWorkers': 9, 'services': 1, 'proxies': 1,
    'chromiumRoots': 1, 'frontendCompiles': 1, 'outerCaseSeconds': 10800, 'solverWallSeconds': 3600,
    'admissionWallSeconds': 10, 'jobMemoryBytes': 2147483648, 'harnessJobMemoryBytes': TASK15_HARNESS_JOB_MEMORY_BYTES,
    'cleanupReserveSeconds': 30,
    'cancelGraceSeconds': 5, 'maxCases': 1, 'stopFirstUnexpectedFailure': True,
    'followupFailureCaseRequiresSeparatePacket': True}
_TASK15_CLOCK = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z', re.ASCII)


def task15_phase(first_clock: str) -> str:
    """Derive the shipping phase name from the registered checkpoint start."""
    if not isinstance(first_clock, str) or _TASK15_CLOCK.fullmatch(first_clock) is None:
        raise QaError('Current phase clock required; no old grant/clock reuse')
    return TASK15_PHASE_PREFIX + re.sub(r'[-:]|\.\d{3}', '', first_clock)


# Phases are second-resolution, so any millisecond variant of a former clock is also refused.
TASK15_HISTORICAL_PHASES = frozenset(task15_phase(clock) for clock in TASK15_HISTORICAL_CLOCKS)


def _task15_instant(clock: str) -> datetime:
    try:
        instant = datetime.fromisoformat(clock.replace('Z', '+00:00'))
    except ValueError as error:
        raise QaError('Current phase clock required; invalid calendar instant') from error
    return instant


def task15_packet_sha256(context: JsonObject) -> str:
    """Hash the run packet: the whole context except the grant/lease references that point back to it."""
    packet = {key: value for key, value in context.items() if key not in ('checkpoint', 'authorization')}
    canonical = json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _task15_document(binding: object, label: str) -> tuple[JsonObject, str]:
    if (not isinstance(binding, dict) or not isinstance(binding.get('path'), str)
            or not Path(binding['path']).is_absolute()):
        raise QaError('Task15 checkpoint ' + label + ' binding required')
    try:
        raw = Path(binding['path']).read_bytes()
    except OSError as error:
        raise QaError('Task15 checkpoint ' + label + ' unreadable: ' + str(error)) from error
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != binding.get('bytes') or digest != binding.get('sha256'):
        raise QaError('Task15 checkpoint ' + label + ' bytes changed')
    try:
        document = json.loads(raw.decode('utf-8-sig'))
    except ValueError as error:
        raise QaError('Task15 checkpoint ' + label + ' is not UTF-8 JSON') from error
    if not isinstance(document, dict):
        raise QaError('Task15 checkpoint ' + label + ' must be an object')
    return document, digest


def task15_case(context: JsonObject) -> str:
    settings = context.get('task14_15')
    shipping = settings.get('shipping') if isinstance(settings, dict) else None
    case = shipping.get('case') if isinstance(shipping, dict) else None
    if case not in ('happy', 'failure'):
        raise QaError('Task15 packet requires an explicit happy or failure case')
    return case


def require_task15_live_window(context: JsonObject, now: datetime | None = None,
                               argv: list[str] | None = None, cwd: Path | None = None) -> None:
    """Accept only a registered, bounded, live checkpoint backed by an issued grant and acquired lease."""
    checkpoint = context.get('checkpoint')
    first_clock, deadline = context.get('firstClock'), context.get('deadline')
    phase = task15_phase(first_clock)
    if (not isinstance(checkpoint, dict) or checkpoint.get('schema') != 'task15-checkpoint-1'
            or checkpoint.get('firstClock') != first_clock or checkpoint.get('deadline') != deadline
            or not isinstance(deadline, str) or _TASK15_CLOCK.fullmatch(deadline) is None
            or first_clock in TASK15_HISTORICAL_CLOCKS or phase in TASK15_HISTORICAL_PHASES
            or checkpoint.get('phase') != phase):
        raise QaError('Current phase clock required; no old grant/clock reuse')
    start, end = _task15_instant(first_clock), _task15_instant(deadline)
    if not 0 < (end - start).total_seconds() <= TASK15_MAX_WINDOW_S:
        raise QaError('Current phase clock required; checkpoint window is inverted or unbounded')
    current = datetime.now(timezone.utc) if now is None else now
    if not start <= current < end:
        raise QaError('Task15 checkpoint is not live; a fresh reviewed checkpoint and grant are required')
    grant, grant_sha = _task15_document(checkpoint.get('grant'), 'grant')
    lease, lease_sha = _task15_document(checkpoint.get('lease'), 'lease')
    authorization = context.get('authorization')
    if (not isinstance(authorization, dict) or authorization.get('parentGrant') != grant_sha
            or authorization.get('parentLease') != lease_sha):
        raise QaError('Task15 checkpoint grant/lease differ from context authorization')
    owner = grant.get('owner')
    case = task15_case(context)
    if (grant.get('schema') != 'copilot-runtime-grant-1' or grant.get('decision') != 'issued'
            or grant.get('task') != 15 or grant.get('case') != case
            or grant.get('runtimeAuthorized') is not True or grant.get('oldGrantsReusable') is not False
            or grant.get('automaticRetry') is not False
            or grant.get('firstClock') != first_clock or grant.get('deadline') != deadline
            or not isinstance(owner, str) or not owner
            or json.dumps(grant.get('runtime'), sort_keys=True) != json.dumps(TASK15_FROZEN_RUNTIME, sort_keys=True)):
        raise QaError('Task15 checkpoint grant is not an issued case-bound grant with the frozen budget')
    actual_argv = list(sys.orig_argv) if argv is None else argv
    actual_cwd = (Path.cwd() if cwd is None else cwd).resolve()
    output_root, granted_cwd, packet = context.get('evidenceRoot'), grant.get('cwd'), grant.get('packet')
    if (grant.get('requestId') != TASK15_GRANT_REQUEST_ID or grant.get('argv') != actual_argv
            or not isinstance(granted_cwd, str) or not Path(granted_cwd).is_absolute()
            or Path(granted_cwd).resolve() != actual_cwd
            or not isinstance(output_root, str) or not isinstance(grant.get('outputRoot'), str)
            or not Path(grant['outputRoot']).is_absolute()
            or Path(grant['outputRoot']).resolve() != Path(output_root).resolve()
            or not isinstance(packet, dict) or packet.get('sha256') != task15_packet_sha256(context)):
        raise QaError('Task15 checkpoint grant does not name this request, argv, cwd, output root and packet')
    case_positions = [index for index, value in enumerate(actual_argv) if value == '--case']
    if (len(case_positions) != 1 or case_positions[0] + 1 >= len(actual_argv)
            or actual_argv[case_positions[0] + 1] != case
            or any(value.startswith('--case=') for value in actual_argv)):
        raise QaError('Task15 argv case does not match the packet and grant')
    lease_grant = lease.get('grant')
    if (lease.get('schema') != 'copilot-runtime-lease-1' or lease.get('status') != 'ACQUIRED'
            or lease.get('owner') != owner or lease.get('consumed') is not False
            or lease.get('runtimeAuthorized') is not True
            or lease.get('firstClock') != first_clock or lease.get('deadlineUtc') != deadline
            or not isinstance(lease_grant, dict) or lease_grant.get('sha256') != grant_sha
            or lease_grant.get('bytes') != checkpoint['grant']['bytes']):
        raise QaError('Task15 checkpoint lease is not an acquired, unconsumed lease of this grant')


TASK15_SUPERVISOR_DEADLINE_ENV = 'TASK15_SUPERVISOR_DEADLINE_UTC'


def task15_lease_marker(context: JsonObject) -> Path:
    return Path(context['evidenceRoot']) / 'task15-consumed-leases' / (context['checkpoint']['lease']['sha256'] + '.json')


def consume_task15_lease(context: JsonObject, run_directory: Path, now: datetime | None = None) -> Path:
    """Consume the lease immediately before the Node launch; the outer case and cleanup must fit the deadline.

    The marker is a local, executor-writable record: deleting it re-enables the lease, so it is not a
    tamper-proof ledger; the outer supervisor owns that guarantee."""
    current = datetime.now(timezone.utc) if now is None else now
    budget = TASK15_FROZEN_RUNTIME['outerCaseSeconds'] + TASK15_FROZEN_RUNTIME['cleanupReserveSeconds']
    deadline = _task15_instant(context['deadline'])
    supervisor = os.environ.get(TASK15_SUPERVISOR_DEADLINE_ENV)
    if supervisor is not None:
        deadline = min(deadline, _task15_instant(supervisor))
    if (current - _task15_instant(context['firstClock'])).total_seconds() < 0 or \
            (deadline - current).total_seconds() < budget:
        raise QaError('Task15 checkpoint cannot fit the outer case and cleanup before its deadline')
    lease = context['checkpoint']['lease']['sha256']
    marker = task15_lease_marker(context)
    marker.parent.mkdir(parents=True, exist_ok=True)
    try:
        with marker.open('x', encoding='utf-8') as handle:
            json.dump({'lease': lease, 'grant': context['checkpoint']['grant']['sha256'],
                       'runDirectory': str(Path(run_directory).resolve()), 'consumedUtc': current.isoformat()}, handle)
    except FileExistsError as error:
        raise QaError('Task15 lease already consumed; a new grant and lease are required') from error
    return marker


def require_task15_consumption(context: JsonObject, consumed: FileBinding, run_directory: Path) -> FileBinding:
    """Postflight: both the Python consumption and the single Node admission must name this run."""
    marker = task15_lease_marker(context)
    if Path(consumed['path']).resolve() != marker.resolve():
        raise QaError('Task15 consumed-lease marker is not the marker of this checkpoint')
    require_file(consumed)
    lease = context['checkpoint']['lease']['sha256']
    admission = marker.with_name(lease + '.node.json')
    try:
        records = [json.loads(marker.read_bytes()), json.loads(admission.read_bytes())]
    except (OSError, ValueError) as error:
        raise QaError('Task15 Node admission marker missing or unreadable') from error
    run = str(Path(run_directory).resolve())
    if any(not isinstance(record, dict) or record.get('lease') != lease
           or not isinstance(record.get('runDirectory'), str)
           or str(Path(record['runDirectory']).resolve()) != run for record in records):
        raise QaError('Task15 lease markers do not name this lease and run')
    return identity(admission)


def reject_inactive_task15_context(context: JsonObject) -> None:
    """Reject explicit non-authorization; the outer supervisor must still verify the grant."""
    authorization = context.get('authorization')
    if (context.get('executionAllowed') is not True or not isinstance(authorization, dict)
            or authorization.get('runtimeAuthorized') is not True
            or authorization.get('consumed') is not False
            or authorization.get('stopFirstFailure') is not True
            or authorization.get('automaticRetry') is not False
            or authorization.get('oldGrantsReusable') is not False
            or not authorization.get('parentGrant') or not authorization.get('parentLease')):
        raise QaError('Task15 runtime authorization is absent, inactive, consumed or incomplete')


def require_task15_matrix_inputs(root: Path) -> dict[str, dict]:
    """Reject missing or inconsistent matrices without claiming their provenance."""
    from tools import task15_scope
    try:
        return task15_scope.screen_original_inputs(root)
    except (task15_scope.ScopeError, OSError) as error:
        raise QaError('Task15 matrix inputs unavailable or inconsistent: ' + str(error)) from error


def current_shipping(root: Path, context: JsonObject) -> JsonObject:
    """Parse the registered current Task15 branch before allocating any child process."""
    match context.get('task14_15'):
        case dict() as section:
            match section.get('shipping'):
                case dict() as settings:
                    pass
                case _:
                    raise QaError('Current shipping settings required')
        case _:
            raise QaError('Task15 context section required')
    if (settings.get('mode') != 'current-shipping' or section.get('reuseReferenceRelease') is not False
            or settings.get('sourceApproval') != 'SOURCE_APPROVE'
            or settings.get('applicationMax') != 7 or settings.get('admissionMax') != 9
            or settings.get('solverWallS') != 3600 or settings.get('outerCaseS') != 10800
            or settings.get('jobMemoryBytes') != 2147483648 or settings.get('cadenceObservations') != 611
            or settings.get('cadenceIntervalMs') != 250 or settings.get('corpusApplications') != 6):
        raise QaError('Unregistered shipping mode/source gate or application/admission budget')
    require_task15_live_window(context)
    if settings.get('phase') != task15_phase(context['firstClock']):
        raise QaError('Unregistered shipping mode/source gate or application/admission budget')
    require_task15_matrix_inputs(root)
    for name in ('registry', 'assets', 'sourceGate', 'observer'):
        require_file(settings[name])
    accepted = validate_source_gate(context, json.loads(Path(settings['sourceGate']['path']).read_bytes()))
    for name, expected_hash in accepted.items():
        if identity(root / name)['sha256'] != expected_hash:
            raise QaError('Source gate actual candidate changed: ' + name)
    registry = json.loads(Path(settings['registry']['path']).read_bytes())
    expected = root / '.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe'
    worker_sha = '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a'
    if Path(registry['binary']).resolve() != expected.resolve() or registry['binarySha256'] != worker_sha:
        raise QaError('Corrected current worker registry required')
    if not registry.get('entries'):
        raise QaError('Registered shipping entries missing')
    caps = {'solverConcurrency': 1, 'queueLimit': 128, 'maxCasesPerBatch': 1,
            'batchWallS': 3600, 'solverWallS': 3600, 'jobMemoryBytes': 2147483648,
            'packageBytes': 2147483648, 'cancelGraceS': 5}
    for entry in registry['entries']:
        run = entry['run']
        if run['profile'] != 'interactive-1' or run['identity']['binarySha256'] != worker_sha:
            raise QaError('Original interactive profile/current binary required')
        for key, maximum in caps.items():
            if not isinstance(run.get('resources'), dict) or key not in run['resources']:
                raise QaError('Registered resource declaration missing: ' + key)
            value = run['resources'][key]
            if type(value) is not int or not 1 <= value <= maximum:
                raise QaError('Original shipping resource cap exceeded: ' + key)
        if (run['resources']['solverWallS'] != 3600 or run['resources']['jobMemoryBytes'] != 2147483648
                or not 0 < run['timing']['durationS']['value'] <= 600):
            raise QaError('Fresh3600s entry, original2GiB and duration<=600s required; existing30s fixture is not reused')
        if run['resources']['solverWallS'] > run['resources']['batchWallS']:
            raise QaError('Registered solverWallS exceeds batchWallS')
    return settings


class Runner:
    """Mutable accumulator for one uniquely owned run and its raw observations."""
    def __init__(self, context: Path, task: int, case: str) -> None:
        self.context = json.loads(context.read_text(encoding='utf-8-sig'))
        self.root = Path(self.context['checkoutRoot']).resolve()
        evidence = Path(self.context['evidenceRoot'])
        owned_path(self.root / '.omo', evidence)
        self.directory = evidence / case / (f'task-{task}-' + uuid.uuid4().hex)
        self.directory.mkdir(parents=True, exist_ok=False)
        self.report = {'schema': 'three-qa-receipt-1', 'task': task, 'case': case, 'context': identity(context),
                       'candidate': self.context.get('candidate'), 'commands': [], 'tests': [], 'assertions': [],
                       'artifacts': [], 'exitCode': 1, 'timedOut': False, 'cleanup': {'confirmed': True},
                       'scientificValidation': 'blocked', 'thirdModel': 'disabled'}
        self.environment = dict(os.environ)
        self.environment.update(self.context.get('env', {}))
        self.environment.update(PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
                                PYTHONIOENCODING='utf-8', GIT_OPTIONAL_LOCKS='0')
        self.extra_artifact_roots: list[Path] = []

    def check(self, name: str, observed, expected=True) -> None:
        passed = type(observed) is type(expected) and observed == expected
        self.report['assertions'].append({'name': name, 'observed': observed, 'expected': expected, 'passed': passed})
        if not passed:
            raise QaError('assertion failed: ' + name)

    def command(self, argv: list[str], timeout: int = 120, expected_exit: int = 0,
                job_memory_bytes: int | None = None) -> bytes:
        """Run one fixed executable, retain raw streams, reject process failure."""
        executable = identity(Path(argv[0]))
        require_file(executable)
        number = len(self.report['commands']) + 1
        stem = self.directory / f'command-{number:02}'
        if self.report['task'] == 15:
            launcher = self.context['tools']['rtk']
            if not Path(launcher['path']).is_absolute() or Path(launcher['path']).suffix.lower() != '.exe':
                raise QaError('Task15 requires a registered RTK executable, not a wrapper/PATH lookup')
            require_file(launcher)
        invocation = [self.context['tools']['rtk']['path'], *argv]
        record = {'argv': argv, 'invocation': invocation, 'cwd': str(self.root), 'executable': executable,
                  'startedUtc': datetime.now(timezone.utc).isoformat(), 'environmentOverrides':
                  {k: self.environment[k] for k in self.context.get('env', {}).keys() | {'PYTHONNOUSERSITE', 'PYTHONDONTWRITEBYTECODE', 'PYTHONIOENCODING', 'GIT_OPTIONAL_LOCKS'}},
                  'timeoutSeconds': timeout, 'expectedExit': expected_exit, 'timedOut': False, 'exitCode': None}
        self.report['commands'].append(record)
        for name in ('THREE_QA_NODE_ASSERTIONS', 'WB_RECORD_EVIDENCE', 'VEHICLE_WORKER_BINARY',
                      'VEHICLE_CLI_BINARY', 'VEHICLE_WORKER_EVIDENCE', 'WB_HTTP_EVIDENCE',
                      'WORKBENCH_RUNTIME_SITE', 'THREE_STUDIO_NATIVE', 'THREE_STUDIO_QT',
                      'THREE_STUDIO_ROOT', 'THREE_STUDIO_RPM', 'THREE_QA_CONTEXT', 'THREE_QA_CASE',
                      'THREE_QA_CLIENT_EVIDENCE', 'THREE_QA_WORKBENCH', 'THREE_QA_ENTRY_ARGV', 'CFD_TEST_EVIDENCE',
                      'TASK14_15_ROOT', 'TASK14_15_BUILD', 'TASK14_15_EVIDENCE', 'TASK14_15_NATIVE_BINDING', 'THREE_QA_TASK',
                      'TASK16_ROOT', 'TASK16_BUILD', 'TASK16_EVIDENCE'):
            if name in self.environment:
                record['environmentOverrides'][name] = self.environment[name]
        try:
            with stem.with_suffix('.stdout').open('xb') as out, stem.with_suffix('.stderr').open('xb') as err:
                if job_memory_bytes is None and self.report['task'] == 15:
                    job_memory_bytes = 2147483648
                record['jobMemoryBytes'] = job_memory_bytes
                with OwnedJob(job_memory_bytes) as job:
                    child = subprocess.Popen(invocation, cwd=self.root, env=self.environment, stdout=out, stderr=err,
                                             creationflags=subprocess.CREATE_NO_WINDOW | 0x4)
                    cleanup_confirmed = False
                    try:
                        record['pid'] = child.pid
                        record['creationFileTime'] = process_creation(int(child._handle))
                        record['rootExecutable'] = self.context['tools']['rtk']
                        job.attach(child)
                        record['birthFileTime100ns'] = job.birth(child)
                        try:
                            record['exitCode'] = child.wait(timeout=timeout)
                        except subprocess.TimeoutExpired:
                            record['timedOut'] = True
                            job.stop()
                            record['exitCode'] = child.wait(timeout=5)
                            self.report['timedOut'] = True
                        record['activeAtRootExit'] = job.active()
                        record['unexpectedActiveDescendants'] = job.settle()
                        if record['unexpectedActiveDescendants']:
                            job.stop()
                        record['ownedJobActiveAfterCleanup'] = job.active()
                        record['ownedHandleExited'] = child.returncode is not None and record['ownedJobActiveAfterCleanup'] == 0
                        if not record['ownedHandleExited']:
                            raise QaError('owned process or Job cleanup is unconfirmed')
                        cleanup_confirmed = True
                    finally:
                        if not cleanup_confirmed:
                            failure = sys.exception()
                            if failure is not None:
                                record['failureBeforeCleanup'] = f'{type(failure).__name__}: {failure}'
                            try:
                                job.stop()
                            except (QaError, OSError) as error:
                                record['jobCleanupError'] = str(error)
                                raise
                            finally:
                                try:
                                    if child.poll() is None:
                                        child.kill()
                                    child.wait(timeout=5)
                                except (OSError, subprocess.SubprocessError) as error:
                                    record['rootCleanupError'] = str(error)
                                    raise
        finally:
            record['endedUtc'] = datetime.now(timezone.utc).isoformat()
            record['stdout'] = identity(stem.with_suffix('.stdout'))
            record['stderr'] = identity(stem.with_suffix('.stderr'))
            write_json(stem.with_suffix('.json'), record)
        if record['exitCode'] != expected_exit or record['timedOut'] or record.get('unexpectedActiveDescendants'):
            raise QaError(f'process failure {record["exitCode"]}: {argv[0]} (raw: {stem})')
        return stem.with_suffix('.stdout').read_bytes()

    def preflight(self, phase: str = '') -> None:
        c = self.context
        if self.report['task'] == 15:
            reject_inactive_task15_context(c)
        require_file(self.report['context'])
        self.check('context schema', c['schema'], 'three-qa-context-1')
        self.check('actual script root', str(self.root), str(ROOT))
        self.check('actual cwd', str(Path.cwd().resolve()), str(self.root))
        if self.report['task'] == 15:
            python = require_task15_interpreter(c['tools']['python'], Path(sys.executable))
            node = require_task15_tool(c['tools']['node'], 'Node')
            self.check('actual registered interpreter', str(Path(sys.executable).resolve()), str(python))
            self.check('registered Node path', str(Path(c['tools']['node']['path']).resolve()), str(node))
        else:
            self.check('actual fixed interpreter', str(Path(sys.executable).resolve()), str(PYTHON.resolve()))
        require_bindings(c)
        recipe = json.loads(Path(c['native']['receipt']['path']).read_text(encoding='utf-8'))
        if self.report['task'] == 15:
            current_shipping(self.root, c)
            if phase and 'task15LeaseConsumed' in self.report:
                self.report['task15NodeAdmission'] = require_task15_consumption(
                    c, self.report['task15LeaseConsumed'], self.directory)
        if self.report['task'] in (14, 15) and c.get('task14_15', {}).get('reuseReferenceRelease') is True:
            require_task14_release(self.root, c['native']['receipt'])
            self.report['nativeBuildOrigin'] = 'authorized reference Release; not a current ROOT native build'
        else:
            self.check(phase + 'native origin is primary', Path(recipe['sourceRoot']).resolve() == self.root)
            if self.report['task'] == 15:
                require_task15_native_sources(self.root, recipe)
            else:
                require_native_sources(self.root, recipe['sources'])
        require_bindings(recipe)
        if self.report['task'] != 15:
            self.check('fixed Python path', Path(c['tools']['python']['path']).resolve() == PYTHON.resolve())
            self.check('fixed Node path', Path(c['tools']['node']['path']).resolve() == NODE.resolve())
        head = self.command([c['tools']['git']['path'], 'rev-parse', 'HEAD']).decode('utf-8').strip()
        branch = self.command([c['tools']['git']['path'], 'branch', '--show-current']).decode('utf-8').strip()
        self.check(phase + 'HEAD', head, c['head'])
        self.check(phase + 'branch', branch, c['branch'])
        self.command([c['tools']['git']['path'], 'status', '--porcelain=v1', '--untracked-files=all'])
        require_sources(self.root, c['candidate']['sources'])
        self.check(phase + 'drive mapping identity', drive_mappings(), c['driveMappings'])
        self.report.setdefault('bindingChecks', []).append({'phase': phase.strip() or 'preflight',
                           'context': self.report['context'], 'nativeReceipt': c['native']['receipt'],
                           'nativeBindings': recipe, 'completed': True})

    def native(self, name: str) -> str:
        native = self.context['native']
        require_file(native['receipt'])
        recipe = json.loads(Path(native['receipt']['path']).read_text(encoding='utf-8'))
        if self.report['task'] in (14, 15) and self.context.get('task14_15', {}).get('reuseReferenceRelease') is True:
            if name != 'vehicle_workbench_worker':
                raise QaError('Task14 reference reuse authorizes only the pinned worker')
            worker = require_task14_release(self.root, native['receipt'])
            self.report['nativeBuild'] = native['receipt']
            self.report['nativeBuildOrigin'] = 'authorized reference Release; not a current ROOT native build'
            self.report.setdefault('binaries', []).append(recipe['binaries'][name])
            return worker
        self.check('native origin is primary', Path(recipe['sourceRoot']).resolve() == self.root)
        if self.report['task'] == 15:
            require_task15_native_sources(self.root, recipe)
        else:
            require_native_sources(self.root, recipe['sources'])
        require_file(recipe['compiler'])
        binary = recipe['binaries'][name]
        build_root = ('.omo/build/task-9-qa' if name in ('vehicle_workbench_worker', 'vehicle_cli')
                      else '.omo/build/three-qt-full/task-6-candidate')
        if self.report['task'] in (7, 8):
            build_root = '.omo/build/task-7-8-qa'
        if self.report['task'] == 11:
            build_root = '.omo/build/task-11'
        if self.report['task'] == 13:
            build_root = '.omo/build/task-13-qa'
        if self.report['task'] == 15:
            current_shipping(self.root, self.context)
            registered = owned_path(self.root / '.omo/build', Path(self.context['task14_15']['nativeBuildRoot']))
            expected = (self.root / '.omo/build/native-signed-zero-20261103').resolve()
            if (registered != expected or recipe.get('buildType') != 'Debug'
                    or Path(recipe.get('buildRoot', '')).resolve() != expected
                    or recipe['binaries']['vehicle_workbench_worker']['sha256'] != '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a'):
                raise QaError('Task15 requires the exact corrected current Debug build; not old Release')
            build_root = str(registered)
        elif self.report['task'] == 14:
            requested = Path(self.context['task14_15']['nativeBuildRoot']).resolve()
            producer = self.root / '.omo/build/task-9-qa/core-20261102T065702Z/task15'
            owner = producer if requested.is_relative_to(producer.resolve()) else self.root / '.omo/build/core-20261102T065702Z/task14'
            registered = owned_path(owner, requested)
            if (recipe.get('buildType') != 'Release'
                    or Path(recipe.get('buildRoot', '')).resolve() != registered):
                raise QaError('Task14 requires the exact registered current ROOT Release build')
            build_root = str(registered)
        if self.report['task'] == 19:
            build_root = str(owned_path(self.root / '.omo/build', Path(self.context['task19']['nativeBuildRoot'])))
        owned_path(self.root / build_root, Path(binary['path']))
        require_file(binary)
        self.report['nativeBuild'] = native['receipt']
        self.report.setdefault('binaries', []).append(binary)
        return binary['path']

    def baseline(self, case: str) -> None:
        if case == 'failure':
            before = drive_mappings()
            changed = copy.deepcopy(self.context)
            changed['head'] = '0' * 40
            changed['evidenceRoot'] = str(self.directory / 'wrong-head')
            mutation = self.directory / 'wrong-head-context.json'
            write_json(mutation, changed)
            raw = self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                                '--task', '1', '--case', 'happy', '--context', str(mutation)], expected_exit=1)
            rejection = json.loads(raw)
            receipt = json.loads(Path(rejection['receipt']).read_text(encoding='utf-8'))
            self.check('actual preflight rejects wrong candidate', receipt['status'], 'FAIL')
            self.check('HEAD comparison was reached', receipt['error'], 'assertion failed: HEAD')
            self.check('identity mismatch rejected before any mapping mutation', drive_mappings(), before)
            return
        versions = {'python': ('--version', 'Python 3.12.6'), 'node': ('--version', 'v24.20.0'),
                    'cmake': ('--version', 'cmake version 3.31.6'), 'ctest': ('--version', 'ctest version 3.31.6'),
                    'compiler': ('--version', '13.1.0'), 'qt': ('--version', '6.8.3')}
        for name, (flag, expected) in versions.items():
            raw = self.command([self.context['tools'][name]['path'], flag]).decode('utf-8', errors='replace')
            self.check(name + ' actual version', expected in raw)

    def parity(self, case: str) -> None:
        counts = self.directory / 'node-assertions'
        counts.mkdir()
        self.environment['THREE_QA_NODE_ASSERTIONS'] = str(counts)
        raw = self.command([self.context['tools']['node']['path'], '--import',
                            './workbench/tests/browser-driver.mjs', '--test', '--test-reporter=tap',
                            'workbench/tests/parity-contract.test.ts'])
        self.report['tests'].append(node_acceptance(raw.decode('utf-8'), counts))
        self.check('parity corpus completed with actual assertion calls', True)

    def geometry(self, case: str) -> None:
        from tools.body_geometry.package import read_obj, inspect
        for name in ('vehicle_studio_model_tests', 'vehicle_body_geometry_tests'):
            output = self.command([self.native(name)])
            self.check(name + ' actual output exists', bool(output.strip()))
        exe = self.native('vehicle_geometry_export')
        native = json.loads(self.command([exe, '--identity']))
        write_json(self.directory / 'native-identity.json', native)
        package = self.directory / 'fresh-package'
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', '-m', 'tools.body_geometry.package',
                      'export', '--executable', exe, '--profile', 'fastback', '--output', str(package)])
        mesh = package / 'surface.obj'
        vertices, faces = read_obj(mesh)
        quality = inspect(vertices, faces)
        reported = json.loads((package / 'quality.json').read_text(encoding='utf-8'))
        configuration = json.loads((package / 'configuration.json').read_text(encoding='utf-8'))
        write_json(self.directory / 'geometry-observations.json', quality)
        self.check('export contains actual triangles', quality['triangles'] > 0)
        self.check('observed neutral closure gap', quality['boundaryEdges'] > 0)
        self.check('fresh package observations match measured OBJ', reported['wholeSurface'], quality)
        self.check('fresh neutral package is not solver-ready', reported['solverReady'], False)
        self.check('self intersection remains unknown', reported['selfIntersection'], 'not_run')
        manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
        for name, digest in manifest['files'].items():
            self.check('fresh package payload hash: ' + name, identity(package / name)['sha256'], digest)
        self.check('export uses actual neutral master', 'neutral_body.hpp' in (self.root / 'src/geometry_export.cpp').read_text(encoding='utf-8'))
        self.check('Qt studio has different actual identity', 'original-sculpted-fastback-display-v1' in (self.root / 'include/vehicle/studio_model.hpp').read_text(encoding='utf-8'))
        observed = {'master': 'neutral_body.hpp', 'solverReady': reported['solverReady'], 'sourceHashes': configuration['sourceHashes'],
                    'selfIntersection': 'UNKNOWN', 'sweptClearance': 'UNKNOWN',
                    'engineeringValidation': 'failed/unknown', 'geometryId': identity(mesh)['sha256']}
        if case == 'failure':
            for label in ('neutral', 'original-sculpted-fastback-display-v1'):
                try:
                    require_studio(dict(observed, bodyId=label))
                except QaError as error:
                    self.check('neutral-as-studio rejected: ' + label, bool(str(error)))
                else:
                    raise QaError('neutral was admitted as studio')
        write_json(self.directory / 'engineering-status.json', observed)
        self.report['engineeringValidation'] = 'failed/unknown (expected baseline gap)'

    def session(self) -> None:
        target = self.directory / 'native-session'
        self.command([self.native('vehicle_workbench_session_tests'), str(target)])
        with (target / 'assertions.tsv').open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream, delimiter='\t'))
        previous = 0
        for row in rows:
            count = int(row['cumulative_assertions'])
            self.check('native assertion sequence advances: ' + row['scenario'], count > previous)
            self.report['tests'].append({'name': row['scenario'], 'assertions': count - previous,
                                         'outcome': 'passed' if row['verdict'] == 'PASS' else 'failed'})
            previous = count
        self.check('native actually emitted assertions', previous > 0)
        summary = (target / 'summary.txt').read_text(encoding='utf-8')
        comparison = re.search(r'numericComparisons=(\d+)\nmaximumNormalizedDifference=([^\n]+)', summary)
        self.check('actual numeric comparison record', comparison is not None)
        self.check('actual sample comparisons', int(comparison[1]) > 0)
        self.check('same-model replay threshold only', 0 <= float(comparison[2]) <= 1e-6)
        self.report['scope'] = 'same-model software regression, not independent physics validation'

    def contracts(self) -> None:
        artifact = self.directory / 'unittest-assertions.json'
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                      '--unittest', 'tests.workbench_service.test_contracts', '--assertions', str(artifact)])
        self.report['tests'].extend(json.loads(artifact.read_text(encoding='utf-8')))

    def records(self, case: str) -> None:
        artifact = self.directory / 'unittest-assertions.json'
        names = record_test_names(case)
        self.environment['WB_RECORD_EVIDENCE'] = str(self.directory / 'records')
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                      '--unittest', *names, '--assertions', str(artifact)])
        rows = json.loads(artifact.read_text(encoding='utf-8'))
        self.report['tests'].extend(rows)
        self.report['skips'] = sum(row['outcome'] == 'skipped' for row in rows)
        self.check('actual selected record method IDs', [row['name'] for row in rows], list(names))
        retained = self.report['cleanup']['retainedCrashOriginals'] = []
        for path in sorted((self.directory / 'records').rglob('*.partial')):
            original = identity(path)
            target = owned_path(self.directory, path.with_suffix('.retained-orphan.bin'))
            path.rename(target)
            retained.append({'original': original, 'retained': identity(target)})
        self.report['scope'] = 'real disk storage and process-kill regression; not power-loss or scientific validation'

    def worker(self, case: str) -> None:
        artifact = self.directory / 'unittest-assertions.json'
        names = worker_test_names(case)
        self.environment['VEHICLE_WORKER_BINARY'] = self.native('vehicle_workbench_worker')
        self.environment['VEHICLE_CLI_BINARY'] = self.native('vehicle_cli')
        # Native file IO still observes MAX_PATH; retain traces in the owned short root.
        traces = owned_path(self.root / '.omo/build/task-9-qa',
                            self.root / '.omo/build/task-9-qa/w' / uuid.uuid4().hex[:8])
        traces.mkdir(parents=True, exist_ok=False)
        self.extra_artifact_roots.append(traces)
        self.report['nativeWorkerEvidence'] = str(traces)
        self.environment['VEHICLE_WORKER_EVIDENCE'] = str(traces)
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                      '--unittest', *names, '--assertions', str(artifact)])
        rows = json.loads(artifact.read_text(encoding='utf-8'))
        self.report['tests'].extend(rows)
        self.report['skips'] = sum(row['outcome'] == 'skipped' for row in rows)
        self.check('actual selected worker method IDs', [row['name'] for row in rows], list(names))
        self.report['scope'] = 'real native subprocess protocol and CLI equivalence; not scientific validation'

    def service(self, case: str) -> None:
        traces = owned_path(self.root / '.omo/build/task-11',
                            self.root / '.omo/build/task-11/http' / uuid.uuid4().hex[:8])
        traces.mkdir(parents=True, exist_ok=False)
        self.extra_artifact_roots.append(traces)
        self.report['serviceEvidence'] = str(traces)
        self.environment.update(VEHICLE_WORKER_BINARY=self.native('vehicle_workbench_worker'),
                                WB_HTTP_EVIDENCE=str(traces))
        names = service_test_names(case)
        artifact = self.directory / 'unittest-assertions.json'
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                      '--unittest', *names, '--assertions', str(artifact)])
        rows = json.loads(artifact.read_text(encoding='utf-8'))
        self.report['tests'].extend(rows)
        self.report['skips'] = sum(row['outcome'] == 'skipped' for row in rows)
        self.check('actual selected HTTP/native method IDs', [row['name'] for row in rows], list(names))
        counts = self.directory / 'node-assertions'
        counts.mkdir()
        self.environment['THREE_QA_NODE_ASSERTIONS'] = str(counts)
        pattern = 'native lifecycle|legacy validate' if case == 'happy' else '^proxy rejects'
        raw = self.command([self.context['tools']['node']['path'], '--import', './workbench/tests/browser-driver.mjs',
            '--test', '--test-reporter=tap', '--test-name-pattern=' + pattern, 'workbench/tests/service-proxy.test.mjs'])
        self.report['tests'].append(node_acceptance(raw.decode('utf-8'), counts))
        self.check('actual selected Node proxy cases', len(tap_tests(raw.decode('utf-8'))), 2 if case == 'happy' else 1)
        receipts = [path for path in traces.rglob('*.json')
                    if path.name in ('cleanup.json', 'node.cleanup.json', 'python.cleanup.json')]
        self.check('actual service cleanup receipts exist', bool(receipts))
        for path in receipts:
            cleanup = json.loads(path.read_bytes())
            self.check('service root exited: ' + str(path), cleanup['exitCode'], 0)
            self.check('service port closed: ' + str(path), cleanup['portClosed'])
            if 'tokenRemoved' in cleanup:
                self.check('service token revoked: ' + str(path), cleanup['tokenRemoved'])
        self.report['cleanup']['serviceReceipts'] = [identity(path) for path in receipts]
        self.report['scope'] = 'real HTTP/Node/native/ACK/store lifecycle and rejection; not scientific validation or full Qt parity'

    def verification(self, case: str) -> None:
        names = verification_test_names(case)
        traces = owned_path(self.root / '.omo/build/task-12-qa',
                            self.root / '.omo/build/task-12-qa/v' / uuid.uuid4().hex[:8])
        traces.mkdir(parents=True, exist_ok=False)
        self.extra_artifact_roots.append(traces)
        self.environment.update(VEHICLE_CLI_BINARY=self.native('vehicle_cli'),
            WB_VERIFICATION_EVIDENCE=str(traces), WB_VERIFICATION_RTK=self.context['tools']['rtk']['path'])
        self.report['nativeVerificationEvidence'] = str(traces)
        artifact = self.directory / 'unittest-assertions.json'
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                      '--unittest', *names, '--assertions', str(artifact)])
        rows = json.loads(artifact.read_text(encoding='utf-8'))
        self.report['tests'].extend(rows)
        self.report['skips'] = sum(row['outcome'] == 'skipped' for row in rows)
        self.check('actual selected verification method IDs', [row['name'] for row in rows], list(names))
        self.report['scope'] = 'fresh native CSV identities and mutations; audit API tests software-only; replay reproducibility-only'
        self.report['scientificStatus'] = 'unvalidated'
        self.report['nativeUnavailable'] = 'CSV has no rejected-trial before/after or seven-stage rate vectors; trial atomicity unvalidated'

    def native_client(self, case: str) -> None:
        counts = self.directory / 'node-assertions'
        counts.mkdir()
        browser = self.directory / 'browser'
        workbench = owned_path(self.root / '.omo/build/task-13-qa', Path(self.context['task13']['workbenchRoot']))
        self.environment.update(VEHICLE_WORKER_BINARY=self.native('vehicle_workbench_worker'),
            THREE_QA_NODE_ASSERTIONS=str(counts), THREE_QA_CONTEXT=self.report['context']['path'],
            THREE_QA_CASE=case, THREE_QA_CLIENT_EVIDENCE=str(browser), THREE_QA_WORKBENCH=str(workbench))
        raw = self.command([self.context['tools']['node']['path'], '--import', './workbench/tests/browser-driver.mjs',
            '--test', '--test-reporter=tap', 'workbench/tests/native-session.browser.test.mjs'], timeout=210)
        self.report['tests'].append(node_acceptance(raw.decode('utf-8'), counts))
        self.check('exact selected real browser case', [r['name'] for r in tap_tests(raw.decode('utf-8'))],
                   [f'task13 {case} real browser native journal'])
        self.report['tests'].extend(native_client_acceptance(browser, case))
        result = json.loads((browser / 'result.json').read_bytes())
        self.extra_artifact_roots.append(owned_path(self.root / '.omo/build/task-13-qa', Path(result['store']).parent))
        images = json.loads((browser / 'images.json').read_bytes())
        self.report.update(ui=True, screenshot={key: images[0][key] for key in ('path', 'sha256', 'bytes')}, screenshotChecks=len(images),
            behaviorAssertions=result['behaviorAssertions'], scientificValidation='unvalidated',
            scope='real browser/Node/Python/native/store software QA only; no full Qt parity or scientific validation')
        self.report['cleanup']['nativeClient'] = json.loads((browser / 'cleanup.json').read_bytes())

    def studio(self, task: int, case: str) -> None:
        """Drive current native/Qt binaries, then assert the selected fresh artifacts."""
        traces = owned_path(self.root / '.omo/build/task-7-8-qa',
                            self.root / '.omo/build/task-7-8-qa/r' / uuid.uuid4().hex[:8])
        traces.mkdir(parents=True, exist_ok=False)
        self.extra_artifact_roots.append(traces)
        native, qt = traces / 'native', traces / 'qt'
        self.environment.update(THREE_STUDIO_NATIVE=str(native), THREE_STUDIO_QT=str(qt),
                                THREE_STUDIO_ROOT=str(self.root))
        match task:  # noqa: MATCH_OK -- external integer routing has an explicit refusal.
            case 7:
                executable = self.native('vehicle_studio_geometry_tests')
            case 8:
                executable = self.native('vehicle_studio_assembly_tests')
            case _:
                raise QaError('studio adapter only owns tasks 7 and 8')
        # The existing full geometry corpus takes about 273 seconds; its bound is
        # preregistered here, independent of the 60-second Qt application watchdog.
        # Commands run in ROOT; avoid MinGW narrow argv converting a Unicode
        # checkout prefix before the native filesystem consumer sees the path.
        self.command([executable, str(native.relative_to(self.root))], timeout=360 if task == 7 else 120)
        if case == 'happy':
            self.command([self.native('vehicle_desktop'), '--model-studio-qa-dir', str(qt.relative_to(self.root))], timeout=90)
            screenshot = qt / ('body-front-ui.png' if task == 7 else 'assembly-0-phase-0-ui.png')
            self.report.update(ui=True, screenshot=identity(screenshot),
                               screenshotMethod='QWidget::grab from the running current Qt binary',
                               screenGrabEvidence='diagnostic only; OS grabWindow may capture an occluding window')
        if task == 8 and case == 'failure':
            original = self.root / 'tests/data/dynamic-d1.json'
            before = identity(original)
            cases = []
            cli = self.native('vehicle_cli')
            for rpm in (5, 15, 30):
                for field in ('teachingRpm', 'engineRPM'):
                    config = json.loads(original.read_bytes())
                    target = config if field == 'teachingRpm' else config['chassis']['base']
                    target[field] = rpm
                    path = traces / (field + str(rpm) + '.json')
                    output = path.with_suffix('.csv')
                    write_json(path, config)
                    self.command([cli, '--model', 'dynamic', '--dynamic-config', str(path.relative_to(self.root)),
                                  '--output', str(output.relative_to(self.root))], expected_exit=2)
                    record = self.report['commands'][-1]
                    self.check('physical config remains byte-identical', identity(original), before)
                    cases.append({'rpm': rpm, 'field': field, 'exitCode': record['exitCode'],
                                  'stderr': record['stderr']['path'], 'output': str(output),
                                  'physicalBefore': before['sha256']})
            rejection = traces / 'rpm-rejections.json'
            write_json(rejection, cases)
            self.environment['THREE_STUDIO_RPM'] = str(rejection)
        names = studio_test_names(task, case)
        self.check('selected studio cases are nonempty', bool(names))
        artifact = self.directory / 'unittest-assertions.json'
        self.command([self.context['tools']['python']['path'], '-X', 'utf8', '-B', str(self.root / 'tools/three_qa.py'),
                      '--unittest', *names, '--assertions', str(artifact)])
        rows = json.loads(artifact.read_bytes())
        self.report['tests'].extend(rows)
        self.check('actual selected studio method IDs', [row['name'] for row in rows], list(names))
        self.report['studioEvidence'] = str(traces)
        self.report['scope'] = 'defined geometry/mechanism software checks; full collision and scientific gates remain UNKNOWN/blocked'

    def execute(self, task: int, case: str) -> int:
        try:
            self.preflight()
            match task:  # noqa: MATCH_OK -- external integer tasks have an explicit refusal.
                case 1: self.baseline(case)
                case 2: self.parity(case)
                case 3: self.geometry(case)
                case 4: self.session()
                case 5: self.contracts()
                case 7 | 8: self.studio(task, case)
                case 9: self.worker(case)
                case 10: self.records(case)
                case 11: self.service(case)
                case 12: self.verification(case)
                case 13: self.native_client(case)
                case 14 | 15:
                    from tools.three_qa_native_ui import execute
                    execute(self, task, case)
                case 16:
                    from tools.three_qa_scene import run
                    run(self, case)
                case 20:
                    from tools.three_qa_cfd import run
                    run(self, case)
                case 25:
                    from tools.three_qa_task25 import run
                    run(self, case)
                case 19:
                    from tools.three_qa_geometry import run
                    run(self, case)
                case _: raise QaError('registered downstream scenario has no delivered handler', 'NOT_IMPLEMENTED')
            self.preflight('postflight ')
            if task in (1, 3):
                self.report['tests'].append({'name': f'task-{task}.{case}', 'assertions': len(self.report['assertions']), 'outcome': 'passed'})
            self.report['exitCode'] = 0
        except (QaError, OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
            self.report['error'] = str(error)
            self.report['errorCode'] = error.code if isinstance(error, QaError) else 'FAIL'
        finally:
            paths = sorted(p for root in (self.directory, *self.extra_artifact_roots)
                           for p in root.rglob('*') if p.is_file() and p.stat().st_size)
            self.report['artifacts'] = [identity(p) for p in paths]
            cleanup = self.directory / 'cleanup.json'
            self.report['cleanup']['processes'] = [{'pid': c.get('pid'), 'exited': c.get('ownedHandleExited', False)} for c in self.report['commands']]
            self.report['cleanup']['confirmed'] = (self.report['cleanup'].get('confirmed') is True
                                                    and all(p['exited'] for p in self.report['cleanup']['processes']))
            self.report['cleanup'].update({'ports': [], 'profiles': [], 'deletedDirectories': [], 'temporaryResources': 'none; evidence retained'})
            write_json(cleanup, self.report['cleanup'])
            self.report['artifacts'].append(identity(cleanup))
            self.report['status'] = verdict(self.report)
            write_json(self.directory / 'receipt.json', self.report)
            print(json.dumps({'status': self.report['status'], 'receipt': str(self.directory / 'receipt.json'), 'error': self.report.get('error')}))
        return 0 if self.report['status'] == 'PASS' else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--task', type=int)
    parser.add_argument('--case')
    parser.add_argument('--context', type=Path)
    parser.add_argument('--unittest', nargs='+')
    parser.add_argument('--assertions', type=Path)
    args = parser.parse_args()
    if args.list:
        print(json.dumps(registry(), indent=2))
        return 0
    if args.unittest:
        rows = run_unittest(unittest.defaultTestLoader.loadTestsFromNames(args.unittest))
        write_json(args.assertions, rows)
        return 0 if rows and all(r['outcome'] == 'passed' and r['assertions'] > 0 for r in rows) else 1
    try:
        case = resolve_case(args.task, args.case)
        status, code = availability(args.task)
        if code:
            print(json.dumps({'status': status, 'scenario': f'task-{args.task}.{case}', 'assertions': 0}))
            return code
        if args.context is None or not args.context.is_absolute():
            raise QaError('absolute current context required')
        return Runner(args.context, args.task, case).execute(args.task, case)
    except (QaError, OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'status': 'FAIL', 'reason': str(error)}))
        return 2


if __name__ == '__main__':
    sys.modules.setdefault('tools.three_qa', sys.modules[__name__])
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
