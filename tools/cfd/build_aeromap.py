"""Build a cfd aeromap lattice only from covered, traceable and admitted samples.

CLI: python -B -m tools.cfd.build_aeromap --results LIST.json --output NEW_MAP.json

LIST is `cfd-result-list-1`: declared six-axis domain values, plus one frozen
result+quality pair per Cartesian coordinate. Every node embeds its complete
cfd-sixwrench-evidence-1 record (artifacts inlined for synthetic fixtures), so a
node can be traced back to exactly one result file and quality report. Missing,
duplicate or out-of-domain coordinates are rejected; incomplete lattices never
get nodes filled in. A fixture_only profile may produce a synthetic
exploratory map but never mapEligible; real admission still requires an
approved profile, complete/sealed runs, passing engineering gates and local-use
rights. Thresholds and coordinate values are taken verbatim from the list,
never chosen after seeing results.
"""
from __future__ import annotations

import argparse
from itertools import product
import json
import math
import os
from pathlib import Path
import sys

from tools.cfd import contracts as c

AXES = ('U', 'beta', 'h', 'theta', 'phi', 'alpha')
UNITS = {'U': 'm/s', 'beta': 'rad', 'h': 'm', 'theta': 'rad', 'phi': 'rad', 'alpha': 'rad'}
PROFILE_STATUSES = ('approved', 'fixture_only')
MAX_BYTES = 64 * 1024 * 1024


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


def read_json(path: Path, where: str) -> tuple[dict, bytes]:
    require(path.is_absolute() and path.is_file(), where, 'Existing absolute JSON path required', 'UnsafePath')
    with c.locked_read(path, max_bytes=MAX_BYTES) as raw:
        pass
    value = c.strict_json(raw)
    require(isinstance(value, dict), where, 'JSON object required')
    return value, raw


def read_domain(value: dict) -> dict[str, list[float]]:
    domain = value.get('domain')
    require(isinstance(domain, dict) and set(domain) == set(AXES), '/domain', 'Explicit six-axis domain required')
    axes: dict[str, list[float]] = {}
    for axis in AXES:
        values = domain[axis]
        require(isinstance(values, list) and values, '/domain/' + axis, 'Axis values required')
        parsed = [number(item, '/domain/' + axis, positive=axis in ('U', 'h')) for item in values]
        require(parsed == sorted(parsed) and len(set(parsed)) == len(parsed), '/domain/' + axis,
                'Strictly increasing distinct axis values required')
        axes[axis] = parsed
    expected = math.prod(len(values) for values in axes.values())
    require(expected <= 4096, '/domain', 'At most 4096 lattice nodes are supported')
    return axes


def read_samples(value: dict) -> list[dict]:
    samples = value.get('samples')
    require(isinstance(samples, list) and samples, '/samples', 'At least one frozen sample required')
    require(len(samples) <= 4096, '/samples', 'Too many samples')
    parsed = []
    for index, sample in enumerate(samples):
        where = '/samples/%d' % index
        require(isinstance(sample, dict) and set(sample) >= {'result', 'quality', 'sha256'}, where,
                'result/quality/sha256 required')
        require(isinstance(sample['sha256'], str) and len(sample['sha256']) == 64, where + '/sha256',
                'Declared result SHA-256 required')
        result_path = (Path(sample['result'])).resolve() if not Path(sample['result']).is_absolute() else Path(sample['result'])
        quality_path = (Path(sample['quality'])).resolve() if not Path(sample['quality']).is_absolute() else Path(sample['quality'])
        require(result_path.is_absolute() and quality_path.is_absolute(), where, 'Sample paths must resolve')
        parsed.append({'result': result_path, 'quality': quality_path, 'sha256': sample['sha256']})
    return parsed


def load_record(sample: dict, where: str) -> dict:
    _value, raw = read_json(sample['result'], where + '/result')
    require(c.digest(raw) == sample['sha256'], where + '/sha256', 'Result bytes changed since freeze', 'HashMismatch')
    record = c.parse_document(raw, sample['result'].parent)
    require(record.get('schema') == 'cfd-sixwrench-evidence-1', where, 'Frozen wrench evidence required',
            'UnknownSchema')
    return record


