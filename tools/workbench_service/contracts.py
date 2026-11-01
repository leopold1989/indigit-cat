"""Closed v1 boundary contracts, with no runtime state or process ownership.

SIZE_OK: the assignment owns exactly this Python product file; the bundled shape
reader and its cross-field predicates form one boundary, not a general framework.
"""
# noqa: SIZE_OK — one assigned boundary file, no additional product modules authorized.
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import json
import re
from pathlib import Path
from typing import Final, assert_never

from tools.cfd.contracts import ContractError, Json, Record, closed, digest, encoded, pointer, safe_relative, strict_json

SCHEMA_PATH: Final = Path(__file__).resolve().parents[2] / 'workbench/contracts/workbench-api-v1.schema.json'
SCHEMA: Final = json.loads(SCHEMA_PATH.read_bytes())


class Kind(StrEnum):
    CAPABILITIES = 'capabilities'
    SCHEMA = 'schema'
    RUN = 'run'
    CFD_RUN = 'cfdRun'
    COMMAND = 'command'
    CONTINUE = 'continue'
    STATUS = 'status'
    BATCH = 'batch'
    ACK = 'ack'
    RESET_ACK = 'resetAck'
    ARTIFACT = 'artifact'
    VALIDATE = 'validate'
    REPLAY = 'replay'
    ASSESSMENT = 'assessment'
    LEGACY_RECORD = 'legacyRecord'
    ERROR = 'error'
    CONFIGURATION = 'configuration'


class _ShapeType(StrEnum):
    OBJECT = 'object'
    ARRAY = 'array'
    STRING = 'string'
    BOOLEAN = 'boolean'
    INTEGER = 'integer'
    NUMBER = 'number'
    NULL = 'null'


@dataclass(frozen=True, slots=True)
class Document:
    """Immutable validated wire document; hashes bind exact raw/canonical bytes."""
    kind: Kind
    canonical: bytes
    raw_sha256: str

    @property
    def sha256(self) -> str:
        return digest(self.canonical)

    def data(self) -> Record:
        """Return an isolated JSON projection, never mutable application state."""
        return json.loads(self.canonical)


@dataclass(frozen=True, slots=True)
class ProfileApproval:
    """Trusted application input, never constructed from a request's assertion."""
    profile_id: str
    sha256: str


def _shape(value: Json, spec: Record, path: str = '') -> None:
    """Read only this bundled schema's closed subset; no supplied schemas/URLs."""
    if '$ref' in spec:
        _shape(value, SCHEMA['$defs'][spec['$ref'].removeprefix('#/$defs/')], path)
        return
    if 'anyOf' in spec:
        if value is not None:
            _shape(value, spec['anyOf'][0], path)
        return
    if 'const' in spec or 'enum' in spec:
        choices = spec.get('enum', [spec.get('const')])
        if not any(type(value) is type(v) and value == v for v in choices):
            raise ContractError('InvalidType', path, 'Value outside closed contract')
        return
    shape_type = _ShapeType(spec['type'])
    match shape_type:
        case _ShapeType.OBJECT:
            item = closed(value, ' '.join(spec['properties']), path)
            for key in sorted(item):
                _shape(item[key], spec['properties'][key], pointer(path, key))
        case _ShapeType.ARRAY:
            if not isinstance(value, list) or not spec['minItems'] <= len(value) <= spec['maxItems']:
                raise ContractError('InvalidType', path, 'Array length/type outside contract')
            for i, child in enumerate(value):
                _shape(child, spec['items'], pointer(path, i))
        case _ShapeType.STRING:
            if not isinstance(value, str) or not spec.get('minLength', 0) <= len(value) <= spec.get('maxLength', 2048):
                raise ContractError('InvalidType', path, 'String length/type outside contract')
            if 'pattern' in spec and re.fullmatch(spec['pattern'], value) is None:
                raise ContractError('InvalidType', path, 'String outside contract pattern')
        case _ShapeType.BOOLEAN:
            if type(value) is not bool:
                raise ContractError('InvalidType', path, 'Boolean required')
        case _ShapeType.INTEGER | _ShapeType.NUMBER:
            if type(value) not in (int, float) or (spec['type'] == 'integer' and type(value) is not int):
                raise ContractError('InvalidType', path, 'Exact numeric type required')
            if not spec['minimum'] <= value <= spec['maximum']:
                raise ContractError('ResourceExceeded', path, 'Number outside contract bounds')
        case _ShapeType.NULL:
            if value is not None:
                raise ContractError('InvalidType', path, 'Null required')
        case unreachable:
            assert_never(unreachable)


