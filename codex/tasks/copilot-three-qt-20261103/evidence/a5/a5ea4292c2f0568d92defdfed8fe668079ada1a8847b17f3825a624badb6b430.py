"""Hand-selected wire boundaries, not fixtures generated from the schema.

SIZE_OK: one assigned test file contains the independent v1 wire fixtures and
their admission/rejection scenarios. No worker, storage or scientific oracle.
"""
# noqa: SIZE_OK — independent fixtures and scenarios in the one assigned test file.
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import sys
import unittest

from tools.workbench_service import contracts as c

ROOT = Path(__file__).resolve().parents[2]
HASH = 'a' * 64
REF = {'artifactId': 'original-input', 'sha256': HASH}
IDENTITY = {'model': 'legacy', 'modelVersion': 'assumed-1d-v0.1', 'integrator': 'implicit-midpoint',
    'configId': 'qt-electric-si', 'configSha256': HASH, 'geometrySha256': 'b' * 64,
    'backendVersion': 'cpp-shared-1', 'binarySha256': 'c' * 64}
# Source: Config in simulation.hpp and Qt desktop 1 ms/60 s, explicitly raised
# to the approved 600 s interactive envelope. The full native config is an ID,
# not synthesized by the schema, and remains subject to prepare validation.
RUN = {'apiVersion': 'workbench-api-v1', 'kind': 'run', 'requestId': 'run-request-5',
    'idempotencyKey': 'user-intent-600s', 'profile': 'interactive-1',
    'resources': {'solverConcurrency': 1, 'queueLimit': 128, 'maxCasesPerBatch': 1, 'batchWallS': 1800,
        'solverWallS': 900, 'jobMemoryBytes': 2147483648, 'packageBytes': 2147483648, 'cancelGraceS': 5},
    'caseCount': 1, 'identity': IDENTITY,
    'timing': {'durationS': {'value': 600, 'unit': 's'}, 'stepS': {'value': .001, 'unit': 's'}},
    'domain': {'powertrain': 'electric', 'paired': False, 'roadGrade': {'value': 0, 'unit': '1'},
        'steerAngleRad': {'value': 0, 'unit': 'rad'}, 'crossWindMps': {'value': 0, 'unit': 'm/s'},
        'mappedAero': False, 'applicableIdentity': 'assumed-demo-only'}, 'seed': 17,
    'sources': [{'sourceId': 'qt-demo', 'provenance': 'assumed',
        'reference': 'include/vehicle/simulation.hpp Config; no real-vehicle claim', 'sha256': None}],
    'units': 'SI', 'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP'}
QUANTITY = {'name': 'gravityAlongRoadForceN', 'value': None, 'unit': 'N', 'frame': 'road',
    'point': 'lumped CG', 'meaning': 'aggregate tangent gravity applied once',
    'unavailableReason': 'not supplied by this readback'}
STATUS = {'apiVersion': 'workbench-api-v1', 'kind': 'status', 'runId': 'run-5', 'generation': 0,
    'acceptedStep': 127, 'committedStep': None, 'lastCommandSequence': 1, 'status': 'running',
    'recordingStatus': 'recording', 'engineeringValidation': 'pending', 'scientificStatus': 'unvalidated', 'scientificEvidence': None,
    'seal': None, 'identity': IDENTITY, 'sides': [{'id': 'A', 'quantities': [QUANTITY]}],
    'units': 'SI', 'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP', 'durable': False}
COMMAND = {'apiVersion': 'workbench-api-v1', 'kind': 'command', 'runId': 'run-5', 'idempotencyKey': 'step-intent-1',
    'command': 'singleStep', 'commandSequence': 2, 'expectedGeneration': 0, 'expectedAcceptedStep': 127}
BATCH = {'apiVersion': 'workbench-api-v1', 'kind': 'batch', 'runId': 'run-5', 'generation': 0,
    'batchId': 'batch-0', 'firstAcceptedStep': 0, 'acceptedStep': 127, 'sampleCount': 128,
    'elapsedMs': 20, 'flushReason': 'deadline', 'payload': REF, 'durable': False}
CFD = {'apiVersion': 'workbench-api-v1', 'kind': 'cfdRun', 'requestId': 'cfd-request-1',
    'idempotencyKey': 'one-cfd-intent', 'profile': 'cfd-offline-budget-1', 'qualityProfileId': 'proposed-profile',
    'qualityProfileSha256': HASH, 'job': REF, 'caseCount': 1,
    'resources': {'solverConcurrency': 1, 'queueLimit': 1, 'maxCasesPerBatch': 1, 'batchWallS': 7200,
        'solverWallS': 1800, 'jobMemoryBytes': 34359738368, 'packageBytes': 53687091200, 'cancelGraceS': 5,
        'cpuWorkers': 6, 'solverCalls': 1, 'modelCalls': 0, 'logBytes': 67108864}}
