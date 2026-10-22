"""Software admission tests; all observation fixtures are self-written, assumed.

Pinned identities are facts transcribed from DES-026-sources, not observations.
"""

import copy
import contextlib
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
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


class DatasetAdapterTests(unittest.TestCase):
    # Self-written assumed observations; never third-party source rows.
    AHMED = b"\xef\xbb\xbfcd, cl\r\n0.5,-0.25\r\n"
    DRIVAER = b"Cd,Cl,Clf,Clr,Cs\n0.4,0.2,0.1,0.1,-0.3\n"
    CONSTREF = b"Cd,Cl,Clf,Clr,Cs\n0.8,0.4,0.2,0.2,-0.6\n"
    REFERENCE = (b"lRef,aRef,forcesCoR,lRefRef,aRefRef,forcesCoRRef\n"
                 b"2,3,(1 2 3),4,5,(-1 0 1)\n")
    LBORO_HEADERS = (
        "PIV Plane", "Freestream Velocity (m/s)", "Air Temperature (K)",
        "Ambient Pressure (Pa)", "Air Density (kg/m^3)", "Yaw Angles (degrees)",
        "Drag Force (N)", "Lift Force (N)", "Side Force (N)",
        "Pitching Moment (Nm)", "Yawing Moment (Nm)", "Rolling Moment (Nm)",
        "Frontal Area (m^2)", "Wheelbase Length (m)", "Drag Coefficient",
        "Lift Coefficient", "Side Force Coefficient", "Pitch Coefficient",
        "Yaw Coefficient", "Roll Coefficient",
    )

    def setUp(self):
        self.module = importlib.import_module("tools.cfd.dataset_extract")

    def synthetic_inputs(self, index, coefficients, reference=None):
        registry = {"schema": "cfd-source-registry-1",
                    "sources": [dict(zip(IDENTITY_FIELDS, entry)) for entry in PINNED]}
        value = metadata(index)
        value["coefficients_sha256"] = hashlib.sha256(coefficients).hexdigest()
        if reference is not None:
            value["reference_sha256"] = hashlib.sha256(reference).hexdigest()
        registry["sources"][index] = {field: value[field] for field in IDENTITY_FIELDS}
        return registry, value

    def run_extract(self, index, coefficients, reference=None, changes=None, dataset=None,
                    registry_changes=None):
        self.assertTrue(callable(getattr(self.module, "extract", None)), "extract adapter is missing")
        registry, value = self.synthetic_inputs(index, coefficients, reference)
        value.update(changes or {})
        registry["sources"][index].update(registry_changes or {})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            coefficient_path, metadata_path = root / "assumed.csv", root / "source.json"
            coefficient_path.write_bytes(coefficients)
            metadata_path.write_bytes(b"\xef\xbb\xbf" + encoded(value))
            reference_path = None
            if reference is not None:
                reference_path = root / "assumed-reference.csv"
                reference_path.write_bytes(reference)
            # Only the pinned registry loader is replaced, in this process.
            registry_digest = hashlib.sha256(encoded(registry)).hexdigest()
            with mock.patch.object(self.module, "load_registry", return_value=(registry, registry_digest)):
                result = self.module.extract(dataset or metadata(index)["dataset"], coefficient_path,
                                             metadata_path, reference_path)
            self.assertEqual(set(root.iterdir()), {coefficient_path, metadata_path} |
                             ({reference_path} if reference_path is not None else set()))
            return result

    def test_hashes_accept_hex_case_and_preserve_source(self):
        mixed_case = lambda digest: "".join(char.upper() if index % 2 else char
                                          for index, char in enumerate(digest))
        for index, raw, reference, field in (
                (0, self.AHMED, None, "coefficients_sha256"),
                (2, self.DRIVAER, self.REFERENCE, "coefficients_sha256"),
                (2, self.DRIVAER, self.REFERENCE, "reference_sha256")):
            registry, value = self.synthetic_inputs(index, raw, reference)
            digest = value[field]
            for source_hash, registry_hash in (
                    (digest.upper(), digest), (mixed_case(digest), digest),
                    (digest, digest.upper()), (digest, mixed_case(digest))):
                with self.subTest(dataset=index, field=field, source_hash=source_hash,
                                  registry_hash=registry_hash):
                    result = self.run_extract(index, raw, reference, {field: source_hash},
                                              registry_changes={field: registry_hash})
                    expected_source = dict(value, **{field: source_hash})
                    expected_registry = copy.deepcopy(registry)
                    expected_registry["sources"][index][field] = registry_hash
                    self.assertEqual(result["source"], expected_source)
                    self.assertEqual(result["input_hashes"], {
                        "coefficients": hashlib.sha256(raw).hexdigest(),
                        "reference": hashlib.sha256(reference).hexdigest() if reference is not None else None,
                        "metadata": hashlib.sha256(b"\xef\xbb\xbf" + encoded(expected_source)).hexdigest(),
                        "registry": hashlib.sha256(encoded(expected_registry)).hexdigest()})
                    self.assert_incomplete(result)

    def test_wrong_hash_values_reject_regardless_of_hex_case(self):
        for field in ("coefficients_sha256", "reference_sha256"):
            for wrong in ("A" * 64, "aA" * 32):
                for location in ("metadata", "registry"):
                    with self.subTest(field=field, wrong=wrong, location=location):
                        changes = {field: wrong} if location == "metadata" else None
                        registry_changes = {field: wrong} if location == "registry" else None
                        message = field if location == "metadata" else "source identity"
                        with self.assertRaisesRegex(self.module.ExtractionError, message):
                            self.run_extract(2, self.DRIVAER, self.REFERENCE, changes,
                                             registry_changes=registry_changes)

    def test_nonhash_identity_fields_remain_case_sensitive(self):
        value = metadata(2)
        for field in set(IDENTITY_FIELDS) - {"coefficients_sha256", "reference_sha256"}:
            with self.subTest(field=field), self.assertRaises(self.module.ExtractionError):
                self.run_extract(2, self.DRIVAER, self.REFERENCE,
                                 changes={field: value[field].swapcase()})

    def assert_incomplete(self, result):
        self.assertIsNone(result["canonical_body_wrench"])
        self.assertIs(result["map_eligible"], False)
        self.assertEqual(result["scientificState"], "unvalidated")
        self.assertEqual(result["metadata_assurance"], {
            "identity": "pinned_registry_match", "semantic_fields": "declared_unverified"})
        self.assertIn("conversion_not_implemented", result["map_blockers"])
        self.assertIn("not_a_same_geometry_condition_grid", result["map_blockers"])
        fields = [item["field"] for item in result["missing"]]
        self.assertEqual(fields, sorted(set(fields)))
        self.assertTrue(all(isinstance(item["reason"], str) and item["reason"].strip()
                            for item in result["missing"]))
        for field in ("conditions.full_configuration", "center_of_gravity",
                      "source_load_directions", "statistics.averaging_interval",
                      "statistics.standard_error"):
            self.assertIn(field, fields)
        return fields

    def test_ahmed_missing_components(self):
        result = self.run_extract(0, self.AHMED)
        self.assertEqual(result["schema"], "cfd-sample-1")
        self.assertEqual(result["observations"], [{"row_id": 0, "values": {"cd": 0.5, "cl": -0.25}}])
        self.assertEqual(result["source"]["normalization"], "constant-area")
        self.assertEqual(result["source"]["provenance"], "estimated")
        self.assertIsNone(result["reference_values"])
        fields = self.assert_incomplete(result)
        for field in ("source.configuration_id", "source.source_frame_description",
                      "source.source_frame_reference", "direct_loads.side_force",
                      "direct_loads.roll_moment", "direct_loads.pitch_moment",
                      "direct_loads.yaw_moment", "reference_values"):
            self.assertIn(field, fields)
        variable = self.run_extract(1, b"cd,cl\n0.6,-0.3\n")
        self.assertEqual(variable["source"]["normalization"], "variable-area")
        self.assertEqual(variable["observations"][0]["values"], {"cd": 0.6, "cl": -0.3})

    def test_drivaer_reference_pairing(self):
        for index, raw, normalization in ((2, self.DRIVAER, "variable-reference"),
                                          (3, self.CONSTREF, "constant-reference")):
            with self.subTest(normalization=normalization):
                result = self.run_extract(index, raw, self.REFERENCE)
                self.assertEqual(result["source"]["normalization"], normalization)
                self.assertEqual(result["reference_values"], {
                    "lRef": 2.0, "aRef": 3.0, "forcesCoR": [1.0, 2.0, 3.0],
                    "lRefRef": 4.0, "aRefRef": 5.0, "forcesCoRRef": [-1.0, 0.0, 1.0]})
                self.assertEqual(result["observations"][0]["values"]["Cd"], 0.4 if index == 2 else 0.8)
                fields = self.assert_incomplete(result)
                for field in ("direct_loads.roll_moment", "direct_loads.pitch_moment", "direct_loads.yaw_moment"):
                    self.assertIn(field, fields)
                self.assertNotIn("direct_loads.side_force", fields)
        for changes in ({"coefficients_sha256": "0" * 64}, {"reference_sha256": "0" * 64},
                        {"normalization": "variable-reference"}, {"revision": "another-revision"},
                        {"case_id": "run_2"}, {"dataset": "ahmedml"}):
            with self.subTest(changes=changes), self.assertRaises(self.module.ExtractionError):
                self.run_extract(3, self.CONSTREF, self.REFERENCE, changes)

    def test_reference_vectors_are_exactly_three_finite_numbers(self):
        self.assertTrue(callable(getattr(self.module, "parse_reference", None)), "parse_reference is missing")
        for vector in (b"(1 2)", b"(1 2 3 4)", b"1 2 3", b"[1 2 3]", b'"(1,2,3)"',
                       b"(NaN 2 3)", b"(1 inf 3)", b"(1 2 1e999)", b"(__import__('os') 2 3)"):
            for field, original in (("forcesCoR", b"(1 2 3)"), ("forcesCoRRef", b"(-1 0 1)")):
                with self.subTest(vector=vector, field=field), self.assertRaisesRegex(self.module.ExtractionError, field):
                    self.module.parse_reference(self.REFERENCE.replace(original, vector))

    def test_reference_lengths_and_areas_must_be_positive(self):
        self.assertTrue(callable(getattr(self.module, "parse_reference", None)), "parse_reference is missing")
        for field, original in (("lRef", b"\n2,"), ("aRef", b",3,"),
                                ("lRefRef", b",4,"), ("aRefRef", b",5,")):
            for number in (b"0", b"-1", b"NaN", b"Inf"):
                replacement = original[:1] + number + b","
                with self.subTest(field=field, number=number), self.assertRaisesRegex(self.module.ExtractionError, field):
                    self.module.parse_reference(self.REFERENCE.replace(original, replacement))

    def test_reference_requires_exact_header_and_one_row(self):
        self.assertTrue(callable(getattr(self.module, "parse_reference", None)), "parse_reference is missing")
        for raw in (self.REFERENCE.splitlines(keepends=True)[0],
                    self.REFERENCE + self.REFERENCE.splitlines(keepends=True)[1],
                    self.REFERENCE.replace(b"lRef,aRef,", b"aRef,lRef,"),
                    self.REFERENCE.replace(b"forcesCoRRef", b"unknown")):
            with self.subTest(raw=raw[:40]), self.assertRaises(self.module.ExtractionError):
                self.module.parse_reference(raw)

    def lboro_fixture(self, rows=8):
        header = ",".join(self.LBORO_HEADERS) + "\n"
        # N, Nm and degrees remain independently identifiable source fields.
        row = " plane A ,30,290,101000,1.2,5,11,-12,13,14,-15,16,2,3,0.4,-0.5,0.6,0.7,-0.8,0.9\n"
        return (header + row * rows).encode()

    def test_lboro_preserves_measurement_identity(self):
        result = self.run_extract(4, self.lboro_fixture())
        self.assertEqual(result["source"]["case_id"], "ESTATEBACK")
        self.assertEqual(result["source"]["provenance"], "measured")
        self.assertEqual(result["source"]["license_id"], "CC-BY-NC-4.0")
        self.assertEqual([row["row_id"] for row in result["observations"]], list(range(8)))
        self.assertEqual(result["observations"][0]["values"], {
            "PIV Plane": " plane A ", "Freestream Velocity (m/s)": 30.0,
            "Air Temperature (K)": 290.0, "Ambient Pressure (Pa)": 101000.0,
            "Air Density (kg/m^3)": 1.2, "Yaw Angles (degrees)": 5.0,
            "Drag Force (N)": 11.0, "Lift Force (N)": -12.0, "Side Force (N)": 13.0,
            "Pitching Moment (Nm)": 14.0, "Yawing Moment (Nm)": -15.0, "Rolling Moment (Nm)": 16.0,
            "Frontal Area (m^2)": 2.0, "Wheelbase Length (m)": 3.0,
            "Drag Coefficient": 0.4, "Lift Coefficient": -0.5, "Side Force Coefficient": 0.6,
            "Pitch Coefficient": 0.7, "Yaw Coefficient": -0.8, "Roll Coefficient": 0.9})
        fields = self.assert_incomplete(result)
        self.assertFalse(any(field.startswith("direct_loads.") for field in fields))
        self.assertIsNone(result["reference_values"])
        for case in ("FASTBACK", "NOTCHBACK", "ESTATEBACK,FASTBACK"):
            with self.subTest(case=case), self.assertRaises(self.module.ExtractionError):
                self.run_extract(4, self.lboro_fixture(), changes={"case_id": case})

    def test_lboro_is_not_frozen_to_eight_measurement_rows(self):
        for count in (1, 9):
            with self.subTest(count=count):
                self.assertEqual(len(self.run_extract(4, self.lboro_fixture(count))["observations"]), count)

    def test_lboro_rejects_empty_plane_and_nonfinite_numeric(self):
        for raw in (self.lboro_fixture(1).replace(b" plane A ", b" "),
                    self.lboro_fixture(1).replace(b",30,", b",NaN,"),
                    self.lboro_fixture(1).replace(b",0.9\n", b",Inf\n"),
                    self.lboro_fixture(1).replace(b"Roll Coefficient", b"Unknown")):
            with self.subTest(raw=raw[-60:]), self.assertRaises(self.module.ExtractionError):
                self.run_extract(4, raw)

    def test_no_provenance_escalation(self):
        for changes in ({"validated": "validated"}, {"scientificState": "validated"},
                        {"provenance": "measured"}, {"coefficients_sha256": PINNED[4][4]}):
            with self.subTest(changes=changes), self.assertRaises(self.module.ExtractionError):
                self.run_extract(0, self.AHMED, changes=changes)
        result = self.run_extract(0, self.AHMED)
        self.assertIsNone(result["source"]["configuration_id"])
        self.assertIn("source.configuration_id", self.assert_incomplete(result))
        declared = self.run_extract(0, self.AHMED, changes={
            "configuration_id": "assumed-declared-configuration", "source_frame_description": "body axes",
            "source_frame_reference": "https://example.test/axes"})
        fields = self.assert_incomplete(declared)
        self.assertNotIn("source.configuration_id", fields)
        self.assertIn("source.configuration_id_verified", fields)
        self.assertIn("source_load_directions", fields)

    def test_extract_requires_reference_only_for_drivaer(self):
        with self.assertRaises(self.module.ExtractionError):
            self.run_extract(2, self.DRIVAER)
        for index, raw in ((0, self.AHMED), (4, self.lboro_fixture(1))):
            with self.subTest(index=index), self.assertRaises(self.module.ExtractionError):
                self.run_extract(index, raw, self.REFERENCE)

    def test_coefficient_single_row_datasets_reject_extra_rows(self):
        for index, raw, reference in ((0, self.AHMED + b"0.6,-0.3\n", None),
                                      (2, self.DRIVAER + b"0.5,0.2,0.1,0.1,0\n", self.REFERENCE)):
            with self.subTest(index=index), self.assertRaisesRegex(self.module.ExtractionError, "one data row"):
                self.run_extract(index, raw, reference)

    def test_extract_hashes_original_consumed_bytes_and_is_deterministic(self):
        first = self.run_extract(0, self.AHMED)
        second = self.run_extract(0, self.AHMED)
        registry, value = self.synthetic_inputs(0, self.AHMED)
        self.assertEqual(first["input_hashes"], {
            "coefficients": hashlib.sha256(self.AHMED).hexdigest(), "reference": None,
            "metadata": hashlib.sha256(b"\xef\xbb\xbf" + encoded(value)).hexdigest(),
            "registry": hashlib.sha256(encoded(registry)).hexdigest()})
        self.assertEqual(first, second)
        self.assertEqual(set(first), {"schema", "source", "input_hashes", "metadata_assurance",
                         "observations", "reference_values", "missing", "canonical_body_wrench",
                         "map_eligible", "map_blockers", "scientificState"})
        self.assertNotIn("assumed.csv", json.dumps(first))


