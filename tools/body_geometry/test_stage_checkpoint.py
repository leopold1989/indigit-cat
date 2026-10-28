"""Checkpoint selection must reject incomplete/wrong native writer outputs."""
from pathlib import Path
import tempfile,unittest
from .stage_checkpoint import materialize


class CheckpointTests(unittest.TestCase):
    def setup_case(self,root):
        case=root/'raw';poly=case/'46/polyMesh';poly.mkdir(parents=True)
        (case/'constant/triSurface').mkdir(parents=True);(case/'system').mkdir()
        (case/'constant/triSurface/shape.stl').write_text('source geometry unchanged')
        for name,body in {'points':'4((0 0 0)(1 0 0)(0 1 0)(0 0 1))','faces':'4(3(0 2 1)3(0 1 3)3(0 3 2)3(1 2 3))',
                          'owner':'4(0 0 0 0)','neighbour':'0()','boundary':'1(body { type wall; nFaces 4; startFace 0; })',
                          'cellLevel':'1(4)','pointLevel':'4(4 4 4 4)'}.items():
            (poly/name).write_text('FoamFile { version 2.0; format ascii; class labelList; object '+name+'; }\n'+body)
        log=root/'stage.log';log.write_text('Refined mesh : cells:1 faces:4 points:4\nWriting mesh to time 46\nEnd\n')
        return case,log

    def test_final_snapshot_relocated_without_payload_or_history_mix(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root=Path(temp);case,log=self.setup_case(root);dest=root/'restart'
            receipt=materialize(case,log,dest)
            self.assertEqual(receipt['sourceFinalTime'],'46');self.assertFalse((dest/'46').exists())
            for name in ('points','faces','owner','neighbour','boundary','cellLevel','pointLevel'):
                self.assertEqual((case/'46/polyMesh'/name).read_bytes(),(dest/'constant/polyMesh'/name).read_bytes())
            self.assertTrue((case/'46').exists())

    def test_missing_level_or_unfinished_run_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root=Path(temp);case,log=self.setup_case(root)
            log.write_text(log.read_text().replace('End','interrupted'))
            with self.assertRaisesRegex(ValueError,'did not finish'):materialize(case,log,root/'restart')
            log.write_text('Refined mesh : cells:1 faces:4 points:4\nWriting mesh to time 46\nEnd\n')
            (case/'46/polyMesh/pointLevel').unlink()
            with self.assertRaisesRegex(ValueError,'not complete'):materialize(case,log,root/'restart')

    def test_native_dimensions_must_match_before_copy(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root=Path(temp);case,log=self.setup_case(root)
            log.write_text(log.read_text().replace('cells:1','cells:2'))
            with self.assertRaisesRegex(ValueError,'dimensions mismatch'):materialize(case,log,root/'restart')

if __name__=='__main__':unittest.main()
