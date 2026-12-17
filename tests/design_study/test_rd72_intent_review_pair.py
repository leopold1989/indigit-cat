"""One proposal returns the include-screen JSON and its HTML from the same plan."""

from __future__ import annotations

import errno
import hashlib
import inspect
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa import rd72_design_intent, rd72_proposal
from tools.qa.rd72_design_intent import main, review_pair
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, _remote_path
from tools.qa.rd72_proposal_screen import _project
from tools.qa.rd72_proposal_screen_report import render_html

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
DOC = ROOT / "tools" / "qa" / "rd72" / "INTENT_REVIEW_PAIR.md"
_MASS = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
_DRAG = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}'
_NEAR = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1547.951984962585","unit":"kg"}'
_ALT = (
    b'{\n  "unit": "kg",\n  "target": "1540",\n  "parameter": "mass-kg",\n'
    b'  "schema": "rd72-design-intent-1"\n}\n'
)
_SECRET = "PRIVPATH-G115"
_IO_SENTINEL = "PRIVPATH-G115-IO"


def _index(raw: bytes, review: bytes, html: bytes) -> dict[str, str]:
    """Operator-local check. A missing or mismatched piece stops the row."""
    if type(raw) is not bytes or type(review) is not bytes or type(html) is not bytes:
        raise LookupError("stop")
    if not raw or not review or not html:
        raise LookupError("stop")
    try:
        payload = json.loads(review.decode("ascii"))
        body, screen = payload["review"], payload["screen"]
        original = body["original"]
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        raise LookupError("stop") from None
    raw_sha = hashlib.sha256(raw).hexdigest()
    before, after = original.get("study_identity"), body.get("study_identity")
    if body.get("intent_sha256") != raw_sha or not before or not after or before == after:
        raise LookupError("stop")
    if screen.get("original_study_identity") != before or screen.get("proposal_study_identity") != after:
        raise LookupError("stop")
    if original.get("source_sha256") != screen.get("source_sha256"):
        raise LookupError("stop")
    return {
        "raw_sha256": raw_sha,
        "intent_sha256": body["intent_sha256"],
        "original_study_identity": before,
        "proposal_study_identity": after,
        "source_sha256": original["source_sha256"],
        "review_sha256": hashlib.sha256(review).hexdigest(),
        "html_sha256": hashlib.sha256(html).hexdigest(),
    }


def _by_html(rows: list[dict[str, str]], html_sha: str) -> dict[str, str]:
    found = [row for row in rows if row["html_sha256"] == html_sha]
    if len(found) != 1:
        raise LookupError("stop")
    return found[0]


class _Reader:
    def __init__(self, raw: bytes):
        self.raw = raw
        self.reads = 0

    def read(self, limit: int) -> bytes:
        self.reads += 1
        if self.reads != 1:
            raise AssertionError("second read")
        return self.raw[:limit]


class _Buffer:
    def __init__(self) -> None:
        self.chunks: list[bytes] = []

    def write(self, data: bytes) -> int:
        self.chunks.append(data)
        return len(data)

    def flush(self) -> None:
        return None


class _Stream:
    def __init__(self, buffer: _Buffer | _Reader) -> None:
        self.buffer = buffer


def _same_file(left: object, right: object) -> bool:
    left_text, right_text = os.fspath(left), os.fspath(right)
    if os.path.normcase(os.path.abspath(left_text)) == os.path.normcase(os.path.abspath(right_text)):
        return True
    try:
        return os.path.samefile(left_text, right_text)
    except OSError:
        return False


def _exclusive_file(path: Path, payload: bytes) -> None:
    """Create one new local file. A second create on that path must fail."""
    flags = os.O_CREAT | os.O_EXCL | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    descriptor = os.open(path, flags, 0o600)
    try:
        if os.write(descriptor, payload) != len(payload):
            raise AssertionError("short exclusive write")
    finally:
        os.close(descriptor)
    try:
        extra = os.open(path, flags, 0o600)
    except FileExistsError:
        return
    os.close(extra)
    raise AssertionError("exclusive create accepted an existing file")


class IntentReviewPairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        self.assertEqual(hashlib.sha256(PILOT.read_bytes()).hexdigest(), EXPECTED_SHA256)

    def run_intent(self, raw: bytes) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--include-screen", "--input", str(PILOT)],
            cwd=ROOT, input=raw, capture_output=True, check=False, timeout=60,
        )

    def run_html(self, flag: str, target: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen", "--input", str(PILOT), flag, target, "--format", "html"],
            cwd=ROOT, capture_output=True, check=False, timeout=60,
        )

    def test_signature_rejects_foreign_objects(self) -> None:
        self.assertEqual(tuple(inspect.signature(review_pair).parameters), ("source", "raw"))
        foreign = (
            ("tools/qa/rd72/pilot.json", _MASS),
            (PILOT, _MASS.decode("ascii")),
            (PILOT, bytearray(_MASS)),
            (PILOT, json.loads(_MASS)),
            (PILOT, True),
            (PILOT, None),
            (PILOT, memoryview(_MASS)),
        )
        for source, raw in foreign:
            with self.subTest(raw=type(raw).__name__):
                with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")):
                    with self.assertRaises(rd72_design_intent._Args) as caught:
                        review_pair(source, raw)
                self.assertEqual(caught.exception.args, ())

    def test_cli_bytes_for_mass_drag_near_tie_and_rewritten_request(self) -> None:
        cases = (
            ("mass", _MASS, "--mass-kg", "1540"),
            ("drag", _DRAG, "--drag-area-m2", "0.61"),
            ("near", _NEAR, "--mass-kg", "1547.951984962585"),
            ("rewritten", _ALT, "--mass-kg", "1540"),
        )
        saved = {}
        for name, raw, flag, target in cases:
            with self.subTest(name=name):
                review, html = review_pair(PILOT, raw)
                intent = self.run_intent(raw)
                page = self.run_html(flag, target)
                self.assertEqual(intent.returncode, 0)
                self.assertEqual(page.returncode, 0)
                self.assertEqual(intent.stderr, b"")
                self.assertEqual(page.stderr, b"")
                self.assertIs(type(review), bytes)
                self.assertIs(type(html), bytes)
                self.assertEqual(intent.stdout, review)
                self.assertEqual(page.stdout, html)
                self.assertNotEqual(review, html)
                payload = json.loads(review.decode("ascii"))
                row = _index(raw, review, html)
                self.assertEqual(row["intent_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual(row["original_study_identity"], EXPECTED_IDENTITY)
                self.assertEqual(row["source_sha256"], EXPECTED_SHA256)
                self.assertEqual(payload["review"]["study_identity"], payload["screen"]["proposal_study_identity"])
                self.assertNotEqual(row["proposal_study_identity"], EXPECTED_IDENTITY)
                self.assertIs(payload["review"]["pilot_write_approved"], False)
                self.assertEqual(payload["review"]["scientific_validation"], "unvalidated")
                saved[name] = (raw, review, html, row)
        mass_raw, mass_review, mass_html, mass_row = saved["mass"]
        _alt_raw, alt_review, alt_html, alt_row = saved["rewritten"]
        self.assertEqual(mass_html, alt_html)
        self.assertNotEqual(mass_review, alt_review)
        self.assertNotEqual(mass_row["raw_sha256"], alt_row["raw_sha256"])
        self.assertEqual(mass_row["html_sha256"], alt_row["html_sha256"])
        self.assertEqual(mass_row["proposal_study_identity"], alt_row["proposal_study_identity"])
        self.assertEqual(mass_row["review_sha256"], hashlib.sha256(mass_review).hexdigest())
        with self.assertRaises(LookupError):
            _index(mass_raw, alt_review, alt_html)
        with self.assertRaises(LookupError):
            _index(mass_raw, mass_review, b"")
        with self.assertRaises(LookupError):
            _by_html([mass_row, alt_row], mass_row["html_sha256"])
        near = json.loads(saved["near"][1].decode("ascii"))
        scenario = next(item for item in near["screen"]["scenarios"] if item["scenario_id"] == "v60_rr10")
        self.assertEqual(scenario["preferred_after"], "lower_drag")
        self.assertNotEqual(scenario["preferred_after"], "tie")
        self.assertLess(scenario["margin_after_W"], 0)
        self.assertEqual(round(scenario["after_saving_W"], 6), round(scenario["other_saving_W"], 6))
        drag = json.loads(saved["drag"][1].decode("ascii"))
        self.assertEqual(drag["review"]["parameter"]["name"], "drag-area-m2")
        self.assertTrue(all(item["preferred_after"] == "lower_drag" for item in drag["screen"]["scenarios"]))

    def test_one_snapshot_one_plan_one_screen_and_json_callers_skip_html(self) -> None:
        counts = {"propose": 0, "load": 0, "project": 0, "html": 0}
        held: dict[str, object] = {}
        real_propose, real_load, real_project = rd72_design_intent.propose, rd72_proposal.load_pilot, rd72_design_intent._project

        def spy_propose(*args, **kwargs):
            counts["propose"] += 1
            held["proposal"] = real_propose(*args, **kwargs)
            return held["proposal"]

        def spy_load(path):
            counts["load"] += 1
            held["path"] = path
            return real_load(path)

        def spy_project(proposal):
            counts["project"] += 1
            held["projected"] = proposal
            held["screen"] = real_project(proposal)
            return held["screen"]

        def spy_html(screen):
            counts["html"] += 1
            held["rendered"] = screen
            return render_html(screen)

        with patch("tools.qa.rd72_design_intent.propose", spy_propose), patch(
            "tools.qa.rd72_proposal.load_pilot", spy_load
        ), patch("tools.qa.rd72_design_intent._project", spy_project), patch(
            "tools.qa.rd72_proposal_screen_report.render_html", spy_html
        ), patch("tools.qa.rd72_proposal_screen.screen", side_effect=AssertionError("second screen")), patch(
            "tools.qa.rd72_proposal_screen.propose", side_effect=AssertionError("second propose")
        ), patch("pathlib.Path.write_bytes", side_effect=AssertionError("write")), patch(
            "pathlib.Path.write_text", side_effect=AssertionError("write")
        ):
            class _Boom:
                def read(self, _limit: int) -> bytes:
                    raise AssertionError("stdin")

            with patch.object(sys, "stdin", _Boom()):
                review, html = review_pair(PILOT, _MASS)
        self.assertEqual(counts, {"propose": 1, "load": 1, "project": 1, "html": 1})
        self.assertIs(held["path"], PILOT)
        self.assertIs(held["projected"], held["proposal"])
        self.assertIs(held["rendered"], held["screen"])
        self.assertEqual(self.run_intent(_MASS).stdout, review)
        self.assertEqual(self.run_html("--mass-kg", "1540").stdout, html)
        pair = (review, html)
        with self.assertRaises(TypeError):
            pair[0] = b""

        def run_main(args: list[str]) -> int:
            with patch.object(sys, "stdin", _Stream(_Reader(_MASS))), patch.object(
                sys, "stdout", _Stream(_Buffer())
            ), patch.object(sys, "stderr", _Stream(_Buffer())):
                return main(args)

        with patch("tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")) as rendered:
            self.assertEqual(run_main(["--input", str(PILOT)]), 0)
            self.assertEqual(run_main(["--include-screen", "--input", str(PILOT)]), 0)
            self.assertEqual(rendered.call_count, 0)

    def test_size_illegal_bool_and_duplicate_keys_plan_nothing(self) -> None:
        core = _MASS
        exact = b" " * (4096 - len(core)) + core
        self.assertEqual(len(exact), 4096)
        review, html = review_pair(PILOT, exact)
        self.assertEqual(self.run_intent(exact).stdout, review)
        self.assertEqual(self.run_html("--mass-kg", "1540").stdout, html)
        self.assertNotEqual(hashlib.sha256(exact).hexdigest(), hashlib.sha256(_MASS).hexdigest())
        self.assertEqual(html, review_pair(PILOT, _MASS)[1])
        over = exact + b" "
        self.assertEqual(len(over), 4097)
        rejected = (
            over,
            b"",
            b"\xff",
            b"\x80\x80",
            b"\xef\xbb\xbf" + core,
            b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":true,"unit":"kg"}',
            b'{"schema":"rd72-design-intent-1","schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}',
            (
                b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg",'
                b'"path":"file:///PRIVPATH-G115","pilot_write_approved":true}'
            ),
        )
        for raw in rejected:
            with self.subTest(raw=raw[:24]):
                with patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("plan")) as planned:
                    with self.assertRaises(rd72_design_intent._Intent) as caught:
                        review_pair(PILOT, raw)
                self.assertEqual(planned.call_count, 0)
                self.assertEqual(caught.exception.args, ())
                self.assertNotIn(_SECRET, str(caught.exception))
                self.assertNotIn("1540", str(caught.exception))

    def _assert_closed(self, outcome: BaseException, hidden: str) -> None:
        self.assertIsInstance(outcome, ValueError)
        self.assertEqual(outcome.args, ("rejected_proposal",))
        self.assertIsNone(outcome.__cause__)
        self.assertTrue(outcome.__suppress_context__)
        shown = str(outcome)
        self.assertNotIn(_SECRET, shown)
        self.assertNotIn(_IO_SENTINEL, shown)
        self.assertNotIn("1540", shown)
        self.assertNotIn(hidden, shown)

    def _assert_read_entered_api(self, outcome: BaseException, source: Path, kind: type[OSError]) -> None:
        context = outcome.__context__
        self.assertIsInstance(context, StudyError)
        self.assertEqual(context.code, ErrorCode.IO)
        self.assertEqual(context.path, "$input")
        self.assertEqual(context.reason, "cannot read definition: " + source.name)
        self.assertIsInstance(context.__cause__, kind)
        self.assertNotIn(str(source.parent), context.reason)

    def test_path_permission_injection_does_not_leak(self) -> None:
        raw = _MASS
        remote = (
            Path("file://" + _SECRET + "/pilot.json"),
            Path("http://" + _SECRET + ".invalid/pilot.json"),
            Path("https://" + _SECRET + ".invalid/pilot.json"),
            Path("//" + _SECRET + "/share/pilot.json"),
        )
        touched: list[int] = []

        def block(*_args: object, **_kwargs: object) -> None:
            touched.append(1)
            raise AssertionError("filesystem")

        for source in remote:
            with self.subTest(source=str(source)[:48]):
                # Run the pair only after the loader classifies the path as remote.
                # The stand-in raises before any real open, stat, or read.
                if not _remote_path(source):
                    self.fail("remote path is not rejected before file access")
                del touched[:]
                with patch.object(Path, "open", block), patch("io.open", block), patch(
                    "os.open", block
                ), patch("os.stat", block), patch("os.lstat", block), patch(
                    "tools.qa.rd72_proposal_input.read_bounded_bytes", block
                ):
                    with self.assertRaises(ValueError) as caught:
                        review_pair(source, raw)
                outcome = caught.exception
                self._assert_closed(outcome, os.fspath(source))
                self.assertNotIn(str(source), str(outcome))
                context = outcome.__context__
                self.assertIsInstance(context, StudyError)
                self.assertEqual(context.code, ErrorCode.INPUT)
                self.assertEqual(context.path, "$input")
                self.assertEqual(context.reason, "local file required")
                self.assertIsNone(context.__cause__)
                self.assertEqual(touched, [])
        with tempfile.TemporaryDirectory(prefix="rd72-g123-") as tmp:
            root = Path(tmp)
            missing = root / (_SECRET + "-missing.json")
            self.assertFalse(missing.exists())
            with self.assertRaises(ValueError) as caught:
                review_pair(missing, raw)
            self._assert_closed(caught.exception, tmp)
            self._assert_read_entered_api(caught.exception, missing, FileNotFoundError)

            folder = root / (_SECRET + "-dir")
            folder.mkdir()
            self.assertTrue(folder.is_dir())
            with self.assertRaises(ValueError) as caught:
                review_pair(folder, raw)
            self._assert_closed(caught.exception, tmp)
            self._assert_read_entered_api(caught.exception, folder, OSError)
            self.assertNotIsInstance(caught.exception.__context__.__cause__, FileNotFoundError)

            payload = b"not-the-pilot"
            exclusive = root / (_SECRET + ".json")
            _exclusive_file(exclusive, payload)
            calls: list[str] = []
            real_open = Path.open

            def boundary(opened: Path, mode: str = "r", *args: object, **kwargs: object):
                # Path.open("rb") is the call read_bounded_bytes actually makes.
                if _same_file(opened, exclusive):
                    calls.append(mode)
                    raise PermissionError(errno.EACCES, _IO_SENTINEL, os.fspath(opened))
                return real_open(opened, mode, *args, **kwargs)

            with patch.object(Path, "open", boundary):
                with self.assertRaises(ValueError) as caught:
                    review_pair(exclusive, raw)
            outcome = caught.exception
            self.assertEqual(calls, ["rb"])
            self._assert_closed(outcome, tmp)
            self._assert_read_entered_api(outcome, exclusive, PermissionError)
            cause = outcome.__context__.__cause__
            self.assertEqual(cause.errno, errno.EACCES)
            self.assertIn(_IO_SENTINEL, str(cause))
            self.assertEqual(
                os.path.normcase(os.path.abspath(cause.filename)),
                os.path.normcase(os.path.abspath(os.fspath(exclusive))),
            )
            self.assertEqual(exclusive.read_bytes(), payload)

    def test_rejected_misaligned_and_render_failures_return_nothing(self) -> None:
        for parameter, target, unit in (
            ("mass-kg", "1550", "kg"),
            ("mass-kg", "1600", "kg"),
            ("mass-kg", "999", "kg"),
            ("drag-area-m2", "0.62", "m^2"),
        ):
            raw = json.dumps(
                {"schema": "rd72-design-intent-1", "parameter": parameter, "target": target, "unit": unit},
                separators=(",", ":"),
            ).encode("ascii")
            with self.subTest(target=target):
                with self.assertRaises(ValueError) as caught:
                    review_pair(PILOT, raw)
                self.assertEqual(caught.exception.args, ("rejected_proposal",))
                self.assertIsNone(caught.exception.__cause__)
                self.assertNotIn(target, str(caught.exception))
                self.assertNotIn("pilot.json", str(caught.exception))

        def mismatch(item):
            payload = _project(item)
            payload["proposal_study_identity"] = "0" * 64
            return payload

        with patch("tools.qa.rd72_design_intent._project", mismatch), patch(
            "tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")
        ) as rendered:
            with self.assertRaises(ValueError) as caught:
                review_pair(PILOT, _MASS)
        self.assertEqual(caught.exception.args, ("rejected_proposal",))
        self.assertEqual(rendered.call_count, 0)
        self.assertNotIn("1540", str(caught.exception))

        def leak(_screen):
            raise ValueError(_SECRET + " 1540")

        with patch("tools.qa.rd72_proposal_screen_report.render_html", leak):
            with self.assertRaises(ValueError) as caught:
                review_pair(PILOT, _MASS)
        self.assertEqual(caught.exception.args, ("rejected_proposal",))
        self.assertIsNone(caught.exception.__cause__)
        self.assertNotIn(_SECRET, str(caught.exception))
        self.assertNotIn("1540", str(caught.exception))

        with patch("tools.qa.rd72_proposal_screen_report.render_html", side_effect=RuntimeError("render-bug")):
            with self.assertRaises(RuntimeError) as programming:
                review_pair(PILOT, _MASS)
        self.assertEqual(str(programming.exception), "render-bug")

        proposal = propose(PILOT, mass_kg="1540")
        base = _project(proposal)

        def padded(_item):
            payload = dict(base)
            payload["pad"] = "a" * 20000
            return payload

        with patch("tools.qa.rd72_design_intent.propose", return_value=proposal), patch(
            "tools.qa.rd72_design_intent._project", padded
        ), patch("tools.qa.rd72_proposal_screen_report.render_html", side_effect=AssertionError("html")) as rendered:
            with self.assertRaises(OSError) as caught:
                review_pair(PILOT, _MASS)
        self.assertEqual(caught.exception.args, ("bounded output",))
        self.assertEqual(rendered.call_count, 0)

    def test_note_uses_a_static_memory_example(self) -> None:
        text = DOC.read_text(encoding="utf-8")
        review, html = review_pair(PILOT, _MASS)
        alt_review, alt_html = review_pair(PILOT, _ALT)
        mass_row, alt_row = _index(_MASS, review, html), _index(_ALT, alt_review, alt_html)
        for phrase in (
            "review_pair",
            "intent_sha256",
            "raw_sha256",
            "review_sha256",
            "html_sha256",
            "study_identity",
            "proposal_study_identity",
            "original_study_identity",
            "source_sha256",
            "不证明来源",
            "停下",
            "空白",
            "键序",
            "unvalidated",
            "不新增持久化协议",
            "rejected_proposal",
            "bounded output",
            "4096",
            "16384",
            mass_row["raw_sha256"],
            alt_row["raw_sha256"],
            mass_row["review_sha256"],
            alt_row["review_sha256"],
            mass_row["html_sha256"],
            mass_row["original_study_identity"],
            mass_row["proposal_study_identity"],
            mass_row["source_sha256"],
        ):
            self.assertIn(phrase, text, phrase)
        self.assertEqual(mass_row["html_sha256"], alt_row["html_sha256"])
        self.assertNotEqual(mass_row["raw_sha256"], alt_row["raw_sha256"])
        for banned in ("subprocess", "python -c", "ExecutionPolicy", "os.system", "/data1", "SKSJPT"):
            self.assertNotIn(banned, text)


if __name__ == "__main__":
    unittest.main()
