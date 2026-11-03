#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -s preflight.py imports these pure checks.
"""Synthetic grant-boundary checks; no executable grant file is created."""
from __future__ import annotations

import copy
import hashlib
import json

from native_scope import Document, LABEL, CHECKPOINT, ScopeRefused, bound_documents


def pure_checks(packet: Document) -> list[Document]:
    """Given synthetic metadata, reject actual grant/scope/budget deviations."""
    grant = {'label': LABEL, 'leaseId': LABEL, 'status': 'granted', 'consumed': False,
             'checkpoint': CHECKPOINT, 'scope': packet['grantScope'], 'executorSha256': packet['executorSha256'],
             'issuedAtUtc': packet['grantNotBeforeUtc'], 'deadlineUtc': packet['deadlineUtc'],
             'sourceReviewAccepted': True, 'sourceReview': {'path': 'PURE_ONLY_NOT_A_REAL_REVIEW'}}
    lease = {'owner': LABEL, 'status': 'held', 'consumed': False, 'checkpoint': CHECKPOINT}
    cases = []
    for name in ('schema_only_positive', 'old_grant', 'consumed_grant', 'wrong_lease_owner', 'available_lease',
                 'consumed_lease', 'wrong_checkpoint', 'grant_packet_sha', 'lease_packet_sha', 'executor_sha',
                 'extra_command', 'full_worker_class', 'wrong_worker_count', 'service_start', 'cli_start',
                 'old_consumer', 'memory_cap', 'cleanup_reserve', 'retry', 'extra_attempt', 'extended_deadline',
                 'old_issuance', 'unreviewed_source'):
        p, g, current = copy.deepcopy((packet, grant, lease))
        match name:  # noqa: MATCH_OK -- all named mutations are explicit; unknown case fails.
            case 'schema_only_positive' | 'grant_packet_sha' | 'lease_packet_sha': pass
            case 'old_grant': g['label'] = '15-native-http-export-001'
            case 'consumed_grant': g['consumed'] = True
            case 'wrong_lease_owner': current['owner'] = 'other'
            case 'available_lease': current['status'] = 'available'
            case 'consumed_lease': current['consumed'] = True
            case 'wrong_checkpoint': p['checkpoint'] = 'old'
            case 'executor_sha': g['executorSha256'] = '0' * 64
            case 'extra_command': p['commands'].append(copy.deepcopy(p['commands'][-1]))
            case 'full_worker_class': p['commands'][-1]['argv'][-2] = 'tests.workbench_worker_test.WorkerTest'
            case 'wrong_worker_count': p['commands'][-1]['nativeWorkerStarts'] = 4
            case 'service_start': p['commands'][-1]['serviceStarts'] = 1
            case 'cli_start': p['commands'][-1]['cliSolverStarts'] = 1
            case 'old_consumer': p['commands'][-1]['argv'][-2] = 'SIGNED_ZERO_JSON-log-consumer'
            case 'memory_cap': p['jobMemoryBytes'] += 1
            case 'cleanup_reserve': p['cleanupReserveS'] = 0
            case 'retry': p['automaticRetry'] = True
            case 'extra_attempt': p['attemptsUnderNewGrant'] = 2
            case 'extended_deadline': g['deadlineUtc'] = '2026-11-03T08:25:10Z'
            case 'old_issuance': g['issuedAtUtc'] = '2026-11-03T06:00:00Z'
            case 'unreviewed_source': g['sourceReviewAccepted'] = False
            case unexpected: raise AssertionError(unexpected)
        raw = json.dumps(p).encode()
        g['packetSha256'] = hashlib.sha256(raw).hexdigest()
        current['packetSha256'] = g['packetSha256']
        if name == 'grant_packet_sha':
            raw += b' '
        if name == 'lease_packet_sha':
            current['packetSha256'] = '1' * 64
        refused, reason = False, ''
        try:
            bound_documents(raw, g, current)
        except ScopeRefused as error:
            refused, reason = True, str(error)
        assert refused == (name != 'schema_only_positive'), (name, reason)
        cases.append({'scenarioId': name, 'criterionRef': 'NZ2.native-lease-scope', 'surface': 'pure Python guard',
                      'expectedBehavior': 'accept synthetic schema only' if name == 'schema_only_positive' else 'reject',
                      'observed': reason if refused else 'synthetic metadata accepted; no grant persisted', 'verdict': 'PASS'})
    return cases
