"""Recompute RD72 proposal tie points from the frozen pilot literals.

The oracle is the decimal text of pilot.json plus g = 9.80665 m/s^2.
Savings are exact rationals. This module does not import proposal-screen
or interval-math code.

PROPOSAL_THRESHOLDS.md is ordinary Markdown. Its checkout is the locked LF
bytes or those same bytes with every LF written as CRLF. Application stdout
keeps the separate POSIX and Windows raw digests from #250.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
DOC = ROOT / "tools" / "qa" / "rd72" / "PROPOSAL_THRESHOLDS.md"
_DECIMAL = re.compile(r"^[+]?(?:\d+(?:\.\d*)?|\.\d+)$")
_EXACT_LINE = re.compile(r"^exact (\S+) (\S+) (\d+/\d+)$")
_INPUT_LINE = re.compile(r"^([a-z0-9_]+)=(\S+)$")
_KEPT_LF = {
    ("mass-kg", "1540"): "d50762395b79b1c7bf2976dd13836b261b69a60fe56caed7bb4025d910e821e3",
    ("mass-kg", "1599"): "0db556026955993edff679f76f0d021336e07af3cc3bc4dc2946af3cf2beda0d",
    ("drag-area-m2", "0.61"): "3bc779f1158259f9a11c88258b05bcccb1d2a8063c9459142fb2ac23d7094973",
    ("drag-area-m2", "0.6499999999999999"): "0a6cee98efdea0f83e008631479cde93d1f4ff830a854085aabe025f46b0b81e",
}
_WINDOWS_CRLF_061 = "8be688bc0a18bdc86de09ced7fb1a6a9b2153cecb89b475e97ceaab4a93426ca"
# LF bytes of PROPOSAL_THRESHOLDS.md at d2437777. A CRLF checkout is that
# image with each LF replaced by CRLF and no other change.
_DOC_LF_SHA256 = "b3a78f5b139bcc7edb2df892cf7f8b01cd425803ceac7e4c6aaaa7038d7d1d42"
_CHECKOUT_CHILD = "RD72_G97_CHECKOUT_CHILD"


def _cells(line: str) -> list[str]:
    return [part.strip() for part in line.strip().strip("|").split("|")]


def _doc_lines(text: str) -> list[str]:
    # The whole-file check has already turned a uniform checkout into LF text.
    if "\r" in text:
        raise AssertionError("threshold document contains CR")
    return text.split("\n")


def _host_kind() -> str:
    if os.linesep == "\n":
        return "lf"
    if os.linesep == "\r\n":
        return "crlf"
    raise AssertionError(f"unsupported newline {os.linesep!r}")


def _sep(kind: str) -> bytes:
    if kind == "lf":
        return b"\n"
    if kind == "crlf":
        return b"\r\n"
    raise AssertionError(kind)


def _census(data: bytes) -> tuple[int, int, int]:
    crlf = lf = bare = 0
    index = 0
    size = len(data)
    while index < size:
        if data[index] == 13:
            if index + 1 < size and data[index + 1] == 10:
                crlf += 1
                index += 2
            else:
                bare += 1
                index += 1
            continue
        if data[index] == 10:
            lf += 1
        index += 1
    return crlf, lf, bare


def _pure(data: bytes, kind: str) -> bool:
    crlf, lf, bare = _census(data)
    if bare or not data.endswith(_sep(kind)):
        return False
    if kind == "lf":
        return crlf == 0 and lf > 0
    return lf == 0 and crlf > 0


def _newline_count(data: bytes, kind: str) -> int:
    crlf, lf, bare = _census(data)
    if bare:
        return -1
    if kind == "lf":
        return lf if crlf == 0 else -1
    return crlf if lf == 0 else -1


def _ordinary_text_lf(data: bytes) -> bytes:
    """LF bytes of one BOM-free UTF-8 file that is entirely LF or entirely CRLF.

    Mixed newlines, a bare CR, a missing final terminator, and a translation
    that would add or drop a line are rejected before any line is split.
    The caller's buffer is not modified.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        raise AssertionError("text checkout has a BOM")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AssertionError("text checkout is not UTF-8") from exc
    crlf, lf, bare = _census(data)
    if bare:
        raise AssertionError("text checkout contains a bare CR")
    if crlf and lf:
        raise AssertionError("text checkout mixes LF and CRLF")
    if crlf == 0 and lf == 0:
        raise AssertionError("text checkout has no newline")
    if crlf:
        if not data.endswith(b"\r\n"):
            raise AssertionError("text checkout is missing its final newline")
        logical = data.replace(b"\r\n", b"\n")
        if b"\r" in logical or logical.replace(b"\n", b"\r\n") != data:
            raise AssertionError("text checkout would add or drop a line")
        return logical
    if not data.endswith(b"\n"):
        raise AssertionError("text checkout is missing its final newline")
    return data


