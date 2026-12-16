"""RD72-G114: paired rolling-force decision from pilot decimals, not a reference table."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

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
from tools.qa.rd72_paired_force import PairedForceRejected, paired_force
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, load_pilot

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
GRAVITY = Fraction("9.80665")
NEAR = Fraction(1, 10**60)
LABEL_SPEED = Fraction(5, 18)


def _choice(gap: Fraction) -> str:
    if gap > 0:
        return "lower_drag"
    if gap < 0:
        return "lighter"
    return "tie"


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
        self.mass_l = _resolved(document, "lighter", "mass-kg")
        self.mass_d = _resolved(document, "lower_drag", "mass-kg")
        self.cda_l = _resolved(document, "lighter", "drag-area-m2")
        self.cda_d = _resolved(document, "lower_drag", "drag-area-m2")
        self.wind = document["baseline"]["wind"]["value"]
        self.grade = document["baseline"]["road-grade"]["value"]
        self.throttle = document["baseline"]["throttle"]["value"]
        self.brake = document["baseline"]["brake"]["value"]
        for item in (self.speed, self.crr, self.rho, self.mass_l, self.mass_d, self.cda_l, self.cda_d):
            if not isinstance(item, Fraction):
                raise AssertionError("pilot decimal was not kept")

    def aero(self, cda: Fraction) -> Fraction:
        return Fraction(1, 2) * self.rho * cda * self.speed * self.speed

    def rolling(self, mass: Fraction) -> Fraction:
        return self.crr * mass * GRAVITY

    @property
    def nominal_s(self) -> Fraction:
        return self.rolling(self.mass_d) - self.rolling(self.mass_l)

    @property
    def nominal_d(self) -> Fraction:
        power_l = (self.rolling(self.mass_l) + self.aero(self.cda_l)) * self.speed
        power_d = (self.rolling(self.mass_d) + self.aero(self.cda_d)) * self.speed
        return power_l - power_d

    def gap_for(self, s_value: Fraction) -> Fraction:
        return (self.aero(self.cda_l) - self.aero(self.cda_d)) * self.speed - self.speed * s_value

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


def _silent(testcase: unittest.TestCase, caught: PairedForceRejected, *needles: str) -> None:
    testcase.assertIsNone(caught.__cause__)
    testcase.assertTrue(caught.__suppress_context__)
    visible = str(caught) + repr(caught.args)
    for needle in needles:
        testcase.assertNotIn(needle, visible)
        testcase.assertNotIn(needle, caught.classification)


class PairedForceDecisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = _pairs()
        cls.by_id = {item.scenario_id: item for item in cls.pairs}

    def test_gravity_matches_the_shared_constant(self):
        self.assertEqual(G, GRAVITY)
        self.assertEqual(len(self.pairs), 4)

    def test_nominal_back_substitution_uses_full_vehicle_subtraction(self):
        for pair in self.pairs:
            self.assertNotEqual(pair.speed, pair.label_speed())
            self.assertEqual(pair.nominal_d, pair.gap_for(pair.nominal_s))
            mass_term = (pair.mass_d - pair.mass_l) * pair.crr * GRAVITY
            self.assertEqual(pair.nominal_s, mass_term)
            result = paired_force(PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s)
            self.assertEqual(result["speed_m_s"], pair.speed)
            self.assertEqual(result["speed_basis"], "pilot_initial_speed_si")
            self.assertEqual(result["rho_kg_m3"], pair.rho)
            self.assertEqual(result["critical_S_N"], pair.critical)
            self.assertEqual(result["saving_drag_W"], pair.gap_for(Fraction(0)))
            self.assertEqual(result["d_interval_W"]["lower"], pair.nominal_d)
            self.assertEqual(result["d_interval_W"]["upper"], pair.nominal_d)
            self.assertEqual(result["d_interval_W"]["order"], "reversed_from_S")
            self.assertTrue(result["d_interval_W"]["closed"])
            choice = _choice(pair.nominal_d)
            self.assertEqual(result["selection"], choice)
            self.assertEqual(result["endpoint_choices"]["at_s_lower"]["choice"], choice)
            self.assertEqual(result["endpoint_choices"]["at_s_upper"]["choice"], choice)
            self.assertEqual(result["interval_relation"], classify_interval(pair.nominal_s, pair.nominal_s, pair.critical))
            self.assertFalse(result["nominal_mass_term_added"])
            self.assertFalse(result["measurement_verified"])
            self.assertFalse(result["authenticity_confirmed"])
            self.assertFalse(result["force_applied"])
            self.assertEqual(result["scientific_validation"], "unvalidated")
            self.assertEqual(result["study_identity"], EXPECTED_IDENTITY)
            self.assertEqual(result["source_sha256"], EXPECTED_SHA256)
            self.assertEqual(result["source_sha256"], hashlib.sha256(PILOT.read_bytes()).hexdigest())
            self.assertEqual(result["coast_inputs"]["wind"], pair.wind)
            self.assertEqual(result["coast_inputs"]["road-grade"], pair.grade)
            self.assertEqual(result["coast_inputs"]["throttle"], pair.throttle)
            self.assertEqual(result["coast_inputs"]["brake"], pair.brake)
            self.assertEqual(pair.wind, Fraction(0))
            self.assertEqual(pair.throttle, Fraction(0))
            self.assertEqual(pair.brake, Fraction(0))
            self.assertNotIn(str(PILOT), _texts(result))

    def test_same_speed_crr_labels_stay_context(self):
        left = self.by_id["v60_rr10"]
        right = self.by_id["v60_rr12"]
        supplied = Fraction(1)
        first = paired_force(PILOT, left.scenario_id, supplied, supplied)
        second = paired_force(PILOT, right.scenario_id, supplied, supplied)
        self.assertEqual(first["speed_m_s"], second["speed_m_s"])
        self.assertEqual(first["critical_S_N"], second["critical_S_N"])
        self.assertEqual(first["d_interval_W"], second["d_interval_W"])
        self.assertEqual(first["selection"], second["selection"])
        self.assertNotEqual(
            first["nominal_crr_context"]["same_speed_labels"],
            second["nominal_crr_context"]["same_speed_labels"],
        )
        for result, pair in ((first, left), (second, right)):
            self.assertFalse(result["nominal_crr_context"]["absorbed_as_measurement"])
            labels = result["nominal_crr_context"]["same_speed_labels"]
            self.assertEqual(len(labels), 2)
            selected = [item for item in labels if item["selected"]]
            self.assertEqual(len(selected), 1)
            self.assertEqual(selected[0]["scenario_id"], pair.scenario_id)
            self.assertEqual(selected[0]["nominal_crr"], pair.crr)
            self.assertTrue(all(item["used_in_S"] is False for item in labels))
            self.assertNotEqual(result["s_interval_N"]["lower"], pair.nominal_s)

    def test_negative_s_and_reversed_d_interval(self):
        pair = self.by_id["v100_rr10"]
        lower, upper = Fraction(-3), Fraction(-1)
        result = paired_force(PILOT, pair.scenario_id, lower, upper)
        d_lower = pair.gap_for(lower)
        d_upper = pair.gap_for(upper)
        self.assertGreater(d_lower, 0)
        self.assertGreater(d_lower, d_upper)
        self.assertEqual(result["endpoint_choices"]["at_s_lower"]["D_W"], d_lower)
        self.assertEqual(result["endpoint_choices"]["at_s_upper"]["D_W"], d_upper)
        self.assertEqual(result["d_interval_W"]["lower"], d_upper)
        self.assertEqual(result["d_interval_W"]["upper"], d_lower)
        self.assertEqual(result["s_interval_N"]["lower"], lower)
        self.assertEqual(result["s_interval_N"]["upper"], upper)
        self.assertEqual(result["selection"], "lower_drag")
        self.assertEqual(result["interval_relation"], REL_STRICT)

    def test_unknown_exact_touch_cross_and_near_critical(self):
        pair = self.by_id["v60_rr12"]
        unknown = paired_force(PILOT, pair.scenario_id)
        self.assertIsNone(unknown["selection"])
        self.assertIsNone(unknown["s_interval_N"])
        self.assertIsNone(unknown["d_interval_W"])
        self.assertIsNone(unknown["endpoint_choices"])
        self.assertEqual(unknown["interval_relation"], REL_UNKNOWN)
        self.assertEqual(unknown["critical_S_N"], pair.critical)
        self.assertEqual(unknown["conditions"]["below_critical"], "lower_drag")
        self.assertEqual(unknown["conditions"]["at_critical"], "tie")
        self.assertEqual(unknown["conditions"]["above_critical"], "lighter")
        self.assertFalse(unknown["bounds_supplied"])

        tied = paired_force(PILOT, pair.scenario_id, pair.critical, pair.critical)
        self.assertEqual(tied["interval_relation"], REL_TIE)
        self.assertEqual(tied["selection"], "tie")
        self.assertEqual(tied["d_interval_W"]["lower"], 0)
        self.assertEqual(tied["d_interval_W"]["upper"], 0)
        self.assertEqual(tied["endpoint_choices"]["at_s_lower"]["choice"], "tie")

        touched = paired_force(PILOT, pair.scenario_id, pair.critical, pair.critical + NEAR)
        self.assertEqual(touched["interval_relation"], REL_TOUCH)
        self.assertIsNone(touched["selection"])
        self.assertEqual(touched["endpoint_choices"]["at_s_lower"]["choice"], "tie")
        self.assertEqual(touched["endpoint_choices"]["at_s_upper"]["choice"], "lighter")

        crossed = paired_force(PILOT, pair.scenario_id, pair.critical - NEAR, pair.critical + NEAR)
        self.assertEqual(crossed["interval_relation"], REL_CROSS)
        self.assertIsNone(crossed["selection"])
        self.assertEqual(crossed["endpoint_choices"]["at_s_lower"]["choice"], "lower_drag")
        self.assertEqual(crossed["endpoint_choices"]["at_s_upper"]["choice"], "lighter")
        self.assertEqual(crossed["endpoint_choices"]["at_s_lower"]["D_W"], pair.speed * NEAR)
        self.assertEqual(crossed["endpoint_choices"]["at_s_upper"]["D_W"], -pair.speed * NEAR)

        self.assertEqual(float(pair.critical + NEAR), float(pair.critical))
        below = paired_force(PILOT, pair.scenario_id, pair.critical - NEAR, pair.critical - NEAR)
        above = paired_force(PILOT, pair.scenario_id, pair.critical + NEAR, pair.critical + NEAR)
        self.assertEqual(below["interval_relation"], REL_STRICT)
        self.assertEqual(above["interval_relation"], REL_STRICT)
        self.assertEqual(below["selection"], "lower_drag")
        self.assertEqual(above["selection"], "lighter")
        self.assertEqual(below["d_interval_W"]["lower"], pair.speed * NEAR)
        self.assertNotEqual(below["d_interval_W"]["lower"], 0)

    def test_adding_the_rolling_term_again_can_flip(self):
        flips = []
        for pair in self.pairs:
            extra = (pair.mass_d - pair.mass_l) * pair.crr * GRAVITY
            self.assertEqual(extra, pair.nominal_s)
            doubled = pair.nominal_s + extra
            honest = paired_force(PILOT, pair.scenario_id, pair.nominal_s, pair.nominal_s)
            counted_twice = paired_force(PILOT, pair.scenario_id, doubled, doubled)
            self.assertEqual(honest["selection"], _choice(pair.nominal_d))
            self.assertEqual(counted_twice["selection"], _choice(pair.gap_for(doubled)))
            self.assertEqual(honest["d_interval_W"]["lower"], pair.nominal_d)
            self.assertEqual(counted_twice["d_interval_W"]["lower"], pair.gap_for(doubled))
            self.assertFalse(honest["nominal_mass_term_added"])
            if honest["selection"] != counted_twice["selection"]:
                flips.append(pair.scenario_id)
        self.assertTrue(flips)

    def test_decimal_strings_match_fractions_and_one_load(self):
        pair = self.by_id["v100_rr12"]
        with (
            patch("tools.qa.rd72_paired_force.load_pilot", wraps=load_pilot) as loaded,
            patch("tools.qa.rd72_paired_force.make_plan", wraps=make_plan) as planned,
            patch("tools.qa.rd72_paired_force.bind_study", wraps=bind_study) as bound,
            patch("tools.qa.rd72_paired_force.saving_drag", wraps=saving_drag) as drag,
            patch("tools.qa.rd72_paired_force.classify_interval", wraps=classify_interval) as grouped,
        ):
            numeric = paired_force(PILOT, pair.scenario_id, Fraction(-2), Fraction(4))
            textual = paired_force(str(PILOT), pair.scenario_id, "-2", "4")
        self.assertEqual(loaded.call_count, 2)
        self.assertEqual(planned.call_count, 2)
        self.assertEqual(bound.call_count, 2)
        self.assertGreaterEqual(drag.call_count, 2)
        self.assertGreaterEqual(grouped.call_count, 2)
        self.assertEqual(numeric["critical_S_N"], textual["critical_S_N"])
        self.assertEqual(numeric["d_interval_W"], textual["d_interval_W"])
        self.assertEqual(numeric["endpoint_choices"], textual["endpoint_choices"])
        self.assertEqual(textual["d_interval_W"]["lower"], pair.gap_for(Fraction(4)))
        self.assertEqual(textual["d_interval_W"]["upper"], pair.gap_for(Fraction(-2)))

    def test_rejects_without_echoing_input_or_reading(self):
        secret = "bad scenario/g114"
        huge = "9" * 65
        distinctive = "7.7777000001111"
        opened: list[str] = []
        real_open = Path.open

        def spy(self, *args, **kwargs):
            opened.append(str(self))
            return real_open(self, *args, **kwargs)

        samples = (
            (PILOT, secret, Fraction(1), Fraction(1), "invalid_condition"),
            (PILOT, "v60_rr10", True, False, "invalid_bound"),
            (PILOT, "v60_rr10", float(distinctive), float(distinctive), "invalid_bound"),
            (PILOT, "v60_rr10", Fraction(1), None, "invalid_bound"),
            (PILOT, "v60_rr10", Fraction(2), Fraction(1), "invalid_bound"),
            (PILOT, "v60_rr10", huge, huge, "invalid_bound"),
            (PILOT, "v60_rr10", Fraction(1, 10**300), Fraction(1), "invalid_bound"),
            (PILOT, "v60_rr10", 10**400, 10**400, "invalid_bound"),
            (PILOT, "v" * 65, Fraction(1), Fraction(1), "invalid_condition"),
            (PILOT, "v60_rr10", "1e-3", "1e-3", "invalid_bound"),
            (PILOT, "v60_rr10", "0x10", "0x10", "invalid_bound"),
            (PILOT, "v60_rr10", "", "", "invalid_bound"),
            (123, "v60_rr10", Fraction(1), Fraction(1), "pilot_rejected"),
        )
        with patch.object(Path, "open", spy):
            for pilot, scenario, lower, upper, classification in samples:
                opened.clear()
                with self.assertRaises(PairedForceRejected) as caught:
                    paired_force(pilot, scenario, lower, upper)
                self.assertEqual(caught.exception.classification, classification)
                _silent(self, caught.exception, secret, huge, distinctive, str(PILOT), "v60_rr10")
                self.assertEqual(opened, [])

    def test_unbound_scenario_reads_only_the_pilot(self):
        missing = "v60_rr11"
        opened: list[Path] = []
        real_open = Path.open

        def spy(self, *args, **kwargs):
            opened.append(self)
            return real_open(self, *args, **kwargs)

        def listing(self, *args, **kwargs):
            raise AssertionError("directory read")

        with patch.object(Path, "open", spy), patch.object(Path, "iterdir", listing), patch.object(Path, "glob", listing):
            with self.assertRaises(PairedForceRejected) as caught:
                paired_force(PILOT, missing, Fraction(1), Fraction(2))
        self.assertEqual(caught.exception.classification, "unbound_condition")
        _silent(self, caught.exception, missing, str(PILOT), PILOT.name)
        self.assertEqual(opened, [PILOT])

    def test_tampered_and_missing_files_do_not_echo_paths(self):
        raw = PILOT.read_bytes()
        flipped = bytearray(raw)
        flipped[40] ^= 0x01
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tampered = root / "pilot-tampered-g114-secret.json"
            tampered.write_bytes(flipped)
            missing = root / "missing-g114-secret.json"
            with self.assertRaises(PairedForceRejected) as caught:
                paired_force(tampered, "v60_rr10", Fraction(1), Fraction(1))
            self.assertEqual(caught.exception.classification, "pilot_rejected")
            _silent(self, caught.exception, tampered.name, str(tampered), "v60_rr10")
            with self.assertRaises(PairedForceRejected) as caught:
                paired_force(missing, "v100_rr10", "1", "1")
            self.assertEqual(caught.exception.classification, "pilot_rejected")
            _silent(self, caught.exception, missing.name, str(missing), "v100_rr10")
            remote = "//server/g114-secret/pilot.json"
            with self.assertRaises(PairedForceRejected) as caught:
                paired_force(remote, "v60_rr10", Fraction(0), Fraction(1))
            self.assertEqual(caught.exception.classification, "pilot_rejected")
            _silent(self, caught.exception, "g114-secret", remote)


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
