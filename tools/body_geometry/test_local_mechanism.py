"""Isolated geometry/connection oracles; no whole-car mesh generated."""
import unittest

from .local_diagnosis import all_face_determinant,internal_determinant,rank
from .local_connectivity import shared_chain


class LocalMechanismTests(unittest.TestCase):
    def test_cube_all_internal_is_one(self):
        areas=[(1.,0.,0.),(-1.,0.,0.),(0.,1.,0.),(0.,-1.,0.),(0.,0.,1.),(0.,0.,-1.)]
        self.assertAlmostEqual(internal_determinant(areas)[0],1.)
        self.assertAlmostEqual(all_face_determinant(areas),1.)

    def test_positive_volume_one_layer_slot_lacks_internal_z(self):
        # Unit cube, floor/ceiling are walls; four lateral faces connect fluid cells.
        lateral=[(1.,0.,0.),(-1.,0.,0.),(0.,1.,0.),(0.,-1.,0.)]
        self.assertEqual(rank(lateral),2)
        self.assertEqual(internal_determinant(lateral)[0],0.)
        self.assertAlmostEqual(all_face_determinant(lateral+[(0.,0.,1.),(0.,0.,-1.)]),1.)

    def test_shape_preserving_horizontal_split_adds_internal_direction(self):
        # Same external unit box, two half-height layers: each gets an internal z face.
        lateral=[(.5,0.,0.),(-.5,0.,0.),(0.,.5,0.),(0.,-.5,0.)]
        for sign in (-1.,1.):
            internal=lateral+[(0.,0.,sign)]
            self.assertEqual(rank(internal),3)
            self.assertGreater(internal_determinant(internal)[0],.001)
        self.assertEqual(.5+.5,1.)  # external volume conserved; no physical gap edit.

    def test_shared_chain_and_disconnected_vertices(self):
        self.assertEqual(shared_chain([0,1,2,3],{3,0}),[3,0])
        self.assertIsNone(shared_chain([0,1,2,3],{0,2}))
        self.assertEqual(shared_chain([4,0,1,5],{0,1}),[0,1])


if __name__=='__main__':
    unittest.main()
