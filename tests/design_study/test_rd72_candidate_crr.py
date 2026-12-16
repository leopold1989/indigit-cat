"""RD72-G85: independent Crr margins from resistance × speed, without golden watts."""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.design_study.schema import Model
from tools.qa import rd72_candidate_crr as candidate_crr
from tools.qa.rd72_candidate_crr import candidate_sensitivity
from tools.qa.rd72_interval_math import (
    G,
    REL_CROSS,
    REL_STRICT,
    REL_TIE,
    REL_TOUCH,
    preferred,
)

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
STANDARD_G = Fraction("9.80665")
PROBE_SMALL = Fraction("0.00001")
PROBE_EDGE = Fraction("0.008")
TINY = Fraction(1, 10**12)
UNDERFLOW = Fraction(1, 10**330)
TOUCH_EPS = Fraction(1, 10**18)


def binary_fraction(value) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise AssertionError(f"unexpected pilot value {value!r}")
    if isinstance(value, float):
        return Fraction(str(value))
    return Fraction(value)


def gap_relation(lo: Fraction, hi: Fraction) -> str:
    if lo == hi == 0:
        return REL_TIE
    if hi < 0 or lo > 0:
        return REL_STRICT
    if lo < 0 < hi:
        return REL_CROSS
    if lo == 0 or hi == 0:
        return REL_TOUCH
    raise AssertionError("gap interval is not one of the four relations")


@dataclass(frozen=True)
class Oracle:
    scenario_id: str
    speed: Fraction
    crr: Fraction
    rho: Fraction
    m_l: Fraction
    m_d: Fraction
    cda_l: Fraction
    cda_d: Fraction
    lighter_case_id: str
    lower_drag_case_id: str

    def power(self, crr: Fraction, mass: Fraction, cda: Fraction) -> Fraction:
        force = crr * mass * STANDARD_G + Fraction(1, 2) * self.rho * cda * self.speed * self.speed
        return force * self.speed

    @property
    def gap(self) -> Fraction:
        return self.power(self.crr, self.m_l, self.cda_l) - self.power(self.crr, self.m_d, self.cda_d)

    def spread(self, bound: Fraction) -> Fraction:
        return self.speed * STANDARD_G * (self.m_l + self.m_d) * bound

    def b_star(self) -> Fraction:
        gap = self.gap
        if gap == 0:
            return Fraction(0)
        return abs(gap) / (self.speed * STANDARD_G * (self.m_l + self.m_d))

    def lighter_tie(self) -> Fraction:
        return self.crr - self.gap / (self.speed * STANDARD_G * self.m_l)

    def drag_tie(self) -> Fraction:
        return self.crr + self.gap / (self.speed * STANDARD_G * self.m_d)

    def common_tie(self) -> Fraction:
        return self.crr - self.gap / (self.speed * STANDARD_G * (self.m_l - self.m_d))


def oracles(definition, plan) -> dict[str, Oracle]:
    cases = {(case.candidate_id, case.scenario_id): case for case in plan.cases}
    found = {}
    for scenario in definition.scenarios:
        light, drag = cases["lighter", scenario.id], cases["lower_drag", scenario.id]
        light_options, drag_options = dict(light.options), dict(drag.options)
        found[scenario.id] = Oracle(
            scenario.id,
            binary_fraction(light_options["initial-speed"]),
            binary_fraction(light_options["rolling-coefficient"]),
            binary_fraction(light_options["air-density-kg-m3"]),
            binary_fraction(light_options["mass-kg"]),
            binary_fraction(drag_options["mass-kg"]),
            binary_fraction(light_options["drag-area-m2"]),
            binary_fraction(drag_options["drag-area-m2"]),
            light.case_id,
            drag.case_id,
        )
    return found


def declared_range(definition) -> tuple[Fraction, Fraction]:
    rolling = next(item for item in definition.baseline if item.name == "rolling-coefficient")
    return binary_fraction(rolling.range[0]), binary_fraction(rolling.range[1])


