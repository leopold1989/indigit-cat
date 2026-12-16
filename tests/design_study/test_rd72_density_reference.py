"""Density and shared-Crr decision table for the public RD72 pilot.

Stdlib only. Reads this tree's pilot.json decimal tokens and the condition
table in INTERVAL.md. Each vehicle's rolling and aero power is computed with
fractions. Expected values do not come from the interval or candidate solvers.
"""

from __future__ import annotations

import json
import unittest
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PILOT_PATH = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
INTERVAL_PATH = ROOT / "tools" / "qa" / "rd72" / "INTERVAL.md"
G = Fraction("9.80665")
DISPLAY_STEP = Fraction(1, 1_000_000)
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
HEADING = "## 选型适用：密度与共同滚阻"
DATA_HEADER = ("代码", "速度 m/s", "共同 Crr", "空气密度 kg/m³", "D 显示 W", "优选", "位置")
ENTRY_HEADER = ("入口", "滚阻", "密度", "命令")


def q6(value: Fraction) -> str:
    number = Decimal(value.numerator) / Decimal(value.denominator)
    shown = number.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    return format(shown, "f")


def signed_q6(value: Fraction) -> str:
    if value == 0:
        return "0"
    text = q6(value)
    if value > 0:
        return "+" + text
    return text


def preference(gap: Fraction) -> str:
    if gap > 0:
        return "lower_drag"
    if gap < 0:
        return "lighter"
    return "tie"


def load_tokens(text: str) -> dict:
    return json.loads(text, parse_float=str, parse_int=str)


def _resolved(baseline: dict, candidate: dict, name: str) -> str:
    if name in candidate["overrides"]:
        return candidate["overrides"][name]["value"]
    return baseline[name]["value"]


def vehicle_powers(mass: Fraction, cda: Fraction, crr: Fraction, rho: Fraction, speed: Fraction) -> tuple[Fraction, Fraction]:
    rolling = crr * mass * G * speed
    aero = Fraction(1, 2) * rho * cda * speed ** 3
    return rolling, aero


def gap_from_vehicles(
    mass_l: Fraction,
    cda_l: Fraction,
    mass_d: Fraction,
    cda_d: Fraction,
    crr: Fraction,
    rho: Fraction,
    speed: Fraction,
) -> tuple[Fraction, Fraction, Fraction, Fraction, Fraction]:
    roll_l, aero_l = vehicle_powers(mass_l, cda_l, crr, rho, speed)
    roll_d, aero_d = vehicle_powers(mass_d, cda_d, crr, rho, speed)
    return roll_l, aero_l, roll_d, aero_d, (roll_l + aero_l) - (roll_d + aero_d)


def rho_tie(crr: Fraction, speed: Fraction, delta_mass: Fraction, delta_cda: Fraction) -> Fraction:
    return (crr * delta_mass * G) / (Fraction(1, 2) * delta_cda * speed ** 2)


def crr_tie(rho: Fraction, speed: Fraction, delta_mass: Fraction, delta_cda: Fraction) -> Fraction:
    return (Fraction(1, 2) * rho * delta_cda * speed ** 2) / (delta_mass * G)


def section_text(markdown: str) -> str:
    body = markdown.replace("\r\n", "\n").replace("\r", "\n")
    start = body.find(HEADING)
    if start < 0:
        raise AssertionError("missing density section")
    rest = body[start + len(HEADING):]
    nxt = rest.find("\n## ")
    return rest if nxt < 0 else rest[:nxt]