ASSESSMENT = {'apiVersion': 'workbench-api-v1', 'kind': 'assessment', 'runId': 'run-5',
    'idempotencyKey': 'assessment-intent-1',
    'inputBundleSha256': HASH, 'model': 'deepseek/deepseek-v4-flash', 'effort': 'high',
    'findings': [{'claim': 'software-only example', 'disposition': 'insufficient_evidence', 'evidenceRefs': [REF]}],
    'scientificStatus': 'unvalidated', 'thirdModel': 'disabled'}
CAPABILITIES = {'apiVersion': 'workbench-api-v1', 'kind': 'capabilities',
    'operations': ['capabilities', 'schema', 'run', 'command', 'status', 'artifact', 'validate', 'replay', 'assessment'],
    'profiles': ['interactive-1', 'verification-1', 'cfd-offline-budget-1'], 'nativeModels': [IDENTITY],
    'entries': [{'operation': 'run', 'model': 'legacy', 'domain': RUN['domain'], 'supported': True, 'reason': None}],
    'thirdModel': 'disabled', 'scientificStatus': 'unvalidated'}
LAUNCHES: list[str] = []


def observe_launch(event: str, args: tuple) -> None:
    if event in ('subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.spawn'):
        LAUNCHES.append(event)


sys.addaudithook(observe_launch)


def wire(value: c.Json) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=True).encode('utf-8')


