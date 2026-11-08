"""Closed CFD domain contracts (DES-026/009); Python 3.12 stdlib only.

The three bundled schemas define record shapes, not an extensible schema engine.
Cross-artifact bytes, paths and lifecycle bindings are checked here. Parsing never
constitutes numerical admission or scientific validation.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import hashlib
from itertools import product as _product
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
from typing import BinaryIO, Callable, Final, Iterator


type Json = None | bool | int | float | str | list[Json] | dict[str, Json]
type Record = dict[str, Json]
MAX_DOCUMENT: Final = 1048576
SCHEMAS: Final = ('cfd-job-2', 'cfd-sixwrench-evidence-1', 'aeromap-component-cell-2')
QUALITY_LAYERS: Final = ('raw_available', 'traceable', 'mesh_valid', 'iteration_established',
                        'grid_qualified', 'cell_covered', 'consumer_compatible',
                        'scientific_validated', 'redistribution_allowed')


@dataclass(slots=True)  # Exception traceback/context must remain mutable.
class ContractError(Exception):
    code: str
    pointer: str
    reason: str
    record_id: str | None = None
    required_evidence: tuple[str, ...] = ()

    def __str__(self) -> str:
        return f'{self.code} at {self.pointer or "/"}: {self.reason}'

    def diagnostic(self) -> Record:
        return {'code': self.code, 'pointer': self.pointer, 'recordId': self.record_id,
                'reason': self.reason, 'requiredEvidence': list(self.required_evidence)}


class _Pairs(list):
    """Keep duplicate keys until their full JSON Pointer is known."""


def pointer(parent: str, key: str | int) -> str:
    return parent + '/' + str(key).replace('~', '~0').replace('/', '~1')


def strict_json(raw: bytes, *, object_required: bool = True) -> Json:
    if len(raw) > MAX_DOCUMENT or raw.startswith(b'\xef\xbb\xbf'):
        raise ContractError('InvalidJson', '', 'Document exceeds 1 MiB or contains BOM')
    try:
        value = json.loads(raw.decode('utf-8', errors='strict'), object_pairs_hook=_Pairs,
                           parse_constant=lambda s: float(s))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ContractError('InvalidJson', '', str(exc)) from exc

    def unpack(item: Json, path: str, depth: int) -> Json:
        if depth > 32:
            raise ContractError('InvalidJson', path, 'Depth exceeds 32')
        match item:
            case _Pairs():
                result: Record = {}
                for key, child in item:
                    if key in result:
                        raise ContractError('DuplicateKey', pointer(path, key), 'Repeated field')
                    result[key] = child
                return {key: unpack(result[key], pointer(path, key), depth + 1)
                        for key in sorted(result)}
            case list():
                if len(item) > 4096:
                    raise ContractError('InvalidJson', path, 'Array exceeds 4096 entries')
                return [unpack(child, pointer(path, i), depth + 1) for i, child in enumerate(item)]
            case int() | float() if type(item) is not bool:
                try:
                    finite = math.isfinite(item)
                except OverflowError:
                    finite = False
                if not finite:
                    raise ContractError('NonFinite', path, 'Finite binary64 required')
            case str():
                try:
                    size = len(item.encode('utf-8', errors='strict'))
                except UnicodeError as exc:
                    raise ContractError('InvalidJson', path, 'Unpaired Unicode surrogate') from exc
                if size > 4096:
                    raise ContractError('InvalidType', path, 'String exceeds 4096 UTF-8 bytes')
        return item

    result = unpack(value, '', 0)
    if object_required and not isinstance(result, dict):
        raise ContractError('InvalidType', '', 'One top-level object required')
    return result


def encoded(value: Json) -> bytes:
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def closed(value: Json, keys: str, path: str = '') -> Record:
    if not isinstance(value, dict):
        raise ContractError('InvalidType', path, 'Object required')
    expected = set(keys.split())
    for key in sorted(set(value) | expected):
        if key not in expected:
            raise ContractError('UnknownField', pointer(path, key), 'Unknown field')
        if key not in value:
            raise ContractError('MissingField', pointer(path, key), 'Required field missing')
    return value


def safe_relative(value: str, path: str = '') -> tuple[str, ...]:
    win = PureWindowsPath(value)
    parts = value.split('/')
    if (not value or win.drive or win.root or '\\' in value or ':' in value
            or any(p in ('', '.', '..') or p.endswith((' ', '.')) for p in parts)
            or any(re.search(r'[\x00-\x1f<>"|?*]', p) for p in parts)
            or any(re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', p) for p in parts)):
        raise ContractError('UnsafePath', path, 'Canonical relative file/directory path required')
    return tuple(PurePosixPath(value).parts)


@contextmanager
def locked_open(path: Path) -> Iterator[BinaryIO]:
    """Lock Windows ancestors against rename/delete while reading one file handle.

    Final and ancestor reparse points, non-regular files and hardlinks are rejected.
    Linux reads are inspection only: live execution requires its own confinement.
    """
    absolute = path.absolute()
    with ExitStack() as stack:
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            create = kernel.CreateFileW
            create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
            create.restype = wintypes.HANDLE
            close_handle = kernel.CloseHandle
            close_handle.argtypes = (wintypes.HANDLE,)
            get_info = kernel.GetFileInformationByHandleEx
            get_info.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
            # FileAttributeTagInfo=9. Open reparse point itself, never its target.
            for parent in reversed(absolute.parents):
                handle = create(str(parent), 0, 1, None, 3, 0x02200000, None)
                if handle == wintypes.HANDLE(-1).value:
                    raise ctypes.WinError(ctypes.get_last_error())
                stack.callback(close_handle, handle)
                info = (wintypes.DWORD * 2)()
                if not get_info(handle, 9, info, ctypes.sizeof(info)):
                    raise ctypes.WinError(ctypes.get_last_error())
                if info[0] & 0x400:
                    raise ContractError('UnsafePath', '', 'Reparse ancestor rejected')
            handle = create(str(absolute), 0x80000000, 1, None, 3, 0x00200000, None)
            if handle == wintypes.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            import msvcrt
            fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        else:
            for parent in absolute.parents:
                if parent.is_symlink():
                    raise ContractError('UnsafePath', '', 'Symlink ancestor rejected')
            fd = os.open(absolute, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise ContractError('UnsafePath', '', 'Regular single-link file required')
            # GetFileInformationByHandleEx above handles directories; fstat flags cover final.
            if getattr(before, 'st_file_attributes', 0) & 0x400:
                raise ContractError('UnsafePath', '', 'Reparse file rejected')
            yield stream
            after = os.fstat(stream.fileno())
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                    after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
                raise ContractError('IdentityMismatch', '', 'File changed during read')


@contextmanager
def locked_read(path: Path, *, max_bytes: int = MAX_DOCUMENT) -> Iterator[bytes]:
    with locked_open(path) as stream:
        raw = stream.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ContractError('InvalidType', '', 'Structured input exceeds bounded reader; opaque artifacts require streaming')
        yield raw


@dataclass(frozen=True, slots=True)
class ArtifactBytes:
    bytes: int
    sha256: str
    structured: bytes | None


def read_artifact(root: Path, relative: str, *, check: Callable[[], None] | None = None,
                  expected_identity: tuple[int, int] | None = None) -> ArtifactBytes:
    if check is not None:
        check()
    target = root.joinpath(*safe_relative(relative))
    with locked_open(target) as stream:
        if check is not None:
            check()
        if expected_identity is not None:
            info = os.fstat(stream.fileno())
            if check is not None:
                check()
            if (info.st_dev, info.st_ino) != expected_identity:
                raise ContractError('IdentityMismatch', '', 'Committed artifact identity changed')
        count = 0
        hasher = hashlib.sha256()
        prefix = bytearray()
        while True:
            if check is not None:
                check()
            chunk = stream.read(65536)
            if check is not None:
                check()
            if not chunk:
                break
            count += len(chunk)
            hasher.update(chunk)
            if count <= MAX_DOCUMENT:
                prefix.extend(chunk)
        result = ArtifactBytes(count, hasher.hexdigest(), bytes(prefix) if count <= MAX_DOCUMENT else None)
    if check is not None:
        check()
    return result


def read_bytes(root: Path, relative: str) -> bytes:
    target = root.joinpath(*safe_relative(relative))
    with locked_read(target) as raw:
        return raw


def _shape(value: Json, spec: Record, path: str) -> None:
    """Check only bundled CFD record shapes; never load a caller-supplied schema."""
    if value is None and re.search(r'/(?:coefficients|forceBody_N|momentAtQBody_Nm|force|moment)/[0-5]$', path):
        raise ContractError('MissingWrenchComponent', path, 'Explicit wrench component required; missing is not zero')
    if 'anyOf' in spec:
        if value is None:
            return
        _shape(value, spec['anyOf'][0], path)
        return
    if 'enum' in spec:
        if not any(type(value) is type(v) and value == v for v in spec['enum']):
            code = ('BadUnit' if path.endswith(('Unit', '/unit', '/dimensions')) else
                    'UnknownFrame' if path.endswith('/frame') else 'InvalidType')
            raise ContractError(code, path, 'Value outside closed domain')
        return
    if 'const' in spec:
        if value != spec['const']:
            raise ContractError('InvalidType', path, 'Fixed ordering/value mismatch')
        return
    match spec['type']:
        case 'object':
            try:
                item = closed(value, ' '.join(spec['properties']), path)
            except ContractError as exc:
                if (exc.code == 'MissingField' and path.endswith('/reference')
                        and exc.pointer.rsplit('/', 1)[-1] in (
                            'referencePointBodyFromO_m', 'referenceArea_m2', 'referenceLength_m')):
                    exc.code = 'MissingWrenchMetadata'
                raise
            for key in sorted(item):
                _shape(item[key], spec['properties'][key], pointer(path, key))
        case 'array':
            if (isinstance(value, list) and len(value) < spec['minItems']
                    and re.search(r'/(?:coefficients|forceBody_N|momentAtQBody_Nm|force|moment)$', path)):
                raise ContractError('MissingWrenchComponent', path, 'All wrench components required; missing is not zero')
            if not isinstance(value, list) or not spec['minItems'] <= len(value) <= spec['maxItems']:
                raise ContractError('InvalidType', path, 'Invalid array length/type')
            for i, child in enumerate(value):
                _shape(child, spec['items'], pointer(path, i))
        case 'string':
            if not isinstance(value, str) or not value:
                raise ContractError('InvalidType', path, 'Nonempty string required')
            if 'pattern' in spec and not re.fullmatch(spec['pattern'], value):
                raise ContractError('InvalidType', path, 'Invalid id/hash')
        case 'boolean':
            if type(value) is not bool:
                raise ContractError('InvalidType', path, 'Boolean required')
        case 'integer' | 'number':
            valid = type(value) in (int, float) and math.isfinite(value)
            if spec['type'] == 'integer':
                valid = valid and type(value) is int
            if not valid:
                raise ContractError('InvalidType', path, 'Finite number of required type expected')
            if value < spec.get('minimum', -math.inf) or value > spec.get('maximum', math.inf):
                raise ContractError('InvalidType', path, 'Number outside contract range')
            if value <= spec.get('exclusiveMinimum', -math.inf):
                raise ContractError('InvalidType', path, 'Positive value required')
        case unsupported:
            raise RuntimeError(f'Unsupported bundled CFD shape: {unsupported}')


def artifacts(record: Record, root: Path, *, job: bool = False) -> dict[str, ArtifactBytes]:
    """Read exact bytes once and bind closed Artifact declarations; no network."""
    groups = ('inputArtifacts', 'outputArtifacts') if job else ('artifacts',)
    result: dict[str, ArtifactBytes] = {}
    paths: set[str] = set()
    for group in groups:
        for i, item in enumerate(record[group]):
            where = f'/{group}/{i}'
            if item['id'] in result:
                raise ContractError('IdentityMismatch', where + '/id', 'Duplicate artifact ID')
            if (item['path'] is None) == (item['inlineUtf8'] is None):
                raise ContractError('UnsafePath', where, 'Exactly one of path/inlineUtf8 required')
            if item['path'] is not None:
                safe_relative(item['path'], where + '/path')
                alias = item['path'].casefold()
                if alias in paths:
                    raise ContractError('UnsafePath', where + '/path', 'Artifact path alias')
                paths.add(alias)
                captured = read_artifact(root, item['path'])
            else:
                if job or not record['synthetic']:
                    raise ContractError('UnsafePath', where, 'Inline only allowed for synthetic result/map')
                raw = item['inlineUtf8'].encode('utf-8')
                captured = ArtifactBytes(len(raw), digest(raw), raw)
            zero_log = job and group == 'outputArtifacts' and item['role'] in ('stdout', 'stderr')
            if (captured.bytes == 0 and not zero_log) or captured.bytes != item['bytes'] or captured.sha256 != item['sha256']:
                raise ContractError('HashMismatch', where, 'Actual bytes/length/hash mismatch or empty artifact')
            result[item['id']] = captured
    return result


def _refs(value: Json, ids: set[str], path: str = '') -> None:
    if isinstance(value, dict):
        for key in sorted(value):
            child = value[key]
            if key.endswith('Ref') and child is not None and child not in ids:
                raise ContractError('IdentityMismatch', pointer(path, key), 'Unresolved Artifact reference')
            if key.endswith('Refs') and any(v not in ids for v in child):
                raise ContractError('IdentityMismatch', pointer(path, key), 'Unresolved Artifact references')
            _refs(child, ids, pointer(path, key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            _refs(child, ids, pointer(path, i))


def parse_document(raw: bytes, root: Path) -> Record:
    """Parse the closed record and byte/ref bindings; never issue map admission.

    Consumers must separately run the applicable quality/domain/physics and
    rights evaluators. Profile status, gate states and mapEligible are untrusted
    declarations, even when internally consistent; no approval authority is checked.
    """
    value = strict_json(raw)
    schema = value.get('schema')
    if schema not in SCHEMAS:
        raise ContractError('UnknownSchema', '/schema', 'Unsupported CFD schema')
    shape = json.loads((Path(__file__).parent / 'schemas' / (schema + '.schema.json')).read_text('utf-8'))
    _shape(value, shape, '')
    blobs = artifacts(value, root, job=schema == 'cfd-job-2')
    if schema == 'cfd-job-2':
        validate_job(value, blobs)
    else:
        _validate_result_records(value, blobs, root)
    return value


def validate_job(value: Record, blobs: dict[str, ArtifactBytes]) -> None:
    for key in ('jobId', 'runId'):
        import uuid
        try:
            parsed = uuid.UUID(value[key])
        except ValueError as exc:
            raise ContractError('IdentityMismatch', '/' + key, 'Canonical UUID required') from exc
        if str(parsed) != value[key]:
            raise ContractError('IdentityMismatch', '/' + key, 'Canonical UUID required')
    stages = value['stages']
    if len({s['name'] for s in stages}) != len(stages):
        raise ContractError('IdentityMismatch', '/stages', 'Stage names must be unique')
    for i, stage in enumerate(stages):
        safe_relative(stage['cwd'], f'/stages/{i}/cwd')
        _refs(stage, set(blobs), f'/stages/{i}')
        if stage['state'] in ('not_run', 'running', 'blocked', 'unknown') and stage['exitCode'] is not None:
            raise ContractError('IdentityMismatch', f'/stages/{i}/exitCode', 'No native exit captured')
        if stage['state'] == 'complete' and (stage['exitCode'] != 0 or not stage['outputRefs']):
            raise ContractError('IdentityMismatch', f'/stages/{i}', 'Complete requires native zero and output')
    if value['qualityRef'] is not None and value['qualityRef'] not in blobs:
        raise ContractError('IdentityMismatch', '/qualityRef', 'Missing quality artifact')
    # Requested solverCalls is a cap, not usage. History monotonicity needs the WAL.
    if (value['parentRunId'] is None) != (value['generation'] == 0):
        raise ContractError('IdentityMismatch', '/generation', 'Parent/generation mismatch')
    if value['parentRunId'] == value['runId']:
        raise ContractError('IdentityMismatch', '/parentRunId', 'A new run cannot be its own parent')


def _check_math(actual: float, expected: float, path: str) -> None:
    """Frozen DES-026/036 math QA: unit scale 1, normalized error <= 1e-10."""
    if not math.isfinite(actual) or not math.isfinite(expected):
        raise ContractError('NonFinite', path, 'Transcription arithmetic must remain finite')
    if abs(actual - expected) / max(1.0, abs(expected)) > 1e-10:
        raise ContractError('IdentityMismatch', path, 'Transcription exceeds frozen normalized math tolerance')


def _validate_wrench(value: Record) -> None:
    """Bind raw source-Q N/N*m to canonical body-Q loads, exactly once."""
    source = value['source']
    rotation = [[float(x) for x in row] for row in source['rotationBodyFromSource']]
    rotation_path = '/source/rotationBodyFromSource'
    for i in range(3):
        for j in range(3):
            _check_math(sum(rotation[k][i] * rotation[k][j] for k in range(3)), float(i == j), rotation_path)
    a, b, c = rotation
    determinant = (a[0] * (b[1] * c[2] - b[2] * c[1])
                   - a[1] * (b[0] * c[2] - b[2] * c[0])
                   + a[2] * (b[0] * c[1] - b[1] * c[0]))
    _check_math(determinant, 1.0, rotation_path)
    match source['frame']:
        case 'BODY_X_FORWARD_Y_LEFT_Z_UP':
            named_rotation = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        case 'SAE_X_FORWARD_Y_RIGHT_Z_DOWN':
            named_rotation = ((1, 0, 0), (0, -1, 0), (0, 0, -1))
        case 'DECLARED_RIGHT_HANDED':
            named_rotation = rotation
        case unsupported:
            raise ContractError('UnknownFrame', '/source/frame', f'Unsupported source frame: {unsupported}')
    for i in range(3):
        for j in range(3):
            _check_math(rotation[i][j], named_rotation[i][j], rotation_path)
    for i, expected_q in enumerate(value['reference']['referencePointBodyFromO_m']):
        actual_q = source['originOffsetBody_m'][i] + sum(
            a * float(b) for a, b in zip(rotation[i], source['momentReferenceSource_m']))
        if (not math.isfinite(actual_q)
                or abs(actual_q - expected_q) > 1e-10 * max(1.0, abs(actual_q), abs(expected_q))):
            raise ContractError('MissingWrenchMetadata', '/source/momentReferenceSource_m',
                                'Source reference transformed into body frame must equal declared Q')
    loads = value['loads']
    for kind in ('force', 'moment'):
        for i in range(3):
            subtotal = sum(float(loads[name][kind][i]) for name in ('pressure', 'viscous', 'porous'))
            _check_math(subtotal, float(loads['total'][kind][i]), f'/loads/total/{kind}/{i}')
    reference = value['reference']
    speed = float(value['condition']['U'])
    qa = .5 * float(value['fluid']['rho_kg_m3']) * speed * speed * float(reference['referenceArea_m2'])
    qal = qa * float(reference['referenceLength_m'])
    if not math.isfinite(qa) or not math.isfinite(qal):
        raise ContractError('NonFinite', '/canonical/coefficients', 'qA in N and qAL in N*m must remain finite')
    if qa == 0 or qal == 0:
        raise ContractError('MissingWrenchMetadata', '/canonical/coefficients', 'Nonzero qA and qAL required for conversion')
    for kind, field, offset, denominator in (('force', 'forceBody_N', 0, qa),
                                            ('moment', 'momentAtQBody_Nm', 3, qal)):
        for i in range(3):
            expected = sum(a * float(b) for a, b in zip(rotation[i], loads['total'][kind]))
            _check_math(float(value['canonical'][field][i]), expected, f'/canonical/{field}/{i}')
            path = f'/canonical/coefficients/{offset + i}'
            if not math.isfinite(expected / denominator):
                raise ContractError('NonFinite', path, 'Force/qA or moment/qAL coefficient must remain finite')
            # Compare coefficients in N/N*m using the frozen 1 N/1 N*m scale.
            # This is the inverse of dividing by qA/qAL, with no new near-zero coefficient scale.
            _check_math(float(value['canonical']['coefficients'][offset + i]) * denominator, expected, path)


def _validate_result_records(value: Record, blobs: dict[str, ArtifactBytes], root: Path) -> None:
    # Inline node evidence owns its artifacts; do not borrow parent refs.
    shallow = {k: v for k, v in value.items() if k not in ('artifacts', 'nodes', 'cells')}
    _refs(shallow, set(blobs))
    profile = value['qualityProfile']
    if (profile['status'] == 'approved') != (profile['approvalRef'] is not None):
        raise ContractError('QualityProfileUnapproved', '/qualityProfile', 'Approval binding missing/contradictory')
    if profile['approvalRef'] is not None:
        license_ref = (value['source']['licenseRef'] if 'source' in value
                       else value['rights']['evidenceRef'])
        declared = {a['id']: a for a in value['artifacts']}
        if (profile['approvalRef'] == license_ref
                or declared[profile['approvalRef']]['role'] == declared[license_ref]['role']):
            raise ContractError('QualityProfileUnapproved', '/qualityProfile/approvalRef',
                                'License/rights artifact role cannot stand for profile approval')
    for key, gate in value['quality'].items():
        if gate['state'] == 'pass' and not gate['evidenceRefs']:
            raise ContractError('QualityGateFailed', '/quality/' + key, 'Pass requires evidence')
    source_type = value['sourceType']
    expected = {'CFD': 'estimated', 'synthetic_fixture': 'assumed', 'measurement': 'measured'}[source_type]
    if value['provenance'] != expected or value['synthetic'] != (source_type == 'synthetic_fixture'):
        raise ContractError('ProvenanceMismatch', '/provenance', 'Source class mismatch')
    if value['schema'] == 'cfd-sixwrench-evidence-1':
        if value['source']['provenance'] != expected:
            raise ContractError('ProvenanceMismatch','/source/provenance','Raw source provenance contradicts its source type')
        _validate_wrench(value)
        pressure = value['pressure']
        dimensions, conversion = {'Pa': ('[1 -1 -2 0 0 0 0]', 'identity'),
                                  'kinematic': ('[0 2 -2 0 0 0 0]', 'multiply_rho_once'),
                                  'Cp': ('[0 0 0 0 0 0 0]', 'cp_to_pa_once')}[pressure['representation']]
        if pressure['dimensions'] != dimensions or pressure['conversion'] != conversion:
            raise ContractError('BadUnit', '/pressure', 'Pressure dimensions/conversion mismatch')
        if pressure['representation'] == 'Cp' and pressure['qRef_Pa'] is None:
            raise ContractError('MissingWrenchMetadata', '/pressure/qRef_Pa', 'Cp requires qRef')
        for key in ('geometry', 'config'):
            art_id = value['boundary'][key + 'Ref']
            if value[key + 'Id'] != blobs[art_id].sha256:
                raise ContractError('IdentityMismatch', '/' + key + 'Id', 'Actual geometry/config hash mismatch')
        stats = value['run']['statistics']
        if stats['last'] < stats['first']:
            raise ContractError('IdentityMismatch', '/run/statistics', 'Reversed observation range')
        if value['run']['flowRegime'] == 'steady' and (
                stats['indexKind'] != 'outer_iteration' or stats['transientDiscard_s'] is not None
                or stats['autocorrelationRef'] is not None
                or any(type(stats[k]) is not int for k in ('first', 'last'))):
            raise ContractError('InvalidType', '/run/statistics', 'Steady iteration statistics required')
        if value['run']['flowRegime'] == 'unsteady' and (
                stats['indexKind'] != 'time_s' or stats['transientDiscard_s'] is None
                or stats['autocorrelationRef'] is None):
            raise ContractError('InvalidType', '/run/statistics', 'Unsteady time/discard/autocorrelation statistics required')
    else:
        for key, axis in value['domain']['axes'].items():
            values = axis['values']
            if (axis['mode'] == 'fixed' and len(values) != 1) or (
                    axis['mode'] == 'active' and (len(values) < 2 or any(a >= b for a, b in zip(values, values[1:])))):
                raise ContractError('InvalidType', '/domain/axes/' + key, 'Invalid fixed/active axis')
        node_ids: set[str] = set()
        for i, node in enumerate(value['nodes']):
            if node['id'] in node_ids:
                raise ContractError('IdentityMismatch', f'/nodes/{i}/id', 'Duplicate node ID')
            node_ids.add(node['id'])
            # Own evidence is a complete record and crosses the same boundary.
            parse_document(encoded(node['evidence']), root)
            if node['condition'] != node['evidence']['condition'] or node['coefficients'] != node['evidence']['canonical']['coefficients']:
                raise ContractError('IdentityMismatch', f'/nodes/{i}', 'Node/evidence mismatch')
            for key in ('geometryId', 'configId', 'reference', 'sourceType', 'provenance'):
                if value[key] != node['evidence'][key]:
                    raise ContractError('IdentityMismatch', f'/nodes/{i}/evidence/{key}',
                                        'Node evidence must retain common map identity/metadata')
            if any(value['fluid'][key] != node['evidence']['fluid'][key]
                   for key in ('rho_kg_m3', 'nu_m2_s')):
                raise ContractError('IdentityMismatch', f'/nodes/{i}/evidence/fluid', 'Common rho/nu required')
        _validate_lattice(value)
        if value['mapEligible']:
            if value['synthetic'] or profile['status']!='approved':
                raise ContractError('QualityProfileUnapproved','/mapEligible','Synthetic/unapproved metadata cannot declare real admission')
            if value['rights']['localUse']!='allowed':
                raise ContractError('RightsUnavailable','/rights/localUse','Real admission requires local-use evidence')
            qualified=all(value['quality'][key]['state']=='pass' for key in QUALITY_LAYERS[:7])
            for node in value['nodes']:
                evidence=node['evidence']
                if evidence['run']['flowRegime'] == 'unsteady':
                    raise ContractError('QualityGateFailed', '/mapEligible', 'Unsteady evidence is archival only in this version')
                qualified=qualified and evidence['qualityProfile']['status']=='approved' and evidence['run']['execution']=='complete' and evidence['run']['recording']=='sealed' and all(evidence['quality'][key]['state']=='pass' for key in QUALITY_LAYERS[:7])
            if not qualified:
                raise ContractError('QualityGateFailed','/mapEligible','Declared admission contradicts parsed quality/run metadata')
        if value['scientificState']=='validated' and (value['synthetic'] or value['quality']['scientific_validated']['state']!='pass'):
            raise ContractError('QualityGateFailed','/scientificState','Validated declaration contradicts parsed scientific evidence metadata')


def _validate_lattice(value: Record) -> None:
    """Check declared Cartesian vertices and adjacent cells, without admission."""
    axes = ('U', 'beta', 'h', 'theta', 'phi', 'alpha')
    coordinates = [value['domain']['axes'][key]['values'] for key in axes]
    nodes: dict[tuple[float, ...], str] = {}
    for i, node in enumerate(value['nodes']):
        coordinate = tuple(node['condition'][key] for key in axes)
        if coordinate in nodes:
            raise ContractError('IdentityMismatch', f'/nodes/{i}/condition', 'Duplicate node coordinate')
        nodes[coordinate] = node['id']
    # Reject impossible sizes before expanding a potentially huge Cartesian product.
    if (math.prod(len(axis) for axis in coordinates) != len(nodes)
            or any(coordinate not in nodes for coordinate in _product(*coordinates))):
        raise ContractError('OutsideCell', '/nodes', 'Complete declared Cartesian lattice required')
    intervals = [[(axis[0], axis[0])] if len(axis) == 1 else list(zip(axis, axis[1:]))
                 for axis in coordinates]
    cells: set[tuple[tuple[float, float], ...]] = set()
    cell_ids: set[str] = set()
    for i, cell in enumerate(value['cells']):
        if cell['id'] in cell_ids:
            raise ContractError('IdentityMismatch', f'/cells/{i}/id', 'Duplicate cell ID')
        cell_ids.add(cell['id'])
        bounds = tuple(tuple(cell['bounds'][key]) for key in axes)
        if bounds in cells:
            raise ContractError('IdentityMismatch', f'/cells/{i}/bounds', 'Duplicate cell bounds')
        cells.add(bounds)
        if any(bound not in allowed for bound, allowed in zip(bounds, intervals)):
            raise ContractError('OutsideCell', f'/cells/{i}/bounds', 'Adjacent declared axis bounds required')
        corners = [(lo,) if lo == hi else (lo, hi) for lo, hi in bounds]
        if cell['nodeIds'] != [nodes[coordinate] for coordinate in _product(*corners)]:
            raise ContractError('OutsideCell', f'/cells/{i}/nodeIds', 'Exact ordered real vertices required')
    if math.prod(len(axis) for axis in intervals) != len(cells):
        raise ContractError('OutsideCell', '/cells', 'All adjacent Cartesian cells required')
