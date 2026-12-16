"""Single-scenario request contract; native execution is never used."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.design_study.test_road_load import create_study, fixture_definition
from tools.design_study.integrity import inspect_study
from tools.design_study.record_io import encoded_index
from tools.qa import rd72_answer_request as request
from tools.qa.rd72_answer_input import AnswerInputError, parse_answer_text

ROOT = Path(__file__).resolve().parents[2]


def snapshot(study):
    return {path.relative_to(study).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            if path.is_file() else None for path in study.rglob("*")}


def fill_request(payload):
    # The receiver uses only the exported request, never the study or brief.
    answer = deepcopy(payload["answer_template"])
    powers = {role: row["power_W"] for role, row in payload["cases"].items()}
    for row in payload["cases"].values():
        assert row["power_W"] == -(row["rolling_x_N"] + row["aero_x_N"]) * row["speed_mps"]
    savings = {role: powers["baseline"] - powers[role] for role in ("lighter", "lower_drag")}
    for item in answer["assertions"][:2]:
        item["value"] = savings[item["candidate_id"]]
    light, drag = savings["lighter"], savings["lower_drag"]
    answer["assertions"][2]["value"] = "lighter" if light > drag else "lower_drag" if light < drag else "tie"
    return answer


class AnswerRequestTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.study = create_study(Path(self.temp.name))

    def cli(self, module, *args, env=None, label=None):
        argv = [sys.executable, "-B", "-m", module, *map(str, args)]
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, env=env)
        if os.environ.get("RD72_REQUEST_EVIDENCE"):
            directory = Path(os.environ["RD72_REQUEST_EVIDENCE"])
            directory.mkdir(parents=True, exist_ok=True)
            stem = self.id().split(".")[-1] + "-" + (label or module.rsplit(".", 1)[-1])
            (directory / (stem + ".stdout")).write_bytes(result.stdout)
            (directory / (stem + ".stderr")).write_bytes(result.stderr)
            (directory / (stem + ".command.json")).write_text(json.dumps({"argv": argv, "cwd": str(ROOT),
                "exit_code": result.returncode}, indent=2), encoding="utf-8")
        return result

    def issue(self, scenario="s10-10", study=None, **kwargs):
        study = study or self.study
        before = snapshot(study)
        result = self.cli("tools.qa.rd72_answer_request", "--study", study, "--scenario-id", scenario, **kwargs)
        self.assertEqual(before, snapshot(study))
        self.assertNotIn(str(study).encode(), result.stdout + result.stderr)
        return result

    def check(self, answer, study=None, **kwargs):
        return self.cli("tools.qa.rd72_answer_check", "--study", study or self.study,
                        "--answer", json.dumps(answer), **kwargs)

    def reject(self, code, classification, scenario="s10-10", **kwargs):
        result = self.issue(scenario, **kwargs)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(result.stderr)["error"]["classification"], classification)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_synthetic_four_scenarios_twelve_supported(self):
        for scenario in ("s10-10", "s10-12", "s20-10", "s20-12"):
            result = self.issue(scenario, label=scenario)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            payload = json.loads(result.stdout)
            self.assertEqual(payload["scientific_validation"], "unvalidated")
            self.assertEqual(set(payload["cases"]), set(request.ROLES))
            self.assertLessEqual(len(result.stdout), request.MAX_OUTPUT_BYTES)
            for other in ("s10-10", "s10-12", "s20-10", "s20-12"):
                if other != scenario:
                    self.assertNotIn(other.encode(), result.stdout)
            checked = self.check(fill_request(payload), label=scenario + "-check")
            self.assertEqual((checked.returncode, checked.stderr), (0, b""))
            self.assertEqual([row["verdict"] for row in json.loads(checked.stdout)["results"]], ["supported"] * 3)
            self.assertEqual(result.stdout, self.issue(scenario, label=scenario + "-repeat").stdout)

    def test_blank_template_is_not_an_answer(self):
        payload = json.loads(self.issue().stdout)
        with self.assertRaises(AnswerInputError):
            parse_answer_text(json.dumps(payload["answer_template"]))
        self.assertEqual(self.check(payload["answer_template"]).returncode, 2)
        self.assertNotIn("savings_W", payload)
        self.assertNotIn("preferred", payload)

    def test_wrong_winner_watts_identity_and_cross_scenario(self):
        answer = fill_request(json.loads(self.issue().stdout))
        bad = deepcopy(answer)
        bad["assertions"][2]["value"] = "lower_drag"
        swapped = self.check(bad, label="swapped")
        self.assertEqual(swapped.returncode, 1)
        self.assertEqual(json.loads(swapped.stdout)["results"][2]["verdict"], "contradicted")
        bad = deepcopy(answer)
        bad["assertions"][0]["value"] += 1
        wrong = self.check(bad, label="watts")
        self.assertEqual(wrong.returncode, 1)
        self.assertEqual(json.loads(wrong.stdout)["results"][0]["verdict"], "contradicted")
        for key in ("study_identity", "index_sha256"):
            bad = deepcopy(answer)
            bad[key] = "0" * 64
            self.assertEqual(self.check(bad, label=key).returncode, 2)
        bad = deepcopy(answer)
        for item in bad["assertions"]:
            item["scenario_id"] = "s20-10"
        crossed = self.check(bad, label="cross-scenario")
        self.assertEqual(crossed.returncode, 1)
        self.assertIn("contradicted", [r["verdict"] for r in json.loads(crossed.stdout)["results"]])
        for item in bad["assertions"]:
            item["scenario_id"] = "unknown"
        unknown = self.check(bad, label="unknown")
        self.assertEqual(unknown.returncode, 1)
        self.assertEqual({r["verdict"] for r in json.loads(unknown.stdout)["results"]}, {"insufficient"})

    def test_exact_decimal_literals_survive_filling(self):
        answer = fill_request(json.loads(self.issue("s20-10").stdout))
        text = json.dumps(answer)
        parsed = parse_answer_text(text)
        self.assertEqual(parsed["assertions"][0]["value"], Decimal(str(answer["assertions"][0]["value"])))
        self.assertEqual(self.check(answer).returncode, 0)

    def test_unknown_and_unsafe_ids_are_private(self):
        self.reject(3, "unknown_scenario", "unknown")
        for value in ("../SECRET", "私密", "x" * 65, "SECRET\nfile", "C:/SECRET"):
            self.reject(2, "invalid_scenario_id", value, label="unsafe-" + str(len(value)))

    def test_missing_role(self):
        definition = fixture_definition()
        definition["candidates"] = definition["candidates"][:2]
        definition["comparison_groups"][0]["candidate_ids"] = ["baseline", "lighter"]
        root = Path(self.temp.name) / "missing-role"
        root.mkdir()
        self.reject(4, "missing_role", study=create_study(root, definition))

    def test_missing_record_and_execution(self):
        payload = json.loads(self.issue().stdout)
        case = payload["cases"]["baseline"]["case_id"]
        (self.study / "cases" / case / "result.csv").unlink()
        self.reject(4, "incomplete_record", label="missing-csv")
        (self.study / "execution.json").unlink()
        self.reject(2, "invalid_evidence", label="missing-execution")

    def test_partial_execution_and_corrupt_native_record(self):
        receipt = self.study / "execution.json"
        original = receipt.read_bytes()
        execution = json.loads(original)
        execution["status"] = execution["cases"][0]["status"] = "failed"
        execution["cases"][0]["reason"] = "PRIVATE_PARTIAL_REASON"
        receipt.write_text(json.dumps(execution), encoding="utf-8")
        self.reject(4, "incomplete_execution", label="partial-execution")
        receipt.write_bytes(original)
        case = execution["cases"][0]["case_id"]
        csv = self.study / "cases" / case / "result.csv"
        csv.write_bytes(csv.read_bytes() + b"PRIVATE_CORRUPT_RECORD\n")
        self.reject(2, "invalid_evidence", label="corrupt-csv")

    def test_argument_errors_are_bounded(self):
        for args in ((), ("--study", "C:/PRIVATE_PATH", "--scenario-id", "ok", "--PRIVATE"),
                     ("--stu", "C:/PRIVATE_PATH", "--scenario-id", "ok")):
            result = self.cli("tools.qa.rd72_answer_request", *args, label="arguments-" + str(len(args)))
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertEqual(json.loads(result.stderr)["error"]["classification"], "invalid_arguments")
            self.assertNotIn(b"PRIVATE", result.stderr)

    def test_nonzero_grade_and_incomparable(self):
        for name in ("grade", "comparison"):
            definition = fixture_definition()
            if name == "grade":
                definition["baseline"]["road-grade"]["value"] = 0.01
            else:
                definition["comparison_groups"] = []
            root = Path(self.temp.name) / name
            root.mkdir()
            self.reject(5, "inapplicable_initial_sample" if name == "grade" else "incomparable_roles",
                        study=create_study(root, definition), label=name)

    def test_corrupt_index_and_definition(self):
        encoded = encoded_index(inspect_study(self.study))
        directory = self.study / "indexes"
        directory.mkdir()
        index = directory / (hashlib.sha256(encoded).hexdigest() + ".json")
        index.write_bytes(encoded)
        self.assertEqual(self.issue(label="sealed-valid").returncode, 0)
        index.write_bytes(encoded + b" ")
        self.reject(2, "invalid_evidence", label="sealed-corrupt")
        index.unlink()
        (self.study / "definition.json").write_bytes(b'{"schema":"PRIVATE_INPUT_SECRET"}')
        self.reject(2, "invalid_evidence", label="definition-corrupt")

    def test_restricted_encoding_and_free_text_privacy(self):
        definition = fixture_definition()
        definition["title"] = "SECRET C:/Private/自由注释"
        for parameter in definition["baseline"].values():
            parameter["reference"] = "PRIVATE_UNREVIEWED_TEXT"
        root = Path(self.temp.name) / "private"
        root.mkdir()
        study = create_study(root, definition)
        env = dict(os.environ, PYTHONIOENCODING="ascii:strict")
        result = self.issue(study=study, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertTrue(result.stdout.isascii())
        self.assertNotIn(b"PRIVATE", result.stdout)
        self.assertNotIn(b"SECRET", result.stdout)

    def test_no_process_network_or_study_writes(self):
        before = snapshot(self.study)
        stdout, stderr = StringIO(), StringIO()
        with (patch("subprocess.Popen", side_effect=AssertionError("external process")),
              patch("socket.socket", side_effect=AssertionError("network")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            code = request.main(["--study", str(self.study), "--scenario-id", "s10-10"])
        self.assertEqual((code, stderr.getvalue()), (0, ""))
        self.assertEqual(before, snapshot(self.study))

    def test_incomplete_execution_and_output_failures(self):
        from tools.qa.rd72_request_evidence import read_evidence
        summary, archive = read_evidence(self.study)
        summary["execution_status"] = "failed"
        with patch.object(request, "read_evidence", return_value=(summary, archive)):
            with self.assertRaises(request.RequestError) as caught:
                request.make_request(self.study, "s10-10")
        self.assertEqual((caught.exception.code, caught.exception.classification), (4, "incomplete_execution"))
        with patch.object(request, "MAX_OUTPUT_BYTES", 100):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = request.main(["--study", str(self.study), "--scenario-id", "s10-10"])
            self.assertEqual((code, out.getvalue()), (2, ""))
        out, err = StringIO(), StringIO()
        with patch.object(out, "write", side_effect=OSError("PRIVATE_PATH")), redirect_stdout(out), redirect_stderr(err):
            code = request.main(["--study", str(self.study), "--scenario-id", "s10-10"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err.getvalue())["error"]["classification"], "output_io")

    def test_line_budget(self):
        for name in ("rd72_answer_request.py", "rd72_request_evidence.py"):
            lines = (ROOT / "tools/qa" / name).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(sum(bool(line.strip()) and not line.lstrip().startswith("#") for line in lines), 250)

    @unittest.skipUnless(os.environ.get("RD72_REQUEST_REAL_STUDY"), "explicit read-only #117 study not selected")
    def test_real_four_scenarios_twelve_supported(self):
        study = Path(os.environ["RD72_REQUEST_REAL_STUDY"])
        before = snapshot(study)
        verdicts = []
        for scenario in ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12"):
            result = self.issue(scenario, study, label=scenario)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            payload = json.loads(result.stdout)
            checked = self.check(fill_request(payload), study, label=scenario + "-check")
            self.assertEqual((checked.returncode, checked.stderr), (0, b""))
            verdicts.extend(row["verdict"] for row in json.loads(checked.stdout)["results"])
        self.assertEqual(verdicts, ["supported"] * 12)
        answer = fill_request(json.loads(self.issue("v60_rr10", study, label="negative-source").stdout))
        wrong = deepcopy(answer)
        choice = wrong["assertions"][2]
        choice["value"] = "lower_drag" if choice["value"] == "lighter" else "lighter"
        swapped = self.check(wrong, study, label="swapped")
        self.assertEqual(swapped.returncode, 1)
        self.assertEqual(json.loads(swapped.stdout)["results"][2]["verdict"], "contradicted")
        wrong = deepcopy(answer)
        wrong["assertions"][0]["value"] += 1
        self.assertEqual(self.check(wrong, study, label="watts").returncode, 1)
        for key in ("study_identity", "index_sha256"):
            wrong = deepcopy(answer)
            wrong[key] = "0" * 64
            self.assertEqual(self.check(wrong, study, label=key).returncode, 2)
        wrong = deepcopy(answer)
        for item in wrong["assertions"]:
            item["scenario_id"] = "v100_rr10"
        crossed = self.check(wrong, study, label="cross-scenario")
        self.assertEqual(crossed.returncode, 1)
        self.assertIn("contradicted", [row["verdict"] for row in json.loads(crossed.stdout)["results"]])
        self.assertEqual(before, snapshot(study))


if __name__ == "__main__":
    unittest.main()
