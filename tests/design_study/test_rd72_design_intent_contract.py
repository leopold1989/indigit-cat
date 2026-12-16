"""Static design-intent input contract for RD72-G66.

The checks below read this branch's schema and the Chinese handoff page.
They call the existing #205 propose function for the two absolute examples.
They do not import or execute tools.qa.rd72_design_intent, and they do not
embed a general JSON Schema interpreter. jsonschema is not imported.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "tools" / "qa" / "rd72" / "design-intent.schema.json"
DOC_PATH = ROOT / "tools" / "qa" / "rd72" / "DESIGN_INTENT.md"
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
ENTRY = ROOT / "tools" / "qa" / "rd72_design_intent.py"

KEYS = ("schema", "parameter", "target", "unit")
PROJECTION = (
    "original",
    "study_identity",
    "parameter",
    "affected_cases",
    "affected_case_count",
    "unchanged_case_count",
    "case_count",
    "estimated_rows",
    "estimated_runs",
    "estimated_replays",
    "estimated_invocations",
    "invocations_started",
    "newly_started",
    "old_batch_remainder",
    "further_runs_authorized",
    "results",
    "scientific_validation",
    "pilot_write_approved",
)
NOT_COPIED = ("definition", "proposal_study_id", "notes")


def _between(text: str, start: str, end: str) -> str:
    begin = text.index(start) + len(start)
    finish = text.index(end, begin)
    return text[begin:finish]


def _fence(text: str, language: str) -> list[str]:
    found = []
    needle = f"```{language}\n"
    cursor = 0
    while True:
        start = text.find(needle, cursor)
        if start < 0:
            return found
        body_at = start + len(needle)
        finish = text.index("\n```", body_at)
        found.append(text[body_at:finish])
        cursor = finish + 4


def _pairs(schema: dict) -> list[tuple[str, str]]:
    found = []
    for branch in schema["oneOf"]:
        found.append((
            branch["properties"]["parameter"]["const"],
            branch["properties"]["unit"]["const"],
        ))
    return found


def _target_chars_ok(schema: dict, text: str) -> bool:
    """Lexical rule for this contract's target string. Not a schema walker."""
    spec = schema["properties"]["target"]
    if type(text) is not str:
        return False
    if not spec["minLength"] <= len(text) <= spec["maxLength"]:
        return False
    return re.fullmatch(spec["pattern"], text) is not None


class DesignIntentContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema_bytes = SCHEMA_PATH.read_bytes()
        cls.doc_bytes = DOC_PATH.read_bytes()
        cls.pilot_bytes = PILOT.read_bytes()
        cls.schema = json.loads(cls.schema_bytes)
        cls.doc = cls.doc_bytes.decode("utf-8")
        fenced = _fence(cls.doc, "json")
        cls.check = json.loads(fenced[0])

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(SCHEMA_PATH.read_bytes(), self.schema_bytes)
        self.assertEqual(DOC_PATH.read_bytes(), self.doc_bytes)

    def test_schema_static_shape(self) -> None:
        schema = self.schema
        self.assertFalse(self.schema_bytes.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(self.schema_bytes.isascii())
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["title"], "rd72-design-intent-1")
        self.assertEqual(schema["type"], "object")
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(schema["minProperties"], 4)
        self.assertEqual(schema["maxProperties"], 4)
        self.assertEqual(schema["required"], list(KEYS))
        self.assertEqual(list(schema["properties"]), list(KEYS))
        for name in KEYS:
            self.assertEqual(schema["properties"][name]["type"], "string")
            self.assertNotIsInstance(schema["properties"][name]["type"], list)
        self.assertEqual(schema["properties"]["schema"]["const"], "rd72-design-intent-1")
        self.assertEqual(schema["properties"]["parameter"]["enum"], ["mass-kg", "drag-area-m2"])
        self.assertEqual(schema["properties"]["unit"]["enum"], ["kg", "m^2"])
        target = schema["properties"]["target"]
        self.assertEqual(target["pattern"], r"^[0-9]+(?:\.[0-9]+)?$")
        self.assertNotIn(r"\d", target["pattern"])
        self.assertEqual(target["minLength"], 1)
        self.assertEqual(target["maxLength"], 64)
        self.assertEqual(_pairs(schema), [("mass-kg", "kg"), ("drag-area-m2", "m^2")])
        self.assertEqual(schema["x-rd72"]["pairs"], [
            {"parameter": "mass-kg", "unit": "kg"},
            {"parameter": "drag-area-m2", "unit": "m^2"},
        ])
        meta = schema["x-rd72"]
        self.assertEqual(meta["package_not_used"], "jsonschema")
        self.assertIs(meta["no_general_interpreter"], True)
        self.assertEqual(meta["distinct_from"], ["answer-protocol", "guessed-power", "solver-run"])
        self.assertEqual(meta["third_party"], "none")
        for phrase in (
            "unknown keys",
            "target type other than string",
            "unit mismatched to parameter",
            "trailing newline",
            "non-ASCII digits",
        ):
            self.assertIn(phrase, meta["rejects"])
        deferred = " ".join(meta["deferred_to_host"])
        for phrase in ("4096", "duplicate keys", "identity", "decimal", "range", "permission"):
            self.assertIn(phrase, deferred)
        self.assertNotIn("$ref", json.dumps(schema["properties"]))
        self.assertNotIn("rd72-answer", json.dumps(schema))
        self.assertNotIn("solver", schema["title"])

    def test_target_lexicon_and_two_example_fields(self) -> None:
        schema = self.schema
        raw_examples = schema["x-rd72"]["example_bytes"]
        self.assertEqual(len(raw_examples), 2)
        self.assertEqual(len(schema["examples"]), 2)
        for raw, parsed in zip(raw_examples, schema["examples"]):
            self.assertIsInstance(raw, str)
            self.assertFalse(raw.endswith("\n"))
            self.assertFalse(raw.endswith("\r"))
            self.assertNotIn("\n", raw)
            self.assertEqual(json.loads(raw), parsed)
            self.assertEqual(list(parsed), list(KEYS))
            self.assertEqual(parsed["schema"], "rd72-design-intent-1")
            self.assertIn((parsed["parameter"], parsed["unit"]), _pairs(schema))
            self.assertTrue(_target_chars_ok(schema, parsed["target"]))
            self.assertIn(raw, self.doc)
        self.assertEqual(raw_examples[0], schema["x-rd72"]["example_bytes"][0])
        self.assertEqual(json.loads(raw_examples[0])["target"], "1540")
        self.assertEqual(json.loads(raw_examples[0])["parameter"], "mass-kg")
        self.assertEqual(json.loads(raw_examples[0])["unit"], "kg")
        self.assertEqual(json.loads(raw_examples[1])["target"], "0.61")
        self.assertEqual(json.loads(raw_examples[1])["parameter"], "drag-area-m2")
        self.assertEqual(json.loads(raw_examples[1])["unit"], "m^2")
        self.assertNotIn(("mass-kg", "m^2"), _pairs(schema))
        self.assertNotIn(("drag-area-m2", "kg"), _pairs(schema))
        self.assertNotIn("KG", schema["properties"]["unit"]["enum"])
        self.assertNotIn("M^2", schema["properties"]["unit"]["enum"])
        accepted = ("0", "1540", "0.61", "1540.0", "00.61", "1" * 64)
        rejected = (
            "",
            "1" * 65,
            "1540\n",
            "1540\r",
            "1540 ",
            "+1540",
            "-1",
            "1e2",
            "1E2",
            "1.",
            ".61",
            "true",
            "１５４０",
            "1540.0\n",
            "１５４０".replace("１", "1"),
        )
        for token in accepted:
            self.assertTrue(_target_chars_ok(schema, token), token)
        for token in rejected:
            self.assertFalse(_target_chars_ok(schema, token), token)
        self.assertFalse(_target_chars_ok(schema, "1540\n"))
        self.assertIs(type(json.loads("1540")), int)
        self.assertIs(type(json.loads("true")), bool)
        self.assertEqual(schema["properties"]["target"]["type"], "string")

    def test_page_states_stop_cases_and_local_boundary(self) -> None:
        doc = self.doc
        self.assertFalse(self.doc_bytes.startswith(b"\xef\xbb\xbf"))
        for phrase in (
            "信息不足",
            "模糊相对变化",
            "混合单位",
            "不造默认值",
            "不产生工具调用",
            "rd72-design-intent-review-1",
            "proposed",
            "intent_sha256",
            "invalid_arguments",
            "invalid_intent",
            "rejected_proposal",
            "input_io",
            "unvalidated",
            "NOT_RUN",
            "4096",
            "8192",
            "不要把不可信 JSON 拼进命令",
            "不复制完整 `definition`",
            "不是功率或能耗结论",
            "本分支的测试不调用该模块",
            "合并候选",
            "jsonschema",
            "答题协议",
            "猜测功率",
            "求解器",
        ):
            self.assertIn(phrase, doc, phrase)
        for field in PROJECTION:
            self.assertIn(f"`{field}`", doc)
        for name in NOT_COPIED:
            self.assertIn(name, doc)
        self.assertIn(
            '{"schema":"rd72-design-intent-review-1","status":"rejected","error":"invalid_intent"}',
            doc,
        )
        for banned in ("/data1", "D:/", "D:\\", "C:/Users", "SKSJPT"):
            self.assertNotIn(banned, doc)
        self.assertIn(r"C:\Python312\python.exe", doc)
        self.assertIn("3.12.6", doc)
        self.assertNotIn("Set-ExecutionPolicy", doc)
        self.assertNotIn("shell=True", doc)
        self.assertNotIn("PYTHONUTF8=", doc)

    def test_handoff_programs_are_ascii_and_do_not_use_dash_c(self) -> None:
        powershell = _fence(self.doc, "powershell")
        shells = _fence(self.doc, "sh")
        self.assertEqual(len(powershell), 1)
        self.assertEqual(len(shells), 1)
        self.assertNotIn("-c", powershell[0])
        self.assertNotIn("-c", shells[0])
        self.assertNotIn(">", powershell[0])
        self.assertNotIn(">", shells[0])
        self.assertNotIn("Out-File", powershell[0])
        self.assertNotIn("Out-File", shells[0])
        left = _between(powershell[0], "@'\n", "\n'@")
        right = _between(shells[0], "<<'PY'\n", "\nPY")
        self.assertEqual(left, right)
        self.assertTrue(left.isascii())
        compile(left, "<handoff>", "exec")
        for token in ("read_bytes", "input=data", "tools.qa.rd72_design_intent", "4096", "xb"):
            self.assertIn(token, left)
        for token in ("json.dumps", "text=True", "shell=", "rd72_proposal", "-c", "encoding="):
            self.assertNotIn(token, left)
        self.assertIn("$capture | & $py -B -", powershell[0])
        self.assertIn("python -B - <<'PY'", shells[0])

    def test_handoff_stops_before_the_missing_entry(self) -> None:
        self.assertFalse(ENTRY.exists())
        self.assertIsNone(importlib.util.find_spec("tools.qa.rd72_design_intent"))
        body = _between(_fence(self.doc, "sh")[0], "<<'PY'\n", "\nPY")
        good = self.schema["x-rd72"]["example_bytes"][0].encode("ascii")
        code, calls, created = self._run_body(body, good)
        self.assertEqual(code, 0)
        self.assertTrue(created)
        self.assertEqual(len(calls), 1)
        argv, kwargs = calls[0]
        self.assertEqual(argv[1:], ["-B", "-m", "tools.qa.rd72_design_intent", "--input", str(PILOT)])
        self.assertEqual(kwargs["input"], good)
        self.assertIs(kwargs.get("shell", False), False)
        self.assertNotIn(good, b" ".join(item.encode() if isinstance(item, str) else item for item in argv))
        self.assertIsNone(importlib.util.find_spec("tools.qa.rd72_design_intent"))
        for bad in (
            good + b"\n",
            b"\xef\xbb\xbf" + good,
            b"",
            b"{" + (b" " * 4096),
        ):
            code, calls, created = self._run_body(body, bad)
            self.assertEqual(code, 2, bad[:20])
            self.assertEqual(calls, [])
            self.assertFalse(created)
        code, calls, created = self._run_body(body, good, out_exists=True)
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])
        self.assertTrue(created)

    def test_example_narrative_matches_propose(self) -> None:
        check = self.check
        self.assertEqual(check["schema"], "rd72-design-intent-example-check-1")
        self.assertEqual(check["frozen"]["study_id"], "planning_comparison_1216")
        self.assertEqual(check["frozen"]["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(check["frozen"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(len(check["examples"]), 2)
        seen = set()
        for item in check["examples"]:
            raw = item["intent_bytes"]
            self.assertEqual(hashlib.sha256(raw.encode("ascii")).hexdigest(), item["intent_sha256"])
            self.assertNotIn("\n", raw)
            intent = json.loads(raw)
            self.assertEqual(list(intent), list(KEYS))
            flag = "mass_kg" if intent["parameter"] == "mass-kg" else "drag_area_m2"
            payload = propose(PILOT, **{flag: intent["target"]})
            seen.add(intent["parameter"])
            self.assertEqual(payload["original"]["study_id"], check["frozen"]["study_id"])
            self.assertEqual(payload["original"]["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(payload["original"]["source_sha256"], EXPECTED_SHA256)
            self.assertEqual(payload["study_identity"], item["study_identity"])
            self.assertNotEqual(payload["study_identity"], EXPECTED_IDENTITY)
            parameter = payload["parameter"]
            self.assertEqual(parameter["name"], item["parameter_name"])
            self.assertEqual(parameter["candidate_id"], item["candidate_id"])
            self.assertEqual(parameter["unit"], item["unit"])
            self.assertEqual(parameter["absolute_target"], item["absolute_target"])
            self.assertEqual(parameter["previous_override"], item["previous_override"])
            self.assertEqual(parameter["baseline"], item["baseline"])
            self.assertEqual(parameter["source"], "assumed")
            self.assertEqual(parameter["calibration_status"], "unvalidated")
            self.assertEqual(item["source"], "assumed")
            self.assertEqual(item["calibration_status"], "unvalidated")
            for key in (
                "affected_case_count",
                "unchanged_case_count",
                "case_count",
                "estimated_rows",
                "estimated_runs",
                "estimated_replays",
                "estimated_invocations",
                "invocations_started",
                "newly_started",
                "old_batch_remainder",
                "further_runs_authorized",
                "results",
                "scientific_validation",
                "pilot_write_approved",
            ):
                self.assertEqual(payload[key], item[key], key)
            self.assertEqual(item["affected_case_count"], 4)
            self.assertEqual(item["unchanged_case_count"], 8)
            self.assertEqual(item["case_count"], 12)
            self.assertEqual(item["estimated_rows"], 48)
            self.assertEqual(item["invocations_started"], 0)
            self.assertEqual(item["newly_started"], 0)
            self.assertFalse(item["further_runs_authorized"])
            self.assertEqual(item["results"], "unknown")
            self.assertEqual(item["scientific_validation"], "unvalidated")
            self.assertFalse(item["pilot_write_approved"])
            self.assertNotIn("definition", item)
            self.assertNotIn("absolute_reduction", item)
            self.assertNotIn("relative_reduction", item)
            rows = []
            for case in payload["affected_cases"]:
                self.assertNotEqual(case["before_case_id"], case["after_case_id"])
                self.assertNotEqual(case["before"], case["after"])
                rows.append({
                    "after": case["after"],
                    "after_case_id": case["after_case_id"],
                    "before": case["before"],
                    "before_case_id": case["before_case_id"],
                    "candidate_id": case["candidate_id"],
                    "option": case["option"],
                    "scenario_id": case["scenario_id"],
                    "unit": case["unit"],
                })
            self.assertEqual(rows, item["affected_cases"])
            for name in NOT_COPIED:
                self.assertNotIn(name, item)
            self.assertNotIn("input", item)
        self.assertEqual(seen, {"mass-kg", "drag-area-m2"})

    def _run_body(self, body: str, intent_bytes: bytes, *, out_exists: bool = False):
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))
            proc = type("Proc", (), {})()
            proc.returncode = 0
            proc.stdout = b"{}\n"
            proc.stderr = b""
            return proc

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            intent = root / "intent.json"
            intent.write_bytes(intent_bytes)
            out = root / "out"
            if out_exists:
                out.mkdir()
                (out / "marker").write_bytes(b"keep")
            env = {
                "OUT_DIR": str(out),
                "INTENT_FILE": str(intent),
                "INPUT_PATH": str(PILOT),
            }
            with patch.dict(os.environ, env), patch("subprocess.run", fake_run):
                try:
                    exec(compile(body, "<handoff>", "exec"), {"__name__": "__handoff__"})
                except SystemExit as error:
                    code = error.code
                else:
                    self.fail("handoff returned without SystemExit")
            self.assertEqual(intent.read_bytes(), intent_bytes)
            if out_exists:
                self.assertEqual((out / "marker").read_bytes(), b"keep")
            return code, calls, out.exists()


if __name__ == "__main__":
    unittest.main()
