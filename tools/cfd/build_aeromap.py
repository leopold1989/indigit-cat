"""Build a CFD aeromap lattice only from covered, admitted and traceable samples.

CLI (no new persisted input schema):
  python -B -m tools.cfd.build_aeromap --output NEW_MAP.json \
      --height '{"groundPointWorld_m":[...],"groundNormalWorld":[...],"pointBodyFromO_m":[...],"pointMeaning":"..."}' \
      --axis U 10 20 --axis beta -0.1 0.1 --axis h ... --axis theta ... --axis phi ... --axis alpha ... \
      --sample RESULT.json QUALITY.json SHA256 [--sample ...]

Every sample must be one frozen cfd-sixwrench-evidence-1 result plus its
cfd-quality-1 report whose result/profile SHA-256 bindings match the actual
files. Coordinates must form the complete declared Cartesian lattice; missing,
duplicate or out-of-domain coordinates are rejected. Each map node embeds the
complete source record (artifacts copied beside the map), and a node artifact
records the result/quality/profile SHA-256 so every coefficient traces back to
exactly one frozen case. A fixture_only profile may produce a synthetic
exploratory map but never mapEligible; real admission additionally requires an
approved profile, complete/sealed runs, passing engineering gates and
redistribution/local-use evidence. No solver runs, no nodes are filled in and
no gate or axis is chosen after seeing results.
"""
from __future__ import annotations

import argparse
from itertools import product
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys

from tools.cfd import contracts as c

AXES = ('U', 'beta', 'h', 'theta', 'phi', 'alpha')
UNITS = {'U': 'm/s', 'beta': 'rad', 'h': 'm', 'theta': 'rad', 'phi': 'rad', 'alpha': 'rad'}
MAX_BYTES = 64 * 1024 * 1024
HEIGHT_KEYS = {'groundPointWorld_m', 'groundNormalWorld', 'pointBodyFromO_m', 'pointMeaning'}


def fail(code: str, where: str, reason: str) -> None:
    raise c.ContractError(code, where, reason)


def require(ok: bool, where: str, reason: str, code: str = 'InvalidType') -> None:
    if not ok:
        fail(code, where, reason)


def number(value, where: str, *, positive: bool = False) -> float:
    require(isinstance(value, (int, float)) and not isinstance(value, bool), where, 'Numeric value required')
    result = float(value)
    require(math.isfinite(result), where, 'Finite numeric value required', 'NonFinite')
    if positive:
        require(result > 0, where, 'Positive numeric value required')
    return result


def vector(value, where: str, length: int) -> list[float]:
    require(isinstance(value, list) and len(value) == length, where, '%d finite values required' % length)
    return [number(item, where) for item in value]


def read_json(path: Path, where: str) -> tuple[dict, bytes]:
    require(path.is_absolute() and path.is_file(), where, 'Existing absolute JSON path required', 'UnsafePath')
    with c.locked_read(path, max_bytes=MAX_BYTES) as raw:
        pass
    value = c.strict_json(raw)
    require(isinstance(value, dict), where, 'JSON object required')
    return value, raw


def cli_number(raw, where: str, *, positive: bool = False) -> float:
    require(isinstance(raw, (int, float, str)) and not isinstance(raw, bool), where, 'Numeric value required')
    try:
        result = float(raw)
    except (TypeError, ValueError) as error:
        raise c.ContractError('InvalidType', where, 'Numeric value required') from error
    require(math.isfinite(result), where, 'Finite numeric value required', 'NonFinite')
    if positive:
        require(result > 0, where, 'Positive numeric value required')
    return result


def axis_values(args: list[dict]) -> dict[str, list[float]]:
    declared = {}
    for entry in args:
        require(len(entry) >= 2, '/axis', 'Axis name and at least one value required')
        axis = entry[0]
        require(axis in AXES and axis not in declared, '/axis', 'Each of the six axes is declared exactly once')
        values = [cli_number(raw, '/axis/' + axis, positive=axis in ('U', 'h')) for raw in entry[1:]]
        require(values == sorted(values) and len(set(values)) == len(values), '/axis/' + axis,
                'Strictly increasing distinct values required')
        declared[axis] = values
    require(set(declared) == set(AXES), '/axis', 'Exact six axes required')
    require(math.prod(len(values) for values in declared.values()) <= 4096, '/axis',
            'At most 4096 lattice nodes supported')
    return declared