def _identity(value: Record, path: str = '/identity') -> Record:
    matches = [c for c in SCHEMA['x-nativeContracts'] if c['modelVersion'] == value['modelVersion']]
    if not matches:
        raise ContractError('UnknownModel', path + '/modelVersion', 'Unregistered native identity')
    contract = matches[0]
    for key in ('model', 'integrator'):
        if value[key] != contract[key]:
            raise ContractError('UnknownModel', path + '/' + key, 'Mixed native identity contract')
    return contract


def _resources(value: Record) -> None:
    caps = SCHEMA['x-resourceProfiles'][value['profile']]
    for key, limit in caps.items():
        if value['resources'][key] > limit:
            raise ContractError('ResourceExceeded', '/resources/' + key, 'Requested resource exceeds workload profile')
    if value['caseCount'] > value['resources']['maxCasesPerBatch']:
        raise ContractError('ResourceExceeded', '/caseCount', 'Case count exceeds requested budget')
    if value['resources']['solverWallS'] > value['resources']['batchWallS']:
        raise ContractError('ResourceExceeded', '/resources/solverWallS', 'Solver exceeds wall budget')


def _run(value: Record) -> None:
    _resources(value)
    contract = _identity(value['identity'])
    duration = value['timing']['durationS']['value']
    step = value['timing']['stepS']['value']
    domain = value['domain']
    verification = value['profile'] == 'verification-1'
    if duration > (60 if verification else 600):
        raise ContractError('ResourceExceeded', '/timing/durationS/value', 'Workload simulation horizon exceeded')
    if step < (.0005 if verification else .001) or duration < step:
        raise ContractError('ResourceExceeded', '/timing/stepS/value', 'Step outside workload sampling domain')
    grade = domain['roadGrade']['value']
    if contract['grade'] != (grade != 0):
        raise ContractError('UnsupportedCombination', '/domain/roadGrade/value', 'Grade/version mismatch')
    if contract['mapped'] != domain['mappedAero']:
        raise ContractError('UnsupportedCombination', '/domain/mappedAero', 'Mapped/version mismatch')
    if (grade != 0 or domain['paired']) and (domain['steerAngleRad']['value'] != 0
            or domain['crossWindMps']['value'] != 0 or domain['mappedAero']):
        raise ContractError('UnsupportedCombination', '/domain', 'Grade/paired excludes steering, crosswind and mapped aero')
    if value['identity']['model'] == 'legacy' and (domain['steerAngleRad']['value'] != 0 or domain['crossWindMps']['value'] != 0):
        raise ContractError('UnsupportedCombination', '/domain', 'Legacy has no lateral input domain')
    dynamic = value['identity']['model'] == 'dynamic'
    expected_identity = ('generic-rwd-epa-honda-l15b7-tier2-rate-v1'
        if contract['modelVersion'].endswith('direct-rate-v0.1') else 'des004-synthetic-only') if dynamic else 'assumed-demo-only'
    if domain['applicableIdentity'] != expected_identity:
        raise ContractError('UnknownModel', '/domain/applicableIdentity', 'Native configuration identity mismatch')
    if dynamic and (domain['powertrain'] != 'combustion' or domain['paired'] or grade != 0 or domain['mappedAero']):
        raise ContractError('UnsupportedCombination', '/domain', 'Dynamic requires unpaired flat combustion with no map')
    if verification and dynamic and (duration > .15 or step > .001):
        raise ContractError('ResourceExceeded', '/timing', 'Existing dynamic lab compact sampling domain retained')
    if verification and duration / step > 120000:
        raise ContractError('ResourceExceeded', '/timing', 'Existing lab output limit retained')
    ids = [s['sourceId'] for s in value['sources']]
    if len(set(ids)) != len(ids):
        raise ContractError('InvalidType', '/sources', 'Duplicate source identity')


