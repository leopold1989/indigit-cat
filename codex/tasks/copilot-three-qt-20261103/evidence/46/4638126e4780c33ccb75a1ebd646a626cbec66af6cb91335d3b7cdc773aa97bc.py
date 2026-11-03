#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -s preflight.py; runtime requires NEW parent grant.
"""Exact signed-zero native packet/new parent grant/current lease boundary."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Final

type Json = None | bool | int | float | str | list[Json] | dict[str, Json]
type Document = dict[str, Json]
ROOT: Final = Path('C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench')
BASE: Final = Path(__file__).resolve().parent
LABEL: Final = '15-native-signed-zero-build-001'
CHECKPOINT: Final = 'native-signed-zero-repair-20261103T063030Z'
GRANT: Final = BASE / ('parent-grant-' + LABEL + '.json')
LEASE: Final = ROOT / '.omo/ulw-execute/three-qt-complete-physics-platform-20261031/checkpoints/core-20261102T065702Z/native-resource-lease.json'
SELECTED: Final = 'tests.workbench_worker_test.WorkerTest.test_recording_v2_when_snapshot_zero_sign_matches_native_csv'
DEADLINE: Final = datetime.fromisoformat('2026-11-03T08:25:09.144+00:00')
LABELS: Final = ('configure', 'build', 'dynamic-strict_json', 'dynamic-canonical_optional', 'dynamic-uint64_exact', 'recording-format', 'session', 'worker-signed-zero-v2')


class ScopeRefused(RuntimeError):
    """A specific binding or one-attempt scope precondition failed."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ScopeRefused(reason)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def authorize(packet: Document, grant: Document, lease: Document) -> None:
    """Validate metadata only; a synthetic fixture never authorizes disk execution."""
    require(packet['expectedGrantLabel'] == LABEL and Path(packet['expectedGrantPath']) == GRANT, 'wrong NEW grant path/label')
    require(packet['checkpoint'] == CHECKPOINT and Path(packet['coreLeasePath']) == LEASE, 'wrong checkpoint/core lease')
    require(grant.get('label') == grant.get('leaseId') == LABEL, 'old/foreign parent grant')
    require(grant.get('status') == 'granted' and grant.get('consumed') is False, 'grant unavailable/consumed')
    require(grant.get('checkpoint') == CHECKPOINT and grant.get('scope') == packet['grantScope'], 'grant scope/checkpoint differs')
    require(grant.get('executorSha256') == packet['executorSha256'], 'grant executor bytes differ')
    require(lease.get('owner') == LABEL and lease.get('status') == 'held' and lease.get('consumed') is False, 'current core lease not held/unconsumed')
    require(lease.get('checkpoint') == CHECKPOINT and lease.get('packetSha256') == grant['packetSha256'], 'current lease checkpoint/SHA differs')
    require(tuple(c['label'] for c in packet['commands']) == LABELS and tuple(c['capS'] for c in packet['commands']) == (120, 600, 120, 120, 120, 120, 120, 120), 'only eight exact configure/build/unit commands allowed')
    case = packet['commands'][-1]
    require(case.get('exactTest') == SELECTED and case.get('nativeWorkerStarts') == 3 and case.get('serviceStarts') == case.get('cliSolverStarts') == 0, 'exact selected three-worker test required')
    require(case['argv'][2:] == ['-X', 'utf8', '-B', '-s', '-m', 'unittest', SELECTED, '-v'], 'no full class/extra selector/old consumer')
    require(packet['jobMemoryBytes'] == 2147483648 and packet['nativeWorkersBudget'] == 3 and packet['cleanupReserveS'] == 30, 'memory/native/cleanup budget differs')
    require(packet['attemptsUnderNewGrant'] == 1 and packet['automaticRetry'] is False and packet['stopOnFirstUnexpectedFailure'] is True, 'one attempt, stop first failure, no retry required')
    require(grant.get('sourceReviewAccepted') is True and isinstance(grant.get('sourceReview'), dict), 'parent must bind accepted independent source review')
    issued = datetime.fromisoformat(grant['issuedAtUtc'].replace('Z', '+00:00'))
    deadline = datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00'))
    require(datetime.fromisoformat(packet['deadlineUtc'].replace('Z', '+00:00')) == DEADLINE, 'retained deadline changed')
    require(datetime.fromisoformat(packet['grantNotBeforeUtc'].replace('Z', '+00:00')) <= issued < deadline <= DEADLINE, 'old issuance/extended deadline')


def bound_documents(raw: bytes, grant: Document, lease: Document) -> Document:
    require(grant['packetSha256'] == hashlib.sha256(raw).hexdigest(), 'grant does not bind exact current packet bytes')
    packet = json.loads(raw)
    authorize(packet, grant, lease)
    return packet


def read_authorization(packet_path: Path, grant_path: Path) -> tuple[Document, Document]:
    """Read current originals before any runtime import, mkdir or child creation."""
    require(packet_path.resolve() == BASE / 'native-build-unit.packet.json' and grant_path.resolve() == GRANT, 'wrong concrete packet/grant path')
    raw = packet_path.read_bytes()
    require(json.loads((BASE / 'native-build-unit.packet.schema.json').read_bytes())['const'] == json.loads(raw), 'packet differs from exact schema')
    grant = json.loads(grant_path.read_bytes())
    packet = bound_documents(raw, grant, json.loads(LEASE.read_bytes()))
    require(digest(BASE / 'execute_packet.py') == packet['executorSha256'], 'executor changed')
    now = datetime.now(timezone.utc)
    require(datetime.fromisoformat(grant['issuedAtUtc'].replace('Z', '+00:00')) <= now, 'future grant not effective')
    require((datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00')) - now).total_seconds() > 30, 'grant expired/cleanup reserve exhausted')
    review = grant['sourceReview']
    require(Path(review['path']).resolve(strict=True) == Path(review['canonicalPath']) and digest(Path(review['path'])) == review['sha256'], 'independent source-review receipt changed')
    return packet, grant