def _threshold_text(data: bytes) -> str:
    logical = _ordinary_text_lf(data)
    if hashlib.sha256(logical).hexdigest() != _DOC_LF_SHA256:
        raise AssertionError("threshold document text does not match the locked bytes")
    return logical.decode("utf-8")


def _reject_forbidden_imports(data: bytes) -> None:
    text = _ordinary_text_lf(data).decode("utf-8")
    if "split" + "lines" in text or "text" + "=True" in text:
        raise AssertionError("source weakens newline or text checks")
    imports = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("import ", "from ")):
            imports.append(stripped)
            if (
                "rd72_proposal_screen" in stripped
                or "rd72_interval_math" in stripped
                or "rd72_proposal" in stripped
            ):
                raise AssertionError(stripped)
    if not any(item.startswith("import hashlib") for item in imports):
        raise AssertionError("import scan did not see the module imports")


def _translate(data: bytes, kind: str) -> bytes:
    if not _pure(data, kind):
        raise AssertionError("not a single-platform newline image")
    if kind == "lf":
        return data.replace(b"\n", b"\r\n")
    return data.replace(b"\r\n", b"\n")


def _column(kind: str) -> str:
    return "stdout_lf_sha256" if kind == "lf" else "stdout_crlf_sha256"


def _other_column(kind: str) -> str:
    return "stdout_crlf_sha256" if kind == "lf" else "stdout_lf_sha256"


def _accepts_platform_image(data: bytes, row: dict[str, str]) -> bool:
    kind = _host_kind()
    digest = hashlib.sha256(data).hexdigest()
    return (
        _pure(data, kind)
        and _newline_count(data, kind) == int(row["newlines"])
        and len(data) == int(row["lf_bytes" if kind == "lf" else "crlf_bytes"])
        and digest == row[_column(kind)]
        and digest != row[_other_column(kind)]
    )


def _variants(data: bytes, kind: str) -> list[tuple[str, bytes]]:
    sep = _sep(kind)
    other = b"\r\n" if kind == "lf" else b"\n"
    mark = sep + b"  "
    at = data.find(mark)
    if at < 0:
        raise AssertionError("indent not found")
    spaced = data[:at] + sep + b"   " + data[at + len(mark) :]
    at_data = data.find(b"rd72-design-proposal-1")
    if at_data < 0:
        raise AssertionError("schema text not found")
    changed = bytearray(data)
    changed[at_data] ^= 0x20
    return [
        ("mixed", data.replace(sep, other, 1)),
        ("bare-cr", data.replace(sep, b"\r")),
        ("missing-ending", data[: -len(sep)]),
        ("added-newline", data + sep),
        ("removed-newline", data.replace(sep, b"", 1)),
        ("changed-space", spaced),
        ("changed-data", bytes(changed)),
    ]


def _table(text: str, header_name: str) -> list[dict[str, str]]:
    lines = _doc_lines(text)
    for index, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        header = _cells(line)
        if header_name not in header:
            continue
        rows: list[dict[str, str]] = []
        for nxt in lines[index + 1 :]:
            if not nxt.startswith("|"):
                break
            row = _cells(nxt)
            if row and all(item and set(item) <= set("-: ") for item in row):
                continue
            if len(row) != len(header):
                raise AssertionError(f"{header_name} row width {len(row)} != {len(header)}")
            rows.append(dict(zip(header, row)))
        return rows
    raise AssertionError(f"missing table column {header_name}")


def _fence(text: str, lang: str) -> str:
    marker = f"```{lang}"
    start = text.index(marker)
    body = text[start + len(marker) :]
    end = body.index("```")
    return body[:end].strip("\n")


def _decimal_token(index: int, places: int) -> str:
    if places == 0:
        return str(index)
    scale = 10**places
    whole, frac = divmod(index, scale)
    return f"{whole}.{frac:0{places}d}"


def _places(token: str) -> int:
    return 0 if "." not in token else len(token.split(".", 1)[1])


def _json_decimal(value: float) -> Decimal:
    dumped = json.dumps(value, allow_nan=False)
    reread = json.loads(dumped)
    if type(reread) is not float or not math.isfinite(reread):
        raise ValueError("non-finite json decimal")
    return Decimal(json.dumps(reread, allow_nan=False))