def read_height(raw: str | None) -> dict:
    require(isinstance(raw, str) and raw, '/height', 'Explicit height block required (no defaults)', 'MissingField')
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise c.ContractError('InvalidType', '/height', 'Height block must be JSON') from error
    require(isinstance(value, dict) and set(value) == HEIGHT_KEYS, '/height',
            'Exact height keys required: ' + ', '.join(sorted(HEIGHT_KEYS)))
    require(isinstance(value['pointMeaning'], str) and value['pointMeaning'], '/height/pointMeaning',
            'Point meaning required')
    vector(value['groundPointWorld_m'], '/height/groundPointWorld_m', 3)
    vector(value['groundNormalWorld'], '/height/groundNormalWorld', 3)
    vector(value['pointBodyFromO_m'], '/height/pointBodyFromO_m', 3)
    return value


def load_pair(result_path: Path, quality_path: Path, declared_sha: str) -> dict:
    require(result_path.is_absolute() and quality_path.is_absolute(), '/sample',
            'Absolute result and quality paths required', 'UnsafePath')
    require(isinstance(declared_sha, str) and len(declared_sha) == 64, '/sample/sha256',
            'Declared result SHA-256 required')
    record, result_raw = read_json(result_path, '/sample/result')
    result_sha = c.digest(result_raw)
    require(result_sha == declared_sha, '/sample/sha256', 'Result bytes changed since freeze', 'HashMismatch')
    record = c.parse_document(result_raw, result_path.parent)
    quality, quality_raw = read_json(quality_path, '/sample/quality')
    require(quality.get('schema') == 'cfd-quality-1', '/sample/quality', 'cfd-quality-1 required', 'UnknownSchema')
    result_decl = quality.get('result')
    require(isinstance(result_decl, dict) and result_decl.get('sha256') == result_sha
            and isinstance(result_decl.get('path'), str)
            and Path(result_decl['path']).resolve() == result_path.resolve(),
            '/sample/quality/result', 'Quality report is not bound to this result file', 'IdentityMismatch')
    profile_decl = quality.get('profile')
    require(isinstance(profile_decl, dict), '/sample/quality/profile', 'Profile binding required')
    profile_path = Path(profile_decl.get('path') or '')
    profile, profile_raw = read_json(profile_path, '/sample/quality/profile/path')
    require(c.digest(profile_raw) == profile_decl.get('sha256'), '/sample/quality/profile/sha256',
            'Profile bytes changed since freeze', 'HashMismatch')
    require(profile.get('profileId') == profile_decl.get('profileId')
            and profile.get('status') == profile_decl.get('status'), '/sample/quality/profile',
            'Profile file and quality declaration disagree', 'IdentityMismatch')
    gates = quality.get('gates')
    require(isinstance(gates, dict) and set(gates) == set(c.QUALITY_LAYERS), '/sample/quality/gates',
            'Nine quality layers required')
    for name in c.QUALITY_LAYERS[:7]:
        gate = gates[name]
        require(isinstance(gate, dict) and gate.get('state') == 'pass', '/sample/quality/gates/' + name,
                'Sample is not admitted: %s is not pass' % name, 'QualityGateFailed')
    status = profile_decl.get('status')
    require(status in ('approved', 'fixture_only'), '/sample/quality/profile/status',
            'Approved or fixture_only profile required', 'QualityProfileUnapproved')
    if status == 'fixture_only':
        require(record.get('synthetic') is True, '/sample', 'fixture_only may cover only synthetic records',
                'ProvenanceMismatch')
    else:
        require(record.get('synthetic') is False, '/sample', 'Approved profile cannot cover synthetic records',
                'ProvenanceMismatch')
        require(isinstance(profile_decl.get('approvalRef'), str) and profile_decl['approvalRef'],
                '/sample/quality/profile/approvalRef', 'Approved profile requires an approval reference',
                'QualityProfileUnapproved')
    require(profile.get('approvalRef') == profile_decl.get('approvalRef'), '/sample/quality/profile/approvalRef',
            'Profile file approval reference disagrees with the quality declaration', 'IdentityMismatch')
    return {'result': result_path, 'qualityPath': quality_path, 'profilePath': profile_path, 'record': record,
            'resultSha256': result_sha, 'qualitySha256': c.digest(quality_raw),
            'profileSha256': c.digest(profile_raw), 'profile': profile_decl, 'gates': gates}


