"""Identity mapping oracles independent of real vehicle samples."""
import unittest
from .real_split_support import canonical_face,signature


class RealSplitIdentityTests(unittest.TestCase):
    def test_face_cycle_and_reversal_identity(self):
        p=[(0.,0.,0.),(1.,0.,0.),(1.,1.,0.),(0.,1.,0.)]
        self.assertEqual(canonical_face(p),canonical_face(p[2:]+p[:2]))
        self.assertEqual(canonical_face(p),canonical_face(list(reversed(p))))

    def test_same_vertex_set_different_face_walk_rejected(self):
        p=[(0.,0.,0.),(1.,0.,0.),(1.,1.,0.),(0.,1.,0.)]
        self.assertNotEqual(canonical_face(p),canonical_face([p[i] for i in (0,2,1,3)]))

    def test_cell_signature_invariant_to_face_and_vertex_numbering(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,0.,1.)]
        f=[[0,2,1],[0,1,3],[0,3,2],[1,2,3]]
        other=[list(reversed(row)) for row in reversed(f)]
        self.assertEqual(signature(p,f,range(4)),signature(p,other,range(4)))
        p2=p.copy();p2[3]=(0.,0.,1.01)
        self.assertNotEqual(signature(p,f,range(4)),signature(p2,f,range(4)))


if __name__=='__main__':unittest.main()
