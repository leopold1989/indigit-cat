"""Software admission tests; all observation fixtures are self-written, assumed.

Pinned identities are facts transcribed from DES-026-sources, not observations.
"""

import copy
import hashlib
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock


AHMED_REV = "02688c727cdb8dc8678e28abc6bbbb7e93c5fa15"
DRIVAER_REV = "5d448b209bf654503c64ce7261c34fa125f46392"
REFERENCE_HASH = "ff4439f3d49ae8bedad6f9407c2ae269b01cfcc9496e2189db127b8908da6660"
# These seven identities are independently transcribed from the source appendix.
PINNED = [
    ("ahmedml", AHMED_REV, "run_1", "constant-area", "1cd9613af910c763bd8cd50fc4573454c1d8c7977148bbf0b972f6619aba1723", None, "CC-BY-SA-4.0", f"https://huggingface.co/datasets/neashton/ahmedml/raw/{AHMED_REV}/run_1/force_mom_1.csv"),
    ("ahmedml", AHMED_REV, "run_1", "variable-area", "3fe2f52dd0e2b7ee6734768665b12a5a8652dba936a70259817149f1f479fbf2", None, "CC-BY-SA-4.0", f"https://huggingface.co/datasets/neashton/ahmedml/raw/{AHMED_REV}/run_1/force_mom_varref_1.csv"),
    ("drivaerml", DRIVAER_REV, "run_1", "variable-reference", "0c03f93dde4cd8caa310ece063e2e56a0a03b53a8fbed9f3adeef50f5400c71f", REFERENCE_HASH, "CC-BY-SA-4.0", f"https://huggingface.co/datasets/neashton/drivaerml/raw/{DRIVAER_REV}/run_1/force_mom_1.csv"),
    ("drivaerml", DRIVAER_REV, "run_1", "constant-reference", "5fcc20a839f614e0113633a976d473ef91b0764a90bf54ea97666bb5ab369cee", REFERENCE_HASH, "CC-BY-SA-4.0", f"https://huggingface.co/datasets/neashton/drivaerml/raw/{DRIVAER_REV}/run_1/force_mom_constref_1.csv"),
    ("lboro", "10.17028/rd.lboro.12881213.v1;file=24605960", "ESTATEBACK", "published-force-and-coefficients", "1b0fa036f1eaaa242873fbc68ae907654a99c82e0286017999f99da4cfbad8ec", None, "CC-BY-NC-4.0", "https://ndownloader.figshare.com/files/24605960"),
    ("lboro", "10.17028/rd.lboro.12881213.v1;file=24605960", "FASTBACK", "published-force-and-coefficients", "0829a906e1dc3efe5b7b1b806f16d226113e17829954af90c6cc13167a4de87a", None, "CC-BY-NC-4.0", "https://ndownloader.figshare.com/files/24605960"),
    ("lboro", "10.17028/rd.lboro.12881213.v1;file=24605960", "NOTCHBACK", "published-force-and-coefficients", "d01becd6ea95e52ff4195358384221e11846ddfcad206cd3d8628fdcee645ff1", None, "CC-BY-NC-4.0", "https://ndownloader.figshare.com/files/24605960"),
]
IDENTITY_FIELDS = ("dataset", "revision", "case_id", "normalization", "coefficients_sha256", "reference_sha256", "license_id", "source_url")


def metadata(index=0):
    result = dict(zip(IDENTITY_FIELDS, PINNED[index]))
    result.update(schema="cfd-source-1", configuration_id=None,
                  provenance="measured" if result["dataset"] == "lboro" else "estimated",
                  source_frame_description=None, source_frame_reference=None)
    return result


def encoded(value):
    return json.dumps(value).encode("utf-8")


