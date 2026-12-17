"""All-case single-variable targets for the frozen RD72 pilot.

The public entry is all_case_targets(path) on the real pilot. Cases the frozen
file cannot produce — an exact grid critical, a display tie, no admissible
grid point — call place_teaching_grid only. That helper is not a solver.
"""

from __future__ import annotations

import contextlib
import hashlib
import inspect
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan
from tools.qa.rd72_all_case_targets import (
    CDA_STEP,
    MASS_STEP,
    all_case_targets,
    place_teaching_grid,
)
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, load_pilot

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
SCENARIOS = ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12")
G = Fraction("9.80665")


def recorded(value: object) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AssertionError("pilot number required")
    if isinstance(value, float):
        return Fraction(str(value))
    return Fraction(value)


def resistance(mass: Fraction, cda: Fraction, crr: Fraction, rho: Fraction, speed: Fraction) -> Fraction:
    """Full initial resistance power, written out independently of the target helper."""
    return (crr * mass * G + Fraction(1, 2) * rho * cda * speed * speed) * speed


def pilot_model() -> dict[str, object]:
    document = json.loads(PILOT.read_bytes().decode("utf-8"))
    baseline = {name: body for name, body in document["baseline"].items()}
    candidates = {item["id"]: item for item in document["candidates"]}
    scenarios = []
    for item in document["scenarios"]:
        scenarios.append({
            "scenario_id": item["id"],
            "speed": recorded(item["overrides"]["initial-speed"]["value"]),
            "crr": recorded(item["overrides"]["rolling-coefficient"]["value"]),
        })
    return {
        "baseline_mass": recorded(baseline["mass-kg"]["value"]),
        "baseline_cda": recorded(baseline["drag-area-m2"]["value"]),
        "lighter_mass": recorded(candidates["lighter"]["overrides"]["mass-kg"]["value"]),
        "lower_cda": recorded(candidates["lower_drag"]["overrides"]["drag-area-m2"]["value"]),
        "rho": recorded(baseline["air-density-kg-m3"]["value"]),
        "rho_lo": recorded(baseline["air-density-kg-m3"]["range"][0]),
        "rho_hi": recorded(baseline["air-density-kg-m3"]["range"][1]),
        "scenarios": scenarios,
    }


def _logical_json(payload: dict) -> str:
    """Characters print() is given, with logical LF only.

    json.dumps does not add the final newline. print() adds one. This template
    is not a subprocess capture and is not a checkout of the pilot.
    """

    text = json.dumps(payload, ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2)
    if not text.isascii() or "\r" in text or "\n" not in text:
        raise AssertionError("semantic template is not logical LF text")
    return text + "\n"


def _host_newline() -> str:
    if os.linesep == "\n":
        return "\n"
    if os.linesep == "\r\n":
        return "\r\n"
    raise AssertionError(f"unsupported newline {os.linesep!r}")


def _other_newline() -> str:
    return "\r\n" if _host_newline() == "\n" else "\n"


def _encode_text(logical: str, newline: str) -> bytes:
    """One uniform translation of a logical LF template. No strip and no mix."""

    if newline not in ("\n", "\r\n"):
        raise AssertionError(f"unsupported newline {newline!r}")
    if "\r" in logical or not logical.endswith("\n") or "\n" not in logical:
        raise AssertionError("logical template is not LF-terminated")
    return logical.replace("\n", newline).encode("ascii")


def _newline_census(data: bytes) -> tuple[int, int, int]:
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


def _pure_newline(data: bytes, newline: str) -> bool:
    crlf, lf, bare = _newline_census(data)
    token = newline.encode("ascii")
    if bare or not data.endswith(token):
        return False
    if newline == "\n":
        return crlf == 0 and lf > 0
    if newline == "\r\n":
        return lf == 0 and crlf > 0
    return False


def _require_exact_text(data: bytes, logical: str, newline: str) -> None:
    expected = _encode_text(logical, newline)
    if data != expected:
        raise AssertionError("text bytes are not the semantic template at this newline")
    if not _pure_newline(data, newline):
        raise AssertionError("text bytes are not one uniform newline")


