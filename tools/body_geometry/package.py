"""REQ-042: inspect the exact shared display master, never certify CFD."""
# noqa: SIZE_OK - task19 lease restricts production edits to this existing packaging entrypoint and quality.py.
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

from tools.cfd.contracts import ContractError, MAX_DOCUMENT, parse_document

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ('include/vehicle/display_geometry.hpp', 'include/vehicle/neutral_body.hpp',
           'src/geometry_export.cpp', 'tools/body_geometry/package.py')
WELD_M = 1e-9  # Topology diagnostic resolution only, not a geometry modification.


def export_studio(executable: Path, output: Path, appearance: str = 'studio-default'):
    """Package the existing native engineering master without geometry reconstruction."""
    from .quality import QualityError, QualityInput, inspect_studio, source_hashes, verify_native_identity

    executable = executable.resolve(strict=True)
    identity_bytes, identity = verify_native_identity(executable)
    output.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.run([str(executable), '--studio-export', str(output.resolve()), '--appearance', appearance],
                             capture_output=True, timeout=180)
    if process.returncode:
        raise QualityError('studio export', f'native exit {process.returncode}: {process.stderr.decode(errors="replace")}')
    (output/'native-identity.json').write_bytes(identity_bytes)
    (output/'export.stdout').write_bytes(process.stdout)
    (output/'export.stderr').write_bytes(process.stderr)
    configuration = {'schema': 'studio-export-configuration-1', 'positionUnit': 'm',
        'frame': 'body_x_forward_y_left_z_up', 'provenance': 'assumed', 'sourceHashes': source_hashes(),
        'engineeringState': 'studio-closed-hood-assembled-v1', 'hoodDegrees': 0, 'engineMode': 0,
        'crankRadians': identity['assembly']['crankRadians'], 'wheelSteer_rad': 0, 'suspensionTravel_m': 0,
        'wheelPhase_rad': 0, 'O_m': [0, 0, 0], 'S_m': None, 'G_m': None, 'Q_m': None, 'Q_source': None,
        'referenceArea_m2': None, 'referenceLength_m': None, 'rho_kg_m3': None, 'nu_m2_s': None,
        'groundMotion': None, 'wheelAngularVelocity_rad_s': None,
        'methods': {'surface': 'native studioGeometryPayloads indexed Float64/UInt32; no weld or shape changes',
                    'assembly': 'native studioAssemblyManifest; engineering kind, assembled, closed hood, phase 0',
                    'Aref': 'missing; no projected-area or manufacturer inference',
                    'Lref': 'missing; native 8m diagnostic scale is not CFD normalization',
                    'Q': 'missing; no guessed moment reference', 'fluid': 'missing',
                    'ground': 'nominal static tyre pose touches z=0; solver boundary motion missing',
                    'wheels': 'native fixed neutral centres and zero pose phase; solver rotation condition missing'},
        'surfaceNotVolumeMesh': True, 'scientificValidation': 'blocked', 'solverReady': False, 'mapEligible': False}
    write_json(output/'configuration.json', configuration)
    report = inspect_studio(QualityInput(output, executable))
    write_json(output/'quality.json', report)
    if report['status'] == 'FAIL':
        raise QualityError('quality.json', 'canonical studio package failed quality checks; inspect retained report')
    native_manifest = json.loads((output/'manifest.json').read_bytes())
    manifest = {'schema': 'studio-engineering-export-1',
        'scientificGeometryHash': native_manifest['scientificGeometryHash'], 'assemblyHash': native_manifest['assemblyHash'],
        'appearanceHash': native_manifest['appearanceHash'], 'nativePackageHash': native_manifest['packageHash'],
        'mechanismAssemblyHash': identity['assembly']['assemblyHash'], 'exportExecutableSha256': sha(executable),
        'files': {p.name: {'bytes': p.stat().st_size, 'sha256': sha(p)} for p in sorted(output.iterdir()) if p.is_file()},
        'qualityStatus': report['status'], 'solverReady': False, 'mapEligible': False, 'scientificValidation': 'blocked'}
    canonical = json.dumps(manifest, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    manifest['exportPackageHash'] = hashlib.sha256(b'studio-engineering-export-1\0'+canonical).hexdigest()
    write_json(output/'export-manifest.json', manifest)
    return manifest


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n', encoding='utf-8', newline='\n')


def read_obj(path):
    vertices, faces, group = [], [], None
    for line in Path(path).read_text(encoding='ascii').splitlines():
        tokens = line.split()
        if not tokens or tokens[0] == '#':
            continue
        if tokens[0] == 'g' and len(tokens) == 2:
            group = tokens[1]
        elif tokens[0] == 'v' and len(tokens) == 4:
            point = tuple(map(float, tokens[1:]))
            if not all(math.isfinite(x) for x in point):
                raise ValueError('nonfinite OBJ vertex')
            vertices.append(point)
        elif tokens[0] == 'f' and len(tokens) == 4 and group is not None:
            indices = tuple(int(x) - 1 for x in tokens[1:])
            if any(i < 0 or i >= len(vertices) for i in indices):
                raise ValueError('OBJ index outside declared vertices')
            faces.append((group, indices))
        else:
            raise ValueError('unsupported OBJ record')
    if not vertices or not faces:
        raise ValueError('empty surface')
    return vertices, faces


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def triangle_normal(points):
    a, b, c = points
    return cross(tuple(y-x for x, y in zip(a, b)), tuple(y-x for x, y in zip(a, c)))


def inspect(vertices, faces):
    """Report actual topology/scale without repairing the display surfaces."""
    weld = {}
    ids = []
    for point in vertices:
        key = tuple(round(x / WELD_M) for x in point)
        ids.append(weld.setdefault(key, len(weld)))
    edges, seen, adjacency, used = defaultdict(list), Counter(), defaultdict(set), set()
    degenerate = 0
    area = 0.
    for _, indices in faces:
        a, b, c = (ids[i] for i in indices)
        used.update(indices)
        points = [vertices[i] for i in indices]
        twice_area = math.hypot(*triangle_normal(points))
        area += twice_area / 2
        if len({a, b, c}) < 3 or twice_area <= 2e-18:
            degenerate += 1
        seen[tuple(sorted((a, b, c)))] += 1
        for x, y in ((a, b), (b, c), (c, a)):
            if x == y:
                continue
            edges[tuple(sorted((x, y)))].append(x < y)
            adjacency[x].add(y)
            adjacency[y].add(x)
    remaining = set(adjacency)
    components = 0
    while remaining:
        components += 1
        stack = [remaining.pop()]
        while stack:
            for v in adjacency[stack.pop()]:
                if v in remaining:
                    remaining.remove(v)
                    stack.append(v)
    lo = [min(vertices[i][k] for i in used) for k in range(3)]
    hi = [max(vertices[i][k] for i in used) for k in range(3)]
    return {'triangles': len(faces), 'weldedVertices': len({ids[i] for i in used}),
            'boundaryEdges': sum(len(x) == 1 for x in edges.values()),
            'nonmanifoldEdges': sum(len(x) > 2 for x in edges.values()),
            'sameDirectionSharedEdges': sum(len(x) == 2 and x[0] == x[1] for x in edges.values()),
            'duplicateTriangles': sum(n-1 for n in seen.values()), 'degenerateTriangles': degenerate,
            'connectedComponents': components, 'surfaceArea_m2': area,
            'bounds_m': {'min': lo, 'max': hi}, 'extent_m': [b-a for a, b in zip(lo, hi)]}


def stl(path, vertices, faces):
    with path.open('x', encoding='ascii', newline='\n') as stream:
        stream.write('solid unsealed_inspection_surface\n')
        for _, indices in faces:
            points = [vertices[i] for i in indices]
            normal = triangle_normal(points)
            length = math.hypot(*normal)
            normal = tuple(x/length for x in normal) if length else (0., 0., 0.)
            stream.write(' facet normal ' + ' '.join(format(x, '.17g') for x in normal) + '\n  outer loop\n')
            for p in points:
                stream.write('   vertex ' + ' '.join(format(x, '.17g') for x in p) + '\n')
            stream.write('  endloop\n endfacet\n')
        stream.write('endsolid unsealed_inspection_surface\n')


def preview(path, vertices, faces):
    """Self-contained inspection projections of the exported triangles."""
    colors = {'body': '#5b8198', 'roof': '#88acbd'}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="920" viewBox="0 0 1500 920">',
           '<rect width="1500" height="920" fill="#101e28"/>',
           '<g fill="#e1edf2" font-family="sans-serif"><text x="35" y="38" font-size="24">Original authored body / exact exported surface</text>',
           '<text x="35" y="67">assumed · SI metres · inspection only · open surface / CFD not_run</text></g>']
    for label, project, ox, oy in (
            ('SIDE: +X right / +Z up', lambda p: (p[0], -p[2]), 740, 345),
            ('TOP: +X right / +Y up', lambda p: (p[0], -p[1]), 740, 650),
            ('FRONT: +Y right / +Z up', lambda p: (p[1], -p[2]), 255, 900)):
        svg.append(f'<text x="35" y="{oy-190}" fill="#d5e5ee" font-family="sans-serif">{label}</text>')
        for group, indices in faces:
            points = [project(vertices[i]) for i in indices]
            coords = ' '.join(f'{ox+x*130:.3f},{oy+y*130:.3f}' for x, y in points)
            color = '#253b48' if group.startswith('wheel') else colors.get(group, '#55a8b2' if 'window' in group or group == 'backlight' else '#7697a9')
            svg.append(f'<polygon points="{coords}" fill="{color}" stroke="#c2d9e0" stroke-width="0.10"/>')
    svg.append('</svg>')
    path.write_text('\n'.join(svg), encoding='utf-8', newline='\n')


