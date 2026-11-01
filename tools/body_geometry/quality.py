"""Audit actual canonical native buffers; missing engineering/science stays UNKNOWN."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
from typing import Final, Literal, TypedDict

ROOT: Final = Path(__file__).resolve().parents[2]
GEOMETRY_SOURCES: Final = ('include/vehicle/studio_geometry.hpp', 'src/studio_geometry.cpp', 'include/vehicle/studio_model.hpp')
ASSEMBLY_SOURCES: Final = ('include/vehicle/studio_assembly.hpp', 'src/studio_assembly.cpp', 'include/vehicle/studio_model.hpp')
EXPORT_SOURCES: Final = tuple(dict.fromkeys((*GEOMETRY_SOURCES, *ASSEMBLY_SOURCES,
    'include/vehicle/display_geometry.hpp', 'include/vehicle/neutral_body.hpp', 'src/geometry_export.cpp',
    'tools/body_geometry/package.py', 'tools/body_geometry/quality.py', 'CMakeLists.txt')))
PAYLOADS: Final = ('assembly.canonical.json', 'scientific.canonical.json', 'appearance.canonical.json',
                  'package.canonical.json', 'vertices.f64le', 'triangles.u32le')
PATCHES: Final = ('paint', 'glass', 'hood', 'side', 'end', 'floor', 'wheelwell', 'tyre')
Status = Literal['PASS', 'FAIL', 'UNKNOWN']


class Check(TypedDict):
    name: str
    status: Status
    scope: str
    detail: str
    witness: str


class NativeCheck(TypedDict):
    name: str
    status: Status
    scope: str
    detail: str
    witnessFaces: list[int]


class NativeAudit(TypedDict):
    checks: list[NativeCheck]
    solverReady: bool


class AuditReceipt(TypedDict):
    scope: str
    verticesSha256: str
    trianglesSha256: str
    audit: NativeAudit


class QualityReport(TypedDict):
    schema: str
    status: Status
    checks: list[Check]
    solverReady: bool
    mapEligible: bool
    scientificValidation: str
    scientificGeometryHash: str
    exportExecutableSha256: str
    nativeAudit: AuditReceipt


@dataclass(frozen=True, slots=True)
class QualityInput:
    package: Path
    executable: Path


@dataclass(frozen=True, slots=True)
class AssemblyComponent:
    id: str
    translation: tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class QualityError(ValueError):
    field: str
    detail: str

    def __str__(self) -> str:
        return f'{self.field}: {self.detail}'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes() -> dict[str, str]:  # noqa: DICT_OK - path-indexed source inventory.
    return {name: sha(ROOT/name) for name in EXPORT_SOURCES}


def native(executable: Path, *arguments: str) -> bytes:
    """Use the real executable; no inferred or foreign build identity."""
    process = subprocess.run([str(executable), *arguments], capture_output=True, timeout=180)
    if process.returncode:
        raise QualityError('native '+arguments[0], f'exit {process.returncode}: {process.stderr.decode(errors="replace")}')
    return process.stdout


def _document(path: Path):
    value = json.loads(path.read_bytes())
    if type(value) is not dict:
        raise QualityError(path.name, 'expected JSON object')
    return value


def _components(path: Path) -> list[AssemblyComponent]:
    """Parse the five indexed surface components before using their world transforms."""
    parts = _document(path).get('components')
    field = path.name+'/components'
    if type(parts) is not list or len(parts) != 5:
        raise QualityError(field, 'expected array of five indexed surface components')
    result: list[AssemblyComponent] = []
    for index, part in enumerate(parts):
        witness = f'{field}/{index}'
        if type(part) is not dict:
            raise QualityError(witness, 'expected component object')
        name = part.get('id')
        if type(name) is not str:
            raise QualityError(witness+'/id', 'expected component identifier string')
        encoded = part.get('translationM')
        witness += '/translationM'
        if type(encoded) is not list or len(encoded) != 3:
            raise QualityError(witness, f'{name}: expected three binary64 entries')
        translation: list[float] = []
        for axis, item in enumerate(encoded):
            if type(item) is not str or len(item) != 16 or any(c not in '0123456789abcdefABCDEF' for c in item):
                raise QualityError(f'{witness}/{axis}', f'{name}: expected 16 hexadecimal digits for binary64')
            value = struct.unpack('<d', bytes.fromhex(item))[0]
            if not math.isfinite(value):
                raise QualityError(f'{witness}/{axis}', f'{name}: expected finite binary64')
            translation.append(value)
        result.append(AssemblyComponent(name, (translation[0], translation[1], translation[2])))
    return result


def verify_native_identity(executable: Path):
    """Reject a stale native build before creating an export directory."""
    raw = native(executable, '--studio-identity')
    identity = json.loads(raw)
    legacy = ('include/vehicle/display_geometry.hpp', 'include/vehicle/neutral_body.hpp', 'src/geometry_export.cpp')
    expected = hashlib.sha256(''.join(sha(ROOT/name) for name in legacy).encode('ascii')).hexdigest()
    if identity['sourceFingerprint'] != expected:
        raise QualityError('sourceFingerprint', 'export executable stale; rebuild current NATIVE source')
    for names, actual in ((GEOMETRY_SOURCES, identity['geometry']['source']['inputSha256']),
                          (ASSEMBLY_SOURCES, identity['assembly']['sourceInputSha256'])):
        expected = hashlib.sha256(':'.join(sha(ROOT/name) for name in names).encode('ascii')).hexdigest()
        if expected != actual:
            raise QualityError(names[1], 'native compiled source bytes differ from current NATIVE checkout')
    return raw, identity


def inspect_studio(request: QualityInput) -> QualityReport:
    """Recompute domains, native witnesses and complete OBJ/STL coordinate roundtrip."""
    from .package import read_obj, triangle_normal

    package, executable = request.package, request.executable.resolve(strict=True)
    _, identity = verify_native_identity(executable)
    manifest = _document(package/'manifest.json')
    if manifest.get('producer') != 'vehicle::studio::makeStudioGeometry' or manifest.get('schema') != 2:
        raise QualityError('manifest.json', 'legacy neutral/foreign producer is not canonical studio')
    components = _components(package/'assembly.canonical.json')
    checks: list[Check] = []

    def check(name: str, good: bool, witness: str) -> None:
        checks.append(Check(name=name, status='PASS' if good else 'FAIL', scope='actual package bytes',
                            detail='verified' if good else 'mismatch or missing required value', witness=witness))

    for domain, field in (('assembly', 'assemblyHash'), ('scientific', 'scientificGeometryHash'),
                          ('appearance', 'appearanceHash'), ('package', 'packageHash')):
        raw = (package/(domain+'.canonical.json')).read_bytes()
        expected = hashlib.sha256(('studio-'+domain+'-1').encode()+b'\0'+raw).hexdigest()
        check('canonicalDomain', manifest[field] == expected, domain+'.canonical.json / '+field)
    canonical_package = _document(package/'package.canonical.json')
    check('nativeManifest', canonical_package['manifest'] == {k: v for k, v in manifest.items() if k != 'packageHash'}, 'manifest.json')
    listed = {item['path']: item for item in canonical_package['files']}
    check('payloadCoverage', set(listed) == set(PAYLOADS)-{'package.canonical.json'}, 'package.canonical.json/files')
    for name in sorted(set(PAYLOADS)-{'package.canonical.json'}):
        item = listed[name]
        raw = (package/name).read_bytes()
        check('payloadBytes', item['sha256'] == hashlib.sha256(raw).hexdigest() and item['byteLength'] == len(raw), name)
    scientific = _document(package/'scientific.canonical.json')
    for field, name in (('vertices', 'vertices.f64le'), ('triangles', 'triangles.u32le')):
        descriptor = scientific[field]
        check('scientificBufferBinding', descriptor['path'] == name and descriptor['sha256'] == sha(package/name)
              and descriptor['byteLength'] == (package/name).stat().st_size, 'scientific.canonical.json/'+field)
    for field in ('scientificGeometryHash', 'assemblyHash'):
        check('currentCanonicalMaster', manifest[field] == identity['geometry'][field], 'manifest.json/'+field)
    color_fields = {'appearanceHash', 'packageHash'}
    check('nativeManifestAuthority', {k: v for k, v in manifest.items() if k not in color_fields}
          == {k: v for k, v in identity['geometry'].items() if k not in color_fields}, 'manifest.json/native producer metadata')
    assembly = _document(package/'assembly-manifest.json')
    check('engineeringAssembly', assembly == identity['assembly'], 'assembly-manifest.json')
    config = _document(package/'configuration.json')
    check('frozenAssembly', config['engineeringState'] == assembly['state'] and config['hoodDegrees'] == 0
          and config['engineMode'] == 0 and config['crankRadians'] == assembly['crankRadians']
          and config['wheelSteer_rad'] == 0 and config['suspensionTravel_m'] == 0 and config['wheelPhase_rad'] == 0,
          'configuration.json/engineeringState,hoodDegrees,engineMode,crankRadians,wheelSteer_rad,suspensionTravel_m,wheelPhase_rad')
    check('sourceBinding', config['sourceHashes'] == source_hashes(), 'configuration.json/sourceHashes')
    check('SIUnits', config['positionUnit'] == 'm' and config['frame'] == 'body_x_forward_y_left_z_up', 'configuration.json/positionUnit,frame')
    check('solverGate', manifest['solverReady'] is False and manifest['mapEligible'] is False
          and config['solverReady'] is False and config['mapEligible'] is False,
          'manifest.json/solverReady,mapEligible')
    # Read the actual length-prefixed buffers, not the decimal preview or supplied audit.
    vb, ib = (package/'vertices.f64le').read_bytes(), (package/'triangles.u32le').read_bytes()
    for name, raw, width in (('vertices.f64le', vb, 24), ('triangles.u32le', ib, 20)):
        if len(raw) < 8 or (len(raw)-8) % width or struct.unpack('<Q', raw[:8])[0] != (len(raw)-8)//width:
            raise QualityError(name, 'count/byteLength mismatch')
    vertices = list(struct.iter_unpack('<ddd', vb[8:]))
    faces = list(struct.iter_unpack('<IIIII', ib[8:]))
    decimal = _document(package/'geometry.float64.json')
    check('Float64JSONRoundtrip', decimal['verticesFloat64'] == [list(v) for v in vertices]
          and decimal['indexedTriangles'] == [list(f) for f in faces], 'geometry.float64.json/all coordinates and face records')
    authority: AuditReceipt = json.loads(native(executable, '--studio-audit', str(package.resolve())))
    check('auditInputBinding', authority['verticesSha256'] == sha(package/'vertices.f64le') and
          authority['trianglesSha256'] == sha(package/'triangles.u32le'), 'native audit input SHA256')
    audit = authority['audit']
    # Native diagnostics carry real zero-based triangle pairs; never copy old reports.
    for item in audit['checks']:
        checks.append(Check(name=item['name'], status=item['status'], scope=item['scope'],
                            detail=item['detail'], witness='triangles.u32le/face/'+str(item['witnessFaces'])))
    valid = all(math.isfinite(x) for p in vertices for x in p) and bool(faces)
    valid = valid and all(max(a, b, c) < len(vertices) and component < 5 and patch < 8
                          for a, b, c, component, patch in faces)
    check('faceRecords', valid, 'triangles.u32le / vertices.f64le')
    if valid:
        owners = {v: component for a, b, c, component, _ in faces for v in (a, b, c)}
        world = [tuple(x+t for x, t in zip(p, components[owners[i]].translation)) if i in owners else p for i, p in enumerate(vertices)]
        obj_vertices, obj_faces = read_obj(package/'surface.obj')
        expected_faces = [(components[component].id+'_'+PATCHES[patch], (a, b, c)) for a, b, c, component, patch in faces]
        check('OBJRoundtrip', obj_vertices == world and obj_faces == expected_faces, 'surface.obj/all vertices and grouped faces')
        expected = [world[v] for a, b, c, _, _ in faces for v in (a, b, c)]
        stl_lines = (package/'surface-candidate.stl').read_text(encoding='ascii').splitlines()
        actual = [tuple(map(float, line.split()[1:])) for line in stl_lines if line.lstrip().startswith('vertex ')]
        check('STLRoundtrip', actual == expected, 'surface-candidate.stl/all facet coordinates')
        normals = [tuple(map(float, line.split()[2:])) for line in stl_lines if line.lstrip().startswith('facet normal ')]
        normal_ok = len(normals) == len(faces)
        for i, n in enumerate(normals[:len(faces)]):
            cross = triangle_normal(expected[3*i:3*i+3])
            normal_ok = normal_ok and abs(math.hypot(*n)-1) < 1e-12 and sum(x*y for x, y in zip(n, cross)) > 0
        check('STLNormals', normal_ok, 'surface-candidate.stl/all facet normals')
        patch_manifest = _document(package/'patch-manifest.json')
        counts = Counter(f[4] for f in faces)
        check('patchCoverage', patch_manifest['patches'] == [{'id': i, 'name': name, 'faces': counts[i]} for i, name in enumerate(PATCHES)]
              and set(counts) == set(range(8)), 'patch-manifest.json/patches')
    for field in ('Q_m', 'referenceArea_m2', 'referenceLength_m', 'rho_kg_m3', 'nu_m2_s', 'groundMotion', 'wheelAngularVelocity_rad_s'):
        value = config.get(field)
        checks.append(Check(name='solverCondition', status='UNKNOWN', scope='frozen CFD configuration',
                            detail='missing' if value is None else 'supplied value has no independently validated solver contract', witness='configuration.json/'+field))
    q = config.get('Q_m')
    if q is not None:
        good_q = type(q) is list and len(q) == 3 and all(type(x) in (int, float) and math.isfinite(x) for x in q)
        check('QDefinition', good_q and bool(config.get('Q_source')), 'configuration.json/Q_m,Q_source')
    if (package/'export-manifest.json').exists():
        outer = _document(package/'export-manifest.json')
        check('exportGateFlags', outer['schema'] == 'studio-engineering-export-1' and outer['solverReady'] is False
              and outer['mapEligible'] is False and outer['scientificValidation'] == 'blocked', 'export-manifest.json/gate flags')
        claim = outer.pop('exportPackageHash')
        raw = json.dumps(outer, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        check('exportPackageHash', claim == hashlib.sha256(b'studio-engineering-export-1\0'+raw).hexdigest(), 'export-manifest.json')
        check('executableBinding', outer['exportExecutableSha256'] == sha(executable), str(executable))
        names = {p.name for p in package.iterdir() if p.is_file()}-{'export-manifest.json'}
        check('exportFileCoverage', set(outer['files']) == names, 'export-manifest.json/files')
        for name in sorted(names):
            item = outer['files'].get(name, {})
            check('exportFileBytes', item.get('sha256') == sha(package/name) and item.get('bytes') == (package/name).stat().st_size, name)
    status: Status = 'FAIL' if any(c['status'] == 'FAIL' for c in checks) else 'UNKNOWN'
    return QualityReport(schema='studio-quality-1', status=status, checks=checks, solverReady=False, mapEligible=False,
                         scientificValidation='blocked', scientificGeometryHash=manifest['scientificGeometryHash'],
                         exportExecutableSha256=sha(executable), nativeAudit=authority)
