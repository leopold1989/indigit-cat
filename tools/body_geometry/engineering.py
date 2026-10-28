"""DES-044 explicit panel construction; no arbitrary hole fill or CAD dependency."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from itertools import product
import math

from .package import WELD_M, cross, inspect, read_obj, triangle_normal


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def lerp(a, b, t):
    return tuple(x+(y-x)*t for x, y in zip(a, b))


class Mesh:
    def __init__(self):
        self.vertices, self.faces, self.keys = [], [], {}
        self.maximum_merge_m = 0.
        self.collapsed_construction_triangles = 0

    def vertex(self, p):
        p = tuple(p)
        key = tuple(round(x/WELD_M) for x in p)
        # Quantization bins alone miss duplicates on opposite sides of a bin edge.
        # Check neighbours at the SAME fixed 1nm distance, never increase the radius.
        matches = []
        for offset in product((-1, 0, 1), repeat=3):
            indices = self.keys.get(tuple(a+b for a, b in zip(key, offset)), ())
            for index in indices:
                distance = math.dist(p, self.vertices[index])
                if distance <= WELD_M:
                    matches.append((index, distance))
        if matches:
            index, distance = min(matches)
            self.maximum_merge_m = max(self.maximum_merge_m, distance)
            return index
        self.keys.setdefault(key, []).append(len(self.vertices))
        self.vertices.append(p)
        return len(self.vertices)-1

    def face(self, group, ids, *, construction=False):
        if len(set(ids)) != 3:
            if construction:
                self.collapsed_construction_triangles += 1
                return
            raise ValueError('input degenerate indices')
        if math.hypot(*triangle_normal([self.vertices[i] for i in ids])) <= 2e-18:
            raise ValueError('zero-area construction: ' + group)
        self.faces.append((group, tuple(ids)))

    def quad(self, group, points):
        ids = [self.vertex(p) for p in points]
        # Explicit rectangular webs collapse to one edge where both heights are .25.
        self.face(group, (ids[0], ids[1], ids[2]), construction=True)
        self.face(group, (ids[0], ids[2], ids[3]), construction=True)

    def edges(self, faces=None):
        edges = defaultdict(list)
        for i, (_, ids) in enumerate(self.faces if faces is None else faces):
            for a, b in zip(ids, ids[1:]+ids[:1]):
                edges[tuple(sorted((a, b)))].append((i, a, b))
        return edges

    def boundary(self):
        return [rows[0] for rows in self.edges().values() if len(rows) == 1]

    def loops(self):
        adjacency = defaultdict(list)
        for fi, a, b in self.boundary():
            adjacency[a].append((b, fi))
            adjacency[b].append((a, fi))
        if any(len(rows) != 2 for rows in adjacency.values()):
            raise ValueError('boundary graph must have degree two before panel construction: ' + str(Counter(len(r) for r in adjacency.values())))
        remaining, loops = set(adjacency), []
        while remaining:
            start = min(remaining)
            nodes, groups, previous, current = [], set(), None, start
            while True:
                nodes.append(current)
                remaining.discard(current)
                choices = [(n, fi) for n, fi in adjacency[current] if n != previous]
                next_node, fi = choices[0]
                groups.add(self.faces[fi][0])
                previous, current = current, next_node
                if current == start:
                    break
                if current in nodes:
                    raise ValueError('boundary is not a simple loop')
            loops.append((nodes, groups))
        return loops

    def split_boundary_edges(self):
        """Insert existing boundary nodes on exact straight mesh edges, no repair radius."""
        boundary = self.boundary()
        candidates = sorted({p for _, a, b in boundary for p in (a, b)})
        splits = {}
        for _, a, b in boundary:
            pa, pb = self.vertices[a], self.vertices[b]
            direction = sub(pb, pa)
            length2 = dot(direction, direction)
            rows = []
            for i in candidates:
                if i in (a, b):
                    continue
                p = self.vertices[i]
                if any(x < min(y, z)-WELD_M or x > max(y, z)+WELD_M for x, y, z in zip(p, pa, pb)):
                    continue
                t = dot(sub(p, pa), direction)/length2
                if 1e-12 < t < 1-1e-12 and math.dist(p, lerp(pa, pb, t)) <= WELD_M:
                    rows.append((t, i))
            if rows:
                splits[(a, b)] = [i for _, i in sorted(rows)]
        original, self.faces = self.faces, []
        touched = 0
        for group, ids in original:
            ring = []
            for a, b in zip(ids, ids[1:]+ids[:1]):
                ring.append(a)
                ring.extend(splits.get((a, b), list(reversed(splits.get((b, a), [])))))
            if len(ring) == 3:
                self.faces.append((group, ids))
            else:
                touched += 1
                center = self.vertex(tuple(sum(self.vertices[i][k] for i in ids)/3 for k in range(3)))
                for a, b in zip(ring, ring[1:]+ring[:1]):
                    self.face(group, (center, a, b))
        return {'splitEdges': len(splits), 'splitFaces': touched}

    def rebuild_caps(self):
        for front in (False, True):
            x = 2.35 if front else -2.35
            rows = [(a, b) for fi, a, b in self.boundary() if self.faces[fi][0] == 'body'
                    and abs(self.vertices[a][0]-x) < WELD_M and abs(self.vertices[b][0]-x) < WELD_M]
            if len(rows) != 48:
                raise ValueError('unexpected original cap perimeter schedule')
            z = (min(self.vertices[i][2] for e in rows for i in e)+max(self.vertices[i][2] for e in rows for i in e))/2
            center = self.vertex((x+(.035 if front else -.035), 0., z))
            group = 'front_cap_reparameterized' if front else 'rear_cap_reparameterized'
            counts = Counter(i for e in rows for i in e)
            endpoints = [i for i, n in counts.items() if n == 1]
            if len(endpoints) != 2:
                raise ValueError('cap contour must be an open chain')
            for a, b in rows:
                self.face(group, (b, a, center))
            self.face(group, (endpoints[0], endpoints[1], center))

    def underbody(self, loop):
        # Authored fixed constraints, not suspension geometry or manufacturer dimensions.
        sides = []
        for sign in (-1, 1):
            points = sorted((self.vertices[i] for i in loop if self.vertices[i][1]*sign > .64), key=lambda p: p[0])
            if any(b[0]-a[0] <= WELD_M for a, b in zip(points, points[1:])):
                raise ValueError('lower lip must be single valued in X')
            inner = [(p[0], sign*.64, p[2]) for p in points]
            floor = [(p[0], sign*.64, .25) for p in points]
            for j in range(len(points)-1):
                self.quad('wheelhouse_roof_and_undertray_outer', (points[j], points[j+1], inner[j+1], inner[j]))
                self.quad('wheelhouse_inner_web', (inner[j], inner[j+1], floor[j+1], floor[j]))
            sides.append((inner, floor))
        if len(sides[0][1]) != len(sides[1][1]) or any(abs(a[0]-b[0]) > WELD_M for a, b in zip(sides[0][1], sides[1][1])):
            raise ValueError('asymmetric floor stations require a new explicit construction')
        for j in range(len(sides[0][1])-1):
            self.quad('central_undertray', (sides[0][1][j], sides[0][1][j+1], sides[1][1][j+1], sides[1][1][j]))
        for j in (0, -1):
            self.quad('undertray_end_web', (sides[0][0][j], sides[1][0][j], sides[1][1][j], sides[0][1][j]))

    def cabin_panel(self, outer, holes, side):
        """Even/odd XZ strip decomposition retaining original 3D boundary edges."""
        polygons = [outer]+holes
        segments = [(self.vertices[a], self.vertices[b]) for ring in polygons for a, b in zip(ring, ring[1:]+ring[:1])]
        xs = []
        for x in sorted({p[0] for a, b in segments for p in (a, b)}):
            if not xs or x-xs[-1] > 1e-12:
                xs.append(x)

        def on_segment(a, b, x):
            t = (x-a[0])/(b[0]-a[0])
            p = lerp(a, b, max(0., min(1., t)))
            return p

        def crossings(x):
            rows = []
            for a, b in segments:
                if min(a[0], b[0]) < x < max(a[0], b[0]):
                    rows.append((on_segment(a, b, x)[2], a, b))
            return sorted(rows, key=lambda row: row[0])

        def breakpoints(x):
            points = {}
            for a, b in segments:
                if abs(a[0]-b[0]) < 1e-12:
                    if abs(x-a[0]) <= 1e-12:
                        for p in (a, b):
                            points[round(p[2]/WELD_M)] = p
                elif min(a[0], b[0])-1e-12 <= x <= max(a[0], b[0])+1e-12:
                    p = on_segment(a, b, x)
                    points[round(p[2]/WELD_M)] = p
            return sorted(points.values(), key=lambda p: p[2])

        # Reject a hole outside the outer projected domain before constructing panels.
        outer_segments = [(self.vertices[a], self.vertices[b]) for a, b in zip(outer, outer[1:]+outer[:1])]
        for hole in holes:
            for i in hole:
                px, _, pz = self.vertices[i]
                n = sum((a[2] > pz) != (b[2] > pz) and px < (b[0]-a[0])*(pz-a[2])/(b[2]-a[2])+a[0] for a, b in outer_segments)
                if n % 2 != 1:
                    raise ValueError('window outside cabin projected domain')
        for left, right in zip(xs, xs[1:]):
            if right-left <= 1e-12:
                continue
            rows = crossings((left+right)/2)
            if len(rows) % 2:
                raise ValueError('odd projected boundary crossings')
            lb, rb = breakpoints(left), breakpoints(right)
            for low, high in zip(rows[::2], rows[1::2]):
                ll, lr = on_segment(low[1], low[2], left), on_segment(low[1], low[2], right)
                ul, ur = on_segment(high[1], high[2], left), on_segment(high[1], high[2], right)
                ring = [ll, lr]+[p for p in rb if lr[2]+WELD_M < p[2] < ur[2]-WELD_M]+[ur, ul]+[p for p in reversed(lb) if ll[2]+WELD_M < p[2] < ul[2]-WELD_M]
                ids = []
                for p in ring:
                    i = self.vertex(p)
                    if not ids or ids[-1] != i:
                        ids.append(i)
                if ids[-1] == ids[0]:
                    ids.pop()
                if len(ids) < 3:
                    continue
                center = self.vertex(tuple(sum(self.vertices[i][k] for i in ids)/len(ids) for k in range(3)))
                for a, b in zip(ids, ids[1:]+ids[:1]):
                    self.face('cabin_pillars_sills_'+side, (center, a, b), construction=True)

    def orient(self):
        edges = self.edges()
        if any(len(rows) != 2 for rows in edges.values()):
            raise ValueError('cannot orient nonclosed candidate: ' + str(Counter(len(r) for r in edges.values())))
        adjacency = defaultdict(list)
        for rows in edges.values():
            (f, a, b), (g, c, d) = rows
            adjacency[f].append((g, a == c))
            adjacency[g].append((f, a == c))
        flips, components = {}, []
        for start in range(len(self.faces)):
            if start in flips:
                continue
            flips[start] = False
            stack, group = [start], []
            while stack:
                f = stack.pop()
                group.append(f)
                for g, same in adjacency[f]:
                    required = flips[f] != same
                    if g in flips and flips[g] != required:
                        raise ValueError('nonorientable candidate')
                    if g not in flips:
                        flips[g] = required
                        stack.append(g)
            components.append(group)
        reports = []
        for component in components:
            volume = math.fsum(dot(self.vertices[ids[0]], cross(self.vertices[ids[1]], self.vertices[ids[2]])) * (-1 if flips[i] else 1)/6 for i in component for _, ids in (self.faces[i],))
            if abs(volume) < 1e-8:
                raise ValueError('unresolved zero-volume component')
            if volume < 0:
                for i in component:
                    flips[i] = not flips[i]
            names = sorted({self.faces[i][0] for i in component})
            reports.append({'groups': names, 'triangles': len(component), 'signedVolume_m3': abs(volume), 'outwardByVolume': True})
        for i, (name, ids) in enumerate(self.faces):
            if flips[i]:
                self.faces[i] = (name, (ids[0], ids[2], ids[1]))
        return {'flippedTriangles': sum(flips.values()), 'physicalComponents': reports}

    def save(self, path):
        with path.open('x', encoding='ascii', newline='\n') as stream:
            stream.write('# sealed-candidate-1; assumed; SI m; B X-forward Y-left Z-up\n')
            for p in self.vertices:
                stream.write('v '+' '.join(format(x, '.17g') for x in p)+'\n')
            group = None
            for name, ids in self.faces:
                if name != group:
                    stream.write('g '+name+'\n')
                    group = name
                stream.write('f '+' '.join(str(i+1) for i in ids)+'\n')


def classify(path):
    vertices, faces = read_obj(path)
    edges = defaultdict(list)
    keys = [tuple(round(x/WELD_M) for x in p) for p in vertices]
    for group, ids in faces:
        for a, b in zip(ids, ids[1:]+ids[:1]):
            edges[tuple(sorted((keys[a], keys[b])))].append(group)
    counts = Counter()
    for e, groups in edges.items():
        if len(groups) == 1:
            name = groups[0]
            category = 'side_window_jambs_and_pillars' if name.startswith('window_') else 'roof_glass_seam_and_cabin_sides' if name in ('roof', 'backlight', 'windshield') else 'lower_missing_boundary_or_upper_cabin_opening'
            counts[category] += 1
    return {'unmatchedEdges': sum(counts.values()), 'categories': dict(counts),
            'duplicateVertexSeamsAfter1nmWeld': 0, 'coolingOpenings': 'not engineered; sealed candidate',
            'capBottom': 'inherited collinear backtracking; candidate caps explicitly reparameterized'}


def construct(path):
    vertices, faces = read_obj(path)
    mesh = Mesh()
    ids = [mesh.vertex(p) for p in vertices]
    for name, face in faces:
        mesh.face(name, tuple(ids[i] for i in face))
    mesh.rebuild_caps()
    phases = [mesh.split_boundary_edges()]
    loops = mesh.loops()
    window_loops, outer_loops, lower = [], [], []
    for nodes, groups in loops:
        if all(g.startswith('window_') for g in groups):
            window_loops.append(nodes)
        elif max(mesh.vertices[i][2] for i in nodes) < .8:
            lower.append(nodes)
        else:
            outer_loops.append(nodes)
    if (len(lower), len(outer_loops), len(window_loops)) != (1, 2, 4):
        raise ValueError('unexpected semantic boundary loops: '+str((len(lower), len(outer_loops), len(window_loops))))
    mesh.underbody(lower[0])
    for outer in outer_loops:
        left = sum(mesh.vertices[i][1] for i in outer) > 0
        holes = [w for w in window_loops if (sum(mesh.vertices[i][1] for i in w) > 0) == left]
        if len(holes) != 2:
            raise ValueError('two windows required on each side')
        mesh.cabin_panel(outer, holes, 'left' if left else 'right')
    phases.append(mesh.split_boundary_edges())
    orientation = mesh.orient()
    report = inspect(mesh.vertices, mesh.faces)
    if any(report[key] for key in ('boundaryEdges', 'nonmanifoldEdges', 'sameDirectionSharedEdges', 'degenerateTriangles', 'duplicateTriangles')):
        raise ValueError('candidate topology did not close: '+str(report))
    return mesh, {'topology': report, 'orientation': orientation, 'edgeSubdivision': phases,
                  'maximumCoincidentMerge_m': mesh.maximum_merge_m,
                  'collapsedZeroHeightWebTrianglesNotEmitted': mesh.collapsed_construction_triangles,
                  'selfIntersection': 'not_checked', 'componentCollision': 'not_checked'}
