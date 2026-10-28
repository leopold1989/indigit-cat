import unittest

from .mesh_audit import hit_triangle,trace_witness


class MeshAuditTests(unittest.TestCase):
    def test_triangle_hit_and_parallel_miss(self):
        tri=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.))
        self.assertAlmostEqual(hit_triangle((.2,.2,-1.),(.2,.2,1.),tri),.5)
        self.assertIsNone(hit_triangle((2.,2.,-1.),(2.,2.,1.),tri))
        self.assertIsNone(hit_triangle((.2,.2,1.),(.5,.5,1.),tri))

    def fixture(self):
        points=[(i/4,y,z) for i in range(5) for y,z in ((0.,0.),(1.,0.),(1.,1.),(0.,1.))]
        faces=[[4*i+k for k in range(4)] for i in range(5)]
        # Internal faces first, as in OpenFOAM owner/neighbour files.
        return points,faces[1:4]+[faces[0],faces[4]],[0,1,2,0,3],[1,2,3],{3:'body',4:'wheel_FL'},[5]*4

    def test_four_analytic_cells_across_unit_gap(self):
        data=self.fixture()
        result=trace_witness(*data,(0.,.37,.43),(1.,.37,.43),'wheel_FL')
        self.assertEqual(result['status'],'target_met')
        self.assertEqual(result['fluidCellCount'],4)
        self.assertAlmostEqual(result['meshFluidGapOnLine_m'],1.)
        self.assertEqual([x['cell0'] for x in result['fluidCellIntervals']],[0,1,2,3])

    def test_missing_cell_face_is_unknown(self):
        points,faces,owner,neighbor,patch,levels=self.fixture()
        faces[1]=[0,1,2]  # Missing the crossing at x=.5.
        result=trace_witness(points,faces,owner,neighbor,patch,levels,(0.,.37,.43),(1.,.37,.43),'wheel_FL')
        self.assertEqual(result['status'],'unknown')


if __name__=='__main__':
    unittest.main()
