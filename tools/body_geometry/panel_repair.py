"""Local constrained triangulation of the authored cabin connecting panels."""
from __future__ import annotations

from collections import defaultdict
import math

from .engineering import Mesh, lerp
from .package import triangle_normal

AREA_EPS = 1e-16  # m2 orientation roundoff guard, not a CFD quality threshold.


def xz(mesh, i):
    p = mesh.vertices[i]
    return p[0], p[2]


def turn(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def polygon_area(mesh, ring):
    points = [xz(mesh, i) for i in ring]
    return math.fsum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))/2


def quality(mesh, ids):
    points = [mesh.vertices[i] for i in ids]
    area2 = math.hypot(*triangle_normal(points))
    edges2 = math.fsum(math.dist(a, b)**2 for a, b in zip(points, points[1:]+points[:1]))
    return 2*math.sqrt(3)*area2/edges2


def incircle(a,b,c,d):
    ax,az=a[0]-d[0],a[1]-d[1]
    bx,bz=b[0]-d[0],b[1]-d[1]
    cx,cz=c[0]-d[0],c[1]-d[1]
    value=(ax*ax+az*az)*(bx*cz-bz*cx)-(bx*bx+bz*bz)*(ax*cz-az*cx)+(cx*cx+cz*cz)*(ax*bz-az*bx)
    return value if turn(a,b,c)>0 else -value


def bridge_hole(mesh, outer, hole):
    # Right-most hole vertex casts into the already connected polygon, preserving holes.
    h_index = max(range(len(hole)), key=lambda j: (xz(mesh, hole[j])[0], -xz(mesh, hole[j])[1]))
    hole = hole[h_index:]+hole[:h_index]
    h = hole[0]
    hx, hz = xz(mesh, h)
    hits = []
    for j, (a, b) in enumerate(zip(outer, outer[1:]+outer[:1])):
        ax, az = xz(mesh, a)
        bx, bz = xz(mesh, b)
        if (az <= hz < bz) or (bz <= hz < az):
            t = (hz-az)/(bz-az)
            x = ax+t*(bx-ax)
            if x > hx+1e-12:
                hits.append((x, j, t, a, b))
    if not hits:
        raise ValueError('no visible horizontal bridge from window boundary')
    _, j, t, a, b = min(hits)
    v = mesh.vertex(lerp(mesh.vertices[a], mesh.vertices[b], t))
    if v == b:
        j = (j+1)%len(outer)
    elif v != a:
        outer = outer[:j+1]+[v]+outer[j+1:]
        j += 1
    return outer[:j+1]+hole+[h, v]+outer[j+1:]


def ear_clip(mesh, polygon):
    ring = list(polygon)
    result = []
    max_steps = len(ring)*len(ring)
    steps = 0
    cursor = 0
    stalled = 0
    while len(ring) > 3:
        if steps >= max_steps:
            raise ValueError('bounded ear clipping exhausted')
        steps += 1
        j = cursor%len(ring)
        a, b, c = ring[j-1], ring[j], ring[(j+1)%len(ring)]
        pa, pb, pc = xz(mesh, a), xz(mesh, b), xz(mesh, c)
        valid = len({a, b, c}) == 3 and turn(pa, pb, pc) > AREA_EPS
        if valid:
            lo = (min(pa[0],pb[0],pc[0]),min(pa[1],pb[1],pc[1]))
            hi = (max(pa[0],pb[0],pc[0]),max(pa[1],pb[1],pc[1]))
            for i in ring:
                if i in (a,b,c):
                    continue
                p = xz(mesh, i)
                if lo[0]-1e-12 <= p[0] <= hi[0]+1e-12 and lo[1]-1e-12 <= p[1] <= hi[1]+1e-12:
                    if min(turn(pa,pb,p),turn(pb,pc,p),turn(pc,pa,p)) >= -AREA_EPS:
                        valid = False
                        break
        if valid:
            result.append((a,b,c))
            ring.pop(j)
            cursor = max(0,j-1)
            stalled = 0
        else:
            cursor += 1
            stalled += 1
            if stalled > len(ring):
                raise ValueError('no valid ear; preserve boundary and report instead of deleting points')
    if len(set(ring)) != 3 or turn(*(xz(mesh,i) for i in ring)) <= AREA_EPS:
        raise ValueError('degenerate final constrained polygon')
    result.append(tuple(ring))
    return result