def export(executable, profile, output):
    executable = executable.resolve(strict=True)
    identity = subprocess.run([str(executable), '--identity'], capture_output=True, timeout=10, check=True)
    native = json.loads(identity.stdout)
    fingerprint = hashlib.sha256(''.join(sha(ROOT/name) for name in SOURCES[:3]).encode('ascii')).hexdigest()
    if native['sourceFingerprint'] != fingerprint:
        raise ValueError('export executable stale: rebuild against current master/source bytes')
    output.mkdir(parents=True, exist_ok=False)
    (output/'native-identity.json').write_bytes(identity.stdout)
    process = subprocess.run([str(executable), profile, str((output/'display.obj').resolve())], capture_output=True, timeout=60)
    (output/'export.stdout').write_bytes(process.stdout)
    (output/'export.stderr').write_bytes(process.stderr)
    if process.returncode:
        raise ValueError(f'native export failed: {process.returncode}')
    vertices, faces = read_obj(output/'display.obj')
    # Same actual sampled surface, explicitly NOT repaired or certified.
    shutil.copyfile(output/'display.obj', output/'surface.obj')
    stl(output/'surface-candidate.stl', vertices, faces)
    components = sorted({group for group, _ in faces})
    configuration = {'schema': 'authored-body-configuration-1', 'profile': profile,
        'identity': 'original-assumed-display-' + profile, 'provenance': 'assumed',
        'frame': 'body_x_forward_y_left_z_up', 'positionUnit': 'm',
        'O_m': [0, 0, 0], 'S_m': None, 'G_m': None, 'Q_m': None,
        'referenceArea_m2': None, 'referenceLength_m': None, 'rho_kg_m3': None, 'nu_m2_s': None,
        'groundMotion': None, 'wheelAngularVelocity_rad_s': None,
        'sourceHashes': {name: sha(ROOT/name) for name in SOURCES},
        'components': components, 'excluded': ['wheel_hubs', 'trim', 'mirrors', 'internal_structure'],
        'unresolved': ['underbody', 'wheelhouse_liners', 'cooling_passages', 'patch_seams'],
        'wheelCenters_m': native['wheelCenters_m'],
        'wheelOrder': ['FL', 'FR', 'RL', 'RR'], 'wheelState': 'neutral_unsteered_static_display',
        'scientificState': 'unvalidated'}
    write_json(output/'configuration.json', configuration)
    report = {'schema': 'authored-body-inspection-1', 'weldResolution_m': WELD_M,
        'wholeSurface': inspect(vertices, faces),
        'components': {g: inspect(vertices, [f for f in faces if f[0] == g]) for g in components},
        'neutralArchRadialClearance_m': native['archRadius_m'] - native['tireRadius_m'],
        'clearanceScope': '2D authored radii only; not 3D/suspension/steering clearance',
        'selfIntersection': 'not_run', 'solidBoolean': 'not_run',
        'volumeMesh': 'not_run', 'CFD': 'not_run', 'experimentValidation': 'not_run',
        'solverReady': False, 'mapEligible': False, 'scientificState': 'unvalidated',
        'blockers': ['unsealed display patches', 'missing engineering underbody/wheelhouse/cooling boundary',
                     'missing Q/reference normalization/fluid/ground/wheel solver conditions',
                     'self-intersection and solid checks not run', 'independent review not run']}
    write_json(output/'quality.json', report)
    preview(output/'inspection.svg', vertices, faces)
    manifest = {'schema': 'authored-body-package-1', 'geometryId': sha(output/'surface.obj'),
        'configId': sha(output/'configuration.json'), 'displayId': sha(output/'display.obj'),
        'exportExecutableSha256': sha(executable), 'exportExitCode': process.returncode,
        'files': {p.name: sha(p) for p in sorted(output.iterdir()) if p.is_file()},
        'mapEligible': False, 'scientificState': 'unvalidated'}
    write_json(output/'manifest.json', manifest)
    return manifest