def _lossless(token: str) -> bool:
    if not _DECIMAL.fullmatch(token) or len(token) > 64:
        return False
    dec = Decimal(token)
    if not dec.is_finite():
        return False
    value = float(dec)
    if not math.isfinite(value):
        return False
    try:
        return _json_decimal(value) == dec
    except (ValueError, ArithmeticError):
        return False


def _round_half_up(value: Fraction, places: int) -> str:
    scale = 10**places
    quotient, remainder = divmod(value.numerator * scale, value.denominator)
    if 2 * remainder >= value.denominator:
        quotient += 1
    return _decimal_token(quotient, places)


def _finite_decimal(value: Fraction) -> bool:
    denominator = value.denominator
    while denominator % 2 == 0:
        denominator //= 2
    while denominator % 5 == 0:
        denominator //= 5
    return denominator == 1


class ProposalThresholdTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.doc_bytes = DOC.read_bytes()
        cls.doc = _threshold_text(cls.doc_bytes)
        cls.pilot = json.loads(cls.pilot_bytes.decode("utf-8"), parse_float=str, parse_int=str)
        cls.inputs = {}
        for line in _doc_lines(_fence(cls.doc, "inputs")):
            if not line.strip():
                continue
            key, value = _INPUT_LINE.fullmatch(line).groups()
            cls.inputs[key] = value
        cls.exact = {}
        for line in _doc_lines(_fence(cls.doc, "exact")):
            if not line.strip():
                continue
            scenario, parameter, value = _EXACT_LINE.fullmatch(line).groups()
            cls.exact[(scenario, parameter)] = Fraction(value)
        cls.rules = _table(cls.doc, "edited_parameter")
        cls.scenarios = _table(cls.doc, "speed_m_s")
        cls.crossings = _table(cls.doc, "accepted_vs_tie")
        cls.worked = _table(cls.doc, "role")
        cls.signatures = _table(cls.doc, "stdout_lf_sha256")
        cls.base = cls.pilot["baseline"]
        candidates = {item["id"]: item for item in cls.pilot["candidates"]}
        cls.m0 = Fraction(cls.base["mass-kg"]["value"])
        cls.a0 = Fraction(cls.base["drag-area-m2"]["value"])
        cls.m_acc = Fraction(candidates["lighter"]["overrides"]["mass-kg"]["value"])
        cls.a_acc = Fraction(candidates["lower_drag"]["overrides"]["drag-area-m2"]["value"])
        cls.rho = Fraction(cls.base["air-density-kg-m3"]["value"])
        cls.g = Fraction(cls.inputs["g_m_s2"])
        cls.by_scenario = {}
        for scenario in cls.pilot["scenarios"]:
            overrides = scenario["overrides"]
            cls.by_scenario[scenario["id"]] = {
                "speed": Fraction(overrides["initial-speed"]["value"]),
                "crr": Fraction(overrides["rolling-coefficient"]["value"]),
                "speed_text": overrides["initial-speed"]["value"],
                "crr_text": overrides["rolling-coefficient"]["value"],
            }
        tokens = set()
        for row in cls.crossings:
            tokens.add((row["parameter"], row["low_token"]))
            tokens.add((row["parameter"], row["high_token"]))
            tokens.add((row["parameter"], row["round_token"]))
        for row in cls.worked:
            tokens.add((row["parameter"], row["token"]))
        cls.cli = {key: cls._propose(key[0], key[1]) for key in sorted(tokens)}

    @classmethod
    def _propose(cls, parameter: str, token: str) -> subprocess.CompletedProcess[bytes]:
        flag = "--mass-kg" if parameter == "mass-kg" else "--drag-area-m2"
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal", "--input", str(PILOT), flag, token],
            cwd=ROOT,
            capture_output=True,
            check=False,
            timeout=30,
        )

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def _savings(self, mass: Fraction, drag: Fraction, crr: Fraction, speed: Fraction) -> tuple[Fraction, Fraction]:
        mass_saving = (self.m0 - mass) * self.g * crr * speed
        drag_saving = self.rho * (self.a0 - drag) * speed**3 / 2
        return mass_saving, drag_saving

    def _winner(self, mass: Fraction, drag: Fraction, crr: Fraction, speed: Fraction) -> str:
        mass_saving, drag_saving = self._savings(mass, drag, crr, speed)
        if mass_saving > drag_saving:
            return "lighter"
        if drag_saving > mass_saving:
            return "lower_drag"
        return "tie"

    def _tie(self, parameter: str, crr: Fraction, speed: Fraction) -> Fraction:
        if parameter == "mass-kg":
            delta = (self.rho * (self.a0 - self.a_acc) * speed**2) / (2 * self.g * crr)
            return self.m0 - delta
        delta = (2 * (self.m0 - self.m_acc) * self.g * crr) / (self.rho * speed**2)
        return self.a0 - delta

    def _accepted(self, parameter: str) -> Fraction:
        return self.m_acc if parameter == "mass-kg" else self.a_acc

    def _baseline(self, parameter: str) -> Fraction:
        return self.m0 if parameter == "mass-kg" else self.a0

    def _held(self, parameter: str, token: Fraction) -> tuple[Fraction, Fraction]:
        if parameter == "mass-kg":
            return token, self.a_acc
        return self.m_acc, token

    def _accepts(self, parameter: str, token: str) -> bool:
        if not _lossless(token):
            return False
        value = Decimal(token)
        if parameter == "mass-kg":
            return Decimal("1000") <= value <= Decimal("2000") and value < Decimal("1600") and value != Decimal("1550")
        return Decimal("0") <= value <= Decimal("1") and value < Decimal("0.65") and value != Decimal("0.62")

    def _minimal_bracket(self, exact: Fraction, parameter: str) -> tuple[str, str]:
        for places in range(40):
            scale = 10**places
            scaled = exact.numerator * scale
            if scaled % exact.denominator == 0:
                self.fail(f"{parameter} tie is the finite decimal {_decimal_token(scaled // exact.denominator, places)}")
            low = _decimal_token(scaled // exact.denominator, places)
            high = _decimal_token(scaled // exact.denominator + 1, places)
            if self._accepts(parameter, low) and self._accepts(parameter, high):
                return low, high
        self.fail("no accepted decimal bracket")

    def _naive(self, parameter: str, token: str, boundary: str) -> str:
        left = Fraction(token) < Fraction(boundary)
        if Fraction(token) == Fraction(boundary):
            return "tie"
        if parameter == "mass-kg":
            return "lighter" if left else "lower_drag"
        return "lower_drag" if left else "lighter"

    def test_source_does_not_import_screen_or_interval_math(self) -> None:
        source_bytes = Path(__file__).read_bytes()
        logical = _ordinary_text_lf(source_bytes)
        crlf_image = logical.replace(b"\n", b"\r\n")
        _reject_forbidden_imports(source_bytes)
        _reject_forbidden_imports(logical)
        _reject_forbidden_imports(crlf_image)
        self.assertIn(source_bytes, (logical, crlf_image))
        needle = b"import hashlib\n"
        self.assertEqual(logical.count(needle), 1)
        poison = logical.replace(needle, needle + b"import tools.qa.rd72_proposal\n", 1)
        with self.assertRaises(AssertionError):
            _reject_forbidden_imports(poison.replace(b"\n", b"\r\n"))

    def test_document_states_the_rational_rule_and_its_limits(self) -> None:
        self.assertIn("Equality uses the exact rational.", self.doc)
        self.assertIn("Issue 228 code was not used.", self.doc)
        self.assertIn("not a fixed byte string", self.doc)
        self.assertIn("not interchangeable", self.doc)
        self.assertIn("whole-line", self.doc)
        self.assertIn("not the raw-byte check", self.doc)
        self.assertIn("unvalidated", self.doc)
        self.assertIn("one absolute target", self.doc)
        self.assertNotIn("cross-model scientific review", self.doc)
        logical = self.doc.encode("utf-8")
        self.assertEqual(hashlib.sha256(logical).hexdigest(), _DOC_LF_SHA256)
        self.assertNotIn("\r", self.doc)
        self.assertIn(self.doc_bytes, (logical, logical.replace(b"\n", b"\r\n")))

    def test_held_inputs_match_pilot_literals(self) -> None:
        self.assertEqual(hashlib.sha256(self.pilot_bytes).hexdigest(), self.inputs["pilot_sha256"])
        self.assertEqual(self.inputs["study_identity"], "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933")
        self.assertEqual(self.inputs["g_m_s2"], "9.80665")
        self.assertEqual(Fraction(self.inputs["mass_baseline_kg"]), self.m0)
        self.assertEqual(Fraction(self.inputs["mass_accepted_kg"]), self.m_acc)
        self.assertEqual(Fraction(self.inputs["drag_baseline_m2"]), self.a0)
        self.assertEqual(Fraction(self.inputs["drag_accepted_m2"]), self.a_acc)
        self.assertEqual(Fraction(self.inputs["rho_kg_m3"]), self.rho)
        self.assertEqual(self.base["mass-kg"]["value"], "1600")
        self.assertEqual(self.base["drag-area-m2"]["value"], "0.65")
        self.assertEqual(self.pilot["model"], "legacy")
        for name in ("road-grade", "wind", "throttle", "brake"):
            self.assertEqual(self.base[name]["value"], "0")
        held = {"road-grade", "wind", "throttle", "brake", "mass-kg", "drag-area-m2", "air-density-kg-m3"}
        for scenario in self.pilot["scenarios"]:
            self.assertTrue(held.isdisjoint(scenario["overrides"]))
        self.assertEqual(
            [row["scenario_id"] for row in self.scenarios],
            sorted(self.by_scenario),
        )
        for row in self.scenarios:
            scenario = self.by_scenario[row["scenario_id"]]
            self.assertEqual(row["speed_m_s"], scenario["speed_text"])
            self.assertEqual(row["crr"], scenario["crr_text"])
            self.assertGreater(scenario["speed"], 0)
            self.assertGreater(scenario["crr"], 0)
            mass, drag = self.m_acc, self.a_acc
            self.assertEqual(row["accepted_prefers"], self._winner(mass, drag, scenario["crr"], scenario["speed"]))

    def test_direction_rule_matches_exact_savings(self) -> None:
        rule = {(row["edited_parameter"], row["compared_with_tie"]): row["preferred"] for row in self.rules}
        self.assertEqual(set(rule), {
            ("mass-kg", "below"),
            ("mass-kg", "above"),
            ("drag-area-m2", "below"),
            ("drag-area-m2", "above"),
        })
        for row in self.crossings:
            scenario = self.by_scenario[row["scenario_id"]]
            exact = self._tie(row["parameter"], scenario["crr"], scenario["speed"])
            mass_saving, drag_saving = self._savings(
                *self._held(row["parameter"], exact), scenario["crr"], scenario["speed"]
            )
            self.assertEqual(mass_saving, drag_saving)
            self.assertNotEqual(mass_saving, 0)
            for token, side in ((row["low_token"], "below"), (row["high_token"], "above")):
                mass, drag = self._held(row["parameter"], Fraction(token))
                self.assertEqual(self._winner(mass, drag, scenario["crr"], scenario["speed"]), rule[(row["parameter"], side)])
                self.assertEqual(row[f"{'low' if side == 'below' else 'high'}_prefers"], rule[(row["parameter"], side)])

    def test_crossing_table_brackets_and_rounding(self) -> None:
        self.assertEqual(
            [row["scenario_id"] for row in self.crossings if row["parameter"] == "mass-kg"],
            sorted(self.by_scenario),
        )
        seen = []
        for row in self.crossings:
            scenario = self.by_scenario[row["scenario_id"]]
            exact = self._tie(row["parameter"], scenario["crr"], scenario["speed"])
            self.assertEqual(self.exact[(row["scenario_id"], row["parameter"])], exact)
            self.assertFalse(_finite_decimal(exact))
            self.assertEqual(row["lossless_exact"], "no")
            self.assertEqual(row["domain"], "inside")
            self.assertLess(Fraction(1000 if row["parameter"] == "mass-kg" else 0), exact)
            self.assertLess(exact, self._baseline(row["parameter"]))
            self.assertNotEqual(exact, self._accepted(row["parameter"]))
            low, high = self._minimal_bracket(exact, row["parameter"])
            self.assertEqual((row["low_token"], row["high_token"]), (low, high))
            self.assertLess(Fraction(low), exact)
            self.assertLess(exact, Fraction(high))
            accepted = self._accepted(row["parameter"])
            self.assertEqual(row["accepted_vs_tie"], "below" if accepted < exact else "above")
            places = _places(low)
            self.assertEqual(_places(high), places)
            self.assertEqual(row["round_boundary"], _round_half_up(exact, places))
            boundary = Fraction(row["round_boundary"])
            sample = Fraction(row["round_token"])
            self.assertTrue((exact < sample < boundary) or (boundary < sample < exact))
            self.assertTrue(self._accepts(row["parameter"], row["round_token"]))
            self.assertEqual(row["round_would_prefer"], self._naive(row["parameter"], row["round_token"], row["round_boundary"]))
            mass, drag = self._held(row["parameter"], sample)
            self.assertNotEqual(
                self._winner(mass, drag, scenario["crr"], scenario["speed"]),
                row["round_would_prefer"],
            )
            seen.append((row["scenario_id"], row["parameter"]))
        self.assertEqual(len(seen), 8)
        self.assertEqual(len(set(seen)), 8)

    def test_worked_targets_and_preference_changes(self) -> None:
        expected_roles = {
            "1540": "stronger_than_accepted",
            "0.61": "stronger_than_accepted",
            "1599": "weaker_than_previous",
            "0.6499999999999999": "near_baseline",
        }
        grouped: dict[str, list[dict[str, str]]] = {}
        for row in self.worked:
            grouped.setdefault(row["token"], []).append(row)
        self.assertEqual(set(grouped), set(expected_roles))
        for token, role in expected_roles.items():
            rows = grouped[token]
            self.assertEqual([row["scenario_id"] for row in rows], sorted(self.by_scenario))
            self.assertEqual({row["role"] for row in rows}, {role})
            parameter = rows[0]["parameter"]
            value = Fraction(token)
            accepted = self._accepted(parameter)
            baseline = self._baseline(parameter)
            if role == "stronger_than_accepted":
                self.assertLess(value, accepted)
            elif role == "weaker_than_previous":
                self.assertLess(accepted, value)
                self.assertLess(value, baseline)
            else:
                self.assertLess(accepted, value)
                self.assertLess(baseline - value, Fraction(1, 10**15))
            for row in rows:
                self.assertEqual(row["parameter"], parameter)
                self.assertEqual(row["exit"], "0")
                scenario = self.by_scenario[row["scenario_id"]]
                mass, drag = self._held(parameter, value)
                prefers = self._winner(mass, drag, scenario["crr"], scenario["speed"])
                accepted_prefers = self._winner(self.m_acc, self.a_acc, scenario["crr"], scenario["speed"])
                self.assertEqual(row["prefers"], prefers)
                self.assertEqual(row["accepted_prefers"], accepted_prefers)
                self.assertEqual(row["changed"], "yes" if prefers != accepted_prefers else "no")
                self.assertEqual(Fraction(row["exact_reduction"]), baseline - value)
                self.assertNotEqual(prefers, "tie")

    def test_original_propose_accepts_documented_tokens(self) -> None:
        signatures = {(row["parameter"], row["token"]): row for row in self.signatures}
        self.assertEqual(set(signatures), set(_KEPT_LF))
        self.assertEqual({int(row["newlines"]) for row in self.signatures}, {440})
        kind = _host_kind()
        seen_digests = []
        for (parameter, token), proc in self.cli.items():
            self.assertNotIn("\n", token)
            self.assertNotIn("\r", token)
            self.assertEqual(proc.returncode, 0, msg=f"{parameter} {token} exit {proc.returncode}")
            self.assertEqual(proc.stderr, b"")
            self.assertIsInstance(proc.stdout, bytes)
            digest = hashlib.sha256(proc.stdout).hexdigest()
            seen_digests.append(digest)
            self.assertTrue(_pure(proc.stdout, kind), msg=f"{parameter} {token}")
            self.assertEqual(_newline_count(proc.stdout, kind), 440, msg=token)
            self.assertNotEqual(hashlib.sha256(_translate(proc.stdout, kind)).hexdigest(), digest)
            payload = json.loads(proc.stdout.decode("ascii"))
            self.assertEqual(payload["schema"], "rd72-design-proposal-1")
            self.assertEqual(payload["scientific_validation"], "unvalidated")
            self.assertEqual(payload["results"], "unknown")
            self.assertEqual(payload["invocations_started"], 0)
            self.assertEqual(payload["affected_case_count"], 4)
            self.assertEqual(payload["original"]["study_identity"], self.inputs["study_identity"])
            self.assertEqual(payload["parameter"]["name"], parameter)
            recorded_target = json.dumps(payload["parameter"]["absolute_target"], allow_nan=False)
            self.assertEqual(Decimal(recorded_target), Decimal(token))
            if (parameter, token) not in signatures:
                continue
            row = signatures[(parameter, token)]
            other = _translate(proc.stdout, kind)
            other_kind = "crlf" if kind == "lf" else "lf"
            self.assertEqual(row["exit"], "0")
            self.assertEqual(row["stdout_lf_sha256"], _KEPT_LF[(parameter, token)])
            self.assertEqual(int(row["crlf_bytes"]), int(row["lf_bytes"]) + int(row["newlines"]))
            if token == "0.61":
                self.assertEqual(row["crlf_basis"], "windows-measured")
                self.assertEqual(row["stdout_crlf_sha256"], _WINDOWS_CRLF_061)
                self.assertEqual(row["crlf_bytes"], "13549")
            else:
                self.assertEqual(row["crlf_basis"], "derived-from-lf")
            self.assertEqual(digest, row[_column(kind)])
            self.assertNotEqual(digest, row[_other_column(kind)])
            self.assertEqual(hashlib.sha256(other).hexdigest(), row[_other_column(kind)])
            self.assertTrue(_pure(other, other_kind))
            self.assertEqual(_translate(other, other_kind), proc.stdout)
            self.assertTrue(_accepts_platform_image(proc.stdout, row))
            self.assertFalse(_accepts_platform_image(other, row))
            self.assertEqual(row["recorded_absolute_target"], recorded_target)
            recorded_reduction = json.dumps(payload["parameter"]["absolute_reduction"], allow_nan=False)
            self.assertEqual(row["recorded_absolute_reduction"], recorded_reduction)
            exact = self._baseline(parameter) - Fraction(token)
            self.assertEqual(Fraction(row["exact_reduction"]), exact)
            with localcontext() as ctx:
                ctx.prec = 80
                exact_dec = Decimal(exact.numerator) / Decimal(exact.denominator)
            equal = Decimal(recorded_reduction) == exact_dec
            self.assertEqual(row["reduction_equal"], "yes" if equal else "no")
            self.assertEqual(row["affected_case_count"], "4")
            self.assertEqual(row["proposal_study_identity"], payload["study_identity"])
            self.assertIs(payload["further_runs_authorized"], False)
            self.assertIs(payload["pilot_write_approved"], False)
        self.assertEqual(len(seen_digests), len(set(seen_digests)))

    def test_newline_variants_and_critical_inputs_fail(self) -> None:
        signatures = {(row["parameter"], row["token"]): row for row in self.signatures}
        kind = _host_kind()
        impure = {"mixed", "bare-cr", "missing-ending"}
        for (parameter, token), proc in self.cli.items():
            raw = proc.stdout
            for suffix in ("\n", "\r\n", "\r"):
                rejected = self._propose(parameter, token + suffix)
                self.assertEqual(rejected.returncode, 2, msg=repr(token + suffix))
                self.assertEqual(rejected.stdout, b"")
                self.assertNotEqual(rejected.stderr, b"")
            for name, variant in _variants(raw, kind):
                self.assertNotEqual(variant, raw, msg=f"{token} {name}")
                if name in impure:
                    self.assertFalse(_pure(variant, kind), msg=f"{token} {name}")
                if name == "changed-space":
                    self.assertEqual(json.loads(variant.decode("ascii")), json.loads(raw.decode("ascii")))
                    self.assertNotEqual(hashlib.sha256(variant).hexdigest(), hashlib.sha256(raw).hexdigest())
                row = signatures.get((parameter, token))
                if row is None:
                    continue
                digest = hashlib.sha256(variant).hexdigest()
                self.assertNotEqual(digest, row["stdout_lf_sha256"], msg=name)
                self.assertNotEqual(digest, row["stdout_crlf_sha256"], msg=name)
                self.assertFalse(_accepts_platform_image(variant, row), msg=f"{token} {name}")
            row = signatures.get((parameter, token))
            if row is None:
                continue
            translated = _translate(raw, kind)
            self.assertIn(
                hashlib.sha256(translated).hexdigest(),
                {row["stdout_lf_sha256"], row["stdout_crlf_sha256"]},
            )
            self.assertNotEqual(hashlib.sha256(translated).hexdigest(), hashlib.sha256(raw).hexdigest())
            self.assertFalse(_accepts_platform_image(translated, row))

    def test_threshold_markdown_checkout_and_damage(self) -> None:
        logical = _ordinary_text_lf(self.doc_bytes)
        self.assertEqual(logical, self.doc.encode("utf-8"))
        crlf_image = logical.replace(b"\n", b"\r\n")
        self.assertEqual(_census(crlf_image), (logical.count(b"\n"), 0, 0))
        self.assertNotEqual(crlf_image, logical)
        for image in (logical, crlf_image):
            text = _threshold_text(image)
            self.assertEqual(text, self.doc)
            self.assertNotIn("\r", text)
            self.assertEqual(_table(text, "edited_parameter"), self.rules)
            self.assertEqual(_table(text, "stdout_lf_sha256"), self.signatures)
            self.assertEqual(_fence(text, "inputs"), _fence(self.doc, "inputs"))
            self.assertEqual(_fence(text, "exact"), _fence(self.doc, "exact"))
        for row in self.signatures:
            self.assertNotEqual(row["stdout_lf_sha256"], row["stdout_crlf_sha256"])
        with self.assertRaisesRegex(AssertionError, "contains CR"):
            _doc_lines(crlf_image.decode("utf-8"))

        def rejected(image: bytes, pattern: str) -> None:
            with self.assertRaisesRegex(AssertionError, pattern):
                _threshold_text(image)

        rejected(logical.replace(b"\n", b"\r\n", 1), "mixes")
        rejected(logical.replace(b"\n", b"\r"), "bare CR")
        rejected(crlf_image[:-1], "bare CR")
        rejected(b"\xef\xbb\xbf" + logical, "BOM")
        rejected(b"\xef\xbb\xbf" + crlf_image, "BOM")
        rejected(logical[:-1], "final newline")
        bad = bytearray(logical)
        at = logical.find(b"Equality")
        self.assertGreaterEqual(at, 0)
        bad[at] = 0xFF
        rejected(bytes(bad), "UTF-8")

        marker = b"g_m_s2=9.80665\n"
        self.assertEqual(logical.count(marker), 1)
        dropped = logical.replace(marker, b"", 1)
        self.assertEqual(_ordinary_text_lf(dropped), dropped)
        rejected(dropped, "locked")
        rejected(dropped.replace(b"\n", b"\r\n"), "locked")
        nl = logical.find(b"\n")
        extra = logical[: nl + 1] + b"not a threshold row\n" + logical[nl + 1 :]
        self.assertEqual(_ordinary_text_lf(extra), extra)
        rejected(extra, "locked")
        rejected(extra.replace(b"\n", b"\r\n"), "locked")
        changed = bytearray(logical)
        changed[at] = ord("e")
        changed_bytes = bytes(changed)
        self.assertEqual(_ordinary_text_lf(changed_bytes), changed_bytes)
        rejected(changed_bytes, "locked")
        rejected(changed_bytes.replace(b"\n", b"\r\n"), "locked")

    def test_crlf_checkout_of_source_and_markdown_runs_suite(self) -> None:
        if os.environ.get(_CHECKOUT_CHILD) == "1":
            source = Path(__file__).read_bytes()
            self.assertTrue(_pure(source, "crlf"))
            self.assertTrue(_pure(self.doc_bytes, "crlf"))
            self.assertEqual(_ordinary_text_lf(source).replace(b"\n", b"\r\n"), source)
            self.assertEqual(_threshold_text(self.doc_bytes), self.doc)
            return
        source_bytes = Path(__file__).read_bytes()
        source_lf = _ordinary_text_lf(source_bytes)
        doc_lf = self.doc.encode("utf-8")
        self.assertEqual(hashlib.sha256(doc_lf).hexdigest(), _DOC_LF_SHA256)
        with tempfile.TemporaryDirectory(prefix="rd72-g97-checkout-") as folder:
            dest = Path(folder) / "checkout"
            shutil.copytree(ROOT / "tools", dest / "tools", copy_function=os.link, symlinks=True)
            test_path = dest / "tests" / "design_study" / Path(__file__).name
            test_path.parent.mkdir(parents=True)
            test_path.write_bytes(source_lf.replace(b"\n", b"\r\n"))
            doc_path = dest / "tools" / "qa" / "rd72" / "PROPOSAL_THRESHOLDS.md"
            doc_path.unlink()
            doc_path.write_bytes(doc_lf.replace(b"\n", b"\r\n"))
            pilot_path = dest / "tools" / "qa" / "rd72" / "pilot.json"
            self.assertEqual(pilot_path.read_bytes(), self.pilot_bytes)
            self.assertTrue(_pure(test_path.read_bytes(), "crlf"))
            self.assertTrue(_pure(doc_path.read_bytes(), "crlf"))
            self.assertNotIn(b"\r", pilot_path.read_bytes())
            env = os.environ.copy()
            env[_CHECKOUT_CHILD] = "1"
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PYTHONPATH"] = str(dest)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "unittest",
                    "tests.design_study.test_rd72_proposal_thresholds",
                    "-v",
                ],
                cwd=dest,
                env=env,
                capture_output=True,
                check=False,
                timeout=180,
            )
        self.assertEqual(DOC.read_bytes(), self.doc_bytes)
        self.assertEqual(Path(__file__).read_bytes(), source_bytes)
        err = proc.stderr.decode("utf-8", "replace")
        expected = unittest.defaultTestLoader.loadTestsFromTestCase(ProposalThresholdTests).countTestCases()
        self.assertEqual(proc.returncode, 0, msg=err)
        self.assertEqual(proc.stdout, b"")
        self.assertIn(f"Ran {expected} tests", err)
        self.assertTrue(err.rstrip().endswith("OK"), msg=err)
        import_lines = []
        for line in err.split("\n"):
            line = line.rstrip("\r")
            if "test_source_does_not_import_screen_or_interval_math (" in line:
                import_lines.append(line)
        self.assertEqual(len(import_lines), 1, msg=err)
        self.assertTrue(import_lines[0].endswith(" ... ok"), msg=import_lines[0])
        self.assertNotIn("threshold document contains CR", err)

if __name__ == "__main__":
    unittest.main()
