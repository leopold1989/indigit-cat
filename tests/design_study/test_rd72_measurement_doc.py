"""Protect RD72 MEASUREMENT.md §2 against mixing CSV source precision with display rounding.

Stdlib only: reads in-tree fixtures via Path(__file__). No host absolute paths,
network, other worktrees, native run/replay, or mutation of published CSV bytes.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unittest
from decimal import Decimal
from pathlib import Path


FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "rd72"
MEASUREMENT = FIXTURE_DIR / "MEASUREMENT.md"
SAVINGS = FIXTURE_DIR / "savings.csv"
PUBLISHED_SAVINGS_SHA256 = "b3d326eb8a560e0b9398a8a59dbd019c38ed85518509a9349c076f74e3467048"
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
SCENARIOS = ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12")

# Known bad §2 cells from #120 / issue #154 (must not reappear as CSV literals).
LEGACY_WRONG = {
    "v60_rr10": {
        "lower_drag": "85.06944444444434",
        "delta": "+3.34736111111124",
    },
}

SECTION2_ROW = re.compile(
    r"^\|\s*(?P<scenario>v(?:60|100)_rr(?:10|12))\s*"
    r"\|\s*(?P<lighter>[+\-−]?\d+(?:\.\d+)?)\s*"
    r"\|\s*(?P<lower_drag>[+\-−]?\d+(?:\.\d+)?)\s*"
    r"\|\s*(?P<delta>[+\-−]?\d+(?:\.\d+)?)\s*"
    r"\|\s*(?P<choice>lower_drag|lighter|tie)\s*\|"
)


def _normalize_signed(text: str) -> str:
    return text.replace("−", "-").replace("＋", "+").strip()


def _signed_literal(value: Decimal) -> str:
    if value > 0:
        return "+" + format(value, "f")
    return format(value, "f")


def load_savings_literals(text: str) -> dict[tuple[str, str], str]:
    rows: dict[tuple[str, str], str] = {}
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        key = (row["candidate_id"], row["scenario_id"])
        rows[key] = row["saving_W"]
    return rows


def parse_section2_table(markdown: str) -> dict[str, dict[str, str]]:
    body = markdown.replace("\r\n", "\n").replace("\r", "\n")
    marker = "## 2."
    start = body.find(marker)
    if start < 0:
        raise AssertionError("MEASUREMENT.md missing section 2 heading")
    rest = body[start + len(marker) :]
    next_heading = re.search(r"\n##\s+\d+\.", rest)
    section = rest if next_heading is None else rest[: next_heading.start()]
    parsed: dict[str, dict[str, str]] = {}
    for line in section.split("\n"):
        match = SECTION2_ROW.match(line.strip())
        if not match:
            continue
        scenario = match.group("scenario")
        parsed[scenario] = {
            "lighter": match.group("lighter"),
            "lower_drag": match.group("lower_drag"),
            "delta": _normalize_signed(match.group("delta")),
            "choice": match.group("choice"),
        }
    return parsed


def expected_from_savings(literals: dict[tuple[str, str], str]) -> dict[str, dict[str, str]]:
    expected: dict[str, dict[str, str]] = {}
    for scenario in SCENARIOS:
        lighter = literals[("lighter", scenario)]
        lower_drag = literals[("lower_drag", scenario)]
        delta = Decimal(lower_drag) - Decimal(lighter)
        if delta > 0:
            choice = "lower_drag"
        elif delta < 0:
            choice = "lighter"
        else:
            choice = "tie"
        expected[scenario] = {
            "lighter": lighter,
            "lower_drag": lower_drag,
            "delta": _signed_literal(delta),
            "choice": choice,
        }
    return expected


def check_alignment(
    markdown_rows: dict[str, dict[str, str]],
    expected_rows: dict[str, dict[str, str]],
) -> list[str]:
    problems: list[str] = []
    missing = [name for name in SCENARIOS if name not in markdown_rows]
    if missing:
        problems.append("missing_rows:" + ",".join(missing))
    extra = sorted(set(markdown_rows) - set(SCENARIOS))
    if extra:
        problems.append("extra_rows:" + ",".join(extra))
    for scenario in SCENARIOS:
        if scenario not in markdown_rows:
            continue
        got = markdown_rows[scenario]
        want = expected_rows[scenario]
        for field in ("lighter", "lower_drag", "delta", "choice"):
            if got[field] != want[field]:
                problems.append(f"{scenario}.{field}:{got[field]}!={want[field]}")
        # Directional integrity: documented delta must equal Decimal(lower)-Decimal(lighter).
        recomputed = Decimal(got["lower_drag"]) - Decimal(got["lighter"])
        if _signed_literal(recomputed) != got["delta"]:
            problems.append(f"{scenario}.delta_inconsistent")
        if got["delta"].startswith("-"):
            if got["choice"] != "lighter":
                problems.append(f"{scenario}.sign_choice")
        elif got["delta"].startswith("+"):
            if got["choice"] != "lower_drag":
                problems.append(f"{scenario}.sign_choice")
        elif got["choice"] != "tie":
            problems.append(f"{scenario}.sign_choice")
    return problems


class Rd72MeasurementDocTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.measurement_text = MEASUREMENT.read_text(encoding="utf-8")
        cls.savings_text = SAVINGS.read_text(encoding="utf-8")
        cls.savings_bytes = SAVINGS.read_bytes()
        cls.literals = load_savings_literals(cls.savings_text)
        cls.expected = expected_from_savings(cls.literals)
        cls.section2 = parse_section2_table(cls.measurement_text)

    def test_published_savings_bytes_unchanged(self) -> None:
        digest = hashlib.sha256(self.savings_bytes).hexdigest()
        self.assertEqual(digest, PUBLISHED_SAVINGS_SHA256)
        self.assertEqual(len(self.literals), 8)

    def test_study_identity_preserved(self) -> None:
        self.assertIn(STUDY_IDENTITY, self.measurement_text)
        self.assertIn("`unvalidated`", self.measurement_text)

    def test_section2_matches_frozen_csv_literals_and_signed_diffs(self) -> None:
        problems = check_alignment(self.section2, self.expected)
        self.assertEqual(problems, [], problems)
        # Eight source literals + four signed diffs + four choices.
        for scenario in SCENARIOS:
            row = self.section2[scenario]
            self.assertEqual(row["lighter"], self.literals[("lighter", scenario)])
            self.assertEqual(row["lower_drag"], self.literals[("lower_drag", scenario)])
            self.assertEqual(row["delta"], self.expected[scenario]["delta"])
            self.assertEqual(row["choice"], self.expected[scenario]["choice"])

    def test_section2_rejects_legacy_wrong_terminal_digits(self) -> None:
        for scenario, wrong in LEGACY_WRONG.items():
            row = self.section2[scenario]
            self.assertNotEqual(row["lower_drag"], wrong["lower_drag"])
            self.assertNotEqual(row["delta"], wrong["delta"])

    def test_section3_and_4_avoid_probability_and_approx_tie_language(self) -> None:
        body = self.measurement_text.replace("\r\n", "\n").replace("\r", "\n")
        sec3 = body.split("## 3.", 1)[1].split("## 4.", 1)[0]
        sec4 = body.split("## 4.", 1)[1].split("## 5.", 1)[0]
        combined = sec3 + sec4
        # Affirmative claim from #120 wording must not return; prohibition text may name it.
        self.assertNotIn("测量结果最可能改变", combined)
        for match in re.finditer("最可能", combined):
            window = combined[max(0, match.start() - 12) : match.end()]
            self.assertIn("不能宣称", window)
        self.assertIn("端点与临界未舍入相等", sec3)
        self.assertNotIn("端点≈临界", sec3)
        self.assertIn("排序翻转", sec4)
        self.assertIn("域外", sec4)
        self.assertIn("unvalidated", body)

    def test_memory_variants_detect_wrong_value_sign_or_missing_row(self) -> None:
        baseline = {name: dict(row) for name, row in self.section2.items()}
        self.assertEqual(check_alignment(baseline, self.expected), [])

        wrong_value = {name: dict(row) for name, row in baseline.items()}
        wrong_value["v60_rr10"]["lower_drag"] = LEGACY_WRONG["v60_rr10"]["lower_drag"]
        wrong_value["v60_rr10"]["delta"] = LEGACY_WRONG["v60_rr10"]["delta"]
        self.assertTrue(any("v60_rr10.lower_drag" in p for p in check_alignment(wrong_value, self.expected)))

        wrong_sign = {name: dict(row) for name, row in baseline.items()}
        wrong_sign["v60_rr12"]["delta"] = wrong_sign["v60_rr12"]["delta"].lstrip("+-")
        if not wrong_sign["v60_rr12"]["delta"].startswith("-"):
            wrong_sign["v60_rr12"]["delta"] = "+" + wrong_sign["v60_rr12"]["delta"]
        problems = check_alignment(wrong_sign, self.expected)
        self.assertTrue(any("v60_rr12.delta" in p or "v60_rr12.sign_choice" in p for p in problems))

        missing = {name: dict(row) for name, row in baseline.items()}
        del missing["v100_rr10"]
        self.assertTrue(any(p.startswith("missing_rows:") and "v100_rr10" in p for p in check_alignment(missing, self.expected)))

        # Variants stay in memory; published CSV bytes untouched.
        self.assertEqual(hashlib.sha256(SAVINGS.read_bytes()).hexdigest(), PUBLISHED_SAVINGS_SHA256)


if __name__ == "__main__":
    unittest.main()
