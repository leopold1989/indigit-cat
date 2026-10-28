"""REQ-047: freeze mesh-2 only; preserve source solids and all prior diagnostics."""
import difflib
import hashlib
import json
from pathlib import Path
import shutil

from .package import ROOT, sha, stl, write_json
from .fixed_ground import signed_area_xy

OLD=ROOT/'car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-1'
NEW=ROOT/'car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-2'


def main():
    original=json.loads((OLD/'frozen-run.json').read_text())
    for name,expected in original['files'].items():
        if sha(OLD/name)!=expected:
            raise ValueError('old frozen file changed '+name)
    case=NEW/'frozen-case'
    shutil.copytree(OLD/'frozen-case',case)
    path=case/'system/snappyHexMeshDict'
    old=path.read_text()
    text=old.replace('62500','900000').replace('body { level (3 3);','body { level (4 4);')
    for wheel in ('FL','FR','RL','RR'):
        text=text.replace(f'wheel_{wheel} {{ level (4 4);',f'wheel_{wheel} {{ level (5 5);')
    features=['{ file "body.eMesh"; level 4; }']
    for wheel in ('FL','FR','RL','RR'):
        features.extend((f'{{ file "wheel_{wheel}.eMesh"; level 5; }}',f'{{ file "contact_{wheel}.eMesh"; level 5; }}'))
    text=text.replace('features ();','features (\n'+'\n'.join(features)+'\n);')
    text=text.replace('refinementRegions { refinementBox { mode inside; levels ((1e15 2)); } }',
                      'refinementRegions { refinementBox { mode inside; levels ((1e15 2)); }\n'+
                      '\n'.join(f'wheel_{w} {{ mode distance; levels ((0.075 5) (0.15 4)); }}' for w in ('FL','FR','RL','RR'))+'\n}')
    text=text.replace('nSmoothPatch 3; tolerance 2.0;','nSmoothPatch 3; nSmoothInternal 5; tolerance 1.0;')
    text=text.replace('explicitFeatureSnap false; multiRegionFeatureSnap false; implicitFeatureSnap true;',
                      'explicitFeatureSnap true; multiRegionFeatureSnap false; implicitFeatureSnap false;\n strictRegionSnap true; detectNearSurfacesSnap true; nFaceSplitInterval 5;')
    path.write_text(text,encoding='ascii',newline='\n')
    (NEW/'planning/snappyHexMeshDict.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),text.splitlines(True),fromfile='mesh-1',tofile='mesh-2')),encoding='utf-8')
    contacts=json.loads((OLD/'geometry-seam-v2/geometry-quality.json').read_text())['contacts']
    footprints=[]
    for contact in contacts:
        ring=[(x,y,0.) for x,y in contact['footprintContourXY_m']]
        area=signed_area_xy(ring)
        if abs(area-contact['groundFootprintArea_m2'])>1e-12 or area<=0:
            raise ValueError('footprint area or orientation mismatch')
        center=(sum(p[0] for p in ring)/len(ring),sum(p[1] for p in ring)/len(ring),0.)
        points=ring+[center]
        faces=[('contact', (len(ring),i,(i+1)%len(ring))) for i in range(len(ring))]
        wheel=contact['component'].split('_')[1]
        stl(case/f'constant/triSurface/contact_{wheel}.stl',points,faces)
        footprints.append({'wheel':wheel,'area_m2':area,'vertices':len(ring),'sourceContourUnchanged':True,
                           'purpose':'feature extraction only, not a fluid/solid surface'})
    names=['body','wheel_FL','wheel_FR','wheel_RL','wheel_RR','contact_FL','contact_FR','contact_RL','contact_RR']
    feature='FoamFile\n{ version 2.0; format ascii; class dictionary; object surfaceFeatureExtractDict; }\n'
    for name in names:
        feature+=f'{name}.stl\n{{\n extractionMethod extractFromSurface; includedAngle 150; geometricTestOnly yes;\n intersectionMethod none; subsetFeatures {{ nonManifoldEdges yes; openEdges yes; }}\n writeObj yes;\n}}\n'
    (case/'system/surfaceFeatureExtractDict').write_text(feature,encoding='ascii',newline='\n')
    unchanged={n:sha(case/f'constant/triSurface/{n}.stl')==sha(OLD/f'frozen-case/constant/triSurface/{n}.stl') for n in names[:5]}
    if not all(unchanged.values()) or sha(case/'system/meshQualityDict')!=sha(OLD/'frozen-case/system/meshQualityDict'):
        raise ValueError('physical surface or quality gate changed')
    for name in ('configuration.json','manifest.json','geometry-quality.json'):
        shutil.copyfile(OLD/'geometry-seam-v2'/name,NEW/('source-'+name))
    for name in ('surfaceCheck.log','exit.txt'):
        shutil.copyfile(OLD/'preflight-seam-v2'/name,NEW/('source-'+name))
    for name in ('experiments/body-refinement-req047-support.txt','experiments/body-refinement-req047-support-detail.txt'):
        shutil.copyfile(ROOT/name,NEW/'planning'/Path(name).name)
    config={'schema':'fixed-ground-mesh-diagnostic-2','identity':'fastback-fixed-ground-mesh-2',
            'geometryId':original['geometryId'],'sourceGeometryConfigId':original['configId'],
            'baseRunSha256':sha(OLD/'frozen-run.json'),'provenance':'assumed','frame':'body_x_forward_y_left_z_up','unit':'m',
            'staticGround':True,'staticWheels':True,'contactTreatmentUnchanged':True,'physicalSurfacesUnchanged':unchanged,
            'qualityDictUnchanged':True,'footprints':footprints,'mesh2EditsDiff':'planning/snappyHexMeshDict.diff',
            'resolutionTargets':{'wheelDistanceShell_m':[[.075,5],[.15,4]],'finestTarget_m':.0125,'minimumGap_m':.05496368288635758,'minimumFluidCellsAcrossWitnessGaps':4,'nominalCellsAcrossMinimumGap':.05496368288635758/.0125,'bodyWheelSharedEdges':0},
            'budget':{'singleAttempt':True,'wall_s':600,'CPU_s':600,'virtualMemory_bytes':6*1024**3,'log_bytes':64*1024**2,'file_bytes':1024**3,'processes':1},
            'mesh':{'maxGlobalCells':900000,'observedCellStop':1500000},
            'estimate':{'cells':[600000,1000000],'RSS_GiB':[1,2],'basis':'local 75mm wheel shells at12.5mm plus25mm body and transitions; scale from mesh1, uncertain'},
            'Q_m':None,'referenceArea_m2':None,'referenceLength_m':None,'rho_kg_m3':None,'nu_m2_s':None,
            'solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'}
    write_json(NEW/'configuration.json',config)
    run={k:v for k,v in config.items() if k in ('identity','geometryId','budget','mesh','solverReady','mapEligible','scientificState','independentReview')}
    run.update(configId=sha(NEW/'configuration.json'),execution='prepared',flowExecution='not_run',
               sourceFiles={n:sha(ROOT/n) for n in ('tools/body_geometry/mesh2_prepare.py','tools/body_geometry/mesh2_run.py')},
               files={str(p.relative_to(NEW)).replace('\\','/'):sha(p) for p in case.rglob('*') if p.is_file()})
    write_json(NEW/'frozen-run.json',run)
    print(json.dumps({'geometryId':run['geometryId'],'configId':run['configId'],'frozenRunSha256':sha(NEW/'frozen-run.json'),'physicalSurfacesUnchanged':unchanged}))


if __name__=='__main__':
    main()
