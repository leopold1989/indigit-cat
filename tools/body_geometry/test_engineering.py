"""Independent planar/volume/intersection oracles for DES-044 algorithms."""
import unittest
from .engineering import Mesh
from .intersections import triangle_overlap
from .package import inspect


class EngineeringTests(unittest.TestCase):
    def test_distance_weld_across_quantization_bin_boundary(self):
        mesh = Mesh()
        a = mesh.vertex((.49e-9, 0, 0))
        b = mesh.vertex((.51e-9, 0, 0))
        self.assertEqual(a, b)
        self.assertNotEqual(a, mesh.vertex((2e-9, 0, 0)))
        self.assertLessEqual(mesh.maximum_merge_m, 1e-9)

    def test_closed_tetrahedron_outward_volume_and_open_rejection(self):
        mesh = Mesh()
        mesh.vertices = [(0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)]
        mesh.faces = [('tetra', ids) for ids in ((0, 1, 2), (0, 1, 3), (0, 3, 2), (1, 2, 3))]
        report = mesh.orient()
        self.assertAlmostEqual(report['physicalComponents'][0]['signedVolume_m3'], 1/6)
        self.assertEqual(inspect(mesh.vertices, mesh.faces)['sameDirectionSharedEdges'], 0)
        mesh.faces.pop()
        with self.assertRaisesRegex(ValueError, 'nonclosed'):
            mesh.orient()

    def test_panel_keeps_two_window_holes_and_known_area(self):
        mesh = Mesh()
        ring = lambda points: [mesh.vertex((x, 1., z)) for x, z in points]
        outer = ring([(0, 0), (4, 0), (4, 3), (0, 3)])
        holes = [ring([(x, 1), (x+1, 1), (x+1, 2), (x, 2)]) for x in (.5, 2.5)]
        mesh.cabin_panel(outer, holes, 'left')
        report = inspect(mesh.vertices, mesh.faces)
        self.assertAlmostEqual(report['surfaceArea_m2'], 10.)
        self.assertEqual(report['degenerateTriangles'], 0)
        outside = ring([(5, 1), (6, 1), (6, 2), (5, 2)])
        with self.assertRaisesRegex(ValueError, 'outside'):
            mesh.cabin_panel(outer, [outside], 'left')

    def test_intersections_crossing_separated_coplanar_and_reversed(self):
        a = [(0., 0., 0.), (2., 0., 0.), (0., 2., 0.)]
        crossed = [(.2, .2, -1.), (.2, .2, 1.), (.8, .8, 0.)]
        separated = [(x, y, 2.) for x, y, _ in a]
        nested = [(.2, .2, 0.), (.5, .2, 0.), (.2, .5, 0.)]
        far = [(x+4, y, z) for x, y, z in nested]
        self.assertTrue(triangle_overlap(a, crossed))
        self.assertFalse(triangle_overlap(a, separated))
        self.assertTrue(triangle_overlap(a, nested))
        self.assertTrue(triangle_overlap(a, list(reversed(nested))))
        self.assertFalse(triangle_overlap(a, far))


if __name__ == '__main__':
    unittest.main()
