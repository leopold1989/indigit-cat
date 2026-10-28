"""Freeze a single diagnostic mesh case after actual surface preflight."""
import json
from pathlib import Path
import shutil

from .package import ROOT, read_obj, sha, stl, write_json

BASE=ROOT/'car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-1'


def foam(name, body):
    return 'FoamFile\n{ version 2.0; format ascii; class dictionary; object '+name+'; }\n'+body+'\n'


def main():
    geometry=BASE/'geometry-seam-v2'
    manifest=json.loads((geometry/'manifest.json').read_text())
    for name,expected in manifest['files'].items():
        if sha(geometry/name)!=expected:
            raise ValueError('geometry manifest mismatch '+name)
    log=(BASE/'preflight-seam-v2/surfaceCheck.log').read_text()
    required=('Surface has no illegal triangles.','Surface is closed. All edges connected to two faces.','Surface is not self-intersecting','Number of unconnected parts : 5')
    if (BASE/'preflight-seam-v2/exit.txt').read_text().strip()!='0' or any(t not in log for t in required):
        raise ValueError('actual surface preflight not satisfied')
    oldstatic=json.loads((ROOT/'experiments/body-refinement-req045/fastback-static.json').read_text())
    config=json.loads((geometry/'configuration.json').read_text())
    if oldstatic['geometryId']!=config['baseGeometryId'] or oldstatic['componentCollisionOrUnknown']:
        raise ValueError('static source identity or clearance not satisfied')
    quality=json.loads((geometry/'geometry-quality.json').read_text())
    if not quality['bodyAndUpperTrianglesUnchanged']:
        raise ValueError('unexpected source change')
    # All added geometry is z<=cut. Body is z>=.25, so it cannot introduce body contact.
    # Retained portions are subsets of the old triangles; old minimum witnesses are above cut.
    vertices,faces=read_obj(geometry/'surface.obj')
    groups={n:[] for n in ('body','wheel_FL','wheel_FR','wheel_RL','wheel_RR')}
    for name,ids in faces:
        groups[name if name in groups else 'body'].append((name,ids))
    boxes={n:[[min(vertices[i][k] for _,ids in rows for i in ids) for k in range(3)],
              [max(vertices[i][k] for _,ids in rows for i in ids) for k in range(3)]] for n,rows in groups.items()}
    if boxes['body'][0][2] != .25:
        raise ValueError('unexpected body minimum')
    proof={'sourceStaticGeometryId':oldstatic['geometryId'],'sourceStaticSha256':sha(ROOT/'experiments/body-refinement-req045/fastback-static.json'),
           'bodyNewSkirtZGapLowerBound_m':.25-config['contactTreatment']['cutZ_m'],
           'bodyAndUpperTrianglesUnchanged':True,'wheelBounds_m':boxes,
           'method':'retained surfaces are subsets; added skirts below .0125 and body above .25; all wheel component AABBs mutually separated; unchanged closest witnesses above cut',
           'sourceOriginalMinimumGaps_m':[p['minimumBoundaryDistance_m'] for p in oldstatic['pairs'] if p['componentA']=='body'],
           'limitations':['finite precision; same conditional solid assumptions as BODY-GEOMETRY-006','no motion/contact physics']}
    for a,ba in boxes.items():
        for b,bb in boxes.items():
            if a<b and a!='body' and b!='body' and not any(ba[1][k]<bb[0][k] or bb[1][k]<ba[0][k] for k in range(3)):
                raise ValueError('new wheel bounds overlap')
    case=BASE/'frozen-case'
    case.mkdir(exist_ok=False)
    (case/'system').mkdir()
    (case/'constant/triSurface').mkdir(parents=True)
    for name,rows in groups.items():
        stl(case/'constant/triSurface'/f'{name}.stl',vertices,rows)
    (case/'system/controlDict').write_text(foam('controlDict','application snappyHexMesh;\nstartFrom startTime; startTime 0; stopAt endTime; endTime 1; deltaT 1;\nwriteControl timeStep; writeInterval 1; purgeWrite 0; writeFormat ascii;\nwritePrecision 12; writeCompression off; timeFormat general; timePrecision 8; runTimeModifiable false;'),encoding='ascii',newline='\n')
    (case/'system/fvSchemes').write_text(foam('fvSchemes','ddtSchemes { default steadyState; }\ngradSchemes { default Gauss linear; }\ndivSchemes { default none; }\nlaplacianSchemes { default Gauss linear corrected; }\ninterpolationSchemes { default linear; }\nsnGradSchemes { default corrected; }'),encoding='ascii',newline='\n')
    (case/'system/fvSolution').write_text(foam('fvSolution','solvers {}'),encoding='ascii',newline='\n')
    (case/'system/blockMeshDict').write_text(foam('blockMeshDict','''scale 1;
vertices ((-12 -4 0) (8 -4 0) (8 4 0) (-12 4 0) (-12 -4 4.8) (8 -4 4.8) (8 4 4.8) (-12 4 4.8));
blocks (hex (0 1 2 3 4 5 6 7) (50 20 12) simpleGrading (1 1 1));
edges ();
boundary
(
 ground { type wall; faces ((0 3 2 1)); }
 upstream { type patch; faces ((1 2 6 5)); }
 downstream { type patch; faces ((0 4 7 3)); }
 sideRight { type patch; faces ((0 1 5 4)); }
 sideLeft { type patch; faces ((3 7 6 2)); }
 ceiling { type patch; faces ((4 5 6 7)); }
);
mergePatchPairs ();'''),encoding='ascii',newline='\n')
    geo='\n'.join(f'{n}.stl {{ type triSurfaceMesh; name {n}; }}' for n in groups)
    surfaces='\n'.join(f'{n} {{ level ({3 if n=="body" else 4} {3 if n=="body" else 4}); patchInfo {{ type wall; }} }}' for n in groups)
    snappy='''castellatedMesh true; snap true; addLayers false;
geometry
{
'''+geo+'''
 refinementBox { type searchableBox; min (-3 -1.5 0); max (3 1.5 2); }
}
castellatedMeshControls
{
 maxLocalCells 62500; maxGlobalCells 62500; minRefinementCells 0;
 maxLoadUnbalance 0.1; nCellsBetweenLevels 3;
 features ();
 refinementSurfaces {
'''+surfaces+'''
 }
 resolveFeatureAngle 30;
 refinementRegions { refinementBox { mode inside; levels ((1e15 2)); } }
 locationInMesh (6 2 2);
 allowFreeStandingZoneFaces false;
}
snapControls
{
 nSmoothPatch 3; tolerance 2.0; nSolveIter 100; nRelaxIter 5;
 nFeatureSnapIter 10; explicitFeatureSnap false; multiRegionFeatureSnap false; implicitFeatureSnap true;
}
addLayersControls {}
meshQualityControls
{
 #include "meshQualityDict"
}
debug 0;
mergeTolerance 1e-6;
'''
    (case/'system/snappyHexMeshDict').write_text(foam('snappyHexMeshDict',snappy),encoding='ascii',newline='\n')
    shutil.copyfile(BASE/'preflight-seam-v2/installed-meshQualityDict.cfg',case/'system/meshQualityDict')
    write_json(BASE/'static-preflight.json',proof)
    write_json(BASE/'frozen-run.json',{'identity':'fastback-fixed-ground-mesh-1-seam-retriangulated',
        'geometryId':manifest['geometryId'],'configId':manifest['configId'],
        'execution':'prepared','flowExecution':'not_run','boundaryIntent':'fixed ground, fixed wheels, stationary no-slip walls; no U/p fields',
        'budget':config['budget'],'mesh':config['mesh'],'qualityRule':'installed software checks only; not approved scientific profile',
        'sourceFiles':{n:sha(ROOT/n) for n in ('tools/body_geometry/fixed_ground.py','tools/body_geometry/prepare_fixed_ground_mesh.py','tools/body_geometry/run_fixed_ground_mesh.py')},
        'files':{str(p.relative_to(BASE)).replace('\\','/'):sha(p) for p in case.rglob('*') if p.is_file()},
        'solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'})
    print('Prepared exactly one frozen diagnostic case; no native tool executed.')


if __name__=='__main__':
    main()
