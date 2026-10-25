"""Import the explicit OpenCFD v2606 ASCII subset, without science admission.

CLI: python -B -m tools.cfd.result_import --job JOB --output FRESH_RESULT.
JOB is cfd-job-2. Exactly one artifact has role result_import_declaration: an
existing cfd-sixwrench-evidence-1 record used for source/reference declarations.
Its loads/canonical/statistics/quality are REPLACED by parsed observations, never
used as fallback values. Every declared source must also be frozen in JOB.

Mesh artifact roles are openfoam.points/faces/owner/neighbour/boundary; optional
turbulence fields are openfoam.k/omega. run.settingsRef names controlDict,
run.historyRef force.dat, and role openfoam.moment names moment.dat. Field refs
name p/U/wallShearStress. associationRef uses DES-026's runId/caseId/gridId,
geometryId/configId/units/interval/nature (nature must be volume_fields).
normalizationRef is a source note with lengthUnit=m, forceUnit=N, momentUnit=N*m,
solverVersion=OpenCFD-v2606, wallShearStressConvention=OpenCFD-v2606.

Only planar convex faces, explicit patch names, uniform/nonuniform scalar/vector
values, steady last snapshots, laminar or kOmegaSST, and global Cartesian forces
are supported. No dictionary evaluation, interpolation, or reconstructed fields.
Missing field values retain null masks outside the force surface. Missing shear
or required refs produces an incomplete diagnostic, never a valid result node.

Official format/sign references (tag OpenFOAM-v2606): gitlab.com/openfoam/core/
openfoam/-/blob/OpenFOAM-v2606/src/functionObjects/forces/forces/forces.C,
forces/forceCoeffs/forceCoeffs.C, field/wallShearStress/wallShearStress.C;
src/OpenFOAM/db/functionObjects/writeFile/writeFileTemplates.C.
The separate integration includes pressure/viscous only; porous stays raw.

Sources are bounded (64 MiB/file, 256 MiB total, 200000 labels/elements) and
every ASCII source must carry the OpenFOAM banner; the banner release field may
be '2606' (real v2606 solver output) or 'v2606' (user dictionaries), and both
normalize to 2606. The forces dictionary must declare writePrecision >= 17:
the frozen 1e-10 total/component identity cannot be proven from coarser ASCII
output, so a lower or missing value is reported as InsufficientSourcePrecision
instead of being silently accepted.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
import sys
from typing import Final

from tools.cfd import contracts as c


# SIZE_OK: task14 explicitly owns only this importer and its test module.
VERSION: Final = 'OpenCFD-v2606'
MAX_FILE: Final = 64 * 1024 * 1024
MAX_TOTAL: Final = 256 * 1024 * 1024
MAX_ELEMENTS: Final = 200000
NUMBER: Final = re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z')
TOKEN: Final = re.compile(r'\s+|/\*.*?\*/|//[^\n]*|"[^"\r\n]*"|[{}()\[\];]|[^\s{}()\[\];"]+', re.S)
type Vec = tuple[float, float, float]
type Foam = str | list[Foam] | dict[str, Foam]


def fail(code: str, where: str, reason: str) -> None:
    raise c.ContractError(code, where, reason)


def require(ok: bool, where: str, reason: str, code: str = 'InvalidType') -> None:
    if not ok:
        fail(code, where, reason)


def scalar(value: Foam, where: str) -> float:
    require(isinstance(value, str) and NUMBER.fullmatch(value) is not None,
            where, 'Finite ASCII numeric literal required', 'NonFinite')
    result = float(value)
    require(math.isfinite(result), where, 'Numeric overflow', 'NonFinite')
    return result


def label(value: Foam, where: str) -> int:
    require(isinstance(value, str) and len(value) <= 6 and re.fullmatch(r'\d+', value) is not None,
            where, 'Nonnegative label required', 'BadTopology')
    result = int(value)
    require(result <= MAX_ELEMENTS, where, 'ASCII element/label limit exceeded')
    return result


def vector(value: Foam, where: str) -> Vec:
    require(isinstance(value, list) and len(value) == 3, where, 'Three components required')
    return tuple(scalar(v, where) for v in value)


def add(a: Vec, b: Vec) -> Vec:
    return tuple(x + y for x, y in zip(a, b))


def scale(a: Vec, s: float) -> Vec:
    return tuple(x * s for x in a)


def cross(a: Vec, b: Vec) -> Vec:
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a: Vec, b: Vec) -> float:
    try:
        result = math.fsum(x*y for x, y in zip(a, b))
    except (ValueError, OverflowError) as exc:
        raise c.ContractError('NonFinite', '/arithmetic', 'Vector product overflow') from exc
    require(math.isfinite(result), '/arithmetic', 'Vector product overflow', 'NonFinite')
    return result


def norm(a: Vec) -> float:
    return math.hypot(*a)


class Tokens:
    """A bounded lexical reader, deliberately without OpenFOAM evaluation."""

    def __init__(self, raw: bytes, where: str):
        self.where = where
        require(len(raw) <= MAX_FILE, where, 'ASCII file exceeds 64 MiB')
        try:
            text = raw.decode('ascii', errors='strict')
        except UnicodeError as exc:
            raise c.ContractError('UnsupportedFormat', where, 'Only uncompressed ASCII is supported') from exc
        require(not any(ord(ch) < 32 and ch not in '\r\n\t' for ch in text),
                where, 'Binary/control bytes rejected', 'UnsupportedFormat')
        self.items: list[str] = []
        end = 0
        for match in TOKEN.finditer(text):
            require(match.start() == end, where, 'Unsupported ASCII token', 'UnsupportedFormat')
            end = match.end()
            token = match[0]
            if token.isspace() or token.startswith(('/*', '//')):
                continue
            require(not token.startswith('#') and '$' not in token and '/*' not in token,
                    where, 'Directives, substitutions and malformed comments rejected', 'UnsupportedFormat')
            self.items.append(token.strip('"'))
        require(end == len(text), where, 'Truncated or unsupported ASCII token', 'UnsupportedFormat')
        self.pos = 0

    def take(self, expected: str | None = None) -> str:
        require(self.pos < len(self.items), self.where, 'Truncated ASCII document')
        item = self.items[self.pos]
        self.pos += 1
        require(expected is None or item == expected, self.where, f'Expected {expected}, got {item}')
        return item

    def peek(self) -> str:
        return self.items[self.pos] if self.pos < len(self.items) else ''

    def group(self, end: str, depth: int = 0) -> list[Foam]:
        require(depth < 24, self.where, 'ASCII nesting limit exceeded')
        result: list[Foam] = []
        while self.peek() != end:
            token = self.take()
            match token:
                case '(':
                    result.append(self.group(')', depth + 1))
                case '[':
                    result.append(self.group(']', depth + 1))
                case '{':
                    result.append(self.dictionary('}', depth + 1))
                case ')' | ']' | '}' | ';':
                    fail('UnsupportedFormat', self.where, 'Unbalanced ASCII group')
                case _:
                    result.append(token)
        self.take(end)
        return result

    def dictionary(self, end: str = '', depth: int = 0) -> dict[str, Foam]:
        require(depth < 24, self.where, 'ASCII nesting limit exceeded')
        result: dict[str, Foam] = {}
        while self.peek() != end:
            key = self.take()
            require(key not in result, self.where + '/' + key, 'Duplicate dictionary entry', 'DuplicateKey')
            require(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.:-]*', key) is not None,
                    self.where, 'Only explicit dictionary/patch names supported', 'UnsupportedFormat')
            if self.peek() == '{':
                self.take('{')
                result[key] = self.dictionary('}', depth + 1)
            else:
                result[key] = self.group(';', depth + 1)
        if end:
            self.take(end)
        return result

    def header(self, expected: tuple[str, str]) -> dict[str, Foam]:
        self.take('FoamFile')
        self.take('{')
        header = self.dictionary('}')
        require(entry(header, 'format', self.where) == ['ascii'], self.where,
                'Binary OpenFOAM format rejected', 'UnsupportedFormat')
        require(entry(header, 'version', self.where) == ['2.0'], self.where,
                'Unsupported OpenFOAM stream version', 'UnsupportedFormat')
        require(entry(header, 'class', self.where) == [expected[0]] and
                entry(header, 'object', self.where) == [expected[1]], self.where,
                'OpenFOAM class/object mismatch', 'IdentityMismatch')
        return header

    def counted(self) -> list[Foam]:
        count = label(self.take(), self.where)
        self.take('(')
        result = self.group(')')
        require(len(result) == count, self.where, 'Declared list count mismatch')
        return result

    def finish(self) -> None:
        require(self.pos == len(self.items), self.where, 'Trailing ASCII content rejected')


def entry(value: dict[str, Foam], key: str, where: str) -> Foam:
    require(key in value, where + '/' + key, 'Required source entry missing', 'MissingField')
    return value[key]


def one(value: dict[str, Foam], key: str, where: str) -> Foam:
    result = entry(value, key, where)
    require(isinstance(result, list) and len(result) == 1, where + '/' + key, 'One entry value required')
    return result[0]


@dataclass(frozen=True, slots=True)
class Patch:
    name: str
    kind: str
    start: int
    count: int


@dataclass(frozen=True, slots=True)
class Mesh:
    points: tuple[Vec, ...]
    faces: tuple[tuple[int, ...], ...]
    owner: tuple[int, ...]
    neighbour: tuple[int, ...]
    patches: tuple[Patch, ...]
    areas: tuple[Vec, ...]
    centres: tuple[Vec, ...]
    volumes: tuple[float, ...]


def face_geometry(indices: tuple[int, ...], points: tuple[Vec, ...]) -> tuple[Vec, Vec]:
    where = '/mesh/faces'
    require(len(indices) >= 3 and len(set(indices)) == len(indices)
            and all(0 <= i < len(points) for i in indices), where, 'Invalid/repeated point index', 'BadTopology')
    vertices = [points[i] for i in indices]
    origin = vertices[0]
    triangles = [(scale(cross(add(b, scale(origin, -1)), add(d, scale(origin, -1))), .5),
                  scale(add(add(origin, b), d), 1/3))
                 for b, d in zip(vertices[1:-1], vertices[2:])]
    area = tuple(math.fsum(t[0][i] for t in triangles) for i in range(3))
    magnitude = norm(area)
    require(math.isfinite(magnitude), where, 'Face area arithmetic overflow', 'NonFinite')
    require(magnitude > 0, where, 'Degenerate face', 'BadTopology')
    normal = scale(area, 1/magnitude)
    diameter = max(norm(add(v, scale(origin, -1))) for v in vertices)
    require(all(abs(dot(add(v, scale(origin, -1)), normal)) <= 1e-10*diameter for v in vertices),
            where, 'Nonplanar faces unsupported', 'UnsupportedFormat')
    weights = [dot(t[0], normal) for t in triangles]
    require(all(w > 0 for w in weights), where, 'Concave/degenerate faces unsupported', 'UnsupportedFormat')
    # Convexity is checked at EVERY corner, not just at the fan root.
    require(all(dot(cross(add(vertices[(i+1) % len(vertices)], scale(v, -1)),
                              add(vertices[(i+2) % len(vertices)], scale(vertices[(i+1) % len(vertices)], -1))), normal) > 0
                for i, v in enumerate(vertices)), where, 'Concave face unsupported', 'UnsupportedFormat')
    centre = tuple(math.fsum(w*t[1][i] for w, t in zip(weights, triangles))/magnitude for i in range(3))
    return area, centre


def closed_edges(faces: list[tuple[int, ...]]) -> bool:
    edges: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            edges.setdefault(tuple(sorted((a, b))), []).append((a, b))
    return bool(edges) and all(len(e) == 2 and e[0] == e[1][::-1] for e in edges.values())


class Sources:
    """Frozen, bounded source bytes captured from the accepted job artifacts."""

    def __init__(self, job: c.Record, root: Path):
        self.declarations = {a['id']: a for a in (*job['inputArtifacts'], *job['outputArtifacts'])}
        self.raw: dict[str, bytes] = {}
        total = 0
        for name, art in self.declarations.items():
            require(art['bytes'] <= MAX_FILE, '/artifacts/' + name, 'Per-file parser limit exceeded')
            total += art['bytes']
            require(total <= MAX_TOTAL, '/artifacts', 'Total parser capture exceeds 256 MiB')
            with c.locked_read(root.joinpath(*c.safe_relative(art['path'])), max_bytes=MAX_FILE) as raw:
                require(len(raw) == art['bytes'] and c.digest(raw) == art['sha256'],
                        '/artifacts/' + name, 'Source bytes changed since freeze', 'HashMismatch')
                self.raw[name] = raw

    def role(self, role: str) -> str:
        matches = [a['id'] for a in self.declarations.values() if a['role'] == role]
        require(len(matches) == 1, '/artifacts', f'Exactly one {role} source required; whole_vehicle rejected', 'MissingField')
        return matches[0]

    def ascii(self, name: str) -> Tokens:
        text = self.text(name)
        release = re.search(r'\bVersion:\s*(\S+)', text)
        # Real v2606 solver output writes 'Version:  2606'; user dictionaries may
        # write 'v2606'. Both normalize to 2606; any other/missing release is rejected.
        require(release is not None and release[1].lstrip('vV') == '2606', '/artifacts/' + name,
                'Missing or unsupported OpenCFD release banner', 'UnsupportedFormat')
        return Tokens(text.encode('ascii'), '/artifacts/' + name)

    def text(self, name: str) -> str:
        art = self.declarations[name]
        require(not art['path'].lower().endswith(('.gz', '.bz2', '.xz', '.zip', '.zst')),
                '/artifacts/' + name, 'Compressed sources unsupported', 'UnsupportedFormat')
        try:
            result = self.raw[name].decode('ascii', errors='strict')
        except UnicodeError as exc:
            raise c.ContractError('UnsupportedFormat', '/artifacts/' + name, 'Only uncompressed ASCII supported') from exc
        require(not any(ord(ch) < 32 and ch not in '\r\n\t' for ch in result),
                '/artifacts/' + name, 'Binary/control bytes rejected', 'UnsupportedFormat')
        return result

    def note(self, name: str) -> c.Record:
        result = c.strict_json(self.raw[name])
        require(isinstance(result, dict), '/artifacts/' + name, 'Source note must be an object')
        return result


def read_mesh(sources: Sources) -> Mesh:
    values: dict[str, list[Foam]] = {}
    for name, kind in (('points', 'vectorField'), ('faces', 'faceList'), ('owner', 'labelList'),
                       ('neighbour', 'labelList'), ('boundary', 'polyBoundaryMesh')):
        reader = sources.ascii(sources.role('openfoam.' + name))
        reader.header((kind, name))
        count = label(reader.take(), reader.where)
        reader.take('(')
        if name == 'faces':
            parsed = []
            for _ in range(count):
                parsed.append(reader.counted())
        elif name == 'boundary':
            parsed = []
            for _ in range(count):
                patch = reader.take()
                reader.take('{')
                parsed.append({'name': patch, **reader.dictionary('}')})
        else:
            parsed = reader.group(')')
        if name in ('faces', 'boundary'):
            reader.take(')')
        require(len(parsed) == count, reader.where, 'Mesh list count mismatch', 'BadTopology')
        reader.finish()
        values[name] = parsed
    points = tuple(vector(p, '/mesh/points') for p in values['points'])
    require(all(isinstance(f, list) for f in values['faces']), '/mesh/faces', 'Face list required', 'BadTopology')
    faces = tuple(tuple(label(i, '/mesh/faces') for i in f) for f in values['faces'])
    owner = tuple(label(i, '/mesh/owner') for i in values['owner'])
    neighbour = tuple(label(i, '/mesh/neighbour') for i in values['neighbour'])
    require(bool(points) and bool(faces) and len(owner) == len(faces) and len(neighbour) < len(faces),
            '/mesh', 'Nonempty 3D volume topology required', 'BadTopology')
    require(all(a < b for a, b in zip(owner, neighbour)), '/mesh/neighbour',
            'Neighbour must differ from and follow owner', 'BadTopology')
    cells = max((*owner, *neighbour)) + 1
    require(cells <= MAX_ELEMENTS and set((*owner, *neighbour)) == set(range(cells)),
            '/mesh/owner', 'Sparse or out-of-range cell labels', 'BadTopology')
    patches: list[Patch] = []
    start = len(neighbour)
    for p in values['boundary']:
        require(isinstance(p, dict), '/mesh/boundary', 'Patch dictionary required')
        kind = one(p, 'type', '/mesh/boundary')
        require(kind in ('wall', 'patch', 'symmetryPlane'), '/mesh/boundary/type',
                '2D empty/wedge or unsupported patch type rejected', 'UnsupportedFormat')
        item = Patch(p['name'], kind, label(one(p, 'startFace', '/mesh/boundary'), '/mesh/boundary'),
                     label(one(p, 'nFaces', '/mesh/boundary'), '/mesh/boundary'))
        require(item.start == start and item.start + item.count <= len(faces)
                and item.name not in [v.name for v in patches], '/mesh/boundary',
                'Patch overlap, hole, duplicate identity or bad index', 'BadTopology')
        patches.append(item)
        start += item.count
    require(start == len(faces), '/mesh/boundary', 'Boundary coverage incomplete', 'BadTopology')
    geometry = [face_geometry(f, points) for f in faces]
    per_cell: list[list[tuple[int, int]]] = [[] for _ in range(cells)]
    for i, cell in enumerate(owner):
        per_cell[cell].append((i, 1))
    for i, cell in enumerate(neighbour):
        per_cell[cell].append((i, -1))
    volumes = []
    for cell_faces in per_cell:
        oriented = [faces[i] if sign == 1 else faces[i][::-1] for i, sign in cell_faces]
        require(closed_edges(oriented), '/mesh/cells', 'Cell shell not closed/oriented', 'BadTopology')
        origin = points[oriented[0][0]]
        volume = math.fsum(sign*dot(add(geometry[i][1], scale(origin, -1)), geometry[i][0])/3
                           for i, sign in cell_faces)
        require(math.isfinite(volume) and volume > 0, '/mesh/cells', 'Nonpositive cell volume', 'BadTopology')
        volumes.append(volume)
    return Mesh(points, faces, owner, neighbour, tuple(patches), tuple(g[0] for g in geometry),
                tuple(g[1] for g in geometry), tuple(volumes))


@dataclass(frozen=True, slots=True)
class Field:
    dimensions: tuple[float, ...]
    internal: tuple[float | Vec, ...]
    boundary: dict[str, tuple[float | Vec | None, ...]]
    location: str


def field_values(values: Foam, shape: tuple[int, int], where: str) -> tuple[float | Vec, ...]:
    count, width = shape
    require(isinstance(values, list) and bool(values), where, 'Explicit field value missing')
    convert = scalar if width == 1 else vector
    match values[0]:
        case 'uniform':
            require(len(values) == 2, where, 'Malformed uniform field')
            return (convert(values[1], where),) * count
        case 'nonuniform':
            require(len(values) == 4 and values[1] == ('List<scalar>' if width == 1 else 'List<vector>')
                    and label(values[2], where) == count and isinstance(values[3], list)
                    and len(values[3]) == count, where, 'Nonuniform field association/count mismatch')
            return tuple(convert(v, where) for v in values[3])
        case _:
            fail('UnsupportedFormat', where, 'Only explicit uniform/nonuniform values supported')


def read_field(sources: Sources, identity: tuple[str, str, int], mesh: Mesh) -> Field:
    ref, name, width = identity
    reader = sources.ascii(ref)
    header = reader.header(('volScalarField' if width == 1 else 'volVectorField', name))
    content = reader.dictionary()
    reader.finish()
    dimensions = one(content, 'dimensions', reader.where)
    require(isinstance(dimensions, list) and len(dimensions) == 7, reader.where, 'Seven SI dimensions required', 'BadUnit')
    internal = field_values(entry(content, 'internalField', reader.where), (len(mesh.volumes), width), reader.where)
    boundary = entry(content, 'boundaryField', reader.where)
    require(isinstance(boundary, dict) and set(boundary) == {p.name for p in mesh.patches},
            reader.where, 'Explicit exact mesh patch identities required', 'IdentityMismatch')
    mapped = {}
    for patch in mesh.patches:
        data = boundary[patch.name]
        require(isinstance(data, dict), reader.where, 'Patch dictionary required')
        entry(data, 'type', reader.where)
        mapped[patch.name] = (field_values(data['value'], (patch.count, width), reader.where)
                              if 'value' in data else (None,) * patch.count)
    location = one(header, 'location', reader.where)
    require(isinstance(location, str), reader.where, 'Numeric field location required')
    return Field(tuple(scalar(v, reader.where) for v in dimensions), internal, mapped, location)


@dataclass(frozen=True, slots=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple[float, ...], ...]
    metadata: dict[str, str]


def read_table(sources: Sources, ref: str) -> Table:
    # v2606 writeFileTemplates.C writes flat scalar components, not legacy vectors.
    text = sources.text(ref)
    columns: tuple[str, ...] = ()
    metadata: dict[str, str] = {}
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('#'):
            comment = line[1:].strip()
            if comment.startswith('Time ') or comment.startswith('Time\t'):
                require(not columns, '/history', 'Repeated table header')
                columns = tuple(comment.split())
            elif ':' in comment:
                key, value = (v.strip() for v in comment.split(':', 1))
                require(key not in metadata, '/history', 'Repeated header metadata')
                metadata[key] = value
            continue
        require(bool(columns), '/history', 'Table columns must precede observations')
        row = tuple(scalar(v, '/history') for v in line.split())
        require(len(row) == len(columns) and len(rows) < MAX_ELEMENTS,
                '/history', 'Table width/observation limit mismatch')
        require(not rows or row[0] > rows[-1][0], '/history', 'Repeated/reversed time index')
        rows.append(row)
    require(bool(rows), '/history', 'Empty load history')
    return Table(columns, tuple(rows), metadata)


def header_vector(table: Table, key: str) -> Vec:
    require(key in table.metadata, '/history/' + key, 'Missing table reference/direction', 'MissingWrenchMetadata')
    reader = Tokens(table.metadata[key].encode('ascii'), '/history/' + key)
    reader.take('(')
    result = vector(reader.group(')'), reader.where)
    reader.finish()
    return result


def raw_loads(tables: tuple[Table, Table], porous: bool, precision: int) -> c.Record:
    require([r[0] for r in tables[0].rows] == [r[0] for r in tables[1].rows],
            '/history', 'Force and moment observation indices differ', 'IdentityMismatch')
    names = ('total', 'pressure', 'viscous', 'porous') if porous else ('total', 'pressure', 'viscous')
    result: c.Record = {'forceUnit': 'N', 'momentUnit': 'N*m', 'authority': 'raw_forces', 'forceCoeffsRef': None}
    for kind, table in zip(('force', 'moment'), tables):
        expected = ('Time', *(name + '_' + axis for name in names for axis in ('x', 'y', 'z')))
        require(table.columns == expected, '/history', 'Unsupported v2606 integrated table columns', 'UnsupportedFormat')
        for row in table.rows:
            for i in range(3):
                subtotal = math.fsum(row[1+3*j+i] for j in range(1, len(names)))
                if abs(subtotal-row[1+i]) > 1e-10*max(1., abs(row[1+i])):
                    if precision < 17:
                        fail('InsufficientSourcePrecision', '/history/total',
                             f'Source writePrecision {precision} cannot satisfy the frozen 1e-10 '
                             'total/component identity; 17 significant digits are required')
                    fail('IdentityMismatch', '/history/total', 'Raw total/component sum mismatch')
        for j, name in enumerate(names):
            result.setdefault(name, {})[kind] = list(table.rows[-1][1+3*j:4+3*j])
        if not porous:
            # Explicit porosity false in the frozen function dictionary is required.
            result.setdefault('porous', {})[kind] = [0., 0., 0.]
    return result


def validate_settings(sources: Sources, record: c.Record) -> tuple[bool, dict[str, Foam] | None, int]:
    reader = sources.ascii(record['run']['settingsRef'])
    reader.header(('dictionary', 'controlDict'))
    settings = reader.dictionary()
    functions = entry(settings, 'functions', reader.where)
    require(isinstance(functions, dict), reader.where, 'Function dictionaries required')
    forces = []
    coeffs = []
    for value in functions.values():
        require(isinstance(value, dict), reader.where, 'Explicit function dictionary required')
        match one(value, 'type', reader.where):
            case 'forces':
                forces.append(value)
            case 'forceCoeffs':
                coeffs.append(value)
            case 'wallShearStress':
                pass
            case _:
                fail('UnsupportedFormat', reader.where, 'Unsupported function object in narrow importer')
    require(len(forces) == 1 and len(coeffs) <= 1, reader.where, 'One forces function required')
    force = forces[0]
    require(one(force, 'p', reader.where) == 'p' and one(force, 'U', reader.where) == 'U'
            and one(force, 'rho', reader.where) == 'rhoInf', reader.where,
            'Only explicit p/U/constant rhoInf supported', 'UnsupportedFormat')
    density = record['pressure']['density_kg_m3']
    observed_ref = scalar(one(force, 'pRef', reader.where), reader.where)
    if record['pressure']['representation'] == 'kinematic':
        # pRef is kinematic (m2/s2) when p is kinematic; the declaration owns Pa.
        observed_ref *= density
    require(scalar(one(force, 'rhoInf', reader.where), reader.where) == record['fluid']['rho_kg_m3']
            and math.isclose(observed_ref, record['pressure']['referencePressure_Pa'], rel_tol=1e-12, abs_tol=0.),
            reader.where, 'Force density/pressure reference mismatch', 'MissingWrenchMetadata')
    if 'writePrecision' not in force:
        fail('InsufficientSourcePrecision', reader.where,
             'Forces source writePrecision must be declared; frozen 1e-10 identity requires 17 significant digits')
    precision = int(scalar(one(force, 'writePrecision', reader.where), reader.where))
    require(precision >= 17, reader.where,
            f'Source writePrecision {precision} cannot satisfy the frozen 1e-10 total/component identity; '
            '17 significant digits are required', 'InsufficientSourcePrecision')
    require(vector(one(force, 'CofR', reader.where), reader.where) == tuple(record['source']['momentReferenceSource_m']),
            reader.where, 'Force Q mismatch', 'MissingWrenchMetadata')
    require(one(force, 'patches', reader.where) == record['boundary']['surfaceSet'],
            reader.where, 'Force surface set differs from declaration', 'IdentityMismatch')
    require(not ({'coordinateSystem', 'CofR', 'directForceDensity', 'e1', 'e3'} - {'CofR'}).intersection(force),
            reader.where, 'Local/direct force density settings unsupported', 'UnsupportedFormat')
    porous = one(force, 'porosity', reader.where)
    require(porous in ('true', 'false'), reader.where, 'Explicit porosity true/false required')
    for coef in coeffs:
        for key in ('patches', 'rho', 'rhoInf', 'p', 'U', 'pRef', 'CofR', 'porosity'):
            require(entry(coef, key, reader.where) == entry(force, key, reader.where), reader.where,
                    f'forceCoeffs {key} mismatch', 'MissingWrenchMetadata')
        require(not {'coordinateSystem', 'directForceDensity'}.intersection(coef), reader.where,
                'Coefficient frame unsupported', 'UnknownFrame')
        for key, expected in (('Aref', record['reference']['referenceArea_m2']),
                              ('lRef', record['reference']['referenceLength_m']), ('magUInf', record['condition']['U'])):
            require(scalar(one(coef, key, reader.where), reader.where) == expected, reader.where,
                    f'forceCoeffs {key} mismatch', 'MissingWrenchMetadata')
        require(vector(one(coef, 'dragDir', reader.where), reader.where) == (1., 0., 0.)
                and vector(one(coef, 'liftDir', reader.where), reader.where) == (0., 0., 1.), reader.where,
                'Only source Cartesian coefficient axes supported', 'UnknownFrame')
    return porous == 'true', coeffs[0] if coeffs else None, precision


def integrate(mesh: Mesh, fields: dict[str, Field], record: c.Record) -> c.Record:
    selected = record['boundary']['surfaceSet']
    require(len(set(selected)) == len(selected) and set(selected) <= {p.name for p in mesh.patches},
            '/boundary/surfaceSet', 'Duplicate or missing force patches', 'IdentityMismatch')
    indices = [i for p in mesh.patches if p.name in selected for i in range(p.start, p.start+p.count)]
    require(bool(indices), '/boundary/surfaceSet',
            'No observed surface faces: incomplete; whole_vehicle rejected', 'MissingField')
    closed = closed_edges([mesh.faces[i] for i in indices])
    origin = mesh.points[mesh.faces[indices[0]][0]]
    body_volume = -math.fsum(dot(add(mesh.centres[i], scale(origin, -1)), mesh.areas[i])/3 for i in indices)
    if closed:
        require(body_volume > 0, '/boundary', 'Selected shell normals do not bound an exterior body', 'BadTopology')
    density = record['pressure']['density_kg_m3']
    p_factor = density if record['pressure']['representation'] == 'kinematic' else 1.
    shear_factor = density if fields['wallShearStress'].dimensions == (0., 2., -2., 0., 0., 0., 0.) else 1.
    accum: dict[str, list[tuple[Vec, Vec]]] = {'pressure': [], 'viscous': []}
    q = tuple(record['source']['momentReferenceSource_m'])
    for patch in mesh.patches:
        if patch.name not in selected:
            continue
        require(patch.kind == 'wall', '/boundary', 'Force surface must be a wall', 'IdentityMismatch')
        for j, i in enumerate(range(patch.start, patch.start+patch.count)):
            p = fields['p'].boundary[patch.name][j]
            shear = fields['wallShearStress'].boundary[patch.name][j]
            require(p is not None and shear is not None, '/fields/' + patch.name,
                    'Missing surface p/shear: partial/display only; whole_vehicle rejected', 'MissingField')
            # Sf points OUT of fluid, INTO the vehicle: n_body = -Sf/|Sf|.
            # v2606 wallShearStress=(-Sf/|Sf|)&Reff; raw viscous force=+Sf&Reff.
            fp = scale(mesh.areas[i], p*p_factor-record['pressure']['referencePressure_Pa'])
            fv = scale(shear, -shear_factor*norm(mesh.areas[i]))
            lever = add(mesh.centres[i], scale(q, -1))
            accum['pressure'].append((fp, cross(lever, fp)))
            accum['viscous'].append((fv, cross(lever, fv)))
    result: c.Record = {'frame': record['source']['frame'], 'referencePointSource_m': list(q),
                        'forceUnit': 'N', 'momentUnit': 'N*m', 'closed': closed,
                        'bodyVolume_m3': body_volume if closed else None,
                        'porous': None, 'method': 'planar-face traction quadrature; pressure/viscous only',
                        'scientificState': 'unvalidated', 'wholeVehicleEligible': False}
    for name, terms in accum.items():
        result[name] = {kind: [math.fsum(t[k][i] for t in terms) for i in range(3)]
                        for k, kind in enumerate(('force', 'moment'))}
    return result


def coefficients_diagnostic(sources: Sources, record: c.Record, table: Table) -> c.Record:
    for key, expected in (('Aref', record['reference']['referenceArea_m2']),
                          ('lRef', record['reference']['referenceLength_m']), ('magUInf', record['condition']['U'])):
        require(key in table.metadata and scalar(table.metadata[key], '/forceCoeffs') == expected,
                '/forceCoeffs/' + key, 'Coefficient reference mismatch', 'MissingWrenchMetadata')
    for key, expected in (('CofR', tuple(record['source']['momentReferenceSource_m'])),
                          ('dragDir', (1., 0., 0.)), ('sideDir', (0., 1., 0.)), ('liftDir', (0., 0., 1.)),
                          ('rollAxis', (1., 0., 0.)), ('pitchAxis', (0., 1., 0.)), ('yawAxis', (0., 0., 1.))):
        require(header_vector(table, key) == expected, '/forceCoeffs/' + key,
                'Coefficient Q/axis mismatch', 'MissingWrenchMetadata')
    names = ('Cd', 'Cs', 'Cl', 'CmRoll', 'CmPitch', 'CmYaw')
    require(len(set(table.columns)) == len(table.columns) and table.columns[0] == 'Time'
            and set(names) <= set(table.columns), '/forceCoeffs', 'Six coefficient columns required')
    require(table.rows[-1][0] == record['run']['statistics']['last'], '/forceCoeffs', 'Coefficient sample mismatch')
    qa = .5*record['fluid']['rho_kg_m3']*record['condition']['U']**2*record['reference']['referenceArea_m2']
    source_coeffs = [x/qa for x in record['loads']['total']['force']] + [
        x/(qa*record['reference']['referenceLength_m']) for x in record['loads']['total']['moment']]
    observed = [table.rows[-1][table.columns.index(name)] for name in names]
    return {'observed': observed, 'rawDerivedSourceAxes': source_coeffs,
            'difference': [a-b for a, b in zip(observed, source_coeffs)],
            'admission': 'diagnostic_only; no coefficient-derived replacement or scientific gate'}


@dataclass(frozen=True, slots=True)
class Imported:
    record: c.Record
    sources: Sources
    volume: c.Record
    integration: c.Record
    conversion: c.Record
    job_bytes: bytes


def import_job(path: Path) -> Imported:
    with c.locked_read(path) as raw:
        job_bytes = raw
    job = c.parse_document(job_bytes, path.parent)
    require(job['schema'] == 'cfd-job-2', '/schema', 'cfd-job-2 required', 'UnknownSchema')
    sources = Sources(job, path.parent)
    declaration_ref = sources.role('result_import_declaration')
    record = c.parse_document(sources.raw[declaration_ref], path.parent)
    require(record['schema'] == 'cfd-sixwrench-evidence-1', '/schema', 'Frozen wrench declaration required', 'UnknownSchema')
    require(record['sourceType'] in ('CFD', 'synthetic_fixture'), '/sourceType',
            '2D measurements/point Cp remain original observations; whole_vehicle rejected', 'UnsupportedFormat')
    for art in record['artifacts']:
        require(art['id'] in sources.declarations and art == sources.declarations[art['id']],
                '/artifacts', 'Declaration/job artifact mismatch', 'IdentityMismatch')
    for key in ('jobId', 'runId', 'generation'):
        require(record['run'][key] == job[key], '/run/' + key, 'Job identity mismatch', 'IdentityMismatch')
    require(record['synthetic'] or sources.declarations[record['run']['solverReceiptRef']]['role'] != 'fixture_receipt',
            '/sourceType', 'Software fixture receipt cannot be relabelled as native CFD', 'ProvenanceMismatch')
    receipt = sources.note(record['run']['solverReceiptRef'])
    require(record['synthetic'] or receipt.get('kind') != 'software_fixture',
            '/run/solverReceiptRef', 'Receipt content still declares a software fixture; role renaming cannot create native CFD',
            'ProvenanceMismatch')
    require(record['run']['flowRegime'] == 'steady' and record['run']['solverVersion'] == VERSION,
            '/run', 'Only explicitly selected steady OpenCFD-v2606 snapshots supported', 'UnsupportedFormat')
    require(record['run']['execution'] == job['execution'] and record['run']['recording'] == job['recording'],
            '/run', 'Job lifecycle mismatch', 'IdentityMismatch')
    note = sources.note(record['source']['normalizationRef'])
    for key, value in (('lengthUnit', 'm'), ('forceUnit', 'N'), ('momentUnit', 'N*m'),
                       ('solverVersion', VERSION), ('wallShearStressConvention', VERSION)):
        require(note.get(key) == value, '/source/normalization/' + key,
                'Missing/unsupported source scale, version or shear convention', 'MissingWrenchMetadata')
    require(record['pressure']['hydrostatic'] == 'not_applicable' and record['pressure']['representation'] in ('Pa', 'kinematic'),
            '/pressure', 'p_rgh/Cp reconstruction unsupported; whole_vehicle rejected', 'UnsupportedFormat')
    require(record['pressure']['density_kg_m3'] == record['fluid']['rho_kg_m3'],
            '/pressure/density_kg_m3', 'Pressure and fluid density differ', 'MissingWrenchMetadata')
    porous, coeff_settings, precision = validate_settings(sources, record)
    mesh = read_mesh(sources)
    fields = {name: read_field(sources, (record['fields'][key], name, width), mesh)
              for name, key, width in (('p', 'pRef', 1), ('U', 'uRef', 3), ('wallShearStress', 'wallShearRef', 3))}
    match record['boundary']['turbulenceModel']:
        case 'kOmegaSST':
            for name in ('k', 'omega'):
                fields[name] = read_field(sources, (sources.role('openfoam.' + name), name, 1), mesh)
        case 'laminar':
            pass
        case _:
            fail('UnsupportedFormat', '/boundary/turbulenceModel', 'Only laminar/kOmegaSST supported')
    for name, field in fields.items():
        expected = {'p': tuple(float(v) for v in record['pressure']['dimensions'][1:-1].split()),
                    'U': (0., 1., -1., 0., 0., 0., 0.), 'k': (0., 2., -2., 0., 0., 0., 0.),
                    'omega': (0., 0., -1., 0., 0., 0., 0.)}.get(name)
        require(field.dimensions == expected if expected is not None else field.dimensions in (
            (1., -1., -2., 0., 0., 0., 0.), (0., 2., -2., 0., 0., 0., 0.)), '/fields/' + name,
            'Actual field dimensions differ from declared SI quantities', 'BadUnit')
        if name in ('k', 'omega'):
            values = (*field.internal, *(v for patch in field.boundary.values() for v in patch if v is not None))
            require(all(v >= 0 if name == 'k' else v > 0 for v in values), '/fields/' + name,
                    'k must be nonnegative and omega positive', 'BadUnit')
    force = read_table(sources, record['run']['historyRef'])
    require(record['source']['rawRef'] == record['run']['historyRef'], '/source/rawRef',
            'Raw force authority must name the actual force history', 'IdentityMismatch')
    moment = read_table(sources, sources.role('openfoam.moment'))
    q = tuple(record['source']['momentReferenceSource_m'])
    require(header_vector(force, 'CofR') == q and header_vector(moment, 'CofR') == q,
            '/history/CofR', 'Raw history Q differs from source Q', 'MissingWrenchMetadata')
    observation = force.rows[-1][0]
    require(observation.is_integer() and all(scalar(v.location, '/fields/location') == observation for v in fields.values()),
            '/fields/location', 'Fields/raw forces must share last steady observation', 'IdentityMismatch')
    association = sources.note(record['fields']['associationRef'])
    for key in ('runId', 'caseId', 'gridId'):
        require(association.get(key) == record['run'][key], '/fields/association/' + key, 'Field run identity differs', 'IdentityMismatch')
    for key in ('geometryId', 'configId'):
        require(association.get(key) == record[key], '/fields/association/' + key, 'Field body identity differs', 'IdentityMismatch')
    require(association.get('nature') == 'volume_fields' and association.get('interval') == [observation, observation],
            '/fields/association', '2D/point/unsynchronised association cannot become a volume field', 'IdentityMismatch')
    shear_unit = 'Pa' if fields['wallShearStress'].dimensions[0] == 1 else 'm2/s2'
    require(shear_unit == ('Pa' if record['pressure']['representation'] == 'Pa' else 'm2/s2'),
            '/fields/wallShearStress', 'Pressure and wall shear representations must match; mixed kinematic/Pa rejected', 'BadUnit')
    require(association.get('units') == {'p': 'Pa' if record['pressure']['representation'] == 'Pa' else 'm2/s2',
            'U': 'm/s', 'wallShear': shear_unit, 'volume': 'm3'}, '/fields/association/units', 'Association unit mismatch', 'BadUnit')
    record['loads'] = raw_loads((force, moment), porous, precision)
    record['run']['statistics'] = {'indexKind': 'outer_iteration', 'first': int(observation), 'last': int(observation),
        'count': 1, 'method': 'last synchronous snapshot only; full raw history retained; not convergence',
        'transientDiscard_s': None, 'autocorrelationRef': None}
    rotation = record['source']['rotationBodyFromSource']
    force_body = [dot(tuple(row), tuple(record['loads']['total']['force'])) for row in rotation]
    moment_body = [dot(tuple(row), tuple(record['loads']['total']['moment'])) for row in rotation]
    qa = .5*record['fluid']['rho_kg_m3']*record['condition']['U']**2*record['reference']['referenceArea_m2']
    record['canonical'].update(forceBody_N=force_body, momentAtQBody_Nm=moment_body,
        coefficients=[v/qa for v in force_body] + [v/(qa*record['reference']['referenceLength_m']) for v in moment_body])
    integration = integrate(mesh, fields, record)
    if not integration['closed'] or record['boundary']['coverage'] == 'partial':
        record['boundary']['coverage'] = 'partial'
    for name in ('pressure', 'viscous'):
        integration[name + 'RawDifference'] = {kind: [a-b for a, b in zip(integration[name][kind], record['loads'][name][kind])]
                                              for kind in ('force', 'moment')}
    coeff_refs = [a['id'] for a in sources.declarations.values() if a['role'] == 'openfoam.coefficient']
    require(len(coeff_refs) <= 1, '/loads/forceCoeffsRef', 'Ambiguous coefficient outputs', 'IdentityMismatch')
    coeff_ref = coeff_refs[0] if coeff_refs else None
    require((coeff_settings is None) == (coeff_ref is None), '/loads/forceCoeffsRef',
            'Coefficient settings/output must both be present or absent', 'MissingField')
    conversion: c.Record = {'version': 'task14-v2606-ascii-1', 'forceAuthority': 'raw_forces',
        'pressureFactorToPa': record['fluid']['rho_kg_m3'] if record['pressure']['representation'] == 'kinematic' else 1.,
        'shearSignToVehicle': -1, 'rotationBodyFromSource': rotation, 'qA_N': qa,
        'qAL_Nm': qa*record['reference']['referenceLength_m'], 'referencePoint': 'Q; no CG shift',
        'nativeVersionRun': 'NOT_RUN' if record['synthetic'] else 'NOT_VERIFIED',
        'wholeVehicleEligible': False, 'scientificState': 'unvalidated'}
    if coeff_ref is not None:
        conversion['forceCoeffs'] = coefficients_diagnostic(sources, record, read_table(sources, coeff_ref))
        record['loads']['forceCoeffsRef'] = coeff_ref
    record['qualityProfile'] = {'profileId': 'import-only', 'status': 'fixture_only' if record['synthetic'] else 'PROPOSED_UNFROZEN',
        'approvalRef': None, 'reason': 'Parser only; profile approval and independent quality evaluation required'}
    record['quality'] = {key: {'state': 'unknown', 'evidenceRefs': [],
        'reason': 'Not evaluated by parser; scientific 2%, old C failure, uncertainty, holdout and production ports remain open'}
        for key in c.QUALITY_LAYERS}
    for key in ('raw_available', 'traceable'):
        record['quality'][key] = {'state': 'pass', 'evidenceRefs': [record['run']['historyRef']],
                                 'reason': 'Captured exact source bytes verified against frozen job; parser only'}
    if record['boundary']['coverage'] == 'partial':
        record['quality']['consumer_compatible'] = {'state': 'fail', 'evidenceRefs': [record['fields']['associationRef']],
            'reason': 'Partial/display only: whole_vehicle rejected; surface coverage incomplete'}
    volume: c.Record = {'kind': 'volume_fields', 'lengthUnit': 'm', 'volumeUnit': 'm3', 'frame': record['source']['frame'],
        'rotationBodyFromSource': rotation, 'originOffsetBody_m': record['source']['originOffsetBody_m'],
        'points': [list(v) for v in mesh.points], 'faces': [list(f) for f in mesh.faces], 'owner': list(mesh.owner),
        'neighbour': list(mesh.neighbour), 'cellVolumes_m3': list(mesh.volumes),
        'patches': [{'name': p.name, 'type': p.kind, 'startFace': p.start, 'nFaces': p.count} for p in mesh.patches],
        'fields': {name: {'dimensions': list(f.dimensions), 'internal': [list(v) if isinstance(v, tuple) else v for v in f.internal],
            'boundary': {p: [list(v) if isinstance(v, tuple) else v for v in vals] for p, vals in f.boundary.items()},
            'boundaryValid': {p: [v is not None for v in vals] for p, vals in f.boundary.items()}, 'location': f.location}
            for name, f in fields.items()}, 'coverage': record['boundary']['coverage'], 'wholeVehicleEligible': False}
    # Validate computed numbers BEFORE returning; source declarations still own refs.
    c.parse_document(c.encoded(record), path.parent)
    return Imported(record, sources, volume, integration, conversion, job_bytes)


def publish(imported: Imported, output: Path) -> None:
    """Exclusive fresh package; originals preserved even after a failed write."""
    require(output.is_absolute() and output.parent.is_dir(), '/output', 'Absolute output with existing parent required', 'UnsafePath')
    c.safe_relative(output.name, '/output')
    for parent in (output.parent, *output.parent.parents):
        info = parent.lstat()
        require(not parent.is_symlink() and not getattr(info, 'st_file_attributes', 0) & 0x400,
                '/output', 'Output reparse/symlink ancestor rejected', 'UnsafePath')
    require(not os.path.lexists(output), '/output', 'Existing result will not be overwritten', 'OutputExists')
    child = output.parent / (output.name + '.artifacts')
    child.mkdir(exist_ok=False)
    record = imported.record
    artifacts = []
    for index, (name, raw) in enumerate(imported.sources.raw.items()):
        relative = child.name + f'/source-{index:04d}.dat'
        with (output.parent / relative).open('xb') as stream:
            stream.write(raw)
        original = imported.sources.declarations[name]
        artifacts.append({**original, 'path': relative, 'inlineUtf8': None})
    additions = (('import-job', 'frozen_job', imported.job_bytes),
                 ('import-volume', 'parsed_volume_fields', c.encoded(imported.volume)),
                 ('import-integration', 'independent_surface_integration', c.encoded(imported.integration)),
                 ('import-conversion', 'source_conversion_diagnostic', c.encoded(imported.conversion)))
    for name, role, raw in additions:
        require(name not in imported.sources.raw, '/artifacts/' + name, 'Reserved importer artifact ID collision', 'IdentityMismatch')
        relative = child.name + '/' + name + '.json'
        with (output.parent / relative).open('xb') as stream:
            stream.write(raw)
        artifacts.append({'id': name, 'path': relative, 'inlineUtf8': None, 'bytes': len(raw), 'sha256': c.digest(raw), 'role': role})
    record['artifacts'] = artifacts
    record['fields']['volumeRef'] = 'import-volume'
    record['run']['meshRef'] = 'import-volume'
    record['canonical']['conversionRef'] = 'import-conversion'
    raw = c.encoded(record)
    c.parse_document(raw, output.parent)
    with output.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        imported = import_job(args.job)
        publish(imported, args.output)
    except c.ContractError as exc:
        sys.stderr.buffer.write(c.encoded(exc.diagnostic()))
        return 2
    except OSError as exc:
        diagnostic = c.ContractError('ImportIO', '', str(exc)).diagnostic()
        sys.stderr.buffer.write(c.encoded(diagnostic))
        return 3
    except (OverflowError, ValueError) as exc:
        # Finite source scalars can overflow area/volume/normalisation arithmetic.
        diagnostic = c.ContractError('NonFinite', '/arithmetic', str(exc)).diagnostic()
        sys.stderr.buffer.write(c.encoded(diagnostic))
        return 2
    sys.stdout.buffer.write(c.encoded({'result': str(args.output), 'synthetic': imported.record['synthetic'],
        'coverage': imported.record['boundary']['coverage'], 'wholeVehicleEligible': False,
        'scientificState': 'unvalidated', 'nativeVersionRun': imported.conversion['nativeVersionRun']}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
