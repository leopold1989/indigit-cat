"""RD72-G121: shared target density and paired rolling force, from pilot decimals."""

from __future__ import annotations

import hashlib
import inspect
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_interval_math import (
    G,
    REL_CROSS,
    REL_STRICT,
    REL_TIE,
    REL_TOUCH,
    REL_UNKNOWN,
    bind_study,
    classify_interval,
    saving_drag,
)
from tools.qa.rd72_paired_force import (
    PairedDensityRejected,
    PairedForceRejected,
    paired_density,
    paired_force,
)
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, load_pilot

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
GRAVITY = Fraction("9.80665")
NEAR = Fraction(1, 10**60)
LABEL_SPEED = Fraction(5, 18)


def _digits(text: str) -> dict:
    return json.loads(text, parse_float=Fraction, parse_int=Fraction)


def _resolved(document: dict, candidate_id: str, name: str) -> Fraction:
    value = document["baseline"][name]["value"]
    for candidate in document["candidates"]:
        if candidate["id"] == candidate_id and name in candidate["overrides"]:
            value = candidate["overrides"][name]["value"]
    if not isinstance(value, Fraction):
        raise AssertionError(name)
    return value


class VehiclePair:
    def __init__(self, document: dict, scenario: dict):
        self.scenario_id = scenario["id"]
        self.speed = scenario["overrides"]["initial-speed"]["value"]
        self.crr = scenario["overrides"]["rolling-coefficient"]["value"]
        self.rho = document["baseline"]["air-density-kg-m3"]["value"]
        self.declared = tuple(document["baseline"]["air-density-kg-m3"]["range"])
        self.mass_l = _resolved(document, "lighter", "mass-kg")
        self.mass_d = _resolved(document, "lower_drag", "mass-kg")
        self.cda_l = _resolved(document, "lighter", "drag-area-m2")
        self.cda_d = _resolved(document, "lower_drag", "drag-area-m2")
        self.wind = document["baseline"]["wind"]["value"]
        self.grade = document["baseline"]["road-grade"]["value"]
        self.throttle = document["baseline"]["throttle"]["value"]
        self.brake = document["baseline"]["brake"]["value"]
        for item in (
            self.speed, self.crr, self.rho, self.mass_l, self.mass_d, self.cda_l, self.cda_d,
            self.declared[0], self.declared[1],
        ):
            if not isinstance(item, Fraction):
                raise AssertionError("pilot decimal was not kept")

    def aero(self, cda: Fraction, rho: Fraction | None = None) -> Fraction:
        if rho is None:
            rho = self.rho
        return Fraction(1, 2) * rho * cda * self.speed * self.speed

    def rolling(self, mass: Fraction) -> Fraction:
        return self.crr * mass * GRAVITY

    def total_power(self, mass: Fraction, cda: Fraction, rho: Fraction) -> Fraction:
        return (self.rolling(mass) + self.aero(cda, rho)) * self.speed

    def power_gap(self, rho: Fraction, s_value: Fraction) -> Fraction:
        aero_gap = self.aero(self.cda_l, rho) - self.aero(self.cda_d, rho)
        return aero_gap * self.speed - self.speed * s_value

    @property
    def nominal_s(self) -> Fraction:
        return self.rolling(self.mass_d) - self.rolling(self.mass_l)

    def nominal_gap_at(self, rho: Fraction) -> Fraction:
        return self.total_power(self.mass_l, self.cda_l, rho) - self.total_power(self.mass_d, self.cda_d, rho)

    @property
    def critical(self) -> Fraction:
        return self.aero(self.cda_l) - self.aero(self.cda_d)

    def label_speed(self) -> Fraction | None:
        head = self.scenario_id.split("_", 1)[0]
        if len(head) > 1 and head[0] == "v" and head[1:].isdigit():
            return Fraction(int(head[1:])) * LABEL_SPEED
        return None


def _pairs() -> list[VehiclePair]:
    document = _digits(PILOT.read_text(encoding="utf-8"))
    return [VehiclePair(document, scenario) for scenario in document["scenarios"]]


def _silent(testcase: unittest.TestCase, caught: PairedDensityRejected, *needles: str) -> None:
    testcase.assertIsNone(caught.__cause__)
    testcase.assertTrue(caught.__suppress_context__)
    visible = str(caught) + repr(caught.args)
    for needle in needles:
        testcase.assertNotIn(needle, visible)
        testcase.assertNotIn(needle, caught.classification)


