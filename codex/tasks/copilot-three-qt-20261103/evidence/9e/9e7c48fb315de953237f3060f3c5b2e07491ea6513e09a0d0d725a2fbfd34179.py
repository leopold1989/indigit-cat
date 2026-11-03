#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# How to run: fixed Python -X utf8 -B -s verify_pure.py (offline only).
# Runtime use: execute_http_packet.py NEW_PARENT_GRANT.json, after parent binding.
"""The single signed-zero HTTP packet boundary; no native/runtime imports."""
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
LABEL: Final = '15-native-signed-zero-http-repair-001'
CHECKPOINT: Final = 'native-signed-zero-http-harness-repair-20261103T083408Z'
INITIAL: Final = ('legacy_flat',)
BUILD: Final = ROOT / '.omo/build/native-signed-zero-20261103'
OUTPUT: Final = BUILD / 'proof/http-repair-one'
GRANT: Final = BASE / ('parent-grant-' + LABEL + '.json')
LEASE: Final = ROOT / '.omo/ulw-execute/three-qt-complete-physics-platform-20261031/checkpoints/core-20261102T065702Z/native-resource-lease.json'
PYTHON: Final = 'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe'
RTK: Final = 'C:/Users/94720/AppData/Roaming/npm/rtk.cmd'
DEADLINE: Final = datetime.fromisoformat('2026-11-03T09:04:08.463+00:00')
UNITS: Final = ('strict_json', 'canonical_optional', 'uint64_exact', 'format', 'session')
OLD_WORKER_SHA: Final = '7606aa68062dbbe67f84fda00fe416345ee75c8b2662babfbf3157ffbbd31f77'


