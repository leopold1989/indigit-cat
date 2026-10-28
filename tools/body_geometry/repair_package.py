"""sealed-candidate-2: repair cabin triangulation from frozen candidate-1 input."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import shutil
import sys
import time

from . import package as p
from .engineering_package import stl_readback,SOURCES as BASE_SOURCES
from .intersections import check
from .panel_repair import construct_local

SOURCES=BASE_SOURCES+('tools/body_geometry/panel_repair.py','tools/body_geometry/repair_package.py')


def foam_quality(points):
    area=.5*math.hypot(*p.triangle_normal(points))
    product=math.prod(math.dist(a,b)**2 for a,b in zip(points,points[1:]+points[:1]))
    return 64*area**3/(3*math.sqrt(3)*product)


def run(baseline,output):
    start=time.perf_counter()
    manifest=json.loads((baseline/'manifest.json').read_text(encoding='utf-8'))
    config=json.loads((baseline/'configuration.json').read_text(encoding='utf-8'))
    old_quality=json.loads((baseline/'quality.json').read_text(encoding='utf-8'))
    if manifest['schema']!='authored-body-package-2' or config.get('geometryContract')!='sealed-candidate-1':
        raise ValueError('frozen sealed-candidate-1 required')
    profile=config['profile']
    for name in ('engineering-input.obj','display.obj','configuration.json','quality.json','surface.obj'):
        if p.sha(baseline/name)!=manifest['files'][name]:
            raise ValueError('baseline artifact mismatch: '+name)
    output.mkdir(parents=True,exist_ok=False)
    for name in ('engineering-input.obj','display.obj'):
        shutil.copyfile(baseline/name,output/name)
    p.write_json(output/'candidate1-manifest.json',manifest)
    p.write_json(output/'candidate1-quality.json',old_quality)
    mesh,report=construct_local(output/'engineering-input.obj')
    print(profile+': local constrained triangulation complete',flush=True)
    mesh.save(output/'surface.obj')
    text=(output/'surface.obj').read_text(encoding='ascii').replace('# sealed-candidate-1;','# sealed-candidate-2;',1)
    (output/'surface.obj').write_text(text,encoding='ascii',newline='\n')
    p.stl(output/'surface-candidate.stl',mesh.vertices,mesh.faces)
    raw=(output/'surface-candidate.stl').read_bytes().replace(b'unsealed_inspection_surface',b'sealed_candidate_2')
    (output/'surface-candidate.stl').write_bytes(raw)
    ov,of=p.read_obj(output/'surface.obj');sv,sf=stl_readback(output/'surface-candidate.stl')
    equal=len(of)==len(sf) and all(tuple(ov[i] for i in a)==tuple(sv[i] for i in b) for (_,a),(_,b) in zip(of,sf))
    if not equal:raise ValueError('OBJ/STL readback mismatch')
    before=old_quality['topology']['bounds_m'];after=report['topology']['bounds_m']
    if before!=after:raise ValueError('authored model bounds changed')
    qualities=[(foam_quality([mesh.vertices[i] for i in ids]),index,name) for index,(name,ids) in enumerate(mesh.faces)]
    report.update(schema='authored-body-engineering-inspection-2',baselineCandidate1={'geometryId':manifest['geometryId'],'configId':manifest['configId']},
        readback={'OBJ_STL_exact_triangle_coordinates':equal,'STL_topology':p.inspect(sv,sf)},
        retainedDisplayByteIdentical=p.sha(output/'display.obj')==manifest['displayId'],authoredBoundsUnchanged=True,
        minimumCircumradiusQualityEquivalent=min(qualities),qualityDefinition='area/(circumRadius^2*3*sqrt(3)/4); installed OpenFOAM triangleI.H; actual tool result required',
        bodyVolumeChange_m3=report['orientation']['physicalComponents'][0]['signedVolume_m3']-old_quality['orientation']['physicalComponents'][0]['signedVolume_m3'],
        mutationScope='cabin connector triangulation only; original source contour/physical dimensions/display retained; nonplanar panel interpolation changes explicitly versioned',
        sourceEngineeringInputSha256=p.sha(output/'engineering-input.obj'),generationWallTime_s=time.perf_counter()-start,
        openFoamSurfaceCheck='not_run_in_generator; separate actual report required',solverReady=False,mapEligible=False,CFD='not_run',independentReview='not_run',scientificState='unvalidated')
    report['intersection']=check(mesh)
    p.write_json(output/'quality.json',report)
    config.update(schema='authored-body-configuration-3',identity='original-assumed-'+profile+'-sealed-candidate-2',geometryContract='sealed-candidate-2',
        sourceHashes={name:p.sha(p.ROOT/name) for name in SOURCES},baseCandidate1={'geometryId':manifest['geometryId'],'configId':manifest['configId'],'engineeringInputSha256':p.sha(output/'engineering-input.obj')},
        repair={'scope':'cabin panels only','method':'window-hole constrained ear clipping then bounded XZ empty-circle edge flips','maximumPasses':100,'weldDistance_m':1e-9,'physicalDimensionsChanged':False,'outlineChanged':False},
        unresolved=['exact solid containment','motion/contact','remaining original-component anisotropy','fluid volume meshing and reference conditions'])
    p.write_json(output/'configuration.json',config)
    p.preview(output/'inspection.svg',mesh.vertices,mesh.faces)
    text=(output/'inspection.svg').read_text(encoding='utf-8').replace('Original authored body / exact exported surface','sealed-candidate-2 / local connector triangulation').replace('open surface / CFD not_run','closed candidate / full checks separately recorded / CFD not_run')
    (output/'inspection.svg').write_text(text,encoding='utf-8',newline='\n')
    result={'schema':'authored-body-package-3','geometryId':p.sha(output/'surface.obj'),'configId':p.sha(output/'configuration.json'),'displayId':p.sha(output/'display.obj'),
            'baselineDisplayPreserved':p.sha(output/'display.obj')==manifest['displayId'],'candidateVersion':'sealed-candidate-2','files':{f.name:p.sha(f) for f in sorted(output.iterdir()) if f.is_file()},'mapEligible':False,'scientificState':'unvalidated'}
    p.write_json(output/'manifest.json',result)
    print(profile+': '+json.dumps({'triangles':report['topology']['triangles'],'minimumQualityEquivalent':report['minimumCircumradiusQualityEquivalent'],'partialIntersectionCount':report['intersection']['possibleIntersections'],'geometryId':result['geometryId']}),flush=True)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    try:run(args.baseline,args.output);return 0
    except (OSError,ValueError,KeyError) as error:print('body-panel-repair: '+str(error),file=sys.stderr);return 2


if __name__=='__main__':raise SystemExit(main())