class ContractsTests(unittest.TestCase):
    def test_configuration_when_native_input_units_sources_and_defaults_are_explicit(self):
        # Given a complete independent legacy draft with unsupported fields null.
        fields = {'durationS': (60, 's'), 'stepS': (.001, 's'), 'massKg': (1600, 'kg'),
            'throttle': (.65, '1'), 'brake': (0, '1'), 'initialSpeedMps': (0, 'm/s'),
            'windMps': (0, 'm/s'), 'roadGrade': (0, '1'), 'dragAreaM2': (.65, 'm^2')}
        params = {key: {'value': val, 'unit': unit, 'sourceId': 'qt-demo', 'selection': 'default'}
            for key, (val, unit) in fields.items()}
        params.update({key: None for key in ('steerAngleRad', 'crossWindMps', 'payloadKg',
            'ambientTemperatureK', 'roadTemperatureK', 'altitudeM', 'tirePressurePa',
            'accessoryPowerW', 'initialEngineTemperatureK', 'initialTireTemperatureK', 'road')})
        request = {'apiVersion': 'workbench-api-v1', 'kind': 'configuration', 'requestId': 'draft-1',
            'idempotencyKey': 'draft-1', 'templateId': 'qt-electric-si', 'model': 'legacy',
            'powertrain': 'electric', 'scenario': 'custom', 'parameters': params, 'paired': None,
            'dynamicConfigBase64': None, 'mappedAero': False, 'sources': RUN['sources'],
            'units': 'SI', 'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP'}
        # When parsed, then defaults/explicit values remain distinguishable without a process.
        self.assertEqual(c.parse(wire(request)).kind, c.Kind.CONFIGURATION)
        explicit = copy.deepcopy(request)
        explicit['parameters']['massKg'].update(value=1800, selection='explicit')
        self.assertEqual(c.parse(wire(explicit)).data()['parameters']['massKg']['value'], 1800)
        self.rejected(dict(request, resources=RUN['resources']), '/resources', 'UnknownField')
        missing = copy.deepcopy(request)
        del missing['parameters']['massKg']['unit']
        self.rejected(missing, '/parameters/massKg/unit', 'MissingField')
        mislabeled = copy.deepcopy(explicit)
        mislabeled['parameters']['massKg']['selection'] = 'default'
        self.rejected(mislabeled, '/parameters/massKg/selection', 'InvalidType')

    def rejected(self, value: c.Json, path: str, code: str | None = None) -> None:
        # Given a manually mutated external message; when parsed; then exact
        # pointer/code and zero process-launch events are observable.
        before = len(LAUNCHES)
        with self.assertRaises(c.ContractError) as caught:
            c.parse(wire(value))
        self.assertEqual(caught.exception.pointer, path)
        if code is not None:
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(len(LAUNCHES), before)

    def test_interactive_600_seconds_at_1ms_when_correct_profile(self):
        # Given the independently authored Qt-style request.
        raw = wire(RUN)
        # When boundary admission runs (no simulation is requested here).
        parsed = c.parse(raw)
        # Then the 600-second envelope survives without truncation.
        self.assertEqual(parsed.data()['timing'], {'durationS': {'value': 600, 'unit': 's'}, 'stepS': {'value': .001, 'unit': 's'}})
        self.assertEqual(parsed.kind, c.Kind.RUN)

    def test_interactive_budgets_when_each_limit_exceeded(self):
        for key, value in [('solverConcurrency', 2), ('queueLimit', 129), ('maxCasesPerBatch', 2),
                ('batchWallS', 1801), ('solverWallS', 901), ('jobMemoryBytes', 2147483649),
                ('packageBytes', 2147483649), ('cancelGraceS', 6)]:
            with self.subTest(resource=key):
                request = copy.deepcopy(RUN)
                request['resources'][key] = value
                self.rejected(request, '/resources/' + key, 'ResourceExceeded')

    def test_duration_step_case_boundaries_when_over_interactive_domain(self):
        for field, value, path in [('durationS', 600.001, '/timing/durationS/value'),
                                  ('stepS', .000999, '/timing/stepS/value')]:
            with self.subTest(field=field):
                request = copy.deepcopy(RUN)
                request['timing'][field]['value'] = value
                self.rejected(request, path, 'ResourceExceeded')
        request = copy.deepcopy(RUN)
        request['caseCount'] = 2
        self.rejected(request, '/caseCount', 'ResourceExceeded')

    def test_verification_20_cases_120_solver_when_existing_domain(self):
        # Given old applicable lab limits, with no change to the lab engine.
        request = copy.deepcopy(RUN)
        request.update(profile='verification-1', caseCount=20)
        request['resources'].update(maxCasesPerBatch=20, solverWallS=120)
        request['timing']['durationS']['value'] = 60
        request['timing']['stepS']['value'] = .0005
        # When / then.
        self.assertEqual(c.parse(wire(request)).data()['caseCount'], 20)
        for field, value, path in [('solver', 121, '/resources/solverWallS'),
                                   ('duration', 60.001, '/timing/durationS/value')]:
            changed = copy.deepcopy(request)
            if field == 'solver':
                changed['resources']['solverWallS'] = value
            else:
                changed['timing']['durationS']['value'] = value
            self.rejected(changed, path, 'ResourceExceeded')

    def test_legacy_60s_when_imported_preserves_readonly_identity(self):
        # Given historical records.ts identity, independent of the new schema.
        legacy = {'apiVersion': 'workbench-api-v1', 'kind': 'legacyRecord',
            'format': 'three-workbench-envelope-1', 'recordSchema': 'three-workbench-record-1',
            'model': 'generic-awd-1.0.0', 'solver': 'rk4-fixed-1.0.0', 'artifact': REF,
            'durationS': 60, 'readOnly': True, 'scientificStatus': 'unvalidated',
            'units': 'SI', 'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP'}
        # When / then: this is an archive descriptor, never a native request.
        parsed = c.parse(wire(legacy))
        self.assertEqual((parsed.kind, parsed.data()['readOnly'], parsed.data()['model']),
            (c.Kind.LEGACY_RECORD, True, 'generic-awd-1.0.0'))
        self.rejected(dict(legacy, readOnly=False), '/readOnly')
        self.rejected(dict(legacy, model='assumed-1d-v0.1'), '/model')

    def test_exact_path_when_unit_missing_wrong_or_unknown_field(self):
        for operation in ('missing', 'wrong', 'extra'):
            request = copy.deepcopy(RUN)
            quantity = request['timing']['durationS']
            if operation == 'missing':
                del quantity['unit']
            elif operation == 'wrong':
                quantity['unit'] = 'ms'
            else:
                quantity['a/b~c'] = 1
            self.rejected(request, '/timing/durationS/a~1b~0c' if operation == 'extra' else '/timing/durationS/unit')

    def test_nonfinite_and_boolean_when_numeric_input(self):
        for value in (float('nan'), float('inf'), float('-inf'), 1e309, True, '600'):
            with self.subTest(value=value):
                request = copy.deepcopy(RUN)
                request['timing']['durationS']['value'] = value
                self.rejected(request, '/timing/durationS/value')
        self.rejected(dict(COMMAND, commandSequence=True), '/commandSequence')

    def test_duplicate_key_when_nested_json_pointer(self):
        # Given a real malformed wire example; when / then.
        with self.assertRaises(c.ContractError) as caught:
            c.parse(b'{"x":{"a/b~c":1,"a/b~c":2}}')
        self.assertEqual((caught.exception.code, caught.exception.pointer), ('DuplicateKey', '/x/a~1b~0c'))

    def test_invalid_wire_when_bom_utf8_depth_size_or_overflow(self):
        for raw in (b'\xef\xbb\xbf{}', b'\xff', b'{}{}', b' ' * 1048577,
                    b'{"x":' + b'[' * 34 + b'0' + b']' * 34 + b'}', b'{"x":1e400}', br'{"x":"\ud800"}'):
            with self.subTest(raw=raw[:20]), self.assertRaises(c.ContractError):
                c.parse(raw)

    def test_provenance_when_five_labels_or_sixth_label(self):
        for source in ('official_spec', 'measured', 'calibrated', 'estimated', 'assumed'):
            request = copy.deepcopy(RUN)
            request['sources'][0].update(provenance=source, sha256=HASH)
            self.assertEqual(c.parse(wire(request)).data()['sources'][0]['provenance'], source)
        request['sources'][0]['provenance'] = 'computed'
        self.rejected(request, '/sources/0/provenance')

    def test_unknown_model_version_integrator_when_native_identity_mixed(self):
        for key, value in [('model', 'magic'), ('modelVersion', 'generic-awd-1.0.0'), ('integrator', 'rk4-fixed-1.0.0')]:
            with self.subTest(field=key):
                request = copy.deepcopy(RUN)
                request['identity'][key] = value
                self.rejected(request, '/identity/' + key)

    def test_grade_native_example_when_correct_or_invalid_combination(self):
        # Given the actual native grade version and ±0.30 boundary.
        request = copy.deepcopy(RUN)
        request['identity']['modelVersion'] = 'assumed-1d-grade-v0.1'
        request['domain']['roadGrade']['value'] = .3
        # When / then.
        self.assertEqual(c.parse(wire(request)).data()['domain']['roadGrade']['value'], .3)
        request['domain']['crossWindMps']['value'] = 1
        self.rejected(request, '/domain', 'UnsupportedCombination')

    def test_dynamic_when_imported_config_id_not_client_filesystem_path(self):
        request = copy.deepcopy(RUN)
        request['identity'].update(model='dynamic', modelVersion='exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.5',
            integrator='shared_DP54_dynamic_fuel_compact_bound_public_grid_lateral_RK4_endpoint_split_v1;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1', configId='approved-dynamic-d1')
        request['domain'].update(powertrain='combustion', applicableIdentity='des004-synthetic-only')
        request['timing']['durationS']['value'] = .15
        self.assertEqual(c.parse(wire(request)).data()['identity']['configId'], 'approved-dynamic-d1')
        for path in ('C:/private/config.json', '../config', '\\\\host\\config'):
            changed = copy.deepcopy(request)
            changed['identity']['configId'] = path
            self.rejected(changed, '/identity/configId')
        request['domain']['paired'] = True
        self.rejected(request, '/domain', 'UnsupportedCombination')

    def test_idempotency_when_reordered_same_payload_returns_cache_permission(self):
        # Given identical requests with different wire order/whitespace.
        previous = c.parse(wire(COMMAND))
        incoming = c.parse(json.dumps(COMMAND, sort_keys=True, indent=4).encode())
        # When / then: this pure result permits a persisted cached response.
        self.assertTrue(c.compare_idempotency(previous, incoming))
        self.assertEqual(previous.sha256, incoming.sha256)
        self.assertNotEqual(previous.raw_sha256, incoming.raw_sha256)

    def test_idempotency_when_same_key_payload_conflicts(self):
        previous = c.parse(wire(COMMAND))
        for changed in (dict(COMMAND, commandSequence=3), dict(COMMAND, command='advance')):
            with self.subTest(changed=changed), self.assertRaises(c.ContractError) as caught:
                c.compare_idempotency(previous, c.parse(wire(changed)))
            self.assertEqual((caught.exception.code, caught.exception.pointer), ('IdempotencyConflict', '/idempotencyKey'))

    def test_idempotency_when_distinct_run_is_new_scope(self):
        self.assertFalse(c.compare_idempotency(c.parse(wire(COMMAND)), c.parse(wire(dict(COMMAND, runId='other-run')))))

    def test_idempotency_when_new_request_id_cannot_bypass_conflict(self):
        previous = c.parse(wire(RUN))
        with self.assertRaises(c.ContractError) as caught:
            c.compare_idempotency(previous, c.parse(wire(dict(RUN, requestId='changed-request'))))
        self.assertEqual(caught.exception.code, 'IdempotencyConflict')

    def test_assessment_when_validated_or_retired_models_are_rejected(self):
        self.assertEqual(c.parse(wire(ASSESSMENT)).kind, c.Kind.ASSESSMENT)
        self.rejected(dict(ASSESSMENT, scientificStatus='validated'), '/scientificStatus')
        self.rejected(dict(ASSESSMENT, thirdModel='enabled'), '/thirdModel')
        self.rejected(dict(ASSESSMENT, model='deepseek-v4-pro'), '/model')

    def test_cfd_when_unapproved_profile_rejected_without_launch(self):
        self.rejected(CFD, '/qualityProfileId', 'ProfileUnapproved')
        with self.assertRaises(c.ContractError) as caught:
            c.parse(wire(CFD), approved_cfd_profiles=(c.ProfileApproval('proposed-profile', 'd' * 64),))
        self.assertEqual(caught.exception.code, 'ProfileUnapproved')

    def test_cfd_when_trusted_hash_matches_finite_existing_profile(self):
        parsed = c.parse(wire(CFD), approved_cfd_profiles=(c.ProfileApproval('proposed-profile', HASH),))
        self.assertEqual(parsed.data()['resources']['packageBytes'], 53687091200)
        request = copy.deepcopy(CFD)
        request['resources']['cpuWorkers'] = 7
        self.rejected(request, '/resources/cpuWorkers', 'ResourceExceeded')

    def test_cfd_when_zero_solver_allowance_preserves_existing_contract(self):
        request = copy.deepcopy(CFD)
        request['resources']['solverCalls'] = 0
        parsed = c.parse(wire(request), approved_cfd_profiles=(c.ProfileApproval('proposed-profile', HASH),))
        self.assertEqual(parsed.data()['resources']['solverCalls'], 0)

    def test_legacy_when_flat_lateral_fields_are_unsupported(self):
        for field in ('steerAngleRad', 'crossWindMps'):
            request = copy.deepcopy(RUN)
            request['domain'][field]['value'] = .1
            self.rejected(request, '/domain', 'UnsupportedCombination')

    def test_status_when_native_accepted_is_not_durable(self):
        self.assertFalse(c.parse(wire(STATUS)).data()['durable'])
        self.rejected(dict(STATUS, durable=True), '/durable', 'InvalidTransition')
        self.rejected(dict(STATUS, acceptedStep=128), '/committedStep', 'InvalidTransition')
        self.rejected(dict(STATUS, committedStep=128), '/committedStep', 'InvalidTransition')

    def test_independent_status_axes_when_execution_completed_but_record_partial(self):
        value = dict(STATUS, status='completed', recordingStatus='partial', engineeringValidation='failed')
        self.assertEqual(c.parse(wire(value)).data()['scientificStatus'], 'unvalidated')
        self.rejected(dict(value, scientificStatus='validated'), '/scientificEvidence', 'MissingValue')

    def test_engineering_validation_when_independent_states_are_reported(self):
        # Given execution and recording states independent from engineering checks.
        for execution in ('running', 'completed', 'failed'):
            for engineering in ('pending', 'passed', 'failed', 'unavailable'):
                with self.subTest(execution=execution, engineering=engineering):
                    value = dict(STATUS, status=execution, recordingStatus='partial', engineeringValidation=engineering)
                    # When admitted, then no axis is promoted or inferred.
                    parsed = c.parse(wire(value)).data()
                    self.assertEqual((parsed['status'], parsed['recordingStatus'], parsed['engineeringValidation'],
                        parsed['scientificStatus']), (execution, 'partial', engineering, 'unvalidated'))

    def test_engineering_validation_when_missing_or_outside_closed_enum(self):
        # Given invalid external engineering declarations; when parsed; then exact rejection.
        value = dict(STATUS)
        del value['engineeringValidation']
        self.rejected(value, '/engineeringValidation', 'MissingField')
        for state in (None, True, 'validated', 'sealed', 'completed', ''):
            with self.subTest(state=state):
                self.rejected(dict(STATUS, engineeringValidation=state), '/engineeringValidation', 'InvalidType')

    def test_capabilities_when_qt_supported_and_rejected_domains_are_declared(self):
        # Given actual Qt domains: legacy has no lateral, extended supports lateral,
        # dynamic has no EV/paired/grade/map; grade excludes lateral/map for all.
        rows = [
            ('legacy', {}, True),
            ('legacy', {'steerAngleRad': {'value': .1, 'unit': 'rad'}}, False),
            ('extended', {'steerAngleRad': {'value': .1, 'unit': 'rad'}}, True),
            ('extended', {'roadGrade': {'value': .3, 'unit': '1'}}, True),
            ('extended', {'roadGrade': {'value': .3, 'unit': '1'}, 'crossWindMps': {'value': 1, 'unit': 'm/s'}}, False),
            ('extended', {'roadGrade': {'value': .3, 'unit': '1'}, 'mappedAero': True}, False),
            ('dynamic', {'powertrain': 'combustion', 'applicableIdentity': 'des004-synthetic-only'}, True),
            ('dynamic', {}, False),
            ('dynamic', {'powertrain': 'combustion', 'paired': True}, False),
            ('dynamic', {'powertrain': 'combustion', 'roadGrade': {'value': .1, 'unit': '1'}}, False),
            ('dynamic', {'powertrain': 'combustion', 'mappedAero': True}, False)]
        for model, changes, supported in rows:
            with self.subTest(model=model, changes=changes):
                value = copy.deepcopy(CAPABILITIES)
                domain = dict(RUN['domain'], **changes)
                entry = {'operation': 'run', 'model': model, 'domain': domain,
                    'supported': supported, 'reason': None if supported else 'UnsupportedCombination'}
                value['entries'] = [entry]
                # When parsed, then typed support/rejection survives unchanged.
                self.assertEqual(c.parse(wire(value)).data()['entries'], [entry])

    def test_capabilities_when_entry_fields_missing_or_wrong_types(self):
        # Given a manually authored supported row; when malformed; then precise pointer.
        for field in ('operation', 'model', 'domain', 'supported', 'reason'):
            value = copy.deepcopy(CAPABILITIES)
            del value['entries'][0][field]
            self.rejected(value, '/entries/0/' + field, 'MissingField')
        for field, bad in [('operation', 'launch'), ('model', 'magic'), ('domain', 'flat'),
                ('supported', 1), ('supported', 'true'), ('reason', 'UnsupportedCombination')]:
            value = copy.deepcopy(CAPABILITIES)
            value['entries'][0][field] = bad
            self.rejected(value, '/entries/0/' + field, 'InvalidType')
        value = copy.deepcopy(CAPABILITIES)
        value['entries'][0]['domain']['roadGrade']['unit'] = 'deg'
        self.rejected(value, '/entries/0/domain/roadGrade/unit', 'InvalidType')
        value = copy.deepcopy(CAPABILITIES)
        value['entries'][0]['extra'] = True
        self.rejected(value, '/entries/0/extra', 'UnknownField')
        value = dict(CAPABILITIES)
        del value['entries']
        self.rejected(value, '/entries', 'MissingField')
        self.rejected(dict(CAPABILITIES, entries=[]), '/entries', 'InvalidType')

    def test_capabilities_when_unsupported_reason_missing_null_or_untyped(self):
        # Given a real dynamic EV rejection; when no typed reason; then reject.
        for reason in (None, '', 'unsupported', True):
            value = copy.deepcopy(CAPABILITIES)
            value['entries'][0].update(model='dynamic', supported=False, reason=reason)
            self.rejected(value, '/entries/0/reason', 'InvalidType')

    def test_sealed_when_committed_prefix_and_hash_are_required(self):
        value = dict(STATUS, status='completed', recordingStatus='sealed', committedStep=127, durable=True, seal=REF)
        self.assertEqual(c.parse(wire(value)).data()['recordingStatus'], 'sealed')
        self.rejected(dict(value, seal=None), '/seal', 'RecordingFailed')

    def test_quantity_when_missing_requires_reason_and_units(self):
        value = copy.deepcopy(STATUS)
        del value['sides'][0]['quantities'][0]['unit']
        self.rejected(value, '/sides/0/quantities/0/unit', 'MissingField')
        value['sides'][0]['quantities'][0] = dict(QUANTITY, unavailableReason=None)
        self.rejected(value, '/sides/0/quantities/0/unavailableReason', 'MissingValue')

    def test_batch_when_128_samples_20ms_and_flush_barriers(self):
        for reason in ('capacity', 'deadline', 'pause', 'singleStep', 'completion', 'cancel', 'failure'):
            self.assertEqual(c.parse(wire(dict(BATCH, flushReason=reason))).data()['sampleCount'], 128)
        self.rejected(dict(BATCH, sampleCount=129, acceptedStep=128), '/sampleCount', 'ResourceExceeded')
        self.rejected(dict(BATCH, elapsedMs=20.001), '/elapsedMs', 'ResourceExceeded')
        self.rejected(dict(BATCH, firstAcceptedStep=1), '/sampleCount', 'InvalidTransition')
        self.rejected(dict(BATCH, durable=True), '/durable')

    def test_explicit_continue_when_partial_unknown_failed_new_generation(self):
        for state in ('partial', 'unknown', 'failed'):
            continuation = {'apiVersion': 'workbench-api-v1', 'kind': 'continue', 'runId': 'run-5',
                'idempotencyKey': 'continue-explicit', 'parentGeneration': 2, 'generation': 3,
                'parentJournalSha256': HASH, 'parentRecordingStatus': state, 'cleanupConfirmed': True, 'explicit': True}
            self.assertEqual(c.parse(wire(continuation)).data()['generation'], 3)
            self.rejected(dict(continuation, generation=2), '/generation', 'StaleGeneration')
            self.rejected(dict(continuation, explicit=False), '/explicit')
            self.rejected(dict(continuation, cleanupConfirmed=False), '/cleanupConfirmed')

    def test_other_messages_when_hand_authored_contract_examples(self):
        messages = [
            {'kind': 'ack', 'runId': 'run-5', 'generation': 0, 'batchId': 'batch-0', 'committedStep': 127,
                'batchSha256': HASH, 'journalSha256': 'b' * 64, 'durable': True},
            {'kind': 'schema', 'schemaId': 'workbench-api-v1', 'sha256': HASH, 'artifact': REF},
            {'kind': 'artifact', 'runId': 'run-5', 'generation': 0, 'artifactId': 'journal-0', 'sha256': HASH,
                'bytes': 32, 'relativeName': 'journal-0.jsonl', 'mediaType': 'application/x-ndjson',
                'completeness': 'partial', 'identity': IDENTITY, 'units': 'SI',
                'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP', 'provenance': 'estimated'},
            {'kind': 'validate', 'runId': 'run-5', 'artifact': REF, 'methodId': 'record-integrity-1',
                'idempotencyKey': 'validate-intent-1',
                'methodSha256': HASH, 'scope': 'integrity', 'result': 'pass', 'evidenceRefs': [REF], 'scientificStatus': 'unvalidated'},
            {'kind': 'replay', 'runId': 'run-5', 'artifact': REF, 'identity': IDENTITY, 'mode': 'native-recompute',
                'idempotencyKey': 'replay-intent-1',
                'inputSha256': HASH, 'methodSha256': HASH, 'result': 'pass', 'maxNormalizedDifference': 1e-6,
                'evidenceRefs': [REF], 'scientificStatus': 'unvalidated'},
            {'kind': 'error', 'error': {'code': 'StaleSequence', 'pointer': '/commandSequence', 'reason': 'duplicate sequence',
                'retryable': False, 'evidenceRefs': []}},
            {'kind': 'capabilities', 'operations': ['capabilities', 'schema', 'run', 'command', 'status', 'artifact', 'validate', 'replay', 'assessment'],
                'profiles': ['interactive-1', 'verification-1', 'cfd-offline-budget-1'], 'nativeModels': [IDENTITY],
                'entries': [{'operation': 'run', 'model': 'legacy', 'domain': RUN['domain'], 'supported': True, 'reason': None}],
                'thirdModel': 'disabled', 'scientificStatus': 'unvalidated'}]
        for message in messages:
            with self.subTest(kind=message['kind']):
                message['apiVersion'] = 'workbench-api-v1'
                self.assertEqual(c.parse(wire(message)).kind.value, message['kind'])

    def test_replay_threshold_when_frozen_bound_exceeded(self):
        value = {'apiVersion': 'workbench-api-v1', 'kind': 'replay', 'runId': 'run-5', 'artifact': REF,
            'idempotencyKey': 'replay-intent-2',
            'identity': IDENTITY, 'mode': 'native-recompute', 'inputSha256': HASH, 'methodSha256': HASH,
            'result': 'pass', 'maxNormalizedDifference': .000001000001, 'evidenceRefs': [REF], 'scientificStatus': 'unvalidated'}
        self.rejected(value, '/maxNormalizedDifference')

    def test_versions_paths_and_external_execution_fields_when_untrusted(self):
        self.rejected(dict(RUN, apiVersion='workbench-api-v2'), '/apiVersion', 'VersionUnsupported')
        self.rejected(dict(RUN, kind='launch'), '/kind', 'VersionUnsupported')
        for field in ('argv', 'executable', 'absolutePath', 'dynamicConfigPath', 'server'):
            self.rejected(dict(RUN, **{field: 'C:/client/launch.exe'}), '/' + field, 'UnknownField')

    def test_native_identity_table_when_compared_to_actual_cpp_contract(self):
        # Given C++ source independent of the JSON schema; when extracting the
        # seven actual native identities; then no invented/mixed solver tuples.
        source = (ROOT / 'include/vehicle/model_identity.hpp').read_text(encoding='utf-8')
        constants = dict(re.findall(r'const char\* (\w+) = "([^"]+)";', source))
        native = []
        for model, version, solver in re.findall(r'Contract \w+\{"([^"]+)", "([^"]+)", [^,]+, [^,]+,\s*("[^"]+"|\w+)', source):
            native.append((model, version, solver[1:-1] if solver.startswith('"') else constants[solver]))
        self.assertEqual(len(native), 7)
        self.assertEqual([(v['model'], v['modelVersion'], v['integrator']) for v in c.SCHEMA['x-nativeContracts']], native)

    def test_old_lab_and_cfd_profiles_when_compared_to_actual_sources(self):
        # Given actual pre-existing data tables; when read directly; then the
        # verification projection and offline CFD maxima retain those limits.
        import ast
        lab = ast.parse((ROOT / 'tools/mcp_lab/schema_build.py').read_text(encoding='utf-8'))
        assignments = {node.targets[0].id: ast.literal_eval(node.value) for node in lab.body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ('DEFAULT_RESOURCES', 'PARAMETERS')}
        self.assertEqual(assignments['PARAMETERS']['durationS'][2], 60)
        self.assertEqual(assignments['DEFAULT_RESOURCES']['maxCasesPerBatch'], 20)
        self.assertEqual(assignments['DEFAULT_RESOURCES']['solverWallS'], 120)
        from tools.cfd.job import MAXIMA
        names = {'wall_s': 'batchWallS', 'solverWall_s': 'solverWallS', 'solverCalls': 'solverCalls',
            'modelCalls': 'modelCalls', 'cpuWorkers': 'cpuWorkers', 'memory_bytes': 'jobMemoryBytes',
            'output_bytes': 'packageBytes', 'log_bytes': 'logBytes', 'cancelGrace_s': 'cancelGraceS'}
        self.assertEqual({k: c.SCHEMA['x-resourceProfiles']['cfd-offline-budget-1'][v] for k, v in names.items()}, MAXIMA)

    def test_schema_subset_when_all_definitions_are_closed_and_resolved(self):
        # Given the shipped schema; when walking its definitions; then every
        # keyword the stdlib reader relies on has one supported, strict shape.
        allowed = {'$ref', 'type', 'properties', 'required', 'additionalProperties', 'items', 'minItems', 'maxItems',
            'minLength', 'maxLength', 'pattern', 'minimum', 'maximum', 'enum', 'const', 'anyOf', 'allOf', 'if', 'then', 'else'}
        def visit(spec):
            self.assertLessEqual(set(spec), allowed)
            if '$ref' in spec:
                self.assertIn(spec['$ref'].removeprefix('#/$defs/'), c.SCHEMA['$defs'])
            if 'properties' in spec:
                self.assertFalse(spec['additionalProperties'])
                self.assertEqual(set(spec['required']), set(spec['properties']))
                for child in spec['properties'].values():
                    visit(child)
            if 'items' in spec:
                visit(spec['items'])
            if 'anyOf' in spec:
                self.assertEqual(len(spec['anyOf']), 2)
                self.assertEqual(spec['anyOf'][1], {'type': 'null'})
                visit(spec['anyOf'][0])
        for spec in c.SCHEMA['$defs'].values():
            if 'allOf' in spec:
                self.assertEqual(spec['allOf'], [{'if': {'properties': {'supported': {'const': True}}},
                    'then': {'properties': {'reason': {'type': 'null'}}},
                    'else': {'properties': {'reason': {'const': 'UnsupportedCombination'}}}}])
            visit(spec)
        self.assertEqual({v['$ref'].split('/')[-1] for v in c.SCHEMA['oneOf']}, {k.value for k in c.Kind})

    def test_no_process_when_entire_contract_suite_runs(self):
        self.assertEqual(LAUNCHES, [])


if __name__ == '__main__':
    unittest.main()
