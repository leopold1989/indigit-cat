"""Analytic geometry oracles, independent of the authored vehicle samples."""
import math
import unittest

from .intersections import Node
from .static_clearance import nearest, segment_pair, triangle_distance, winding
import time


class StaticClearanceTests(unittest.TestCase):
    def test_parallel_faces_and_crossed_edges(self):
        a = [(0., 0., 0.), (2., 0., 0.), (0., 2., 0.)]
        b = [(x, y, z+3.) for x, y, z in a]
        distance, points = triangle_distance(a, b)
        self.assertAlmostEqual(distance, 3.)
        self.assertAlmostEqual(math.dist(*points), 3.)
        p, q = segment_pair((-1., 0., 0.), (1., 0., 0.), (0., -1., 2.), (0., 1., 2.))
        self.assertEqual(p, (0., 0., 0.))
        self.assertEqual(q, (0., 0., 2.))

    def test_face_through_face(self):
        a = [(0., 0., 0.), (2., 0., 0.), (0., 2., 0.)]
        b = [(.5, .5, -1.), (.5, .5, 1.), (1., 1., 1.)]
        self.assertEqual(triangle_distance(a, b), (0., None))

    def test_closed_tetra_winding(self):
        a, b, c, d = (0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)
        triangles = [[a, c, b], [a, b, d], [a, d, c], [b, c, d]]
        self.assertEqual(winding((.1, .1, .1), triangles)['classification'], 'inside')
        self.assertEqual(winding((2., .1, .1), triangles)['classification'], 'outside')
        self.assertAlmostEqual(abs(winding((.1, .1, .1), triangles)['signedWinding']), 1.)

    def test_bvh_distance_matches_exhaustive(self):
        triangles = [[(float(i), 0., 0.), (i+.3, .2, 0.), (float(i), .4, 0.)] for i in range(18)]
        triangles += [[(float(i)+.1, 0., 2.), (i+.4, .2, 2.), (float(i)+.1, .4, 2.)] for i in range(18)]
        boxes = [(tuple(min(p[k] for p in t) for k in range(3)), tuple(max(p[k] for p in t) for k in range(3))) for t in triangles]
        result = nearest(Node(list(range(18)), boxes), Node(list(range(18, 36)), boxes), triangles, [0, time.monotonic()+10])
        exhaustive = min(triangle_distance(a, b)[0] for a in triangles[:18] for b in triangles[18:])
        self.assertAlmostEqual(result['minimumBoundaryDistance_m'], exhaustive)


if __name__ == '__main__':
    unittest.main()
