"""Analytic cut-plane oracles for the isolated diagnostic contact construction."""
import unittest

from .fixed_ground import clip, polygon_triangles, signed_area_xy


class FixedGroundTests(unittest.TestCase):
    def test_preserves_upper_triangle_exactly(self):
        triangle=[(1.,2.,3.),(2.,3.,4.),(3.,1.,5.)]
        self.assertEqual(clip(triangle,1.),triangle)
        self.assertEqual(clip(triangle,6.),[])

    def test_known_triangle_plane_cut(self):
        tri=[(0.,0.,0.),(2.,0.,2.),(0.,2.,2.)]
        self.assertEqual(clip(tri,1.),[(1.,0.,1.),(2.,0.,2.),(0.,2.,2.),(0.,1.,1.)])
        self.assertAlmostEqual(signed_area_xy(clip(tri,1.)),1.5)

    def test_opposite_shared_edge_has_same_intersection(self):
        a=clip([(0.,0.,0.),(2.,0.,2.),(0.,2.,2.)],1.)
        b=clip([(2.,0.,2.),(0.,0.,0.),(2.,-2.,2.)],1.)
        self.assertIn((1.,0.,1.),a)
        self.assertIn((1.,0.,1.),b)

    def test_quad_retriangulation_preserves_known_area(self):
        points=[(0.,0.,1.),(3.,0.,1.),(3.,1.,1.),(0.,2.,1.)]
        triangles=polygon_triangles(points)
        self.assertEqual(len(triangles),2)
        self.assertAlmostEqual(sum(signed_area_xy([points[i] for i in tri]) for tri in triangles),4.5)


if __name__=='__main__':
    unittest.main()