def parse_tables(section: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    current: list[list[str]] | None = None
    for raw in section.split("\n"):
        line = raw.strip()
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if current is None:
                current = []
            if cells and all(cell and set(cell) <= set("-: ") for cell in cells):
                continue
            current.append(cells)
        elif current:
            tables.append(current)
            current = None
    if current:
        tables.append(current)
    return tables


def table_by_header(tables: list[list[list[str]]], header: tuple[str, ...]) -> list[dict[str, str]]:
    found = [table for table in tables if tuple(table[0]) == header]
    if len(found) != 1:
        raise AssertionError(f"expected one table {header[0]}, found {len(found)}")
    rows = []
    for cells in found[0][1:]:
        if len(cells) != len(header):
            raise AssertionError(f"row width {len(cells)} != {len(header)}: {cells}")
        rows.append(dict(zip(header, cells)))
    return rows


def study_from_pilot(payload: dict) -> dict:
    baseline = payload["baseline"]
    candidates = {item["id"]: item for item in payload["candidates"]}
    lighter = candidates["lighter"]
    lower = candidates["lower_drag"]
    mass_l = Fraction(_resolved(baseline, lighter, "mass-kg"))
    mass_d = Fraction(_resolved(baseline, lower, "mass-kg"))
    cda_l = Fraction(_resolved(baseline, lighter, "drag-area-m2"))
    cda_d = Fraction(_resolved(baseline, lower, "drag-area-m2"))
    groups: dict[str, dict] = {}
    for scenario in payload["scenarios"]:
        speed = scenario["overrides"]["initial-speed"]["value"]
        crr = scenario["overrides"]["rolling-coefficient"]["value"]
        prefix = scenario["id"].split("_", 1)[0]
        bucket = groups.setdefault(speed, {"prefix": prefix, "crrs": {}})
        if bucket["prefix"] != prefix:
            raise AssertionError(f"speed {speed} has two labels")
        if crr in bucket["crrs"]:
            raise AssertionError(f"duplicate crr at {speed}")
        bucket["crrs"][crr] = scenario["id"]
    return {
        "rho_nom": baseline["air-density-kg-m3"]["value"],
        "rho_lo": baseline["air-density-kg-m3"]["range"][0],
        "rho_hi": baseline["air-density-kg-m3"]["range"][1],
        "crr_declared": tuple(baseline["rolling-coefficient"]["range"]),
        "mass_l": mass_l,
        "mass_d": mass_d,
        "cda_l": cda_l,
        "cda_d": cda_d,
        "mass_l_text": _resolved(baseline, lighter, "mass-kg"),
        "mass_d_text": _resolved(baseline, lower, "mass-kg"),
        "cda_l_text": _resolved(baseline, lighter, "drag-area-m2"),
        "cda_d_text": _resolved(baseline, lower, "drag-area-m2"),
        "groups": groups,
        "scenario_ids": [scenario["id"] for scenario in payload["scenarios"]],
    }


def _gap(study: dict, crr: Fraction, rho: Fraction, speed: Fraction) -> Fraction:
    return gap_from_vehicles(
        study["mass_l"], study["cda_l"], study["mass_d"], study["cda_d"], crr, rho, speed,
    )[4]


class DensityDecisionReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_text = PILOT_PATH.read_text(encoding="utf-8")
        cls.interval_text = INTERVAL_PATH.read_text(encoding="utf-8")
        cls.payload = load_tokens(cls.pilot_text)
        cls.study = study_from_pilot(cls.payload)
        cls.section = section_text(cls.interval_text)
        tables = parse_tables(cls.section)
        cls.data_rows = table_by_header(tables, DATA_HEADER)
        cls.entry_rows = table_by_header(tables, ENTRY_HEADER)
        cls.by_code = {row["代码"]: row for row in cls.data_rows}

    def _speed_token(self, prefix: str) -> str:
        matches = [token for token, bucket in self.study["groups"].items() if bucket["prefix"] == prefix]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def _crr_tokens(self, speed_token: str) -> tuple[str, str]:
        pairs = sorted(self.study["groups"][speed_token]["crrs"], key=Fraction)
        self.assertEqual(len(pairs), 2)
        return pairs[0], pairs[1]

    def _components(self, crr: Fraction, rho: Fraction, speed: Fraction):
        return gap_from_vehicles(
            self.study["mass_l"], self.study["cda_l"], self.study["mass_d"], self.study["cda_d"],
            crr, rho, speed,
        )

    def test_pilot_literals_and_shared_vehicle(self) -> None:
        study = self.study
        self.assertEqual(study["mass_l_text"], "1550")
        self.assertEqual(study["mass_d_text"], "1600")
        self.assertEqual(study["cda_l_text"], "0.65")
        self.assertEqual(study["cda_d_text"], "0.62")
        self.assertEqual(study["mass_d"] - study["mass_l"], 50)
        self.assertEqual(study["cda_l"] - study["cda_d"], Fraction("0.03"))
        self.assertEqual(study["rho_nom"], "1.225")
        self.assertEqual((study["rho_lo"], study["rho_hi"]), ("1", "1.3"))
        self.assertEqual(study["crr_declared"], ("0", "0.02"))
        self.assertEqual(len(study["groups"]), 2)
        self.assertEqual(set(study["scenario_ids"]), {"v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12"})
        for scenario_id in study["scenario_ids"]:
            self.assertIn(scenario_id, self.section)
        slow = self._speed_token("v60")
        fast = self._speed_token("v100")
        self.assertEqual(slow, "16.666666666666668")
        self.assertEqual(fast, "27.77777777777778")
        self.assertNotEqual(Fraction(slow), Fraction(60) / Fraction("3.6"))
        self.assertNotEqual(Fraction(fast), Fraction(100) / Fraction("3.6"))
        self.assertEqual(self._crr_tokens(slow), ("0.01", "0.012"))
        self.assertEqual(self._crr_tokens(fast), ("0.01", "0.012"))
        self.assertIn(STUDY_IDENTITY, self.interval_text)
        self.assertIn("D = P_lighter−P_lower_drag", self.section)
        self.assertIn("unit = W", self.section)
        self.assertIn("9.80665", self.section)
        self.assertIn("0.000001", self.section)
        self.assertIn("ROUND_HALF_UP", self.section)
        self.assertIn("不写入研究配置", self.section)
        self.assertIn("现有命令不提供动态密度扫描", self.section)

    def test_condition_table_matches_per_vehicle_powers(self) -> None:
        study = self.study
        delta_mass = study["mass_d"] - study["mass_l"]
        delta_cda = study["cda_l"] - study["cda_d"]
        rho_lo, rho_hi = Fraction(study["rho_lo"]), Fraction(study["rho_hi"])
        rho_nom = Fraction(study["rho_nom"])
        problems: list[str] = []
        seen: set[str] = set()

        def expect(code: str, speed: str, crr: str, rho: str, gap_text: str, choice: str, place: str) -> None:
            if code in seen:
                problems.append(f"duplicate:{code}")
            seen.add(code)
            row = self.by_code.get(code)
            if row is None:
                problems.append(f"missing:{code}")
                return
            got = (
                row["速度 m/s"], row["共同 Crr"], row["空气密度 kg/m³"],
                row["D 显示 W"], row["优选"], row["位置"],
            )
            want = (speed, crr, rho, gap_text, choice, place)
            if got != want:
                problems.append(f"{code}:{got}!={want}")

        for speed_token, bucket in study["groups"].items():
            prefix = bucket["prefix"]
            crr_lo, crr_hi = self._crr_tokens(speed_token)
            speed = Fraction(speed_token)
            for label, crr_token in (("低", crr_lo), ("高", crr_hi)):
                crr = Fraction(crr_token)
                roll_l, aero_l, roll_d, aero_d, gap = self._components(crr, rho_nom, speed)
                self.assertGreater(roll_l, 0)
                self.assertGreater(roll_d, 0)
                self.assertGreater(aero_l, 0)
                self.assertGreater(aero_d, 0)
                closed = Fraction(1, 2) * rho_nom * delta_cda * speed ** 3 - crr * delta_mass * G * speed
                self.assertEqual(gap, closed)
                expect(
                    f"名义-{prefix}-{label}", speed_token, crr_token, study["rho_nom"],
                    signed_q6(gap), preference(gap), "名义",
                )
                star = rho_tie(crr, speed, delta_mass, delta_cda)
                self.assertEqual(_gap(study, crr, star, speed), 0)
                inside = rho_lo <= star <= rho_hi
                expect(
                    f"持平-{prefix}-{label}", speed_token, crr_token, q6(star),
                    "0", "tie", "界内" if inside else "域外",
                )
            low_corner = _gap(study, Fraction(crr_hi), rho_lo, speed)
            high_corner = _gap(study, Fraction(crr_lo), rho_hi, speed)
            expect(
                f"下角-{prefix}", speed_token, crr_hi, study["rho_lo"],
                signed_q6(low_corner), preference(low_corner), "界内",
            )
            expect(
                f"上角-{prefix}", speed_token, crr_lo, study["rho_hi"],
                signed_q6(high_corner), preference(high_corner), "界内",
            )
            corners = [
                _gap(study, Fraction(crr), rho, speed)
                for crr in (Fraction(crr_lo), Fraction(crr_hi))
                for rho in (rho_lo, rho_hi)
            ]
            self.assertEqual(min(corners), low_corner)
            self.assertEqual(max(corners), high_corner)

        reversal = []
        stable = []
        for speed_token in study["groups"]:
            crr_lo, crr_hi = self._crr_tokens(speed_token)
            speed = Fraction(speed_token)
            low_corner = _gap(study, Fraction(crr_hi), rho_lo, speed)
            high_corner = _gap(study, Fraction(crr_lo), rho_hi, speed)
            if preference(low_corner) != preference(high_corner):
                reversal.append(speed_token)
            else:
                stable.append(speed_token)
        self.assertEqual(len(reversal), 1)
        self.assertEqual(len(stable), 1)
        rev_speed, hold_speed = reversal[0], stable[0]
        flip_crr = None
        for crr_token in self._crr_tokens(rev_speed):
            left = _gap(study, Fraction(crr_token), rho_lo, Fraction(rev_speed))
            right = _gap(study, Fraction(crr_token), rho_hi, Fraction(rev_speed))
            if preference(left) != preference(right):
                self.assertIsNone(flip_crr)
                flip_crr = crr_token
                expect("翻转低", rev_speed, crr_token, study["rho_lo"], signed_q6(left), preference(left), "界内")
                expect("翻转高", rev_speed, crr_token, study["rho_hi"], signed_q6(right), preference(right), "界内")
        self.assertIsNotNone(flip_crr)
        hold_left = _gap(study, Fraction(flip_crr), rho_lo, Fraction(hold_speed))
        hold_right = _gap(study, Fraction(flip_crr), rho_hi, Fraction(hold_speed))
        self.assertEqual(preference(hold_left), preference(hold_right))
        self.assertNotEqual(preference(hold_left), "tie")
        expect("稳定低", hold_speed, flip_crr, study["rho_lo"], signed_q6(hold_left), preference(hold_left), "界内")
        expect("稳定高", hold_speed, flip_crr, study["rho_hi"], signed_q6(hold_right), preference(hold_right), "界内")
        for label, rho_token in (("低", study["rho_lo"]), ("高", study["rho_hi"])):
            rho = Fraction(rho_token)
            critical = crr_tie(rho, Fraction(rev_speed), delta_mass, delta_cda)
            self.assertEqual(_gap(study, critical, rho, Fraction(rev_speed)), 0)
            expect("只知Crr-" + label, rev_speed, q6(critical), rho_token, "0", "tie", "临界")

        extra = sorted(set(self.by_code) - seen)
        missing = sorted(seen - set(self.by_code))
        if extra:
            problems.append("extra:" + ",".join(extra))
        if missing:
            problems.append("missing_seen:" + ",".join(missing))
        self.assertEqual(problems, [], problems)
        self.assertEqual(len(self.data_rows), len(seen))

    def test_one_known_input_cannot_decide_inside_the_open_interval(self) -> None:
        study = self.study
        delta_mass = study["mass_d"] - study["mass_l"]
        delta_cda = study["cda_l"] - study["cda_d"]
        rho_lo, rho_hi = Fraction(study["rho_lo"]), Fraction(study["rho_hi"])
        rev = self._speed_token("v60")
        hold = self._speed_token("v100")
        crr_lo, crr_hi = (Fraction(token) for token in self._crr_tokens(rev))
        crr_at_lo = crr_tie(rho_lo, Fraction(rev), delta_mass, delta_cda)
        crr_at_hi = crr_tie(rho_hi, Fraction(rev), delta_mass, delta_cda)
        self.assertLess(crr_at_lo, crr_lo)
        self.assertLess(crr_lo, crr_at_hi)
        self.assertLess(crr_at_hi, crr_hi)
        self.assertNotEqual(preference(_gap(study, crr_lo, rho_lo, Fraction(rev))), preference(_gap(study, crr_lo, rho_hi, Fraction(rev))))
        self.assertEqual(preference(_gap(study, crr_hi, rho_lo, Fraction(rev))), "lighter")
        self.assertEqual(preference(_gap(study, crr_hi, rho_hi, Fraction(rev))), "lighter")
        rho_at_lo = rho_tie(crr_lo, Fraction(rev), delta_mass, delta_cda)
        rho_at_hi = rho_tie(crr_hi, Fraction(rev), delta_mass, delta_cda)
        self.assertLess(rho_lo, rho_at_lo)
        self.assertLess(rho_at_lo, rho_hi)
        self.assertGreater(rho_at_hi, rho_hi)
        self.assertEqual(preference(_gap(study, crr_lo, rho_lo, Fraction(rev))), "lighter")
        self.assertEqual(preference(_gap(study, crr_hi, rho_lo, Fraction(rev))), "lighter")
        self.assertNotEqual(
            preference(_gap(study, crr_lo, rho_hi, Fraction(rev))),
            preference(_gap(study, crr_hi, rho_hi, Fraction(rev))),
        )
        for crr_token in self._crr_tokens(hold):
            star = rho_tie(Fraction(crr_token), Fraction(hold), delta_mass, delta_cda)
            self.assertLess(star, rho_lo)
            self.assertEqual(preference(_gap(study, Fraction(crr_token), rho_lo, Fraction(hold))), "lower_drag")
            self.assertEqual(preference(_gap(study, Fraction(crr_token), rho_hi, Fraction(hold))), "lower_drag")
        declared_lo, declared_hi = (Fraction(token) for token in study["crr_declared"])
        nominal_fast = crr_tie(Fraction(study["rho_nom"]), Fraction(hold), delta_mass, delta_cda)
        self.assertTrue(nominal_fast > declared_hi or nominal_fast < declared_lo)

    def test_display_rounding_is_not_equality_and_both_sides_differ(self) -> None:
        study = self.study
        delta_mass = study["mass_d"] - study["mass_l"]
        delta_cda = study["cda_l"] - study["cda_d"]
        speed = Fraction(self._speed_token("v60"))
        crr = Fraction("0.01")
        rho = Fraction(study["rho_nom"])
        exact_rho = rho_tie(crr, speed, delta_mass, delta_cda)
        exact_crr = crr_tie(rho, speed, delta_mass, delta_cda)
        self.assertEqual(_gap(study, crr, exact_rho, speed), 0)
        self.assertEqual(_gap(study, exact_crr, rho, speed), 0)
        eps = Fraction(1, 10 ** 18)
        self.assertEqual(preference(_gap(study, exact_crr - eps, rho, speed)), "lower_drag")
        self.assertEqual(preference(_gap(study, exact_crr + eps, rho, speed)), "lighter")
        self.assertEqual(preference(_gap(study, crr, exact_rho - eps, speed)), "lighter")
        self.assertEqual(preference(_gap(study, crr, exact_rho + eps, speed)), "lower_drag")
        for exact, kind in ((exact_rho, "rho"), (exact_crr, "crr")):
            shown = Fraction(q6(exact))
            self.assertNotEqual(shown, exact)
            self.assertLessEqual(abs(exact - shown) * 2, DISPLAY_STEP)
            if exact < shown:
                left, right = shown - DISPLAY_STEP, shown
            else:
                left, right = shown, shown + DISPLAY_STEP
            if kind == "rho":
                gap_left = _gap(study, crr, left, speed)
                gap_right = _gap(study, crr, right, speed)
            else:
                gap_left = _gap(study, left, rho, speed)
                gap_right = _gap(study, right, rho, speed)
            self.assertLess(left, exact)
            self.assertGreater(right, exact)
            self.assertNotEqual(gap_left, 0)
            self.assertNotEqual(gap_right, 0)
            self.assertNotEqual(preference(gap_left), preference(gap_right))

    def test_double_counted_rolling_is_not_the_table(self) -> None:
        study = self.study
        delta_mass = study["mass_d"] - study["mass_l"]
        rho = Fraction(study["rho_nom"])
        flips = []
        for speed_token, bucket in study["groups"].items():
            speed = Fraction(speed_token)
            for crr_token, scenario_id in bucket["crrs"].items():
                crr = Fraction(crr_token)
                roll_l, aero_l, roll_d, aero_d, gap = self._components(crr, rho, speed)
                self.assertEqual(gap, (roll_l + aero_l) - (roll_d + aero_d))
                wrong = gap - crr * delta_mass * G * speed
                self.assertNotEqual(wrong, gap)
                self.assertLess(wrong, gap)
                if preference(wrong) != preference(gap):
                    flips.append(scenario_id)
        self.assertEqual(flips, ["v60_rr10"])
        self.assertEqual(preference(_gap(study, Fraction("0.01"), rho, Fraction(self._speed_token("v60")))), "lower_drag")

    def test_three_entries_keep_nominal_density_and_do_not_scan(self) -> None:
        self.assertEqual([row["入口"] for row in self.entry_rows], ["共同区间", "独立偏移", "本节对照"])
        shared, independent, note = self.entry_rows
        self.assertIn("--crr-min", shared["滚阻"])
        self.assertIn("--crr-max", shared["滚阻"])
        self.assertIn("--candidate-crr-bound", independent["滚阻"])
        self.assertIn("0.01", note["滚阻"])
        self.assertIn("0.012", note["滚阻"])
        self.assertIn("1.225", shared["密度"])
        self.assertIn("1.225", independent["密度"])
        self.assertIn("1", note["密度"])
        self.assertIn("1.3", note["密度"])
        for row in self.entry_rows:
            self.assertEqual(row["命令"], "不扫描密度")
        self.assertIn("`unvalidated`", self.interval_text)


if __name__ == "__main__":
    unittest.main()