def check_binding(package, document):
    manifest = json.loads((package/'manifest.json').read_text(encoding='utf-8'))
    # Fixed paths; manifest entries cannot redirect reads outside the package.
    for name in ('surface.obj', 'display.obj', 'configuration.json', 'quality.json'):
        if sha(package/name) != manifest['files'][name]:
            raise ValueError('package artifact hash mismatch: ' + name)
    for key, name in (('geometryId', 'surface.obj'), ('displayId', 'display.obj'), ('configId', 'configuration.json')):
        if manifest[key] != sha(package/name):
            raise ValueError('package identity hash mismatch: ' + key)
    config = json.loads((package/'configuration.json').read_text(encoding='utf-8'))
    names = SOURCES
    if config.get('schema') in ('authored-body-configuration-2','authored-body-configuration-3'):
        names += ('tools/body_geometry/engineering.py', 'tools/body_geometry/intersections.py', 'tools/body_geometry/engineering_package.py')
    if config.get('schema') == 'authored-body-configuration-3':
        names += ('tools/body_geometry/panel_repair.py','tools/body_geometry/repair_package.py')
    if config['sourceHashes'] != {name: sha(ROOT/name) for name in names}:
        raise ValueError('package stale: current source differs')
    # Reject legacy maps / PIV without borrowing their Cd or mean fields.
    with document.open('rb') as stream:
        raw = stream.read(MAX_DOCUMENT + 1)
    if len(raw) > MAX_DOCUMENT:
        raise ValueError('aero document exceeds existing CFD contract size limit')
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError('aero document must be a JSON object')
    if data.get('schema') not in ('cfd-sixwrench-evidence-1', 'aeromap-component-cell-2'):
        raise ValueError('unsupported/unbound aero schema; no geometry binding')
    for key in ('geometryId', 'configId'):
        if data.get(key) != manifest[key]:
            raise ValueError('aero identity mismatch: ' + key)
    parse_document(raw, document.parent)
    return {'identity': 'match', 'mapEligible': False, 'solverReady': False,
            'reason': 'identity precheck only; candidate surface not solver-ready; existing CFD gates still required'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('export')
    build.add_argument('--executable', type=Path, required=True)
    build.add_argument('--profile', choices=('coupe', 'fastback', 'track'), required=True)
    build.add_argument('--output', type=Path, required=True)
    check = sub.add_parser('check-binding')
    check.add_argument('--package', type=Path, required=True)
    check.add_argument('--data', type=Path, required=True)
    studio = sub.add_parser('export-studio', help='export native canonical engineering surface; science remains blocked')
    studio.add_argument('--executable', type=Path, required=True)
    studio.add_argument('--output', type=Path, required=True)
    studio.add_argument('--appearance', default='studio-default')
    quality = sub.add_parser('quality', help='audit actual bytes; exit 2 when admission is FAIL or UNKNOWN')
    quality.add_argument('--executable', type=Path, required=True)
    quality.add_argument('--package', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        match args.command:
            case 'export':
                result = export(args.executable, args.profile, args.output)
            case 'export-studio':
                result = export_studio(args.executable, args.output, args.appearance)
            case 'quality':
                from .quality import QualityInput, inspect_studio
                result = inspect_studio(QualityInput(args.package, args.executable))
            case 'check-binding':
                result = check_binding(args.package, args.data)
            case unreachable:
                from typing import assert_never
                assert_never(unreachable)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 2 if args.command == 'quality' and not result['solverReady'] else 0
    except (OSError, ValueError, KeyError, ContractError, subprocess.SubprocessError) as error:
        print('body-geometry: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
