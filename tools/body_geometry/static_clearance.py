"""REQ-045 finite-precision static component clearance; does not certify CAD solids."""
from __future__ import annotations

import argparse
from collections import defaultdict
import heapq
import itertools
import json
import math
from pathlib import Path
import time

from .engineering import cross, dot, lerp, sub
from .intersections import EPS, Node, triangle_overlap
from .package import read_obj, sha, write_json


def closest_segment(p, a, b):
    ab = sub(b, a)
    t = min(1., max(0., dot(sub(p, a), ab)/dot(ab, ab)))
    return lerp(a, b, t)


def closest_triangle(p, tri):
    a, b, c = tri
    n = cross(sub(b, a), sub(c, a))
    projected = sub(p, tuple(v*dot(sub(p, a), n)/dot(n, n) for v in n))
    if all(dot(cross(sub(y, x), sub(projected, x)), n) >= 0
           for x, y in zip(tri, tri[1:]+tri[:1])):
        return projected
    return min((closest_segment(p, x, y) for x, y in zip(tri, tri[1:]+tri[:1])),
               key=lambda q: math.dist(p, q))


def segment_pair(a, b, c, d):
    # Convex quadratic: interior stationary point plus the four edge minima.
    u, v, w = sub(b, a), sub(d, c), sub(a, c)
    aa, bb, cc, dd, ee = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    candidates = [(a, closest_segment(a, c, d)), (b, closest_segment(b, c, d)),
                  (closest_segment(c, a, b), c), (closest_segment(d, a, b), d)]
    determinant = aa*cc-bb*bb
    if determinant > 1e-15*aa*cc:
        s, t = (bb*ee-cc*dd)/determinant, (aa*ee-bb*dd)/determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            candidates.append((lerp(a, b, s), lerp(c, d, t)))
    return min(candidates, key=lambda pair: math.dist(*pair))


def triangle_distance(a, b):
    candidates = [(p, closest_triangle(p, b)) for p in a]
    candidates.extend((closest_triangle(p, a), p) for p in b)
    candidates.extend(segment_pair(p, q, r, s)
                      for p, q in zip(a, a[1:]+a[:1]) for r, s in zip(b, b[1:]+b[:1]))
    witness = min(candidates, key=lambda pair: math.dist(*pair))
    if triangle_overlap(a, b):
        # Witnesses may differ for face-through-face intersection; do not mislabel them.
        return 0., None
    return math.dist(*witness), witness


def box_distance(a, b):
    return math.hypot(*(max(0., a[0][k]-b[1][k], b[0][k]-a[1][k]) for k in range(3)))


def nearest(a, b, triangles, budget):
    best, result, queue, serial = math.inf, None, [], itertools.count()
    def push(x, y):
        bound = box_distance(x.box, y.box)
        if bound <= best:
            heapq.heappush(queue, (bound, next(serial), x, y))
    push(a, b)
    tested = 0
    while queue:
        bound, _, x, y = heapq.heappop(queue)
        if bound > best:
            continue
        if x.ids is not None and y.ids is not None:
            for i in x.ids:
                for j in y.ids:
                    budget[0] += 1
                    tested += 1
                    if budget[0] > 300000 or time.monotonic() > budget[1]:
                        raise TimeoutError('300000 pair / 120 second global diagnostic budget exceeded')
                    distance, witness = triangle_distance(triangles[i], triangles[j])
                    if distance < best:
                        best, result = distance, {'triangleA': i, 'triangleB': j, 'witness_m': witness}
        elif y.ids is not None or (x.ids is None and x.count >= y.count):
            push(x.left, y)
            push(x.right, y)
        else:
            push(x, y.left)
            push(x, y.right)
    return {'minimumBoundaryDistance_m': best, 'testedTrianglePairs': tested, **result}


def winding(p, triangles):
    angles = []
    for tri in triangles:
        a, b, c = (sub(v, p) for v in tri)
        la, lb, lc = math.hypot(*a), math.hypot(*b), math.hypot(*c)
        numerator = dot(a, cross(b, c))
        denominator = la*lb*lc + dot(a, b)*lc + dot(b, c)*la + dot(c, a)*lb
        angles.append(2*math.atan2(numerator, denominator))
    value = math.fsum(angles)/(4*math.pi)
    classification = 'inside' if abs(abs(value)-1) < 1e-6 else 'outside' if abs(value) < 1e-6 else 'unknown'
    return {'representative_m': p, 'signedWinding': value, 'classification': classification}