def _status(value: Record) -> None:
    _identity(value['identity'])
    committed = value['committedStep']
    pending = value['acceptedStep'] + 1 if committed is None else value['acceptedStep'] - committed
    if not 0 <= pending <= 128:
        raise ContractError('InvalidTransition', '/committedStep', 'Committed prefix must precede accepted with at most 128 pending samples')
    durable = committed is not None and pending == 0
    if value['durable'] != durable:
        raise ContractError('InvalidTransition', '/durable', 'Native acceptance alone is not durable')
    if value['recordingStatus'] == 'sealed' and (not durable or value['seal'] is None):
        raise ContractError('RecordingFailed', '/seal', 'Seal requires a fully committed prefix and seal artifact')
    if value['recordingStatus'] != 'sealed' and value['seal'] is not None:
        raise ContractError('RecordingFailed', '/seal', 'Unsealed record cannot advertise a seal')
    if value['scientificStatus'] == 'validated' and value['scientificEvidence'] is None:
        raise ContractError('MissingValue', '/scientificEvidence', 'Scientific declaration requires independent evidence; metadata does not authorize promotion')
    sides = [s['id'] for s in value['sides']]
    if len(set(sides)) != len(sides):
        raise ContractError('InvalidType', '/sides', 'Duplicate side identity')
    for i, side in enumerate(value['sides']):
        names = [q['name'] for q in side['quantities']]
        if len(set(names)) != len(names):
            raise ContractError('InvalidType', f'/sides/{i}/quantities', 'Duplicate quantity name')
        for j, quantity in enumerate(side['quantities']):
            if (quantity['value'] is None) != (quantity['unavailableReason'] is not None):
                raise ContractError('MissingValue', f'/sides/{i}/quantities/{j}/unavailableReason', 'Missing value requires reason; available value has no missing reason')


def _configuration(value: Record) -> None:
    """Admit complete Qt drafts; native preparation remains the model oracle."""
    sources = {source['sourceId']: source for source in value['sources']}
    if len(sources) != len(value['sources']):
        raise ContractError('InvalidType', '/sources', 'Duplicate source identity')
    dynamic = value['model'] == 'dynamic'
    if dynamic:
        if (value['powertrain'] != 'combustion' or value['parameters'] is not None
                or value['paired'] is not None or value['dynamicConfigBase64'] is None
                or value['scenario'] != 'custom'):
            raise ContractError('UnsupportedCombination', '/parameters', 'Dynamic requires complete typed import, flat combustion, no demo overrides/pair/preset')
        return
    if value['dynamicConfigBase64'] is not None or value['parameters'] is None:
        raise ContractError('UnsupportedCombination', '/parameters', 'Demo requires complete SI parameters without dynamic import')
    if any(source['provenance'] != 'assumed' for source in sources.values()):
        raise ContractError('UnsupportedCombination', '/sources', 'Demo parameters are assumed; no vehicle calibration claim')
    params = value['parameters']
    quantities = dict(params)
    if value['paired'] is not None:
        quantities.update(value['paired'])
    for key, quantity in quantities.items():
        spec = SCHEMA['x-configurationFields'].get(key)
        if spec is not None:
            applicable = not spec['extendedOnly'] or value['model'] == 'extended'
            applicable = applicable and not (key == 'initialEngineTemperatureK' and value['powertrain'] == 'electric')
            if applicable != (quantity is not None):
                raise ContractError('UnsupportedCombination', '/parameters/' + key, 'Applicable fields require values; unavailable fields require null')
        if quantity is not None:
            if quantity['sourceId'] not in sources:
                raise ContractError('MissingValue', '/parameters/' + key + '/sourceId', 'Declared source required')
            if quantity['selection'] == 'default' and (spec is None or quantity['value'] != spec['default']):
                raise ContractError('InvalidType', '/parameters/' + key + '/selection', 'Default label requires published Qt/native default; changed values are explicit')
    grade = params['roadGrade']['value']
    lateral = any(params[key] is not None and params[key]['value'] != 0 for key in ('steerAngleRad', 'crossWindMps'))
    if (grade != 0 or value['paired'] is not None) and lateral:
        raise ContractError('UnsupportedCombination', '/parameters', 'Grade/pair excludes steering and crosswind')
    if value['model'] == 'extended' and params['ambientTemperatureK']['value'] != params['roadTemperatureK']['value']:
        raise ContractError('UnsupportedCombination', '/parameters/roadTemperatureK', 'Qt ambient/road control freezes the same temperature')