class ExtractionInputTests(unittest.TestCase):
    def setUp(self):
        self.extract = importlib.import_module("tools.cfd.dataset_extract")

    def test_metadata_rejects_wrong_provenance(self):
        for index, provenance in ((2, "measured"), (0, "official_spec")):
            value = metadata(index)
            value["provenance"] = provenance
            with self.subTest(index=index), self.assertRaisesRegex(self.extract.ExtractionError, "provenance"):
                self.extract.load_source_metadata(encoded(value), value["dataset"])
        value = metadata(4)
        self.assertEqual(self.extract.load_source_metadata(encoded(value), "lboro"), value)
        for field in ("validated", "scientificState"):
            with self.subTest(field=field), self.assertRaises(self.extract.ExtractionError):
                self.extract.load_source_metadata(encoded(dict(value, **{field: "validated"})), "lboro")

    def test_metadata_strict_fields_types_and_pairing(self):
        changes = {"schema": "wrong", "dataset": "lboro", "revision": " ", "case_id": 1,
                   "configuration_id": False, "source_url": "http://example.test/x", "license_id": "MIT",
                   "normalization": "variable-reference", "coefficients_sha256": "g" * 64,
                   "reference_sha256": "a" * 64, "source_frame_description": "body axes",
                   "source_frame_reference": "https://example.test/axes"}
        for field, value in changes.items():
            with self.subTest(field=field), self.assertRaisesRegex(self.extract.ExtractionError, field.split("_")[0]):
                self.extract.load_source_metadata(encoded(dict(metadata(), **{field: value})), "ahmedml")
        for field in metadata():
            value = metadata()
            del value[field]
            with self.subTest(missing=field), self.assertRaises(self.extract.ExtractionError):
                self.extract.load_source_metadata(encoded(value), "ahmedml")
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.load_source_metadata(encoded(metadata()), "unknown")
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.load_source_metadata(encoded(dict(metadata(2), reference_sha256=None)), "drivaerml")

    def test_metadata_accepts_bom_and_declared_frame(self):
        value = dict(metadata(), configuration_id="synthetic-assumed", source_frame_description="declared axes",
                     source_frame_reference="https://example.test/axes")
        self.assertEqual(self.extract.load_source_metadata(b"\xef\xbb\xbf" + encoded(value), "ahmedml"), value)

    def test_input_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "assumed.txt"
            path.write_bytes(b"1234")
            self.assertEqual(self.extract.read_bounded(path, 4), b"1234")
            with self.assertRaises(self.extract.ExtractionError):
                self.extract.read_bounded(path, 3)
        raw = encoded(metadata())
        self.assertEqual(self.extract.load_source_metadata(raw + b" " * (65536 - len(raw)), "ahmedml"), metadata())
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.load_source_metadata(raw + b" " * (65537 - len(raw)), "ahmedml")
        # Exactly one MiB, 64 columns, each physical line below 16 KiB.
        headers = tuple(f"n{i}" for i in range(64))
        header = (",".join(headers) + "\n").encode()
        row = (",".join("1" for _ in headers) + "\n").encode()
        raw = header + row * 8190
        raw = raw[:-1] + b" " * (1048576 - len(raw)) + b"\n"
        self.assertEqual(len(raw), 1048576)
        self.assertEqual(len(self.extract.read_csv_rows(raw, headers)), 8190)
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.read_csv_rows(raw + b"\n", headers)
        self.assertEqual(len(self.extract.read_csv_rows(b"n\n" + b"1\n" * 10000, ("n",))), 10000)
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.read_csv_rows(b"n\n" + b"1\n" * 10001, ("n",))
        self.assertEqual(self.extract.read_csv_rows(b"n\n1" + b" " * 16383, ("n",))[0]["n"].strip(), "1")
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.read_csv_rows(b"n\n1" + b" " * 16384, ("n",))
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.read_csv_rows((",".join(f"n{i}" for i in range(65)) + "\n").encode(), tuple(f"n{i}" for i in range(65)))

    def test_duplicate_keys_headers(self):
        with self.assertRaisesRegex(self.extract.ExtractionError, "schema"):
            self.extract.load_source_metadata(b'{"schema":"cfd-source-1","schema":"cfd-source-1"}', "ahmedml")
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.read_csv_rows(b"cd, cd\n1,2\n", ("cd", "cl"))

    def test_json_invalid_inputs(self):
        for raw in (b"", b"\x00", b"\xff", b"[]", b"null", b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}', b'{"x":1,}'):
            with self.subTest(raw=raw), self.assertRaises(self.extract.ExtractionError):
                self.extract.load_source_metadata(raw, "ahmedml")

    def test_json_parser_resource_errors_are_input_errors(self):
        for raw in (b'{"configuration_id":' + b"[" * 1100 + b"0" + b"]" * 1100 + b"}",
                    b'{"configuration_id":' + b"9" * 5000 + b"}"):
            with self.subTest(length=len(raw)), self.assertRaises(self.extract.ExtractionError):
                self.extract.load_source_metadata(raw, "ahmedml")

    def test_physical_line_budget_counts_utf8_and_terminators(self):
        raw = b"PIV Plane\n" + ("\u4e2d" * 5461 + "x").encode("utf-8")
        self.assertEqual(len(self.extract.read_csv_rows(raw, ("PIV Plane",))), 1)
        for suffix in (b"x", b"\n", b"\r\n"):
            with self.subTest(suffix=suffix), self.assertRaises(self.extract.ExtractionError):
                self.extract.read_csv_rows(raw + suffix, ("PIV Plane",))

    def test_physical_first_line_budget_includes_bom(self):
        header = b"\xef\xbb\xbf" + b" " * 16379 + b"n\n"
        self.assertEqual(len(header), 16384)
        self.assertEqual(self.extract.read_csv_rows(header + b"1\n", ("n",)), [{"n": "1"}])
        oversized_header = b" " + header[3:]
        oversized_header = b"\xef\xbb\xbf" + oversized_header
        self.assertEqual(len(oversized_header), 16385)
        with self.assertRaisesRegex(self.extract.ExtractionError, "line 1"):
            self.extract.read_csv_rows(oversized_header + b"1\n", ("n",))

    def test_csv_invalid_numeric(self):
        for cell in (b"", b" ", b"NaN", b"nan", b"Inf", b"-Infinity", b"1e999", b"bad", b"1\x00"):
            with self.subTest(cell=cell), self.assertRaisesRegex(self.extract.ExtractionError, "(row|line|NUL)"):
                self.extract.read_csv_rows(b"cd,cl\n1," + cell + b"\n", ("cd", "cl"))

    def test_multiline_cell_rejected(self):
        for raw in (b'cd,cl\n"1\n2",3\n', b'cd,cl\n1,"2\r3"\n'):
            with self.subTest(raw=raw), self.assertRaises(self.extract.ExtractionError):
                self.extract.read_csv_rows(raw, ("cd", "cl"))

    def test_csv_strict_header_width_and_presence(self):
        for raw in (b"", b"cd,cl\n", b"cd,other\n1,2\n", b"cd\n1\n", b"cd,cl\n1\n", b"cd,cl\n1,2,3\n", b"cd,cl\n\n", b"cd,cl\n1,2\n\n", b'cd,cl\n"1,2\n', b"\xff"):
            with self.subTest(raw=raw), self.assertRaises(self.extract.ExtractionError):
                self.extract.read_csv_rows(raw, ("cd", "cl"))

    def test_csv_preserves_cells_and_handles_bom_crlf(self):
        raw = b'\xef\xbb\xbf cd , cl\r\n"1", 2.50\r\n-3e-2,4\r\n'
        self.assertEqual(self.extract.read_csv_rows(raw, ("cd", "cl")), [{"cd": "1", "cl": " 2.50"}, {"cd": "-3e-2", "cl": "4"}])

    def test_csv_leaves_semantic_text_for_adapters(self):
        self.assertEqual(self.extract.read_csv_rows(b"PIV Plane,Drag\nx/D = 0.5,1\n", ("PIV Plane", "Drag"))[0]["PIV Plane"], "x/D = 0.5")
        self.assertEqual(self.extract.read_csv_rows(b"forcesCoR,forcesCoRRef\n(1 2 3),(4 5 6)\n", ("forcesCoR", "forcesCoRRef"))[0]["forcesCoR"], "(1 2 3)")

    def test_registry_matches_all_seven_pinned_identities_and_raw_hash(self):
        registry, digest = self.extract.load_registry()
        self.assertEqual(registry["schema"], "cfd-source-registry-1")
        actual = {tuple(entry[field] for field in IDENTITY_FIELDS) for entry in registry["sources"]}
        self.assertEqual(actual, set(PINNED))
        raw = Path(self.extract.__file__).with_name("dataset_registry.json").read_bytes()
        self.assertEqual(digest, hashlib.sha256(raw).hexdigest())

    def test_registry_rejects_corruption(self):
        registry, _ = self.extract.load_registry()
        invalid = [b"{}", b'{"schema":1,"schema":2}', b" " * 65537]
        for changes in ({"schema": "wrong"}, {"extra": True}, {"sources": registry["sources"][:-1]}, {"sources": registry["sources"] + [registry["sources"][0]]}):
            invalid.append(encoded(dict(registry, **changes)))
        for field, value in (("coefficients_sha256", "bad"), ("reference_sha256", None), ("dataset", "unknown"), ("source_url", "http://example.test")):
            changed = copy.deepcopy(registry)
            changed["sources"][2][field] = value
            invalid.append(encoded(changed))
        changed = copy.deepcopy(registry)
        changed["sources"][1] = changed["sources"][0]
        invalid.append(encoded(changed))
        for raw in invalid:
            with self.subTest(raw=raw[:40]), mock.patch.object(self.extract, "read_bounded", return_value=raw), self.assertRaises(self.extract.ExtractionError):
                self.extract.load_registry()

    def test_registry_accepts_exact_limit_and_hashes_consumed_bytes(self):
        registry, _ = self.extract.load_registry()
        raw = b"\xef\xbb\xbf" + encoded(registry)
        raw += b" " * (65536 - len(raw))
        with mock.patch.object(self.extract, "read_bounded", return_value=raw):
            actual, digest = self.extract.load_registry()
        self.assertEqual(actual, registry)
        self.assertEqual(digest, hashlib.sha256(raw).hexdigest())

    def test_source_binding_rejects_malformed_dataset_type(self):
        registry, _ = self.extract.load_registry()
        with self.assertRaisesRegex(self.extract.ExtractionError, "dataset"):
            self.extract.verify_source_binding(dict(metadata(), dataset=[]), b"assumed", None, registry)

    def test_source_binding_checks_actual_bytes_and_every_identity_field(self):
        registry, _ = self.extract.load_registry()
        # In-process synthetic registration only; no production bypass.
        coefficients = b"cd,cl\n0.5,0.25\n"
        registry["sources"][0]["coefficients_sha256"] = hashlib.sha256(coefficients).hexdigest()
        value = dict(metadata(), coefficients_sha256=hashlib.sha256(coefficients).hexdigest())
        self.assertIsNone(self.extract.verify_source_binding(value, coefficients, None, registry))
        for field in IDENTITY_FIELDS:
            changed = dict(value, **{field: "unknown"})
            with self.subTest(field=field), self.assertRaises(self.extract.ExtractionError):
                self.extract.verify_source_binding(changed, coefficients, None, registry)
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.verify_source_binding(value, coefficients + b"\n", None, registry)
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.verify_source_binding(value, coefficients, b"unexpected", registry)
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.verify_source_binding(value, coefficients, None, self.extract.load_registry()[0])

    def test_reference_binding_and_normalization_mix_rejected(self):
        registry, _ = self.extract.load_registry()
        coefficients, reference = b"assumed coefficients", b"\xef\xbb\xbfassumed reference\r\n"
        entry = registry["sources"][3]
        entry["coefficients_sha256"] = hashlib.sha256(coefficients).hexdigest()
        entry["reference_sha256"] = hashlib.sha256(reference).hexdigest()
        value = dict(metadata(3), coefficients_sha256=entry["coefficients_sha256"], reference_sha256=entry["reference_sha256"])
        self.assertIsNone(self.extract.verify_source_binding(value, coefficients, reference, registry))
        for wrong_reference in (None, reference[3:], reference + b"\n"):
            with self.subTest(reference=wrong_reference), self.assertRaises(self.extract.ExtractionError):
                self.extract.verify_source_binding(value, coefficients, wrong_reference, registry)
        with self.assertRaises(self.extract.ExtractionError):
            self.extract.verify_source_binding(dict(value, normalization="variable-reference"), coefficients, reference, registry)


if __name__ == "__main__":
    unittest.main()
