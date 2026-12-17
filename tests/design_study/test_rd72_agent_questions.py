"""Structure checks for RD72-G9 offline agent Q&A fixtures (stdlib only)."""

from __future__ import annotations

import json
import math
import re
import unittest
from pathlib import Path


FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "rd72_agent"
QUESTIONS = FIXTURE_DIR / "questions.jsonl"
README = FIXTURE_DIR / "README.md"
GITATTRIBUTES = FIXTURE_DIR / ".gitattributes"

REQUIRED_KEYS = {
    "id",
    "topic",
    "subset",
    "polarity",
    "labels",
    "question",
    "evidence_refs",
    "answer_mode",
    "required_facts",
    "forbidden_inferences",
    "contrast_id",
}

ALLOWED_SUBSETS = {"pilot_public", "synthetic_missing_evidence"}
ALLOWED_POLARITY = {"positive", "negative"}
FORBIDDEN_LABEL_MIX = {"measured", "calibrated", "calibrated_vehicle", "validated_pass"}

EXPECTED_TOPICS = {
    "four_decisions",
    "followup_measurement",
    "power_vs_fuel_range",
    "static_index_vs_replay",
    "consumed_budget",
    "source_mismatch",
    "missing_records",
    "ties",
    "mixed_conditions",
    "interval_crossing",
    "unknown_measurement_error",
}

HOST_LEAK_RE = re.compile(
    r"(?i)(/home/|/Users/|C:\\\\Users\\|C:/Users/|password\s*=|api[_-]?key|Bearer\s+[A-Za-z0-9._-]+)"
)

STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
G1_COMMIT = "faa787b3d15b2f54c99e61716a58bb05a8912e39"
G4_COMMIT = "7dfa676da5af7888a7886d854ac7a7492ebf1f7c"


def load_rows() -> list[dict]:
    text = QUESTIONS.read_text(encoding="utf-8")
    rows: list[dict] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise AssertionError(f"line {line_no}: invalid JSON: {exc}") from exc
        if not isinstance(obj, dict):
            raise AssertionError(f"line {line_no}: expected object")
        rows.append(obj)
    return rows


def walk_numbers(node, path: str = "$") -> list[tuple[str, float]]:
    found: list[tuple[str, float]] = []
    if isinstance(node, bool):
        return found
    if isinstance(node, (int, float)):
        found.append((path, float(node)))
        return found
    if isinstance(node, list):
        for index, item in enumerate(node):
            found.extend(walk_numbers(item, f"{path}[{index}]"))
        return found
    if isinstance(node, dict):
        for key, value in node.items():
            found.extend(walk_numbers(value, f"{path}.{key}"))
    return found


