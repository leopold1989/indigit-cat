import unittest
from .engineering import Mesh
from .package import inspect
from .panel_repair import panel,polygon_area,incircle


class PanelRepairTests(unittest.TestCase):
    def test_empty_circle_oracle_and_orientation(self):
        a,b,c=(0.,0.),(1.,0.),(0.,1.)
        self.assertGreater(incircle(a,b,c,(.2,.2)),0)
        self.assertLess(incircle(a,b,c,(2.,2.)),0)
        self.assertGreater(incircle(c,b,a,(.2,.2)),0)

    def test_rectangle_two_holes_area_and_boundary_retention(self):
        mesh=Mesh()
        ring=lambda p:[mesh.vertex((x,1.,z)) for x,z in p]
        outer=ring([(0,0),(1,0),(2,0),(3,0),(4,0),(4,3),(0,3)])
        holes=[ring([(x,1),(x+1,1),(x+1,2),(x,2)]) for x in (.5,2.5)]
        protected=set(outer+sum(holes,[]))
        r=panel(mesh,outer,holes,'left')
        self.assertAlmostEqual(r['projectedAreaActual_m2'],10.)
        self.assertAlmostEqual(inspect(mesh.vertices,mesh.faces)['surfaceArea_m2'],10.)
        self.assertTrue(protected.issubset({i for _,ids in mesh.faces for i in ids}))
        self.assertEqual(inspect(mesh.vertices,mesh.faces)['degenerateTriangles'],0)

    def test_outside_hole_rejected(self):
        mesh=Mesh()
        ring=lambda p:[mesh.vertex((x,1.,z)) for x,z in p]
        outer=ring([(0,0),(4,0),(4,3),(0,3)])
        hole=ring([(5,1),(6,1),(6,2),(5,2)])
        with self.assertRaisesRegex(ValueError,'outside'):
            panel(mesh,outer,[hole],'left')


if __name__=='__main__':unittest.main()
