"""Topology, full-wrench parsing and fail-closed CFD collection tests."""
from collections import Counter
import importlib
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class CFDTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.simulation_data.cfd"),
                             "CFD implementation missing")
        self.c = importlib.import_module("tools.simulation_data.cfd")

    def test_closed_mesh_has_positive_blocks_and_outward_faces(self):
        mesh = self.c.mesh_description(.15, 1.2, 1.)
        self.assertEqual(len(mesh["blocks"]), 26)
        self.assertEqual(mesh["cells"], 15132)
        counts = Counter()
        vertices = mesh["vertices"]
        for block in mesh["blocks"]:
            ids = block["vertices"]
            a, b, d, e = (vertices[ids[i]] for i in (0,1,3,4))
            self.assertGreater((b[0]-a[0])*(d[1]-a[1])*(e[2]-a[2]), 0)
            center = [sum(vertices[j][axis] for j in ids)/8 for axis in range(3)]
            for face in self.c.block_faces(ids):
                counts[tuple(sorted(face))] += 1
                p,q,r = (vertices[j] for j in face[:3])
                u,v = ([q[i]-p[i] for i in range(3)], [r[i]-p[i] for i in range(3)])
                normal = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]
                self.assertGreater(sum(normal[i]*(p[i]-center[i]) for i in range(3)), 0)
        boundary = [tuple(sorted(f)) for faces in mesh["boundary"].values() for f in faces]
        self.assertEqual(set(boundary), {f for f,n in counts.items() if n == 1})
        self.assertEqual(len(boundary), len(set(boundary)))
        self.assertEqual(len(mesh["boundary"]["body"]), 6)

    def test_case_rejects_wrong_domain_or_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/"case"
            with self.assertRaises(ValueError):
                self.c.make_case(root, -10, 0, .15, 1.2, 1.)
            self.assertFalse(root.exists())
            self.c.make_case(root, 20, 5, .15, 1.2, 1.)
            with self.assertRaises(FileExistsError):
                self.c.make_case(root, 20, 5, .15, 1.2, 1.)

    def test_legacy_forces_add_pressure_viscous_and_porous(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"forces.dat"
            path.write_text("# force and moment\n1 ((-10 2 3) (-1 0 1) (0 0 0)) ((4 5 6) (1 2 3) (0 0 0))\n", encoding="ascii")
            self.assertEqual(self.c.parse_forces(path), [[1., -11., 2., 4., 5., 7., 9.]])

    def test_invalid_or_empty_force_history_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"forces.dat"
            for text in ("# empty\n", "1 ((nan 2 3))\n", "1 2 3\n"):
                path.write_text(text, encoding="ascii")
                with self.assertRaises(ValueError):
                    self.c.parse_forces(path)

    def test_field_parser_preserves_vectors_and_rejects_bad_counts(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"U"
            path.write_text("internalField nonuniform List<vector>\n2\n(\n(-1 2 3)\n(-2 4 6)\n);", encoding="ascii")
            self.assertEqual(self.c.read_internal_field(path, 3, 2), [(-1.,2.,3.),(-2.,4.,6.)])
            with self.assertRaises(ValueError):
                self.c.read_internal_field(path, 3, 3)

    def test_missing_solver_receipt_cannot_produce_complete(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/"case"
            self.c.make_case(root, 20, 5, .15, 1.2, 1.)
            with self.assertRaises(ValueError):
                self.c.collect_case(root)
            self.assertFalse((root/"COMPLETE").exists())

    def test_wsl_path_does_not_decode_windows_diagnostics_as_utf8(self):
        # Windows WSL diagnostic stderr can be UTF16; Linux wslpath stdout is UTF8.
        raw = SimpleNamespace(stdout=b"/mnt/c/work/case\n", stderr="WSL warning".encode("utf-16"))
        with patch.object(self.c.subprocess, "run", return_value=raw) as command:
            self.assertEqual(self.c.wsl_path(Path("case")), "/mnt/c/work/case")
        self.assertNotIn("encoding", command.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
