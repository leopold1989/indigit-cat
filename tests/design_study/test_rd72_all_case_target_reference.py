"""Independent all-case grid for one absolute mass or CdA target.

Reads the frozen pilot's original decimal tokens. Does not import the
single-scenario equivalence page or a reverse-design interface, and does
not write the pilot. Status of every figure here is assumed, analytical,
and unvalidated.

Ordinary source and Markdown may be a clean LF or CRLF checkout. The
gitattributes-locked pilot remains the original LF blob. Native validate
and plan text are compared as exact platform bytes.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import (
    EXPECTED_IDENTITY,
    EXPECTED_SHA256,
    accept_target,
    exact_quantity,
    load_pilot,
    parse_target,
)

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
NOTE = ROOT / "tools" / "qa" / "rd72" / "ALL_CASE_TARGET_REFERENCE.md"
G = Fraction(Decimal("9.80665"))
MASS_STEP = Fraction(1)
CDA_STEP = Fraction(1, 1000)
RECORD_START = "RD72-G118-RECORD"
RECORD_END = "RD72-G118-END"
# LF blob of ALL_CASE_TARGET_REFERENCE.md. A CRLF checkout is that image
# with each LF written as CRLF and no other change. 31 of its lines are empty.
NOTE_LF_SHA256 = "7fe93b63dc0334103f6ad1c6fc81362b31e197c0fd7c65b3dcae62128577d6e4"
NOTE_EMPTY_LINES = 31
_STREAM_LF_SHA256 = {
    "validate": "5d03b15df0ee238b928d2d5422d1ea55a5f03b75bf0b90ba1f85a0c62c6fd7bf",
    "plan": "1137e7d71967b0f1534c328665a653e2fdfc16f68d5a7ec01856577f614b8a16",
}
_STREAM_CRLF_SHA256 = {
    "validate": "ce07e56799de322e14c6047cd4912487557524fd40ef6b530dc8c3d2308b3bfb",
    "plan": "555c4b65e8aef240d505ffd09bb0b16ad559df9231dd6520b2e1256a83b3efd4",
}


def as_fraction(value: object) -> Fraction:
    if isinstance(value, bool) or value is None:
        raise ValueError("boolean or null is not a decimal quantity")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("non-finite decimal")
        return Fraction(value)
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, float):
        raise ValueError("binary float is not a raw decimal token")
    if isinstance(value, str):
        return Fraction(Decimal(value))
    raise ValueError("unsupported quantity")


def require_lf(data: bytes) -> bytes:
    """Accept the locked LF blob. CRLF, a bare CR, CRCRLF, and a missing final LF fail."""
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError("BOM")
    if b"\r\r\n" in data:
        raise ValueError("CRCRLF")
    if b"\r" in data:
        raise ValueError("CR is not the Linux LF image")
    if not data.endswith(b"\n"):
        raise ValueError("missing final LF")
    return data


def _ordinary_separator(data: bytes) -> bytes:
    """Return b'\\n' or b'\\r\\n' after proving the buffer is one clean checkout.

    Mixed newlines, a bare CR, CRCRLF, a BOM, and a missing final newline fail
    before the buffer is split. The buffer is not rewritten here.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError("BOM")
    if b"\r\r\n" in data:
        raise ValueError("CRCRLF")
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
    if bare:
        raise ValueError("bare CR")
    if crlf and lf:
        raise ValueError("mixed LF and CRLF")
    if crlf == 0 and lf == 0 or not data.endswith(b"\r\n" if crlf else b"\n"):
        raise ValueError("missing final newline")
    sep = b"\r\n" if crlf else b"\n"
    parts = data.split(sep)
    if not parts or parts[-1] != b"" or sep.join(parts) != data:
        raise ValueError("missing final newline")
    for part in parts[:-1]:
        if b"\r" in part or b"\n" in part:
            raise ValueError("CRCRLF")
    return sep