def copy_artifacts(record: dict, source_root: Path, artifact_root: Path, prefix: str) -> dict:
    evidence = json.loads(json.dumps(record))
    synthetic = evidence.get('synthetic') is True
    copied = []
    for artifact in evidence.get('artifacts', []):
        inline = artifact.get('inlineUtf8')
        if inline is not None and synthetic:
            copied.append(artifact)
            continue
        if inline is not None:
            raw = inline.encode('utf-8')
        else:
            relative = artifact.get('path')
            require(isinstance(relative, str) and relative and not os.path.isabs(relative), '/evidence/artifacts',
                    'Relative artifact path required', 'UnsafePath')
            with c.locked_read(source_root.joinpath(*c.safe_relative(relative)), max_bytes=MAX_BYTES) as raw:
                pass
        require(len(raw) == artifact.get('bytes') and c.digest(raw) == artifact.get('sha256'),
                '/evidence/artifacts', 'Node artifact bytes changed since freeze', 'HashMismatch')
        destination = artifact_root / prefix / Path(*c.safe_relative(artifact.get('path') or str(artifact.get('id'))))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
        artifact.update(path=str(Path(artifact_root.name) / prefix /
                                  Path(*c.safe_relative(artifact.get('path') or str(artifact.get('id'))))).replace(os.sep, '/'),
                        inlineUtf8=None)
        copied.append(artifact)
    evidence['artifacts'] = copied
    return evidence


SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z')


def artifact(identifier: str, role: str, payload: dict, artifact_root: Path, synthetic: bool,
             filename: str | None = None) -> dict:
    require(isinstance(identifier, str) and SAFE_ID.fullmatch(identifier) is not None, '/artifacts',
            'Artifact id must be a safe identifier', 'InvalidType')
    text = json.dumps(payload, allow_nan=False, sort_keys=True, ensure_ascii=False)
    raw = text.encode('utf-8')
    entry = {'id': identifier, 'role': role, 'bytes': len(raw), 'sha256': c.digest(raw)}
    if synthetic:
        entry.update(path=None, inlineUtf8=text)
    else:
        safe_name = filename or identifier
        require(SAFE_ID.fullmatch(safe_name) is not None, '/artifacts', 'Safe artifact filename required',
                'InvalidType')
        destination = artifact_root / 'map' / (safe_name + '.json')
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
        entry.update(path=str(Path(artifact_root.name) / 'map' / (safe_name + '.json')).replace(os.sep, '/'),
                     inlineUtf8=None)
    return entry