def analyze(package):
    manifest = json.loads((package/'manifest.json').read_text())
    for name, expected in manifest['files'].items():
        if sha(package/name) != expected:
            raise ValueError(f'input manifest mismatch: {name}')
    vertices, faces = read_obj(package/'surface.obj')
    triangles = [[vertices[i] for i in indices] for _, indices in faces]
    boxes = [(tuple(min(p[k] for p in t) for k in range(3)), tuple(max(p[k] for p in t) for k in range(3))) for t in triangles]
    groups = defaultdict(list)
    for i, (name, _) in enumerate(faces):
        groups[name if name.startswith('wheel_') and name.count('_') == 1 else 'body'].append(i)
    trees = {name: Node(ids.copy(), boxes) for name, ids in groups.items()}
    budget = [0, time.monotonic()+120]
    pairs = []
    for a, b in itertools.combinations(sorted(groups), 2):
        value = nearest(trees[a], trees[b], triangles, budget)
        value.update(componentA=a, componentB=b)
        if value['minimumBoundaryDistance_m'] > EPS:
            value['AinB'] = winding(triangles[groups[a][0]][0], [triangles[i] for i in groups[b]])
            value['BinA'] = winding(triangles[groups[b][0]][0], [triangles[i] for i in groups[a]])
        else:
            value['containment'] = 'unknown_contact_or_intersection'
        pairs.append(value)
        print(json.dumps(value), flush=True)
    ground = {}
    scales = {}
    for name, ids in groups.items():
        used = {v for i in ids for v in faces[i][1]}
        on = {v for v in used if abs(vertices[v][2]) <= EPS}
        zero_edges = {tuple(sorted((a, b))) for i in ids for a, b in zip(faces[i][1], faces[i][1][1:]+faces[i][1][:1]) if a in on and b in on}
        ground[name] = {'minimumZ_m': min(vertices[v][2] for v in used),
                        'maximumZ_m': max(vertices[v][2] for v in used),
                        'verticesAtPlane': len(on), 'edgesAtPlane': len(zero_edges),
                        'edgeLengthAtPlane_m': sum(math.dist(vertices[a], vertices[b]) for a, b in zero_edges),
                        'trianglesAtPlane': sum(all(v in on for v in faces[i][1]) for i in ids),
                        'contactVertices_m': [vertices[v] for v in sorted(on)]}
        edges = [(math.dist(t[k], t[(k+1)%3]), i) for i in ids for t in [triangles[i]] for k in range(3)]
        altitudes = [(math.hypot(*cross(sub(t[1], t[0]), sub(t[2], t[0])))/max(math.dist(t[k], t[(k+1)%3]) for k in range(3)), i) for i in ids for t in [triangles[i]]]
        scales[name] = {'minimumEdge_m_face0': min(edges), 'minimumAltitude_m_face0': min(altitudes)}
    contact = any(v['verticesAtPlane'] > 0 for k, v in ground.items() if k.startswith('wheel_'))
    collision = any(p['minimumBoundaryDistance_m'] <= EPS or any(p.get(k, {}).get('classification') != 'outside' for k in ('AinB', 'BinA')) for p in pairs)
    return {'schema': 'static-component-diagnostic-1', 'geometryId': manifest['geometryId'],
            'configId': manifest['configId'], 'frame': 'body_x_forward_y_left_z_up', 'unit': 'm',
            'tolerance_m': EPS, 'pairs': pairs, 'groundPlaneZ_m': 0., 'ground': ground, 'smallScales': scales,
            'completeDistanceTraversal': True, 'testedTrianglePairs': budget[0],
            'unresolvedGroundContact': contact, 'componentCollisionOrUnknown': collision,
            'volumeMeshExecution': 'not_run' if contact or collision else 'not_prepared',
            'reason': 'undeformed tire-ground line contact has no declared fluid-domain closure/cut strategy' if contact else 'see pairs',
            'solverReady': False, 'mapEligible': False, 'scientificState': 'unvalidated',
            'limitations': ['double precision; no exact/adaptive predicates', 'conditional containment assumes connected closed non-self-intersecting boundaries', 'no moving suspension/steering/rolling contact', 'no CAD solid or manufacturing clearance certification']}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        result = analyze(args.package)
    except (TimeoutError, ValueError) as error:
        write_json(args.output, {'execution': 'failed', 'reason': str(error), 'volumeMeshExecution': 'not_run'})
        raise
    write_json(args.output, result)


if __name__ == '__main__':
    main()