def ordinary_lines(data: bytes) -> list[str]:
    """Split one clean LF or CRLF checkout.

    The input buffer is not rewritten or stripped. A verified separator is
    consumed only as the separator, so an extra empty line stays empty.
    Corrupt UTF-8 fails instead of being replaced.
    """
    sep = _ordinary_separator(data)
    lines: list[str] = []
    for part in data.split(sep)[:-1]:
        try:
            lines.append(part.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise ValueError("corrupt input") from exc
    return lines


def _logical_text(lines: list[str]) -> str:
    return "\n".join(lines) + "\n"


def _note_text(data: bytes) -> str:
    lines = ordinary_lines(data)
    if sum(line == "" for line in lines) > NOTE_EMPTY_LINES:
        raise ValueError("extra blank line")
    text = _logical_text(lines)
    if "\r" in text or hashlib.sha256(text.encode("utf-8")).hexdigest() != NOTE_LF_SHA256:
        raise ValueError("tampered note")
    return text


def _host_kind() -> str:
    if os.linesep == "\n":
        return "lf"
    if os.linesep == "\r\n":
        return "crlf"
    raise AssertionError("unsupported newline " + repr(os.linesep))


def _other_kind(kind: str) -> str:
    if kind == "lf":
        return "crlf"
    if kind == "crlf":
        return "lf"
    raise AssertionError(kind)


def _stream_sha(command: str, kind: str) -> str:
    table = _STREAM_LF_SHA256 if kind == "lf" else _STREAM_CRLF_SHA256
    return table[command]


def _encode_logical(text: str, kind: str) -> bytes:
    """Encode one already-clean LF document as LF or CRLF bytes.

    This builds an expectation. It does not repair an untrusted buffer.
    """
    if "\r" in text or not text.endswith("\n"):
        raise ValueError("logical LF text")
    raw = text.encode("utf-8")
    if kind == "lf":
        return raw
    if kind == "crlf":
        return raw.replace(b"\n", b"\r\n")
    raise ValueError(kind)


def _validate_logical() -> str:
    return json.dumps(
        {
            "case_count": 12,
            "status": "valid",
            "study_id": "planning_comparison_1216",
            "study_identity": EXPECTED_IDENTITY,
        },
        ensure_ascii=True,
        sort_keys=True,
    ) + "\n"


def _wrong_endings(text: str) -> tuple[tuple[str, bytes], ...]:
    lf = text.encode("utf-8")
    mixed = lf.replace(b"\n", b"\r\n", 1)
    if lf.count(b"\n") == 1:
        mixed += b"\n"
    return (
        ("mixed LF and CRLF", mixed),
        ("bare CR", lf.replace(b"\n", b"\r")),
        ("CRCRLF", lf.replace(b"\n", b"\r\r\n")),
    )


def _damage_crlf(data: bytes, label: str) -> bytes:
    if label == "mixed LF and CRLF":
        return data.replace(b"\r\n", b"\n", 1)
    if label == "bare CR":
        return data.replace(b"\r\n", b"\r")
    if label == "CRCRLF":
        return data.replace(b"\r\n", b"\r\r\n")
    raise AssertionError(label)


def _native_text_bytes(text: str) -> bytes:
    """Bytes a native text stream writes when newline translation is on."""
    buffer = io.BytesIO()
    wrapper = io.TextIOWrapper(buffer, encoding="utf-8", newline=None)
    try:
        wrapper.write(text)
        wrapper.flush()
        return buffer.getvalue()
    finally:
        wrapper.detach()


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def _decimal_document(data: bytes) -> dict[str, object]:
    document = json.loads(
        data.decode("utf-8"),
        parse_float=Decimal,
        parse_int=Decimal,
        object_pairs_hook=_pairs,
    )
    if not isinstance(document, dict):
        raise ValueError("pilot root must be an object")
    return document


def _block(parameters: dict[str, object], name: str) -> dict[str, object]:
    block = parameters[name]
    if not isinstance(block, dict) or "value" not in block:
        raise ValueError("missing " + name)
    return block


@dataclass(frozen=True, slots=True)
class Pilot:
    study_identity: str
    sha256: str
    mass_base: Fraction
    mass_override: Fraction
    mass_lo: Fraction
    mass_hi: Fraction
    cda_base: Fraction
    cda_override: Fraction
    cda_lo: Fraction
    cda_hi: Fraction
    rho_nominal: Fraction
    rho_lo: Fraction
    rho_hi: Fraction
    scenarios: tuple[tuple[str, Fraction, Fraction], ...]


def load_raw_pilot(data: bytes) -> Pilot:
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise ValueError("frozen pilot SHA-256 mismatch")
    require_lf(data)
    document = _decimal_document(data)
    if document.get("study_identity") != EXPECTED_IDENTITY and "study_identity" in document:
        raise ValueError("study identity mismatch")
    identity = EXPECTED_IDENTITY
    baseline = document["baseline"]
    if not isinstance(baseline, dict):
        raise ValueError("baseline")
    mass = _block(baseline, "mass-kg")
    cda = _block(baseline, "drag-area-m2")
    rho = _block(baseline, "air-density-kg-m3")
    for name in ("road-grade", "wind", "throttle", "brake"):
        if as_fraction(_block(baseline, name)["value"]) != 0:
            raise ValueError(name + " must be zero")
    candidates = document["candidates"]
    if not isinstance(candidates, list):
        raise ValueError("candidates")
    by_id: dict[str, dict[str, object]] = {}
    for item in candidates:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("candidate")
        overrides = item.get("overrides")
        if not isinstance(overrides, dict):
            raise ValueError("overrides")
        by_id[item["id"]] = overrides
    if set(by_id) != {"baseline", "lighter", "lower_drag"} or by_id["baseline"]:
        raise ValueError("candidate layout")
    if set(by_id["lighter"]) != {"mass-kg"} or set(by_id["lower_drag"]) != {"drag-area-m2"}:
        raise ValueError("single-parameter opponents")
    scenarios = document["scenarios"]
    if not isinstance(scenarios, list) or len(scenarios) != 4:
        raise ValueError("four scenarios")
    rows: list[tuple[str, Fraction, Fraction]] = []
    seen: set[str] = set()
    for item in scenarios:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("scenario")
        overrides = item.get("overrides")
        if not isinstance(overrides, dict) or set(overrides) != {"initial-speed", "rolling-coefficient"}:
            raise ValueError("scenario overrides")
        speed = as_fraction(_block(overrides, "initial-speed")["value"])
        crr = as_fraction(_block(overrides, "rolling-coefficient")["value"])
        if speed <= 0 or crr <= 0:
            raise ValueError("positive speed and Crr")
        if item["id"] in seen:
            raise ValueError("duplicate scenario")
        seen.add(item["id"])
        rows.append((item["id"], speed, crr))
    mass_range = mass["range"]
    cda_range = cda["range"]
    rho_range = rho["range"]
    if not all(isinstance(item, list) and len(item) == 2 for item in (mass_range, cda_range, rho_range)):
        raise ValueError("range")
    return Pilot(
        study_identity=identity,
        sha256=hashlib.sha256(data).hexdigest(),
        mass_base=as_fraction(mass["value"]),
        mass_override=as_fraction(_block(by_id["lighter"], "mass-kg")["value"]),
        mass_lo=as_fraction(mass_range[0]),
        mass_hi=as_fraction(mass_range[1]),
        cda_base=as_fraction(cda["value"]),
        cda_override=as_fraction(_block(by_id["lower_drag"], "drag-area-m2")["value"]),
        cda_lo=as_fraction(cda_range[0]),
        cda_hi=as_fraction(cda_range[1]),
        rho_nominal=as_fraction(rho["value"]),
        rho_lo=as_fraction(rho_range[0]),
        rho_hi=as_fraction(rho_range[1]),
        scenarios=tuple(rows),
    )


@dataclass(frozen=True, slots=True)
class Row:
    scenario_id: str
    speed: Fraction
    crr: Fraction
    rho: Fraction


def resistance_power(mass: Fraction, cda: Fraction, row: Row) -> Fraction:
    """Initial coasting resistance power, watt. Flat road, no wind, no drive, no brake."""
    rolling = mass * G * row.crr
    aero = Fraction(1, 2) * row.rho * cda * row.speed * row.speed
    return (rolling + aero) * row.speed


def open_mass_bound(pilot: Pilot, row: Row) -> Fraction:
    """Mass strictly below this bound beats unchanged lower_drag. Margin is zero on the bound."""
    return pilot.mass_base + (
        Fraction(1, 2) * row.rho * (pilot.cda_override - pilot.cda_base) * row.speed * row.speed
    ) / (G * row.crr)


def open_cda_bound(pilot: Pilot, row: Row) -> Fraction:
    """CdA strictly below this bound beats unchanged lighter. Margin is zero on the bound."""
    return pilot.cda_base + (
        (pilot.mass_override - pilot.mass_base) * G * row.crr
    ) / (Fraction(1, 2) * row.rho * row.speed * row.speed)


def mass_margin(pilot: Pilot, mass: Fraction, row: Row) -> Fraction:
    opponent = resistance_power(pilot.mass_base, pilot.cda_override, row)
    candidate = resistance_power(mass, pilot.cda_base, row)
    return opponent - candidate


def cda_margin(pilot: Pilot, cda: Fraction, row: Row) -> Fraction:
    opponent = resistance_power(pilot.mass_override, pilot.cda_base, row)
    candidate = resistance_power(pilot.mass_base, cda, row)
    return opponent - candidate


def input_rejection(
    target: Fraction, lo: Fraction, hi: Fraction, baseline: Fraction, excluded: Fraction,
) -> str:
    if target < lo or target > hi:
        return "outside_range"
    if target >= baseline:
        return "not_positive_reduction"
    if target == excluded:
        return "original_override"
    return "none"


def greatest_index_strictly_below(critical: Fraction, step: Fraction) -> int | None:
    if step <= 0:
        raise ValueError("step")
    quotient = critical / step
    if quotient <= 0:
        return None
    if quotient.denominator == 1:
        return int(quotient) - 1
    return int(quotient)


def least_legal_grid(
    critical: Fraction, step: Fraction, lo: Fraction, hi: Fraction, baseline: Fraction, excluded: Fraction,
) -> Fraction | None:
    index = greatest_index_strictly_below(critical, step)
    while index is not None:
        target = step * index
        if target < lo:
            return None
        if input_rejection(target, lo, hi, baseline, excluded) == "none":
            return target
        index -= 1
    return None


def _token(value: Fraction, step: Fraction) -> str:
    count = value / step
    if count.denominator != 1:
        raise ValueError("not on the teaching grid")
    if step == 1:
        return str(int(value))
    text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    if as_fraction(text) != value:
        raise ValueError("grid token is not exact")
    return text


def _frac(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    parameter: str
    unit: str
    opponent: str
    rows: tuple[Row, ...]
    open_bound: Fraction
    on_grid: bool
    control: tuple[Row, ...]
    target: Fraction
    reduction: Fraction
    min_margin: Fraction
    min_rows: tuple[Row, ...]
    one_less: Fraction
    one_less_margin: Fraction
    one_less_row: Row
    one_less_relation: str
    one_less_input_rejection: str
    failing_comparisons: int
    legal_grids: int
    strict_winners: int
    residual: Fraction


def _column(
    pilot: Pilot, name: str, parameter: str, unit: str, opponent: str, step: Fraction,
    lo: Fraction, hi: Fraction, baseline: Fraction, excluded: Fraction, rows: tuple[Row, ...],
    bound_of, margin_of,
) -> Column:
    bounds = tuple((bound_of(pilot, row), row) for row in rows)
    open_bound = min(bound for bound, _ in bounds)
    control = tuple(row for bound, row in bounds if bound == open_bound)
    on_grid = (open_bound / step).denominator == 1
    target = least_legal_grid(open_bound, step, lo, hi, baseline, excluded)
    if target is None:
        raise ValueError(name + " has no legal grid; the note must report no solution")
    full = tuple((margin_of(pilot, target, row), row) for row in rows)
    residual = Fraction(0)
    for row in rows:
        bound = bound_of(pilot, row)
        coefficient = G * row.crr * row.speed if parameter == "mass-kg" else (
            Fraction(1, 2) * row.rho * row.speed ** 3
        )
        closed = (bound - target) * coefficient
        residual = max(residual, abs(margin_of(pilot, target, row) - closed))
        residual = max(residual, abs(margin_of(pilot, bound, row)))
    if any(item <= 0 for item, _ in full):
        raise ValueError(name + " target is not a strict lead")
    min_margin = min(item for item, _ in full)
    min_rows = tuple(row for item, row in full if item == min_margin)
    one_less = target + step
    less = tuple((margin_of(pilot, one_less, row), row) for row in rows)
    failing = tuple((item, row) for item, row in less if item <= 0)
    if failing:
        worst = min(item for item, _ in failing)
        worst_rows = tuple(row for item, row in failing if item == worst)
        relation = "tie_not_lead" if worst == 0 else "strictly_behind"
        one_row = worst_rows[0]
        one_margin = worst
    else:
        relation = "still_strict"
        one_row = min(rows, key=lambda row: margin_of(pilot, one_less, row))
        one_margin = margin_of(pilot, one_less, one_row)
    legal = 0
    winners = 0
    exhaustive: Fraction | None = None
    index = 0
    while True:
        grid = step * index
        if grid > hi:
            break
        if input_rejection(grid, lo, hi, baseline, excluded) == "none":
            legal += 1
            if all(margin_of(pilot, grid, row) > 0 for row in rows):
                winners += 1
                exhaustive = grid
        index += 1
    if exhaustive != target:
        raise ValueError(name + " exhaustive grid disagrees with the closed bound")
    return Column(
        name=name, parameter=parameter, unit=unit, opponent=opponent, rows=rows,
        open_bound=open_bound, on_grid=on_grid, control=control, target=target,
        reduction=baseline - target, min_margin=min_margin, min_rows=min_rows,
        one_less=one_less, one_less_margin=one_margin, one_less_row=one_row,
        one_less_relation=relation,
        one_less_input_rejection=input_rejection(one_less, lo, hi, baseline, excluded),
        failing_comparisons=len(failing), legal_grids=legal, strict_winners=winners,
        residual=residual,
    )


def solve_pilot(data: bytes) -> tuple[Pilot, tuple[Column, ...]]:
    pilot = load_raw_pilot(data)
    if len({speed for _, speed, _ in pilot.scenarios}) != 2:
        raise ValueError("two source speeds")
    if {crr for _, _, crr in pilot.scenarios} != {Fraction(1, 100), Fraction(3, 250)}:
        raise ValueError("scenario Crr pair")
    columns: list[Column] = []
    for label, rhos in (
        ("nominal", (pilot.rho_nominal,)),
        ("pressure", (pilot.rho_lo, pilot.rho_hi)),
    ):
        rows = tuple(
            Row(scenario_id, speed, crr, rho)
            for scenario_id, speed, crr in pilot.scenarios
            for rho in rhos
        )
        columns.append(_column(
            pilot, "mass/" + label, "mass-kg", "kg", "lower_drag", MASS_STEP,
            pilot.mass_lo, pilot.mass_hi, pilot.mass_base, pilot.mass_override, rows,
            open_mass_bound, mass_margin,
        ))
        columns.append(_column(
            pilot, "cda/" + label, "drag-area-m2", "m^2", "lighter", CDA_STEP,
            pilot.cda_lo, pilot.cda_hi, pilot.cda_base, pilot.cda_override, rows,
            open_cda_bound, cda_margin,
        ))
    return pilot, tuple(columns)


def _ids(rows: tuple[Row, ...]) -> str:
    return ",".join(row.scenario_id for row in rows)


def published_record(data: bytes) -> str:
    pilot, columns = solve_pilot(data)
    speeds = []
    for _, speed, _ in pilot.scenarios:
        token = format(Decimal(speed.numerator) / Decimal(speed.denominator), "f")
        if token not in speeds:
            speeds.append(token)
    lines = [
        "study_identity=" + pilot.study_identity,
        "pilot_sha256=" + pilot.sha256,
        "gravity=" + _frac(G),
        "speed_tokens=" + ",".join(speeds),
        "crr_pair=1/100,3/250",
        "nominal_density=" + _frac(pilot.rho_nominal),
        "pressure_densities=" + _frac(pilot.rho_lo) + "," + _frac(pilot.rho_hi),
        "mass_baseline=" + _frac(pilot.mass_base),
        "mass_override=" + _frac(pilot.mass_override),
        "cda_baseline=" + _frac(pilot.cda_base),
        "cda_override=" + _frac(pilot.cda_override),
        "scientific_validation=unvalidated",
        "provenance=assumed",
        "method=analytical",
    ]
    for column in columns:
        lines.extend([
            "column=" + column.name,
            "parameter=" + column.parameter,
            "unit=" + column.unit,
            "opponent=" + column.opponent,
            "comparisons=" + str(len(column.rows)),
            "control_scenario=" + _ids(column.control),
            "control_density=" + _frac(column.control[0].rho),
            "open_relation=strictly_below",
            "open_bound=" + _frac(column.open_bound),
            "bound_on_teaching_grid=" + ("true" if column.on_grid else "false"),
            "grid_target=" + _frac(column.target),
            "grid_token=" + _token(column.target, MASS_STEP if column.parameter == "mass-kg" else CDA_STEP),
            "reduction=" + _frac(column.reduction),
            "minimum_margin_scenario=" + _ids(column.min_rows),
            "minimum_margin_density=" + _frac(column.min_rows[0].rho),
            "minimum_margin_W=" + _frac(column.min_margin),
            "one_step_less=" + _frac(column.one_less),
            "one_step_less_scenario=" + column.one_less_row.scenario_id,
            "one_step_less_density=" + _frac(column.one_less_row.rho),
            "one_step_less_margin_W=" + _frac(column.one_less_margin),
            "one_step_less_relation=" + column.one_less_relation,
            "one_step_less_input_rejection=" + column.one_less_input_rejection,
            "one_step_less_failing_comparisons=" + str(column.failing_comparisons),
            "legal_grids=" + str(column.legal_grids),
            "strict_winners=" + str(column.strict_winners),
            "closed_form_residual_W=" + _frac(column.residual),
        ])
    return "\n".join(lines) + "\n"


def extract_record(text: str) -> str:
    lines = text.split("\n")
    start = lines.index(RECORD_START)
    end = lines.index(RECORD_END)
    if end <= start:
        raise ValueError("record order")
    body = lines[start + 1:end]
    if not body or any(line == "" or "\r" in line for line in body):
        raise ValueError("record body")
    return "\n".join(body) + "\n"


class AllCaseTargetReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.pilot, cls.columns = solve_pilot(cls.pilot_bytes)
        cls.by_name = {column.name: column for column in cls.columns}

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def test_note_records_the_recomputed_rationals(self) -> None:
        checkout = NOTE.read_bytes()
        text = _note_text(checkout)
        logical = text.encode("utf-8")
        crlf = _encode_logical(text, "crlf")
        self.assertEqual(_note_text(crlf), text)
        self.assertIn(checkout, (logical, crlf))
        self.assertNotEqual(logical, crlf)
        record = published_record(self.pilot_bytes)
        self.assertEqual(extract_record(text), record)
        raw_crlf = crlf.decode("utf-8")
        self.assertTrue(any(line.endswith("\r") for line in raw_crlf.split("\n")))
        with self.assertRaises(ValueError):
            extract_record(raw_crlf)
        for phrase in (
            "assumed", "analytical", "unvalidated", "9.80665",
            "没有现场概率", "相等不算严格领先", "不修改",
        ):
            self.assertIn(phrase, text)
        for column in self.columns:
            step = MASS_STEP if column.parameter == "mass-kg" else CDA_STEP
            self.assertIn(_token(column.target, step), text)
            self.assertIn(column.control[0].scenario_id, text)
            self.assertIn(_frac(column.open_bound), text)
            self.assertIn(_frac(column.min_margin), text)
            self.assertIn(_frac(column.one_less_margin), text)

    def test_enumeration_matches_full_power_and_one_step_loses(self) -> None:
        self.assertEqual([column.name for column in self.columns], [
            "mass/nominal", "cda/nominal", "mass/pressure", "cda/pressure",
        ])
        for column in self.columns:
            self.assertEqual(column.residual, 0)
            self.assertGreater(column.min_margin, 0)
            self.assertEqual(column.one_less_relation, "strictly_behind")
            self.assertLess(column.one_less_margin, 0)
            self.assertEqual(column.one_less_input_rejection, "none")
            self.assertEqual(column.failing_comparisons, 1)
            self.assertFalse(column.on_grid)
            self.assertGreater(column.reduction, 0)
            self.assertNotEqual(column.target, (
                self.pilot.mass_override if column.parameter == "mass-kg" else self.pilot.cda_override
            ))
            self.assertEqual(len(column.control), 1)
            self.assertEqual(column.min_rows, column.control)
            margin_of = mass_margin if column.parameter == "mass-kg" else cda_margin
            for row in column.rows:
                opponent_mass = self.pilot.mass_base if column.parameter == "mass-kg" else self.pilot.mass_override
                opponent_cda = self.pilot.cda_override if column.parameter == "mass-kg" else self.pilot.cda_base
                candidate_mass = column.target if column.parameter == "mass-kg" else self.pilot.mass_base
                candidate_cda = self.pilot.cda_base if column.parameter == "mass-kg" else column.target
                difference = resistance_power(opponent_mass, opponent_cda, row) - resistance_power(
                    candidate_mass, candidate_cda, row,
                )
                self.assertEqual(difference, margin_of(self.pilot, column.target, row))
                self.assertGreater(difference, 0)
            losing = column.one_less_row
            self.assertLess(margin_of(self.pilot, column.one_less, losing), 0)
            self.assertGreater(column.strict_winners, 0)
            self.assertLess(column.strict_winners, column.legal_grids)

    def test_teaching_grid_rules_for_tie_exclusion_and_no_solution(self) -> None:
        self.assertEqual(
            greatest_index_strictly_below(Fraction(1500), MASS_STEP), 1499,
        )
        self.assertIsNone(least_legal_grid(
            Fraction(1000), MASS_STEP, Fraction(1000), Fraction(2000), Fraction(1600), Fraction(1550),
        ))
        self.assertEqual(least_legal_grid(
            Fraction(1500), MASS_STEP, Fraction(1000), Fraction(2000), Fraction(1600), Fraction(1550),
        ), Fraction(1499))
        moved = least_legal_grid(
            Fraction(1551), MASS_STEP, Fraction(1000), Fraction(2000), Fraction(1600), Fraction(1550),
        )
        self.assertEqual(moved, Fraction(1549))
        self.assertEqual(input_rejection(
            Fraction(1550), Fraction(1000), Fraction(2000), Fraction(1600), Fraction(1550),
        ), "original_override")
        self.assertEqual(mass_margin(self.pilot, open_mass_bound(
            self.pilot, self.by_name["mass/nominal"].control[0],
        ), self.by_name["mass/nominal"].control[0]), 0)
        self.assertEqual(cda_margin(self.pilot, open_cda_bound(
            self.pilot, self.by_name["cda/nominal"].control[0],
        ), self.by_name["cda/nominal"].control[0]), 0)

    def test_shared_crr_interval_and_density_sensitivity_stop_at_the_given_ends(self) -> None:
        nominal_mass = self.by_name["mass/nominal"]
        nominal_cda = self.by_name["cda/nominal"]
        self.assertEqual(nominal_mass.control[0].scenario_id, "v100_rr10")
        self.assertEqual(nominal_mass.control[0].crr, Fraction(1, 100))
        self.assertEqual(nominal_cda.control[0].scenario_id, "v60_rr12")
        self.assertEqual(nominal_cda.control[0].crr, Fraction(3, 250))
        scenario_crr = {crr for _, _, crr in self.pilot.scenarios}
        self.assertEqual(scenario_crr, {Fraction(1, 100), Fraction(3, 250)})
        low, high = Fraction(1, 100), Fraction(3, 250)
        mid = (low + high) / 2
        speeds = {speed for _, speed, _ in self.pilot.scenarios}
        pressure_mass = self.by_name["mass/pressure"]
        pressure_cda = self.by_name["cda/pressure"]
        checked = (
            (self.pilot.rho_nominal, nominal_mass.target, nominal_cda.target),
            (self.pilot.rho_lo, pressure_mass.target, pressure_cda.target),
            (self.pilot.rho_hi, pressure_mass.target, pressure_cda.target),
        )
        for rho, mass_target, cda_target in checked:
            for speed in speeds:
                samples = []
                for crr in (low, mid, high):
                    row = Row("interval", speed, crr, rho)
                    samples.append((
                        mass_margin(self.pilot, mass_target, row),
                        cda_margin(self.pilot, cda_target, row),
                    ))
                self.assertEqual(samples[1][0], (samples[0][0] + samples[2][0]) / 2)
                self.assertEqual(samples[1][1], (samples[0][1] + samples[2][1]) / 2)
                self.assertLess(samples[0][0], samples[2][0])
                self.assertGreater(samples[0][1], samples[2][1])
                self.assertGreater(samples[0][0], 0)
                self.assertGreater(samples[2][1], 0)
        outside_low = Row("outside", nominal_mass.control[0].speed, Fraction(9, 1000), self.pilot.rho_nominal)
        outside_high = Row("outside", nominal_cda.control[0].speed, Fraction(13, 1000), self.pilot.rho_nominal)
        self.assertLess(mass_margin(self.pilot, nominal_mass.target, outside_low), 0)
        self.assertLess(cda_margin(self.pilot, nominal_cda.target, outside_high), 0)
        self.assertNotIn(outside_low.crr, scenario_crr)
        self.assertNotIn(outside_high.crr, scenario_crr)
        pressure_mass = self.by_name["mass/pressure"]
        self.assertEqual(pressure_mass.control[0].rho, self.pilot.rho_hi)
        self.assertEqual(self.by_name["cda/pressure"].control[0].rho, self.pilot.rho_lo)
        interior = Row(
            pressure_mass.control[0].scenario_id, pressure_mass.control[0].speed,
            pressure_mass.control[0].crr, (self.pilot.rho_lo + self.pilot.rho_hi) / 2,
        )
        low_row = Row(interior.scenario_id, interior.speed, interior.crr, self.pilot.rho_lo)
        high_row = Row(interior.scenario_id, interior.speed, interior.crr, self.pilot.rho_hi)
        low_margin = mass_margin(self.pilot, pressure_mass.target, low_row)
        high_margin = mass_margin(self.pilot, pressure_mass.target, high_row)
        self.assertEqual(
            mass_margin(self.pilot, pressure_mass.target, interior), (low_margin + high_margin) / 2,
        )
        self.assertGreater(low_margin, high_margin)
        self.assertGreater(high_margin, 0)
        beyond = Row(interior.scenario_id, interior.speed, interior.crr, Fraction(7, 5))
        self.assertLess(mass_margin(self.pilot, pressure_mass.target, beyond), 0)
        self.assertGreater(beyond.rho, self.pilot.rho_hi)

    def test_nominal_parser_accepts_only_the_nominal_targets(self) -> None:
        nominal = (self.by_name["mass/nominal"], self.by_name["cda/nominal"])
        pressure = (self.by_name["mass/pressure"], self.by_name["cda/pressure"])
        for column in nominal:
            step = MASS_STEP if column.parameter == "mass-kg" else CDA_STEP
            token = _token(column.target, step)
            flag = "--" + column.parameter
            dec, value = parse_target(token, flag)
            self.assertTrue(exact_quantity(dec, value))
            self.assertEqual(dec, Decimal(token))
            baseline = float(self.pilot.mass_base if column.parameter == "mass-kg" else self.pilot.cda_base)
            previous = float(self.pilot.mass_override if column.parameter == "mass-kg" else self.pilot.cda_override)
            lower = float(self.pilot.mass_lo if column.parameter == "mass-kg" else self.pilot.cda_lo)
            upper = float(self.pilot.mass_hi if column.parameter == "mass-kg" else self.pilot.cda_hi)
            accept_target(dec, value, previous, baseline, lower, upper, flag)
            proposal = propose(
                PILOT,
                mass_kg=token if column.parameter == "mass-kg" else None,
                drag_area_m2=token if column.parameter != "mass-kg" else None,
            )
            self.assertEqual(proposal["command_status"], "ok")
            self.assertEqual(proposal["parameter"]["absolute_target"], value)
            self.assertEqual(proposal["original"]["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(proposal["original"]["source_sha256"], EXPECTED_SHA256)
            self.assertEqual(proposal["affected_case_count"], 4)
            self.assertEqual(proposal["unchanged_case_count"], 8)
            self.assertEqual(proposal["case_count"], 12)
            self.assertEqual(proposal["invocations_started"], 0)
            self.assertEqual(proposal["newly_started"], 0)
            self.assertEqual(proposal["scientific_validation"], "unvalidated")
            self.assertEqual(proposal["results"], "unknown")
            self.assertFalse(proposal["pilot_write_approved"])
            density = proposal["definition"]["baseline"]["air-density-kg-m3"]["value"]
            self.assertEqual(Decimal(str(density)), Decimal("1.225"))
            self.assertNotEqual(proposal["study_identity"], EXPECTED_IDENTITY)
        for column in pressure:
            step = MASS_STEP if column.parameter == "mass-kg" else CDA_STEP
            token = _token(column.target, step)
            dec, value = parse_target(token, "--" + column.parameter)
            self.assertTrue(exact_quantity(dec, value))
            self.assertNotEqual(token, _token(self.by_name[column.name.replace("pressure", "nominal")].target, step))
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def test_parser_distinguishes_override_range_and_the_losing_neighbor(self) -> None:
        dec, value = parse_target("1550", "--mass-kg")
        with self.assertRaises(StudyError) as ctx:
            accept_target(dec, value, 1550.0, 1600.0, 1000.0, 2000.0, "--mass-kg")
        self.assertEqual(ctx.exception.code, ErrorCode.INPUT)
        self.assertIn("no-op", ctx.exception.reason)
        dec, value = parse_target("0.62", "--drag-area-m2")
        with self.assertRaises(StudyError) as ctx:
            accept_target(dec, value, 0.62, 0.65, 0.0, 1.0, "--drag-area-m2")
        self.assertEqual(ctx.exception.code, ErrorCode.INPUT)
        dec, value = parse_target("999", "--mass-kg")
        with self.assertRaises(StudyError) as ctx:
            accept_target(dec, value, 1550.0, 1600.0, 1000.0, 2000.0, "--mass-kg")
        self.assertEqual(ctx.exception.code, ErrorCode.DOMAIN)
        dec, value = parse_target("1600", "--mass-kg")
        with self.assertRaises(StudyError) as ctx:
            accept_target(dec, value, 1550.0, 1600.0, 1000.0, 2000.0, "--mass-kg")
        self.assertEqual(ctx.exception.code, ErrorCode.INPUT)
        self.assertIn("strictly less", ctx.exception.reason)
        with self.assertRaises(StudyError):
            parse_target(True, "--mass-kg")
        mass = self.by_name["mass/nominal"]
        less_token = _token(mass.one_less, MASS_STEP)
        dec, value = parse_target(less_token, "--mass-kg")
        accept_target(dec, value, 1550.0, 1600.0, 1000.0, 2000.0, "--mass-kg")
        self.assertLess(mass_margin(self.pilot, mass.one_less, mass.one_less_row), 0)
        self.assertEqual(mass_margin(
            self.pilot, self.pilot.mass_override, mass.control[0],
        ) < 0, True)
        proposal = propose(PILOT, mass_kg=less_token)
        self.assertEqual(proposal["command_status"], "ok")
        self.assertEqual(proposal["invocations_started"], 0)
        with self.assertRaises(StudyError) as ctx:
            propose(PILOT, mass_kg="1550")
        self.assertIn("no-op", ctx.exception.reason)

    def test_validate_and_plan_keep_separate_lf_streams(self) -> None:
        kind = _host_kind()
        other = _other_kind(kind)
        seen: dict[str, bytes] = {}
        for command in ("validate", "plan"):
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "tools.design_study", command,
                 "--input", "tools/qa/rd72/pilot.json"],
                cwd=ROOT, capture_output=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=command)
            self.assertEqual(proc.stderr, b"")
            if command == "validate":
                text = _validate_logical()
            else:
                text = _logical_text(ordinary_lines(proc.stdout))
            host = _encode_logical(text, kind)
            reverse = _encode_logical(text, other)
            self.assertEqual(proc.stdout, host)
            self.assertEqual(proc.stdout, _native_text_bytes(text))
            self.assertNotEqual(proc.stdout, reverse)
            self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), _stream_sha(command, "lf"))
            self.assertEqual(hashlib.sha256(host).hexdigest(), _stream_sha(command, kind))
            self.assertEqual(hashlib.sha256(reverse).hexdigest(), _stream_sha(command, other))
            self.assertEqual(ordinary_lines(host), ordinary_lines(reverse))
            self.assertEqual(host.decode("utf-8").splitlines(), reverse.decode("utf-8").splitlines())
            self.assertNotEqual(host.decode("utf-8").split("\n"), reverse.decode("utf-8").split("\n"))
            copied = io.StringIO()
            copied.write(proc.stdout.decode("utf-8"))
            self.assertEqual(copied.getvalue().encode("utf-8"), proc.stdout)
            memory = io.StringIO()
            memory.write(text)
            self.assertEqual(memory.getvalue(), text)
            self.assertNotIn("\r", memory.getvalue())
            binary = io.BytesIO()
            binary.write(reverse)
            self.assertEqual(binary.getvalue(), reverse)
            self.assertNotEqual(binary.getvalue(), proc.stdout)
            extra = _encode_logical(text + "\n", kind)
            self.assertNotEqual(extra, proc.stdout)
            self.assertGreater(ordinary_lines(extra).count(""), ordinary_lines(proc.stdout).count(""))
            for label, bad in _wrong_endings(text):
                self.assertNotEqual(bad, proc.stdout, msg=command + " " + label)
                with self.assertRaisesRegex(ValueError, label):
                    ordinary_lines(bad)
            payload = json.loads(text)
            self.assertEqual(payload["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(payload["study_id"], "planning_comparison_1216")
            if command == "validate":
                self.assertEqual(payload["status"], "valid")
                self.assertEqual(payload["case_count"], 12)
            else:
                self.assertEqual(len(payload["cases"]), 12)
                self.assertEqual(payload["estimated_invocations"], 24)
                self.assertEqual(payload["estimated_rows"], 48)
            seen[command] = proc.stdout
        self.assertNotEqual(seen["validate"], seen["plan"])
        native = io.TextIOWrapper(io.BytesIO(b"v100_rr10\r\n"), encoding="utf-8", newline=None).read()
        memory = io.StringIO()
        memory.write("v100_rr10\n")
        binary_text = b"v100_rr10\r\n".decode("utf-8")
        self.assertEqual(native, memory.getvalue())
        self.assertNotEqual(binary_text, native)
        self.assertEqual(binary_text.encode("utf-8"), b"v100_rr10\r\n")

    def test_source_tokens_and_this_module_stay_independent(self) -> None:
        self.assertIn(b"16.666666666666668", self.pilot_bytes)
        self.assertIn(b"27.77777777777778", self.pilot_bytes)
        speeds = {speed for _, speed, _ in self.pilot.scenarios}
        self.assertNotIn(Fraction(50, 3), speeds)
        self.assertNotIn(Fraction(250, 9), speeds)
        for _, speed, _ in self.pilot.scenarios:
            self.assertEqual(Fraction(str(float(speed))), speed)
        checkout = Path(__file__).read_bytes()
        lines = ordinary_lines(checkout)
        text = _logical_text(lines)
        logical = text.encode("utf-8")
        crlf = _encode_logical(text, "crlf")
        self.assertIn(checkout, (logical, crlf))
        self.assertEqual(ordinary_lines(crlf), lines)
        self.assertNotIn("skip" + "Test", text)
        self.assertNotIn("git " + "show", text)
        self.assertNotIn("git " + "cat-file", text)
        for image_lines in (lines, ordinary_lines(crlf)):
            for line in image_lines:
                head = line.lstrip()
                if head.startswith(("import ", "from ")):
                    for banned in ("rd72_equivalence", "rd72_interval", "saving_mass", "saving_drag"):
                        self.assertNotIn(banned, head)
        for banned in ("1547.9519849" + "63", "0.6211804" + "57", "EQUIVALENCE" + ".md"):
            self.assertNotIn(banned, text)
        duplicate = b'{"a": 1, "a": 2}\n'
        for image in (duplicate, duplicate.replace(b"\n", b"\r\n")):
            with self.assertRaises(ValueError):
                _decimal_document(image)

    def test_checkout_identity_accepts_only_clean_lf_or_crlf(self) -> None:
        text = _note_text(NOTE.read_bytes())
        logical = text.encode("utf-8")
        crlf = _encode_logical(text, "crlf")
        self.assertEqual(ordinary_lines(logical), ordinary_lines(crlf))
        for image in (logical, crlf):
            self.assertEqual(_note_text(image), text)
            for label, bad in _wrong_endings(text):
                damaged = bad if image is logical else _damage_crlf(crlf, label)
                self.assertNotEqual(damaged, image)
                with self.assertRaisesRegex(ValueError, label):
                    ordinary_lines(damaged)
            missing = image[:-1] if image is logical else image[:-2]
            with self.assertRaisesRegex(ValueError, "missing final newline"):
                ordinary_lines(missing)
            with self.assertRaisesRegex(ValueError, "BOM"):
                ordinary_lines(b"\xef\xbb\xbf" + image)
        extra = logical.replace(b"\n", b"\n\n", 1)
        extra_crlf = crlf.replace(b"\r\n", b"\r\n\r\n", 1)
        self.assertGreater(ordinary_lines(extra).count(""), NOTE_EMPTY_LINES)
        self.assertGreater(ordinary_lines(extra_crlf).count(""), NOTE_EMPTY_LINES)
        for image in (extra, extra_crlf):
            with self.assertRaisesRegex(ValueError, "extra blank line"):
                _note_text(image)
        at = logical.find(b"unvalidated")
        self.assertGreaterEqual(at, 0)
        tampered = bytearray(logical)
        tampered[at] = ord("x")
        tampered_bytes = bytes(tampered)
        for image in (tampered_bytes, _encode_logical(tampered_bytes.decode("utf-8"), "crlf")):
            with self.assertRaisesRegex(ValueError, "tampered note"):
                _note_text(image)
        corrupt = bytearray(logical)
        corrupt[at] = 0xFF
        with self.assertRaisesRegex(ValueError, "corrupt input"):
            ordinary_lines(bytes(corrupt))
        record = published_record(self.pilot_bytes)
        body = RECORD_START + "\n" + record + RECORD_END + "\n"
        self.assertEqual(extract_record(body), record)
        with self.assertRaisesRegex(ValueError, "record body"):
            extract_record(body.replace("gravity=", "\ngravity=", 1))
        attrs = ROOT / "tools" / "qa" / "rd72" / ".gitattributes"
        attr_lines = ordinary_lines(attrs.read_bytes())
        self.assertIn("pilot.json -text linguist-generated", attr_lines)
        self.assertEqual(
            ordinary_lines(_encode_logical(_logical_text(attr_lines), "crlf")),
            attr_lines,
        )
        self.assertEqual(hashlib.sha256(self.pilot_bytes).hexdigest(), EXPECTED_SHA256)
        self.assertEqual(require_lf(self.pilot_bytes), self.pilot_bytes)
        self.assertEqual(ordinary_lines(self.pilot_bytes.replace(b"\n", b"\r\n")), ordinary_lines(self.pilot_bytes))
        with self.assertRaisesRegex(ValueError, "CRCRLF"):
            require_lf(self.pilot_bytes.replace(b"\n", b"\r\r\n"))
        for bad in (
            self.pilot_bytes.replace(b"\n", b"\r\n"),
            self.pilot_bytes.replace(b"\n", b"\r"),
            self.pilot_bytes.replace(b"\n", b"\r\r\n"),
        ):
            self.assertNotEqual(hashlib.sha256(bad).hexdigest(), EXPECTED_SHA256)
            with self.assertRaises(ValueError):
                require_lf(bad)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                load_raw_pilot(bad)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "pilot.json"
                path.write_bytes(bad)
                with self.assertRaises(StudyError) as ctx:
                    load_pilot(path)
            self.assertEqual(ctx.exception.code, ErrorCode.INPUT)
            self.assertIn("SHA-256", ctx.exception.reason)
        token_at = self.pilot_bytes.find(b"16.666666666666668")
        self.assertGreaterEqual(token_at, 0)
        changed = bytearray(self.pilot_bytes)
        changed[token_at] = ord("9")
        changed_bytes = bytes(changed)
        self.assertEqual(require_lf(changed_bytes), changed_bytes)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            load_raw_pilot(changed_bytes)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.json"
            path.write_bytes(changed_bytes)
            with self.assertRaises(StudyError) as ctx:
                load_pilot(path)
        self.assertEqual(ctx.exception.code, ErrorCode.INPUT)
        self.assertIn("SHA-256", ctx.exception.reason)


if __name__ == "__main__":
    unittest.main()