class ScopeRefused(RuntimeError):
    """The concrete packet is outside its one-case authorization boundary."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ScopeRefused(reason)


def canonical(value: str) -> str:
    return str(Path(value).resolve()).casefold()


def digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def validate_scope(packet: Document, grant: Document, lease: Document) -> None:
    """Reuse the previous one-way binding with exactly one new scenario."""
    require(packet['expectedGrantLabel'] == LABEL and canonical(packet['expectedGrantPath']) == canonical(str(GRANT)), 'wrong NEW grant label/path')
    require(packet['checkpoint'] == CHECKPOINT and canonical(packet['coreLeasePath']) == canonical(str(LEASE)), 'wrong checkpoint/core lease path')
    require(canonical(packet['cwd']) == canonical(str(ROOT)) and packet['head'] == '0b3cab9964d7afb35cd43d32b2f2fa466ce40136', 'wrong checkout/HEAD')
    require(grant.get('label') == LABEL and grant.get('leaseId') == LABEL, 'old or unspecified parent grant refused')
    require(grant.get('status') == 'granted' and grant.get('consumed') is False, 'grant unavailable/consumed')
    require(grant.get('scope') == 'native signed-zero legacy_flat HTTP one-case' and grant.get('checkpoint') == CHECKPOINT, 'wrong grant scope/checkpoint')
    require(lease.get('owner') == LABEL and lease.get('status') == 'held' and lease.get('consumed') is False, 'current core lease not held by unconsumed owner')
    require(lease.get('checkpoint') == CHECKPOINT and lease.get('packetSha256') == grant['packetSha256'], 'current lease checkpoint/SHA differs')
    require((packet['initialCases'], packet['initialNativeChildren'], packet['serviceChildren'], packet['configurationAdmissionChildren'], packet['cliChildren']) == (1, 1, 1, 0, 0), 'one-case process budget differs')
    require(packet['jobMemoryBytes'] == 2147483648 and packet['solverWallS'] == 30 and packet['validationSolverWallS'] == 10, 'memory/solver caps differ')
    require((packet['batchWallS'], packet['cancelGraceS'], packet['cleanupReserveS']) == (120, 5, 30) and packet['automaticRetry'] is False and packet['serial'] is True, 'wall/cleanup/serial/retry envelope differs')
    expected = {'scenario': 'legacy_flat', 'outputTag': '01', 'outerWallS': 120, 'nativeChildren': 1, 'serviceChildren': 1,
                'configurationAdmissionChildren': 0, 'cliChildren': 0,
                'argv': [RTK, PYTHON, '-X', 'utf8', '-B', '-s', str(BASE / 'run_selected.py').replace('\\', '/'), 'legacy_flat']}
    require(packet['commands'] == [expected], 'exact legacy_flat command required; no extra cases/argv')
    require(canonical(packet['proposedOutputRoot']) == canonical(str(OUTPUT)) and canonical(grant['outputRoot']) == canonical(str(OUTPUT)), 'wrong fresh output root')
    require(canonical(packet['qualifiedBuildRoot']) == canonical(str(BUILD)), 'wrong fresh build root')
    require(packet['qualificationStatus'] == 'QUALIFIED' and grant['qualifiedNativeUnits'] is True and bool(grant['qualifiedBindings']), 'fresh qualification UNKNOWN/incomplete')
    worker = packet['qualifiedWorker']
    require(grant['qualifiedWorker'] == worker and canonical(worker['path']) == canonical(str(BUILD / 'vehicle_workbench_worker.exe')), 'wrong qualified worker')
    require(len(worker['sha256']) == 64 and worker['sha256'] != OLD_WORKER_SHA and worker['canonicalPath'] != 'UNKNOWN' and worker['bytes'] > 0, 'new worker bytes unknown or old worker reused')
    require(grant['nativeUnitProof'] == packet['qualifiedNativeUnitProof'] and set(packet['qualifiedNativeUnitProof']) == set(UNITS), 'native proof binding differs')
    require(all(isinstance(packet['qualifiedNativeUnitProof'][key], dict) for key in UNITS), 'native receipt still UNKNOWN')
    wire = packet.get('qualifiedWorkerZeroPolicyProof')
    require(isinstance(wire, dict), 'real WorkerTest P/S zero-policy proof UNKNOWN')
    require(grant.get('workerZeroPolicyProof') == wire, 'WorkerTest proof parent binding differs')
    require(wire.get('kind') == 'selected-real-WorkerTest-P/S-zero-policy'
            and wire.get('families') == ['legacy', 'extended', 'dynamic']
            and wire.get('nativeApplications') == 3, 'real three-family WorkerTest proof/count required; global marker is not wire proof')
    require(wire.get('workerSha256') == worker['sha256'], 'WorkerTest proof not bound to fresh worker')
    evidence = wire.get('binding')
    require(isinstance(evidence, dict) and len(evidence.get('sha256', '')) == 64
            and evidence.get('bytes', 0) > 0, 'WorkerTest original proof receipt binding UNKNOWN')
    require(isinstance(packet['sourceIndependentReview'], dict) and grant['sourceIndependentReview'] == packet['sourceIndependentReview'], 'independent source review UNKNOWN/differs')
    issued = datetime.fromisoformat(grant['issuedAtUtc'].replace('Z', '+00:00'))
    deadline = datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00'))
    require(datetime.fromisoformat(packet['checkpointDeadlineUtc'].replace('Z', '+00:00')) == DEADLINE, 'checkpoint deadline changed')
    require(datetime.fromisoformat(packet['grantNotBeforeUtc'].replace('Z', '+00:00')) <= issued < deadline <= DEADLINE, 'old issuance/extended deadline refused')


def bound_documents(raw: bytes, grant: Document, lease: Document) -> Document:
    """Bind exact packet bytes before checking the concrete three-document scope."""
    require(grant['packetSha256'] == hashlib.sha256(raw).hexdigest(), 'parent grant does not bind exact current packet bytes')
    packet = json.loads(raw)
    validate_scope(packet, grant, lease)
    return packet


def read_scope(packet_path: Path, grant_path: Path) -> tuple[Document, Document]:
    """Read the actual current lease; historical snapshots never authorize a run."""
    require(canonical(str(packet_path)) == canonical(str(BASE / 'http-command-packet.json')), 'wrong concrete packet')
    require(canonical(str(grant_path)) == canonical(str(GRANT)), 'wrong concrete new grant')
    grant = json.loads(grant_path.read_bytes())
    packet = bound_documents(packet_path.read_bytes(), grant, json.loads(LEASE.read_bytes()))
    now = datetime.now(timezone.utc)
    require(datetime.fromisoformat(grant['issuedAtUtc'].replace('Z', '+00:00')) <= now, 'future grant not effective')
    require((datetime.fromisoformat(grant['deadlineUtc'].replace('Z', '+00:00')) - now).total_seconds() > 30, 'deadline/cleanup reserve exhausted')
    return packet, grant