def build(axes: dict[str, list[float]], height: dict, samples: list[dict], output: Path, map_id: str | None) -> dict:
    artifact_root = output.parent / (output.stem + '.artifacts')
    require(not artifact_root.exists(), '/output', 'Map artifact directory already exists', 'OutputExists')
    coordinate_space = [axes[axis] for axis in AXES]
    expected = list(product(*coordinate_space))
    by_coordinate: dict[tuple[float, ...], dict] = {}
    for index, sample in enumerate(samples):
        record = sample['record']
        condition = record.get('condition')
        require(isinstance(condition, dict) and set(condition) == set(AXES), '/sample/condition',
                'Six condition axes required', 'MissingField')
        coordinate = tuple(float(condition[axis]) for axis in AXES)
        require(all(coordinate[i] in coordinate_space[i] for i in range(6)), '/sample/condition',
                'Sample outside declared domain', 'OutsideCell')
        require(coordinate not in by_coordinate, '/sample/condition', 'Duplicate lattice coordinate',
                'IdentityMismatch')
        by_coordinate[coordinate] = sample
    if len(by_coordinate) != len(expected) or any(item not in by_coordinate for item in expected):
        fail('OutsideCell', '/samples', 'Incomplete declared Cartesian lattice: %d missing' %
             sum(1 for item in expected if item not in by_coordinate))
    ordered = [by_coordinate[item] for item in expected]
    common = ordered[0]['record']
    for sample in ordered[1:]:
        record = sample['record']
        for key in ('geometryId', 'configId', 'reference', 'sourceType', 'provenance'):
            require(record[key] == common[key], '/sample/evidence/' + key,
                    'Node evidence must share map identity/metadata', 'IdentityMismatch')
        for key in ('ground', 'wheels', 'cooling', 'turbulenceModel', 'wallTreatment'):
            require(record['boundary'][key] == common['boundary'][key], '/sample/evidence/boundary/' + key,
                    'Boundary identity differs across samples', 'IdentityMismatch')
        for key in ('rho_kg_m3', 'nu_m2_s'):
            require(record['fluid'][key] == common['fluid'][key], '/sample/evidence/fluid',
                    'Common rho/nu required', 'IdentityMismatch')
    statuses = {sample['profile']['status'] for sample in ordered}
    require(len(statuses) == 1, '/qualityProfile', 'Mixed profile statuses rejected', 'QualityProfileUnapproved')
    status = statuses.pop()
    synthetic = status == 'fixture_only'
    approval_ref = ordered[0]['profile'].get('approvalRef')
    if status == 'approved':
        require(isinstance(approval_ref, str) and SAFE_ID.fullmatch(approval_ref) is not None,
                '/qualityProfile/approvalRef', 'Approved approval reference must be a safe artifact id',
                'QualityProfileUnapproved')
    artifact_root.mkdir()
    nodes = []
    node_artifacts = []
    for index, sample in enumerate(ordered):
        node_id = 'node_%d' % index
        record = sample['record']
        nodes.append({'id': node_id,
                      'condition': {axis: float(record['condition'][axis]) for axis in AXES},
                      'coefficients': record['canonical']['coefficients'],
                      'evidence': copy_artifacts(record, sample['result'].parent, artifact_root, node_id)})
        node_artifacts.append(artifact(node_id, 'node_evidence',
                                       {'nodeId': node_id,
                                        'resultPath': str(sample['result']),
                                        'resultSha256': sample['resultSha256'],
                                        'qualityPath': str(sample['qualityPath']),
                                        'qualitySha256': sample['qualitySha256'],
                                        'profilePath': str(sample['profilePath']),
                                        'profileSha256': sample['profileSha256']},
                                       artifact_root, synthetic))
    intervals = [[(value[0], value[0])] if len(value) == 1 else list(zip(value, value[1:]))
                 for value in coordinate_space]
    cells = []
    for index, bounds in enumerate(product(*intervals)):
        corners = [(low,) if low == high else (low, high) for low, high in bounds]
        node_ids = []
        for corner in product(*corners):
            coordinate = tuple(corner[i] for i in range(6))
            node_ids.append('node_%d' % expected.index(coordinate))
        cells.append({'id': 'cell_%d' % index,
                      'bounds': {axis: list(bounds[i]) for i, axis in enumerate(AXES)}, 'nodeIds': node_ids})
    aggregate = {}
    for name in c.QUALITY_LAYERS:
        states = [sample['gates'][name]['state'] for sample in ordered]
        state = 'pass' if all(item == 'pass' for item in states) else (
            'fail' if any(item == 'fail' for item in states) else 'unknown')
        aggregate[name] = {'state': state, 'evidenceRefs': [node['id'] for node in nodes] if state == 'pass' else [],
                           'reason': 'Aggregated from %d bound quality reports' % len(ordered)}
    rights_pass = all(sample['gates']['redistribution_allowed']['state'] == 'pass' for sample in ordered)
    complete = all(sample['record']['run'].get('execution') == 'complete'
                   and sample['record']['run'].get('recording') == 'sealed' for sample in ordered)
    local_status = 'allowed' if (status == 'approved' and rights_pass) else 'unknown'
    map_eligible = bool(status == 'approved' and not synthetic and rights_pass and complete and
                        all(aggregate[name]['state'] == 'pass' for name in c.QUALITY_LAYERS[:7]))
    profile = ordered[0]['profile']
    top_artifacts = [artifact('fluid_source', 'fluid', {'rho_kg_m3': common['fluid']['rho_kg_m3']},
                              artifact_root, synthetic),
                     artifact('rights_source', 'rights', {'localUse': local_status, 'redistribute': 'unknown'},
                              artifact_root, synthetic)] + node_artifacts
    if status == 'approved' and isinstance(profile.get('approvalRef'), str):
        top_artifacts.append(artifact(profile['approvalRef'], 'quality_profile_approval',
                                      {'approval': profile['approvalRef']}, artifact_root, synthetic,
                                      filename='quality_profile_approval'))
    document = {
        'schema': 'aeromap-component-cell-2',
        'id': map_id or 'cfd-map-fixture',
        'synthetic': synthetic,
        'provenance': common['provenance'],
        'sourceType': common['sourceType'],
        'geometryId': common['geometryId'],
        'configId': common['configId'],
        'reference': common['reference'],
        'fluid': {key: common['fluid'][key] for key in ('rho_kg_m3', 'nu_m2_s', 'provenance', 'sourceRef')},
        'coefficientOrder': ['Cx', 'Cy', 'Cz', 'CMx', 'CMy', 'CMz'],
        'domain': {'axes': {axis: {'mode': 'fixed' if len(axes[axis]) == 1 else 'active',
                                  'unit': UNITS[axis], 'values': axes[axis]} for axis in AXES},
                   'height': height,
                   'attitudeConvention': 'R_WB=Rz(psi)*Ry(theta)*Rx(phi)',
                   'relativeVelocityPoint': 'Q', 'wind': 'uniform_translation',
                   'rate': 'zero_only', 'staticExtension': False},
        'nodes': nodes,
        'cells': cells,
        'qualityProfile': {'profileId': profile['profileId'], 'status': status,
                           'approvalRef': profile.get('approvalRef'),
                           'reason': 'Aggregated from frozen, hash-bound sample quality reports'},
        'quality': aggregate,
        'mapEligible': map_eligible,
        'scientificState': 'unvalidated',
        'rights': {'localUse': local_status, 'redistribute': 'unknown', 'evidenceRef': 'rights_source'},
        'artifacts': top_artifacts,
        'consumerContract': 'ComponentAeroStageProvider',
    }
    document['fluid']['sourceRef'] = 'fluid_source'
    return document


