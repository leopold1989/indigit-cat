"""Semantic baseline gate oracles; these fixtures are not CFD evidence."""
from pathlib import Path
import tempfile
import unittest
from .stage_compare import gate,summary


class StageGateTests(unittest.TestCase):
    def fixture(self,root,name):
        case=root/name;poly=case/'constant/polyMesh';poly.mkdir(parents=True)
        def put(name,body):
            (poly/name).write_text('FoamFile { version 2.0; format ascii; class labelList; object '+name+'; }\n'+body,encoding='utf-8')
        put('points','4((0 0 0)(1 0 0)(0 1 0)(0 0 1))')
        put('faces','4(3(0 2 1)3(0 1 3)3(0 3 2)3(1 2 3))')
        put('owner','4(0 0 0 0)');put('neighbour','0()')
        put('boundary','1(body { type wall; nFaces 4; startFace 0; })')
        log=root/(name+'.log');log.write_text('Mesh stats\n    cells: 1\nNumber of regions: 1 (OK).\nMesh OK.\n')
        return case,log

    def test_identical_mesh_different_header_reproduces(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root=Path(temp);a,al=self.fixture(root,'old');b,bl=self.fixture(root,'new')
            p=b/'constant/polyMesh/owner';p.write_text(p.read_text().replace('version 2.0','version 2.0; location "other"'))
            self.assertTrue(gate(a,b,al,bl)['passed'])

    def test_geometry_movement_and_connectivity_change_stop_gate(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root=Path(temp);a,al=self.fixture(root,'old');b,bl=self.fixture(root,'new')
            p=b/'constant/polyMesh/points';p.write_text(p.read_text().replace('(1 0 0)','(1.000001 0 0)'))
            self.assertFalse(gate(a,b,al,bl)['passed'])
            p.write_text(p.read_text().replace('(1.000001 0 0)','(1 0 0)'))
            p=b/'constant/polyMesh/faces';p.write_text(p.read_text().replace('3(0 2 1)','3(0 1 2)'))
            self.assertFalse(gate(a,b,al,bl)['passed'])

    def test_exit_zero_body_failure_is_preserved(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            log=Path(temp)/'check.log'
            log.write_text('Mesh stats\n    cells: 515276\nNumber of regions: 1 (OK).\nNumber of identical duplicate faces (baffle faces): 4\nFailed 3 mesh checks.\n')
            result=summary(log)
            self.assertEqual(result['cells'],515276);self.assertEqual(result['failedChecks'],3)
            self.assertEqual(result['bafflePairs'],4);self.assertFalse(result['meshOK'])

if __name__=='__main__':unittest.main()
