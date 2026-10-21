import copy
import json
import unittest
from support import prepared, record_for, submitted

from jsonschema import Draft202012Validator

from tools.mcp_lab.contracts import JsonObject, KINDS, SCHEMA_ROOT, canonical, completion_steps, parse, require_runnable
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import campaign, scenario
from tools.mcp_lab.schema_build import schemas


class ContractsTests(unittest.TestCase):
    def reject(self, value: dict, kind: str = "scenario-1") -> None:
        with self.assertRaises(LabError):
            parse(canonical(value), kind)

    def test_accept_five_paths_and_both_dynamic_templates(self):
        for mode, power, template in (("legacy", "electric", None), ("legacy", "combustion", None),
                ("extended", "electric", None), ("extended", "combustion", None),
                ("dynamic", "combustion", "d1"), ("dynamic", "combustion", "d2")):
            with self.subTest(mode=mode, power=power, template=template):
                document = parse(canonical(scenario(mode, power, template)), "scenario-1")
                require_runnable(document)
                self.assertEqual(document.data()["modelMode"], mode)

    def test_schema_files_are_reproducible_and_valid(self):
        for kind, schema in schemas().items():
            Draft202012Validator.check_schema(schema)
            self.assertEqual(json.loads((SCHEMA_ROOT / f"{kind}.json").read_bytes()), schema)

    def test_reject_duplicate_keys(self):
        with self.assertRaises(LabError):
            parse(b'{"schemaVersion":"scenario-1","schemaVersion":"scenario-1"}', "scenario-1")

    def test_reject_nonfinite_and_utf8_bom_and_size(self):
        for raw in (b'NaN', b'Infinity', b'-Infinity', b'1e400', b'\xff', b'\xef\xbb\xbf{}', b' ' * 262145):
            with self.subTest(raw=raw[:20]), self.assertRaises(LabError):
                parse(raw, "scenario-1")

    def test_reject_bool_numeric(self):
        for name in ("massKg", "stepS"):
            value = scenario()
            value["parameters"][name]["value"] = True
            self.reject(value)
        value = scenario()
        value["seed"] = True
        self.reject(value)

    def test_reject_unknown_nested_fields_paths_and_thresholds(self):
        for field in ("path", "argv", "code", "threshold", "jobId"):
            value = scenario()
            value[field] = "../../data/baseline"
            self.reject(value)
        value = scenario()
        value["parameters"]["massKg"]["filename"] = "C:/private.json"
        self.reject(value)

    def test_reject_forged_provenance(self):
        for provenance in ("measured", "calibrated", "official_spec", "estimated", "computed"):
            value = scenario()
            value["parameters"]["massKg"]["provenance"] = provenance
            self.reject(value)

    def test_reject_wrong_unit_and_out_of_domain(self):
        for field, mutation in (("unit", "lb"), ("value", 6000), ("range", [1600, 6000]), ("sourceBasis", ["invented"])):
            value = scenario()
            value["parameters"]["massKg"][field] = mutation
            self.reject(value)

    def test_reject_cross_mode_parameters(self):
        value = scenario("dynamic", "combustion")
        value["parameters"]["roadGrade"] = scenario()["parameters"]["roadGrade"]
        self.reject(value)
        value = scenario("extended", "electric")
        value["parameters"]["airDensityKgM3"] = scenario()["parameters"]["airDensityKgM3"]
        self.reject(value)

    def test_reject_identity_and_template_mismatch(self):
        value = scenario()
        value["applicableIdentity"] = "US2024-Tesla"
        self.reject(value)
        value = scenario()
        value["templateId"] = "extended-electric"
        self.reject(value)

    def test_missing_stays_null_and_cannot_run(self):
        value = scenario()
        param = value["parameters"]["massKg"]
        param.update(value=None, range=None, missingReason="missing authorized measurement")
        param["sensitivity"]["levels"] = []
        document = parse(canonical(value), "scenario-1")
        self.assertIsNone(document.data()["parameters"]["massKg"]["value"])
        with self.assertRaises(LabError):
            require_runnable(document)

    def test_reject_missing_without_reason_and_fixed_range_mismatch(self):
        value = scenario()
        value["parameters"]["massKg"]["value"] = None
        self.reject(value)
        value = scenario()
        value["parameters"]["massKg"]["range"] = [1000, 2000]
        self.reject(value)

    def test_accept_unlimited_policy(self):
        self.assertEqual(parse(canonical(campaign()), "campaign-1").data()["budgetPolicy"]["mode"], "unlimited")

    def test_reject_missing_policy_third_model_and_bad_role(self):
        value = campaign()
        del value["budgetPolicy"]
        self.reject(value, "campaign-1")
        value = campaign()
        value["models"]["audit"]["enabled"] = True
        self.reject(value, "campaign-1")
        value = campaign()
        value["models"]["B"]["family"] = "GPT"
        self.reject(value, "campaign-1")

    def test_assessment_body_reject_jobid(self):
        body = {"schemaVersion": "assessment-1", "campaignId": campaign()["campaignId"], "batchNo": 1,
                "role": "A", "stage": "assessment", "inputBundleHash": "0" * 64,
                "findings": [], "disagreements": [], "nextSuggestions": []}
        parse(canonical(body), "assessment-1")
        body["jobId"] = scenario()["caseId"]
        self.reject(body, "assessment-1")

    def test_accessory_service_limit_is_10000(self):
        value = scenario("extended", "electric")
        value["parameters"]["accessoryPowerW"].update(value=15000, range=[15000, 15000])
        value["parameters"]["accessoryPowerW"]["sensitivity"]["levels"] = [15000]
        self.reject(value)

    def test_challenge_has_no_template_but_enforces_mode(self):
        original = scenario()
        item = {k: copy.deepcopy(original[k]) for k in ("modelMode", "powertrain", "applicableIdentity", "parameters", "checks", "parentCaseIds")}
        item.update(challengeId=original["caseId"], rationale="independent assumed challenge")
        body = {"schemaVersion": "challenge-1", "campaignId": original["campaignId"], "batchNo": 1, "role": "B",
                "seed": 12, "purpose": "challenge", "sourceBasis": original["sourceBasis"], "challenges": [item]}
        self.assertEqual(parse(canonical(body), "challenge-1").data()["role"], "B")

    def test_canonical_raw_identity_and_negative_zero(self):
        raw = canonical(scenario())
        pretty = json.dumps(scenario(), indent=2).encode()
        first, second = parse(raw, "scenario-1"), parse(pretty, "scenario-1")
        self.assertEqual(first.sha256, second.sha256)
        self.assertNotEqual(first.raw_sha256, second.raw_sha256)
        self.assertEqual(canonical({"x": -0.0}), b'{"x":0}\n')

    def test_endpoint_count_keeps_tail_and_initial_sample(self):
        self.assertEqual(completion_steps(.3, .1), 3)
        self.assertEqual(completion_steps(.3000000000000001, .1), 4)
        self.assertEqual(completion_steps(60, .0005) + 1, 120001)

    def timed_record(self, start: str, finish: str) -> JsonObject:
        root, store, campaign_id = prepared(self)
        submitted(store, campaign_id)
        lease = store.acquire("solver", campaign_id, "time-test", "boot", now=100)
        attempt = store.claim(campaign_id, lease, now=101)
        record = record_for(store, attempt)
        record.update(startedAt=start, finishedAt=finish)
        (root / "time-counterexample.json").write_bytes(canonical(record))
        return record

    def test_record_time_accepts_fractional_finish_after_whole_second_start(self):
        value = self.timed_record("2026-10-20T00:00:00Z", "2026-10-20T00:00:00.1Z")
        self.assertEqual(parse(canonical(value), "record-1").data()["finishedAt"], value["finishedAt"])

    def test_record_time_rejects_whole_second_finish_before_fractional_start(self):
        value = self.timed_record("2026-10-20T00:00:00.1Z", "2026-10-20T00:00:00Z")
        self.reject(value, "record-1")

    def test_record_time_accepts_equivalent_fractional_precision(self):
        value = self.timed_record("2026-10-20T00:00:00.1Z", "2026-10-20T00:00:00.100Z")
        self.assertEqual(parse(canonical(value), "record-1").data()["finishedAt"], value["finishedAt"])

    def test_record_time_rejects_reversal_beyond_microsecond_precision(self):
        value = self.timed_record("2026-10-20T00:00:00.1000001Z", "2026-10-20T00:00:00.1000000Z")
        self.reject(value, "record-1")


if __name__ == "__main__":
    unittest.main()
