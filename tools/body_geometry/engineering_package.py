"""Export DES-044 sealed candidates without changing the display baseline."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from . import package as p
from .engineering import classify, construct
from .intersections import check

SOURCES = p.SOURCES + ('tools/body_geometry/engineering.py', 'tools/body_geometry/intersections.py', 'tools/body_geometry/engineering_package.py')


def stl_readback(path):
    vertices, faces, current = [], [], []
    for line in path.read_text(encoding='ascii').splitlines():
        tokens = line.split()
        if tokens[:1] == ['vertex']:
            current.append(tuple(map(float, tokens[1:])))
            if len(current) == 3:
                start = len(vertices)
                vertices.extend(current)
                faces.append(('stl', (start, start+1, start+2)))
                current = []
    if current or not faces:
        raise ValueError('incomplete STL')
    return vertices, faces


def run(executable, baseline, profile, output):
    start = time.perf_counter()
    executable = executable.resolve(strict=True)
    baseline_manifest = json.loads((baseline/'manifest.json').read_text(encoding='utf-8'))
    baseline_config = json.loads((baseline/'configuration.json').read_text(encoding='utf-8'))
    if baseline_config['profile'] != profile:
        raise ValueError('baseline/profile mismatch')
    for name in ('display.obj', 'surface.obj', 'configuration.json', 'quality.json'):
        if p.sha(baseline/name) != baseline_manifest['files'][name]:
            raise ValueError('frozen baseline artifact mismatch: '+name)
    native = subprocess.run([str(executable), '--identity'], capture_output=True, check=True, timeout=10)
    receipt = json.loads(native.stdout)
    fingerprint = hashlib.sha256(''.join(p.sha(p.ROOT/name) for name in p.SOURCES[:3]).encode('ascii')).hexdigest()
    if receipt['sourceFingerprint'] != fingerprint:
        raise ValueError('native executable stale')
    output.mkdir(parents=True, exist_ok=False)
    (output/'native-identity.json').write_bytes(native.stdout)
    shutil.copyfile(baseline/'display.obj', output/'display.obj')
    shutil.copyfile(baseline/'configuration.json', output/'baseline-configuration.json')
    shutil.copyfile(baseline/'quality.json', output/'baseline-quality.json')
    p.write_json(output/'baseline-manifest.json', baseline_manifest)
    process = subprocess.run([str(executable), profile, str((output/'engineering-input.obj').resolve()), '--engineering-input'], capture_output=True, timeout=60)
    (output/'export.stdout').write_bytes(process.stdout)
    (output/'export.stderr').write_bytes(process.stderr)
    if process.returncode:
        raise ValueError('native engineering export failed: '+str(process.returncode))
    mesh, report = construct(output/'engineering-input.obj')
    print(profile+': closed candidate constructed', flush=True)
    report['intersection'] = check(mesh)
    mesh.save(output/'surface.obj')
    p.stl(output/'surface-candidate.stl', mesh.vertices, mesh.faces)
    obj_v, obj_f = p.read_obj(output/'surface.obj')
    stl_v, stl_f = stl_readback(output/'surface-candidate.stl')
    equal = len(obj_f) == len(stl_f) and all(tuple(obj_v[i] for i in a) == tuple(stl_v[i] for i in b) for (_, a), (_, b) in zip(obj_f, stl_f))
    if not equal:
        raise ValueError('OBJ/STL triangle readback mismatch')
    report['readback'] = {'OBJ_STL_exact_triangle_coordinates': equal, 'STL_topology': p.inspect(stl_v, stl_f)}
    report['baselineClassification'] = classify(baseline/'surface.obj')
    max_displacement = next(float(line.split()[-1]) for line in (output/'engineering-input.obj').read_text(encoding='ascii').splitlines() if line.startswith('# maxDerivedDisplacement_m'))
    report.update(schema='authored-body-engineering-inspection-1', maximumDerivedGlassDisplacement_m=max_displacement,
                  surfaceTopologyClosed=True, solverReady=False, mapEligible=False, CFD='not_run',
                  selfIntersection='not_checked_complete', componentCollision='not_checked_complete', scientificState='unvalidated',
                  independentReview='not_run', generationWallTime_s=time.perf_counter()-start,
                  blockers=['shared-vertex triangle interior overlaps and containment are not certified', 'no exact solid predicates or motion checks',
                            'static tyre/ground contact needs explicit fluid mesh strategy', 'Q/Aref/Lref/fluid/solver conditions missing', 'CFD and cross-family independent gates not run'])
    p.write_json(output/'quality.json', report)
    configuration = dict(baseline_config)
    configuration.update(schema='authored-body-configuration-2', identity='original-assumed-'+profile+'-sealed-candidate-1',
        geometryContract='sealed-candidate-1', sourceHashes={name:p.sha(p.ROOT/name) for name in SOURCES},
        displayAssetRetainedFrom={'geometryId':baseline_manifest['geometryId'], 'configId':baseline_manifest['configId'], 'displayId':baseline_manifest['displayId']},
        components=sorted({name for name,_ in mesh.faces}), physicalComponentCount=5,
        fixedDesignConstraints={'innerWheelhouseY_m':[-.64,.64], 'undertrayZ_m':.25, 'sideWindowLowerZCorrection_m':.0125,
                                'capBulgeFromExistingContour_m':.035, 'provenance':'assumed', 'basis':'DES-044 original design constraints, not measured parameters'},
        cooling='sealed_no_internal_flow', wheelState='static_unsteered_original_tyre_surface',
        tyreGround='contact_z0; no artificial gap; not a rolling-ground CFD condition',
        unresolved=['exact solid/self-intersection/containment predicates', 'dynamic clearances', 'ground-contact fluid meshing', 'CFD conditions and reference quantities'])
    p.write_json(output/'configuration.json', configuration)
    p.preview(output/'inspection.svg', mesh.vertices, mesh.faces)
    svg = (output/'inspection.svg').read_text(encoding='utf-8').replace('Original authored body / exact exported surface', 'Derived sealed candidate / same authored master').replace('open surface / CFD not_run', 'closed topology / intersection checks limited / CFD not_run')
    (output/'inspection.svg').write_text(svg,encoding='utf-8',newline='\n')
    manifest={'schema':'authored-body-package-2','geometryId':p.sha(output/'surface.obj'),'configId':p.sha(output/'configuration.json'),
              'displayId':p.sha(output/'display.obj'),'exportExecutableSha256':p.sha(executable), 'baselineDisplayPreserved':p.sha(output/'display.obj')==baseline_manifest['displayId'],
              'files':{file.name:p.sha(file) for file in sorted(output.iterdir()) if file.is_file()}, 'mapEligible':False,'scientificState':'unvalidated'}
    p.write_json(output/'manifest.json',manifest)
    print(profile+': '+json.dumps({'triangles':report['topology']['triangles'],'openEdges':report['topology']['boundaryEdges'], 'possibleIntersections':report['intersection']['possibleIntersections'], 'geometryId':manifest['geometryId']}),flush=True)
    return manifest


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--profile',choices=('coupe','fastback','track'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        run(args.executable,args.baseline,args.profile,args.output)
        return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        print('engineering-body: '+str(error),file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