def parse(args: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Build an admitted-only CFD aeromap lattice')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--height', required=True)
    parser.add_argument('--axis', action='append', nargs='+', required=True)
    parser.add_argument('--sample', action='append', nargs=3, required=True,
                        metavar=('RESULT_JSON', 'QUALITY_JSON', 'SHA256'))
    parser.add_argument('--id')
    return parser.parse_args(args)


def main(argv: list[str] | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    artifact_root = args.output.parent / (args.output.stem + '.artifacts')
    preexisting_artifacts = artifact_root.exists()
    try:
        require(args.output.is_absolute(), '/output', 'Absolute output path required', 'UnsafePath')
        require(not os.path.lexists(args.output), '/output', 'Existing output will not be overwritten', 'OutputExists')
        require(args.output.parent.is_dir(), '/output', 'Existing output parent required', 'UnsafePath')
        axes = axis_values(args.axis)
        height = read_height(args.height)
        samples = [load_pair(Path(result), Path(quality), sha) for result, quality, sha in args.sample]
        document = build(axes, height, samples, args.output, args.id)
        encoded = c.encoded(document)
        c.parse_document(encoded, args.output.parent)
        with args.output.open('xb') as stream:
            stream.write(encoded)
        return 0
    except c.ContractError as error:
        if not preexisting_artifacts and artifact_root.exists():
            shutil.rmtree(artifact_root, ignore_errors=True)
        sys.stderr.buffer.write(c.encoded(error.diagnostic()))
        return 2
    except (OSError, TypeError, ValueError) as error:
        if not preexisting_artifacts and artifact_root.exists():
            shutil.rmtree(artifact_root, ignore_errors=True)
        diagnostic = c.ContractError('AeromapIO', '', str(error)).diagnostic()
        sys.stderr.buffer.write(c.encoded(diagnostic))
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
