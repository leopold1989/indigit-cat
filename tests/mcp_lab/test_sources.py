import copy
import hashlib
import unittest

from support import prepared, workspace
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.sources import SourceCatalog, approve_catalog


def fixture(root, provenance="estimated"):
    root.mkdir(exist_ok=True)
    original = b"isolated synthetic catalog fixture, mass range 1500..1700 kg; NOT scientific evidence\n"
    (root / "original.txt").write_bytes(original)
    data = scenario()
    source = copy.deepcopy(data["sourceBasis"][0])
    source.update(sourceId="isolated-test-source", rawSha256=hashlib.sha256(original).hexdigest(),
                  reference="isolated artificial test source", originalUnit="kg", originalValue=1600,
                  licenseStatus="test author permission only; no real data")
    data["sourceBasis"].append(source)
    data["parameters"]["massKg"].update(provenance=provenance, sourceBasis=[source["sourceId"]])
    entry = {"source": source, "rawName": "original.txt", "field": "massKg", "unit": "kg", "range": [1500, 1700],
             "value": 1600, "method": "isolated fixture administrator range approval", "evidenceId": "TEST-ONLY-001",
             "licenseApprovalId": "TEST-LICENSE-001", "provenance": provenance, "applicableIdentity": data["applicableIdentity"],
             "modelMode": data["modelMode"], "powertrain": data["powertrain"]}
    approval = {"approvalId": "TEST-APPROVAL-001", "licenseApprovalId": "TEST-LICENSE-001",
                "catalogRevision": "isolated-fixture-1",
                "entriesSha256": hashlib.sha256(canonical([entry])).hexdigest(), "approvedBy": "isolated test administrator",
                "scope": "software fixture only; NEVER baseline/scientific acceptance"}
    (root / "approval.json").write_bytes(canonical(approval))
    catalog = {"catalogVersion": "local-source-catalog-1", "approvalId": approval["approvalId"],
               "catalogRevision": "isolated-fixture-1",
               "licenseApprovalId": approval["licenseApprovalId"], "approvalRecord": {"relativeName": "approval.json",
               "sha256": hashlib.sha256(canonical(approval)).hexdigest()}, "entries": [entry],
               "importedScenarioHashes": [hashlib.sha256(canonical(data)).hexdigest()]}
    (root / "catalog.json").write_bytes(canonical(catalog))
    return data, catalog, root / "catalog.json", hashlib.sha256(canonical(catalog)).hexdigest()


class SourceTests(unittest.TestCase):
    def test_approved_estimated_requires_original_and_license_receipt(self):
        root, store, _ = prepared(self)
        data, _, path, digest = fixture(root / "fixture")
        receipt = approve_catalog(store, path, digest)
        parsed = store.parse(canonical(data), "scenario-1")
        self.assertEqual(parsed.catalog_sha256, digest)
        self.assertEqual(receipt["approvalId"], "TEST-APPROVAL-001")
        result = store.submit(data["campaignId"], "approved", parsed)
        self.assertEqual(result.state, "queued")
        with self.assertRaises(LabError):
            approve_catalog(store, path, digest)

    def test_unknown_forged_unit_identity_range_rejected(self):
        root = workspace(self)
        data, _, path, digest = fixture(root)
        catalog = SourceCatalog.load(path, digest)
        mutations = [lambda d: d["sourceBasis"][-1].update(reference="forged"),
                     lambda d: d["parameters"]["massKg"].update(sourceBasis=["des022-assumptions"]),
                     lambda d: d["parameters"]["massKg"].update(unit="W"),
                     lambda d: d.update(applicableIdentity="des004-synthetic-only"),
                     lambda d: d["parameters"]["massKg"].update(range=[1400, 1800]),
                     lambda d: d["sourceBasis"][-1].update(rawSha256="0" * 64)]
        for mutate in mutations:
            altered = copy.deepcopy(data)
            mutate(altered)
            with self.subTest(altered=altered["parameters"]["massKg"]), self.assertRaises(LabError):
                parse(canonical(altered), "scenario-1", catalog=catalog)
        with self.assertRaises(LabError):
            parse(canonical(data), "scenario-1")

    def test_catalog_hash_original_hash_and_approval_original_tamper(self):
        root = workspace(self)
        _, catalog, path, digest = fixture(root)
        with self.assertRaises(LabError):
            SourceCatalog.load(path, "0" * 64)
        (root / "original.txt").write_bytes(b"forged original")
        with self.assertRaises(LabError):
            SourceCatalog.load(path, digest)
        fixture(root)
        (root / "approval.json").write_bytes(b"{}")
        with self.assertRaises(LabError):
            SourceCatalog.load(path, digest)
        fixture(root)
        catalog["entries"][0]["unit"] = "W"
        path.write_bytes(canonical(catalog))
        with self.assertRaises(LabError):
            SourceCatalog.load(path, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_model_cannot_self_attest_or_promote_to_original_classes(self):
        root = workspace(self)
        for provenance in ("official_spec", "measured", "calibrated"):
            with self.subTest(provenance=provenance):
                data, _, path, digest = fixture(root, provenance)
                catalog = SourceCatalog.load(path, digest)
                parse(canonical(data), "scenario-1", catalog=catalog)
                data["seed"] += 1
                with self.assertRaises(LabError) as caught:
                    parse(canonical(data), "scenario-1", catalog=catalog)
                self.assertEqual(caught.exception.code, "auth_forbidden")
        data = scenario()
        data["parameters"]["massKg"].update(provenance="estimated", verified=True)
        with self.assertRaises(LabError):
            parse(canonical(data), "scenario-1")


if __name__ == "__main__":
    unittest.main()