class PackageCliTests(unittest.TestCase):
    """Synthetic, assumed observations admitted only by an in-process mock."""

    def setUp(self):
        self.module = importlib.import_module("tools.cfd.dataset_extract")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.coefficients = self.root / "assumed.csv"
        self.metadata_path = self.root / "source.json"
        self.raw = b"cd,cl\n0.5,-0.25\n"
        self.coefficients.write_bytes(self.raw)
        self.registry = {"schema": "cfd-source-registry-1",
                         "sources": [dict(zip(IDENTITY_FIELDS, item)) for item in PINNED]}
        self.source = metadata()
        self.source["coefficients_sha256"] = hashlib.sha256(self.raw).hexdigest()
        self.registry["sources"][0] = {key: self.source[key] for key in IDENTITY_FIELDS}
        self.metadata_raw = b"\xef\xbb\xbf" + encoded(self.source)
        self.metadata_path.write_bytes(self.metadata_raw)
        self.registry_raw = encoded(self.registry)

    def arguments(self, output="package"):
        return ["--dataset", "ahmedml", "--coefficients", str(self.coefficients),
                "--metadata", str(self.metadata_path), "--output-dir", str(self.root / output)]

    def run_main(self, arguments=None):
        self.assertTrue(callable(getattr(self.module, "main", None)), "CLI main is missing")
        with mock.patch.object(self.module, "load_registry", return_value=(
                self.registry, hashlib.sha256(self.registry_raw).hexdigest())), \
                contextlib.redirect_stderr(io.StringIO()) as diagnostic:
            status = self.module.main(self.arguments() if arguments is None else arguments)
        return status, diagnostic.getvalue()

    def run_process(self, arguments, env=None):
        return subprocess.run([sys.executable, str(Path(self.module.__file__)), *arguments],
                              capture_output=True, text=True, env=env, timeout=30)

    def test_reproducible_output(self):
        # A timestamp, host path, unsorted keys, CRLF or guessed load breaks this.
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.run_main(self.arguments("second"))[0], 0)
        first = self.root / "package"
        for name in ("sample.json", "COMPLETE"):
            self.assertEqual((first / name).read_bytes(), (self.root / "second" / name).read_bytes())
        raw = (first / "sample.json").read_bytes()
        value = json.loads(raw)
        self.assertEqual(raw, (json.dumps(value, ensure_ascii=False, sort_keys=True,
                                         indent=2, allow_nan=False) + "\n").encode("utf-8"))
        self.assertNotIn(b"\r", raw)
        self.assertNotIn(str(self.root), raw.decode("utf-8"))
        self.assertEqual((first / "COMPLETE").read_bytes(),
                         hashlib.sha256(raw).hexdigest().encode("ascii") + b"\n")
        self.assertEqual(set(path.name for path in first.iterdir()), {"sample.json", "COMPLETE"})
        self.assertEqual(value["scientificState"], "unvalidated")
        self.assertIsNone(value["canonical_body_wrench"])
        self.assertIs(value["map_eligible"], False)
        self.assertEqual(value["observations"], [{"row_id": 0, "values": {"cd": 0.5, "cl": -0.25}}])
        self.assertIn("center_of_gravity", [item["field"] for item in value["missing"]])

    def test_cli_no_overwrite(self):
        output = self.root / "package"
        output.mkdir()
        (output / "sample.json").write_bytes(b"user sample")
        (output / "COMPLETE").write_bytes(b"user marker")
        self.assertEqual(self.run_main()[0], 3)
        self.assertEqual({path.name: path.read_bytes() for path in output.iterdir()},
                         {"sample.json": b"user sample", "COMPLETE": b"user marker"})
        existing_file = self.root / "existing-file"
        existing_file.write_bytes(b"user file")
        self.assertEqual(self.run_main(self.arguments("existing-file"))[0], 3)
        self.assertEqual(existing_file.read_bytes(), b"user file")

    def test_cli_missing_reference(self):
        arguments = self.arguments()
        arguments[1] = "drivaerml"
        status, diagnostic = self.run_main(arguments)
        self.assertEqual(status, 2)
        self.assertIn("reference", diagnostic)
        self.assertFalse((self.root / "package").exists())

    def test_cli_forbidden_reference(self):
        self.assertEqual(self.run_main(self.arguments() + ["--reference", str(self.coefficients)])[0], 2)
        self.assertFalse((self.root / "package").exists())

    def test_byte_modification_rejected(self):
        self.coefficients.write_bytes(self.raw.replace(b"0.5", b"0.6"))
        status, diagnostic = self.run_main()
        self.assertEqual(status, 2)
        self.assertIn("coefficients_sha256", diagnostic)
        self.assertFalse((self.root / "package").exists())

    def test_hash_checked_on_consumed_bytes(self):
        # Change the pathname after its first read: parsing and hashing must use
        # the original bytes, rather than reopening it for either operation.
        original_read = self.module.read_bounded

        def read_then_replace(path, limit):
            raw = original_read(path, limit)
            if path == self.coefficients:
                self.coefficients.write_bytes(self.raw.replace(b"0.5", b"0.6"))
            return raw

        with mock.patch.object(self.module, "read_bounded", side_effect=read_then_replace):
            self.assertEqual(self.run_main()[0], 0)
        value = json.loads((self.root / "package" / "sample.json").read_bytes())
        self.assertEqual(value["observations"][0]["values"]["cd"], 0.5)
        self.assertEqual(value["input_hashes"], {
            "coefficients": hashlib.sha256(self.raw).hexdigest(), "reference": None,
            "metadata": hashlib.sha256(self.metadata_raw).hexdigest(),
            "registry": hashlib.sha256(self.registry_raw).hexdigest()})

    def test_cli_io_failure_is_three(self):
        self.coefficients.unlink()
        status, diagnostic = self.run_main()
        self.assertEqual(status, 3)
        self.assertTrue(diagnostic.strip())
        self.assertFalse((self.root / "package").exists())

    def test_cli_drivaer_records_all_four_input_hashes(self):
        raw = b"Cd,Cl,Clf,Clr,Cs\n0.4,0.2,0.1,0.1,-0.3\n"
        reference_raw = (b"lRef,aRef,forcesCoR,lRefRef,aRefRef,forcesCoRRef\n"
                         b"2,3,(1 2 3),4,5,(-1 0 1)\n")
        reference_path = self.root / "assumed-reference.csv"
        self.coefficients.write_bytes(raw)
        reference_path.write_bytes(reference_raw)
        value = metadata(2)
        value.update(coefficients_sha256=hashlib.sha256(raw).hexdigest(),
                     reference_sha256=hashlib.sha256(reference_raw).hexdigest())
        metadata_raw = encoded(value)
        self.metadata_path.write_bytes(metadata_raw)
        self.registry["sources"][2] = {key: value[key] for key in IDENTITY_FIELDS}
        self.registry_raw = encoded(self.registry)
        arguments = self.arguments() + ["--reference", str(reference_path)]
        arguments[1] = "drivaerml"
        self.assertEqual(self.run_main(arguments)[0], 0)
        sample = json.loads((self.root / "package" / "sample.json").read_bytes())
        self.assertEqual(sample["input_hashes"], {
            "coefficients": hashlib.sha256(raw).hexdigest(),
            "reference": hashlib.sha256(reference_raw).hexdigest(),
            "metadata": hashlib.sha256(metadata_raw).hexdigest(),
            "registry": hashlib.sha256(self.registry_raw).hexdigest()})

    def test_cli_invalid_metadata_is_two(self):
        self.metadata_path.write_bytes(b"not JSON")
        self.assertEqual(self.run_main()[0], 2)
        self.assertFalse((self.root / "package").exists())

    def test_cli_unencodable_declaration_is_input_error(self):
        value = dict(self.source, configuration_id="assumed-\ud800")
        self.metadata_path.write_bytes(encoded(value))
        self.assertEqual(self.run_main()[0], 2)
        self.assertFalse((self.root / "package").exists())

    def test_production_cli_rejects_synthetic_and_registry_overrides(self):
        registry_path = self.root / "synthetic-registry.json"
        registry_path.write_bytes(self.registry_raw)
        environment = dict(os.environ, CFD_DATASET_REGISTRY=str(registry_path),
                           CFD_REGISTRY=str(registry_path), DATASET_REGISTRY=str(registry_path))
        for arguments, env in ((self.arguments(), None), (self.arguments(), environment),
                               (self.arguments() + ["--registry", str(registry_path)], None)):
            with self.subTest(arguments=arguments, overridden=env is not None):
                process = self.run_process(arguments, env)
                self.assertEqual(process.returncode, 2, process.stderr)
                self.assertFalse((self.root / "package").exists())

    def test_cli_help_unknown_and_missing_arguments(self):
        self.assertEqual(self.run_process(["--help"]).returncode, 0)
        for arguments in ([], self.arguments() + ["--not-an-option"],
                          self.arguments() + ["--reg", "unexpected"]):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.run_process(arguments).returncode, 2)

    def inject_output_failure(self, filename, failure):
        """Keep real file creation/close; inject one filesystem fault below it."""
        real_open = Path.open

        class FaultyWriter:
            def __init__(self, stream):
                self.stream = stream

            def __enter__(self):
                self.stream.__enter__()
                return self

            def write(self, raw):
                if failure == "write":
                    self.stream.write(raw[:1])
                    raise OSError("injected write failure")
                if failure == "short":
                    return self.stream.write(raw[:1])
                return self.stream.write(raw)

            def __exit__(self, *arguments):
                result = self.stream.__exit__(*arguments)
                if failure == "close":
                    raise OSError("injected close failure")
                return result

        def open_with_fault(path, mode="r", *arguments, **keywords):
            stream = real_open(path, mode, *arguments, **keywords)
            if path.name == filename and ("w" in mode or "x" in mode):
                return FaultyWriter(stream)
            return stream

        return mock.patch.object(Path, "open", open_with_fault)

    def test_write_failure_no_complete(self):
        for filename in ("sample.json.tmp", "COMPLETE.tmp"):
            for failure in ("write", "close", "short"):
                output = f"failure-{filename}-{failure}"
                with self.subTest(filename=filename, failure=failure):
                    with self.inject_output_failure(filename, failure):
                        status, diagnostic = self.run_main(self.arguments(output))
                    self.assertEqual(status, 3)
                    directory = self.root / output
                    self.assertTrue(directory.is_dir())
                    self.assertTrue(list(directory.iterdir()), "failed artifacts must remain for diagnosis")
                    self.assertFalse((directory / "COMPLETE").exists())
                    self.assertTrue(diagnostic.strip())
                    self.assertTrue((directory / "FAILED.txt").read_text(encoding="utf-8").strip())

    def test_diagnostic_failure_preserves_original_io_error(self):
        with self.inject_output_failure("sample.json.tmp", "write"):
            faulty_open = Path.open

            def fail_diagnostic(path, mode="r", *arguments, **keywords):
                if path.name == "FAILED.txt":
                    raise OSError("secondary diagnostic failure")
                return faulty_open(path, mode, *arguments, **keywords)

            with mock.patch.object(Path, "open", fail_diagnostic):
                status, diagnostic = self.run_main()
        self.assertEqual(status, 3)
        self.assertIn("injected write failure", diagnostic)
        self.assertNotIn("secondary diagnostic failure", diagnostic)
        self.assertFalse((self.root / "package" / "COMPLETE").exists())

    def test_rename_failure_no_complete(self):
        real_rename = Path.rename
        for destination in ("sample.json", "COMPLETE"):
            def rename_with_fault(path, target):
                if Path(target).name == destination:
                    raise OSError("injected rename failure")
                return real_rename(path, target)

            output = "rename-" + destination
            with self.subTest(destination=destination):
                with mock.patch.object(Path, "rename", rename_with_fault):
                    status, diagnostic = self.run_main(self.arguments(output))
                self.assertEqual(status, 3)
                self.assertFalse((self.root / output / "COMPLETE").exists())
                self.assertTrue(diagnostic.strip())

    def test_readback_mismatch_no_complete(self):
        real_read = Path.read_bytes
        for filename in ("sample.json", "COMPLETE.tmp"):
            def damaged_read(path):
                raw = real_read(path)
                return raw + b"damage" if path.name == filename else raw

            output = "readback-" + filename
            with self.subTest(filename=filename), mock.patch.object(Path, "read_bytes", damaged_read):
                self.assertEqual(self.run_main(self.arguments(output))[0], 3)
            self.assertFalse((self.root / output / "COMPLETE").exists())


if __name__ == "__main__":
    unittest.main()
