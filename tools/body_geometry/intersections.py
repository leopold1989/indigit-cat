"""Finite-precision nonadjacent triangle and component checks; no CAD claim."""
from __future__ import annotations

from collections import Counter
import math
from .engineering import cross, dot, sub, lerp

EPS = 1e-10  # metre separation tolerance; reports possible contact as intersection.


def box_overlap(a, b):
    return all(a[0][k] <= b[1][k]+EPS and b[0][k] <= a[1][k]+EPS for k in range(3))


def inside(p, triangle, normal):
    for a, b in zip(triangle, triangle[1:]+triangle[:1]):
        if dot(cross(sub(b, a), sub(p, a)), normal) < -EPS*math.hypot(*normal)*math.dist(a, b):
            return False
    return True


def coplanar_overlap(a, b, normal):
    drop = max(range(3), key=lambda k: abs(normal[k]))
    project = lambda p: tuple(p[k] for k in range(3) if k != drop)
    aa, bb = [project(p) for p in a], [project(p) for p in b]
    def orient(p, q, r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    def on(p, q, r):
        return abs(orient(p, q, r)) <= EPS*max(math.dist(p, q), EPS) and all(min(p[k], q[k])-EPS <= r[k] <= max(p[k], q[k])+EPS for k in range(2))
    for p, q in zip(aa, aa[1:]+aa[:1]):
        for r, s in zip(bb, bb[1:]+bb[:1]):
            o1, o2, o3, o4 = orient(p, q, r), orient(p, q, s), orient(r, s, p), orient(r, s, q)
            if (o1*o2 < 0 and o3*o4 < 0) or any((on(p, q, r), on(p, q, s), on(r, s, p), on(r, s, q))):
                return True
    normal_b = cross(sub(b[1], b[0]), sub(b[2], b[0]))
    return inside(a[0], b, normal_b) or inside(b[0], a, normal)


def triangle_overlap(a, b):
    na, nb = cross(sub(a[1], a[0]), sub(a[2], a[0])), cross(sub(b[1], b[0]), sub(b[2], b[0]))
    da = [dot(sub(p, b[0]), nb) for p in a]
    db = [dot(sub(p, a[0]), na) for p in b]
    ta, tb = EPS*math.hypot(*nb), EPS*math.hypot(*na)
    if min(da) > ta or max(da) < -ta or min(db) > tb or max(db) < -tb:
        return False
    if max(abs(x) for x in da) <= ta and max(abs(x) for x in db) <= tb:
        return coplanar_overlap(a, b, na)
    for tri, distances, other, normal, tolerance in ((a, da, b, nb, ta), (b, db, a, na, tb)):
        for i in range(3):
            j = (i+1)%3
            if abs(distances[i]) <= tolerance and inside(tri[i], other, normal):
                return True
            if distances[i]*distances[j] < 0:
                p = lerp(tri[i], tri[j], distances[i]/(distances[i]-distances[j]))
                if inside(p, other, normal):
                    return True
    return False


class Node:
    __slots__ = ('box', 'ids', 'left', 'right', 'count')
    def __init__(self, ids, boxes):
        self.count = len(ids)
        self.box = (tuple(min(boxes[i][0][k] for i in ids) for k in range(3)), tuple(max(boxes[i][1][k] for i in ids) for k in range(3)))
        self.ids, self.left, self.right = None, None, None
        if len(ids) <= 8:
            self.ids = ids
        else:
            axis = max(range(3), key=lambda k: self.box[1][k]-self.box[0][k])
            ids.sort(key=lambda i: boxes[i][0][axis]+boxes[i][1][axis])
            half = len(ids)//2
            self.left, self.right = Node(ids[:half], boxes), Node(ids[half:], boxes)


def check(mesh, max_candidates=2_000_000):
    triangles = [[mesh.vertices[i] for i in ids] for _, ids in mesh.faces]
    boxes = [(tuple(min(p[k] for p in t) for k in range(3)), tuple(max(p[k] for p in t) for k in range(3))) for t in triangles]
    labels = [name if name.startswith('wheel_') and name.count('_') == 1 else 'body' for name, _ in mesh.faces]
    candidates = 0
    skipped = 0
    tested = Counter()
    intersections = []
    total_intersections = 0
    def pair(i, j):
        nonlocal candidates, skipped, total_intersections
        if not box_overlap(boxes[i], boxes[j]):
            return
        if set(mesh.faces[i][1]) & set(mesh.faces[j][1]):
            skipped += 1
            return
        candidates += 1
        if candidates > max_candidates:
            raise TimeoutError('explicit triangle candidate budget exceeded')
        label = 'self' if labels[i] == labels[j] else 'component_pair'
        tested[label] += 1
        if triangle_overlap(triangles[i], triangles[j]):
            total_intersections += 1
            if len(intersections) < 50:
                intersections.append({'triangleA': i, 'triangleB': j, 'groupA': mesh.faces[i][0], 'groupB': mesh.faces[j][0], 'kind': label})
    def between(a, b):
        if not box_overlap(a.box, b.box):
            return
        if a.ids is not None and b.ids is not None:
            for i in a.ids:
                for j in b.ids:
                    pair(i, j)
        elif b.ids is not None or (a.ids is None and a.count >= b.count):
            between(a.left, b)
            between(a.right, b)
        else:
            between(a, b.left)
            between(a, b.right)
    def within(node):
        if node.ids is not None:
            for k, i in enumerate(node.ids):
                for j in node.ids[k+1:]:
                    pair(i, j)
        else:
            within(node.left)
            within(node.right)
            between(node.left, node.right)
    complete = True
    try:
        within(Node(list(range(len(triangles))), boxes))
    except TimeoutError:
        complete = False
    # Point-in-volume containment is separate from boundary intersection and is not certified here.
    return {'schema': 'triangle-intersection-check-1', 'tolerance_m': EPS,
            'testedPairs': dict(tested), 'sharedVertexPairsExcluded': skipped,
            'candidateBudget': max_candidates, 'completedScope': complete,
            'possibleIntersections': total_intersections, 'examples': intersections,
            'nonadjacentBoundaryIntersection': ('no_intersection_detected' if total_intersections == 0 else 'possible_intersection') if complete else 'not_checked_complete',
            'selfIntersection': 'not_checked_complete',
            'componentCollision': 'not_checked_complete',
            'notChecked': ['interior overlap of triangles sharing a vertex/edge', 'closed-component containment without boundary crossing', 'exact/adaptive predicates', 'motion/ground contact'],
            'scientificState': 'unvalidated'}
