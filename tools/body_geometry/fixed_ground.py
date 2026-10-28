"""DES-047 local static contact skirt; never modify the frozen source geometry."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

from .engineering import Mesh, cross, dot, lerp, sub
from .engineering_package import stl_readback
from .package import ROOT, inspect, read_obj, sha, stl, write_json

CUT_Z = 0.0125
BOTTOM_Z = -0.025


def clip(triangle, height):
    polygon = []
    for a, b in zip(triangle, triangle[1:]+triangle[:1]):
        if a[2] >= height:
            polygon.append(a)
        if (a[2] < height) != (b[2] < height):
            value = lerp(a, b, (height-a[2])/(b[2]-a[2]))
            polygon.append((value[0], value[1], height))
    return polygon


def signed_area_xy(points):
    return math.fsum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points, points[1:]+points[:1]))/2


def polygon_triangles(points):
    if len(points) == 4:
        choices = [((0,1,2),(0,2,3)), ((0,1,3),(1,2,3))]
        def minimum_quality(choice):
            def quality(ids):
                a,b,c = [points[i] for i in ids]
                area2 = math.hypot(*cross(sub(b,a),sub(c,a)))
                return 2*math.sqrt(3)*area2/(math.dist(a,b)**2+math.dist(b,c)**2+math.dist(c,a)**2)
            return min(quality(ids) for ids in choice)
        return max(choices, key=minimum_quality)
    return [(0,i,i+1) for i in range(1,len(points)-1)]


def build(vertices, faces):
    mesh, changed, unchanged_upper = Mesh(), Counter(), Counter()
    for name, ids in faces:
        triangle = [vertices[i] for i in ids]
        if name.startswith('wheel_'):
            polygon = clip(triangle, CUT_Z)
            if all(p[2] >= CUT_Z for p in triangle):
                unchanged_upper[name] += 1
            else:
                changed[name] += 1
        else:
            polygon = triangle
        ids_new = [mesh.vertex(p) for p in polygon]
        for ids_tri in polygon_triangles(polygon):
            mesh.face(name, tuple(ids_new[i] for i in ids_tri))
    loops = mesh.loops()
    if len(loops) != 4:
        raise ValueError('exactly four cut-plane wheel loops required')
    reports = []
    for ring, names in loops:
        if len(names) != 1 or not next(iter(names)).startswith('wheel_'):
            raise ValueError('unexpected non-wheel boundary')
        name = next(iter(names))
        points = [mesh.vertices[i] for i in ring]
        if any(abs(p[2]-CUT_Z) > 1e-12 for p in points):
            raise ValueError('cut boundary is not at fixed plane')
        area = signed_area_xy(points)
        if area < 0:
            ring.reverse()
            points.reverse()
            area = -area
        if area <= 1e-8:
            raise ValueError('unresolved zero footprint')
        # Cross-sections must be convex, including collinear triangulation nodes.
        turn = lambda a,b,c: (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
        if any(turn(points[i-1], points[i], points[(i+1)%len(points)]) < -1e-14 for i in range(len(points))):
            raise ValueError('nonconvex section requires a separately reviewed cap method')
        bottom = [mesh.vertex((p[0],p[1],BOTTOM_Z)) for p in points]
        center = (math.fsum(p[0] for p in points)/len(points), math.fsum(p[1] for p in points)/len(points), BOTTOM_Z)
        if any(turn(a,b,center) <= 0 for a,b in zip(points, points[1:]+points[:1])):
            raise ValueError('cap center not strictly inside every footprint edge')
        ci = mesh.vertex(center)
        for j in range(len(ring)):
            k = (j+1)%len(ring)
            # Same planar curtain rectangle, conforming center fan to avoid a long
            # diagonal meeting the clipped crown's cut-plane corner. No shape edit.
            quad = (ring[j], bottom[j], bottom[k], ring[k])
            mid = mesh.vertex(tuple(math.fsum(mesh.vertices[i][axis] for i in quad)/4 for axis in range(3)))
            for a,b in zip(quad,quad[1:]+quad[:1]):
                mesh.face(name,(mid,a,b))
            mesh.face(name, (ci,bottom[k],bottom[j]))
        reports.append({'component':name, 'contourVertices':len(ring), 'groundFootprintArea_m2':area,
                        'footprintBoundsXY_m':[[min(p[k] for p in points) for k in range(2)], [max(p[k] for p in points) for k in range(2)]],
                        'originalAffectedTriangles':changed[name], 'upperOriginalTrianglesRetained':unchanged_upper[name],
                        'footprintContourXY_m':[[p[0],p[1]] for p in points]})
    orientation = mesh.orient()
    topology = inspect(mesh.vertices, mesh.faces)
    if topology['connectedComponents'] != 5 or any(topology[k] for k in ('boundaryEdges','nonmanifoldEdges','sameDirectionSharedEdges','degenerateTriangles','duplicateTriangles')):
        raise ValueError('diagnostic closure/topology failed')
    # Ensure no upper source triangle was silently moved or removed.
    original = Counter((name, tuple(vertices[i] for i in ids)) for name,ids in faces if not name.startswith('wheel_') or all(vertices[i][2]>=CUT_Z for i in ids))
    actual = Counter((name,tuple(mesh.vertices[i] for i in ids)) for name,ids in mesh.faces)
    if any(actual[k] < count for k,count in original.items()):
        raise ValueError('body or unchanged upper tire triangles differ')
    return mesh, {'topology':topology,'orientation':orientation,'contacts':reports,'bodyAndUpperTrianglesUnchanged':True}


def run(package, output):
    manifest = json.loads((package/'manifest.json').read_text())
    for name, expected in manifest['files'].items():
        if sha(package/name) != expected:
            raise ValueError('frozen source mismatch '+name)
    output.mkdir(parents=True, exist_ok=False)
    vertices,faces = read_obj(package/'surface.obj')
    mesh,report = build(vertices,faces)
    mesh.save(output/'surface.obj')
    # save() is shared with candidate1; only replace the comment of this new artifact.
    path = output/'surface.obj'
    text = path.read_text('ascii').replace('# sealed-candidate-1;', '# fastback-fixed-ground-mesh-1;', 1)
    path.write_text(text,encoding='ascii',newline='\n')
    stl(output/'surface.stl',mesh.vertices,mesh.faces)
    stlpath = output/'surface.stl'
    text = stlpath.read_text('ascii').replace('unsealed_inspection_surface','fixed_ground_diagnostic_1')
    stlpath.write_text(text,encoding='ascii',newline='\n')
    ov,of=read_obj(path)
    sv,sf=stl_readback(stlpath)
    if len(of)!=len(sf) or any(tuple(ov[i] for i in a)!=tuple(sv[i] for i in b) for (_,a),(_,b) in zip(of,sf)):
        raise ValueError('OBJ/STL exact readback mismatch')
    report.update(readbackExact=True,solverReady=False,mapEligible=False,scientificState='unvalidated')
    config={'schema':'fixed-ground-mesh-diagnostic-1','identity':'fastback-fixed-ground-mesh-1-seam-retriangulated','provenance':'assumed',
            'baseGeometryId':manifest['geometryId'],'baseConfigId':manifest['configId'],'geometryId':sha(path),
            'frame':'body_x_forward_y_left_z_up','positionUnit':'m','groundZ_m':0,'groundVelocity_m_s':[0,0,0],
            'wheelAngularVelocity_rad_s':[0,0,0,0],'wallIntent':'stationary_no_slip; no flow fields executed',
            'contactTreatment':{'method':'horizontal_cut_and_vertical_local_skirt','cutZ_m':CUT_Z,'bottomZ_m':BOTTOM_Z,
                                'triangulation':'best-minimum-quality clipped quad; planar curtain center fan',
                                'basis':'assumed; half and one target wheel cell respectively; not loaded-tire data'},
            'mesh':{'domain_m':[[-12,-4,0],[8,4,4.8]],'baseCells':[50,20,12],'bodyLevel':3,'wheelLevel':4,
                    'refinementBox_m':[[-3,-1.5,0],[3,1.5,2]],'boxLevel':2,'locationInMesh_m':[6,2,2],
                    'layers':False,'maxGlobalCells':62500,'observedCellStop':500000},
            'budget':{'singleAttempt':True,'wall_s':600,'virtualMemory_bytes':6*1024**3,'CPU_s':600,
                      'log_bytes':64*1024**2,'file_bytes':1024**3,'processes':1},
            'Q_m':None,'referenceArea_m2':None,'referenceLength_m':None,'rho_kg_m3':None,'nu_m2_s':None,
            'sourceHashes':{n:sha(ROOT/n) for n in ('tools/body_geometry/fixed_ground.py','tools/body_geometry/engineering.py','tools/body_geometry/package.py')},
            'solverReady':False,'mapEligible':False,'scientificState':'unvalidated','independentReview':'not_run'}
    write_json(output/'configuration.json',config)
    write_json(output/'geometry-quality.json',report)
    write_json(output/'manifest.json',{'geometryId':sha(path),'configId':sha(output/'configuration.json'),
                                    'files':{p.name:sha(p) for p in output.iterdir() if p.is_file()},'mapEligible':False})
    print(json.dumps({'geometryId':sha(path),'topology':report['topology'],'contacts':[{k:v for k,v in r.items() if k!='footprintContourXY_m'} for r in report['contacts']]}),flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--package',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    run(a.package,a.output)


if __name__=='__main__':
    main()