def load_quality(sample: dict, where: str, record: dict) -> dict:
    quality, _raw = read_json(sample['quality'], where + '/quality')
    require(quality.get('schema') == 'cfd-quality-1', where + '/quality', 'cfd-quality-1 report required',
            'UnknownSchema')
    gates = quality.get('gates')
    require(isinstance(gates, dict) and set(gates) == set(c.QUALITY_LAYERS), where + '/quality/gates',
            'All nine quality layers required')
    for name in c.QUALITY_LAYERS[:7]:
        gate = gates[name]
        require(isinstance(gate, dict) and gate.get('state') in ('pass', 'fail', 'unknown'),
                where + '/quality/gates/' + name, 'Gate state required')
        require(gate['state'] == 'pass', where + '/quality/gates/' + name,
                'Sample is not admitted: %s is %s' % (name, gate['state']), 'QualityGateFailed')
    profile = quality.get('profile')
    require(isinstance(profile, dict) and profile.get('status') in PROFILE_STATUSES, where + '/quality/profile',
            'Approved or fixture_only profile required', 'QualityProfileUnapproved')
    if profile['status'] == 'fixture_only':
        require(record.get('synthetic') is True, where, 'fixture_only profile can only cover synthetic records',
                'ProvenanceMismatch')
    else:
        require(record.get('synthetic') is False, where, 'Approved profile cannot cover synthetic records',
                'ProvenanceMismatch')
        require(isinstance(profile.get('approvalRef'), str) and profile['approvalRef'], where + '/quality/profile',
                'Approved profile requires an approval reference', 'QualityProfileUnapproved')
    return quality


def copy_evidence_artifacts(record: dict, source_root: Path, artifact_root: Path, prefix: str) -> dict:
    evidence = json.loads(json.dumps(record))
    copied = []
    for artifact in evidence.get('artifacts', []):
        if artifact.get('inlineUtf8') is not None:
            copied.append(artifact)
            continue
        relative = artifact.get('path')
        require(isinstance(relative, str) and relative and not os.path.isabs(relative), '/evidence/artifacts',
                'Relative artifact path required', 'UnsafePath')
        target = source_root.joinpath(*c.safe_relative(relative))
        require(target.is_file(), '/evidence/artifacts', 'Node artifact missing', 'MissingField')
        with c.locked_read(target, max_bytes=MAX_BYTES) as raw:
            pass
        require(len(raw) == artifact.get('bytes') and c.digest(raw) == artifact.get('sha256'),
                '/evidence/artifacts', 'Node artifact bytes changed since freeze', 'HashMismatch')
        destination = artifact_root / prefix / Path(*c.safe_relative(relative))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
        artifact.update(path=str(Path(artifact_root.name) / prefix / Path(*c.safe_relative(relative))).replace(os.sep, '/'))
        copied.append(artifact)
    evidence['artifacts'] = copied
    return evidence


def inline_artifact(identifier: str, role: str, payload: dict) -> dict:
    text = json.dumps(payload, allow_nan=False, sort_keys=True, ensure_ascii=False)
    raw = text.encode('utf-8')
    return {'id': identifier, 'path': None, 'inlineUtf8': text, 'role': role,
            'bytes': len(raw), 'sha256': c.digest(raw)}


def axis_entries(axes: dict[str, list[float]]) -> dict:
    return {axis: {'mode': 'fixed' if len(axes[axis]) == 1 else 'active',
                   'unit': UNITS[axis], 'values': axes[axis]} for axis in AXES}


