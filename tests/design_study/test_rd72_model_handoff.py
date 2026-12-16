"""Handoff contract against the real strict review. Not a JSON Schema validator."""

import ast
from copy import deepcopy
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import unittest

from tests.design_study.test_rd72_answer_request import fill_request
from tests.design_study.test_road_load import create_study
from tools.qa import rd72_answer_request as request
from tools.qa.rd72_answer_input import (
    ALLOWED_PREFERRED,
    ALLOWED_TYPES,
    MAX_ANSWER_BYTES,
    MAX_ASSERTIONS,
    MAX_SAVING_MAGNITUDE,
    ROOT_KEYS,
)

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "tools/qa/rd72/MODEL_HANDOFF.md"
SCHEMA_PATH = ROOT / "tools/qa/rd72/strict-answer.schema.json"
GAPS = (
    "request_binding",
    "identity",
    "duplicate_json_keys",
    "decimal_precision",
    "numeric_correctness",
    "byte_limit",
)
EXPECTED = {
    "reordered_three": {"exit": 0, "status": "supported"},
    "legitimate_tie": {"exit": 0, "status": "supported"},
    "unfilled_template": {"exit": 2, "classification": "invalid_structure"},
    "wrong_scenario": {"exit": 4, "classification": "scope_mismatch"},
    "missing_assertion": {"exit": 4, "classification": "scope_mismatch", "generic_checker_may_exit": 0},
    "low_precision_saving": {"exit": 1, "status": "content_mismatch"},
    "extra_attribute": {"exit": 2, "classification": "invalid_structure"},
    "content_error": {"exit": 1, "status": "content_mismatch"},
    "false_tie": {"exit": 1, "status": "content_mismatch"},
    "display_decimals": {"exit": 4, "classification": "scope_mismatch", "generic_checker_may_exit": 0},
    "abstain_is_not_supported": {"exit": 2, "classification": "invalid_structure"},
    "byte_limit_exceeded": {"exit": 2, "classification": "invalid_structure"},
    "duplicate_key": {"exit": 2, "classification": "invalid_structure"},
    "identity_mismatch": {"exit": 3, "classification": "identity_mismatch"},
    "bom": {"exit": 2, "classification": "invalid_structure"},
}
INSTRUCTION_BITS = (
    "只处理", "请求 JSON", "原始", "求解器", "数据", "命令", "只返回", "answer_template",
    "三个", "null", "display_decimals", "任意顺序", "tie", "舍入", "伪造", "放弃",
    "rd72-answer-abstain-1", "supported", "不要预先指定方向",
)


def schema_keys(node):
    found = set()
    if isinstance(node, dict):
        found.update(node)
        for value in node.values():
            found.update(schema_keys(value))
    elif isinstance(node, list):
        for value in node:
            found.update(schema_keys(value))
    return found


def property_names(node):
    found = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            found.update(props)
        for value in node.values():
            found.update(property_names(value))
    elif isinstance(node, list):
        for value in node:
            found.update(property_names(value))
    return found