def _require_channels(stdout: bytes, stderr: bytes, logical_out: str, logical_err: str) -> None:
    """Native text uses this host's one newline. The unused channel is empty bytes."""

    host = _host_newline()
    if logical_out == "":
        if stdout != b"":
            raise AssertionError("stdout is not empty")
    else:
        _require_exact_text(stdout, logical_out, host)
    if logical_err == "":
        if stderr != b"":
            raise AssertionError("stderr is not empty")
    else:
        _require_exact_text(stderr, logical_err, host)


def _rejection_document() -> dict[str, object]:
    return {
        "schema": "rd72-design-proposal-1",
        "command_status": "failed",
        "error": {
            "code": "invalid_input",
            "path": "$input",
            "reason": "input SHA-256 does not match the frozen pilot",
        },
        "scientific_validation": "unvalidated",
        "pilot_write_approved": False,
        "results": "unknown",
        "old_batch_remainder": 0,
        "further_runs_authorized": False,
        "invocations_started": 0,
        "newly_started": 0,
    }


def _proposal_process(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "tools.qa.rd72_proposal", *args],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )


def pair_margin(kind: str, target: Fraction, rho: Fraction, speed: Fraction, crr: Fraction, model: dict) -> Fraction:
    if kind == "mass-kg":
        ours = resistance(target, model["baseline_cda"], crr, rho, speed)
        other = resistance(model["baseline_mass"], model["lower_cda"], crr, rho, speed)
    else:
        ours = resistance(model["baseline_mass"], target, crr, rho, speed)
        other = resistance(model["lighter_mass"], model["baseline_cda"], crr, rho, speed)
    return other - ours


class _Boom:
    def _fail(self, *_args, **_kwargs):
        raise AssertionError("later quantity was evaluated")

    __lt__ = __le__ = __gt__ = __ge__ = __eq__ = __sub__ = __truediv__ = __floordiv__ = _fail


class AllCaseTargetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.model = pilot_model()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def test_public_entry_covers_four_rows_at_both_apertures(self) -> None:
        result = all_case_targets(PILOT)
        self.assertEqual(result["schema"], "rd72-all-case-targets-1")
        self.assertEqual(result["original_identity"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(result["canonical_identity"]["study_identity"], EXPECTED_IDENTITY)
        self.assertNotEqual(result["original_identity"]["source_sha256"], result["canonical_identity"]["study_identity"])
        self.assertEqual(result["scientific_validation"], "unvalidated")
        self.assertEqual(result["results"], "unknown")
        self.assertEqual(result["invocations_started"], 0)
        self.assertIs(result["pilot_write_approved"], False)
        self.assertIs(result["further_runs_authorized"], False)
        self.assertEqual(result["teaching_grid"]["mass-kg"], MASS_STEP)
        self.assertEqual(result["teaching_grid"]["drag-area-m2"], CDA_STEP)
        self.assertIn("does not edit the pilot", result["proposal_use"])
        self.assertEqual(result["proposal_tokens"], {
            "nominal_density": {"mass-kg": "1455", "drag-area-m2": "0.615"},
            "declared_density_stress": {"mass-kg": "1446", "drag-area-m2": "0.607"},
        })
        nominal = result["apertures"]["nominal_density"]["designs"]
        stress = result["apertures"]["declared_density_stress"]["designs"]
        self.assertEqual(nominal["mass_against_unchanged_lower_drag"]["representable_target"], Fraction(1455))
        self.assertEqual(nominal["cda_against_unchanged_lighter"]["representable_target"], Fraction(123, 200))
        self.assertEqual(stress["mass_against_unchanged_lower_drag"]["representable_target"], Fraction(1446))
        self.assertEqual(stress["cda_against_unchanged_lighter"]["representable_target"], Fraction(607, 1000))
        self.assertLess(stress["mass_against_unchanged_lower_drag"]["representable_target"], nominal["mass_against_unchanged_lower_drag"]["representable_target"])
        self.assertLess(stress["cda_against_unchanged_lighter"]["representable_target"], nominal["cda_against_unchanged_lighter"]["representable_target"])
        expected = {
            "mass_against_unchanged_lower_drag": ("mass-kg", "lighter", "lower_drag", "v100_rr10", Fraction(1)),
            "cda_against_unchanged_lighter": ("drag-area-m2", "lower_drag", "lighter", "v60_rr12", CDA_STEP),
        }
        for aperture, endpoint in (
            (result["apertures"]["nominal_density"], "nominal"),
            (result["apertures"]["declared_density_stress"], None),
        ):
            self.assertIs(aperture["not_a_measured_uncertainty"], True)
            self.assertIs(aperture["not_an_additional_execution"], True)
            for name, design in aperture["designs"].items():
                kind, candidate, opponent, scenario, step = expected[name]
                self.assertEqual(design["status"], "target")
                self.assertIs(type(design["representable_target"]), Fraction)
                self.assertIs(design["filled_default"], None)
                self.assertEqual(design["parameter"], kind)
                self.assertEqual(design["candidate_id"], candidate)
                self.assertEqual(design["opponent_candidate_id"], opponent)
                self.assertIs(design["opponent_unchanged"], True)
                self.assertEqual(design["step"], step)
                self.assertEqual(design["inequality"], "strictly_below")
                self.assertIs(design["critical_is_closed"], False)
                self.assertEqual(design["controlling_scenario_id"], scenario)
                self.assertEqual(design["one_grid_less"]["target"], design["representable_target"] + step)
                self.assertEqual(design["one_grid_less"]["exclusion"], "performance")
                self.assertIs(design["one_grid_less"]["performance_not_met"], True)
                self.assertIs(design["one_grid_less"]["equality_fails"], False)
                self.assertIsNone(design["one_grid_less"]["syntactic_exclusion"])
                self.assertGreater(design["critical_absolute_target"], design["representable_target"])
                self.assertLess(design["critical_absolute_target"], design["representable_target"] + step)
                self.assertEqual({row["scenario_id"] for row in design["rows"]}, set(SCENARIOS))
                self.assertEqual(sum(row["controls_intersection"] for row in design["rows"]), 1)
                self.assertGreater(design["worst_power_margin_W"], 0)
                self.assertEqual(design["worst_margin"]["scenario_id"], scenario)
                self.assertEqual(design["worst_margin"]["margin_W"], design["worst_power_margin_W"])
                self.assertLess(design["one_grid_less"]["worst_margin_W"], 0)
                self.assertEqual(design["one_grid_less"]["scenario_id"], scenario)
                if endpoint == "nominal":
                    self.assertEqual(design["controlling_endpoint"], "nominal")
                    self.assertEqual(len(design["rows"]), 4)
                else:
                    self.assertEqual(len(design["rows"]), 8)
        self.assertEqual(nominal["mass_against_unchanged_lower_drag"]["controlling_endpoint"], "nominal")
        self.assertEqual(stress["mass_against_unchanged_lower_drag"]["controlling_endpoint"], "high")
        self.assertEqual(stress["mass_against_unchanged_lower_drag"]["controlling_density_kg_m3"], self.model["rho_hi"])
        self.assertEqual(stress["cda_against_unchanged_lighter"]["controlling_endpoint"], "low")
        self.assertEqual(stress["cda_against_unchanged_lighter"]["controlling_density_kg_m3"], self.model["rho_lo"])
        cda = nominal["cda_against_unchanged_lighter"]
        self.assertEqual(cda["reduction_from_baseline"], Fraction(7, 200))
        self.assertNotEqual(cda["reduction_from_baseline"], Fraction(0.65 - 0.615))
        self.assertNotIn(b"1455", self.pilot_bytes)
        self.assertNotIn(b"1446", self.pilot_bytes)

    def test_independent_full_resistance_of_every_row_and_density_endpoint(self) -> None:
        result = all_case_targets(str(PILOT))
        model = self.model
        densities = {
            "nominal_density": (model["rho"],),
            "declared_density_stress": (model["rho_lo"], model["rho_hi"]),
        }
        for aperture, values in densities.items():
            for design in result["apertures"][aperture]["designs"].values():
                margins = []
                for scenario in model["scenarios"]:
                    for rho in values:
                        margin = pair_margin(design["parameter"], design["representable_target"], rho, scenario["speed"], scenario["crr"], model)
                        self.assertGreater(margin, 0)
                        margins.append((margin, scenario["scenario_id"], rho))
                        matched = [
                            row for row in design["rows"]
                            if row["scenario_id"] == scenario["scenario_id"] and row["density_kg_m3"] == rho
                        ]
                        self.assertEqual(len(matched), 1)
                        row = matched[0]
                        self.assertEqual(row["speed_m_s"], scenario["speed"])
                        self.assertEqual(row["crr"], scenario["crr"])
                        self.assertEqual(row["power_margin_W"], margin)
                        self.assertEqual(row["opponent_power_W"] - row["candidate_power_W"], margin)
                        self.assertEqual(row["plan_density_kg_m3"], model["rho"])
                worst = min(margins)
                self.assertEqual(design["worst_power_margin_W"], worst[0])
                self.assertEqual(design["worst_margin"]["scenario_id"], worst[1])
                self.assertEqual(design["worst_margin"]["density_kg_m3"], worst[2])
                less = pair_margin(
                    design["parameter"], design["one_grid_less"]["target"], worst[2],
                    next(item["speed"] for item in model["scenarios"] if item["scenario_id"] == worst[1]),
                    next(item["crr"] for item in model["scenarios"] if item["scenario_id"] == worst[1]),
                    model,
                )
                self.assertLess(less, 0)
                self.assertEqual(design["one_grid_less"]["worst_margin_W"], min(
                    pair_margin(design["parameter"], design["one_grid_less"]["target"], rho, scenario["speed"], scenario["crr"], model)
                    for scenario in model["scenarios"] for rho in values
                ))
        nominal_mass = result["apertures"]["nominal_density"]["designs"]["mass_against_unchanged_lower_drag"]["representable_target"]
        hard = next(item for item in model["scenarios"] if item["scenario_id"] == "v100_rr10")
        self.assertLess(pair_margin("mass-kg", nominal_mass, model["rho_hi"], hard["speed"], hard["crr"], model), 0)
        others = [item for item in model["scenarios"] if item["scenario_id"] != "v100_rr10"]
        for scenario in others:
            self.assertGreater(pair_margin("mass-kg", Fraction(1456), model["rho"], scenario["speed"], scenario["crr"], model), 0)
        self.assertLess(pair_margin("mass-kg", Fraction(1456), model["rho"], hard["speed"], hard["crr"], model), 0)
        nominal_cda = Fraction(123, 200)
        slow = next(item for item in model["scenarios"] if item["scenario_id"] == "v60_rr12")
        self.assertLess(pair_margin("drag-area-m2", nominal_cda, model["rho_lo"], slow["speed"], slow["crr"], model), 0)
        stress_mass = result["apertures"]["declared_density_stress"]["designs"]["mass_against_unchanged_lower_drag"]["rows"]
        for scenario in SCENARIOS:
            low = next(row for row in stress_mass if row["scenario_id"] == scenario and row["density_kg_m3"] == model["rho_lo"])
            high = next(row for row in stress_mass if row["scenario_id"] == scenario and row["density_kg_m3"] == model["rho_hi"])
            self.assertLessEqual(high["critical_absolute_target"], low["critical_absolute_target"])
        stress_cda = result["apertures"]["declared_density_stress"]["designs"]["cda_against_unchanged_lighter"]["rows"]
        for scenario in SCENARIOS:
            low = next(row for row in stress_cda if row["scenario_id"] == scenario and row["density_kg_m3"] == model["rho_lo"])
            high = next(row for row in stress_cda if row["scenario_id"] == scenario and row["density_kg_m3"] == model["rho_hi"])
            self.assertLessEqual(low["critical_absolute_target"], high["critical_absolute_target"])

    def test_existing_proposal_accepts_the_target_its_four_rows_and_the_next_grid(self) -> None:
        tokens = (
            ("mass_kg", "1455", "1454"),
            ("drag_area_m2", "0.615", "0.614"),
            ("mass_kg", "1446", "1445"),
            ("drag_area_m2", "0.607", "0.606"),
        )
        legal_but_short = ("1456", "0.616", "1447", "0.608")
        for field, token, nxt in tokens:
            for chosen in (token, nxt):
                proposal = propose(PILOT, **{field: chosen})
                self.assertEqual(proposal["command_status"], "ok")
                self.assertEqual(proposal["affected_case_count"], 4)
                self.assertEqual(proposal["unchanged_case_count"], 8)
                self.assertEqual(proposal["scientific_validation"], "unvalidated")
                self.assertEqual(proposal["invocations_started"], 0)
                self.assertEqual({row["scenario_id"] for row in proposal["affected_cases"]}, set(SCENARIOS))
                self.assertEqual(recorded(proposal["parameter"]["absolute_target"]), Fraction(Decimal(chosen)))
        for token in legal_but_short:
            field = "mass_kg" if token.isdigit() else "drag_area_m2"
            proposal = propose(PILOT, **{field: token})
            self.assertEqual(proposal["affected_case_count"], 4)
            self.assertEqual({row["scenario_id"] for row in proposal["affected_cases"]}, set(SCENARIOS))

    def test_linux_exact_bytes_and_two_newline_counterexamples(self) -> None:
        raw = self.pilot_bytes
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), EXPECTED_SHA256)
        text = io.StringIO()
        text.write("line\n")
        self.assertEqual(text.getvalue().encode("utf-8"), b"line\n")
        binary = io.BytesIO()
        binary.write(b"line\r\n")
        self.assertNotEqual(binary.getvalue(), text.getvalue().encode("utf-8"))
        crlf = raw.replace(b"\n", b"\r\n")
        lone = raw.replace(b"\n", b"\r")
        self.assertEqual(crlf.replace(b"\r\n", b"\n"), raw)
        self.assertEqual(lone.replace(b"\r", b"\n"), raw)
        forged = raw.replace(b"Assumed", b"assumxx", 1)
        self.assertNotEqual(hashlib.sha256(forged).hexdigest(), EXPECTED_SHA256)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, payload in (("crlf.json", crlf), ("cr.json", lone), ("forged.json", forged)):
                path = root / name
                path.write_bytes(payload)
                with patch("tools.qa.rd72_all_case_targets.make_plan", side_effect=AssertionError("planned")):
                    with self.assertRaises(StudyError) as caught:
                        all_case_targets(path)
                self.assertIn("SHA-256", str(caught.exception))
                self.assertNotIn(str(path), str(caught.exception))
                self.assertNotIn(name, str(caught.exception))

    def test_boolean_unbound_payload_and_short_circuit(self) -> None:
        with patch("tools.qa.rd72_all_case_targets.load_pilot", side_effect=AssertionError("loaded")):
            for payload in (False, True, {"study_identity": "x"}, [1, 2], b"{}", 1550, 1.225):
                with self.assertRaises(ValueError):
                    all_case_targets(payload)
        _data, _digest, definition = load_pilot(PILOT)
        plan = make_plan(definition)
        with patch("tools.qa.rd72_all_case_targets.load_pilot", side_effect=AssertionError("loaded")):
            with self.assertRaises(ValueError):
                all_case_targets(definition)
            with self.assertRaises(ValueError):
                all_case_targets(plan)
        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")):
            for text in ("//server/share/pilot.json", "file:///tmp/pilot.json", "https://example.invalid/pilot.json"):
                with self.assertRaises(StudyError) as caught:
                    all_case_targets(text)
                self.assertEqual(caught.exception.path, "$input")
        with self.assertRaises(ValueError):
            place_teaching_grid(_Boom(), parameter=False, low=_Boom(), high=_Boom(), baseline=_Boom(), previous=_Boom())
        with self.assertRaises(ValueError):
            place_teaching_grid(Fraction(10), parameter="mass-kg", low=True, high=_Boom(), baseline=Fraction(20), previous=Fraction(9))
        with self.assertRaises(ValueError):
            place_teaching_grid(
                Fraction(10 ** 6), parameter="mass-kg", low=Fraction(0), high=Fraction(10 ** 6),
                baseline=Fraction(10 ** 6), previous=Fraction(1),
            )

    def test_single_snapshot_does_not_reread_or_rewrite(self) -> None:
        calls = {"load": 0, "plan": 0, "bind": 0, "read": 0}
        real_load = load_pilot
        real_plan = make_plan
        from tools.qa.rd72_interval_math import bind_study as real_bind
        from tools.qa.rd72_proposal_input import read_bounded_bytes as real_read

        def load(path):
            calls["load"] += 1
            return real_load(path)
        def plan(definition):
            calls["plan"] += 1
            return real_plan(definition)
        def bind(definition, planned):
            calls["bind"] += 1
            return real_bind(definition, planned)
        def read(path, **kwargs):
            calls["read"] += 1
            return real_read(path, **kwargs)

        with patch("tools.qa.rd72_all_case_targets.load_pilot", load), \
                patch("tools.qa.rd72_all_case_targets.make_plan", plan), \
                patch("tools.qa.rd72_all_case_targets.bind_study", bind), \
                patch("tools.qa.rd72_proposal_input.read_bounded_bytes", read):
            result = all_case_targets(PILOT)
        self.assertEqual(calls, {"load": 1, "plan": 1, "bind": 1, "read": 1})
        self.assertEqual(result["proposal_tokens"]["nominal_density"]["mass-kg"], "1455")
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def test_exact_critical_display_tie_no_solution_and_syntactic_exclusion(self) -> None:
        bounds = dict(low=Fraction(1000), high=Fraction(2000), baseline=Fraction(1600), previous=Fraction(1550))
        exact = place_teaching_grid(Fraction(1455), parameter="mass-kg", **bounds)
        self.assertEqual(exact["representable_target"], Fraction(1454))
        self.assertIs(exact["critical_is_closed"], False)
        self.assertTrue(exact["one_grid_less"]["equality_fails"])
        self.assertEqual(exact["one_grid_less"]["exclusion"], "performance")
        self.assertEqual(exact["one_grid_less"]["target"], Fraction(1455))
        cda_bounds = dict(low=Fraction(0), high=Fraction(1), baseline=Fraction("0.65"), previous=Fraction("0.62"))
        cda_exact = place_teaching_grid(Fraction(615, 1000), parameter="drag-area-m2", **cda_bounds)
        self.assertEqual(cda_exact["representable_target"], Fraction(614, 1000))
        self.assertTrue(cda_exact["one_grid_less"]["equality_fails"])
        above = Fraction(1455) + Fraction(1, 10 ** 12)
        below = Fraction(1455) - Fraction(1, 10 ** 12)
        shown_above = format(Decimal(above.numerator) / Decimal(above.denominator), ".6f")
        shown_below = format(Decimal(below.numerator) / Decimal(below.denominator), ".6f")
        self.assertEqual(shown_above, shown_below)
        self.assertEqual(shown_above, "1455.000000")
        self.assertNotEqual(above, below)
        self.assertEqual(place_teaching_grid(above, parameter="mass-kg", **bounds)["representable_target"], Fraction(1455))
        self.assertEqual(place_teaching_grid(below, parameter="mass-kg", **bounds)["representable_target"], Fraction(1454))
        none = place_teaching_grid(Fraction(1000), parameter="mass-kg", **bounds)
        self.assertEqual(none["status"], "no_solution")
        self.assertIsNone(none["representable_target"])
        self.assertIsNone(none["target_token"])
        self.assertIsNone(none["filled_default"])
        self.assertIsNone(none["one_grid_less"])
        for banned in (Fraction(1000), Fraction(1550), Fraction(1600), Fraction(0)):
            self.assertNotEqual(none["representable_target"], banned)
        syntactic = place_teaching_grid(Fraction(3101, 2), parameter="mass-kg", **bounds)
        self.assertEqual(syntactic["representable_target"], Fraction(1549))
        self.assertEqual(syntactic["one_grid_less"]["exclusion"], "syntactic")
        self.assertEqual(syntactic["one_grid_less"]["syntactic_exclusion"], "equals the current override")
        self.assertIs(syntactic["one_grid_less"]["performance_not_met"], False)
        self.assertIs(syntactic["one_grid_less"]["equality_fails"], False)
        self.assertIs(inspect.signature(all_case_targets).parameters["path"].default, inspect.Parameter.empty)
        self.assertEqual(tuple(inspect.signature(all_case_targets).parameters), ("path",))
        self.assertNotIn("step", inspect.signature(place_teaching_grid).parameters)
        source = (ROOT / "tools" / "qa" / "rd72_all_case_targets.py").read_text(encoding="utf-8")
        self.assertNotIn("argparse", source)
        self.assertNotIn("subprocess", source)
        self.assertNotIn("socket", source)
        self.assertNotIn("urllib", source)

    def test_no_solution_from_the_grid_is_not_replaced_on_the_public_entry(self) -> None:
        def empty(critical, *, parameter, low, high, baseline, previous):
            return {
                "status": "no_solution",
                "parameter": parameter,
                "step": MASS_STEP if parameter == "mass-kg" else CDA_STEP,
                "alignment": "multiple of the step from 0",
                "critical_absolute_target": critical,
                "inequality": "strictly_below",
                "critical_is_closed": False,
                "representable_target": None,
                "target_token": None,
                "filled_default": None,
                "one_grid_less": None,
            }

        with patch("tools.qa.rd72_all_case_targets.place_teaching_grid", empty):
            result = all_case_targets(PILOT)
        for aperture in result["apertures"].values():
            for design in aperture["designs"].values():
                self.assertEqual(design["status"], "no_solution")
                self.assertIsNone(design["representable_target"])
                self.assertIsNone(design["target_token"])
                self.assertIsNone(design["filled_default"])
                self.assertIsNone(design["worst_power_margin_W"])
                self.assertIsNone(design["one_grid_less"])
                self.assertGreater(len(design["rows"]), 0)
                self.assertTrue(all(row["power_margin_W"] is None for row in design["rows"]))
        self.assertEqual(result["proposal_tokens"]["nominal_density"]["mass-kg"], None)
        self.assertNotIn("1550", json.dumps(result["proposal_tokens"]))
        self.assertNotIn("0.62", json.dumps(result["proposal_tokens"]))

    def test_proposal_native_streams_match_host_newline(self) -> None:
        proposal = propose(PILOT, mass_kg="1455")
        self.assertEqual(proposal["command_status"], "ok")
        self.assertEqual(proposal["schema"], "rd72-design-proposal-1")
        self.assertEqual(recorded(proposal["parameter"]["absolute_target"]), Fraction(1455))
        self.assertEqual(proposal["affected_case_count"], 4)
        self.assertEqual(proposal["unchanged_case_count"], 8)
        self.assertEqual(proposal["scientific_validation"], "unvalidated")
        self.assertEqual(proposal["invocations_started"], 0)
        self.assertEqual({row["scenario_id"] for row in proposal["affected_cases"]}, set(SCENARIOS))
        logical = _logical_json(proposal)
        parsed = json.loads(logical)
        self.assertEqual(parsed["parameter"]["absolute_target"], 1455.0)
        self.assertEqual(parsed["command_status"], "ok")
        completed = _proposal_process(["--input", str(PILOT), "--mass-kg", "1455"])
        host = _encode_text(logical, _host_newline())
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(completed.stdout, host)
        self.assertEqual(completed.stderr, b"")
        _require_channels(completed.stdout, completed.stderr, logical, "")
        failure = _logical_json(_rejection_document())
        self.assertEqual(json.loads(failure)["error"], {
            "code": "invalid_input",
            "path": "$input",
            "reason": "input SHA-256 does not match the frozen pilot",
        })
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "crlf.json"
            path.write_bytes(self.pilot_bytes.replace(b"\n", b"\r\n"))
            rejected = _proposal_process(["--input", str(path), "--mass-kg", "1455"])
            leaked = os.fsencode(path)
        self.assertEqual(rejected.returncode, 2)
        self.assertEqual(rejected.stdout, b"")
        self.assertEqual(rejected.stderr, _encode_text(failure, _host_newline()))
        _require_channels(rejected.stdout, rejected.stderr, "", failure)
        self.assertNotIn(leaked, rejected.stderr)
        self.assertNotIn(b"crlf.json", rejected.stderr)

    def test_proposal_other_host_newline_is_not_this_contract(self) -> None:
        logical = _logical_json(propose(PILOT, mass_kg="1455"))
        host = _encode_text(logical, _host_newline())
        foreign = _encode_text(logical, _other_newline())
        self.assertNotEqual(host, foreign)
        self.assertNotEqual(hashlib.sha256(host).hexdigest(), hashlib.sha256(foreign).hexdigest())
        self.assertTrue(_pure_newline(host, _host_newline()))
        self.assertTrue(_pure_newline(foreign, _other_newline()))
        self.assertFalse(_pure_newline(host, _other_newline()))
        self.assertFalse(_pure_newline(foreign, _host_newline()))
        completed = _proposal_process(["--input", str(PILOT), "--mass-kg", "1455"])
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(completed.stderr, b"")
        self.assertEqual(completed.stdout, host)
        self.assertNotEqual(completed.stdout, foreign)
        with self.assertRaises(AssertionError):
            _require_exact_text(foreign, logical, _host_newline())
        with self.assertRaises(AssertionError):
            _require_exact_text(completed.stdout, logical, _other_newline())
        with self.assertRaises(AssertionError):
            _require_channels(foreign, b"", logical, "")

    def test_proposal_stream_counterexamples_reject_pollution_and_mixed_newlines(self) -> None:
        logical = _logical_json(propose(PILOT, mass_kg="1455"))
        failure = _logical_json(_rejection_document())
        host = _encode_text(logical, _host_newline())
        foreign = _encode_text(logical, _other_newline())
        if _host_newline() == "\n":
            mixed = host.replace(b"\n", b"\r\n", 1)
        else:
            mixed = host.replace(b"\r\n", b"\n", 1)
        crcrlf = logical.replace("\n", "\r\r\n").encode("ascii")
        stripped = host.replace(b"\r\n", b"").replace(b"\n", b"")
        self.assertTrue(_pure_newline(host, _host_newline()))
        self.assertTrue(_pure_newline(foreign, _other_newline()))
        self.assertFalse(_pure_newline(mixed, "\n"))
        self.assertFalse(_pure_newline(mixed, "\r\n"))
        self.assertFalse(_pure_newline(crcrlf, "\n"))
        self.assertFalse(_pure_newline(crcrlf, "\r\n"))
        self.assertNotEqual(mixed, host)
        self.assertNotEqual(mixed, foreign)
        self.assertNotEqual(crcrlf, host)
        self.assertNotEqual(crcrlf, foreign)
        self.assertNotEqual(stripped, host)
        for blob in (foreign, mixed, crcrlf, stripped, host + _host_newline().encode("ascii"), host[:-1]):
            with self.assertRaises(AssertionError):
                _require_exact_text(blob, logical, _host_newline())
        with self.assertRaises(AssertionError):
            _require_channels(host, host, logical, "")
        with self.assertRaises(AssertionError):
            _require_channels(b"", host, logical, "")
        with self.assertRaises(AssertionError):
            _require_channels(host, b"\n", logical, "")
        with self.assertRaises(AssertionError):
            _require_channels(host, b"\r\n", logical, "")
        with self.assertRaises(AssertionError):
            _require_channels(host, _encode_text(failure, _host_newline()), logical, "")
        with self.assertRaises(AssertionError):
            _require_channels(_encode_text(failure, _host_newline()), b"", "", failure)
        with self.assertRaises(AssertionError):
            _require_channels(b"\n", _encode_text(failure, _host_newline()), "", failure)
        with self.assertRaises(AssertionError):
            _require_channels(b"\r\n", _encode_text(failure, _host_newline()), "", failure)

    def test_proposal_stringio_and_binary_are_separate_from_the_native_stream(self) -> None:
        from tools.qa.rd72_proposal import main

        logical = _logical_json(propose(PILOT, mass_kg="1455"))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--input", str(PILOT), "--mass-kg", "1455"])
        self.assertEqual(code, 0)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(out.getvalue(), logical)
        self.assertNotIn("\r", out.getvalue())
        self.assertEqual(out.getvalue().encode("ascii"), _encode_text(logical, "\n"))
        self.assertNotEqual(out.getvalue().encode("ascii"), _encode_text(logical, "\r\n"))
        binary_lf = io.BytesIO()
        binary_lf.write(_encode_text(logical, "\n"))
        binary_crlf = io.BytesIO()
        binary_crlf.write(_encode_text(logical, "\r\n"))
        self.assertEqual(binary_lf.getvalue(), _encode_text(logical, "\n"))
        self.assertEqual(binary_crlf.getvalue(), _encode_text(logical, "\r\n"))
        self.assertNotEqual(binary_lf.getvalue(), binary_crlf.getvalue())
        translated = io.BytesIO()
        wrapper = io.TextIOWrapper(translated, encoding="ascii", newline=None)
        try:
            wrapper.write(logical)
            wrapper.flush()
        finally:
            wrapper.detach()
        self.assertEqual(translated.getvalue(), _encode_text(logical, _host_newline()))
        raw = io.BytesIO()
        untranslated = io.TextIOWrapper(raw, encoding="ascii", newline="")
        try:
            untranslated.write(logical)
            untranslated.flush()
        finally:
            untranslated.detach()
        self.assertEqual(raw.getvalue(), _encode_text(logical, "\n"))
        if _host_newline() == "\n":
            self.assertEqual(raw.getvalue(), translated.getvalue())
        else:
            self.assertNotEqual(raw.getvalue(), translated.getvalue())