def improve(mesh, triangles, max_passes=100):
    # Event-driven Lawson flips. The work cap equals 100 full initial edge sweeps;
    # no increased geometric tolerance or unbounded convergence loop.
    from collections import deque
    edges=defaultdict(set)
    def keys(ids):
        return [tuple(sorted((a,b))) for a,b in zip(ids,ids[1:]+ids[:1])]
    for fi,ids in enumerate(triangles):
        for edge in keys(ids):edges[edge].add(fi)
    pending=deque(sorted(edges));queued=set(pending)
    maximum_checks=max_passes*len(edges)
    checks=flips=0
    while pending and checks<maximum_checks:
        edge=pending.popleft();queued.discard(edge);checks+=1
        rows=sorted(edges.get(edge,()))
        if len(rows)!=2:continue
        a,b=edge;f,g=rows
        c=next(i for i in triangles[f] if i not in edge)
        d=next(i for i in triangles[g] if i not in edge)
        if c==d or turn(xz(mesh,c),xz(mesh,d),xz(mesh,a))*turn(xz(mesh,c),xz(mesh,d),xz(mesh,b))>=-AREA_EPS**2:continue
        if edges.get(tuple(sorted((c,d))),set())-set(rows):continue
        points=[xz(mesh,i) for i in triangles[f]]
        determinant=incircle(*points,xz(mesh,d))
        scale=max(math.dist(xz(mesh,i),xz(mesh,j)) for i in (a,b,c,d) for j in (a,b,c,d))
        if determinant<=max(1e-24,1e-14*scale**4):continue
        new=[(c,d,a),(d,c,b)]
        new=[ids if turn(*(xz(mesh,i) for i in ids))>0 else (ids[0],ids[2],ids[1]) for ids in new]
        if any(turn(*(xz(mesh,i) for i in ids))<=AREA_EPS for ids in new):continue
        for fi in rows:
            for old in keys(triangles[fi]):edges[old].discard(fi)
        triangles[f],triangles[g]=new
        for fi in rows:
            for added in keys(triangles[fi]):
                edges[added].add(fi)
                if added not in queued:pending.append(added);queued.add(added)
        flips+=1
    return triangles,{'criterion':'constrained XZ empty circumcircle','edgeFlips':flips,'edgeChecks':checks,'maximumEdgeChecks':maximum_checks,'maximumEquivalentFullSweeps':max_passes,'stoppedWithoutPendingEdges':not pending}


def panel(mesh, outer, holes, side):
    if polygon_area(mesh,outer)<0:
        outer=list(reversed(outer))
    holes=[list(reversed(h)) if polygon_area(mesh,h)>0 else list(h) for h in holes]
    for hole in holes:
        for i in hole:
            px,pz=xz(mesh,i)
            crossings=0
            for a,b in zip(outer,outer[1:]+outer[:1]):
                ax,az=xz(mesh,a);bx,bz=xz(mesh,b)
                if (az>pz)!=(bz>pz) and px < ax+(bx-ax)*(pz-az)/(bz-az):
                    crossings+=1
            if crossings%2!=1:
                raise ValueError('window outside the original cabin contour')
    expected=polygon_area(mesh,outer)+math.fsum(polygon_area(mesh,h) for h in holes)
    if expected<=0:
        raise ValueError('invalid panel/holes projected area')
    original_boundary={(min(a,b),max(a,b)) for ring in [outer]+holes for a,b in zip(ring,ring[1:]+ring[:1])}
    connected=list(outer)
    for hole in sorted(holes,key=lambda h:max(xz(mesh,i)[0] for i in h),reverse=True):
        connected=bridge_hole(mesh,connected,hole)
    triangles=ear_clip(mesh,connected)
    triangles,optimization=improve(mesh,triangles)
    if not optimization['stoppedWithoutPendingEdges']:
        raise ValueError('bounded constrained triangulation did not finish; candidate not sealed')
    actual=math.fsum(turn(*(xz(mesh,i) for i in ids))/2 for ids in triangles)
    if abs(actual-expected)>max(1.,abs(expected))*1e-10:
        raise ValueError('constrained projected area not preserved')
    for ids in triangles:
        mesh.face('cabin_pillars_sills_'+side,ids)
    return {'side':side,'boundaryEdgesBeforeBridge':len(original_boundary),'projectedAreaExpected_m2':expected,'projectedAreaActual_m2':actual,'triangles':len(triangles),'qualityProxyMinimum':min(quality(mesh,t) for t in triangles),'optimization':optimization}


def construct_local(path):
    from .package import read_obj,inspect
    vertices,faces=read_obj(path)
    mesh=Mesh()
    ids=[mesh.vertex(p) for p in vertices]
    for group,face in faces:
        mesh.face(group,tuple(ids[i] for i in face))
    mesh.rebuild_caps()
    phases=[mesh.split_boundary_edges()]
    lower=[];outer=[];windows=[]
    for nodes,groups in mesh.loops():
        if all(g.startswith('window_') for g in groups):windows.append(nodes)
        elif max(mesh.vertices[i][2] for i in nodes)<.8:lower.append(nodes)
        else:outer.append(nodes)
    if (len(lower),len(outer),len(windows))!=(1,2,4):
        raise ValueError('unexpected semantic loops')
    mesh.underbody(lower[0])
    reports=[]
    for ring in outer:
        left=sum(mesh.vertices[i][1] for i in ring)>0
        holes=[h for h in windows if (sum(mesh.vertices[i][1] for i in h)>0)==left]
        reports.append(panel(mesh,ring,holes,'left' if left else 'right'))
    phases.append(mesh.split_boundary_edges())
    orientation=mesh.orient()
    result=inspect(mesh.vertices,mesh.faces)
    for key in ('boundaryEdges','nonmanifoldEdges','sameDirectionSharedEdges','duplicateTriangles','degenerateTriangles'):
        if result[key]:raise ValueError('local repair invalid: '+key)
    return mesh,{'topology':result,'orientation':orientation,'panels':reports,'edgeSubdivision':phases,'maximumCoincidentMerge_m':mesh.maximum_merge_m,'candidateVersion':'sealed-candidate-2','selfIntersection':'not_checked_complete','componentCollision':'not_checked_complete'}
