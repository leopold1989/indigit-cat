"""RD72-G137: open newton half-width when S and density leave the nominal point.

The arithmetic is recomputed from the frozen pilot decimals and from the
reference section already in this tree. It does not import the paired-force
module or the design-study planner, and it does not treat their output as
the expected force.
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
from fractions import Fraction
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "tools" / "qa" / "rd72" / "PAIRED_FORCE_REFERENCE.md"
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
ATTRIBUTES = PILOT.parent / ".gitattributes"
PARENT = "a510e5a61a568a1478309e487f228064a12b19b0"
HISTORICAL_CHILD = "3c9a7ec84f69e8ba6df8df4b4c1bc0b6239b2b7f"
PAIRED_PATHS = (
    "tools/qa/rd72_paired_force.py",
    "tools/qa/rd72/PAIRED_FORCE.md",
)
PREFIX_SHA256 = "e9ef30403ecb6f268381b328118a0ad4e11122c1d26f77cfd208eab2a5d04597"
PILOT_SHA256 = "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38"
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
HEADING = "## 7. 滚阻差与密度同时离开名义点时的牛顿开界"
HEADER = (
    "工况",
    "最低功率方案",
    "S0 N",
    "P_lighter W",
    "P_lower_drag W",
    "D W",
    "密度固定时 eS 开临界 N",
    "eRho=0.02 时 eS 剩余 N",
    "eRho=0.05 能否只缩小滚阻界",
    "eRho=0.05 可填半宽 N",
)
ABILITY = {
    "not_sufficient": "不能",
    "open_below_admissible": "仅当严格小于右栏",
}
REQUIRED_PHRASES = (
    "不能当实测",
    "不能把 `Crr * 50 * 9.80665` 再加一次",
    "S 只进入一次",
    "保守包络",
    "不表示真实可达",
    "也不是概率",
    "INTERVAL.md",
    "不对称矩形",
    "不把伸出的一端裁回 1 或 1.3",
    "允许 0",
    "负的误差限",
    "界值相等仍然停止",
    "binary64",
    "unvalidated",
    "不指定仪器",
    "不用 `50/3` 或 `250/9`",
    "0.200842",
    "0.571490",
    "0.048202",
    "-0.007491666666665883333333333333302",
    "100420833333333741666666666666683/2083333333333333666666666666666680",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_uniform_crlf(data: bytes) -> bool:
    if b"\n" not in data:
        return False
    index = 0
    size = len(data)
    while index < size:
        byte = data[index]
        if byte == 0x0D:
            if index + 1 >= size or data[index + 1] != 0x0A:
                return False
            index += 2
            continue
        if byte == 0x0A:
            return False
        index += 1
    return True


def canonical_lf_bytes(data: bytes) -> bytes | None:
    """Pure LF, or one uniform CRLF image of that LF. Anything else is rejected."""
    if data.startswith(b"\xef\xbb\xbf") or data == b"":
        return None
    if b"\r" not in data:
        if b"\n" not in data or not data.endswith(b"\n"):
            return None
        return data
    if not _is_uniform_crlf(data) or not data.endswith(b"\r\n"):
        return None
    restored = data.replace(b"\r\n", b"\n")
    if b"\r" in restored or restored.count(b"\n") != data.count(b"\n"):
        return None
    return restored


def git_blob(spec: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "blob", spec],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.returncode, proc.stderr))
    return proc.stdout


def git_show(spec: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "--no-pager", "show", "--no-textconv", spec],
        capture_output=True,
    )
    if proc.returncode != 0 or proc.stderr != b"":
        raise AssertionError((proc.returncode, proc.stderr))
    return proc.stdout


def commit_under_test() -> str:
    """Full SHA of this checkout. It is not the historical child pin."""
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "--end-of-options", "HEAD"],
        capture_output=True,
    )
    if proc.returncode != 0 or proc.stderr != b"":
        raise AssertionError((proc.returncode, proc.stderr))
    if len(proc.stdout) != 41 or proc.stdout[-1:] != b"\n":
        raise AssertionError(proc.stdout)
    token = proc.stdout[:-1]
    if len(token) != 40 or any(byte not in b"0123456789abcdef" for byte in token):
        raise AssertionError(token)
    return token.decode("ascii")


def show_paired(commit: str, relative: str) -> bytes:
    if commit == "HEAD":
        raise AssertionError("HEAD is not a historical commit pin")
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise AssertionError(commit)
    if relative not in PAIRED_PATHS:
        raise AssertionError(relative)
    return git_show(f"{commit}:{relative}")


def paired_history_unchanged(child: str, relative: str) -> bool:
    """True only when this published child commit still has the parent blob.

    The child argument is a commit id. The symbol HEAD is refused so a later
    checkout cannot redefine the #348 historical fact.
    """
    return show_paired(child, relative) == show_paired(PARENT, relative)


def paired_checkout_matches(disk: bytes, commit_blob: bytes) -> bool:
    """Accept the commit blob, or one uniform CRLF image of that blob."""
    logical = canonical_lf_bytes(disk)
    if logical is None:
        return False
    return logical == commit_blob


def terminating_places(value: Fraction) -> int | None:
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        return None
    return max(twos, fives)


def exact_decimal(value: Fraction) -> str:
    places = terminating_places(value)
    if places is None:
        raise ValueError(f"not a terminating decimal: {value}")
    sign = "-" if value < 0 else ""
    scaled = abs(value) * (10**places)
    if scaled.denominator != 1:
        raise ValueError(f"scale failed for {value}")
    digits = str(scaled.numerator).zfill(places + 1)
    whole = digits[:-places] if places else digits
    part = digits[-places:] if places else ""
    return sign + whole + (("." + part) if places else "")


def adjacent_decimals(decimal: str) -> tuple[str, str]:
    if decimal.startswith("-") or decimal == "":
        raise ValueError(decimal)
    places = len(decimal.split(".", 1)[1]) if "." in decimal else 0
    unit = Fraction(1, 10**places) if places else Fraction(1)
    value = Fraction(decimal)
    return exact_decimal(value - unit), exact_decimal(value + unit)


def parse_fraction(token: object) -> Fraction:
    if not isinstance(token, str) or "/" not in token or token.count("/") != 1:
        raise AssertionError(repr(token))
    return Fraction(token)


def fenced_json(text: str) -> dict:
    marker = "```json\n"
    start = text.index(marker) + len(marker)
    end = text.index("\n```", start)
    return json.loads(text[start:end])


def unpad(cell: str) -> str:
    if len(cell) < 2 or cell[0] != " " or cell[-1] != " ":
        raise AssertionError(repr(cell))
    inner = cell[1:-1]
    if inner.startswith(" ") or inner.endswith(" "):
        raise AssertionError(repr(cell))
    return inner


def markdown_table(section: str) -> list[list[str]]:
    lines = section.split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith("| 工况 |"):
            start = index
            break
    if start is None:
        raise AssertionError("missing results table")
    rows: list[list[str]] = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        cells = [unpad(cell) for cell in line.split("|")[1:-1]]
        if cells and all(cell != "" and set(cell) == {"-"} for cell in cells):
            continue
        rows.append(cells)
    return rows


def lowest_scheme(power_l: Fraction, power_d: Fraction) -> str:
    if power_l < power_d:
        return "lighter"
    if power_d < power_l:
        return "lower_drag"
    return "tie"


def full_powers(
    roll_l: Fraction,
    s_value: Fraction,
    rho: Fraction,
    cda_l: Fraction,
    cda_d: Fraction,
    speed: Fraction,
) -> tuple[Fraction, Fraction]:
    roll_d = roll_l + s_value
    power_l = (roll_l + Fraction(1, 2) * rho * cda_l * speed**2) * speed
    power_d = (roll_d + Fraction(1, 2) * rho * cda_d * speed**2) * speed
    return power_l, power_d


class ForceResolutionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.logical = canonical_lf_bytes(REF.read_bytes())
        if cls.logical is None:
            raise AssertionError("reference checkout is not pure LF or uniform CRLF")
        marker = b"\n" + HEADING.encode("utf-8")
        pos = cls.logical.index(marker)
        cls.prefix = cls.logical[: pos + 1]
        cls.section = cls.logical[pos + 1 :].decode("utf-8")
        cls.old = fenced_json(cls.prefix.decode("utf-8"))
        cls.new = fenced_json(cls.section)
        cls.pilot = json.loads(
            PILOT.read_bytes().decode("utf-8"),
            parse_float=str,
            parse_int=str,
        )
        cls.gravity = Fraction(cls.old["constants"]["gravity_decimal"])
        cls.rho0 = Fraction(cls.old["constants"]["rho_decimal"])
        cls.mass_l = Fraction(cls.old["constants"]["mass_lighter_kg"])
        cls.mass_d = Fraction(cls.old["constants"]["mass_lower_drag_kg"])
        cls.cda_l = Fraction(cls.old["constants"]["cda_lighter_m2"])
        cls.cda_d = Fraction(cls.old["constants"]["cda_lower_drag_m2"])
        cls.delta_cda = Fraction(cls.old["constants"]["delta_cda_m2"])
        cls.declared = (
            Fraction(cls.pilot["baseline"]["air-density-kg-m3"]["range"][0]),
            Fraction(cls.pilot["baseline"]["air-density-kg-m3"]["range"][1]),
        )
        cls.nominal = {row["scenario_id"]: row for row in cls.old["nominal_back_substitution"]}
        cls.critical = {row["speed_label"]: row for row in cls.old["criticals"]}

    def _scenario(self, scenario_id: str) -> dict:
        for scenario in self.pilot["scenarios"]:
            if scenario["id"] == scenario_id:
                return scenario
        raise AssertionError(scenario_id)

    def _calculated(self, scenario_id: str) -> dict:
        scenario = self._scenario(scenario_id)
        nominal = self.nominal[scenario_id]
        speed = Fraction(scenario["overrides"]["initial-speed"]["value"])
        crr = Fraction(scenario["overrides"]["rolling-coefficient"]["value"])
        self.assertEqual(speed, Fraction(nominal["speed_decimal"]))
        self.assertEqual(speed, Fraction(self.critical[nominal["speed_label"]]["speed_decimal"]))
        self.assertEqual(crr, Fraction(nominal["crr_label"]))
        self.assertNotEqual(speed, Fraction(self.critical[nominal["speed_label"]]["label_conversion_m_s_not_used"]))
        roll_l = crr * self.mass_l * self.gravity
        roll_d = crr * self.mass_d * self.gravity
        s0 = roll_d - roll_l
        self.assertEqual(s0, crr * (self.mass_d - self.mass_l) * self.gravity)
        self.assertEqual(exact_decimal(s0), nominal["S_decimal_N"])
        critical = Fraction(self.critical[nominal["speed_label"]]["S_critical_decimal_N"])
        power_l, power_d = full_powers(roll_l, s0, self.rho0, self.cda_l, self.cda_d, speed)
        gap = power_l - power_d
        self.assertEqual(gap, (critical - s0) * speed)
        self.assertEqual(gap, Fraction(nominal["D_from_vehicle_powers_W"]))
        self.assertEqual(gap, Fraction(nominal["D_from_S_W"]))
        if gap > 0:
            choice = "lower_drag"
            margin = critical - s0
        elif gap < 0:
            choice = "lighter"
            margin = s0 - critical
        else:
            raise AssertionError("nominal tie")
        self.assertEqual(choice, nominal["choice"])
        coef = Fraction(1, 2) * self.delta_cda * speed**2
        return {
            "speed": speed,
            "crr": crr,
            "roll_l": roll_l,
            "s0": s0,
            "critical": critical,
            "power_l": power_l,
            "power_d": power_d,
            "gap": gap,
            "choice": choice,
            "margin": margin,
            "coef": coef,
        }

    def _keeps(self, calc: dict, e_s: Fraction, e_rho: Fraction) -> bool | None:
        if e_s < 0 or e_rho < 0:
            return None
        low = self.rho0 - e_rho
        high = self.rho0 + e_rho
        if low < self.declared[0] or high > self.declared[1]:
            return None
        if calc["choice"] == "lower_drag":
            s_value = calc["s0"] + e_s
            rho = self.rho0 - e_rho
            want = "lower_drag"
        elif calc["choice"] == "lighter":
            s_value = calc["s0"] - e_s
            rho = self.rho0 + e_rho
            want = "lighter"
        else:
            return None
        power_l, power_d = full_powers(
            calc["roll_l"], s_value, rho, self.cda_l, self.cda_d, calc["speed"]
        )
        return lowest_scheme(power_l, power_d) == want

    def _adverse(self, calc: dict, e_s: Fraction, e_rho: Fraction) -> tuple[Fraction, Fraction]:
        if calc["choice"] == "lower_drag":
            return calc["s0"] + e_s, self.rho0 - e_rho
        return calc["s0"] - e_s, self.rho0 + e_rho

    def test_locked_inputs_and_untouched_prefix(self) -> None:
        prefix_blob = git_blob(f"{PARENT}:tools/qa/rd72/PAIRED_FORCE_REFERENCE.md")
        pilot_blob = git_blob(f"{PARENT}:tools/qa/rd72/pilot.json")
        pilot_disk = PILOT.read_bytes()
        self.assertEqual(self.prefix, prefix_blob)
        self.assertEqual(_sha256(self.prefix), PREFIX_SHA256)
        self.assertEqual(pilot_disk, pilot_blob)
        self.assertEqual(_sha256(pilot_disk), PILOT_SHA256)
        self.assertNotIn(b"\r", pilot_disk)
        self.assertNotIn(b"\r", prefix_blob)
        self.assertEqual(self.old["schema"], "rd72-paired-force-reference-1")
        self.assertEqual(self.old["study_identity"], STUDY_IDENTITY)
        self.assertEqual(self.old["pilot_sha256"], PILOT_SHA256)
        self.assertEqual(self.old["scientific_validation"], "unvalidated")
        self.assertEqual(self.gravity, Fraction("9.80665"))
        self.assertEqual(self.rho0, Fraction(self.pilot["baseline"]["air-density-kg-m3"]["value"]))
        self.assertEqual(self.declared, (Fraction(1), Fraction("1.3")))
        self.assertEqual(self.mass_l, Fraction(1550))
        self.assertEqual(self.mass_d, Fraction(self.pilot["baseline"]["mass-kg"]["value"]))
        self.assertEqual(self.delta_cda, self.cda_l - self.cda_d)
        attribute_blob = git_blob(f"{PARENT}:tools/qa/rd72/.gitattributes")
        attribute_disk = canonical_lf_bytes(ATTRIBUTES.read_bytes())
        self.assertEqual(attribute_disk, attribute_blob)
        self.assertIn(b"\npilot.json -text linguist-generated\n", attribute_blob)
        translated = pilot_disk.replace(b"\n", b"\r\n")
        self.assertNotEqual(translated, pilot_blob)
        self.assertEqual(canonical_lf_bytes(translated), pilot_disk)
        self.assertEqual(self.logical.count(b"rd72-paired-force-reference-1"), 1)
        self.assertEqual(self.logical.count(b"rd72-paired-force-resolution-1"), 1)
        self.assertEqual(self.logical.count(b"\n## 7. "), 1)
        self.assertIn(b"006ae6951e83bd0f0942fb4506d784cb521103981d96074dec03a94344959d6a", self.prefix)

    def test_paired_history_is_348_and_checkout_matches_commit_under_test(self) -> None:
        head = commit_under_test()
        self.assertNotEqual(head, "HEAD")
        with self.assertRaises(AssertionError):
            paired_history_unchanged("HEAD", PAIRED_PATHS[0])
        with self.assertRaises(AssertionError) as missing:
            git_show(f"{'0' * 40}:tools/qa/rd72_paired_force.py")
        self.assertNotEqual(missing.exception.args[0][0], 0)
        for relative in PAIRED_PATHS:
            parent = show_paired(PARENT, relative)
            historical = show_paired(HISTORICAL_CHILD, relative)
            self.assertNotIn(b"\r", parent, relative)
            self.assertEqual(historical, parent, relative)
            self.assertTrue(paired_history_unchanged(HISTORICAL_CHILD, relative), relative)
            current = show_paired(head, relative)
            disk = (ROOT / relative).read_bytes()
            self.assertTrue(paired_checkout_matches(disk, current), relative)
            self.assertEqual(canonical_lf_bytes(disk), current, relative)
            self.assertTrue(paired_checkout_matches(current, current), relative)
            crlf = current.replace(b"\n", b"\r\n")
            self.assertTrue(paired_checkout_matches(crlf, current), relative)
            self.assertEqual(canonical_lf_bytes(crlf), current, relative)
            self.assertNotEqual(crlf, current, relative)
            crcrlf = crlf.replace(b"\n", b"\r\n")
            self.assertIn(b"\r\r\n", crcrlf, relative)
            self.assertIsNone(canonical_lf_bytes(crcrlf), relative)
            self.assertFalse(paired_checkout_matches(crcrlf, current), relative)
            mixed = crlf.replace(b"\r\n", b"\n", 1)
            self.assertIsNone(canonical_lf_bytes(mixed), relative)
            self.assertFalse(paired_checkout_matches(mixed, current), relative)
            one_crcrlf = current.replace(b"\n", b"\r\r\n", 1)
            self.assertIsNone(canonical_lf_bytes(one_crcrlf), relative)
            self.assertFalse(paired_checkout_matches(one_crcrlf, current), relative)
            parent_flip = next(index for index, byte in enumerate(parent) if byte not in (0x0A, 0x0D))
            wrong = bytearray(parent)
            wrong[parent_flip] ^= 0x01
            self.assertNotEqual(bytes(wrong), historical, relative)
            self.assertFalse(paired_checkout_matches(bytes(wrong), current), relative)
            current_flip = next(index for index, byte in enumerate(current) if byte not in (0x0A, 0x0D))
            polluted = bytearray(current)
            polluted[current_flip] ^= 0x01
            self.assertFalse(paired_checkout_matches(bytes(polluted), current), relative)

    def test_evolved_paired_blob_matches_its_own_commit_not_the_parent(self) -> None:
        for relative in PAIRED_PATHS:
            parent = show_paired(PARENT, relative)
            evolved = parent.replace(b"\n", b"\npaired-scope\n", 1)
            self.assertNotEqual(evolved, parent, relative)
            self.assertNotEqual(canonical_lf_bytes(evolved), parent, relative)
            self.assertTrue(paired_checkout_matches(evolved, evolved), relative)
            crlf = evolved.replace(b"\n", b"\r\n")
            self.assertTrue(paired_checkout_matches(crlf, evolved), relative)
            self.assertEqual(canonical_lf_bytes(crlf), evolved, relative)
            self.assertFalse(paired_checkout_matches(evolved, parent), relative)
            self.assertFalse(paired_checkout_matches(crlf, parent), relative)
            crcrlf = crlf.replace(b"\n", b"\r\n")
            self.assertFalse(paired_checkout_matches(crcrlf, evolved), relative)
            self.assertIsNone(canonical_lf_bytes(crcrlf), relative)
            mixed = crlf.replace(b"\r\n", b"\n", 1)
            self.assertFalse(paired_checkout_matches(mixed, evolved), relative)
            self.assertTrue(paired_history_unchanged(HISTORICAL_CHILD, relative), relative)

    def test_mutated_original_prefix_table_is_rejected(self) -> None:
        prefix_blob = git_blob(f"{PARENT}:tools/qa/rd72/PAIRED_FORCE_REFERENCE.md")
        self.assertEqual(self.prefix, prefix_blob)
        self.assertEqual(_sha256(self.prefix), PREFIX_SHA256)
        token = b"`lighter`"
        offset = self.prefix.index(token)
        self.assertLess(offset, len(self.prefix))
        mutated = bytearray(self.prefix)
        mutated[offset + 1] = ord("L")
        logical = canonical_lf_bytes(bytes(mutated))
        self.assertEqual(logical, bytes(mutated))
        self.assertNotEqual(logical, prefix_blob)
        self.assertNotEqual(_sha256(bytes(mutated)), PREFIX_SHA256)

    def test_table_matches_recomputed_full_powers(self) -> None:
        self.assertTrue(self.section.startswith(HEADING))
        for phrase in REQUIRED_PHRASES:
            self.assertIn(phrase, self.section)
        self.assertEqual(self.new["schema"], "rd72-paired-force-resolution-1")
        self.assertEqual(self.new["scientific_validation"], "unvalidated")
        self.assertEqual(self.new["study_identity"], STUDY_IDENTITY)
        self.assertEqual(self.new["pilot_sha256"], PILOT_SHA256)
        self.assertIs(self.new["instrument_threshold"], False)
        self.assertEqual(self.new["rectangle"], "centered_half_widths")
        self.assertEqual(self.new["joint_condition"], "inside declared density range and room > 0 and 0 <= eS < room; eS = room stops")
        self.assertEqual(
            [parse_fraction(token) for token in self.new["declared_density_range_kg_m3"]],
            [self.declared[0], self.declared[1]],
        )
        self.assertEqual(parse_fraction(self.new["rho0_kg_m3"]), self.rho0)
        table = markdown_table(self.section)
        self.assertEqual(tuple(table[0]), HEADER)
        body = table[1:]
        self.assertEqual([row["scenario_id"] for row in self.new["rows"]], [scenario["id"] for scenario in self.pilot["scenarios"]])
        self.assertEqual(len(body), 4)
        self.assertEqual([row[0] for row in body], [row["scenario_id"] for row in self.new["rows"]])
        for cells, row in zip(body, self.new["rows"]):
            calc = self._calculated(row["scenario_id"])
            margin_dec = exact_decimal(calc["margin"])
            room_02 = calc["margin"] - calc["coef"] * Fraction("0.02")
            room_05 = calc["margin"] - calc["coef"] * Fraction("0.05")
            self.assertGreater(room_02, 0)
            lower_m, upper_m = adjacent_decimals(margin_dec)
            lower_02, upper_02 = adjacent_decimals(exact_decimal(room_02))
            self.assertEqual(row["lowest_power_scheme"], calc["choice"])
            self.assertEqual(row["S0_decimal_N"], exact_decimal(calc["s0"]))
            self.assertEqual(parse_fraction(row["S0_N"]), calc["s0"])
            self.assertEqual(row["P_lighter_decimal_W"], exact_decimal(calc["power_l"]))
            self.assertEqual(parse_fraction(row["P_lighter_W"]), calc["power_l"])
            self.assertEqual(row["P_lower_drag_decimal_W"], exact_decimal(calc["power_d"]))
            self.assertEqual(parse_fraction(row["P_lower_drag_W"]), calc["power_d"])
            self.assertEqual(row["D_decimal_W"], exact_decimal(calc["gap"]))
            self.assertEqual(parse_fraction(row["D_W"]), calc["gap"])
            self.assertEqual(row["fixed_density_open_eS_decimal_N"], margin_dec)
            self.assertEqual(parse_fraction(row["fixed_density_open_eS_N"]), calc["margin"])
            self.assertEqual(row["fixed_density_adjacent_lower_decimal_N"], lower_m)
            self.assertEqual(row["fixed_density_adjacent_upper_decimal_N"], upper_m)
            self.assertEqual(parse_fraction(row["eRho_0_02_kg_m3"]), Fraction("0.02"))
            self.assertIs(row["eRho_0_02_inside_declared_range"], True)
            self.assertEqual(parse_fraction(row["eRho_0_02_open_eS_N"]), room_02)
            self.assertEqual(row["eRho_0_02_open_eS_decimal_N"], exact_decimal(room_02))
            self.assertEqual(row["eRho_0_02_adjacent_lower_decimal_N"], lower_02)
            self.assertEqual(row["eRho_0_02_adjacent_upper_decimal_N"], upper_02)
            self.assertEqual(parse_fraction(row["eRho_0_05_kg_m3"]), Fraction("0.05"))
            self.assertIs(row["eRho_0_05_inside_declared_range"], True)
            self.assertEqual(parse_fraction(row["eRho_0_05_arithmetic_remainder_N"]), room_05)
            self.assertEqual(row["eRho_0_05_arithmetic_remainder_decimal_N"], exact_decimal(room_05))
            touch = calc["margin"] / calc["coef"]
            inside = self.declared[0] <= self.rho0 - touch and self.rho0 + touch <= self.declared[1]
            self.assertEqual(parse_fraction(row["density_touch_eRho_kg_m3"]), touch)
            self.assertIs(row["density_touch_inside_declared_range"], inside)
            self.assertIs(row["density_touch_evaluated"], inside)
            if room_05 > 0:
                adm_dec = exact_decimal(room_05)
                lower_05, upper_05 = adjacent_decimals(adm_dec)
                self.assertEqual(row["eRho_0_05_rolling_bound_alone"], "open_below_admissible")
                self.assertEqual(parse_fraction(row["eRho_0_05_admissible_eS_N"]), room_05)
                self.assertEqual(row["eRho_0_05_admissible_eS_decimal_N"], adm_dec)
                self.assertEqual(row["eRho_0_05_adjacent_lower_decimal_N"], lower_05)
                self.assertEqual(row["eRho_0_05_adjacent_upper_decimal_N"], upper_05)
                filled = adm_dec
            else:
                self.assertLessEqual(room_05, 0)
                self.assertEqual(row["eRho_0_05_rolling_bound_alone"], "not_sufficient")
                self.assertIsNone(row["eRho_0_05_admissible_eS_N"])
                self.assertIsNone(row["eRho_0_05_admissible_eS_decimal_N"])
                self.assertIsNone(row["eRho_0_05_adjacent_lower_decimal_N"])
                self.assertIsNone(row["eRho_0_05_adjacent_upper_decimal_N"])
                filled = "无"
            self.assertEqual(
                cells,
                [
                    row["scenario_id"],
                    calc["choice"],
                    row["S0_decimal_N"],
                    row["P_lighter_decimal_W"],
                    row["P_lower_drag_decimal_W"],
                    row["D_decimal_W"],
                    margin_dec,
                    exact_decimal(room_02),
                    ABILITY[row["eRho_0_05_rolling_bound_alone"]],
                    filled,
                ],
            )
            for bound in (cells[6], cells[7], cells[9]):
                if bound == "无":
                    self.assertNotEqual(bound, "0")
                    continue
                self.assertGreater(Fraction(bound), 0)
                self.assertNotEqual(bound, "0.200842")
                self.assertNotEqual(bound, "0.571490")
            other_roll_d = calc["roll_l"] + calc["s0"]
            other_l = other_roll_d - calc["s0"]
            self.assertEqual(other_l, calc["roll_l"])
            doubled = calc["s0"] + calc["s0"]
            doubled_l, doubled_d = full_powers(
                calc["roll_l"], doubled, self.rho0, self.cda_l, self.cda_d, calc["speed"]
            )
            if row["scenario_id"] == "v60_rr10":
                self.assertEqual(lowest_scheme(doubled_l, doubled_d), "lighter")
                self.assertNotEqual(lowest_scheme(doubled_l, doubled_d), calc["choice"])

    def test_endpoints_equality_and_adjacent_powers(self) -> None:
        by_id = {row["scenario_id"]: row for row in self.new["rows"]}
        self.assertEqual(
            by_id["v60_rr10"]["fixed_density_open_eS_decimal_N"],
            "0.200841666666667483333333333333366",
        )
        self.assertEqual(
            by_id["v60_rr10"]["eRho_0_02_open_eS_decimal_N"],
            "0.1175083333333341366666666666666988",
        )
        self.assertEqual(
            by_id["v60_rr10"]["eRho_0_05_arithmetic_remainder_decimal_N"],
            "-0.007491666666665883333333333333302",
        )
        for row in self.new["rows"]:
            calc = self._calculated(row["scenario_id"])
            cases = [
                (Fraction(0), row["fixed_density_open_eS_decimal_N"], row["fixed_density_adjacent_lower_decimal_N"], row["fixed_density_adjacent_upper_decimal_N"]),
                (Fraction("0.02"), row["eRho_0_02_open_eS_decimal_N"], row["eRho_0_02_adjacent_lower_decimal_N"], row["eRho_0_02_adjacent_upper_decimal_N"]),
            ]
            if row["eRho_0_05_admissible_eS_decimal_N"] is not None:
                cases.append(
                    (
                        Fraction("0.05"),
                        row["eRho_0_05_admissible_eS_decimal_N"],
                        row["eRho_0_05_adjacent_lower_decimal_N"],
                        row["eRho_0_05_adjacent_upper_decimal_N"],
                    )
                )
            nominal_l, nominal_d = full_powers(
                calc["roll_l"], calc["s0"], self.rho0, self.cda_l, self.cda_d, calc["speed"]
            )
            self.assertEqual(lowest_scheme(nominal_l, nominal_d), row["lowest_power_scheme"])
            self.assertEqual(nominal_l, calc["power_l"])
            self.assertEqual(nominal_d, calc["power_d"])
            for e_rho, exact_dec, lower_dec, upper_dec in cases:
                exact = Fraction(exact_dec)
                lower = Fraction(lower_dec)
                upper = Fraction(upper_dec)
                self.assertLess(lower, exact)
                self.assertGreater(upper, exact)
                self.assertEqual(adjacent_decimals(exact_dec), (lower_dec, upper_dec))
                for half, expect in ((exact, "tie"), (lower, calc["choice"]), (upper, None)):
                    s_value, rho = self._adverse(calc, half, e_rho)
                    power_l, power_d = full_powers(
                        calc["roll_l"], s_value, rho, self.cda_l, self.cda_d, calc["speed"]
                    )
                    other_l = (calc["roll_l"] + calc["s0"]) - s_value
                    other_power_l = (other_l + Fraction(1, 2) * rho * self.cda_l * calc["speed"] ** 2) * calc["speed"]
                    other_power_d = (
                        (calc["roll_l"] + calc["s0"]) + Fraction(1, 2) * rho * self.cda_d * calc["speed"] ** 2
                    ) * calc["speed"]
                    self.assertEqual(power_l - power_d, other_power_l - other_power_d)
                    self.assertEqual(power_l - power_d, (Fraction(1, 2) * rho * self.delta_cda * calc["speed"] ** 2 - s_value) * calc["speed"])
                    found = lowest_scheme(power_l, power_d)
                    if expect == "tie":
                        self.assertEqual(power_l, power_d)
                        self.assertEqual(found, "tie")
                        self.assertNotEqual(found, row["lowest_power_scheme"])
                        self.assertIs(self._keeps(calc, half, e_rho), False)
                    elif expect == calc["choice"]:
                        self.assertNotEqual(power_l, power_d)
                        self.assertEqual(found, row["lowest_power_scheme"])
                        self.assertIs(self._keeps(calc, half, e_rho), True)
                    else:
                        self.assertNotEqual(power_l, power_d)
                        self.assertNotEqual(found, row["lowest_power_scheme"])
                        self.assertIs(self._keeps(calc, half, e_rho), False)
                self.assertEqual({float(lower), float(exact), float(upper)}, {float(exact)})
                self.assertFalse(float(upper) > float(exact))
        v60 = self._calculated("v60_rr10")
        upper = Fraction(by_id["v60_rr10"]["eRho_0_02_adjacent_upper_decimal_N"])
        e_rho = Fraction("0.02")
        adverse_s, adverse_rho = self._adverse(v60, upper, e_rho)
        adverse_l, adverse_d = full_powers(
            v60["roll_l"], adverse_s, adverse_rho, self.cda_l, self.cda_d, v60["speed"]
        )
        high_s, high_rho = v60["s0"] + upper, self.rho0 + e_rho
        low_s, low_rho = v60["s0"] - upper, self.rho0 - e_rho
        high_l, high_d = full_powers(v60["roll_l"], high_s, high_rho, self.cda_l, self.cda_d, v60["speed"])
        low_l, low_d = full_powers(v60["roll_l"], low_s, low_rho, self.cda_l, self.cda_d, v60["speed"])
        self.assertNotEqual(lowest_scheme(adverse_l, adverse_d), "lower_drag")
        self.assertEqual(lowest_scheme(high_l, high_d), "lower_drag")
        self.assertEqual(lowest_scheme(low_l, low_d), "lower_drag")
        declared_l, declared_d = full_powers(
            v60["roll_l"], v60["s0"], Fraction(1), self.cda_l, self.cda_d, v60["speed"]
        )
        centered_l, centered_d = full_powers(
            v60["roll_l"], v60["s0"], self.rho0 - e_rho, self.cda_l, self.cda_d, v60["speed"]
        )
        self.assertEqual(lowest_scheme(declared_l, declared_d), "lighter")
        self.assertEqual(lowest_scheme(centered_l, centered_d), "lower_drag")

    def test_rounding_zero_allowance_and_unclipped_density(self) -> None:
        by_id = {row["scenario_id"]: row for row in self.new["rows"]}
        v60_low = self._calculated("v60_rr10")
        v60_high = self._calculated("v60_rr12")
        shown_margin = Decimal(by_id["v60_rr10"]["fixed_density_open_eS_decimal_N"]).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        shown_room = Decimal(by_id["v60_rr12"]["eRho_0_05_admissible_eS_decimal_N"]).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        self.assertEqual(shown_margin, Decimal("0.200842"))
        self.assertEqual(shown_room, Decimal("0.571490"))
        self.assertGreater(Fraction(shown_margin), v60_low["margin"])
        self.assertGreater(Fraction(shown_room), parse_fraction(by_id["v60_rr12"]["eRho_0_05_admissible_eS_N"]))
        self.assertIs(self._keeps(v60_low, v60_low["margin"], Fraction(0)), False)
        self.assertIs(self._keeps(v60_low, Fraction(shown_margin), Fraction(0)), False)
        self.assertLess(v60_low["margin"], Fraction(shown_margin))
        room = parse_fraction(by_id["v60_rr12"]["eRho_0_05_admissible_eS_N"])
        self.assertIs(self._keeps(v60_high, room, Fraction("0.05")), False)
        self.assertLess(room, Fraction(shown_room))
        self.assertIs(self._keeps(v60_low, Fraction(0), Fraction("0.05")), False)
        self.assertEqual(by_id["v60_rr10"]["eRho_0_05_rolling_bound_alone"], "not_sufficient")
        self.assertIsNone(by_id["v60_rr10"]["eRho_0_05_admissible_eS_N"])
        touch = parse_fraction(by_id["v60_rr10"]["density_touch_eRho_kg_m3"])
        touch_l, touch_d = full_powers(
            v60_low["roll_l"], v60_low["s0"], self.rho0 - touch, self.cda_l, self.cda_d, v60_low["speed"]
        )
        self.assertEqual(touch_l, touch_d)
        self.assertIs(self._keeps(v60_low, Fraction(0), touch), False)
        display_l, display_d = full_powers(
            v60_low["roll_l"],
            v60_low["s0"],
            self.rho0 - Fraction("0.048202"),
            self.cda_l,
            self.cda_d,
            v60_low["speed"],
        )
        self.assertNotEqual(display_l, display_d)
        for scenario_id in ("v60_rr12", "v100_rr10", "v100_rr12"):
            row = by_id[scenario_id]
            self.assertIs(row["density_touch_evaluated"], False)
            calc = self._calculated(scenario_id)
            half = parse_fraction(row["density_touch_eRho_kg_m3"])
            self.assertTrue(self.rho0 - half < self.declared[0] or self.rho0 + half > self.declared[1])
            self.assertIsNone(self._keeps(calc, Fraction(0), half))
        v100 = self._calculated("v100_rr10")
        outside = Fraction("0.08")
        clipped = self.declared[1] - self.rho0
        self.assertEqual(clipped, Fraction("0.075"))
        self.assertGreater(self.rho0 + outside, self.declared[1])
        self.assertIsNone(self._keeps(v100, Fraction(0), outside))
        self.assertIs(self._keeps(v100, Fraction(0), clipped), True)
        self.assertNotEqual(v100["margin"] - v100["coef"] * outside, v100["margin"] - v100["coef"] * clipped)
        rejected = {(item["scenario_id"], item["decimal"]) for item in self.new["rejected_rounded_displays"]}
        self.assertEqual(
            rejected,
            {
                ("v60_rr10", "0.200842"),
                ("v60_rr12", "0.571490"),
                ("v60_rr10", "0"),
                ("v60_rr10", "0.048202"),
            },
        )

    def test_newline_channels_and_native_subprocess(self) -> None:
        logical = self.logical
        self.assertIsNotNone(logical)
        assert logical is not None
        crlf = logical.replace(b"\n", b"\r\n")
        crcrlf = crlf.replace(b"\n", b"\r\n")
        self.assertNotIn(b"\r\r", crlf)
        self.assertIn(b"\r\r\n", crcrlf)
        self.assertEqual(crcrlf.count(b"\r\r\n"), logical.count(b"\n"))
        self.assertEqual(canonical_lf_bytes(logical), logical)
        self.assertEqual(canonical_lf_bytes(crlf), logical)
        self.assertIsNone(canonical_lf_bytes(crcrlf))
        mixed = crlf.replace(b"\r\n", b"\n", 1)
        self.assertIsNone(canonical_lf_bytes(mixed))
        self.assertIsNone(canonical_lf_bytes(b"\xef\xbb\xbf" + logical))
        self.assertIsNone(canonical_lf_bytes(logical[:-1]))
        sample = b"0.200841666666667483333333333333366\r\r\n"
        self.assertEqual(io.BytesIO(sample).read(), sample)
        self.assertIsNone(canonical_lf_bytes(sample))
        as_text = sample.decode("utf-8")
        collapsed = io.StringIO(as_text, newline=None).read()
        preserved = io.StringIO(as_text, newline="").read()
        self.assertEqual(collapsed, "0.200841666666667483333333333333366\n\n")
        self.assertEqual(preserved, as_text)
        self.assertNotEqual(collapsed, preserved)
        with io.TextIOWrapper(io.BytesIO(sample), encoding="utf-8", newline=None) as wrapper:
            wrapped = wrapper.read()
        with io.TextIOWrapper(io.BytesIO(sample), encoding="utf-8", newline="") as wrapper:
            wrapped_kept = wrapper.read()
        self.assertEqual(wrapped, collapsed)
        self.assertEqual(wrapped_kept, as_text)
        self.assertIsNone(canonical_lf_bytes(sample))
        with tempfile.TemporaryDirectory(prefix="rd72-g137-bytes-") as tmp:
            temp = Path(tmp)
            self.assertFalse((temp / ".git").exists())
            self.assertFalse(temp.resolve().is_relative_to(ROOT.resolve()))
            for name, payload, accepted in (
                ("reference.lf", logical, True),
                ("reference.crlf", crlf, True),
                ("reference.crcrlf", crcrlf, False),
                ("reference.mixed", mixed, False),
            ):
                dest = temp / name
                dest.write_bytes(payload)
                seen = dest.read_bytes()
                self.assertEqual(seen, payload)
                view = canonical_lf_bytes(seen)
                if accepted:
                    self.assertEqual(view, logical)
                    self.assertIn(HEADING, view.decode("utf-8"))
                else:
                    self.assertIsNone(view)
            pilot = PILOT.read_bytes()
            pilot_crlf = pilot.replace(b"\n", b"\r\n")
            pilot_crcrlf = pilot_crlf.replace(b"\n", b"\r\n")
            self.assertEqual(canonical_lf_bytes(pilot_crlf), pilot)
            self.assertNotEqual(pilot_crlf, git_blob(f"{PARENT}:tools/qa/rd72/pilot.json"))
            self.assertIsNone(canonical_lf_bytes(pilot_crcrlf))
        decimal = by_decimal = self.new["rows"][0]["fixed_density_open_eS_decimal_N"]
        raw = subprocess.run(
            [sys.executable, "-c", "import sys; print(sys.argv[1])", decimal],
            capture_output=True,
            cwd=ROOT,
        )
        text = subprocess.run(
            [sys.executable, "-c", "import sys; print(sys.argv[1])", decimal],
            capture_output=True,
            cwd=ROOT,
            text=True,
            encoding="utf-8",
        )
        expected_raw = decimal.encode("ascii") + os.linesep.encode("ascii")
        self.assertEqual(raw.returncode, 0)
        self.assertEqual(text.returncode, 0)
        self.assertEqual(raw.stderr, b"")
        self.assertEqual(text.stderr, "")
        self.assertEqual(raw.stdout, expected_raw)
        self.assertEqual(text.stdout, decimal + "\n")
        self.assertFalse(raw.stdout.endswith(b"\r\r\n"))
        binary = subprocess.run(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
            input=decimal.encode("ascii") + b"\r\r\n",
            capture_output=True,
            cwd=ROOT,
        )
        self.assertEqual(binary.returncode, 0)
        self.assertEqual(binary.stderr, b"")
        self.assertEqual(binary.stdout, decimal.encode("ascii") + b"\r\r\n")
        self.assertIsNone(canonical_lf_bytes(binary.stdout))
        self.assertNotEqual(binary.stdout, expected_raw)
        for ending in (b"\n", b"\r\n"):
            image = decimal.encode("ascii") + ending
            proc = subprocess.run(
                [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
                input=image,
                capture_output=True,
                cwd=ROOT,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, b"")
            self.assertEqual(proc.stdout, image)
            self.assertEqual(canonical_lf_bytes(image + image), decimal.encode("ascii") + b"\n" + decimal.encode("ascii") + b"\n")
            self.assertEqual(proc.stdout == expected_raw, ending == os.linesep.encode("ascii"))
        self.assertEqual(by_decimal, "0.200841666666667483333333333333366")


if __name__ == "__main__":
    unittest.main()
