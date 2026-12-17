"""Selection paths at the top of the RD72 quickstart.

Reuses the quickstart document reader. Checks that the current-checkout
directory points at real pages and executable modules, then walks the two
public intent targets and one missing archive path. Does not call a model,
open a private study, start a native solver, or replay.

The historical command segment is the working-tree bytes from its marker
through EOF. A checkout may keep the Git LF image or that same image with
each LF written once as CRLF. The signature test reads those bytes. It does
not ask Git, the host, or a text-mode reader which image is present.
"""

from __future__ import annotations

import hashlib
import inspect
import io
import json
import re
import subprocess
import sys
import tempfile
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
# One LF-to-CRLF pass over that Git image: 14,416 + 189 bytes, 189 CRLF pairs.
BASELINE_CRLF_SHA256 = "9fdefda8607920855e3f3294ee19c8a5eac875c2f9e50ec2985fd45492b6b283"
_BASELINE_LF_BYTES = 14416
_BASELINE_CRLF_BYTES = 14605
_BASELINE_NEWLINES = 189
_BOM = b"\xef\xbb\xbf"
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


def _historical_segment(raw: bytes) -> bytes | None:
    """Bytes from the one historical marker through EOF.

    A BOM, a missing marker, or a second marker hides that range. Nothing
    in the buffer is translated.
    """
    if _BOM in raw:
        return None
    marker = BASELINE_MARK.encode("utf-8")
    if raw.count(marker) != 1:
        return None
    return raw[raw.index(marker) :]


def _newline_kind(segment: bytes) -> str | None:
    """Return lf or crlf when every break is that sequence and the buffer ends with it."""
    crlf = bare_lf = bare_cr = 0
    index = 0
    size = len(segment)
    while index < size:
        byte = segment[index]
        if byte == 0x0D:
            if index + 1 < size and segment[index + 1] == 0x0A:
                crlf += 1
                index += 2
                continue
            bare_cr += 1
            index += 1
            continue
        if byte == 0x0A:
            bare_lf += 1
        index += 1
    if bare_cr or (crlf and bare_lf) or (crlf == 0 and bare_lf == 0):
        return None
    if crlf:
        if not segment.endswith(b"\r\n"):
            return None
        return "crlf"
    if not segment.endswith(b"\n"):
        return None
    return "lf"


def historical_signature(raw: bytes) -> str | None:
    """SHA-256 of the historical segment when it is one of the two legal images.

    The images are the Git LF bytes and those bytes with each LF written once
    as CRLF. Any other newline form, length, or text returns None. The host
    is not consulted.
    """
    segment = _historical_segment(raw)
    if segment is None:
        return None
    kind = _newline_kind(segment)
    digest = hashlib.sha256(segment).hexdigest()
    if (
        kind == "lf"
        and digest == BASELINE_SHA256
        and len(segment) == _BASELINE_LF_BYTES
        and segment.count(b"\n") == _BASELINE_NEWLINES
    ):
        return digest
    if (
        kind == "crlf"
        and digest == BASELINE_CRLF_SHA256
        and len(segment) == _BASELINE_CRLF_BYTES
        and segment.count(b"\r\n") == _BASELINE_NEWLINES
        and segment.count(b"\n") == _BASELINE_NEWLINES
    ):
        return digest
    return None


