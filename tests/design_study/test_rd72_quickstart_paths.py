"""Selection paths at the top of the RD72 quickstart.

Reuses the quickstart document reader. Checks that the current-checkout
directory points at real pages and executable modules, then walks the two
public intent targets and one missing archive path. Does not call a model,
open a private study, start a native solver, or replay.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests.design_study.test_rd72_quickstart_workflow import (
    DOC_PATH,
    ROOT,
    STUDY_IDENTITY,
    _document,
)

BASELINE_MARK = "命令只针对提交"
BASELINE_SHA256 = "ff9211e45c0727e5161e4f0bbd0804b1caa6573bf65409796524d4e8e9ab35d0"
ANCHOR = 'id="current-paths"'
INTENT_RE = re.compile(
    r'\{"schema":"rd72-design-intent-1","parameter":"(?:mass-kg|drag-area-m2)",'
    r'"target":"[0-9.]+","unit":"(?:kg|m\^2)"\}'
)
SCREEN_RE = re.compile(
    r"python -B -m tools\.qa\.rd72_proposal_screen --input \S+ "
    r"--(?:mass-kg|drag-area-m2) [0-9.]+"
)
ARCHIVE_RE = re.compile(
    r"python -B -m (tools\.qa\.rd72_answer_request) --study (<[^>]+>) --scenario-id ([A-Za-z0-9_]+)"
)
PAGE_MARKERS = {
    "DESIGN_INTENT.md": ("rd72_design_intent.py", "rd72-design-intent-1"),
    "PROPOSAL_SCREEN.md": ("rd72_proposal_screen.py", "analytical_initial_road_load_only"),
    "PROPOSAL_THRESHOLDS.md": ("rd72_proposal.py", "tools.qa.rd72_proposal"),
    "INTERVAL.md": ("rd72_interval.py", "--candidate-crr-bound"),
    "MODEL_HANDOFF.md": ("rd72_answer_request.py", "rd72_answer_review"),
    "MEASUREMENT_INTAKE.md": ("rd72_measurement_check.py", "pilot_write_approved"),
}


def _top(document: str) -> str:
    head, mark, _tail = document.partition(BASELINE_MARK)
    if not mark:
        raise AssertionError("quickstart is missing the historical command baseline")
    return head


def _run(args: list[str], data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-B", *args],
        cwd=ROOT,
        input=data,
        capture_output=True,
        check=False,
    )


def _public_intents() -> list[bytes]:
    text = (DOC_PATH.parent / "DESIGN_INTENT.md").read_text(encoding="utf-8")
    found = list(dict.fromkeys(INTENT_RE.findall(text)))
    return [item.encode("ascii") for item in found]


class QuickstartPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.document = _document()
        cls.top = _top(cls.document)

    def test_baseline_commands_stay_byte_for_byte(self) -> None:
        raw = DOC_PATH.read_bytes()
        index = raw.index(BASELINE_MARK.encode("utf-8"))
        self.assertEqual(hashlib.sha256(raw[index:]).hexdigest(), BASELINE_SHA256)
        self.assertEqual(raw[:index].count(BASELINE_MARK.encode("utf-8")), 0)
        self.assertIn(ANCHOR, self.top)
        self.assertNotIn("https://", self.top)
        self.assertNotIn("python -B -c", self.top)

    def test_directory_targets_anchors_and_entries_exist(self) -> None:
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", self.top)
        self.assertGreaterEqual(len(links), len(PAGE_MARKERS))
        seen: list[str] = []
        for link in links:
            self.assertFalse(link.startswith("http"), link)
            path_text, _, anchor = link.partition("#")
            target = (DOC_PATH.parent / path_text).resolve()
            self.assertTrue(target.is_file(), link)
            if anchor:
                self.assertIn(f'id="{anchor}"', target.read_text(encoding="utf-8"), link)
            seen.append(Path(path_text).name)
        for page, (module_file, marker) in PAGE_MARKERS.items():
            self.assertIn(page, seen, page)
            self.assertTrue((ROOT / "tools" / "qa" / module_file).is_file(), module_file)
            page_text = (DOC_PATH.parent / page).read_text(encoding="utf-8")
            self.assertIn(marker, page_text, page)
        modules = set(re.findall(r"tools\.qa\.([a-z0-9_]+)", self.top))
        for name in ("rd72_design_intent", "rd72_proposal_screen", "rd72_answer_request"):
            self.assertIn(name, modules)
            self.assertTrue((ROOT / "tools" / "qa" / f"{name}.py").is_file())
        for phrase in ("初始阻力功率", "行程能耗", "源码工作树", "NOT_RUN", "unvalidated"):
            self.assertIn(phrase, self.top)

    def test_screen_commands_match_the_verified_page(self) -> None:
        commands = SCREEN_RE.findall(self.top)
        page = (DOC_PATH.parent / "PROPOSAL_SCREEN.md").read_text(encoding="utf-8")
        flags = {command.rsplit(maxsplit=2)[-2] for command in commands}
        self.assertEqual(flags, {"--mass-kg", "--drag-area-m2"})
        for command in commands:
            self.assertIn(command, page, command)
            result = _run(command.split()[2:])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            payload = json.loads(result.stdout.decode("ascii"))
            self._assert_can_judge_initial_power(payload)
            self.assertEqual(payload["schema"], "rd72-proposal-screen-1")
            self.assertEqual(payload["scope"], "analytical_initial_road_load_only")
            self.assertEqual(payload["original_study_identity"], STUDY_IDENTITY)
            self.assertEqual(len(payload["scenarios"]), 4)

    def test_two_public_targets_can_be_reviewed_offline(self) -> None:
        payloads = _public_intents()
        self.assertEqual(len(payloads), 2)
        parameters = set()
        for raw in payloads:
            intent = json.loads(raw)
            parameters.add(intent["parameter"])
            result = _run(
                ["-m", "tools.qa.rd72_design_intent", "--input", "tools/qa/rd72/pilot.json"],
                raw,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            body = json.loads(result.stdout.decode("ascii"))
            self._assert_can_judge_initial_power(body)
            self.assertEqual(body["schema"], "rd72-design-intent-review-1")
            self.assertEqual(body["status"], "proposed")
            self.assertEqual(body["intent_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(body["parameter"]["name"], intent["parameter"])
            self.assertEqual(body["original"]["study_identity"], STUDY_IDENTITY)
            self.assertEqual(body["affected_case_count"], 4)
            self.assertEqual(body["results"], "unknown")
        self.assertEqual(parameters, {"mass-kg", "drag-area-m2"})

    def test_missing_archive_path_must_stop(self) -> None:
        match = ARCHIVE_RE.search(self.top)
        self.assertIsNotNone(match)
        module, placeholder, scenario_id = match.groups()
        self.assertTrue(placeholder.startswith("<"))
        self.assertFalse(placeholder.startswith("/"))
        missing = ROOT / "tools" / "qa" / "rd72" / "no-such-study-g112"
        self.assertFalse(missing.exists())
        result = _run(["-m", module, "--study", str(missing.relative_to(ROOT)), "--scenario-id", scenario_id])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertNotIn(str(missing).encode(), result.stdout + result.stderr)
        self.assertNotIn(missing.name.encode(), result.stderr)
        body = json.loads(result.stderr.decode("ascii"))
        self.assertEqual(body["status"], "rejected")
        self.assertEqual(body["error"]["classification"], "invalid_evidence")
        self.assertFalse(missing.exists())

    def _assert_can_judge_initial_power(self, payload: dict) -> None:
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertIs(payload["further_runs_authorized"], False)
        self.assertIs(payload["pilot_write_approved"], False)
        self.assertEqual(payload["invocations_started"], 0)


if __name__ == "__main__":
    unittest.main()
