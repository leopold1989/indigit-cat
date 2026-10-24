"""Evaluate declared CFD quality evidence without granting scientific admission.

CLI: python -B -m tools.cfd.quality --result RESULT.json --profile PROFILE.json --output NEW_QUALITY.json

This evaluator reads a frozen cfd-sixwrench-evidence-1 record (or a read-only
legacy C validation summary) plus its declared artifacts, applies one explicit
quality profile, and writes a cfd-quality-1 report. Gate states are computed
from source bytes and histories; missing evidence is reported as unknown/fail,
never filled with defaults. Only nine DES-036 layers are reported:
raw_available, traceable, mesh_valid, iteration_established, grid_qualified,
cell_covered, consumer_compatible, scientific_validated, redistribution_allowed.

Admission rules: an unapproved or PROPOSED/UNFROZEN profile is rejected with
QualityProfileUnapproved; a fixture_only profile may compute gate outcomes for
isolated fixtures but can never report map_eligible or an approved profile.
Scientific validation is never inferred from engineering gates. Thresholds are
read verbatim from the pre-registered profile; this module never selects a gate
after seeing results.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import os
from pathlib import Path
import sys

from tools.cfd import contracts as c

COMPONENTS = ('Cx', 'Cy', 'Cz', 'CMx', 'CMy', 'CMz')
QUALITY_LAYERS = c.QUALITY_LAYERS[:7]
STATUSES = ('approved', 'PROPOSED_UNFROZEN', 'fixture_only')
MAX_BYTES = 64 * 1024 * 1024


def fail(code: str, where: str, reason: str) -> None:
    raise c.ContractError(code, where, reason)


def require(ok: bool, where: str, reason: str, code: str = 'InvalidType') -> None:
    if not ok:
        fail(code, where, reason)


def read_json(path: Path, where: str) -> tuple[c.Record, str, bytes]:
    require(path.is_absolute() and path.is_file(), where, 'Existing absolute JSON path required', 'UnsafePath')
    with c.locked_read(path, max_bytes=MAX_BYTES) as raw:
        pass
    digest = c.digest(raw)
    value = c.strict_json(raw)
    return value, digest, raw


def number(value, where: str, *, positive: bool = False) -> float:
    require(isinstance(value, (int, float)) and not isinstance(value, bool), where, 'Numeric value required')
    result = float(value)
    require(math.isfinite(result), where, 'Finite numeric value required', 'NonFinite')
    if positive:
        require(result > 0, where, 'Positive numeric value required')
    return result


def positive_int(value, where: str) -> int:
    require(isinstance(value, int) and not isinstance(value, bool) and value > 0, where, 'Positive integer required')
    return value


def vector(value, where: str, length: int = 6) -> list[float]:
    require(isinstance(value, list) and len(value) == length, where,
            '%d finite components required' % length)
    return [number(v, where, positive=False) for v in value]


def scale_vector(value, where: str) -> tuple[float, ...]:
    require(isinstance(value, dict) and set(value) == set(COMPONENTS), where, 'Explicit six-component scale required')
    return tuple(number(value[k], where + '/' + k, positive=True) for k in COMPONENTS)


def read_profile(path: Path) -> tuple[dict, str]:
    value, digest, _raw = read_json(path, '/profile')
    require(isinstance(value, dict), '/profile', 'Profile object required')
    allowed = {'schema', 'profileId', 'status', 'approvalRef', 'nearZeroScale', 'iteration', 'grid',
               'coverage', 'reference'}
    require(set(value) <= allowed, '/profile', 'Unknown profile keys rejected: ' + ', '.join(sorted(set(value) - allowed)))
    require(value.get('schema') == 'cfd-quality-profile-1', '/profile/schema', 'Closed profile schema required')
    require(isinstance(value.get('profileId'), str) and value['profileId'].strip(), '/profile/profileId', 'Profile id required')
    status = value.get('status')
    require(status in STATUSES, '/profile/status', 'Known profile status required')
    approval = value.get('approvalRef')
    require(approval is None or (isinstance(approval, str) and approval.strip()), '/profile/approvalRef',
            'Explicit approval reference or null')
    if status == 'approved':
        require(approval is not None, '/profile/approvalRef', 'Approved profile requires an approval reference',
                'QualityProfileUnapproved')
    else:
        require(approval is None, '/profile/approvalRef', 'Unapproved profile cannot declare an approval reference',
                'QualityProfileUnapproved')
    value['_nearZeroScale'] = scale_vector(value.get('nearZeroScale'), '/profile/nearZeroScale')
    iteration = value.get('iteration')
    require(isinstance(iteration, dict), '/profile/iteration', 'Iteration profile required')
    expected_iteration = {'requiredRecords', 'window', 'stabilityRelative', 'residualAbsolute', 'residualDropRatio',
                          'massImbalance'}
    require(set(iteration) == expected_iteration, '/profile/iteration', 'Exact iteration profile keys required')
    value['_iteration'] = {
        'requiredRecords': positive_int(iteration['requiredRecords'], '/profile/iteration/requiredRecords'),
        'window': positive_int(iteration['window'], '/profile/iteration/window'),
        'stabilityRelative': number(iteration['stabilityRelative'], '/profile/iteration/stabilityRelative', positive=True),
        'residualAbsolute': number(iteration['residualAbsolute'], '/profile/iteration/residualAbsolute', positive=True),
        'residualDropRatio': number(iteration['residualDropRatio'], '/profile/iteration/residualDropRatio', positive=True),
        'massImbalance': number(iteration['massImbalance'], '/profile/iteration/massImbalance', positive=True),
    }
    grid = value.get('grid')
    require(isinstance(grid, dict) and set(grid) == {'tolerance', 'requiredLevels'}, '/profile/grid',
            'Exact grid profile keys required')
    value['_grid'] = {'tolerance': number(grid['tolerance'], '/profile/grid/tolerance', positive=True),
                      'requiredLevels': positive_int(grid['requiredLevels'], '/profile/grid/requiredLevels')}
    require(value['_grid']['requiredLevels'] >= 3, '/profile/grid/requiredLevels', 'At least three levels required')
    require(value['_grid']['tolerance'] <= .02, '/profile/grid/tolerance',
            'A profile cannot loosen the frozen 2% grid gate', 'QualityProfileUnapproved')
    coverage = value.get('coverage')
    require(isinstance(coverage, dict) and set(coverage) == {'requireComplete'}, '/profile/coverage',
            'Explicit coverage requirement required')
    require(isinstance(coverage['requireComplete'], bool), '/profile/coverage/requireComplete', 'Boolean required')
    reference = value.get('reference')
    require(isinstance(reference, dict) and set(reference) == {'requireIndependentReference', 'requireUncertainty'},
            '/profile/reference', 'Explicit reference requirement required')
    require(isinstance(reference['requireIndependentReference'], bool) and isinstance(reference['requireUncertainty'], bool),
            '/profile/reference', 'Boolean requirements required')
    if status == 'PROPOSED_UNFROZEN':
        fail('QualityProfileUnapproved', '/profile/status',
             'PROPOSED/UNFROZEN profile cannot evaluate or admit real data; an approved profile is required')
    value['_status'] = status
    value['_reference'] = dict(reference)
    return value, digest


def gate(state: str, method: str, *, threshold=None, observed=None, sources=(), reason='') -> dict:
    require(state in ('pass', 'fail', 'unknown'), '/gates', 'Known gate state required')
    return {'state': state, 'method': method, 'threshold': threshold, 'observed': observed,
            'sources': list(sources), 'reason': reason}


def resolve_artifact(result: dict, result_dir: Path, role: str) -> tuple[dict, Path, bytes]:
    matches = [a for a in result['artifacts'] if a.get('role') == role]
    require(len(matches) == 1, '/artifacts', 'Exactly one ' + role + ' artifact required', 'MissingField')
    artifact = matches[0]
    relative = artifact.get('path')
    require(isinstance(relative, str) and relative and not os.path.isabs(relative), '/artifacts',
            'Relative artifact path required', 'UnsafePath')
    target = result_dir.joinpath(*c.safe_relative(relative))
    require(target.is_file(), '/artifacts/' + role, 'Declared artifact missing', 'MissingField')
    with c.locked_read(target, max_bytes=MAX_BYTES) as raw:
        pass
    require(len(raw) == artifact.get('bytes') and c.digest(raw) == artifact.get('sha256'),
            '/artifacts/' + role, 'Artifact bytes changed since freeze', 'HashMismatch')
    return artifact, target, raw


def read_artifact_json(result: dict, result_dir: Path, role: str) -> tuple[dict, str]:
    artifact, target, raw = resolve_artifact(result, result_dir, role)
    value = c.strict_json(raw)
    require(isinstance(value, dict), '/artifacts/' + role, 'Artifact JSON object required')
    return value, c.digest(raw)


def verify_artifact(artifact: dict, result_dir: Path) -> None:
    inline = artifact.get('inlineUtf8')
    if inline is not None:
        require(isinstance(inline, str), '/artifacts', 'Inline artifact text required')
        raw = inline.encode('utf-8')
        require(len(raw) == artifact.get('bytes') and c.digest(raw) == artifact.get('sha256'),
                '/artifacts/' + str(artifact.get('id')), 'Inline artifact bytes changed since freeze', 'HashMismatch')
        return
    relative = artifact.get('path')
    require(isinstance(relative, str) and relative and not os.path.isabs(relative), '/artifacts',
            'Relative artifact path required', 'UnsafePath')
    target = result_dir.joinpath(*c.safe_relative(relative))
    require(target.is_file(), '/artifacts/' + str(artifact.get('id')), 'Declared artifact missing', 'MissingField')
    with c.locked_read(target, max_bytes=MAX_BYTES) as raw:
        pass
    require(len(raw) == artifact.get('bytes') and c.digest(raw) == artifact.get('sha256'),
            '/artifacts/' + str(artifact.get('id')), 'Artifact bytes changed since freeze', 'HashMismatch')


def verify_raw_available(result: dict, result_dir: Path) -> dict:
    declared = result.get('artifacts')
    require(isinstance(declared, list) and declared, '/artifacts', 'Declared artifacts required')
    for artifact in declared:
        require(isinstance(artifact, dict), '/artifacts', 'Artifact object required')
        verify_artifact(artifact, result_dir)
    loads = result.get('loads', {}).get('total', {})
    force = vector(loads.get('force'), '/loads/total/force', 3)
    moment = vector(loads.get('moment'), '/loads/total/moment', 3)
    return gate('pass', 'all declared source artifacts exist with frozen bytes and six raw components are finite',
                observed={'artifacts': len(declared), 'force': force, 'moment': moment},
                sources=[str(a.get('id') or a.get('path') or '') for a in declared])


def verify_traceable(result: dict) -> dict:
    run = result.get('run', {})
    for key in ('jobId', 'runId', 'generation', 'flowRegime', 'solverVersion', 'execution', 'recording'):
        require(key in run, '/run/' + key, 'Traceability identity missing', 'MissingField')
    require(isinstance(run['jobId'], str) and run['jobId'] and isinstance(run['runId'], str) and run['runId'],
            '/run', 'Job/run identity required')
    canonical = vector(result.get('canonical', {}).get('coefficients'), '/canonical/coefficients')
    return gate('pass', 'frozen job/run identity, execution/recording metadata and six canonical components present',
                observed={'jobId': run['jobId'], 'runId': run['runId'], 'generation': run['generation'],
                          'canonical': canonical}, sources=['result.json'])


def verify_mesh(result: dict, result_dir: Path) -> dict:
    volume, digest = read_artifact_json(result, result_dir, 'parsed_volume_fields')
    cells = volume.get('cellVolumes_m3')
    require(isinstance(cells, list) and cells, '/volume/cellVolumes_m3', 'Cell volumes required', 'MissingField')
    volumes = [number(v, '/volume/cellVolumes_m3', positive=True) for v in cells]
    faces = volume.get('faces')
    require(isinstance(faces, list) and faces, '/volume/faces', 'Face table required', 'BadTopology')
    owner = volume.get('owner')
    neighbour = volume.get('neighbour')
    require(isinstance(owner, list) and len(owner) == len(faces), '/volume/owner',
            'Owner list must match the face list', 'BadTopology')
    require(isinstance(neighbour, list) and len(neighbour) < len(faces), '/volume/neighbour',
            'Neighbour list must be a strict internal-face prefix', 'BadTopology')
    patches = volume.get('patches')
    require(isinstance(patches, list) and patches, '/volume/patches', 'Patch table required', 'MissingField')
    # IMPORTER CONTRACT: boundary faces follow every internal face, so the first
    # patch starts at len(neighbour), never at zero.
    start = len(neighbour)
    for patch in patches:
        require(isinstance(patch, dict) and set(patch) >= {'name', 'startFace', 'nFaces'}, '/volume/patches',
                'Patch identity required')
        require(patch['startFace'] == start and patch['nFaces'] > 0, '/volume/patches',
                'Boundary patch must start at the first non-internal face and be contiguous', 'BadTopology')
        start += patch['nFaces']
        require(start <= len(faces), '/volume/patches', 'Patch exceeds faces', 'BadTopology')
    require(start == len(faces), '/volume/patches', 'Boundary coverage incomplete', 'BadTopology')
    return gate('pass', 'parsed positive cell volumes, internal-prefix neighbour and contiguous boundary patches',
                observed={'cells': len(volumes), 'minimumVolume': min(volumes), 'owner': len(owner),
                          'neighbour': len(neighbour), 'faces': len(faces),
                          'patches': [p['name'] for p in patches]},
                sources=['parsed_volume_fields:' + digest])


RESIDUAL_FIELDS = ('Ux', 'Uy', 'Uz', 'k', 'omega', 'p')
MASS_FIELDS = ('inlet', 'outlet', 'other')


def verify_iteration(result: dict, result_dir: Path, profile: dict, scales: tuple[float, ...]) -> dict:
    settings = profile['_iteration']
    history, digest = read_artifact_json(result, result_dir, 'iteration_history')
    records = history.get('records')
    require(isinstance(records, list), '/history/records', 'Iteration history required', 'MissingField')
    if len(records) < settings['requiredRecords']:
        return gate('fail', 'fixed outer-iteration history at one declared checkpoint',
                    threshold={'requiredRecords': settings['requiredRecords'], 'window': settings['window']},
                    observed={'records': len(records)}, sources=['iteration_history:' + digest],
                    reason='Iteration evidence incomplete: %d of %d required records'
                           % (len(records), settings['requiredRecords']))
    window = settings['window']
    if window > len(records) or len(records) < 2 * window:
        return gate('fail', 'fixed outer-iteration history at one declared checkpoint',
                    threshold={'window': window}, observed={'records': len(records)},
                    sources=['iteration_history:' + digest],
                    reason='Iteration history too short for two complete stability windows')
    tail = min(200, len(records))
    coefficients = []
    residual_max = {field: 0. for field in RESIDUAL_FIELDS}
    residual_initial = {}
    mass_ratios = []
    for index, record in enumerate(records):
        require(isinstance(record, dict), '/history/records', 'Record object required')
        coefficients.append(vector(record.get('coefficients'), '/history/records/coefficients'))
        residuals = record.get('residuals')
        require(isinstance(residuals, dict) and set(residuals) == set(RESIDUAL_FIELDS),
                '/history/records/residuals', 'Residual evidence must contain exactly all six fields: '
                + ', '.join(RESIDUAL_FIELDS), 'MissingField')
        for field in RESIDUAL_FIELDS:
            value = residuals[field]
            require(isinstance(value, dict) and set(value) == {'initial', 'final'},
                    '/history/records/residuals', 'Residual initial/final pair required')
            initial = number(value['initial'], '/history/records/residuals', positive=True)
            final = number(value['final'], '/history/records/residuals')
            require(final >= 0, '/history/records/residuals', 'Negative residual values rejected', 'BadValue')
            if index == 0:
                residual_initial[field] = initial
            if index >= len(records) - tail:
                residual_max[field] = max(residual_max[field], final)
        flux = record.get('massFlux')
        require(isinstance(flux, dict) and set(flux) == set(MASS_FIELDS),
                '/history/records/massFlux', 'Mass flux evidence must contain inlet/outlet/other', 'MissingField')
        values = {field: number(flux[field], '/history/records/massFlux') for field in MASS_FIELDS}
        require(values['inlet'] > 0, '/history/records/massFlux', 'Positive inlet mass flux required', 'BadValue')
        if index >= len(records) - tail:
            mass_ratios.append(abs(math.fsum(values.values())) / values['inlet'])
    failing = [field for field in RESIDUAL_FIELDS
               if residual_max[field] > settings['residualAbsolute']
               or residual_max[field] / residual_initial[field] > settings['residualDropRatio']]
    residual_threshold = {'residualAbsolute': settings['residualAbsolute'],
                          'residualDropRatio': settings['residualDropRatio'], 'lastRecords': tail}
    if failing:
        return gate('fail', 'maximum residual over the last 200 fixed records: absolute value and drop ratio',
                    threshold=residual_threshold,
                    observed={'failingFields': failing,
                              'maxima': {field: residual_max[field] for field in RESIDUAL_FIELDS}},
                    sources=['iteration_history:' + digest],
                    reason='Residual evidence fails over the last %d records: %s' % (tail, ', '.join(failing)))
    worst_mass = max(mass_ratios) if mass_ratios else 0.
    if worst_mass > settings['massImbalance'] and not math.isclose(
            worst_mass, settings['massImbalance'], rel_tol=1e-9, abs_tol=0.):
        return gate('fail', 'mass conservation on the last 200 fixed records',
                    threshold={'massImbalance': settings['massImbalance'], 'lastRecords': tail},
                    observed={'worstImbalanceRatio': worst_mass}, sources=['iteration_history:' + digest],
                    reason='Mass imbalance exceeds the pre-registered bound; missing flow is not zero')
    # Midpoint checkpoint and the two final complete windows are frozen before
    # execution; both comparisons must stay inside the pre-registered bound.
    last = coefficients[-window:]
    previous = coefficients[-2 * window:-window]
    midpoint_end = max(window, len(records) // 2)
    midpoint = coefficients[midpoint_end - window:midpoint_end]
    means_last = [math.fsum(v[j] for v in last) / window for j in range(6)]
    means_previous = [math.fsum(v[j] for v in previous) / window for j in range(6)]
    means_midpoint = [math.fsum(v[j] for v in midpoint) / window for j in range(6)]
    deviations = []
    for j in range(6):
        scale = max(abs(means_last[j]), scales[j])
        checkpoint = abs(means_last[j] - means_midpoint[j]) / scale
        window_delta = abs(means_last[j] - means_previous[j]) / scale
        std = math.sqrt(math.fsum((v[j] - means_last[j]) ** 2 for v in last) / window)
        stability = std / scale
        deviations.append({'component': COMPONENTS[j], 'checkpointRelative': checkpoint,
                           'finalWindowRelative': window_delta,
                           'populationStdRelative': stability, 'scale': scale})
    worst_checkpoint = max(d['checkpointRelative'] for d in deviations)
    worst_window = max(d['finalWindowRelative'] for d in deviations)
    worst_std = max(d['populationStdRelative'] for d in deviations)
    threshold = {'stabilityRelative': settings['stabilityRelative'], 'window': window,
                 'checkpoint': 'midpoint window vs final window'}
    if worst_checkpoint > settings['stabilityRelative'] or worst_window > settings['stabilityRelative']:
        return gate('fail', 'midpoint checkpoint and two final even windows: change and population std',
                    threshold=threshold,
                    observed={'worstCheckpointRelative': worst_checkpoint,
                              'worstFinalWindowRelative': worst_window, 'components': deviations},
                    sources=['iteration_history:' + digest],
                    reason='Loads not stable: checkpoint or final-window change exceeds the pre-registered relative bound')
    if worst_std > settings['stabilityRelative']:
        return gate('fail', 'midpoint checkpoint and two final even windows: change and population std',
                    threshold=threshold,
                    observed={'worstPopulationStdRelative': worst_std, 'components': deviations},
                    sources=['iteration_history:' + digest],
                    reason='Loads not stable: within-window population std exceeds the pre-registered bound')
    return gate('pass', 'six-field residuals over the last 200 records, mass conservation, midpoint checkpoint and '
                        'two final even windows',
                threshold={'residuals': residual_threshold,
                           'massImbalance': settings['massImbalance'],
                           'stabilityRelative': settings['stabilityRelative'], 'window': window},
                observed={'records': len(records), 'worstMassImbalance': worst_mass,
                          'worstCheckpointRelative': worst_checkpoint,
                          'worstFinalWindowRelative': worst_window,
                          'worstPopulationStdRelative': worst_std, 'components': deviations},
                sources=['iteration_history:' + digest])


def verify_grid(result: dict, result_dir: Path, profile: dict, scales: tuple[float, ...]) -> dict:
    settings = profile['_grid']
    study, digest = read_artifact_json(result, result_dir, 'grid_study')
    levels = study.get('levels')
    require(isinstance(levels, list), '/grid/levels', 'Grid levels required', 'MissingField')
    if len(levels) < settings['requiredLevels']:
        return gate('fail', 'same-family three-grid study with fixed reference scales',
                    threshold={'requiredLevels': settings['requiredLevels'], 'tolerance': settings['tolerance']},
                    observed={'levels': len(levels)}, sources=['grid_study:' + digest],
                    reason='Grid study has %d levels, %d required' % (len(levels), settings['requiredLevels']))
    parsed = []
    for level in levels:
        require(isinstance(level, dict) and set(level) >= {'gridId', 'h', 'coefficients', 'iteration_established'},
                '/grid/levels', 'Explicit grid level evidence required')
        require(isinstance(level['gridId'], str) and level['gridId'], '/grid/levels/gridId', 'Grid identity required')
        h = number(level['h'], '/grid/levels/h', positive=True)
        coefficients = vector(level['coefficients'], '/grid/levels/coefficients')
        require(isinstance(level['iteration_established'], bool), '/grid/levels/iteration_established',
                'Iteration gate evidence for each grid required')
        parsed.append((h, coefficients, level['iteration_established']))
    if any(not item[2] for item in parsed):
        return gate('fail', 'same-family three-grid study with fixed reference scales',
                    observed={'levels': [{'h': item[0], 'iterationEstablished': item[2]} for item in parsed]},
                    sources=['grid_study:' + digest],
                    reason='At least one grid has no established iteration evidence')
    parsed.sort(key=lambda item: item[0], reverse=True)
    require(len({item[0] for item in parsed}) == len(parsed), '/grid/levels/h', 'Distinct grid resolutions required')
    mid = parsed[-2][1]
    fine = parsed[-1][1]
    errors = []
    for j in range(6):
        denominator = max(abs(fine[j]), scales[j])
        errors.append({'component': COMPONENTS[j], 'error': abs(mid[j] - fine[j]) / denominator,
                       'mid': mid[j], 'fine': fine[j], 'scale': denominator})
    worst = max(item['error'] for item in errors)
    threshold = {'tolerance': settings['tolerance'], 'scales': dict(zip(COMPONENTS, scales))}
    if worst > settings['tolerance']:
        return gate('fail', 'six-component AND of |Cmid-Cfine|/max(|Cfine|,S_C) from the frozen levels',
                    threshold=threshold, observed={'worstError': worst, 'components': errors},
                    sources=['grid_study:' + digest],
                    reason='Grid evidence exceeds the frozen 2% relative gate for at least one component')
    return gate('pass', 'six-component AND of |Cmid-Cfine|/max(|Cfine|,S_C) from the frozen levels',
                threshold=threshold, observed={'worstError': worst, 'components': errors},
                sources=['grid_study:' + digest])


def verify_coverage(result: dict, profile: dict) -> dict:
    boundary = result.get('boundary', {})
    coverage = boundary.get('coverage')
    if coverage is None:
        return gate('fail', 'declared surface coverage', sources=['result.json'], reason='Coverage state missing')
    if profile['coverage']['requireComplete'] and coverage != 'closed_declared_body':
        return gate('fail', 'declared surface coverage', threshold={'required': 'closed_declared_body'},
                    observed={'coverage': coverage}, sources=['result.json'],
                    reason='Only complete closed declared-body coverage can be admitted')
    return gate('pass', 'declared complete closed-body surface coverage', observed={'coverage': coverage},
                sources=['result.json'])


def verify_consumer(result: dict) -> dict:
    integration = result.get('integration_summary') or {}
    canonical = vector(result.get('canonical', {}).get('coefficients'), '/canonical/coefficients')
    coverage = result.get('boundary', {}).get('coverage')
    if coverage != 'closed_declared_body':
        return gate('fail', 'six-component consumer port with complete declared coverage',
                    observed={'coverage': coverage, 'canonical': canonical}, sources=['result.json'],
                    reason='Partial/display evidence cannot satisfy a whole-vehicle consumer port')
    return gate('pass', 'six-component consumer port with complete declared coverage',
                observed={'canonical': canonical, 'closed': integration.get('closed')}, sources=['result.json'])


def verify_rights(result: dict, result_dir: Path) -> dict:
    try:
        rights, digest = read_artifact_json(result, result_dir, 'rights')
    except c.ContractError as error:
        if error.code == 'MissingField':
            return gate('unknown', 'declared local-use/redistribution rights artifact', sources=['result.json'],
                        reason='Rights evidence missing; no redistribution conclusion')
        raise
    local = rights.get('localUse')
    redistribution = rights.get('redistributionAllowed')
    evidence = rights.get('evidenceRef')
    if local is not True:
        return gate('fail', 'declared local-use/redistribution rights artifact',
                    observed={'localUse': local, 'redistributionAllowed': redistribution},
                    sources=['rights:' + digest], reason='Local-use evidence missing or false')
    if redistribution is True and not (isinstance(evidence, str) and evidence):
        return gate('fail', 'declared local-use/redistribution rights artifact',
                    observed={'redistributionAllowed': redistribution}, sources=['rights:' + digest],
                    reason='Redistribution claimed without evidence reference')
    return gate('pass' if redistribution is True else 'fail', 'declared local-use/redistribution rights artifact',
                observed={'localUse': local, 'redistributionAllowed': redistribution},
                sources=['rights:' + digest],
                reason='Local use allowed; redistribution not granted' if redistribution is not True else 'Rights evidence present')


def evaluate_sixwrench(result: dict, result_dir: Path, profile: dict) -> dict:
    require(result.get('schema') == 'cfd-sixwrench-evidence-1', '/schema',
            'Frozen wrench evidence record required', 'UnknownSchema')
    synthetic = result.get('synthetic')
    require(isinstance(synthetic, bool), '/synthetic', 'Explicit synthetic flag required')
    if profile['_status'] == 'fixture_only':
        require(synthetic, '/synthetic', 'fixture_only profile may evaluate only synthetic fixtures',
                'ProvenanceMismatch')
    if profile['_status'] == 'approved':
        require(not synthetic, '/synthetic', 'Approved profile cannot evaluate synthetic material as real',
                'ProvenanceMismatch')
    scales = profile['_nearZeroScale']
    if profile['_status'] == 'approved':
        approval_ref = profile.get('approvalRef')
        matches = [a for a in result.get('artifacts', [])
                   if a.get('id') == approval_ref and a.get('role') == 'quality_profile_approval']
        require(len(matches) == 1, '/qualityProfile/approvalRef',
                'Approved profile reference must resolve to one quality_profile_approval artifact',
                'QualityProfileUnapproved')
        resolve_artifact(result, result_dir, 'quality_profile_approval')
    gates = {
        'raw_available': verify_raw_available(result, result_dir),
        'traceable': verify_traceable(result),
        'mesh_valid': verify_mesh(result, result_dir),
        'iteration_established': verify_iteration(result, result_dir, profile, scales),
        'grid_qualified': verify_grid(result, result_dir, profile, scales),
        'cell_covered': verify_coverage(result, profile),
        'consumer_compatible': verify_consumer(result),
    }
    reference = profile['_reference']
    gates['scientific_validated'] = gate(
        'unknown', 'independent reference comparison, experimental uncertainty and holdout validation',
        threshold={'requireIndependentReference': reference['requireIndependentReference'],
                   'requireUncertainty': reference['requireUncertainty']},
        sources=['result.json'],
        reason='Engineering gates cannot produce scientific validation; independent reference/uncertainty/holdout evidence is missing')
    gates['redistribution_allowed'] = verify_rights(result, result_dir)
    first_seven = all(gates[name]['state'] == 'pass' for name in QUALITY_LAYERS)
    run = result.get('run', {})
    if profile['_status'] == 'approved':
        admitted = first_seven and run.get('execution') == 'complete' and run.get('recording') == 'sealed'
        engineering = 'eligible_pending_science' if admitted else 'not_admitted'
        map_eligible = admitted
    else:
        engineering = 'fixture_only_not_eligible'
        map_eligible = False
    return {'gates': gates, 'engineering': engineering, 'mapEligible': map_eligible,
            'profile': {'profileId': profile['profileId'], 'status': profile['_status'],
                        'approvalRef': profile.get('approvalRef')},
            'notes': ['fixture_only profile: computed gate outcomes only; never a real-data admission',
                      'scientific validation is separate and remains unvalidated']}


def evaluate_legacy(result: dict, profile: dict) -> dict:
    """Read-only legacy C summary: diagnose, never admit."""
    require(profile['_status'] == 'fixture_only', '/profile/status',
            'Legacy C evidence may only be evaluated with an isolated fixture_only profile', 'QualityProfileUnapproved')
    cases = result.get('cases')
    study = result.get('grid_study')
    require(isinstance(cases, list) and cases and isinstance(study, dict), '/legacy',
            'Legacy C validation summary with cases and grid_study required', 'UnsupportedFormat')
    levels = study.get('levels')
    require(isinstance(levels, list) and len(levels) >= 3, '/legacy/grid_study/levels',
            'Legacy C grid levels required', 'MissingField')
    coefficients = [vector(level.get('coefficients'), '/legacy/grid_study/levels/coefficients') for level in levels]
    scales = profile['_nearZeroScale']
    errors = []
    for j in range(6):
        fine = coefficients[-1][j]
        mid = coefficients[-2][j]
        denominator = max(abs(fine), scales[j])
        errors.append({'component': COMPONENTS[j], 'error': abs(mid - fine) / denominator})
    worst = max(item['error'] for item in errors)
    declared = study.get('last_two_normalized_difference')
    declared_max = max(number(v, '/legacy/last_two_normalized_difference', positive=False) for v in declared) \
        if isinstance(declared, list) and len(declared) == 6 else None
    exceeds = worst > profile['_grid']['tolerance'] or (
        declared_max is not None and declared_max > profile['_grid']['tolerance'])
    declared_for_reason = declared_max if declared_max is not None else worst
    tolerance = profile['_grid']['tolerance']
    if exceeds:
        grid_reason = ('Legacy C declared max last-two-level difference %.6g (frozen-form recompute %.6g) '
                       'against tolerance %.6g; not admitted' % (declared_for_reason, worst, tolerance))
    else:
        grid_reason = ('Legacy C grid evidence is inside the declared tolerance (declared %.6g, '
                       'frozen-form recompute %.6g, tolerance %.6g) but remains not admitted because '
                       'other gates are not established' % (declared_for_reason, worst, tolerance))
    grid_gate = gate('fail' if exceeds else 'pass',
                     'six-component AND of the frozen 2% grid gate over the legacy C levels',
                     threshold={'tolerance': tolerance,
                                'scales': dict(zip(COMPONENTS, scales))},
                     observed={'worstError': worst, 'components': errors, 'declaredMax': declared_max},
                     sources=['legacy validation grid_study'], reason=grid_reason)
    settings = profile['_iteration']
    iterations = [case.get('iteration_count') for case in cases if isinstance(case, dict)]
    required = settings['requiredRecords']
    insufficient = [n for n in iterations if not isinstance(n, int) or n < required]
    residual_failures = []
    for case in cases:
        residuals = case.get('last_residuals') if isinstance(case, dict) else None
        if not isinstance(residuals, dict):
            residual_failures.append('missing-residuals')
            continue
        for field, value in residuals.items():
            if not isinstance(value, dict) or 'initial' not in value or 'final' not in value:
                residual_failures.append('malformed-' + str(field))
                continue
            initial = number(value['initial'], '/legacy/last_residuals', positive=True)
            final = number(value['final'], '/legacy/last_residuals')
            if final > settings['residualAbsolute'] or final / initial > settings['residualDropRatio']:
                residual_failures.append(field)
    iteration_gate = gate('fail', 'fixed outer-iteration history with residual and load stability evidence',
                          threshold={'requiredRecords': required,
                                     'residualAbsolute': settings['residualAbsolute'],
                                     'residualDropRatio': settings['residualDropRatio']},
                          observed={'iterationCounts': iterations[:4], 'insufficientCases': len(insufficient),
                                     'residualFailures': len(residual_failures)},
                          sources=['legacy validation cases'],
                          reason='Legacy C evidence is incomplete or unstable: %d case(s) below %d iterations, '
                                 '%d residual failure(s); not admitted' % (len(insufficient), required, len(residual_failures)))
    gates = {name: gate('unknown', 'not evaluated from the legacy summary', sources=['legacy validation'])
             for name in QUALITY_LAYERS}
    gates['raw_available'] = gate('pass', 'legacy summary and grid study read from frozen bytes',
                                  observed={'cases': len(cases)}, sources=['legacy validation'])
    gates['traceable'] = gate('unknown', 'legacy summary identity/metadata', sources=['legacy validation'],
                              reason='Legacy C package identity is not a current cfd-job/case/grid receipt')
    gates['mesh_valid'] = gate('unknown', 'legacy mesh quality evidence', sources=['legacy validation'],
                               reason='Legacy summary does not carry the required mesh-quality report')
    gates['iteration_established'] = iteration_gate
    gates['grid_qualified'] = grid_gate
    gates['cell_covered'] = gate('unknown', 'legacy coverage evidence', sources=['legacy validation'],
                                 reason='Legacy C evidence is not the current cell-coverage contract')
    gates['consumer_compatible'] = gate('fail', 'current six-component consumer port', sources=['legacy validation'],
                                        reason='Legacy C summary is not a current consumer-port record')
    gates['scientific_validated'] = gate('unknown', 'independent reference/uncertainty', sources=['legacy validation'],
                                         reason='No independent reference or uncertainty evidence supplies a scientific conclusion')
    gates['redistribution_allowed'] = gate('unknown', 'rights evidence', sources=['legacy validation'],
                                           reason='No distribution-rights evidence in the legacy summary')
    return {'gates': gates, 'engineering': 'not_admitted', 'mapEligible': False,
            'profile': {'profileId': profile['profileId'], 'status': profile['_status'],
                        'approvalRef': profile.get('approvalRef')},
            'notes': ['read-only legacy C diagnosis; no new scientific admission',
                      'grid max diagnosis %.6g vs tolerance %.6g' % (worst, profile['_grid']['tolerance']),
                      'declared max last-two-level difference %s'
                      % ('%.6g' % declared_max if declared_max is not None else 'missing')]}


def parse(args: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Evaluate declared CFD quality evidence without admission')
    parser.add_argument('--result', type=Path, required=True)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    return parser.parse_args(args)


def main(argv: list[str] | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        require(args.result.is_absolute() and args.profile.is_absolute() and args.output.is_absolute(),
                '/args', 'Absolute result/profile/output paths required', 'UnsafePath')
        require(not os.path.lexists(args.output), '/output', 'Existing output will not be overwritten', 'OutputExists')
        require(args.output.parent.is_dir(), '/output', 'Existing output parent required', 'UnsafePath')
        profile, profile_digest = read_profile(args.profile)
        result, result_digest, result_raw = read_json(args.result, '/result')
        require(isinstance(result, dict), '/result', 'Result object required')
        if result.get('schema') == 'cfd-sixwrench-evidence-1':
            # The frozen record and its declared byte/ref bindings are validated
            # before any gate reads declared fields.
            c.parse_document(result_raw, args.result.parent)
            evaluated = evaluate_sixwrench(result, args.result.parent, profile)
        elif 'grid_study' in result and 'cases' in result:
            evaluated = evaluate_legacy(result, profile)
        else:
            fail('UnknownSchema', '/schema', 'Frozen wrench evidence or legacy C summary required')
        report = {'schema': 'cfd-quality-1', 'result': {'path': str(args.result), 'sha256': result_digest},
                  'profile': {'path': str(args.profile), 'sha256': profile_digest, **evaluated['profile']},
                  'gates': evaluated['gates'], 'admission': {'engineering': evaluated['engineering'],
                                                              'mapEligible': evaluated['mapEligible'],
                                                              'scientificValidated': False},
                  'scientificState': 'unvalidated', 'limitations': evaluated['notes'],
                  'generatedBy': 'tools/cfd/quality.py'}
        with args.output.open('xb') as stream:
            stream.write(c.encoded(report))
        return 0
    except c.ContractError as error:
        sys.stderr.buffer.write(c.encoded(error.diagnostic()))
        return 2
    except OSError as error:
        diagnostic = c.ContractError('QualityIO', '', str(error)).diagnostic()
        sys.stderr.buffer.write(c.encoded(diagnostic))
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
