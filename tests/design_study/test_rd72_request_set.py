"""One checked read projects four single-scenario requests; no solver and no real archive."""

import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.design_study.test_rd72_answer_request import snapshot
from tests.design_study.test_road_load import create_study, refresh_manifest
from tools.design_study.definition import load_definition
from tools.design_study.integrity import inspect_study
from tools.design_study.record_io import encoded_index
from tools.qa import rd72_request_evidence as evidence
from tools.qa import rd72_request_set as request_set_module
from tools.qa.rd72_answer_input import AnswerInputError, parse_answer_text
from tools.qa.rd72_answer_request import _emit, make_request
from tools.qa.rd72_request_evidence import read_evidence
from tools.qa.rd72_request_set import (
    MAX_SET_BYTES, PILOT_SCENARIO_IDS, PILOT_STUDY_IDENTITY, RequestSetError, request_set,
)

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
_AUDIT = {"installed": False, "on": False, "opens": 0, "study_opens": 0, "writes": 0, "study": ""}


def _audit(event, args):
    if not _AUDIT["on"] or event != "open":
        return
    _AUDIT["opens"] += 1
    mode = args[1] if len(args) > 1 else ""
    text = mode.decode("ascii", "replace") if isinstance(mode, bytes) else str(mode)
    if any(flag in text for flag in ("w", "a", "x", "+")):
        _AUDIT["writes"] += 1
    raw = args[0] if args else ""
    try:
        name = os.fsdecode(raw)
        study = _AUDIT["study"]
        full = os.path.abspath(name)
        if study and (full == study or full.startswith(study + os.sep)):
            _AUDIT["study_opens"] += 1
    except (TypeError, ValueError, OSError):
        return


def _install_audit():
    if not _AUDIT["installed"]:
        sys.addaudithook(_audit)
        _AUDIT["installed"] = True


def _count_opens(study, fn):
    _install_audit()
    _AUDIT.update(on=True, opens=0, study_opens=0, writes=0, study=os.path.abspath(study))
    try:
        value = fn()
    finally:
        _AUDIT["on"] = False
    return value, {"opens": _AUDIT["opens"], "study_opens": _AUDIT["study_opens"], "writes": _AUDIT["writes"]}


def _record(name, payload):
    root = os.environ.get("RD72_REQUEST_SET_EVIDENCE")
    if not root:
        return
    directory = Path(root)
    directory.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, sort_keys=True, indent=2).encode("ascii") + b"\n"
    if b"\r" in data:
        raise AssertionError("evidence record used CR")
    (directory / name).write_bytes(data)


def _case_csv(study, scenario_id, role="baseline"):
    summary, _archive = read_evidence(study)
    row = next(item for item in summary["cases"]
               if item["scenario_id"] == scenario_id and item["candidate_id"] == role)
    return study / "cases" / row["case_id"] / "result.csv"


class RequestSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._root = TemporaryDirectory()
        cls.addClassCleanup(cls._root.cleanup)
        definition = json.loads(PILOT.read_bytes())
        cls._study = create_study(Path(cls._root.name), definition)
        cls._expected = {
            scenario_id: _line(make_request(cls._study, scenario_id)) for scenario_id in PILOT_SCENARIO_IDS
        }

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.study = Path(self.temp.name) / "PRIVATE_RD72_G125_PATH"
        shutil.copytree(self._study, self.study)

    def test_constants_match_the_frozen_pilot_file(self):
        document = json.loads(PILOT.read_bytes())
        self.assertEqual(load_definition(PILOT).study_identity, PILOT_STUDY_IDENTITY)
        self.assertEqual(tuple(item["id"] for item in document["scenarios"]), PILOT_SCENARIO_IDS)
        self.assertEqual(tuple(document["comparison_groups"][0]["scenario_ids"]), PILOT_SCENARIO_IDS)
        self.assertEqual(MAX_SET_BYTES, 4 * 16384)

    def test_four_bytes_match_the_single_scenario_entry(self):
        before = snapshot(self.study)
        produced = request_set(self.study)
        self.assertEqual(before, snapshot(self.study))
        self.assertIsInstance(produced, tuple)
        self.assertEqual(len(produced), 4)
        with self.assertRaises(TypeError):
            produced[0] = b""
        joined = b"".join(produced)
        self.assertNotIn(str(self.study).encode(), joined)
        self.assertNotIn(b"prompt", joined)
        for scenario_id, blob, expected in zip(PILOT_SCENARIO_IDS, produced, self._expected_for_copy(), strict=True):
            self.assertIsInstance(blob, bytes)
            self.assertEqual(blob, expected)
            self.assertLessEqual(len(blob), 16384)
            self.assertTrue(blob.endswith(b"\n"))
            self.assertNotIn(b"\r", blob)
            payload = json.loads(blob.decode("ascii"))
            self.assertEqual(payload["scenario_id"], scenario_id)
            self.assertEqual(payload["study_identity"], PILOT_STUDY_IDENTITY)
            self.assertEqual(payload["scientific_validation"], "unvalidated")
            self.assertEqual(set(payload["cases"]), {"baseline", "lighter", "lower_drag"})
            self.assertTrue(all(item["value"] is None for item in payload["answer_template"]["assertions"]))
            with self.assertRaises(AnswerInputError):
                parse_answer_text(json.dumps(payload["answer_template"]))
            for other in PILOT_SCENARIO_IDS:
                if other != scenario_id:
                    self.assertNotIn(other.encode("ascii"), blob)
        self.assertLessEqual(sum(len(item) for item in produced), MAX_SET_BYTES)
        self.assertNotIsInstance(produced, bytes)

    def test_line_endings_stay_exact_on_this_host(self):
        produced = request_set(self.study)
        logical_lines = []
        for scenario_id, blob in zip(PILOT_SCENARIO_IDS, produced, strict=True):
            stream = StringIO()
            _emit(make_request(self.study, scenario_id), stream)
            logical = stream.getvalue()
            logical_lines.append(logical)
            self.assertTrue(logical.endswith("\n"))
            self.assertNotIn("\r", logical)
            expected = logical.encode("ascii")
            self.assertEqual(blob, expected)
            binary = Path(self.temp.name) / (scenario_id + ".bin")
            binary.write_bytes(expected)
            self.assertEqual(binary.read_bytes(), blob)
            text_path = Path(self.temp.name) / (scenario_id + ".txt")
            with text_path.open("w", encoding="ascii") as handle:
                handle.write(logical)
            host = text_path.read_bytes()
            self.assertEqual(host, logical.replace("\n", os.linesep).encode("ascii"))
            crlf = logical.replace("\n", "\r\n").encode("ascii")
            carriage = logical.replace("\n", "\r").encode("ascii")
            self.assertEqual(blob.strip(), crlf.strip())
            self.assertNotEqual(blob, crlf)
            self.assertNotEqual(blob, carriage)
        _record("line-endings.json", {
            "os_name": os.name,
            "linesep": os.linesep.encode("unicode_escape").decode("ascii"),
            "function_bytes_end_with_lf": True,
            "crlf_accepted": False,
            "cr_accepted": False,
        })

    def test_each_call_rereads_without_calling_the_single_entry(self):
        source = Path(request_set_module.__file__).read_text(encoding="utf-8")
        for banned in ("argparse", "subprocess", "socket", "make_request", "lru_cache", "urlopen"):
            self.assertNotIn(banned, source)
        with (patch.object(evidence, "read_evidence", wraps=evidence.read_evidence) as reads,
              patch("tools.qa.rd72_answer_request.make_request", side_effect=AssertionError("single entry"))):
            first = request_set(self.study)
            second = request_set(self.study)
        self.assertEqual(reads.call_count, 2)
        self.assertEqual(first, second)
        csv = _case_csv(self.study, "v100_rr12")
        original = csv.read_bytes()
        csv.write_bytes(original + b"\nSECRET_RAW_LINE\n")
        with self.assertRaises(RequestSetError) as caught:
            request_set(self.study)
        self.assertEqual(caught.exception.classification, "invalid_evidence")
        self.assertNotIn("SECRET_RAW_LINE", str(caught.exception))
        self.assertNotIn("PRIVATE_RD72_G125_PATH", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        csv.write_bytes(original)
        self.assertEqual(request_set(self.study), first)

    def test_open_counts_and_uninstrumented_times_are_separate(self):
        def four_entries():
            return [make_request(self.study, scenario_id) for scenario_id in PILOT_SCENARIO_IDS]

        _group, grouped = _count_opens(self.study, lambda: request_set(self.study))
        _one, single = _count_opens(self.study, lambda: make_request(self.study, "v60_rr10"))
        _four, quadrupled = _count_opens(self.study, four_entries)
        self.assertEqual(grouped["writes"], 0)
        self.assertGreater(grouped["study_opens"], 0)
        self.assertGreater(quadrupled["opens"], 0)
        with patch.object(evidence, "read_evidence", wraps=evidence.read_evidence) as reads:
            request_set(self.study)
        self.assertEqual(reads.call_count, 1)
        out = Path(self.temp.name) / "times.json"
        script = """
import json, sys, time
from pathlib import Path
from tools.qa.rd72_answer_request import make_request
from tools.qa.rd72_request_set import PILOT_SCENARIO_IDS, request_set
study, destination = Path(sys.argv[1]), Path(sys.argv[2])
started = time.perf_counter()
group = request_set(study)
set_s = time.perf_counter() - started
started = time.perf_counter()
for scenario_id in PILOT_SCENARIO_IDS:
    make_request(study, scenario_id)
four_s = time.perf_counter() - started
destination.write_bytes(json.dumps({
    "request_set_s": set_s,
    "four_make_request_s": four_s,
    "request_bytes": [len(item) for item in group],
}, sort_keys=True).encode("ascii") + b"\\n")
"""
        completed = subprocess.run(
            [sys.executable, "-B", "-c", script, str(self.study), str(out)],
            cwd=ROOT, capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout, b"")
        raw = out.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertNotIn(b"\r", raw)
        self.assertNotIn(b"speedup", raw)
        timings = json.loads(raw.decode("ascii"))
        self.assertEqual(set(timings), {"four_make_request_s", "request_bytes", "request_set_s"})
        self.assertEqual(len(timings["request_bytes"]), 4)
        _record("opens.json", {
            "request_set": grouped,
            "one_make_request": single,
            "four_make_request": quadrupled,
            "speedup_claimed": False,
        })
        _record("times.json", timings | {"speedup_claimed": False, "instrumented": False})

    def test_last_scenario_failure_returns_nothing(self):
        csv = _case_csv(self.study, "v100_rr12")
        manifest = json.loads(csv.with_name("result.csv.manifest.json").read_bytes())
        original = csv.read_bytes()
        changed = original.replace(b"-20", b"20", 1)
        self.assertNotEqual(original, changed)
        csv.write_bytes(changed)
        refresh_manifest(csv, manifest)
        seen = []
        original_project = request_set_module._request_from_evidence

        def wrapped(summary, archive, scenario_id):
            seen.append(scenario_id)
            return original_project(summary, archive, scenario_id)

        with patch.object(request_set_module, "_request_from_evidence", wrapped):
            with self.assertRaises(RequestSetError) as caught:
                request_set(self.study)
        self.assertEqual(caught.exception.classification, "inapplicable_initial_sample")
        self.assertEqual(seen, list(PILOT_SCENARIO_IDS))
        self.assertNotIn("PRIVATE_RD72_G125_PATH", str(caught.exception))

    def test_same_length_swap_with_restored_mtime_rejects(self):
        csv = _case_csv(self.study, "v60_rr10")
        original, info = csv.read_bytes(), csv.stat()
        changed = original.replace(b"-20", b"-21", 1)
        self.assertNotEqual(original, changed)
        self.assertEqual(len(original), len(changed))

        def alter():
            csv.write_bytes(changed)
            os.utime(csv, ns=(info.st_atime_ns, info.st_mtime_ns))
            self.assertEqual(csv.stat().st_mtime_ns, info.st_mtime_ns)

        with self._during(alter):
            with self.assertRaises(RequestSetError) as caught:
                request_set(self.study)
        self.assertEqual(caught.exception.classification, "invalid_evidence")
        self.assertNotIn("PRIVATE_RD72_G125_PATH", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_reverted_bytes_are_not_a_freshness_guarantee(self):
        csv = _case_csv(self.study, "v60_rr10")
        original, info = csv.read_bytes(), csv.stat()
        changed = original.replace(b"-20", b"-21", 1)

        def revert():
            csv.write_bytes(changed)
            csv.write_bytes(original)
            os.utime(csv, ns=(info.st_atime_ns, info.st_mtime_ns))

        with self._during(revert):
            produced = request_set(self.study)
        self.assertEqual(produced, self._expected_for_copy())

    def test_tree_addition_and_deletion_reject(self):
        manifest = _case_csv(self.study, "v60_rr12").with_name("result.csv.manifest.json")

        def add():
            directory = self.study / "replays"
            directory.mkdir()
            (directory / "added.json").write_bytes(b"{}")

        def remove():
            manifest.unlink()

        for name, action in (("add", add), ("delete", remove)):
            with self.subTest(name=name):
                study = Path(self.temp.name) / name
                shutil.copytree(self._study, study)
                self.study = study
                if name == "delete":
                    manifest = _case_csv(study, "v60_rr12").with_name("result.csv.manifest.json")
                    action = manifest.unlink
                with self._during(action):
                    with self.assertRaises(RequestSetError) as caught:
                        request_set(study)
                self.assertEqual(caught.exception.classification, "invalid_evidence")

    def test_sealed_index_tamper_and_deletion(self):
        data = encoded_index(inspect_study(self.study))
        directory = self.study / "indexes"
        directory.mkdir()
        index = directory / (hashlib.sha256(data).hexdigest() + ".json")
        index.write_bytes(data)
        self.assertEqual(request_set(self.study), self._expected_for_copy())
        flipped = bytearray(data)
        flipped[0] ^= 1
        flipped = bytes(flipped)
        self.assertEqual(len(flipped), len(data))
        for name, action in (("tamper", lambda: index.write_bytes(flipped)), ("delete", index.unlink)):
            with self.subTest(name=name):
                index.write_bytes(data)
                with self._during(action, "v100_rr10"):
                    with self.assertRaises(RequestSetError) as caught:
                        request_set(self.study)
                self.assertEqual(caught.exception.classification, "invalid_evidence")

    def test_identity_archive_status_and_budget(self):
        other_root = Path(self.temp.name) / "other"
        other_root.mkdir()
        other = create_study(other_root)
        with self.assertRaises(RequestSetError) as caught:
            request_set(other)
        self.assertEqual(caught.exception.classification, "identity_mismatch")
        self.assertNotIn(str(other), str(caught.exception))
        with self.assertRaises(TypeError):
            request_set(self.study, study_identity=PILOT_STUDY_IDENTITY)

        receipt = self.study / "execution.json"
        execution = json.loads(receipt.read_bytes())
        execution["status"] = execution["cases"][0]["status"] = "failed"
        execution["cases"][0]["reason"] = "PRIVATE_PARTIAL_REASON"
        receipt.write_text(json.dumps(execution), encoding="utf-8")
        with self.assertRaises(RequestSetError) as caught:
            request_set(self.study)
        self.assertEqual(caught.exception.classification, "incomplete_execution")
        self.assertNotIn("PRIVATE_PARTIAL_REASON", str(caught.exception))

        sizes = [len(item) for item in self._expected_for_copy()]
        self.assertLess(max(sizes), 16384)
        with patch("tools.qa.rd72_answer_request.MAX_OUTPUT_BYTES", max(sizes) - 1):
            with self.assertRaises(RequestSetError) as caught:
                request_set(self._study)
        self.assertEqual(caught.exception.classification, "output_budget")
        with patch.object(request_set_module, "MAX_SET_BYTES", sum(sizes) - 1):
            with self.assertRaises(RequestSetError) as caught:
                request_set(self._study)
        self.assertEqual(caught.exception.classification, "output_budget")

    def test_duplicate_extra_unknown_and_incomplete_summaries(self):
        cases = (
            ("duplicate-role", _duplicate_role, "duplicate"),
            ("extra-role", _extra_role, "extra"),
            ("unknown-scenario", _unknown_scenario, "unknown"),
            ("missing-role", _missing_role, "incomplete"),
            ("duplicate-comparison", _duplicate_comparison, "duplicate"),
            ("missing-comparison", _missing_comparison, "incomplete"),
            ("duplicate-saving", _duplicate_saving, "duplicate"),
        )
        for name, mutator, classification in cases:
            with self.subTest(name=name):
                error = self._mutated(mutator)
                self.assertEqual(error.classification, classification)
                self.assertNotIn("PRIVATE_RD72_G125_PATH", str(error))

    def test_missing_study_does_not_leak_the_path(self):
        missing = Path(self.temp.name) / "NO_SUCH_PRIVATE_DIR"
        with self.assertRaises(RequestSetError) as caught:
            request_set(missing)
        self.assertEqual(caught.exception.classification, "invalid_evidence")
        self.assertNotIn("NO_SUCH_PRIVATE_DIR", str(caught.exception))
        self.assertNotIn("PRIVATE_RD72_G125_PATH", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_programming_errors_propagate(self):
        with patch.object(request_set_module, "_request_from_evidence", side_effect=RuntimeError("SENTINEL")):
            with self.assertRaises(RuntimeError) as caught:
                request_set(self.study)
        self.assertIn("SENTINEL", str(caught.exception))
        with patch.object(request_set_module, "_request_from_evidence", side_effect=SystemExit(4)):
            with self.assertRaises(SystemExit) as caught:
                request_set(self.study)
        self.assertEqual(caught.exception.code, 4)

    def test_no_writes_subprocess_or_network_and_single_entry_skips_the_snapshot(self):
        before = snapshot(self.study)
        with (patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
              patch("subprocess.run", side_effect=AssertionError("subprocess")),
              patch("socket.socket", side_effect=AssertionError("network"))):
            produced = request_set(self.study)
        self.assertEqual(produced, self._expected_for_copy())
        self.assertEqual(before, snapshot(self.study))
        with patch.object(evidence, "_snapshot_evidence", side_effect=AssertionError("snapshot")):
            payload = make_request(self.study, "v60_rr10")
        self.assertEqual(payload["scenario_id"], "v60_rr10")
        self.assertEqual(_line(payload), self._expected_for_copy()[0])

    def _expected_for_copy(self):
        # Case bytes differ per synthetic run only by path-independent content.
        # The class fixture and each copy share those bytes, so the class lines match.
        return tuple(self._expected[scenario_id] for scenario_id in PILOT_SCENARIO_IDS)

    def _during(self, action, scenario_id="v60_rr12"):
        original = request_set_module._request_from_evidence

        def wrapped(summary, archive, current):
            value = original(summary, archive, current)
            if current == scenario_id:
                action()
            return value

        return patch.object(request_set_module, "_request_from_evidence", wrapped)

    def _mutated(self, mutator):
        real = evidence.read_evidence

        def wrapped(path):
            summary, archive = real(path)
            mutator(summary)
            return summary, archive

        with patch.object(evidence, "read_evidence", wrapped):
            with self.assertRaises(RequestSetError) as caught:
                request_set(self.study)
        return caught.exception


def _line(payload):
    stream = StringIO()
    _emit(payload, stream)
    return stream.getvalue().encode("ascii")


def _duplicate_role(summary):
    summary["cases"].append(dict(summary["cases"][0]))


def _extra_role(summary):
    row = dict(summary["cases"][0])
    row["candidate_id"] = "heavier"
    summary["cases"].append(row)


def _unknown_scenario(summary):
    row = dict(summary["cases"][0])
    row["scenario_id"] = "not_pilot"
    summary["cases"].append(row)


def _missing_role(summary):
    summary["cases"] = [
        row for row in summary["cases"]
        if not (row["scenario_id"] == "v100_rr12" and row["candidate_id"] == "lower_drag")
    ]


def _duplicate_comparison(summary):
    summary["comparisons"].append(dict(summary["comparisons"][0]))


def _missing_comparison(summary):
    summary["comparisons"] = summary["comparisons"][:-1]


def _duplicate_saving(summary):
    summary["savings"].append(dict(summary["savings"][0]))


if __name__ == "__main__":
    unittest.main()
