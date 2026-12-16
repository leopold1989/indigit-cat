"""Public-pilot checks for the RD72 engineer quickstart.

Runs only commands that do not need a private study directory. PowerShell 5.1
and a local #117 archive are not executed here.

The budget check splits frozen planning, #117 historical consumption, and new
offline native calls. It rejects the doubled "24 runs and 24 replays" wording
even when a correct 12+12 line is also present.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC_PATH = ROOT / "tools" / "qa" / "rd72" / "QUICKSTART.md"
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
FILE_SHA256 = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
COMMIT = "ccb86eb6bb90909e4bbdf2cf546a4bd8c4c7502c"
ALLOWED_HTTP = {
    "https://github.com/leopold1989/indigit-cat/commit/" + COMMIT,
    "https://github.com/leopold1989/indigit-cat/issues/117",
    "https://github.com/leopold1989/indigit-cat/issues/160",
    "https://github.com/leopold1989/indigit-cat/issues/161",
    "https://github.com/leopold1989/indigit-cat/issues/164",
}
SAVE_MARKER = "# rd72-quickstart-exclusive-save"
BASELINE_COMMIT = "df65ce05ad9bf4933016caf79b277a75e1ad1914"
BASELINE_QUICKSTART_SHA256 = "8bdbbbb14d2217bddf16f01493d6b7cb23880f94886f5b30561d5992ad6cfa2d"
PLANNING_LEDGER = "冻结规划：`estimated_runs` 12 + `estimated_replays` 12 = 24 个预留原生槽"
HISTORY_LEDGER = "#117 历史消耗：12 次运行 + 12 次重放，合计 24/24，剩余 0"
OFFLINE_LEDGER = "当前离线新增：0。当前预检不调用原生程序"
INDEX_LEDGER = "静态索引状态与历史回执可以不同"
REPRODUCED_LEDGER = "`reproduced` 不是科学验证"
LEDGER_PHRASES = (
    PLANNING_LEDGER,
    HISTORY_LEDGER,
    OFFLINE_LEDGER,
    INDEX_LEDGER,
    REPRODUCED_LEDGER,
)
ORIGINAL_DOUBLED = "#117 的 24 次运行和 24 次重放都已消费"


def _document() -> str:
    return DOC_PATH.read_text(encoding="utf-8")


def _exclusive_save_source(document: str) -> str:
    match = re.search(
        r"```python\n" + re.escape(SAVE_MARKER) + r"\n(.*?)```",
        document,
        re.DOTALL,
    )
    if match is None:
        raise AssertionError("quickstart is missing the exclusive-save program")
    return SAVE_MARKER + "\n" + match.group(1)


def _run(args: list[str], *, binary: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", *args],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=not binary,
        encoding=None if binary else "utf-8",
    )


def budget_faults(text: str) -> list[str]:
    """Return budget contradictions. This is a sentence scan, not a Markdown parser."""
    faults: list[str] = []
    run_counts = re.findall(r"(\d+)\s*次运行", text)
    replay_counts = re.findall(r"(\d+)\s*次重放", text)
    if set(run_counts) != {"12"}:
        faults.append("run-counts:" + ",".join(run_counts))
    if set(replay_counts) != {"12"}:
        faults.append("replay-counts:" + ",".join(replay_counts))
    estimated_runs = re.findall(r"estimated_runs`\s*(\d+)", text)
    estimated_replays = re.findall(r"estimated_replays`\s*(\d+)", text)
    if not estimated_runs or any(count != "12" for count in estimated_runs):
        faults.append("estimated-runs:" + ",".join(estimated_runs))
    if not estimated_replays or any(count != "12" for count in estimated_replays):
        faults.append("estimated-replays:" + ",".join(estimated_replays))
    for phrase in LEDGER_PHRASES:
        if text.count(phrase) < 2:
            faults.append(f"ledger-count:{text.count(phrase)}:{phrase}")
    if "仍开放的议题" in text:
        faults.append("open-issue-status")
    if re.search(r"尚未实现|功能未实现|还未实现", text):
        faults.append("unimplemented-feature")
    if "本页命令在 Linux" in text or "未在本机运行" in text:
        faults.append("author-platform")
    return faults


def _baseline_quickstart() -> str:
    shown = subprocess.run(
        ["git", "show", f"{BASELINE_COMMIT}:tools/qa/rd72/QUICKSTART.md"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if shown.returncode != 0:
        raise AssertionError(shown.stderr.decode("utf-8", "replace"))
    digest = hashlib.sha256(shown.stdout).hexdigest()
    if digest != BASELINE_QUICKSTART_SHA256:
        raise AssertionError(digest)
    return shown.stdout.decode("utf-8")


class QuickstartDocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.document = _document()

    def test_relative_links_and_anchors_exist(self) -> None:
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", self.document)
        self.assertGreaterEqual(len(links), 16)
        for link in links:
            if link.startswith("https://"):
                self.assertIn(link, ALLOWED_HTTP, link)
                continue
            path_text, _, anchor = link.partition("#")
            target = (DOC_PATH.parent / path_text).resolve()
            self.assertTrue(target.is_file(), link)
            if anchor:
                text = target.read_text(encoding="utf-8")
                self.assertIn(f'id="{anchor}"', text, link)

    def test_keeps_identity_budget_and_existing_issue_links(self) -> None:
        self.assertIn(FILE_SHA256, self.document)
        self.assertIn(STUDY_IDENTITY, self.document)
        self.assertIn("24/24", self.document)
        self.assertIn("unvalidated", self.document)
        self.assertIn("NOT_RUN", self.document)
        for issue in ("117", "160", "161", "164"):
            self.assertIn(f"issues/{issue}", self.document)
        for command in (
            "python -B -m tools.design_study validate --input tools/qa/rd72/pilot.json",
            "python -B -m tools.design_study plan --input tools/qa/rd72/pilot.json",
            "python -B -m tools.design_study preview --input tools/qa/rd72/pilot.json",
            "python -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format html",
            "python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1540",
            "python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --drag-area-m2 0.61",
            "python -B -m tools.qa.rd72_interval --input tools/qa/rd72/pilot.json --crr-min 0.010 --crr-max 0.012",
            "python -B -m tools.qa.rd72_question_check export-cards",
            "python -B -m tools.qa.study_plan_diff --before tools/qa/rd72/pilot.json --after tools/qa/rd72/pilot.json",
        ):
            self.assertIn(command, self.document)

    def test_does_not_cite_other_branch_issues_or_execution_policy(self) -> None:
        for number in ("214", "217", "228"):
            self.assertNotIn(f"issues/{number}", self.document)
            self.assertNotRegex(self.document, rf"(?<!\d)#{number}(?!\d)")
        self.assertNotIn("Set-ExecutionPolicy", self.document)
        fences = re.findall(r"```(?:text|python)\n(.*?)```", self.document, re.DOTALL)
        self.assertTrue(fences)
        for fence in fences:
            self.assertNotIn(">", fence)
            self.assertNotIn("Out-File", fence)
            self.assertNotIn("Set-ExecutionPolicy", fence)

    def test_marks_binary_stdout_and_states_html_capability(self) -> None:
        self.assertIn("二进制 UTF-8", self.document)
        self.assertIn("PowerShell 5.1", self.document)
        self.assertIn('target.open("xb")', self.document)
        self.assertIn("preserved unchanged", self.document)
        self.assertIn("--format brief", self.document)
        self.assertIn("rd72_answer_request", self.document)
        self.assertIn("rd72_answer_review", self.document)
        self.assertIn("rd72_answer_check", self.document)
        self.assertIn("inspect --study", self.document)
        self.assertIn("只有显式 `--format html` 才把 HTML", self.document)
        self.assertIn("不要加 `--seal`", self.document)
        source = _exclusive_save_source(self.document)
        self.assertNotIn(">", source)
        self.assertIn("stdout=subprocess.PIPE", source)

    def test_budget_ledger_rejects_original_and_corrupted_copies(self) -> None:
        self.assertEqual(budget_faults(self.document), [])
        self.assertNotEqual(
            hashlib.sha256(DOC_PATH.read_bytes()).hexdigest(),
            BASELINE_QUICKSTART_SHA256,
        )
        original = _baseline_quickstart()
        self.assertIn(ORIGINAL_DOUBLED, original)
        slipped = original
        for phrase in LEDGER_PHRASES:
            if phrase not in slipped:
                slipped += "\n" + phrase + "\n"
        self.assertIn(HISTORY_LEDGER, slipped)
        self.assertIn(ORIGINAL_DOUBLED, slipped)
        corrupted = self.document.replace(
            "12 次运行 + 12 次重放，合计 24/24，剩余 0",
            "24 次运行 + 24 次重放，合计 48/24，剩余 12",
        )
        self.assertNotEqual(corrupted, self.document)
        with tempfile.TemporaryDirectory(prefix="rd72-g80-budget-") as temporary:
            directory = Path(temporary).resolve()
            self.assertFalse(directory.is_relative_to(ROOT))
            copies = {
                "original.md": original,
                "slipped.md": slipped,
                "corrupted.md": corrupted,
            }
            faults = {}
            for name, text in copies.items():
                path = directory / name
                path.write_text(text, encoding="utf-8", newline="\n")
                faults[name] = budget_faults(path.read_text(encoding="utf-8"))
        self.assertTrue(any(item.startswith("run-counts:") for item in faults["original.md"]))
        self.assertTrue(any(item.startswith("run-counts:") for item in faults["slipped.md"]))
        self.assertNotEqual(faults["slipped.md"], [])
        self.assertTrue(faults["corrupted.md"])


class PublicPilotCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.pilot_hash = hashlib.sha256(cls.pilot_bytes).hexdigest()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def test_validate_plan_and_preview(self) -> None:
        self.assertEqual(self.pilot_hash, FILE_SHA256)
        validate = _run(["-m", "tools.design_study", "validate", "--input", "tools/qa/rd72/pilot.json"])
        self.assertEqual(validate.returncode, 0)
        self.assertEqual(validate.stderr, "")
        payload = json.loads(validate.stdout)
        self.assertEqual(payload["status"], "valid")
        self.assertEqual(payload["case_count"], 12)
        self.assertEqual(payload["study_identity"], STUDY_IDENTITY)

        plan = _run(["-m", "tools.design_study", "plan", "--input", "tools/qa/rd72/pilot.json"])
        self.assertEqual((plan.returncode, plan.stderr), (0, ""))
        planned = json.loads(plan.stdout)
        self.assertEqual(len(planned["cases"]), 12)
        self.assertEqual(planned["estimated_rows"], 48)
        self.assertEqual(planned["estimated_invocations"], 24)
        self.assertEqual(planned["study_identity"], STUDY_IDENTITY)

        preview = _run(["-m", "tools.design_study", "preview", "--input", "tools/qa/rd72/pilot.json"])
        self.assertEqual((preview.returncode, preview.stderr), (0, ""))
        shown = json.loads(preview.stdout)
        self.assertEqual(len(shown["comparisons"]), 8)
        self.assertTrue(all(item["single_variable"] for item in shown["comparisons"]))
        self.assertEqual(shown["invocations_started"], 0)
        self.assertEqual((shown["estimated_runs"], shown["estimated_replays"]), (12, 12))
        self.assertEqual(shown["scientific_validation"], "unvalidated")
        self.assertEqual(shown["study_identity"], STUDY_IDENTITY)
        self.assertEqual(planned["estimated_invocations"], shown["estimated_runs"] + shown["estimated_replays"])
        document = _document()
        planning = (
            f"冻结规划：`estimated_runs` {shown['estimated_runs']} + "
            f"`estimated_replays` {shown['estimated_replays']} = "
            f"{shown['estimated_runs'] + shown['estimated_replays']} 个预留原生槽"
        )
        history = (
            f"#117 历史消耗：{shown['estimated_runs']} 次运行 + "
            f"{shown['estimated_replays']} 次重放，合计 "
            f"{shown['estimated_runs'] + shown['estimated_replays']}/"
            f"{shown['estimated_runs'] + shown['estimated_replays']}，剩余 0"
        )
        self.assertGreaterEqual(document.count(planning), 2)
        self.assertGreaterEqual(document.count(history), 2)
        self.assertGreaterEqual(document.count(OFFLINE_LEDGER), 2)
        self.assertEqual(shown["invocations_started"], 0)
        self.assertEqual(budget_faults(document), [])

    def test_equivalence_json_matches_default_and_html_is_binary_utf8(self) -> None:
        default = _run(["-m", "tools.qa.rd72_equivalence", "--input", "tools/qa/rd72/pilot.json"], binary=True)
        explicit = _run(
            ["-m", "tools.qa.rd72_equivalence", "--input", "tools/qa/rd72/pilot.json", "--format", "json"],
            binary=True,
        )
        html = _run(
            ["-m", "tools.qa.rd72_equivalence", "--input", "tools/qa/rd72/pilot.json", "--format", "html"],
            binary=True,
        )
        self.assertEqual(default.returncode, 0)
        self.assertEqual(default.stderr, b"")
        self.assertEqual(explicit.stdout, default.stdout)
        self.assertEqual(explicit.stderr, b"")
        payload = json.loads(default.stdout.decode("ascii"))
        self.assertEqual(payload["schema"], "rd72-equivalence-1")
        self.assertEqual(payload["command_status"], "ok")
        self.assertEqual(payload["scenario_count"], 4)
        self.assertEqual(payload["planned_case_count"], 12)
        self.assertEqual(payload["native_invocations"], 0)
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertEqual(payload["study_identity"], STUDY_IDENTITY)
        self.assertEqual(html.returncode, 0)
        self.assertEqual(html.stderr, b"")
        self.assertTrue(html.stdout.startswith(b"<!doctype html>\n"))
        self.assertIn(b'charset="utf-8"', html.stdout)
        self.assertFalse(html.stdout.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", html.stdout)
        html.stdout.decode("utf-8")

    def test_single_parameter_proposals(self) -> None:
        for flag, token, name in (("--mass-kg", "1540", "mass-kg"), ("--drag-area-m2", "0.61", "drag-area-m2")):
            with self.subTest(flag=flag):
                result = _run(["-m", "tools.qa.rd72_proposal", "--input", "tools/qa/rd72/pilot.json", flag, token])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                payload = json.loads(result.stdout)
                self.assertEqual(payload["command_status"], "ok")
                self.assertEqual(payload["parameter"]["name"], name)
                self.assertEqual(payload["parameter"]["absolute_target"], float(token))
                self.assertEqual(payload["affected_case_count"], 4)
                self.assertEqual(payload["unchanged_case_count"], 8)
                self.assertEqual(payload["estimated_rows"], 48)
                self.assertEqual(payload["invocations_started"], 0)
                self.assertIs(payload["pilot_write_approved"], False)
                self.assertEqual(payload["scientific_validation"], "unvalidated")
                self.assertEqual(payload["original"]["study_identity"], STUDY_IDENTITY)

    def test_retained_interval_diff_and_cards(self) -> None:
        interval = _run([
            "-m", "tools.qa.rd72_interval", "--input", "tools/qa/rd72/pilot.json",
            "--crr-min", "0.010", "--crr-max", "0.012",
        ])
        self.assertEqual((interval.returncode, interval.stderr), (0, ""))
        speeds = {row["speed_label"]: row for row in json.loads(interval.stdout)["speeds"]}
        self.assertEqual(speeds["v60"]["interval_relation"], "crosses")
        self.assertEqual(speeds["v100"]["interval_relation"], "strictly one side")
        self.assertTrue(speeds["v100"]["out_of_domain_math"])
        self.assertFalse(speeds["v60"]["out_of_domain_math"])

        diff = _run([
            "-m", "tools.qa.study_plan_diff",
            "--before", "tools/qa/rd72/pilot.json", "--after", "tools/qa/rd72/pilot.json",
        ])
        self.assertEqual((diff.returncode, diff.stderr), (0, ""))
        compared = json.loads(diff.stdout)
        self.assertEqual(compared["command_status"], "ok")
        self.assertEqual(compared["verdict"], "identical")
        self.assertEqual(compared["scientific_validation"], "unvalidated")

        cards = _run(["-m", "tools.qa.rd72_question_check", "export-cards"])
        self.assertEqual((cards.returncode, cards.stderr), (0, ""))
        exported = json.loads(cards.stdout)
        self.assertEqual((exported["ok"], exported["count"]), (True, 18))
        self.assertNotIn("model_score_claim", exported)
        self.assertEqual(set(exported["cards"][0]), {"id", "question", "evidence_refs", "notice"})

    def test_invalid_proposal_and_equivalence_do_not_emit_html(self) -> None:
        both = _run([
            "-m", "tools.qa.rd72_proposal", "--input", "tools/qa/rd72/pilot.json",
            "--mass-kg", "1540", "--drag-area-m2", "0.61",
        ], binary=True)
        self.assertEqual(both.returncode, 2)
        self.assertEqual(both.stdout, b"")
        rejected = json.loads(both.stderr.decode("ascii"))
        self.assertEqual(rejected["command_status"], "failed")
        self.assertEqual(rejected["error"]["code"], "invalid_input")
        self.assertNotIn(b"<!doctype", both.stderr)

        bad_format = _run([
            "-m", "tools.qa.rd72_equivalence", "--input", "tools/qa/rd72/pilot.json", "--format", "xml",
        ], binary=True)
        self.assertEqual(bad_format.returncode, 2)
        self.assertEqual(bad_format.stderr, b"")
        self.assertFalse(bad_format.stdout.startswith(b"<!doctype"))
        body = json.loads(bad_format.stdout.decode("ascii"))
        self.assertEqual(body["command_status"], "failed")
        self.assertEqual(body["error"]["path"], "$arguments")

        missing = _run([
            "-m", "tools.qa.rd72_equivalence", "--input", "tools/qa/rd72/does-not-exist.json",
        ], binary=True)
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(missing.stderr, b"")
        self.assertFalse(missing.stdout.startswith(b"<!doctype"))
        failure = json.loads(missing.stdout.decode("ascii"))
        self.assertEqual(failure["error"]["path"], "$input")
        self.assertNotIn(b"does-not-exist", missing.stdout)


class ExclusiveSaveTests(unittest.TestCase):
    def test_documented_saver_writes_bytes_once_and_refuses_overwrite(self) -> None:
        source = _exclusive_save_source(_document())
        with tempfile.TemporaryDirectory(prefix="rd72-g72-") as temporary:
            directory = Path(temporary)
            program = directory / "exclusive_save.py"
            program.write_text(source, encoding="utf-8")
            target = directory / "equivalence.html"
            sentinel = directory / "existing.html"
            sentinel.write_bytes(b"KEEP")
            first = subprocess.run(
                [sys.executable, "-B", str(program), str(target)],
                cwd=ROOT, capture_output=True, check=False,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(first.stdout, b"")
            direct = _run(
                ["-m", "tools.qa.rd72_equivalence", "--input", "tools/qa/rd72/pilot.json", "--format", "html"],
                binary=True,
            )
            self.assertEqual(target.read_bytes(), direct.stdout)
            self.assertGreater(target.stat().st_size, 1000)
            second = subprocess.run(
                [sys.executable, "-B", str(program), str(target)],
                cwd=ROOT, capture_output=True, check=False,
            )
            self.assertNotEqual(second.returncode, 0)
            self.assertIn(b"preserved unchanged", second.stderr)
            self.assertEqual(target.read_bytes(), direct.stdout)
            blocked = subprocess.run(
                [sys.executable, "-B", str(program), str(sentinel)],
                cwd=ROOT, capture_output=True, check=False,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(sentinel.read_bytes(), b"KEEP")
            self.assertFalse((directory / "equivalence.html.tmp").exists())


if __name__ == "__main__":
    unittest.main()