def build(values: dict, samples: list[dict], output: Path) -> dict:
    artifact_root = output.parent / (output.stem + '.artifacts')
    require(not artifact_root.exists(), '/output', 'Map artifact directory already exists', 'OutputExists')
    artifact_root.mkdir()
    axes = read_domain(values)
    coordinate_space = [axes[axis] for axis in AXES]
    expected = list(product(*coordinate_space))
    node_samples: dict[tuple[float, ...], dict] = {}
    for index, sample in enumerate(samples):
        where = '/samples/%d' % index
        record = load_record(sample, where)
        condition = record.get('condition')
        require(isinstance(condition, dict) and set(condition) == set(AXES), where + '/condition',
                'Six declared condition axes required', 'MissingField')
        coordinate = tuple(float(condition[axis]) for axis in AXES)
        require(all(coordinate[i] in coordinate_space[i] for i in range(6)), where + '/condition',
                'Sample condition is outside the declared domain', 'OutsideCell')
        require(coordinate not in node_samples, where + '/condition', 'Duplicate lattice coordinate',
                'IdentityMismatch')
        node_samples[coordinate] = {'sample': sample, 'record': record, 'index': index}
    if len(node_samples) != len(expected) or any(item not in node_samples for item in expected):
        missing = [item for item in expected if item not in node_samples]
        fail('OutsideCell', '/samples', 'Incomplete declared Cartesian lattice: %d missing coordinate(s)' % len(missing))
    ordered = [node_samples[item] for item in expected]
    common = ordered[0]['record']
    for item in ordered[1:]:
        record = item['record']
        for key in ('geometryId', 'configId', 'reference', 'sourceType', 'provenance'):
            require(record[key] == common[key], '/nodes/evidence/' + key,
                    'Node evidence must share map identity/metadata', 'IdentityMismatch')
        for key in ('ground', 'wheels', 'cooling', 'turbulenceModel', 'wallTreatment'):
            require(record['boundary'][key] == common['boundary'][key], '/nodes/evidence/boundary/' + key,
                    'Boundary condition identity differs across samples', 'IdentityMismatch')
        for key in ('rho_kg_m3', 'nu_m2_s'):
            require(record['fluid'][key] == common['fluid'][key], '/nodes/evidence/fluid',
                    'Common rho/nu required', 'IdentityMismatch')
    profiles = {load_quality(item['sample'], '/nodes/%d' % i, item['record'])['profile']['status']
                for i, item in enumerate(ordered)}
    require(len(profiles) == 1, '/qualityProfile', 'Mixed sample profile statuses rejected', 'QualityProfileUnapproved')
    status = profiles.pop()
    qualities = [load_quality(item['sample'], '/nodes/%d' % i, item['record']) for i, item in enumerate(ordered)]
    node_artifacts = []
    nodes = []
    for index, item in enumerate(ordered):
        node_id = 'node_%d' % index
        condition = {axis: float(item['record']['condition'][axis]) for axis in AXES}
        coefficients = item['record']['canonical']['coefficients']
        nodes.append({'id': node_id, 'condition': condition, 'coefficients': coefficients,
                      'evidence': copy_evidence_artifacts(item['record'], item['sample']['result'].parent,
                                                          artifact_root, node_id)})
        node_artifacts.append(inline_artifact(node_id, 'node_evidence', {'nodeId': node_id,
                                                                        'result': str(item['sample']['result'])}))
    intervals = [[(value[0], value[0])] if len(value) == 1 else list(zip(value, value[1:]))
                 for value in coordinate_space]
    cells = []
    for index, bounds in enumerate(product(*intervals)):
        corners = [(low,) if low == high else (low, high) for low, high in bounds]
        node_ids = []
        for corner in product(*corners):
            position = tuple(coordinate_space[i].index(corner[i]) for i in range(6))
            node_ids.append('node_%d' % expected.index(tuple(coordinate_space[i][position[i]] for i in range(6))))
        cells.append({'id': 'cell_%d' % index, 'bounds': {axis: list(bounds[i]) for i, axis in enumerate(AXES)},
                      'nodeIds': node_ids})
    aggregate = {}
    for name in c.QUALITY_LAYERS:
        states = [quality['gates'][name]['state'] for quality in qualities]
        state = 'pass' if all(item == 'pass' for item in states) else (
            'fail' if any(item == 'fail' for item in states) else 'unknown')
        aggregate[name] = {'state': state, 'evidenceRefs': [node['id'] for node in nodes] if state == 'pass' else [],
                           'reason': 'Aggregated from %d frozen sample reports' % len(qualities)}
    rights_status = 'allowed' if all(quality['gates']['redistribution_allowed']['state'] == 'pass'
                                     for quality in qualities) else 'unknown'
    local_status = 'allowed' if status == 'approved' else 'unknown'
    map_eligible = (status == 'approved' and not nodes[0]['evidence']['synthetic']
                    and local_status == 'allowed'
                    and all(aggregate[name]['state'] == 'pass' for name in c.QUALITY_LAYERS[:7]))
    profile = qualities[0]['profile']
    document = {
        'schema': 'aeromap-component-cell-2',
        'id': values.get('id') if isinstance(values.get('id'), str) and values['id'] else 'cfd-map-fixture',
        'synthetic': bool(nodes[0]['evidence']['synthetic']),
        'provenance': common['provenance'],
        'sourceType': common['sourceType'],
        'geometryId': common['geometryId'],
        'configId': common['configId'],
        'reference': common['reference'],
        'fluid': {key: common['fluid'][key] for key in ('rho_kg_m3', 'nu_m2_s', 'provenance', 'sourceRef')},
        'coefficientOrder': ['Cx', 'Cy', 'Cz', 'CMx', 'CMy', 'CMz'],
        'domain': {'axes': axis_entries(axes),
                   'height': {'groundPointWorld_m': [0., 0., 0.], 'groundNormalWorld': [0., 0., 1.],
                              'pointBodyFromO_m': [0., 0., 0.],
                              'pointMeaning': 'Q reference point projected to the fixed ground plane'},
                   'attitudeConvention': 'R_WB=Rz(psi)*Ry(theta)*Rx(phi)',
                   'relativeVelocityPoint': 'Q', 'wind': 'uniform_translation',
                   'rate': 'zero_only', 'staticExtension': False},
        'nodes': nodes,
        'cells': cells,
        'qualityProfile': {'profileId': profile['profileId'], 'status': status,
                           'approvalRef': profile.get('approvalRef'),
                           'reason': 'Aggregated from frozen sample quality reports; no post-hoc gate selection'},
        'quality': aggregate,
        'mapEligible': bool(map_eligible),
        'scientificState': 'unvalidated',
        'rights': {'localUse': local_status, 'redistribute': rights_status, 'evidenceRef': 'rights_source'},
        'artifacts': [inline_artifact('fluid_source', 'fluid', {'rho_kg_m3': common['fluid']['rho_kg_m3']}),
                      inline_artifact('rights_source', 'rights', {'localUse': local_status,
                                                                  'redistribute': rights_status})] + node_artifacts,
        'consumerContract': 'ComponentAeroStageProvider',
    }
    document['fluid']['sourceRef'] = 'fluid_source'
    return document


def parse(args: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Build an admitted-only CFD aeromap lattice')
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    return parser.parse_args(args)


def main(argv: list[str] | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        require(args.results.is_absolute() and args.output.is_absolute(), '/args',
                'Absolute results/output paths required', 'UnsafePath')
        require(not os.path.lexists(args.output), '/output', 'Existing output will not be overwritten', 'OutputExists')
        require(args.output.parent.is_dir(), '/output', 'Existing output parent required', 'UnsafePath')
        values, _raw = read_json(args.results, '/results')
        require(values.get('schema') == 'cfd-result-list-1', '/results/schema', 'cfd-result-list-1 required',
                'UnknownSchema')
        samples = read_samples(values)
        document = build(values, samples, args.output)
        encoded = c.encoded(document)
        c.parse_document(encoded, args.output.parent)
        with args.output.open('xb') as stream:
            stream.write(encoded)
        return 0
    except c.ContractError as error:
        sys.stderr.buffer.write(c.encoded(error.diagnostic()))
        return 2
    except OSError as error:
        diagnostic = c.ContractError('AeromapIO', '', str(error)).diagnostic()
        sys.stderr.buffer.write(c.encoded(diagnostic))
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
