"""RD72-G149: crossed whole-vehicle rolling ends, not same-direction subtraction.

The numbers live in PAIRED_MEASUREMENT.md as an assumed example. This module
reruns that example and enumerates both vehicles' full-power corners. It does
not hash-lock the whole card, pin other files to a historical commit, or read
a private record.
"""

from __future__ import annotations

import hashlib
import inspect
import io
import json
import os
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

from tools.qa.rd72_paired_force import PairedDensityRejected, paired_density, paired_force
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256

ROOT = Path(__file__).resolve().parents[2]
CARD = ROOT / "tools" / "qa" / "rd72" / "PAIRED_MEASUREMENT.md"
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
CARD_GIT = "tools/qa/rd72/PAIRED_MEASUREMENT.md"
PILOT_GIT = "tools/qa/rd72/pilot.json"
SCENARIO = "v60_rr10"
RHO_LOWER = Fraction("1.1")
RHO_UPPER = Fraction("1.2")
RHO_POINT = Fraction("1.2")
DRAG = (Fraction(12), Fraction(14))
LIGHT = (Fraction(8), Fraction(11))
STDOUT_LINES = (
    "wrong strictly one side lower_drag",
    "right crosses stop",
    "tight_one strictly one side lower_drag",
    "other_one crosses stop",
    "filled_zero lighter",
    "missing unknown rolling_difference_S",
)