def with_crr(definition, plan, scenario_id: str, crr: Fraction):
    scenarios = []
    for scenario in definition.scenarios:
        if scenario.id != scenario_id:
            scenarios.append(scenario)
            continue
        overrides = tuple(
            replace(item, value=crr) if item.name == "rolling-coefficient" else item
            for item in scenario.overrides
        )
        scenarios.append(replace(scenario, overrides=overrides))
    cases = []
    for case in plan.cases:
        if case.scenario_id != scenario_id or case.candidate_id not in {"lighter", "lower_drag"}:
            cases.append(case)
            continue
        options = dict(case.options)
        options["rolling-coefficient"] = crr
        cases.append(replace(case, options=tuple(sorted(options.items()))))
    return replace(definition, scenarios=tuple(scenarios)), replace(plan, cases=tuple(cases))


def rows_by_id(result) -> dict[str, dict]:
    return {row["scenario_id"]: row for row in result["scenarios"]}


class PilotSensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = load_definition(PILOT)
        cls.plan = make_plan(cls.definition)
        cls.oracle = oracles(cls.definition, cls.plan)
        cls.lo, cls.hi = declared_range(cls.definition)
        cls.zero = candidate_sensitivity(cls.definition, cls.plan, Fraction(0))
        cls.small = candidate_sensitivity(cls.definition, cls.plan, PROBE_SMALL)
        cls.edge = candidate_sensitivity(cls.definition, cls.plan, PROBE_EDGE)

    def test_contract_identity_and_exact_standard_gravity(self):
        self.assertEqual(STANDARD_G, G)
        self.assertEqual(len(self.definition.scenarios), 4)
        self.assertEqual(len(self.oracle), 4)
        for result, bound in ((self.zero, Fraction(0)), (self.small, PROBE_SMALL), (self.edge, PROBE_EDGE)):
            self.assertEqual(result["schema"], "rd72-candidate-crr-sensitivity-1")
            self.assertEqual(result["study_identity"], self.definition.study_identity)
            self.assertEqual(result["study_identity"], candidate_crr.EXPECTED_STUDY_IDENTITY)
            self.assertEqual(result["bound"], float(bound))
            self.assertEqual(result["source"], "assumed")
            self.assertEqual(result["scientific_validation"], "unvalidated")
            self.assertEqual(result["invocations_started"], 0)
            self.assertEqual(result["results"], "unknown")
            self.assertEqual(result["constants"]["gravity_mps2"], float(STANDARD_G))
            encoded = json.dumps(result, allow_nan=False, sort_keys=True)
            self.assertEqual(encoded, json.dumps(json.loads(encoded), allow_nan=False, sort_keys=True))
        ordered = sorted(self.oracle.values(), key=lambda item: (item.speed, item.crr, item.scenario_id))
        self.assertEqual([row["scenario_id"] for row in self.zero["scenarios"]], [item.scenario_id for item in ordered])
        self.assertFalse(hasattr(candidate_crr, "main"))

    def test_resistance_corners_masses_and_signs(self):
        required = {
            "scenario_id", "case_ids", "speed_m_s", "nominal_crr", "nominal_gap_W", "min_gap_W",
            "max_gap_W", "tie_extra_lighter_N", "lighter_only_tie_crr", "lower_drag_only_tie_crr",
            "common_tie_crr", "common_tie_in_range", "independent_tie_bound", "nominal_preferred",
            "relation", "lighter_only_tie_in_range", "lower_drag_only_tie_in_range",
            "lighter_only_tie_range_relation", "lower_drag_only_tie_range_relation",
            "common_tie_range_relation", "independent_tie_in_range",
        }
        for result, bound in ((self.zero, Fraction(0)), (self.small, PROBE_SMALL), (self.edge, PROBE_EDGE)):
            reported = rows_by_id(result)
            for scenario_id, oracle in self.oracle.items():
                row = reported[scenario_id]
                self.assertTrue(required <= row.keys())
                gap = oracle.gap
                spread = oracle.spread(bound)
                corners = []
                for e_l in (-bound, bound):
                    for e_d in (-bound, bound):
                        corners.append((
                            e_l, e_d,
                            oracle.power(oracle.crr + e_l, oracle.m_l, oracle.cda_l)
                            - oracle.power(oracle.crr + e_d, oracle.m_d, oracle.cda_d),
                        ))
                self.assertEqual(min(item[2] for item in corners), gap - spread)
                self.assertEqual(max(item[2] for item in corners), gap + spread)
                if bound > 0:
                    self.assertEqual([item[:2] for item in corners if item[2] == gap - spread], [(-bound, bound)])
                    self.assertEqual([item[:2] for item in corners if item[2] == gap + spread], [(bound, -bound)])
                    common_hi = oracle.power(oracle.crr + bound, oracle.m_l, oracle.cda_l) - oracle.power(
                        oracle.crr + bound, oracle.m_d, oracle.cda_d)
                    self.assertEqual(common_hi - gap, oracle.speed * STANDARD_G * (oracle.m_l - oracle.m_d) * bound)
                    self.assertGreater(spread, abs(common_hi - gap))
                    lighter_only = oracle.power(oracle.crr + bound, oracle.m_l, oracle.cda_l) - oracle.power(
                        oracle.crr, oracle.m_d, oracle.cda_d)
                    drag_only = oracle.power(oracle.crr, oracle.m_l, oracle.cda_l) - oracle.power(
                        oracle.crr + bound, oracle.m_d, oracle.cda_d)
                    self.assertGreater(lighter_only, gap - spread)
                    self.assertLess(lighter_only, gap + spread)
                    self.assertGreater(drag_only, gap - spread)
                    self.assertLess(drag_only, gap + spread)
                self.assertEqual(oracle.power(oracle.lighter_tie(), oracle.m_l, oracle.cda_l)
                                 - oracle.power(oracle.crr, oracle.m_d, oracle.cda_d), 0)
                self.assertEqual(oracle.power(oracle.crr, oracle.m_l, oracle.cda_l)
                                 - oracle.power(oracle.drag_tie(), oracle.m_d, oracle.cda_d), 0)
                self.assertEqual(oracle.power(oracle.common_tie(), oracle.m_l, oracle.cda_l)
                                 - oracle.power(oracle.common_tie(), oracle.m_d, oracle.cda_d), 0)
                self.assertEqual(row["case_ids"], {
                    "lighter": oracle.lighter_case_id, "lower_drag": oracle.lower_drag_case_id,
                })
                self.assertEqual(row["speed_m_s"], float(oracle.speed))
                self.assertEqual(row["nominal_crr"], float(oracle.crr))
                self.assertEqual(row["lighter_mass_kg"], float(oracle.m_l))
                self.assertEqual(row["lower_drag_mass_kg"], float(oracle.m_d))
                self.assertNotEqual(oracle.m_l, oracle.m_d - oracle.m_l)
                self.assertNotEqual(oracle.m_d, oracle.m_d - oracle.m_l)
                self.assertEqual(row["nominal_gap_W"], float(gap))
                self.assertEqual(row["min_gap_W"], float(gap - spread))
                self.assertEqual(row["max_gap_W"], float(gap + spread))
                self.assertEqual(row["tie_extra_lighter_N"], float(-gap / oracle.speed))
                self.assertEqual(row["lighter_only_tie_crr"], float(oracle.lighter_tie()))
                self.assertEqual(row["lower_drag_only_tie_crr"], float(oracle.drag_tie()))
                self.assertEqual(row["common_tie_crr"], float(oracle.common_tie()))
                self.assertEqual(row["independent_tie_bound"], float(oracle.b_star()))
                self.assertEqual(row["nominal_preferred"], "lower_drag" if gap > 0 else "lighter" if gap < 0 else "tie")
                self.assertEqual(row["nominal_preferred"], preferred(oracle.crr, oracle.speed, oracle.rho))
                self.assertEqual((row["tie_extra_lighter_N"] > 0) - (row["tie_extra_lighter_N"] < 0),
                                 (gap < 0) - (gap > 0))
                self.assertEqual(row["relation"], gap_relation(gap - spread, gap + spread))
                for value, key in (
                    (oracle.lighter_tie(), "lighter_only_tie"),
                    (oracle.drag_tie(), "lower_drag_only_tie"),
                    (oracle.common_tie(), "common_tie"),
                ):
                    inside = self.lo <= value <= self.hi
                    self.assertEqual(row[key + "_in_range"], inside)
                    self.assertEqual(row[key + "_range_relation"], _range_text(value, self.lo, self.hi))
                self.assertEqual(
                    row["independent_tie_in_range"],
                    self.lo <= oracle.crr - oracle.b_star() and oracle.crr + oracle.b_star() <= self.hi,
                )
                self.assertEqual(row["perturbed_crr_min"], float(oracle.crr - bound))
                self.assertEqual(row["perturbed_crr_max"], float(oracle.crr + bound))

    def test_v60_rr10_is_the_only_probe_crossing_and_v100_common_mode_stays_outside(self):
        stars = {scenario_id: oracle.b_star() for scenario_id, oracle in self.oracle.items()}
        self.assertEqual(min(stars, key=stars.get), "v60_rr10")
        self.assertLess(stars["v60_rr10"], PROBE_SMALL)
        self.assertTrue(all(stars[scenario_id] > PROBE_SMALL for scenario_id in stars if scenario_id != "v60_rr10"))
        small = rows_by_id(self.small)
        self.assertEqual(small["v60_rr10"]["relation"], REL_CROSS)
        for scenario_id in stars:
            if scenario_id != "v60_rr10":
                self.assertEqual(small[scenario_id]["relation"], REL_STRICT)
        zero = rows_by_id(self.zero)
        for row in zero.values():
            self.assertEqual(row["relation"], REL_STRICT)
            self.assertEqual(row["min_gap_W"], row["max_gap_W"])
        v60 = [self.oracle[name].common_tie() for name in ("v60_rr10", "v60_rr12")]
        v100 = [self.oracle[name].common_tie() for name in ("v100_rr10", "v100_rr12")]
        self.assertEqual(v60[0], v60[1])
        self.assertEqual(v100[0], v100[1])
        self.assertNotEqual(v60[0], v100[0])
        self.assertTrue(self.lo < v60[0] < self.hi)
        self.assertGreater(v100[0], self.hi)
        edge = rows_by_id(self.edge)
        for name in ("v100_rr10", "v100_rr12"):
            row = edge[name]
            self.assertFalse(row["common_tie_in_range"])
            self.assertEqual(row["common_tie_range_relation"], "above_declared_range")
            self.assertTrue(row["independent_tie_in_range"])
            self.assertGreater(stars[name], 0)
            self.assertLess(stars[name], min(self.oracle[name].crr - self.lo, self.hi - self.oracle[name].crr))
            self.assertEqual(row["relation"], REL_CROSS)
        self.assertTrue(edge["v60_rr10"]["common_tie_in_range"])
        self.assertTrue(edge["v60_rr12"]["common_tie_in_range"])

    def test_exact_independent_bound_touches_and_neighbors_do_not_use_display_equality(self):
        oracle = self.oracle["v60_rr10"]
        b_star = oracle.b_star()
        self.assertGreater(b_star, TOUCH_EPS)
        self.assertLess(b_star + TOUCH_EPS, min(oracle.crr - self.lo, self.hi - oracle.crr))
        expected = {}
        for delta in (-TOUCH_EPS, Fraction(0), TOUCH_EPS):
            bound = b_star + delta
            spread = oracle.spread(bound)
            expected[bound] = gap_relation(oracle.gap - spread, oracle.gap + spread)
        self.assertEqual(
            [expected[b_star + delta] for delta in (-TOUCH_EPS, Fraction(0), TOUCH_EPS)],
            [REL_STRICT, REL_TOUCH, REL_CROSS],
        )
        for bound, relation in expected.items():
            row = rows_by_id(candidate_sensitivity(self.definition, self.plan, bound))["v60_rr10"]
            self.assertEqual(row["relation"], relation)
            self.assertEqual(row["independent_tie_bound"], float(b_star))

    def test_closed_declared_edge_is_kept_and_the_next_rational_is_not_truncated(self):
        slack = min(min(oracle.crr - self.lo, self.hi - oracle.crr) for oracle in self.oracle.values())
        self.assertGreater(slack, 0)
        self.assertLessEqual(PROBE_EDGE, slack)
        on_edge = rows_by_id(candidate_sensitivity(self.definition, self.plan, slack))
        self.assertTrue(any(
            oracle.crr + slack == self.hi and on_edge[oracle.scenario_id]["perturbed_crr_max"] == float(self.hi)
            for oracle in self.oracle.values()
        ))
        for oracle in self.oracle.values():
            self.assertEqual(
                on_edge[oracle.scenario_id]["max_gap_W"],
                float(oracle.gap + oracle.spread(slack)),
            )
        over = slack + Fraction(1, 10**9)
        offenders = [
            oracle.scenario_id for oracle in self.oracle.values()
            if oracle.crr - over < self.lo or oracle.crr + over > self.hi
        ]
        with self.assertRaises(StudyError) as caught:
            candidate_sensitivity(self.definition, self.plan, over)
        self.assertEqual(caught.exception.code, ErrorCode.DOMAIN)
        self.assertIn("not truncated", caught.exception.reason)
        for scenario_id in offenders:
            self.assertIn(scenario_id, caught.exception.reason)
        for scenario_id in self.oracle:
            if scenario_id not in offenders:
                self.assertNotIn(scenario_id, caught.exception.reason)

    def test_read_only_and_deterministic_without_reopening_the_pilot(self):
        before = PILOT.read_bytes()
        with patch("tools.design_study.definition.load_definition", side_effect=AssertionError("reopened")), \
                patch("tools.design_study.planning.make_plan", side_effect=AssertionError("replanned")), \
                patch("subprocess.Popen", side_effect=AssertionError("process")):
            again = candidate_sensitivity(self.definition, self.plan, Fraction(0))
        self.assertEqual(again, self.zero)
        self.assertEqual(PILOT.read_bytes(), before)


class RejectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = load_definition(PILOT)
        cls.plan = make_plan(cls.definition)

    def test_bool_negative_and_non_fraction_bounds(self):
        self.assertEqual(candidate_sensitivity(self.definition, self.plan, Fraction(0))["bound"], 0.0)
        for bound in (True, False, 0, -1, 0.0, "0", Fraction(-1, 1000)):
            with self.subTest(bound=bound):
                with self.assertRaises(ValueError):
                    candidate_sensitivity(self.definition, self.plan, bound)

    def test_paths_json_and_wrong_identity_are_rejected(self):
        for definition, plan in (
            (PILOT, self.plan),
            (self.definition, "tools/qa/rd72/pilot.json"),
            ({"study_identity": candidate_crr.EXPECTED_STUDY_IDENTITY}, self.plan),
            (self.definition, []),
        ):
            with self.subTest(definition=type(definition).__name__, plan=type(plan).__name__):
                with self.assertRaises(ValueError):
                    candidate_sensitivity(definition, plan, Fraction(0))
        forged = "0" * 64
        with self.assertRaisesRegex(StudyError, "frozen pilot"):
            candidate_sensitivity(
                replace(self.definition, study_identity=forged),
                replace(self.plan, study_identity=forged),
                Fraction(0),
            )
        with self.assertRaisesRegex(StudyError, "study_identity differ"):
            candidate_sensitivity(self.definition, replace(self.plan, study_identity=forged), Fraction(0))

    def test_drifted_case_unit_model_and_duplicate_fail(self):
        definition, plan = self.definition, self.plan
        with self.assertRaisesRegex(StudyError, "legacy coast"):
            candidate_sensitivity(replace(definition, model=Model.EXTENDED), plan, Fraction(0))
        baseline = tuple(
            replace(item, unit="lb") if item.name == "mass-kg" else item for item in definition.baseline
        )
        with self.assertRaisesRegex(StudyError, "expected SI unit kg"):
            candidate_sensitivity(replace(definition, baseline=baseline), plan, Fraction(0))
        cases = list(plan.cases)
        lighter = next(index for index, case in enumerate(cases) if case.candidate_id == "lighter")
        windy = dict(cases[lighter].options)
        windy["wind"] = 1.0
        cases[lighter] = replace(cases[lighter], options=tuple(sorted(windy.items())))
        with self.assertRaisesRegex(StudyError, "requires zero"):
            candidate_sensitivity(definition, replace(plan, cases=tuple(cases)), Fraction(0))
        shifted = dict(plan.cases[lighter].options)
        shifted["mass-kg"] = binary_fraction(shifted["mass-kg"]) - 1
        replaced = list(plan.cases)
        replaced[lighter] = replace(plan.cases[lighter], options=tuple(sorted(shifted.items())))
        with self.assertRaisesRegex(StudyError, "differs from the frozen definition"):
            candidate_sensitivity(definition, replace(plan, cases=tuple(replaced)), Fraction(0))
        with self.assertRaisesRegex(StudyError, "duplicate case"):
            candidate_sensitivity(definition, replace(plan, cases=plan.cases + (plan.cases[0],)), Fraction(0))
        kept = tuple(case for case in plan.cases if (case.candidate_id, case.scenario_id) != ("lighter", "v60_rr10"))
        with self.assertRaisesRegex(StudyError, "lighter and lower_drag"):
            candidate_sensitivity(definition, replace(plan, cases=kept), Fraction(0))


class ExactTieTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = load_definition(PILOT)
        cls.plan = make_plan(cls.definition)
        cls.oracle = oracles(cls.definition, cls.plan)["v60_rr10"]
        cls.lo, cls.hi = declared_range(cls.definition)

    def _at(self, crr: Fraction, bound: Fraction):
        definition, plan = with_crr(self.definition, self.plan, "v60_rr10", crr)
        row = rows_by_id(candidate_sensitivity(definition, plan, bound))["v60_rr10"]
        oracle = oracles(definition, plan)["v60_rr10"]
        return row, oracle

    def test_exact_shared_tie_and_rational_neighbors_ignore_rounded_gaps(self):
        c_star = (
            Fraction(1, 2) * self.oracle.rho * self.oracle.speed ** 2 * (self.oracle.cda_d - self.oracle.cda_l)
        ) / (STANDARD_G * (self.oracle.m_l - self.oracle.m_d))
        self.assertEqual(
            self.oracle.power(c_star, self.oracle.m_l, self.oracle.cda_l)
            - self.oracle.power(c_star, self.oracle.m_d, self.oracle.cda_d),
            0,
        )
        self.assertTrue(self.lo < c_star < self.hi)
        tied, tied_oracle = self._at(c_star, Fraction(0))
        self.assertEqual(tied_oracle.gap, 0)
        self.assertEqual(tied["nominal_preferred"], "tie")
        self.assertEqual(tied["relation"], REL_TIE)
        self.assertEqual(tied["nominal_gap_W"], 0.0)
        self.assertEqual(tied["min_gap_W"], tied["max_gap_W"])
        self.assertEqual(tied["independent_tie_bound"], 0.0)
        self.assertEqual(tied["tie_extra_lighter_N"], 0.0)
        opened, _ = self._at(c_star, Fraction(1, 10**6))
        self.assertEqual(opened["relation"], REL_CROSS)
        self.assertNotEqual(opened["relation"], REL_TIE)
        for sign, name in ((1, "lighter"), (-1, "lower_drag")):
            crr = c_star + sign * TINY
            row, oracle = self._at(crr, Fraction(0))
            self.assertNotEqual(oracle.gap, 0)
            self.assertNotEqual(float(oracle.gap), 0.0)
            self.assertEqual(round(row["nominal_gap_W"], 6), 0.0)
            self.assertEqual(row["nominal_preferred"], name)
            self.assertEqual(row["relation"], REL_STRICT)
            self.assertNotEqual(row["relation"], REL_TIE)
        collapsed, collapsed_oracle = self._at(c_star + UNDERFLOW, Fraction(0))
        self.assertLess(collapsed_oracle.gap, 0)
        self.assertEqual(collapsed["nominal_gap_W"], 0.0)
        self.assertEqual(collapsed["nominal_preferred"], "lighter")
        self.assertEqual(collapsed["relation"], REL_STRICT)

    def test_each_intersection_reports_inside_boundary_and_outside(self):
        aero = Fraction(1, 2) * self.oracle.rho * (self.oracle.cda_l - self.oracle.cda_d) * self.oracle.speed ** 3
        on_zero = aero / (self.oracle.m_d * STANDARD_G * self.oracle.speed)
        self.assertTrue(self.lo < on_zero < self.hi)
        row, oracle = self._at(on_zero, Fraction(0))
        self.assertEqual(oracle.lighter_tie(), self.lo)
        self.assertTrue(row["lighter_only_tie_in_range"])
        self.assertEqual(row["lighter_only_tie_range_relation"], "on_declared_boundary")
        below = on_zero - Fraction(1, 10**6) * self.oracle.m_l / self.oracle.m_d
        row, oracle = self._at(below, Fraction(0))
        self.assertLess(oracle.lighter_tie(), self.lo)
        self.assertFalse(row["lighter_only_tie_in_range"])
        self.assertEqual(row["lighter_only_tie_range_relation"], "below_declared_range")
        self.assertEqual(row["common_tie_in_range"], self.lo <= oracle.common_tie() <= self.hi)
        self.assertEqual(row["independent_tie_in_range"], self.lo <= oracle.crr - oracle.b_star() <= self.hi
                         and self.lo <= oracle.crr + oracle.b_star() <= self.hi)


def _range_text(value: Fraction, lo: Fraction, hi: Fraction) -> str:
    if value < lo:
        return "below_declared_range"
    if value > hi:
        return "above_declared_range"
    if value == lo or value == hi:
        return "on_declared_boundary"
    return "inside_declared_range"


if __name__ == "__main__":
    unittest.main()