def _choice(gap: Fraction) -> str:
    if gap > 0:
        return "lower_drag"
    if gap < 0:
        return "lighter"
    return "tie"


class PairedDensityDecisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = _pairs()
        cls.by_id = {item.scenario_id: item for item in cls.pairs}
        cls.declared_lo = cls.pairs[0].declared[0]
        cls.declared_hi = cls.pairs[0].declared[1]

    def test_literals_and_four_scenarios_at_density_ends(self):
        self.assertEqual(G, GRAVITY)
        self.assertEqual(len(self.pairs), 4)
        self.assertLess(self.declared_lo, self.pairs[0].rho)
        self.assertLess(self.pairs[0].rho, self.declared_hi)
        self.assertGreater(self.declared_lo, 0)
        for pair in self.pairs:
            self.assertNotEqual(pair.speed, pair.label_speed())
            self.assertEqual(pair.cda_l - pair.cda_d, Fraction("0.03"))
            self.assertEqual(pair.nominal_s, (pair.mass_d - pair.mass_l) * pair.crr * GRAVITY)
            for rho in (pair.rho, self.declared_lo, self.declared_hi):
                self.assertEqual(pair.nominal_gap_at(rho), pair.power_gap(rho, pair.nominal_s))
                result = paired_density(
                    PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s,
                    rho_lower=rho, rho_upper=rho,
                )
                gap = pair.nominal_gap_at(rho)
                self.assertIsInstance(result["d_interval_W"]["lower"], Fraction)
                self.assertEqual(result["d_interval_W"]["lower"], gap)
                self.assertEqual(result["d_interval_W"]["upper"], gap)
                self.assertEqual(result["d_interval_W"]["lower_corner"], "minimum_density_and_maximum_S")
                self.assertEqual(result["d_interval_W"]["upper_corner"], "maximum_density_and_minimum_S")
                self.assertEqual(result["selection"], _choice(gap))
                self.assertEqual(result["interval_relation"], classify_interval(gap, gap, Fraction(0)))
                self.assertEqual(result["critical_S_N"]["at_rho_lower"], pair.aero(pair.cda_l, rho) - pair.aero(pair.cda_d, rho))
                self.assertEqual(result["critical_S_N"]["at_rho_upper"], result["critical_S_N"]["at_rho_lower"])
                self.assertEqual(result["speed_m_s"], pair.speed)
                self.assertEqual(result["speed_basis"], "pilot_initial_speed_si")
                self.assertFalse(result["per_vehicle_density"])
                self.assertFalse(result["nominal_mass_term_added"])
                self.assertFalse(result["nominal_density_substituted"])
                self.assertFalse(result["declared_range_substituted"])
                self.assertFalse(result["measurement_verified"])
                self.assertFalse(result["authenticity_confirmed"])
                self.assertFalse(result["force_applied"])
                self.assertFalse(result["field_reversal_asserted"])
                self.assertEqual(result["scientific_validation"], "unvalidated")
                self.assertEqual(result["study_identity"], EXPECTED_IDENTITY)
                self.assertEqual(result["source_sha256"], EXPECTED_SHA256)
                self.assertEqual(result["source_sha256"], hashlib.sha256(PILOT.read_bytes()).hexdigest())
                self.assertEqual(result["coast_inputs"]["wind"], pair.wind)
                self.assertEqual(result["coast_inputs"]["road-grade"], pair.grade)
                self.assertEqual(result["coast_inputs"]["throttle"], pair.throttle)
                self.assertEqual(result["coast_inputs"]["brake"], pair.brake)
                self.assertEqual(pair.wind, Fraction(0))
                self.assertEqual(pair.grade, Fraction(0))
                self.assertEqual(pair.throttle, Fraction(0))
                self.assertEqual(pair.brake, Fraction(0))
                self.assertEqual(result["frozen_nominal_rho_kg_m3"], pair.rho)
                self.assertEqual(result["declared_density_kg_m3"]["lower"], self.declared_lo)
                self.assertEqual(result["declared_density_kg_m3"]["upper"], self.declared_hi)
                self.assertEqual(result["declared_density_kg_m3"]["role"], "acceptance_limit")
                self.assertEqual(result["rho_source"], "operator_shared_target")
                if _choice(gap) in {"lower_drag", "lighter"}:
                    self.assertEqual(result["recommendation"], _choice(gap))
                else:
                    self.assertIsNone(result["recommendation"])
                self.assertNotIn(str(PILOT), _texts(result))
            spanned = paired_density(
                PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s,
                rho_lower=self.declared_lo, rho_upper=self.declared_hi,
            )
            self.assertEqual(spanned["d_interval_W"]["lower"], pair.nominal_gap_at(self.declared_lo))
            self.assertEqual(spanned["d_interval_W"]["upper"], pair.nominal_gap_at(self.declared_hi))
            per_side = (
                (pair.aero(pair.cda_l, self.declared_lo) - pair.aero(pair.cda_d, self.declared_hi)) * pair.speed
                - pair.speed * pair.nominal_s
            )
            self.assertNotEqual(per_side, spanned["d_interval_W"]["lower"])
            self.assertNotEqual(per_side, spanned["d_interval_W"]["upper"])
            self.assertEqual(spanned["supplements"], ())
            self.assertIn("one shared target density", spanned["applicability"])

    def test_same_density_degenerates_to_the_nominal_entry(self):
        samples = []
        for pair in self.pairs:
            samples.append((pair, pair.nominal_s, pair.nominal_s))
            samples.append((pair, Fraction(-3), Fraction(-1)))
            samples.append((pair, pair.critical, pair.critical))
            samples.append((pair, pair.critical - NEAR, pair.critical + NEAR))
            samples.append((pair, pair.critical, pair.critical + NEAR))
        for pair, lower, upper in samples:
            nominal = paired_force(PILOT, pair.scenario_id, lower, upper)
            shared = paired_density(
                PILOT, pair.scenario_id, lower, upper,
                rho_lower=pair.rho, rho_upper=pair.rho,
            )
            self.assertEqual(shared["d_interval_W"]["lower"], nominal["d_interval_W"]["lower"])
            self.assertEqual(shared["d_interval_W"]["upper"], nominal["d_interval_W"]["upper"])
            self.assertEqual(shared["d_interval_W"]["lower"], pair.power_gap(pair.rho, upper))
            self.assertEqual(shared["d_interval_W"]["upper"], pair.power_gap(pair.rho, lower))
            self.assertEqual(shared["interval_relation"], nominal["interval_relation"])
            self.assertEqual(shared["selection"], nominal["selection"])
            self.assertEqual(shared["endpoint_choices"]["at_s_lower"]["D_W"], nominal["endpoint_choices"]["at_s_lower"]["D_W"])
            self.assertEqual(shared["endpoint_choices"]["at_s_upper"]["D_W"], nominal["endpoint_choices"]["at_s_upper"]["D_W"])
            self.assertEqual(shared["endpoint_choices"]["at_s_lower"]["choice"], nominal["endpoint_choices"]["at_s_lower"]["choice"])
            self.assertEqual(shared["critical_S_N"]["at_rho_lower"], nominal["critical_S_N"])
            self.assertEqual(shared["schema"], "rd72-paired-density-1")
            self.assertEqual(nominal["schema"], "rd72-paired-force-1")
            self.assertEqual(nominal["rho_source"], "frozen_pilot_nominal")
            if nominal["selection"] in {"lower_drag", "lighter"}:
                self.assertEqual(shared["recommendation"], nominal["selection"])
            else:
                self.assertIsNone(shared["recommendation"])
        point = self.by_id["v60_rr10"]
        low = paired_density(
            PILOT, point.scenario_id, point.nominal_s, point.nominal_s,
            rho_lower=self.declared_lo, rho_upper=self.declared_lo,
        )
        nominal = paired_force(PILOT, point.scenario_id, point.nominal_s, point.nominal_s)
        self.assertEqual(low["d_interval_W"]["lower"], point.power_gap(self.declared_lo, point.nominal_s))
        self.assertNotEqual(low["d_interval_W"]["lower"], nominal["d_interval_W"]["lower"])
        self.assertEqual(float(point.critical + NEAR), float(point.critical))
        nudged = paired_density(
            PILOT, point.scenario_id, point.critical + NEAR, point.critical + NEAR,
            rho_lower=point.rho, rho_upper=point.rho,
        )
        self.assertEqual(nudged["selection"], "lighter")
        self.assertEqual(nudged["d_interval_W"]["lower"], -point.speed * NEAR)
        self.assertNotEqual(nudged["d_interval_W"]["lower"], 0)

    def test_touch_tie_low_density_counterexample_and_negative_s(self):
        pair = self.by_id["v60_rr10"]
        low_force = pair.aero(pair.cda_l, self.declared_lo) - pair.aero(pair.cda_d, self.declared_lo)
        high_force = pair.aero(pair.cda_l, self.declared_hi) - pair.aero(pair.cda_d, self.declared_hi)
        self.assertLess(low_force, high_force)
        lower_touch = paired_density(
            PILOT, pair.scenario_id, low_force - Fraction(1), low_force,
            rho_lower=self.declared_lo, rho_upper=self.declared_hi,
        )
        self.assertEqual(lower_touch["d_interval_W"]["lower"], 0)
        self.assertGreater(lower_touch["d_interval_W"]["upper"], 0)
        self.assertEqual(lower_touch["interval_relation"], REL_TOUCH)
        self.assertEqual(lower_touch["touch_side"], "lower")
        self.assertIsNone(lower_touch["selection"])
        self.assertIsNone(lower_touch["recommendation"])
        upper_touch = paired_density(
            PILOT, pair.scenario_id, high_force, high_force + Fraction(1),
            rho_lower=self.declared_lo, rho_upper=self.declared_hi,
        )
        self.assertLess(upper_touch["d_interval_W"]["lower"], 0)
        self.assertEqual(upper_touch["d_interval_W"]["upper"], 0)
        self.assertEqual(upper_touch["interval_relation"], REL_TOUCH)
        self.assertEqual(upper_touch["touch_side"], "upper")
        self.assertIsNone(upper_touch["selection"])
        tied = paired_density(
            PILOT, pair.scenario_id, pair.critical, pair.critical,
            rho_lower=pair.rho, rho_upper=pair.rho,
        )
        self.assertEqual(tied["interval_relation"], REL_TIE)
        self.assertEqual(tied["selection"], "tie")
        self.assertIsNone(tied["recommendation"])
        self.assertIsNone(tied["touch_side"])
        self.assertEqual(tied["d_interval_W"]["lower"], 0)
        self.assertEqual(tied["d_interval_W"]["upper"], 0)
        nominal = paired_force(PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s)
        low = paired_density(
            PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s,
            rho_lower=self.declared_lo, rho_upper=self.declared_lo,
        )
        self.assertEqual(nominal["selection"], "lower_drag")
        self.assertGreater(nominal["d_interval_W"]["lower"], 0)
        self.assertEqual(low["selection"], "lighter")
        self.assertLess(low["d_interval_W"]["lower"], 0)
        self.assertEqual(low["d_interval_W"]["lower"], pair.nominal_gap_at(self.declared_lo))
        crossed = paired_density(
            PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s,
            rho_lower=self.declared_lo, rho_upper=self.declared_hi,
        )
        self.assertEqual(crossed["interval_relation"], REL_CROSS)
        self.assertIsNone(crossed["selection"])
        self.assertIsNone(crossed["recommendation"])
        self.assertFalse(crossed["field_reversal_asserted"])
        self.assertLess(crossed["d_interval_W"]["lower"], 0)
        self.assertGreater(crossed["d_interval_W"]["upper"], 0)
        self.assertNotEqual(crossed["interval_relation"], REL_TOUCH)
        self.assertNotEqual(crossed["interval_relation"], REL_TIE)
        negative = paired_density(
            PILOT, "v100_rr10", Fraction(-3), Fraction(-1),
            rho_lower=pair.rho, rho_upper=pair.rho,
        )
        self.assertLess(Fraction(-3), 0)
        self.assertEqual(negative["selection"], "lower_drag")
        self.assertEqual(negative["s_interval_N"]["lower"], Fraction(-3))
        self.assertEqual(
            negative["d_interval_W"]["lower"],
            self.by_id["v100_rr10"].power_gap(pair.rho, Fraction(-1)),
        )

    def test_rectangle_does_not_use_correlated_corners_or_add_crr(self):
        pair = self.by_id["v60_rr10"]
        low_force = pair.aero(pair.cda_l, self.declared_lo) - pair.aero(pair.cda_d, self.declared_lo)
        high_force = pair.aero(pair.cda_l, self.declared_hi) - pair.aero(pair.cda_d, self.declared_hi)
        s_lo = low_force - Fraction(1)
        s_hi = (low_force + high_force) / 2
        self.assertLess(s_lo, low_force)
        self.assertLess(low_force, s_hi)
        self.assertLess(s_hi, high_force)
        correlated_low = pair.power_gap(self.declared_lo, s_lo)
        correlated_high = pair.power_gap(self.declared_hi, s_hi)
        self.assertGreater(correlated_low, 0)
        self.assertGreater(correlated_high, 0)
        result = paired_density(
            PILOT, pair.scenario_id, s_lo, s_hi,
            rho_lower=self.declared_lo, rho_upper=self.declared_hi,
        )
        self.assertEqual(result["d_interval_W"]["lower"], pair.power_gap(self.declared_lo, s_hi))
        self.assertEqual(result["d_interval_W"]["upper"], pair.power_gap(self.declared_hi, s_lo))
        self.assertLess(result["d_interval_W"]["lower"], 0)
        self.assertGreater(result["d_interval_W"]["upper"], 0)
        self.assertNotEqual(result["d_interval_W"]["lower"], correlated_low)
        self.assertNotEqual(result["d_interval_W"]["upper"], correlated_high)
        self.assertEqual(result["interval_relation"], REL_CROSS)
        self.assertEqual(result["correlation"], "unknown")
        self.assertEqual(result["corner_reachability"], "unknown")
        self.assertEqual(result["d_interval_W"]["envelope"], "rectangle")
        self.assertFalse(result["field_reversal_asserted"])
        self.assertIsNone(result["recommendation"])
        corner_powers = {item["D_W"] for item in result["corners"]}
        self.assertIn(result["d_interval_W"]["lower"], corner_powers)
        self.assertIn(result["d_interval_W"]["upper"], corner_powers)
        self.assertEqual(min(corner_powers), result["d_interval_W"]["lower"])
        self.assertEqual(max(corner_powers), result["d_interval_W"]["upper"])
        flips = []
        for item in self.pairs:
            honest = paired_density(
                PILOT, item.scenario_id, item.nominal_s, item.nominal_s,
                rho_lower=item.rho, rho_upper=item.rho,
            )
            doubled_s = item.nominal_s + item.nominal_s
            doubled = paired_density(
                PILOT, item.scenario_id, doubled_s, doubled_s,
                rho_lower=item.rho, rho_upper=item.rho,
            )
            self.assertEqual(honest["d_interval_W"]["lower"], item.nominal_gap_at(item.rho))
            self.assertEqual(doubled["d_interval_W"]["lower"], item.power_gap(item.rho, doubled_s))
            self.assertFalse(honest["nominal_mass_term_added"])
            self.assertFalse(doubled["nominal_mass_term_added"])
            if honest["selection"] != doubled["selection"]:
                flips.append(item.scenario_id)
        self.assertTrue(flips)

    def test_same_speed_labels_and_boundary_density(self):
        left = self.by_id["v60_rr10"]
        right = self.by_id["v60_rr12"]
        supplied = Fraction(1)
        first = paired_density(
            PILOT, left.scenario_id, supplied, supplied,
            rho_lower=self.declared_lo, rho_upper=self.declared_hi,
        )
        second = paired_density(
            PILOT, right.scenario_id, supplied, supplied,
            rho_lower=self.declared_lo, rho_upper=self.declared_hi,
        )
        self.assertEqual(first["speed_m_s"], second["speed_m_s"])
        self.assertNotEqual(first["speed_m_s"], left.label_speed())
        self.assertEqual(first["d_interval_W"], second["d_interval_W"])
        self.assertEqual(first["selection"], second["selection"])
        self.assertNotEqual(
            first["nominal_crr_context"]["same_speed_labels"],
            second["nominal_crr_context"]["same_speed_labels"],
        )
        for result, pair in ((first, left), (second, right)):
            self.assertFalse(result["nominal_crr_context"]["absorbed_as_measurement"])
            labels = result["nominal_crr_context"]["same_speed_labels"]
            selected = [item for item in labels if item["selected"]]
            self.assertEqual(len(selected), 1)
            self.assertEqual(selected[0]["scenario_id"], pair.scenario_id)
            self.assertEqual(selected[0]["nominal_crr"], pair.crr)
            self.assertTrue(all(item["used_in_S"] is False for item in labels))
        bounded = paired_density(
            str(PILOT), left.scenario_id, "1", "1.300",
            rho_lower="1", rho_upper="1.300",
        )
        self.assertEqual(bounded["rho_interval_kg_m3"]["lower"], self.declared_lo)
        self.assertEqual(bounded["rho_interval_kg_m3"]["upper"], self.declared_hi)
        self.assertEqual(bounded["rho_interval_kg_m3"]["shared"], True)
        self.assertFalse(bounded["declared_range_substituted"])
        self.assertEqual(bounded["rho_source"], "operator_shared_target")
        self.assertEqual(bounded["d_interval_W"]["lower"], left.power_gap(self.declared_lo, Fraction("1.300")))
        self.assertEqual(bounded["d_interval_W"]["upper"], left.power_gap(self.declared_hi, Fraction(1)))
        integer = paired_density(
            PILOT, left.scenario_id, 0, 1,
            rho_lower=1, rho_upper=1,
        )
        self.assertEqual(integer["rho_interval_kg_m3"]["lower"], Fraction(1))
        self.assertEqual(integer["s_interval_N"]["upper"], Fraction(1))

    def test_missing_group_reports_supplements_and_does_not_default_density(self):
        before = PILOT.read_bytes()
        with (
            patch("tools.qa.rd72_paired_force.load_pilot", wraps=load_pilot) as loaded,
            patch("tools.qa.rd72_paired_force.saving_drag", wraps=saving_drag) as drag,
        ):
            both = paired_density(PILOT, "v100_rr12")
            rolling_only = paired_density(PILOT, "v100_rr12", Fraction(-2), Fraction(4))
            density_only = paired_density(
                PILOT, "v100_rr12",
                rho_lower=self.declared_lo, rho_upper=self.declared_hi,
            )
        self.assertEqual(loaded.call_count, 3)
        self.assertEqual(drag.call_count, 0)
        self.assertEqual(both["supplements"], ("rolling_difference_S", "shared_target_density"))
        self.assertEqual(both["interval_relation"], REL_UNKNOWN)
        self.assertIsNone(both["selection"])
        self.assertIsNone(both["recommendation"])
        self.assertIsNone(both["d_interval_W"])
        self.assertIsNone(both["rho_interval_kg_m3"])
        self.assertIsNone(both["s_interval_N"])
        self.assertIsNone(both["critical_S_N"])
        self.assertFalse(both["nominal_density_substituted"])
        self.assertFalse(both["declared_range_substituted"])
        self.assertEqual(both["declared_density_kg_m3"]["lower"], self.declared_lo)
        self.assertEqual(both["declared_density_kg_m3"]["upper"], self.declared_hi)
        self.assertFalse(both["bounds_supplied"])
        self.assertEqual(rolling_only["supplements"], ("shared_target_density",))
        self.assertEqual(rolling_only["s_interval_N"]["lower"], Fraction(-2))
        self.assertEqual(rolling_only["s_interval_N"]["upper"], Fraction(4))
        self.assertIsNone(rolling_only["rho_interval_kg_m3"])
        self.assertIsNone(rolling_only["d_interval_W"])
        self.assertIsNone(rolling_only["rho_source"])
        self.assertEqual(density_only["supplements"], ("rolling_difference_S",))
        self.assertEqual(density_only["rho_interval_kg_m3"]["lower"], self.declared_lo)
        self.assertEqual(density_only["rho_interval_kg_m3"]["upper"], self.declared_hi)
        self.assertEqual(density_only["rho_source"], "operator_shared_target")
        self.assertIsNone(density_only["d_interval_W"])
        self.assertIsNone(density_only["s_interval_N"])
        self.assertFalse(density_only["declared_range_substituted"])
        self.assertEqual(PILOT.read_bytes(), before)

    def test_nominal_entry_stays_nominal_and_one_snapshot(self):
        pair = self.by_id["v100_rr12"]
        signature = inspect.signature(paired_force)
        self.assertEqual(tuple(signature.parameters), ("pilot", "scenario_id", "s_lower", "s_upper"))
        density_signature = inspect.signature(paired_density)
        self.assertIs(density_signature.parameters["rho_lower"].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(density_signature.parameters["rho_upper"].kind, inspect.Parameter.KEYWORD_ONLY)
        opened: list[str] = []
        real_open = Path.open

        def spy(self, *args, **kwargs):
            opened.append(str(self))
            return real_open(self, *args, **kwargs)

        with patch.object(Path, "open", spy):
            with self.assertRaises(TypeError):
                paired_force(PILOT, pair.scenario_id, Fraction(1), Fraction(1), rho_lower=Fraction(1))
            self.assertEqual(opened, [])
        nominal = paired_force(PILOT, pair.scenario_id, Fraction(1), Fraction(2))
        self.assertEqual(nominal["rho_kg_m3"], pair.rho)
        self.assertEqual(nominal["rho_source"], "frozen_pilot_nominal")
        self.assertEqual(nominal["field_density"], "do_not_conclude_if_different")
        with (
            patch("tools.qa.rd72_paired_force.load_pilot", wraps=load_pilot) as loaded,
            patch("tools.qa.rd72_paired_force.make_plan", wraps=make_plan) as planned,
            patch("tools.qa.rd72_paired_force.bind_study", wraps=bind_study) as bound,
            patch("tools.qa.rd72_paired_force.saving_drag", wraps=saving_drag) as drag,
            patch("tools.qa.rd72_paired_force.classify_interval", wraps=classify_interval) as grouped,
        ):
            shared = paired_density(
                PILOT, pair.scenario_id, Fraction(-2), "4",
                rho_lower=self.declared_lo, rho_upper=self.declared_hi,
            )
        self.assertEqual(loaded.call_count, 1)
        self.assertEqual(planned.call_count, 1)
        self.assertEqual(bound.call_count, 1)
        self.assertGreaterEqual(drag.call_count, 2)
        self.assertGreaterEqual(grouped.call_count, 1)
        self.assertEqual(shared["d_interval_W"]["lower"], pair.power_gap(self.declared_lo, Fraction(4)))
        self.assertEqual(shared["d_interval_W"]["upper"], pair.power_gap(self.declared_hi, Fraction(-2)))
        self.assertEqual(shared["interval_relation"], classify_interval(
            shared["d_interval_W"]["lower"], shared["d_interval_W"]["upper"], Fraction(0),
        ))
        self.assertIn(shared["interval_relation"], {REL_STRICT, REL_TOUCH, REL_TIE, REL_CROSS})

    def test_rejects_without_echoing_input_or_reading(self):
        secret = "bad scenario/g121"
        huge = "9" * 65
        distinctive = "7.7777000001111"
        outside = "1.3000000000007"
        newline = "1.2\n"
        crlf = "1.2\r\n"
        opened: list[str] = []
        real_open = Path.open

        def spy(self, *args, **kwargs):
            opened.append(str(self))
            return real_open(self, *args, **kwargs)

        samples = (
            (PILOT, secret, Fraction(1), Fraction(1), {}, "invalid_condition"),
            (PILOT, "v60_rr10", True, False, {}, "invalid_bound"),
            (PILOT, "v60_rr10", float(distinctive), float(distinctive), {}, "invalid_bound"),
            (PILOT, "v60_rr10", Fraction(1), None, {}, "invalid_bound"),
            (PILOT, "v60_rr10", Fraction(2), Fraction(1), {}, "invalid_bound"),
            (PILOT, "v60_rr10", huge, huge, {}, "invalid_bound"),
            (PILOT, "v" * 65, Fraction(1), Fraction(1), {}, "invalid_condition"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": Fraction(1)}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": True, "rho_upper": False}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": float(distinctive), "rho_upper": float(distinctive)}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": Fraction(0), "rho_upper": Fraction(1)}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": Fraction(-1), "rho_upper": Fraction(1)}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": self.declared_hi, "rho_upper": self.declared_lo}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": newline, "rho_upper": "1.2"}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": crlf, "rho_upper": "1.2"}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": "1.2\r", "rho_upper": "1.2"}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": " 1.2", "rho_upper": "1.2"}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": "1.2 ", "rho_upper": "1.2"}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": huge, "rho_upper": huge}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": "1e-3", "rho_upper": "1e-3"}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": "", "rho_upper": ""}, "invalid_density"),
            (PILOT, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": Fraction(1, 10**300), "rho_upper": Fraction(1)}, "invalid_density"),
            (123, "v60_rr10", Fraction(1), Fraction(1), {"rho_lower": Fraction(1), "rho_upper": Fraction(1)}, "pilot_rejected"),
        )
        with patch.object(Path, "open", spy):
            for pilot, scenario, lower, upper, density, classification in samples:
                opened.clear()
                with self.assertRaises(PairedDensityRejected) as caught:
                    paired_density(pilot, scenario, lower, upper, **density)
                self.assertEqual(caught.exception.classification, classification)
                _silent(self, caught.exception, secret, huge, distinctive, outside, newline, crlf, str(PILOT), "v60_rr10")
                self.assertEqual(opened, [])
                self.assertNotIsInstance(caught.exception, PairedForceRejected)

    def test_out_of_range_forged_bytes_and_faults_do_not_echo(self):
        pair = self.by_id["v60_rr12"]
        outside = "1.3000000000007"
        self.assertGreater(Fraction(outside), self.declared_hi)
        self.assertLess(len(outside), 64)
        opened: list[Path] = []
        real_open = Path.open

        def spy(self, *args, **kwargs):
            opened.append(self)
            return real_open(self, *args, **kwargs)

        def listing(self, *args, **kwargs):
            raise AssertionError("directory read")

        with patch.object(Path, "open", spy), patch.object(Path, "iterdir", listing), patch.object(Path, "glob", listing):
            opened.clear()
            with self.assertRaises(PairedDensityRejected) as caught:
                paired_density(
                    PILOT, pair.scenario_id, Fraction(1), Fraction(1),
                    rho_lower=self.declared_lo, rho_upper=outside,
                )
            self.assertEqual(caught.exception.classification, "invalid_density")
            _silent(self, caught.exception, outside, str(PILOT), pair.scenario_id)
            self.assertEqual(opened, [PILOT])
            opened.clear()
            below = self.declared_lo - NEAR
            with self.assertRaises(PairedDensityRejected) as caught:
                paired_density(
                    PILOT, pair.scenario_id, Fraction(1), Fraction(1),
                    rho_lower=below, rho_upper=self.declared_hi,
                )
            self.assertEqual(caught.exception.classification, "invalid_density")
            _silent(self, caught.exception, format(below, "f"), str(PILOT))
            self.assertEqual(opened, [PILOT])
            missing = "v60_rr11"
            opened.clear()
            with self.assertRaises(PairedDensityRejected) as caught:
                paired_density(
                    PILOT, missing, Fraction(1), Fraction(2),
                    rho_lower=self.declared_lo, rho_upper=self.declared_hi,
                )
            self.assertEqual(caught.exception.classification, "unbound_condition")
            _silent(self, caught.exception, missing, str(PILOT), PILOT.name)
            self.assertEqual(opened, [PILOT])

        raw = PILOT.read_bytes()
        flipped = bytearray(raw)
        flipped[40] ^= 0x01
        crlf = raw.replace(b"\n", b"\r\n")
        cr_only = raw.replace(b"\n", b"\r")
        self.assertNotEqual(crlf, raw)
        self.assertNotEqual(cr_only, raw)
        self.assertIn(b"\r\n", crlf)
        self.assertNotIn(b"\n", cr_only)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tampered = root / "pilot-tampered-g121-secret.json"
            tampered.write_bytes(flipped)
            missing_path = root / "missing-g121-secret.json"
            crlf_path = root / "pilot-crlf-g121-secret.json"
            cr_path = root / "pilot-cr-g121-secret.json"
            crlf_path.write_bytes(crlf)
            cr_path.write_bytes(cr_only)
            for path, scenario in (
                (tampered, "v60_rr10"),
                (missing_path, "v100_rr10"),
                (crlf_path, "v60_rr12"),
                (cr_path, "v100_rr12"),
            ):
                with self.assertRaises(PairedDensityRejected) as caught:
                    paired_density(
                        path, scenario, Fraction(1), Fraction(1),
                        rho_lower=Fraction(1), rho_upper=Fraction(1),
                    )
                self.assertEqual(caught.exception.classification, "pilot_rejected")
                _silent(self, caught.exception, path.name, str(path), scenario, "g121-secret")
            remote = "//server/g121-secret/pilot.json"
            with self.assertRaises(PairedDensityRejected) as caught:
                paired_density(remote, "v60_rr10", Fraction(0), Fraction(1), rho_lower=Fraction(1), rho_upper=Fraction(1))
            self.assertEqual(caught.exception.classification, "pilot_rejected")
            _silent(self, caught.exception, "g121-secret", remote)
        with patch("tools.qa.rd72_paired_force.bind_study", side_effect=StudyError(ErrorCode.INPUT, "$.g121-secret", "secret-reason")):
            with self.assertRaises(PairedDensityRejected) as caught:
                paired_density(
                    PILOT, pair.scenario_id, Fraction(1), Fraction(1),
                    rho_lower=self.declared_lo, rho_upper=self.declared_hi,
                )
        self.assertEqual(caught.exception.classification, "pilot_rejected")
        _silent(self, caught.exception, "g121-secret", "secret-reason", str(PILOT))
        self.assertEqual(PILOT.read_bytes(), raw)


def _texts(value) -> str:
    chunks: list[str] = []

    def walk(item) -> None:
        if isinstance(item, str):
            chunks.append(item)
        elif isinstance(item, dict):
            for key, child in item.items():
                walk(key)
                walk(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                walk(child)

    walk(value)
    return "\n".join(chunks)


if __name__ == "__main__":
    unittest.main()