def _git(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return proc


def _blob_oid(data: bytes) -> str:
    """Git blob id of these exact bytes. Does not write the object database."""
    prefix = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(prefix + data).hexdigest()


def _git_lines(raw: bytes) -> list[str]:
    if b"\r" in raw:
        raise AssertionError("git output contains CR")
    if not raw.endswith(b"\n"):
        raise AssertionError("git output missing LF")
    body = raw[:-1]
    if not body:
        return []
    return [line.decode("utf-8") for line in body.split(b"\n")]


def _logical_lf(data: bytes) -> bytes | None:
    """LF bytes of a pure LF file or one uniform CRLF image of that file.

    Mixed endings, a BOM, and CRCRLF return None. CR bytes are not stripped
    unless every break in the buffer is one CRLF pair.
    """
    if data.startswith(b"\xef\xbb\xbf") or b"\n" not in data:
        return None
    if b"\r" not in data:
        return data
    if b"\r\r\n" in data:
        return None
    if data.count(b"\r") != data.count(b"\n"):
        return None
    stripped = data.replace(b"\r\n", b"")
    if b"\r" in stripped or b"\n" in stripped:
        return None
    restored = data.replace(b"\r\n", b"\n")
    if restored.count(b"\n") != data.count(b"\n") or b"\r" in restored:
        return None
    return restored


def _fence(text: str, lang: str) -> str:
    token = f"```{lang}\n"
    start = text.find(token)
    if start < 0:
        raise AssertionError(lang)
    body_at = start + len(token)
    end = text.find("\n```", body_at)
    if end < 0:
        raise AssertionError("unclosed " + lang)
    return text[body_at:end]


def _card_text(data: bytes) -> str:
    logical = _logical_lf(data)
    if logical is None:
        raise AssertionError("card checkout is not LF or uniform CRLF")
    return logical.decode("utf-8")


def _pilot_document() -> dict:
    raw = PILOT.read_bytes()
    if b"\r" in raw:
        raise AssertionError("pilot contains CR")
    return json.loads(raw.decode("utf-8"), parse_float=Fraction, parse_int=Fraction)


def _cda(document: dict, candidate_id: str) -> Fraction:
    value = document["baseline"]["drag-area-m2"]["value"]
    for candidate in document["candidates"]:
        if candidate["id"] == candidate_id and "drag-area-m2" in candidate["overrides"]:
            value = candidate["overrides"]["drag-area-m2"]["value"]
    if type(value) is not Fraction:
        raise AssertionError(candidate_id)
    return value


def _speed(document: dict) -> Fraction:
    for scenario in document["scenarios"]:
        if scenario["id"] == SCENARIO:
            value = scenario["overrides"]["initial-speed"]["value"]
            if type(value) is not Fraction:
                raise AssertionError("speed token")
            return value
    raise AssertionError(SCENARIO)


def _powers(
    drag_ends: tuple[Fraction, Fraction],
    light_ends: tuple[Fraction, Fraction],
    rho_ends: tuple[Fraction, Fraction],
    cda_drag: Fraction,
    cda_light: Fraction,
    speed: Fraction,
) -> list[tuple[Fraction, Fraction, Fraction, Fraction]]:
    """Independent full-power corners. Each row is Rd, Rl, rho, D."""
    rows = []
    for rolling_drag in drag_ends:
        for rolling_light in light_ends:
            for rho in rho_ends:
                aero_drag = Fraction(1, 2) * rho * cda_drag * speed * speed
                aero_light = Fraction(1, 2) * rho * cda_light * speed * speed
                power_drag = (rolling_drag + aero_drag) * speed
                power_light = (rolling_light + aero_light) * speed
                rows.append((rolling_drag, rolling_light, rho, power_light - power_drag))
    return rows


def _decide(s_lower: Fraction, s_upper: Fraction, rho_lower: Fraction, rho_upper: Fraction) -> dict:
    return paired_density(
        PILOT,
        SCENARIO,
        s_lower,
        s_upper,
        rho_lower=rho_lower,
        rho_upper=rho_upper,
    )


class MeasuredPairExampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disk = CARD.read_bytes()
        cls.text = _card_text(cls.disk)
        cls.example = _fence(cls.text, "python")
        cls.document = _pilot_document()
        cls.speed = _speed(cls.document)
        cls.cda_light = _cda(cls.document, "lighter")
        cls.cda_drag = _cda(cls.document, "lower_drag")

    def test_signature_and_same_direction_false_recommendation(self):
        density = inspect.signature(paired_density)
        self.assertEqual(
            list(density.parameters),
            ["pilot", "scenario_id", "s_lower", "s_upper", "rho_lower", "rho_upper"],
        )
        self.assertIs(density.parameters["rho_lower"].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(density.parameters["rho_upper"].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertNotIn("rho_lower", inspect.signature(paired_force).parameters)
        wrong = _decide(Fraction(3), Fraction(4), RHO_LOWER, RHO_UPPER)
        right = _decide(Fraction(1), Fraction(6), RHO_LOWER, RHO_UPPER)
        self.assertEqual(wrong["recommendation"], "lower_drag")
        self.assertEqual(wrong["interval_relation"], "strictly one side")
        self.assertGreater(wrong["d_interval_W"]["lower"], 0)
        self.assertGreater(wrong["d_interval_W"]["upper"], 0)
        self.assertIsNone(right["recommendation"])
        self.assertIsNone(right["selection"])
        self.assertEqual(right["interval_relation"], "crosses")
        self.assertLess(right["d_interval_W"]["lower"], 0)
        self.assertGreater(right["d_interval_W"]["upper"], 0)
        self.assertNotEqual(right["d_interval_W"]["lower"], 0)
        self.assertNotEqual(right["d_interval_W"]["upper"], 0)
        self.assertFalse(right["field_reversal_asserted"])
        self.assertNotEqual(wrong["d_interval_W"]["lower"], right["d_interval_W"]["lower"])
        self.assertNotEqual(wrong["d_interval_W"]["upper"], right["d_interval_W"]["upper"])
        self.assertEqual(right["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(right["speed_m_s"], self.speed)
        self.assertFalse(right["declared_range_substituted"])
        self.assertFalse(right["per_vehicle_density"])
        self.assertEqual(right["rho_source"], "operator_shared_target")
        self.assertEqual(right["source"], "assumed")
        self.assertEqual(right["scientific_validation"], "unvalidated")
        with self.assertRaises(PairedDensityRejected) as caught:
            _decide(Fraction(4), Fraction(3), RHO_LOWER, RHO_UPPER)
        self.assertEqual(str(caught.exception), "invalid_bound")
        self.assertIsNone(caught.exception.__cause__)

    def test_full_power_corners_use_crossed_ends_only(self):
        self.assertEqual(self.cda_light - self.cda_drag, Fraction("0.03"))
        declared = self.document["baseline"]["air-density-kg-m3"]["range"]
        self.assertLess(declared[0], RHO_LOWER)
        self.assertLess(RHO_UPPER, declared[1])
        self.assertNotEqual((RHO_LOWER, RHO_UPPER), tuple(declared))
        rows = _powers(DRAG, LIGHT, (RHO_LOWER, RHO_UPPER), self.cda_drag, self.cda_light, self.speed)
        self.assertEqual(len(rows), 8)
        gaps = [item[3] for item in rows]
        right = _decide(Fraction(1), Fraction(6), RHO_LOWER, RHO_UPPER)
        self.assertEqual(min(gaps), right["d_interval_W"]["lower"])
        self.assertEqual(max(gaps), right["d_interval_W"]["upper"])
        same = [
            gap
            for rolling_drag, rolling_light, _rho, gap in rows
            if (rolling_drag, rolling_light) in {(DRAG[0], LIGHT[0]), (DRAG[1], LIGHT[1])}
        ]
        self.assertEqual(len(same), 4)
        self.assertTrue(all(gap > 0 for gap in same))
        self.assertGreater(min(same), min(gaps))
        crossed_negative = [
            gap
            for rolling_drag, rolling_light, _rho, gap in rows
            if (rolling_drag, rolling_light) == (DRAG[1], LIGHT[0])
        ]
        self.assertEqual(len(crossed_negative), 2)
        self.assertTrue(all(gap < 0 for gap in crossed_negative))
        wrong = _decide(Fraction(3), Fraction(4), RHO_LOWER, RHO_UPPER)
        self.assertEqual(min(same), wrong["d_interval_W"]["lower"])
        self.assertEqual(max(same), wrong["d_interval_W"]["upper"])

    def test_one_bound_and_missing_side(self):
        tight_rows = _powers(
            (Fraction(12), Fraction(12)),
            LIGHT,
            (RHO_LOWER, RHO_UPPER),
            self.cda_drag,
            self.cda_light,
            self.speed,
        )
        tight = _decide(Fraction(1), Fraction(4), RHO_LOWER, RHO_UPPER)
        tight_gaps = [item[3] for item in tight_rows]
        self.assertTrue(all(gap > 0 for gap in tight_gaps))
        self.assertEqual(min(tight_gaps), tight["d_interval_W"]["lower"])
        self.assertEqual(max(tight_gaps), tight["d_interval_W"]["upper"])
        self.assertEqual(tight["recommendation"], "lower_drag")
        self.assertEqual(tight["interval_relation"], "strictly one side")
        still_rows = _powers(
            DRAG,
            (Fraction(8), Fraction(9)),
            (RHO_LOWER, RHO_UPPER),
            self.cda_drag,
            self.cda_light,
            self.speed,
        )
        still = _decide(Fraction(3), Fraction(6), RHO_LOWER, RHO_UPPER)
        still_gaps = [item[3] for item in still_rows]
        self.assertLess(min(still_gaps), 0)
        self.assertGreater(max(still_gaps), 0)
        self.assertEqual(min(still_gaps), still["d_interval_W"]["lower"])
        self.assertEqual(max(still_gaps), still["d_interval_W"]["upper"])
        self.assertIsNone(still["recommendation"])
        self.assertEqual(still["interval_relation"], "crosses")
        filled = _decide(Fraction(12), Fraction(14), RHO_LOWER, RHO_UPPER)
        self.assertEqual(filled["recommendation"], "lighter")
        self.assertLess(filled["d_interval_W"]["upper"], 0)
        missing = paired_density(PILOT, SCENARIO, rho_lower=RHO_LOWER, rho_upper=RHO_UPPER)
        self.assertIsNone(missing["d_interval_W"])
        self.assertIsNone(missing["recommendation"])
        self.assertEqual(missing["supplements"], ("rolling_difference_S",))
        self.assertNotEqual(missing["interval_relation"], filled["interval_relation"])
        labels = still["nominal_crr_context"]["same_speed_labels"]
        self.assertEqual({item["scenario_id"] for item in labels}, {"v60_rr10", "v60_rr12"})
        self.assertTrue(all(item["used_in_S"] is False for item in labels))
        point = _decide(Fraction(5), Fraction(5), RHO_POINT, RHO_POINT)
        self.assertGreater(point["d_interval_W"]["lower"], 0)
        self.assertNotEqual(point["d_interval_W"]["lower"], 0)
        self.assertLess(point["d_interval_W"]["lower"], Fraction(1, 1_000_000))
        self.assertIsNone(point["touch_side"])
        self.assertEqual(point["recommendation"], "lower_drag")
        shown = format(float(point["d_interval_W"]["lower"]), ".6f")
        self.assertEqual(shown, "0.000000")
        self.assertNotEqual(point["d_interval_W"]["lower"], Fraction(shown))

    def test_copied_example_stdout_is_exact(self):
        self.assertNotIn("float(", self.example.replace("format(float(", "", 1))
        self.assertNotRegex(self.example, r"Fraction\(\s*\d+\.\d+")
        self.assertIn('Fraction("1.1")', self.example)
        self.assertIn('Fraction("1.2")', self.example)
        self.assertIn('pilot = "tools/qa/rd72/pilot.json"', self.example)
        proc = subprocess.run(
            [sys.executable, "-B", "-c", self.example],
            cwd=ROOT,
            capture_output=True,
        )
        expected_text = os.linesep.join(STDOUT_LINES) + os.linesep
        expected = expected_text.encode("ascii")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(proc.stdout, expected)
        self.assertGreater(len(proc.stdout), 0)
        preserved = io.TextIOWrapper(io.BytesIO(proc.stdout), encoding="ascii", newline="").read()
        universal = io.TextIOWrapper(io.BytesIO(proc.stdout), encoding="ascii", newline=None).read()
        self.assertEqual(preserved, expected_text)
        self.assertEqual(universal, "\n".join(STDOUT_LINES) + "\n")
        printed = subprocess.run(
            [sys.executable, "-B", "-c", "print('ok')"],
            cwd=ROOT,
            capture_output=True,
        )
        self.assertEqual(printed.returncode, 0)
        self.assertEqual(printed.stderr, b"")
        self.assertEqual(printed.stdout, b"ok" + os.linesep.encode("ascii"))
        printed_text = subprocess.run(
            [sys.executable, "-B", "-c", "print('ok')"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(printed_text.returncode, 0)
        self.assertEqual(printed_text.stderr, "")
        self.assertEqual(printed_text.stdout, "ok\n")
        binary = subprocess.run(
            [sys.executable, "-B", "-c", "import sys; sys.stdout.buffer.write(b'ok\\n')"],
            cwd=ROOT,
            capture_output=True,
        )
        self.assertEqual(binary.stdout, b"ok\n")
        self.assertEqual(binary.stderr, b"")
        crcrlf = subprocess.run(
            [sys.executable, "-B", "-c", "import sys; sys.stdout.buffer.write(b'x\\r\\r\\n')"],
            cwd=ROOT,
            capture_output=True,
        )
        self.assertEqual(crcrlf.stdout, b"x\r\r\n")
        self.assertEqual(
            io.TextIOWrapper(io.BytesIO(crcrlf.stdout), encoding="ascii", newline="").read(),
            "x\r\r\n",
        )
        self.assertEqual(
            io.TextIOWrapper(io.BytesIO(crcrlf.stdout), encoding="ascii", newline=None).read(),
            "x\n\n",
        )
        translated = subprocess.run(
            [sys.executable, "-B", "-c", "import sys; sys.stdout.buffer.write(b'x\\r\\r\\n')"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(translated.stdout, "x\n\n")
        self.assertNotEqual(translated.stdout.encode("ascii"), crcrlf.stdout)

    def test_card_text_links_and_pilot_lock(self):
        logical = _logical_lf(self.disk)
        self.assertIsNotNone(logical)
        assert logical is not None
        crlf = logical.replace(b"\n", b"\r\n")
        self.assertEqual(_logical_lf(crlf), logical)
        self.assertNotEqual(crlf, logical)
        crcrlf = crlf.replace(b"\n", b"\r\n")
        self.assertIn(b"\r\r\n", crcrlf)
        self.assertIsNone(_logical_lf(crcrlf))
        mixed = logical.replace(b"\n", b"\r\n", 1)
        self.assertIsNone(_logical_lf(mixed))
        self.assertNotIn(b"\r", logical)
        section = self.text.split("### 假设例：交叉端点，不要同向相减", 1)[1]
        section = section.split("\n## ", 1)[0]
        for phrase in (
            "12−11 = 1",
            "14−8 = 6",
            "12−8 = 4",
            "14−11 = 3",
            "S∈[1, 4]",
            "S∈[3, 6]",
            "S∈[12, 14]",
            "assumed",
            "0.000000",
            "禁止把未知写成 0",
            "不要交给外部模型",
        ):
            self.assertIn(phrase, section)
        for line in STDOUT_LINES:
            self.assertIn(line, section)
        template = _fence(self.text, "markdown")
        self.assertIn("| R_roll,lighter 与 R_roll,lower_drag，单位 N | 缺失 |", template)
        self.assertNotIn("12−11", template)
        self.assertIn("S∈[L_lower_drag−U_lighter,U_lower_drag−L_lighter]", self.text)
        self.assertIn("S>0 表示 lighter 少滚阻", self.text)
        self.assertIn("标定与留出不能复用同一观测", self.text)
        self.assertIn("科学状态保持 unvalidated", self.text)
        self.assertIn("不把未知填零", self.text)
        hrefs = []
        for line in self.text.split("\n"):
            cursor = 0
            while True:
                left = line.find("](", cursor)
                if left < 0:
                    break
                right = line.find(")", left + 2)
                self.assertGreater(right, left)
                hrefs.append(line[left + 2 : right])
                cursor = right + 1
        self.assertEqual(
            hrefs,
            [
                "MEASUREMENT_INTAKE.md",
                "MEASUREMENT_SPLIT.md",
                "MEASUREMENT_BATCHES.md",
                "measurement.blank.json",
            ],
        )
        for href in hrefs:
            self.assertNotIn("://", href)
            target = (CARD.parent / href).resolve()
            self.assertTrue(target.is_file(), href)
            self.assertTrue(str(target).startswith(str(ROOT.resolve())))
        card_attr = _git_lines(_git(["check-attr", "text", "--", CARD_GIT]).stdout)
        self.assertEqual(card_attr, [CARD_GIT + ": text: unspecified"])
        pilot_attr = _git_lines(
            _git(["check-attr", "text", "linguist-generated", "--", PILOT_GIT]).stdout
        )
        self.assertEqual(
            pilot_attr,
            [
                PILOT_GIT + ": text: unset",
                PILOT_GIT + ": linguist-generated: set",
            ],
        )
        self.assertEqual(CARD.relative_to(ROOT).as_posix(), CARD_GIT)
        head_card = _git(["cat-file", "blob", "HEAD:" + CARD_GIT]).stdout
        self.assertEqual(_logical_lf(head_card), logical)
        raw_oid = _git_lines(_git(["hash-object", "--no-filters", "--", CARD_GIT]).stdout)
        self.assertEqual(raw_oid, [_blob_oid(self.disk)])
        # Git may preserve the checkout bytes or clean uniform CRLF to LF.
        card_oid = _git_lines(_git(["hash-object", "--", CARD_GIT]).stdout)
        self.assertIn(card_oid, (raw_oid, [_blob_oid(logical)]))
        pilot_disk = PILOT.read_bytes()
        self.assertEqual(hashlib.sha256(pilot_disk).hexdigest(), EXPECTED_SHA256)
        self.assertNotIn(b"\r", pilot_disk)
        pilot_oid = _git_lines(_git(["hash-object", "--", PILOT_GIT]).stdout)
        head_oid = _git_lines(_git(["rev-parse", "HEAD:" + PILOT_GIT]).stdout)
        self.assertEqual(pilot_oid, head_oid)
        self.assertEqual(pilot_oid, [_blob_oid(pilot_disk)])
        self.assertEqual(_git(["cat-file", "blob", "HEAD:" + PILOT_GIT]).stdout, pilot_disk)
        raw = io.BytesIO()
        wrapper = io.TextIOWrapper(raw, encoding="utf-8", newline="\r\n")
        wrapper.write("ok\n")
        wrapper.flush()
        self.assertEqual(raw.getvalue(), b"ok\r\n")
        self.assertNotEqual(raw.getvalue(), b"ok\n")
        kept = io.StringIO("x\r\r\n", newline="")
        kept_text = kept.read()
        self.assertEqual(kept_text, "x\r\r\n")
        translated = io.StringIO("x\r\r\n", newline=None)
        translated_text = translated.read()
        self.assertEqual(translated_text, "x\n\n")
        self.assertNotEqual(translated_text, kept_text)