class Rd72AgentQuestionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = load_rows()
        cls.by_id = {row["id"]: row for row in cls.rows}

    def test_fixture_files_exist(self) -> None:
        self.assertTrue(QUESTIONS.is_file())
        self.assertTrue(README.is_file())
        self.assertTrue(GITATTRIBUTES.is_file())
        attrs = GITATTRIBUTES.read_text(encoding="utf-8")
        self.assertIn("questions.jsonl", attrs)
        self.assertIn("-text", attrs)

    def test_minimum_size_and_unique_ids(self) -> None:
        self.assertGreaterEqual(len(self.rows), 16)
        ids = [row["id"] for row in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        for row_id in ids:
            self.assertRegex(row_id, r"^rd72-g9-q\d{2}$")

    def test_required_keys_and_enums(self) -> None:
        for row in self.rows:
            missing = REQUIRED_KEYS - set(row)
            self.assertFalse(missing, f"{row.get('id')}: missing {missing}")
            self.assertIn(row["subset"], ALLOWED_SUBSETS)
            self.assertIn(row["polarity"], ALLOWED_POLARITY)
            self.assertIn(row["topic"], EXPECTED_TOPICS)
            self.assertIsInstance(row["question"], str)
            self.assertTrue(row["question"].strip())
            self.assertIsInstance(row["evidence_refs"], list)
            self.assertTrue(row["evidence_refs"])
            self.assertIsInstance(row["required_facts"], list)
            self.assertTrue(row["required_facts"])
            self.assertIsInstance(row["forbidden_inferences"], list)
            self.assertTrue(row["forbidden_inferences"])
            self.assertIn(row["contrast_id"], self.by_id)

    def test_coverage_matrix_topics_present(self) -> None:
        topics = {row["topic"] for row in self.rows}
        self.assertTrue(EXPECTED_TOPICS <= topics)
        four = [row for row in self.rows if row["topic"] == "four_decisions" and row["polarity"] == "positive"]
        self.assertGreaterEqual(len(four), 4)
        follow = [row for row in self.rows if row["topic"] == "followup_measurement"]
        self.assertGreaterEqual(len(follow), 2)
        speeds = set()
        for row in follow:
            for fact in row["required_facts"]:
                if fact.get("kind") == "speed_label":
                    speeds.add(fact.get("value"))
        self.assertTrue({"v60", "v100"} <= speeds)

    def test_insufficient_info_and_synthetic_subset(self) -> None:
        insufficient = [
            row
            for row in self.rows
            if row["answer_mode"] == "insufficient_info"
            or any(
                fact.get("value") == "insufficient_info"
                for fact in row["required_facts"]
                if isinstance(fact, dict)
            )
        ]
        self.assertGreaterEqual(len(insufficient), 2)
        synthetic = [row for row in self.rows if row["subset"] == "synthetic_missing_evidence"]
        self.assertGreaterEqual(len(synthetic), 2)
        for row in synthetic:
            self.assertIn("synthetic", row["labels"])
            self.assertTrue(
                "SYNTHETIC" in row["question"].upper() or "intentionally" in " ".join(row["labels"]).lower()
            )
            joined = json.dumps(row, ensure_ascii=False).lower()
            self.assertNotIn("fill from #117 as present", joined)

    def test_finite_numbers_only(self) -> None:
        for row in self.rows:
            for path, number in walk_numbers(row):
                self.assertTrue(math.isfinite(number), f"{row['id']} {path} not finite: {number!r}")

    def test_fact_ids_unique_within_row_and_units_present(self) -> None:
        for row in self.rows:
            fact_ids = [fact["fact_id"] for fact in row["required_facts"]]
            self.assertEqual(len(fact_ids), len(set(fact_ids)), row["id"])
            for fact in row["required_facts"]:
                self.assertIn("unit", fact)
                if isinstance(fact.get("value"), (int, float)) and not isinstance(fact.get("value"), bool):
                    self.assertIn(fact["unit"], {"W", "1", None})

    def test_labels_not_mixed_assumed_with_measured(self) -> None:
        for row in self.rows:
            labels = {str(item).lower() for item in row["labels"]}
            assumedish = bool(labels & {"assumed", "analytical"})
            measuredish = bool(labels & FORBIDDEN_LABEL_MIX) or "measured" in labels
            self.assertFalse(
                assumedish and measuredish,
                f"{row['id']} mixes assumed/analytical with measured-like labels: {row['labels']}",
            )
            # Affirmative label facts must not claim measured while row is assumed/analytical.
            if assumedish:
                for fact in row["required_facts"]:
                    if fact.get("kind") in {"label", "label_set"}:
                        values = fact.get("value")
                        if isinstance(values, list):
                            lowered = {str(item).lower() for item in values}
                        else:
                            lowered = {str(values).lower()}
                        self.assertTrue(
                            lowered.isdisjoint(FORBIDDEN_LABEL_MIX | {"measured"}),
                            f"{row['id']} affirmative label fact claims measured-like status",
                        )

    def test_source_citations_present_for_public_subset(self) -> None:
        public = [row for row in self.rows if row["subset"] == "pilot_public"]
        joined = json.dumps(public, ensure_ascii=False)
        self.assertIn(STUDY_IDENTITY, joined)
        self.assertIn(G1_COMMIT, joined)
        self.assertIn(G4_COMMIT, joined)
        self.assertIn("issuecomment-7766483956", joined)

    def test_no_host_usernames_paths_or_credentials(self) -> None:
        for path in (QUESTIONS, README):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(HOST_LEAK_RE.search(text), f"host leak in {path.name}")
            self.assertNotIn("947203339", text)

    def test_positive_negative_distinguishability(self) -> None:
        polarity_pairs = 0
        for row in self.rows:
            other = self.by_id[row["contrast_id"]]
            self.assertNotEqual(row["question"], other["question"])
            facts_a = json.dumps(row["required_facts"], sort_keys=True)
            facts_b = json.dumps(other["required_facts"], sort_keys=True)
            distinguishable = (
                row["polarity"] != other["polarity"]
                or row["answer_mode"] != other["answer_mode"]
                or facts_a != facts_b
            )
            self.assertTrue(
                distinguishable,
                f"{row['id']} vs {other['id']} not distinguishable",
            )
            if row["polarity"] != other["polarity"]:
                polarity_pairs += 1
        self.assertGreaterEqual(polarity_pairs, 4)

        # Explicit decision flip: q01 lower_drag vs q02 lighter at 60 km/h.
        q01 = self.by_id["rd72-g9-q01"]
        q02 = self.by_id["rd72-g9-q02"]
        choice_01 = next(f["value"] for f in q01["required_facts"] if f["fact_id"] == "F-q01-choice")
        choice_02 = next(f["value"] for f in q02["required_facts"] if f["fact_id"] == "F-q02-choice")
        self.assertEqual(choice_01, "lower_drag")
        self.assertEqual(choice_02, "lighter")
        self.assertNotEqual(choice_01, choice_02)

        # Insufficient vs answered contrast.
        q11 = self.by_id["rd72-g9-q11"]
        self.assertEqual(q11["answer_mode"], "insufficient_info")
        self.assertEqual(q11["polarity"], "negative")
        self.assertEqual(self.by_id[q11["contrast_id"]]["polarity"], "positive")

    def test_readme_documents_scoring_and_not_run(self) -> None:
        text = README.read_text(encoding="utf-8")
        self.assertIn("NOT_RUN", text)
        self.assertIn("synthetic_missing_evidence", text)
        self.assertIn(STUDY_IDENTITY, text)
        self.assertIn("fact_id", text)


if __name__ == "__main__":
    unittest.main()