def _sibling_images(segment: bytes) -> tuple[bytes, bytes]:
    """Return the LF image and its single CRLF conversion.

    Used only to build fixtures from a segment that already matches one
    published signature. Acceptance does not call this.
    """
    digest = hashlib.sha256(segment).hexdigest()
    if digest == BASELINE_SHA256:
        lf = segment
        crlf = lf.replace(b"\n", b"\r\n")
    elif digest == BASELINE_CRLF_SHA256:
        crlf = segment
        lf = crlf.replace(b"\r\n", b"\n")
    else:
        raise AssertionError(digest)
    if b"\r" in lf or hashlib.sha256(lf).hexdigest() != BASELINE_SHA256:
        raise AssertionError("lf image is not the git baseline")
    if lf.replace(b"\n", b"\r\n") != crlf or hashlib.sha256(crlf).hexdigest() != BASELINE_CRLF_SHA256:
        raise AssertionError("crlf image is not one conversion of the lf baseline")
    if (
        len(lf) != _BASELINE_LF_BYTES
        or lf.count(b"\n") != _BASELINE_NEWLINES
        or len(crlf) != _BASELINE_CRLF_BYTES
        or crlf.count(b"\r\n") != _BASELINE_NEWLINES
    ):
        raise AssertionError("published historical size does not match")
    return lf, crlf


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
        segment = raw[index:]
        signature = hashlib.sha256(segment).hexdigest()
        self.assertEqual(signature, historical_signature(raw))
        # The segment bytes pick the digest. The host does not.
        if b"\r" not in segment:
            self.assertEqual(signature, BASELINE_SHA256)
        else:
            self.assertEqual(signature, BASELINE_CRLF_SHA256)
        self.assertEqual(raw[:index].count(BASELINE_MARK.encode("utf-8")), 0)
        self.assertIn(ANCHOR, self.top)
        self.assertNotIn("https://", self.top)
        self.assertNotIn("python -B -c", self.top)

    def test_historical_segment_accepts_only_lf_and_crlf_images(self) -> None:
        raw = DOC_PATH.read_bytes()
        marker = BASELINE_MARK.encode("utf-8")
        signature = historical_signature(raw)
        self.assertIn(signature, (BASELINE_SHA256, BASELINE_CRLF_SHA256))
        index = raw.index(marker)
        prefix, segment = raw[:index], raw[index:]
        lf, crlf = _sibling_images(segment)
        self.assertEqual(len(crlf), len(lf) + _BASELINE_NEWLINES)
        self.assertNotEqual(BASELINE_SHA256, BASELINE_CRLF_SHA256)
        decision = "\n".join((
            inspect.getsource(_historical_segment),
            inspect.getsource(_newline_kind),
            inspect.getsource(historical_signature),
        ))
        for banned in (
            "replace(",
            ".strip",
            "read_text",
            "splitlines",
            "TextIOWrapper",
            "os.name",
            "sys.platform",
            "linesep",
            "autocrlf",
            "gitattributes",
            "subprocess",
            "git ",
        ):
            self.assertNotIn(banned, decision, banned)
        if b"\r" not in prefix:
            prefix_lf = prefix
            prefix_crlf = prefix.replace(b"\n", b"\r\n")
            self.assertEqual(prefix_lf + lf, raw)
        else:
            self.assertEqual(prefix.count(b"\n"), prefix.count(b"\r\n"))
            self.assertNotIn(b"\r\r", prefix)
            prefix_crlf = prefix
            prefix_lf = prefix.replace(b"\r\n", b"\n")
            self.assertNotIn(b"\r", prefix_lf)
            self.assertEqual(prefix_crlf + crlf, raw)
        token = b'id="current-paths"'
        self.assertIn(token, prefix_lf)
        self.assertNotIn(marker, prefix_lf)
        edited_lf = prefix_lf.replace(token, b'id="current-route"', 1)
        self.assertEqual(len(edited_lf), len(prefix_lf))
        edited_crlf = edited_lf.replace(b"\n", b"\r\n")
        fresh = "目录行已改，历史命令不动。\n".encode()
        self.assertNotIn(marker, fresh)
        self.assertNotIn(_BOM, fresh)

        accepted = {
            "consistent-lf": (prefix_lf + lf, BASELINE_SHA256),
            "consistent-crlf": (prefix_crlf + crlf, BASELINE_CRLF_SHA256),
            "edited-directory-lf": (edited_lf + lf, BASELINE_SHA256),
            "edited-directory-crlf": (edited_crlf + crlf, BASELINE_CRLF_SHA256),
            "replaced-directory-lf": (fresh + lf, BASELINE_SHA256),
            "replaced-directory-crlf": (fresh.replace(b"\n", b"\r\n") + crlf, BASELINE_CRLF_SHA256),
        }
        rejected: dict[str, bytes] = {}

        def add_rejected(label: str, buf: bytes) -> None:
            self.assertIsNone(historical_signature(buf), label)
            if buf.count(marker) == 1 and _BOM not in buf:
                digest = hashlib.sha256(buf[buf.index(marker) :]).hexdigest()
                self.assertNotIn(digest, (BASELINE_SHA256, BASELINE_CRLF_SHA256), label)
            rejected[label] = buf

        for label, (buf, expected) in accepted.items():
            self.assertEqual(historical_signature(buf), expected, label)
        for label, image, sep in (("lf", lf, b"\n"), ("crlf", crlf, b"\r\n")):
            base = prefix_lf if sep == b"\n" else prefix_crlf
            other = b"\r\n" if sep == b"\n" else b"\n"
            mixed = image.replace(sep, other, 1)
            normalized = mixed.replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(normalized).hexdigest(), BASELINE_SHA256, label)
            self.assertIsNone(_newline_kind(mixed), label)
            add_rejected(f"{label}-mixed", base + mixed)
            crcrlf = image.replace(b"\n", b"\r\r\n") if sep == b"\n" else image.replace(b"\n", b"\r\n")
            self.assertIn(b"\r\r\n", crcrlf, label)
            self.assertEqual(crcrlf.count(b"\r\r\n"), _BASELINE_NEWLINES, label)
            self.assertEqual(hashlib.sha256(crcrlf.replace(b"\r", b"")).hexdigest(), BASELINE_SHA256, label)
            add_rejected(f"{label}-crcrlf", base + crcrlf)
            bare = image.replace(sep, b"\r")
            self.assertNotIn(b"\n", bare, label)
            self.assertEqual(hashlib.sha256(bare.replace(b"\r", b"\n")).hexdigest(), BASELINE_SHA256, label)
            add_rejected(f"{label}-bare-cr", base + bare)
            body = image[: -len(sep)]
            head, found, last = body.rpartition(sep)
            self.assertTrue(found and last, label)
            add_rejected(f"{label}-missing-last-line", base + head + sep)
            add_rejected(f"{label}-extra-last-line", base + image + "多出的一行".encode() + sep)
            add_rejected(f"{label}-missing-final-newline", base + image[: -len(sep)])
            add_rejected(f"{label}-extra-final-newline", base + image + sep)
            spaced = image.replace(sep, b"  " + sep, 1)
            self.assertNotEqual(spaced, image, label)
            add_rejected(f"{label}-inserted-space", base + spaced)
            padded = image + b"   "
            self.assertEqual(padded.strip(), image.strip(), label)
            self.assertNotEqual(padded, image, label)
            add_rejected(f"{label}-padding-strip-would-hide", base + padded)
            at = image.find(b"python -B")
            self.assertGreater(at, 0, label)
            tampered = bytearray(image)
            tampered[at] = ord("q")
            self.assertEqual(len(tampered), len(image), label)
            self.assertNotEqual(bytes(tampered), image, label)
            add_rejected(f"{label}-tampered-body", base + bytes(tampered))
            add_rejected(f"{label}-bom-on-segment", base + _BOM + image)
        gone = lf.replace(marker, b"", 1)
        self.assertNotIn(marker, gone)
        add_rejected("missing-marker", prefix_lf + gone)
        replaced = lf.replace(marker, b"X" * len(marker), 1)
        self.assertEqual(len(replaced), len(lf))
        self.assertNotIn(marker, replaced)
        add_rejected("replaced-marker", prefix_lf + replaced)
        before = prefix_lf + marker + b"\n" + lf
        after = prefix_lf + lf + marker + b"\n"
        self.assertGreaterEqual(before.count(marker), 2)
        self.assertGreaterEqual(after.count(marker), 2)
        add_rejected("duplicate-marker-before", before)
        add_rejected("duplicate-marker-after", after)
        add_rejected("bom-file-lf", _BOM + prefix_lf + lf)
        add_rejected("bom-file-crlf", _BOM + prefix_crlf + crlf)
        mixed_file = prefix_lf + lf.replace(b"\n", b"\r\n", 1)
        text = io.TextIOWrapper(io.BytesIO(mixed_file), encoding="utf-8", newline=None).read()
        self.assertNotIn("\r", text)
        norm = text[text.index(BASELINE_MARK) :].encode("utf-8")
        self.assertEqual(hashlib.sha256(norm).hexdigest(), BASELINE_SHA256)
        self.assertIsNone(historical_signature(mixed_file))
        with tempfile.TemporaryDirectory(prefix="rd72-g122-newlines-") as temporary:
            directory = Path(temporary).resolve()
            self.assertFalse(directory.is_relative_to(ROOT.resolve()))
            dest = directory / "QUICKSTART.md"
            for label, (buf, expected) in accepted.items():
                dest.write_bytes(buf)
                self.assertEqual(dest.read_bytes(), buf, label)
                self.assertEqual(historical_signature(dest.read_bytes()), expected, label)
            for label, buf in rejected.items():
                dest.write_bytes(buf)
                self.assertEqual(dest.read_bytes(), buf, label)
                self.assertIsNone(historical_signature(dest.read_bytes()), label)
        self.assertEqual(DOC_PATH.read_bytes(), raw)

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