def parse(raw: bytes, *, approved_cfd_profiles: tuple[ProfileApproval, ...] = ()) -> Document:
    """Admit one versioned message; never launch, persist, retry or promote it."""
    value = strict_json(raw)
    if not isinstance(value, dict):
        raise ContractError('InvalidType', '', 'Object required')
    if value.get('apiVersion') != 'workbench-api-v1':
        raise ContractError('VersionUnsupported', '/apiVersion', 'Explicit v1 API required')
    try:
        kind = Kind(value.get('kind'))
    except (ValueError, TypeError) as exc:
        raise ContractError('VersionUnsupported', '/kind', 'Unknown message kind') from exc
    _shape(value, SCHEMA['$defs'][kind.value])
    match kind:
        case Kind.RUN:
            _run(value)
        case Kind.CFD_RUN:
            _resources(value)
            approval = ProfileApproval(value['qualityProfileId'], value['qualityProfileSha256'])
            if approval not in approved_cfd_profiles:
                raise ContractError('ProfileUnapproved', '/qualityProfileId', 'Trusted approval/hash required before CFD dispatch')
        case Kind.STATUS:
            _status(value)
        case Kind.CONFIGURATION:
            _configuration(value)
        case Kind.BATCH:
            if value['acceptedStep'] - value['firstAcceptedStep'] + 1 != value['sampleCount']:
                raise ContractError('InvalidTransition', '/sampleCount', 'Batch must be one contiguous accepted prefix')
        case Kind.CONTINUE:
            if value['generation'] != value['parentGeneration'] + 1:
                raise ContractError('StaleGeneration', '/generation', 'Explicit continuation requires the next generation')
        case Kind.RESET_ACK:
            if value['generation'] != value['parentGeneration'] + 1:
                raise ContractError('StaleGeneration', '/generation', 'Reset acknowledgment requires the next generation')
        case Kind.ARTIFACT:
            _identity(value['identity'])
            safe_relative(value['relativeName'], '/relativeName')
        case Kind.REPLAY:
            _identity(value['identity'])
            if value['result'] == 'pass' and (value['maxNormalizedDifference'] is None
                    or value['maxNormalizedDifference'] > 1e-6 or not value['evidenceRefs']):
                raise ContractError('InvalidType', '/maxNormalizedDifference', 'Passing replay requires observed normalized difference <=1e-6 and evidence')
        case Kind.CAPABILITIES:
            for i, entry in enumerate(value['entries']):
                if entry['supported'] != (entry['reason'] is None):
                    raise ContractError('InvalidType', f'/entries/{i}/reason', 'Supported entries have no rejection; unsupported entries require a typed reason')
            if len(set(value['operations'])) != 9 or len(set(value['profiles'])) != 3:
                raise ContractError('InvalidType', '/operations', 'Capabilities must enumerate each operation/profile once')
            for i, identity in enumerate(value['nativeModels']):
                _identity(identity, f'/nativeModels/{i}')
        case Kind.SCHEMA | Kind.COMMAND | Kind.ACK | Kind.VALIDATE | Kind.ASSESSMENT | Kind.LEGACY_RECORD | Kind.ERROR:
            pass
        case unreachable:
            assert_never(unreachable)
    return Document(kind, encoded(value), digest(raw))


def compare_idempotency(previous: Document, incoming: Document) -> bool:
    """Pure comparison within an authenticated caller's scope; owns no cache.

    True permits returning the previously persisted response WITHOUT native
    dispatch. Distinct operation/entity/key is a new request, never a replay.
    """
    old, new = previous.data(), incoming.data()
    if 'idempotencyKey' not in old or 'idempotencyKey' not in new:
        raise ContractError('MissingField', '/idempotencyKey', 'Mutation documents required')
    old_scope = (previous.kind, old.get('runId'), old['idempotencyKey'])
    new_scope = (incoming.kind, new.get('runId'), new['idempotencyKey'])
    if old_scope != new_scope:
        return False
    if previous.sha256 != incoming.sha256:
        raise ContractError('IdempotencyConflict', '/idempotencyKey', 'Same key with different canonical payload')
    return True