def _lf(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fences(text):
    return [(lang.strip(), body) for lang, body in re.findall(r"```([^\n]*)\n(.*?)```", _lf(text), re.S)]


def here_bodies(text):
    return re.findall(r"@'\n(.*?)\n'@", _lf(text), re.S)


def heredoc_bodies(text):
    found = re.findall(r"<<'PY'\n(.*)\nPY\s*$", _lf(text), re.S)
    return found


_REVIEW_LINE = (
    'python -B -m tools.qa.rd72_answer_review --study "$STUDY_DIR" '
    '--scenario-id "$SCENARIO_ID" --answer "$OUT_DIR/answer.json"'
)


def handoff_runner(platform_name, bash_path):
    """Choose the process that runs one copied sh block. Does not start it.

    Native Windows never receives bash, including when bash_path is WSL.
    POSIX keeps bash.
    """
    if platform_name == "win32":
        return {
            "platform": "win32",
            "runner": "current-python",
            "uses_bash": False,
            "shell": False,
            "bash_path_ignored": bash_path,
            "reason": "native Windows does not pass Windows paths to bash",
        }
    return {
        "platform": platform_name,
        "runner": "bash",
        "uses_bash": True,
        "shell": False,
        "bash_path": bash_path or "bash",
        "reason": "POSIX host runs the copied sh block with bash",
    }


def _is_review_cli_block(body):
    lines = [line.strip() for line in body.strip().splitlines() if line.strip()]
    return lines == ["set -eu", _REVIEW_LINE]


def windows_python_invocation(body, env, platform_name=None):
    """Map one reviewed sh block onto the current Python. No shell."""
    platform_name = sys.platform if platform_name is None else platform_name
    chunks = heredoc_bodies(body)
    if chunks:
        if len(chunks) != 1:
            raise AssertionError("sh block has more than one Python here-doc")
        source = chunks[0] if chunks[0].endswith("\n") else chunks[0] + "\n"
        return {
            "runner": "python-stdin",
            "argv": [sys.executable, "-B", "-"],
            "stdin": source.encode("ascii"),
            "shell": False,
        }
    if not _is_review_cli_block(body):
        raise AssertionError("unrecognized sh block; refusing to guess a shell")
    if platform_name == "win32":
        answer = str(PureWindowsPath(env["OUT_DIR"]) / "answer.json")
    else:
        answer = str(Path(env["OUT_DIR"]) / "answer.json")
    return {
        "runner": "python-cli",
        "argv": [
            sys.executable, "-B", "-m", "tools.qa.rd72_answer_review",
            "--study", env["STUDY_DIR"],
            "--scenario-id", env["SCENARIO_ID"],
            "--answer", answer,
        ],
        "stdin": None,
        "shell": False,
    }


def tree_bytes(root):
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


class ModelHandoffTests(unittest.TestCase):
    def setUp(self):
        evidence = os.environ.get("RD72_HANDOFF_EVIDENCE")
        if evidence:
            directory = Path(evidence)
            directory.mkdir(parents=True, exist_ok=True)
            self.root = Path(mkdtemp(prefix=self._testMethodName + "-", dir=directory))
        else:
            temp = TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.root = Path(temp.name)
        self.study = create_study(self.root)
        self.counter = 0
        self.trace = []
        self.block_runs = []
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    def cli(self, module, *args):
        self.counter += 1
        argv = [sys.executable, "-B", "-m", module, *map(str, args)]
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, env=env)
        row = {"module": module, "argv": argv[1:], "cwd": str(ROOT), "exit": result.returncode,
               "stdout_bytes": len(result.stdout), "stderr_bytes": len(result.stderr)}
        self.trace.append(row)
        if os.environ.get("RD72_HANDOFF_EVIDENCE"):
            stem = self.root / f"cli-{self.counter:03d}"
            stem.with_suffix(".stdout").write_bytes(result.stdout)
            stem.with_suffix(".stderr").write_bytes(result.stderr)
            stem.with_suffix(".command.json").write_text(json.dumps(row, indent=2), encoding="utf-8")
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertNotIn(str(self.study).encode(), result.stdout + result.stderr)
        return result

    def issue(self, scenario):
        result = self.cli("tools.qa.rd72_answer_request", "--study", self.study, "--scenario-id", scenario)
        self.assertEqual((result.returncode, result.stderr), (0, b""), scenario)
        payload = json.loads(result.stdout)
        self.trace.append({"action": "local_fill_from_request_only", "model_score": "NOT_RUN",
                           "scientific_validation": "NOT_RUN"})
        return payload

    def write_payload(self, payload, name=None):
        data = payload if isinstance(payload, bytes) else json.dumps(
            payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        if not isinstance(payload, bytes):
            self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
        path = self.root / (name or f"answer-{self.counter:03d}.json")
        path.write_bytes(data)
        return path, data

    def review(self, payload, scenario):
        path, _data = self.write_payload(payload)
        return self.cli("tools.qa.rd72_answer_review", "--study", self.study,
                        "--scenario-id", scenario, "--answer", path)

    def generic(self, payload):
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
        return self.cli("tools.qa.rd72_answer_check", "--study", self.study, "--answer", text)

    def assert_outcome(self, result, key):
        expected = EXPECTED[key]
        claim = self.schema["x-rd72"]["real_review_not_checked_by_this_schema"][key]
        self.assertEqual(result.returncode, expected["exit"], key)
        self.assertEqual(claim["exit"], expected["exit"], key)
        if "classification" in expected:
            self.assertEqual(result.stdout, b"", key)
            body = json.loads(result.stderr)
            self.assertEqual(body["schema"], "rd72-answer-review-1")
            self.assertEqual(body["status"], "rejected")
            self.assertEqual(body["error"]["classification"], expected["classification"])
            self.assertEqual(claim["classification"], expected["classification"])
            self.assertNotEqual(body["status"], "supported")
        else:
            self.assertEqual(result.stderr, b"", key)
            body = json.loads(result.stdout)
            self.assertEqual(body["status"], expected["status"])
            self.assertEqual(claim["status"], expected["status"])
            self.assertEqual(body["scientific_validation"], "unvalidated")
            self.assertEqual(body["schema"], "rd72-answer-review-1")
        if "generic_checker_may_exit" in expected:
            self.assertEqual(claim["generic_checker_may_exit"], expected["generic_checker_may_exit"])
        return json.loads(result.stdout or result.stderr)

    def test_schema_static_contract_matches_parser_and_request(self):
        source = Path(__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"(?m)^\s*(?:import jsonschema|from jsonschema)\b", source))
        defined = [node.name for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)]
        self.assertFalse(any(name.startswith("validate") for name in defined))
        raw = SCHEMA_PATH.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", raw)
        attributes = (SCHEMA_PATH.parent / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("pilot.json -text linguist-generated\n", attributes)
        self.assertIn("strict-answer.schema.json -text\n", attributes)
        self.assertNotIn("autocrlf", attributes)
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        meta = self.schema["x-rd72"]
        self.assertTrue(meta["source_tree_only"])
        self.assertEqual(meta["package_not_used"], "jsonschema")
        self.assertEqual(meta["validator_in_tree"], "none")
        self.assertEqual(meta["do_not_install"], ["jsonschema"])
        self.assertEqual(meta["baseline_commit"], "77747af2d33ad663a185af576ca4429497bcf8e4")
        self.assertEqual(meta["baseline_tree"], "3aefde0a2cbdb1ff51695b5646397f75caf9ed19")
        self.assertNotIn("prefixItems", schema_keys(self.schema))
        assertions = self.schema["properties"]["assertions"]
        self.assertNotIn("items", assertions)
        self.assertEqual((assertions["minItems"], assertions["maxItems"]), (3, 3))
        for clause in assertions["allOf"]:
            self.assertEqual((clause["minContains"], clause["maxContains"]), (1, 1))
            self.assertIn("$ref", clause["contains"])
        self.assertEqual(set(self.schema["required"]), set(ROOT_KEYS))
        self.assertFalse(self.schema["additionalProperties"])
        self.assertEqual(set(self.schema["$defs"]["preferredChoice"]["properties"]["value"]["enum"]),
                         set(ALLOWED_PREFERRED))
        self.assertIn("tie", self.schema["$defs"]["preferredChoice"]["properties"]["value"]["enum"])
        self.assertEqual(meta["roles"]["request"], list(request.ROLES))
        candidates = {
            self.schema["$defs"]["lighterSaving"]["properties"]["candidate_id"]["const"],
            self.schema["$defs"]["lowerDragSaving"]["properties"]["candidate_id"]["const"],
        }
        self.assertEqual(candidates, {"lighter", "lower_drag"})
        self.assertNotIn("baseline", candidates)
        self.assertNotIn("candidate_id", self.schema["$defs"]["preferredChoice"]["properties"])
        self.assertEqual(meta["counts"]["parser_max"], MAX_ASSERTIONS)
        self.assertEqual(meta["counts"]["strict_assertions"], 3)
        saving = self.schema["$defs"]["savingValue"]
        self.assertEqual(saving["type"], "number")
        self.assertEqual(saving["exclusiveMaximum"], 1e100)
        self.assertEqual(MAX_SAVING_MAGNITUDE, 10**100)
        self.assertEqual(set(meta["cannot_express"]), set(GAPS))
        self.assertEqual(meta["cannot_express"]["byte_limit"]["max_answer_bytes"], MAX_ANSWER_BYTES)
        self.assertEqual(meta["cannot_express"]["byte_limit"]["read_limit"], MAX_ANSWER_BYTES + 1)
        names = property_names(self.schema["$defs"])
        for omitted in ("display_decimals", "unit", "receipt_index"):
            self.assertNotIn(omitted, names)
            self.assertIn(omitted, meta["strict_omissions"])
        defs_text = json.dumps(self.schema["$defs"])
        for kind in ALLOWED_TYPES - {"saving_W", "preferred"}:
            self.assertNotIn(kind, defs_text)
        payload = request.make_request(self.study, "s10-12")
        self.assertEqual(meta["tie"]["rule"], payload["calculation"]["preferred_rule"])
        self.assertTrue(meta["tie"]["schema_does_not_compare_numbers"])
        self.assertEqual(set(EXPECTED), set(meta["real_review_not_checked_by_this_schema"]))

    def test_request_to_strict_review_path_reorder_and_legitimate_tie(self):
        before = {path.relative_to(self.study).as_posix(): path.read_bytes()
                  for path in self.study.rglob("*") if path.is_file()}
        doc = DOC.read_text(encoding="utf-8")
        self.assertIn("任意顺序", doc)
        self.assertNotIn("prefixItems", schema_keys(self.schema))
        tie_answer = None
        for scenario in ("s10-10", "s10-12", "s20-10", "s20-12"):
            payload = self.issue(scenario)
            self.assertEqual(payload["scientific_validation"], "unvalidated")
            self.assertNotIn(str(self.study).encode(), json.dumps(payload).encode())
            answer = fill_request(payload)
            orders = permutations(range(3)) if scenario == "s10-12" else ((2, 1, 0),)
            for order in orders:
                trial = deepcopy(answer)
                trial["assertions"] = [trial["assertions"][index] for index in order]
                result = self.review(trial, scenario)
                self.assert_outcome(result, "reordered_three")
                body = json.loads(result.stdout)
                self.assertEqual([row["verdict"] for row in body["results"]], ["supported", "supported", "supported"])
                self.assertEqual([row["assertion_id"] for row in body["results"]],
                                 [item["id"] for item in trial["assertions"]])
            if scenario == "s10-12":
                choice = next(item for item in answer["assertions"] if item["id"] == "choice")
                self.assertEqual(choice["value"], "tie")
                tie_answer = answer
        self.assertIsNotNone(tie_answer)
        self.assert_outcome(self.review(tie_answer, "s10-12"), "legitimate_tie")
        self.assertEqual(self.trace[0]["module"], "tools.qa.rd72_answer_request")
        self.assertEqual(self.trace[1]["action"], "local_fill_from_request_only")
        self.assertEqual(self.trace[1]["model_score"], "NOT_RUN")
        self.assertEqual(self.trace[1]["scientific_validation"], "NOT_RUN")
        self.assertEqual(self.trace[2]["module"], "tools.qa.rd72_answer_review")
        self.assertNotIn("Popen", (ROOT / "tools/qa/rd72_answer_request.py").read_text(encoding="utf-8"))
        self.assertNotIn("Popen", (ROOT / "tools/qa/rd72_answer_review.py").read_text(encoding="utf-8"))
        self.assertEqual(before, {path.relative_to(self.study).as_posix(): path.read_bytes()
                                  for path in self.study.rglob("*") if path.is_file()})
        if os.environ.get("RD72_HANDOFF_EVIDENCE"):
            (self.root / "path.json").write_text(json.dumps({
                "native_solver": "not_used",
                "python": sys.version,
                "platform": platform.platform(),
                "verified_windows_python": "3.12.6",
                "model_score": "NOT_RUN",
                "scientific_validation": "NOT_RUN",
                "steps": self.trace[:3],
            }, indent=2), encoding="utf-8")

    def test_real_reject_status_streams_and_exit_codes(self):
        base_scenario = "s10-10"
        other_scenario = "s20-10"
        base = fill_request(self.issue(base_scenario))
        other = fill_request(self.issue(other_scenario))
        template = request.make_request(self.study, base_scenario)["answer_template"]
        self.assertTrue(all(item["value"] is None for item in template["assertions"]))
        self.assert_outcome(self.review(template, base_scenario), "unfilled_template")
        self.assert_outcome(self.review(other, base_scenario), "wrong_scenario")

        missing = deepcopy(base)
        missing["assertions"] = [item for item in missing["assertions"] if item["type"] == "preferred"]
        self.assertEqual(self.generic(missing).returncode, EXPECTED["missing_assertion"]["generic_checker_may_exit"])
        self.assert_outcome(self.review(missing, base_scenario), "missing_assertion")

        coarse_source = deepcopy(other)
        saving = next(item for item in coarse_source["assertions"] if item["id"] == "lighter_saving")
        exact = saving["value"]
        coarse = round(exact, 3)
        self.assertNotEqual(coarse, exact)
        bound = self.schema["$defs"]["savingValue"]["exclusiveMaximum"]
        self.assertLess(abs(coarse), bound)
        self.assertLess(abs(exact), bound)
        self.assertIn("decimal_precision", self.schema["x-rd72"]["cannot_express"])
        saving["value"] = coarse
        low = self.review(coarse_source, other_scenario)
        self.assert_outcome(low, "low_precision_saving")
        self.assertIn("contradicted", {row["verdict"] for row in json.loads(low.stdout)["results"]})

        extra = deepcopy(base)
        extra["assertions"][0]["unit"] = "W"
        self.assert_outcome(self.review(extra, base_scenario), "extra_attribute")

        wrong = deepcopy(base)
        watt = next(item for item in wrong["assertions"] if item["type"] == "saving_W")
        watt["value"] = watt["value"] + 1
        content = self.review(wrong, base_scenario)
        self.assert_outcome(content, "content_error")
        self.assertIn("contradicted", {row["verdict"] for row in json.loads(content.stdout)["results"]})

        false_tie = deepcopy(other)
        next(item for item in false_tie["assertions"] if item["id"] == "choice")["value"] = "tie"
        self.assertNotEqual(next(item["value"] for item in other["assertions"] if item["id"] == "choice"), "tie")
        self.assertIn("tie", self.schema["$defs"]["preferredChoice"]["properties"]["value"]["enum"])
        self.assert_outcome(self.review(false_tie, other_scenario), "false_tie")

        rounded = deepcopy(other)
        row = next(item for item in rounded["assertions"] if item["id"] == "lighter_saving")
        row["value"] = round(row["value"], 3)
        row["display_decimals"] = 3
        self.assertEqual(self.generic(rounded).returncode, EXPECTED["display_decimals"]["generic_checker_may_exit"])
        self.assert_outcome(self.review(rounded, other_scenario), "display_decimals")

        abstain = {"schema": "rd72-answer-abstain-1", "status": "abstain"}
        self.assert_outcome(self.review(abstain, base_scenario), "abstain_is_not_supported")

        raw = json.dumps(base, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        exact_limit = raw + b" " * (MAX_ANSWER_BYTES - len(raw))
        self.assertEqual(len(exact_limit), MAX_ANSWER_BYTES)
        self.assert_outcome(self.review(exact_limit, base_scenario), "reordered_three")
        self.assert_outcome(self.review(exact_limit + b" ", base_scenario), "byte_limit_exceeded")
        duplicate = raw.replace(b'"schema":"rd72-answer-check-1"',
                                b'"schema":"rd72-answer-check-1","schema":"rd72-answer-check-1"', 1)
        self.assert_outcome(self.review(duplicate, base_scenario), "duplicate_key")
        self.assert_outcome(self.review(b"\xef\xbb\xbf" + raw, base_scenario), "bom")
        shifted = deepcopy(base)
        shifted["study_identity"] = "0" * 64
        self.assert_outcome(self.review(shifted, base_scenario), "identity_mismatch")

    def execute_copied_block(self, body, env, script_path):
        """POSIX runs bash. Native Windows runs the current Python and never bash."""
        self.counter += 1
        plan = handoff_runner(sys.platform, shutil.which("bash"))
        if plan["uses_bash"]:
            script_path.write_text(body, encoding="utf-8")
            argv = ["bash", str(script_path)]
            stdin = None
            runner = "bash"
        else:
            invocation = windows_python_invocation(body, env)
            argv = invocation["argv"]
            stdin = invocation["stdin"]
            runner = invocation["runner"]
        result = subprocess.run(argv, input=stdin, cwd=ROOT, capture_output=True, env=env)
        record = {
            "runner": runner,
            "shell": False,
            "argv": argv,
            "cwd": str(ROOT),
            "exit": result.returncode,
            "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
            "stderr_sha256": hashlib.sha256(result.stderr).hexdigest(),
            "stdin_sha256": hashlib.sha256(stdin).hexdigest() if stdin else None,
            "platform": sys.platform,
            "bash_path_ignored": plan.get("bash_path_ignored"),
            "wsl_bash_with_windows_paths": "NOT_USED" if not plan["uses_bash"] else "not_applicable",
        }
        self.block_runs.append(record)
        if os.environ.get("RD72_HANDOFF_EVIDENCE"):
            stem = self.root / f"block-{len(self.block_runs):03d}"
            stem.with_suffix(".stdout").write_bytes(result.stdout)
            stem.with_suffix(".stderr").write_bytes(result.stderr)
            stem.with_suffix(".argv.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        return result

    def run_copied_block(self, body, env):
        script = self.root / f"copied-{self.counter + 1}.sh"
        return self.execute_copied_block(body, env, script)

    def test_doc_examples_rerun_and_windows_not_run(self):
        doc = DOC.read_text(encoding="utf-8")
        self.assertFalse(DOC.read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertIsNone(re.search(r"\b[0-9a-f]{64}\b", doc))
        self.assertNotIn("19.999996", doc)
        self.assertNotRegex(doc, r'"value"\s*:\s*-?\d')
        for phrase in ("交给模型", "留在本机", "无 BOM", "UTF-8", "NOT_RUN", "unvalidated",
                       "3.12.6", r"C:\Python312\python.exe", "strict-answer.schema.json",
                       "tools.qa.rd72_answer_request", "tools.qa.rd72_answer_review",
                       "tools.qa.rd72_answer_check", "jsonschema", "请求绑定", "身份",
                       "重复 JSON 键", "十进制精度", "数值正确", "字节上限", "16384",
                       "请求 JSON 里已经带有", "不承诺联网权限", "不承诺数值精度或科学精度",
                       "invalid_evidence"):
            self.assertIn(phrase, doc)
        self.assertNotIn("科学状态留在本机", doc)
        blocks = fences(doc)
        instruction = [body for lang, body in blocks if lang == "text"]
        shells = [body for lang, body in blocks if lang == "sh"]
        windows = [body for lang, body in blocks if lang == "powershell"]
        self.assertEqual(len(instruction), 1)
        self.assertEqual((len(shells), len(windows)), (4, 3))
        for bit in INSTRUCTION_BITS:
            self.assertIn(bit, instruction[0])
        self.assertLess(doc.index("tools.qa.rd72_answer_request"), doc.index("tools.qa.rd72_answer_review"))
        self.assertEqual(here_bodies(windows[0]), heredoc_bodies(shells[0]))
        self.assertEqual(here_bodies(windows[1]), heredoc_bodies(shells[1]))
        self.assertIn("$capture | & $py -B -", windows[0])
        self.assertIn("xb", here_bodies(windows[0])[0])
        self.assertIn("SystemExit(proc.returncode)", here_bodies(windows[0])[0])
        save_windows = next(body for body in windows if "answer.json" in body and "rd72_answer_review" in body)
        self.assertIn("UTF8Encoding", save_windows)
        self.assertIn("$false", save_windows)
        self.assertIn("CreateNew", save_windows)
        self.assertIn("relative_to", save_windows)
        self.assertNotIn("Invoke-Expression", save_windows)
        for body in windows:
            self.assertIn(r"C:\Python312\python.exe", body)
            self.assertIn("| & $py -B -", body)
            self.assertNotIn("Out-File", body)
            self.assertNotIn(">", body)
            self.assertNotIn("OutputEncoding", body)
            self.assertNotIn("PYTHONUTF8", body)
            self.assertNotIn("PYTHONIOENCODING", body)
            self.assertNotRegex(body, r"(?:^|\s)-c(?:\s|$)")
            for chunk in here_bodies(body):
                chunk.encode("ascii")
                ast.parse(chunk)
        for body in shells:
            self.assertNotIn("rd72_answer_check", body)
            self.assertNotIn(">", body)
            for chunk in heredoc_bodies(body):
                chunk.encode("ascii")
                ast.parse(chunk)

        not_run = []
        if sys.platform != "win32":
            for body in windows:
                not_run.append({"status": "NOT_RUN", "reason": "host is not Windows", "command": "powershell"})
                self.assertIn("python.exe", body)
        else:
            exe = shutil.which("powershell") or shutil.which("pwsh")
            verified = Path(r"C:\Python312\python.exe")
            if exe is None or not verified.is_file():
                reason = "Windows PowerShell interpreter missing" if exe is None else "verified Python 3.12.6 is absent"
                not_run.extend({"status": "NOT_RUN", "reason": reason, "command": "powershell"} for _body in windows)
            else:
                self.assertTrue(exe)
                not_run.extend({
                    "status": "NOT_RUN",
                    "reason": "PowerShell is present; this test does not launch the interactive paste (C26)",
                    "command": "powershell",
                } for _body in windows)
        self.assertEqual(len(not_run), len(windows))
        self.assertTrue(all(item["status"] == "NOT_RUN" for item in not_run))

        study_root = self.root / "研究 目录"
        study_root.mkdir()
        study = create_study(study_root)
        parent = self.root / "out dir"
        parent.mkdir()
        out = parent / "case 1"
        note = "中文说明，不要执行 python -c \"print(123)\""
        env = os.environ.copy()
        env.update(STUDY_DIR=str(study), SCENARIO_ID="s10-12", OUT_DIR=str(out),
                   NOTE_TEXT=note, PYTHONDONTWRITEBYTECODE="1")
        self.assertIn(" ", str(study))
        self.assertIn(" ", str(out))
        ran = []
        payload = None
        before = tree_bytes(study)
        for index, body in enumerate(shells, start=1):
            if "ANSWER_TEXT" in body:
                self.assertIsNotNone(payload)
                answer = fill_request(payload)
                self.assertEqual(next(item["value"] for item in answer["assertions"] if item["id"] == "choice"), "tie")
                env["ANSWER_TEXT"] = json.dumps(answer, ensure_ascii=True, separators=(",", ":"))
                ran.append({"action": "local_fill_from_request_only", "model_score": "NOT_RUN",
                            "scientific_validation": "NOT_RUN"})
            script = out.parent / f"example-{index}.sh"
            result = self.execute_copied_block(body, env, script)
            ran.append({
                "script": script.name,
                "runner": self.block_runs[-1]["runner"],
                "argv": self.block_runs[-1]["argv"],
                "shell": False,
                "exit": result.returncode,
                "stdout_sha256": self.block_runs[-1]["stdout_sha256"],
                "stderr_sha256": self.block_runs[-1]["stderr_sha256"],
            })
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
            self.assertNotIn(b"Traceback", result.stderr)
            if "rd72_answer_request" in body:
                request_bytes = (out / "request.json").read_bytes()
                self.assertEqual((out / "request.stdout").read_bytes(), request_bytes)
                self.assertEqual((out / "request.stderr").read_bytes(), b"")
                self.assertFalse(request_bytes.startswith(b"\xef\xbb\xbf"))
                self.assertTrue(request_bytes.startswith(b"{"))
                self.assertNotIn(str(study).encode(), request_bytes)
                payload = json.loads(request_bytes)
                self.assertEqual(payload["scientific_validation"], "unvalidated")
                self.assertIn("sha256", payload["execution"])
                self.assertTrue(all(item["value"] is None for item in payload["answer_template"]["assertions"]))
            if "ANSWER_TEXT" in body:
                self.assertEqual((out / "answer.json").read_bytes(), env["ANSWER_TEXT"].encode("ascii"))
                self.assertEqual((out / "note.txt").read_bytes(), note.encode("utf-8"))
                self.assertFalse((out / "answer.json").read_bytes().startswith(b"\xef\xbb\xbf"))
            if "rd72_answer_review" in body:
                self.assertEqual(result.stderr, b"")
                reviewed = json.loads(result.stdout)
                self.assertEqual(reviewed["status"], "supported")
                self.assertEqual(reviewed["scientific_validation"], "unvalidated")
                self.assertEqual([row["verdict"] for row in reviewed["results"]], ["supported"] * 3)
        self.assertEqual(before, tree_bytes(study))
        exits = [item["exit"] for item in ran if "exit" in item]
        on_windows = sys.platform == "win32"
        record = {"model_score": "NOT_RUN", "scientific_validation": "NOT_RUN",
                  "python": platform.python_version(), "platform": platform.platform(),
                  "verified_windows_python": "3.12.6",
                  "python_difference": None if platform.python_version() == "3.12.6" else platform.python_version(),
                  "windows_commands": not_run, "doc_examples": ran,
                  "study_path_has_space": " " in str(study), "out_path_has_space": " " in str(out),
                  "host_shell": {
                      "posix_bash": "NOT_RUN" if on_windows else "RAN",
                      "windows_python": "RAN" if on_windows else "NOT_RUN",
                      "windows_powershell_interactive": "NOT_RUN",
                      "wsl_bash_with_windows_paths": "NOT_USED",
                      "windows_native_host": "RAN" if on_windows else "NOT_RUN",
                      "note": (
                          "Windows native ran the current Python. PowerShell interactive paste is C26 and was not executed."
                          if on_windows else
                          "This host is not Windows. Linux did not run Windows. The bash run is not a Windows verification."
                      ),
                  }}
        if os.environ.get("RD72_HANDOFF_EVIDENCE"):
            (self.root / "doc-rerun.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        self.assertEqual(record["model_score"], "NOT_RUN")
        self.assertEqual(record["scientific_validation"], "NOT_RUN")
        self.assertEqual([item["status"] for item in record["windows_commands"]], ["NOT_RUN"] * len(windows))
        self.assertEqual(record["host_shell"]["windows_powershell_interactive"], "NOT_RUN")
        self.assertEqual(record["host_shell"]["wsl_bash_with_windows_paths"], "NOT_USED")
        runners = [item["runner"] for item in ran if "runner" in item]
        if on_windows:
            self.assertEqual(record["host_shell"]["posix_bash"], "NOT_RUN")
            self.assertEqual(record["host_shell"]["windows_python"], "RAN")
            self.assertEqual(runners, ["python-stdin", "python-stdin", "python-stdin", "python-cli"])
            self.assertTrue(all(part != "bash" for item in ran if "argv" in item for part in item["argv"]))
        else:
            self.assertEqual(record["host_shell"]["posix_bash"], "RAN")
            self.assertEqual(record["host_shell"]["windows_python"], "NOT_RUN")
            self.assertEqual(record["host_shell"]["windows_native_host"], "NOT_RUN")
            self.assertEqual(runners, ["bash", "bash", "bash", "bash"])
        self.assertEqual(exits, [0, 0, 0, 0])

    def test_copied_blocks_protect_existing_files_and_missing_study(self):
        shells = [body for lang, body in fences(DOC.read_text(encoding="utf-8")) if lang == "sh"]
        extract = next(body for body in shells if "rd72_answer_request" in body)
        save = next(body for body in shells if "ANSWER_TEXT" in body)
        before = tree_bytes(self.study)
        rows = []

        def run(body, **updates):
            env = os.environ.copy()
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env.update(updates)
            result = self.run_copied_block(body, env)
            self.assertNotIn(b"Traceback", result.stderr)
            latest = self.block_runs[-1]
            rows.append({
                "exit": result.returncode,
                "out": updates.get("OUT_DIR", ""),
                "runner": latest["runner"],
                "argv": latest["argv"],
                "shell": False,
                "stdout_sha256": latest["stdout_sha256"],
                "stderr_sha256": latest["stderr_sha256"],
            })
            return result

        missing = self.root / "缺失 档案"
        out_missing = self.root / "缺失 输出"
        result = run(extract, STUDY_DIR=str(missing), SCENARIO_ID="s10-12", OUT_DIR=str(out_missing))
        self.assertEqual(result.returncode, 2)
        self.assertFalse(missing.exists())
        self.assertFalse((out_missing / "request.json").exists())
        self.assertEqual((out_missing / "request.stdout").read_bytes(), b"")
        rejected = json.loads((out_missing / "request.stderr").read_bytes())
        self.assertEqual(rejected["schema"], "rd72-answer-request-1")
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["error"]["classification"], "invalid_evidence")
        self.assertIn(" ", str(missing))
        self.assertIn(" ", str(out_missing))

        inside = self.study / "inside out"
        result = run(extract, STUDY_DIR=str(self.study), SCENARIO_ID="s10-12", OUT_DIR=str(inside))
        self.assertEqual(result.returncode, 2)
        self.assertFalse(inside.exists())

        orphan = self.root / "no parent" / "child"
        result = run(extract, STUDY_DIR=str(self.study), SCENARIO_ID="s10-12", OUT_DIR=str(orphan))
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "no parent").exists())

        dup_parent = self.root / "dup dir"
        dup_parent.mkdir()
        dup = dup_parent / "case 1"
        result = run(extract, STUDY_DIR=str(self.study), SCENARIO_ID="s10-10", OUT_DIR=str(dup))
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertIn(" ", str(dup))
        kept = {name: (dup / name).read_bytes() for name in ("request.json", "request.stdout", "request.stderr")}
        self.assertTrue(kept["request.json"].startswith(b"{"))
        self.assertFalse(kept["request.json"].startswith(b"\xef\xbb\xbf"))
        self.assertEqual(kept["request.stderr"], b"")
        result = run(extract, STUDY_DIR=str(self.study), SCENARIO_ID="s10-10", OUT_DIR=str(dup))
        self.assertEqual(result.returncode, 2)
        for name, data in kept.items():
            self.assertEqual((dup / name).read_bytes(), data)

        old = self.root / "旧 文件"
        old.mkdir()
        seeded = {
            "request.json": "{\"schema\":\"keep-old\"}\n".encode("ascii"),
            "request.stderr": "keep-stderr".encode("ascii"),
            "answer.json": "keep-answer".encode("ascii"),
        }
        for name, data in seeded.items():
            (old / name).write_bytes(data)
        result = run(extract, STUDY_DIR=str(self.study), SCENARIO_ID="s10-10", OUT_DIR=str(old))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(sorted(path.name for path in old.iterdir()), sorted(seeded))
        for name, data in seeded.items():
            self.assertEqual((old / name).read_bytes(), data)

        answer_text = "{\"schema\":\"rd72-answer-abstain-1\",\"status\":\"abstain\"}"
        result = run(save, STUDY_DIR=str(self.study), OUT_DIR=str(self.study), ANSWER_TEXT=answer_text)
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.study / "answer.json").exists())
        self.assertFalse((self.study / "note.txt").exists())

        note = "中文说明 $(echo hacked)"
        result = run(save, STUDY_DIR=str(self.study), OUT_DIR=str(dup), ANSWER_TEXT=answer_text, NOTE_TEXT=note)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertEqual((dup / "answer.json").read_bytes(), answer_text.encode("utf-8"))
        self.assertEqual((dup / "note.txt").read_bytes(), note.encode("utf-8"))
        result = run(save, STUDY_DIR=str(self.study), OUT_DIR=str(dup),
                     ANSWER_TEXT="{\"schema\":\"replaced\"}", NOTE_TEXT="新的说明")
        self.assertEqual(result.returncode, 2)
        self.assertEqual((dup / "answer.json").read_bytes(), answer_text.encode("utf-8"))
        self.assertEqual((dup / "note.txt").read_bytes(), note.encode("utf-8"))
        self.assertEqual(before, tree_bytes(self.study))
        on_windows = sys.platform == "win32"
        if on_windows:
            self.assertTrue(rows)
            self.assertTrue(all(row["runner"] == "python-stdin" for row in rows))
            self.assertTrue(all(part != "bash" for row in rows for part in row["argv"]))
        else:
            self.assertTrue(all(row["runner"] == "bash" and row["argv"][0] == "bash" for row in rows))
        self.assertTrue(all(row["shell"] is False for row in rows))
        if os.environ.get("RD72_HANDOFF_EVIDENCE"):
            (self.root / "protection.json").write_text(json.dumps({
                "model_score": "NOT_RUN",
                "scientific_validation": "NOT_RUN",
                "windows_powershell": "NOT_RUN",
                "posix_bash": "NOT_RUN" if on_windows else "RAN",
                "windows_python": "RAN" if on_windows else "NOT_RUN",
                "wsl_bash_with_windows_paths": "NOT_USED",
                "windows_native_host": "RAN" if on_windows else "NOT_RUN",
                "note": (
                    "This host is not Windows. Linux did not run Windows."
                    if not on_windows else
                    "Windows native ran the current Python. PowerShell was not launched."
                ),
                "rows": rows,
            }, indent=2), encoding="utf-8")


    def test_platform_branch_refuses_bash_for_windows_paths(self):
        source = Path(__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"shell\s*=\s*True", source))
        shells = [body for lang, body in fences(DOC.read_text(encoding="utf-8")) if lang == "sh"]
        self.assertEqual(len(shells), 4)
        wsl = r"C:\Windows\System32\bash.exe"
        win = handoff_runner("win32", wsl)
        self.assertFalse(win["uses_bash"])
        self.assertFalse(win["shell"])
        self.assertEqual(win["bash_path_ignored"], wsl)
        self.assertNotEqual(win["runner"], "bash")
        git_bash = r"C:\Program Files\Git\bin\bash.exe"
        self.assertFalse(handoff_runner("win32", git_bash)["uses_bash"])
        posix = handoff_runner("linux", "/usr/bin/bash")
        self.assertTrue(posix["uses_bash"])
        self.assertFalse(posix["shell"])
        self.assertEqual(posix["runner"], "bash")
        env = {
            "STUDY_DIR": r"D:\研究 目录\study",
            "SCENARIO_ID": "s10-12",
            "OUT_DIR": r"D:\out dir\case 1",
        }
        kinds = []
        for body in shells:
            invocation = windows_python_invocation(body, env, platform_name="win32")
            self.assertFalse(invocation["shell"])
            self.assertEqual(invocation["argv"][0], sys.executable)
            self.assertNotIn("bash", invocation["argv"])
            self.assertNotIn("wsl", " ".join(invocation["argv"]).lower())
            kinds.append(invocation["runner"])
            if invocation["runner"] == "python-stdin":
                text = invocation["stdin"].decode("ascii")
                ast.parse(text)
                self.assertEqual(heredoc_bodies(body)[0], text[:-1] if text.endswith("\n") else text)
            else:
                self.assertEqual(invocation["argv"][1:4], ["-B", "-m", "tools.qa.rd72_answer_review"])
                self.assertEqual(invocation["argv"][5], env["STUDY_DIR"])
                self.assertEqual(invocation["argv"][7], env["SCENARIO_ID"])
                self.assertEqual(invocation["argv"][9], "D:\\out dir\\case 1\\answer.json")
                self.assertIn(" ", invocation["argv"][9])
                self.assertIsNone(invocation["stdin"])
        self.assertEqual(kinds, ["python-stdin", "python-stdin", "python-stdin", "python-cli"])
        if sys.platform != "win32":
            report = {
                "windows_native_execution": "NOT_RUN",
                "reason": "This host is not Windows. Inspecting the win32 plan is not a Windows run and is not Windows verification.",
                "host": sys.platform,
                "python": platform.python_version(),
                "verified_windows_python": "3.12.6",
                "python_difference": platform.python_version(),
                "simulation_is_not_verification": True,
                "win32_plan_executed": False,
            }
            self.assertEqual(report["windows_native_execution"], "NOT_RUN")
            self.assertFalse(report["win32_plan_executed"])
            if os.environ.get("RD72_HANDOFF_EVIDENCE"):
                (self.root / "platform-branch.json").write_text(json.dumps({
                    **report,
                    "win32_plan": win,
                    "posix_plan": posix,
                    "ignored_bash": [wsl, git_bash],
                }, indent=2), encoding="utf-8")
        else:
            self.assertFalse(handoff_runner(sys.platform, shutil.which("bash"))["uses_bash"])


if __name__ == "__main__":
    unittest.main()
