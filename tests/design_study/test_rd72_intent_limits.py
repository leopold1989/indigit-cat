"""Distance from one absolute intent to the frozen open boundary.

Power pairs below are an independent sign check. They do not choose a target.
"""

from __future__ import annotations

import hashlib
import inspect
import io
import json
import os
import subprocess
import tempfile
import unittest
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from tools.design_study.errors import ErrorCode, StudyError
from tools.qa.rd72_all_case_targets import all_case_targets
from tools.qa.rd72_design_intent import _STDIN_MAX, _intent
from tools.qa.rd72_intent_limits import intent_limits
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, accept_target, parse_target, scrub
from tools.qa.rd72_proposal_screen import screen

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
NOTE = ROOT / "tools" / "qa" / "rd72" / "INTENT_LIMITS.md"
G = Fraction("9.80665")
SCENARIOS = ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12")


def intent(parameter: str, token: str, *, tail: bytes = b"") -> bytes:
    unit = "kg" if parameter == "mass-kg" else "m^2"
    body = (
        '{"schema":"rd72-design-intent-1","parameter":"'
        + parameter
        + '","target":"'
        + token
        + '","unit":"'
        + unit
        + '"}'
    )
    return body.encode("ascii") + tail


def recorded(value: object) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AssertionError("pilot number required")
    if isinstance(value, float):
        return Fraction(str(value))
    return Fraction(value)


def resistance(mass: Fraction, cda: Fraction, crr: Fraction, rho: Fraction, speed: Fraction) -> Fraction:
    """Full initial resistance power of one vehicle, written out here."""
    return (crr * mass * G + Fraction(1, 2) * rho * cda * speed * speed) * speed


def pilot_model() -> dict[str, object]:
    document = json.loads(PILOT.read_bytes().decode("utf-8"))
    baseline = document["baseline"]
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


def pair_margin(kind: str, target: Fraction, rho: Fraction, speed: Fraction, crr: Fraction, model: dict) -> Fraction:
    if kind == "mass-kg":
        ours = resistance(target, model["baseline_cda"], crr, rho, speed)
        other = resistance(model["baseline_mass"], model["lower_cda"], crr, rho, speed)
    else:
        ours = resistance(model["baseline_mass"], target, crr, rho, speed)
        other = resistance(model["lighter_mass"], model["baseline_cda"], crr, rho, speed)
    return other - ours


def finite_decimal(value: Fraction) -> bool:
    denominator = value.denominator
    for factor in (2, 5):
        while denominator % factor == 0:
            denominator //= factor
    return denominator == 1


def sign(value: Fraction) -> int:
    return (value > 0) - (value < 0)


class IntentLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.model = pilot_model()

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def test_entry_reuses_the_existing_parser_and_has_no_command(self) -> None:
        signature = inspect.signature(intent_limits)
        self.assertEqual(tuple(signature.parameters), ("path", "raw"))
        source = Path(inspect.getfile(intent_limits)).read_text(encoding="utf-8")
        for banned in ("argparse", "subprocess", "socket", "urllib", "place_teaching_grid", "make_plan", "propose(", "listdir"):
            self.assertNotIn(banned, source)
        note = NOTE.read_text(encoding="utf-8")
        self.assertIn("1540", note)
        self.assertIn("0.61", note)
        self.assertIn("1455.4", note)
        self.assertIn("不是", note)
        self.assertIn("v100_rr10", note)
        self.assertIn("v60_rr10", note)
        raw = intent("mass-kg", "1455")
        with patch("tools.qa.rd72_intent_limits._intent", wraps=_intent) as parsed, \
                patch("tools.qa.rd72_intent_limits.parse_target", wraps=parse_target) as targets, \
                patch("tools.qa.rd72_intent_limits.accept_target", wraps=accept_target) as accepted, \
                patch("tools.qa.rd72_intent_limits.all_case_targets", wraps=all_case_targets) as bounds:
            result = intent_limits(PILOT, raw)
        self.assertEqual(parsed.call_count, 1)
        self.assertEqual(targets.call_count, 1)
        self.assertEqual(accepted.call_count, 1)
        self.assertEqual(bounds.call_count, 1)
        self.assertEqual(result["schema"], "rd72-intent-limits-1")
        self.assertEqual(result["target_token"], "1455")
        self.assertEqual(result["target"], Fraction(1455))
        self.assertEqual(result["candidate_id"], "lighter")
        self.assertEqual(result["opponent_candidate_id"], "lower_drag")
        self.assertIs(result["opponent_unchanged"], True)
        self.assertEqual(result["intent_summary"]["intent_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["source_bytes"]["source_sha256"], EXPECTED_SHA256)
        self.assertEqual(result["definition_identity"]["study_identity"], EXPECTED_IDENTITY)
        self.assertNotEqual(result["source_bytes"]["source_sha256"], result["definition_identity"]["study_identity"])
        self.assertEqual(result["results"], "unknown")
        self.assertEqual(result["scientific_validation"], "unvalidated")
        self.assertEqual(result["source"], "assumed")
        self.assertEqual(result["invocations_started"], 0)
        self.assertIs(result["pilot_write_approved"], False)
        self.assertIs(result["further_runs_authorized"], False)
        upstream = all_case_targets(PILOT)
        self.assertEqual(result["assumptions"][:-1], upstream["assumptions"])
        self.assertIn("vehicle experiments", result["assumptions"][-1])

    def test_four_grid_directions_adjacent_failure_and_endpoint_split(self) -> None:
        cases = (
            ("mass-kg", "1455", True, False),
            ("mass-kg", "1456", False, False),
            ("drag-area-m2", "0.615", True, False),
            ("drag-area-m2", "0.616", False, False),
            ("mass-kg", "1446", True, True),
            ("mass-kg", "1447", True, False),
            ("drag-area-m2", "0.607", True, True),
            ("drag-area-m2", "0.608", True, False),
            ("drag-area-m2", "0.61", True, False),
            ("mass-kg", "1540", False, False),
        )
        upstream = all_case_targets(PILOT)
        for parameter, token, nominal_pass, stress_pass in cases:
            result = intent_limits(PILOT, intent(parameter, token))
            self.assertEqual(result["target_token"], token)
            self.assertEqual(result["target"], Fraction(Decimal(token)))
            key = "mass_against_unchanged_lower_drag" if parameter == "mass-kg" else "cda_against_unchanged_lighter"
            for aperture, passed in (("nominal_density", nominal_pass), ("declared_density_stress", stress_pass)):
                view = result["apertures"][aperture]
                design = upstream["apertures"][aperture]["designs"][key]
                self.assertIs(view["all_rows_strict"], passed)
                self.assertEqual(len(view["rows"]), 4 if aperture == "nominal_density" else 8)
                self.assertIs(view["not_an_additional_execution"], True)
                self.assertIs(view["not_a_measured_uncertainty"], True)
                margins = []
                for row in view["rows"]:
                    source = next(
                        item for item in design["rows"]
                        if item["scenario_id"] == row["scenario_id"] and item["density_kg_m3"] == row["density_kg_m3"]
                    )
                    self.assertEqual(row["open_boundary"], source["critical_absolute_target"])
                    self.assertEqual(row["parameter_margin"], source["critical_absolute_target"] - Fraction(Decimal(token)))
                    self.assertNotIn("margin_W", row)
                    margins.append(row["parameter_margin"])
                minimum = view["minimum_parameter_margin"]
                self.assertEqual(minimum["margin"], min(margins))
                self.assertEqual(minimum["unit"], result["unit"])
                self.assertNotIn("margin_W", minimum)
                self.assertNotIn("W", minimum["unit"])
                tied = [
                    {"scenario_id": row["scenario_id"], "density_kg_m3": row["density_kg_m3"]}
                    for row in view["rows"]
                    if row["parameter_margin"] == minimum["margin"]
                ]
                self.assertEqual(minimum["ties"], sorted(tied, key=lambda item: (item["scenario_id"], item["density_kg_m3"])))
                self.assertEqual(view["all_rows_strict"], minimum["margin"] > 0 and all(item > 0 for item in margins))
                grid = view["teaching_grid_power_margin"]
                self.assertEqual(grid["applies_to"], "teaching_grid_target_not_the_submitted_target")
                self.assertEqual(grid["grid_target_token"], design["target_token"])
                self.assertEqual(grid["margin_W"], design["worst_power_margin_W"])
                self.assertIs(type(grid["margin_W"]), Fraction)
                self.assertNotEqual(grid["margin_W"], minimum["margin"])
            other = "drag-area-m2" if parameter == "mass-kg" else "mass-kg"
            self.assertEqual(result["parameter"], parameter)
            self.assertNotEqual(result["parameter"], other)

    def test_legal_off_grid_token_and_both_sides_of_the_critical(self) -> None:
        near = (
            ("mass-kg", "1455.4", "nominal_density", "v100_rr10", True),
            ("mass-kg", "1455.5", "nominal_density", "v100_rr10", False),
            ("drag-area-m2", "0.6154", "nominal_density", "v60_rr12", True),
            ("drag-area-m2", "0.6155", "nominal_density", "v60_rr12", False),
            ("mass-kg", "1446.5", "declared_density_stress", "v100_rr10", True),
            ("mass-kg", "1446.6", "declared_density_stress", "v100_rr10", False),
            ("drag-area-m2", "0.6076", "declared_density_stress", "v60_rr12", True),
            ("drag-area-m2", "0.6077", "declared_density_stress", "v60_rr12", False),
        )
        step = {"mass-kg": Fraction(1), "drag-area-m2": Fraction(1, 1000)}
        for parameter, token, aperture, scenario, below in near:
            target = Fraction(Decimal(token))
            self.assertNotEqual(target % step[parameter], 0)
            result = intent_limits(PILOT, intent(parameter, token))
            self.assertEqual(result["target_token"], token)
            self.assertEqual(result["target"], target)
            snapped = intent_limits(PILOT, intent(parameter, "1455" if parameter == "mass-kg" else "0.615"))
            row = next(
                item for item in result["apertures"][aperture]["rows"]
                if item["scenario_id"] == scenario and item["parameter_margin"] == min(
                    piece["parameter_margin"] for piece in result["apertures"][aperture]["rows"]
                )
            )
            grid_row = next(
                item for item in snapped["apertures"][aperture]["rows"]
                if item["scenario_id"] == row["scenario_id"] and item["density_kg_m3"] == row["density_kg_m3"]
            )
            self.assertEqual(row["parameter_margin"], row["open_boundary"] - target)
            self.assertNotEqual(row["parameter_margin"], grid_row["parameter_margin"])
            self.assertEqual(row["parameter_margin"] > 0, below)
        spelled = intent_limits(PILOT, intent("mass-kg", "1455.0"))
        plain = intent_limits(PILOT, intent("mass-kg", "1455"))
        self.assertEqual(spelled["target"], plain["target"])
        self.assertEqual(spelled["target_token"], "1455.0")
        self.assertNotEqual(spelled["intent_summary"]["intent_sha256"], plain["intent_summary"]["intent_sha256"])
        self.assertEqual(
            [item["parameter_margin"] for item in spelled["apertures"]["nominal_density"]["rows"]],
            [item["parameter_margin"] for item in plain["apertures"]["nominal_density"]["rows"]],
        )

    def test_independent_power_sign_does_not_choose_the_parameter_row(self) -> None:
        model = self.model
        scenarios = {item["scenario_id"]: item for item in model["scenarios"]}
        samples = (
            ("mass-kg", "1000"),
            ("mass-kg", "1455"),
            ("mass-kg", "1456"),
            ("mass-kg", "1540"),
            ("drag-area-m2", "0.61"),
            ("drag-area-m2", "0.615"),
            ("drag-area-m2", "0.616"),
        )
        saw_distinct_rows = False
        for parameter, token in samples:
            result = intent_limits(PILOT, intent(parameter, token))
            for aperture, densities in (
                ("nominal_density", (model["rho"],)),
                ("declared_density_stress", (model["rho_lo"], model["rho_hi"])),
            ):
                view = result["apertures"][aperture]
                powers = []
                for row in view["rows"]:
                    scene = scenarios[row["scenario_id"]]
                    power = pair_margin(parameter, result["target"], row["density_kg_m3"], scene["speed"], scene["crr"], model)
                    self.assertEqual(sign(power), sign(row["parameter_margin"]))
                    self.assertEqual(pair_margin(
                        parameter, row["open_boundary"], row["density_kg_m3"], scene["speed"], scene["crr"], model,
                    ), 0)
                    powers.append((power, row["scenario_id"], row["density_kg_m3"]))
                parameter_row = min(
                    view["rows"],
                    key=lambda item: (item["parameter_margin"], item["scenario_id"], item["density_kg_m3"]),
                )
                power_row = min(powers)
                self.assertEqual(
                    view["minimum_parameter_margin"]["ties"][0]["scenario_id"],
                    parameter_row["scenario_id"],
                )
                if (parameter_row["scenario_id"], parameter_row["density_kg_m3"]) != (power_row[1], power_row[2]):
                    saw_distinct_rows = True
                    self.assertEqual(parameter, "mass-kg")
                    self.assertEqual(token, "1000")
                self.assertEqual(set(densities), set(view["densities_kg_m3"]))
        self.assertIs(saw_distinct_rows, True)

    def test_exact_equality_is_not_a_representable_token(self) -> None:
        result = intent_limits(PILOT, intent("mass-kg", "1455"))
        model = self.model
        scenes = {item["scenario_id"]: item for item in model["scenarios"]}
        for view in result["apertures"].values():
            for row in view["rows"]:
                self.assertIs(finite_decimal(row["open_boundary"]), False)
                scene = scenes[row["scenario_id"]]
                self.assertEqual(pair_margin(
                    "mass-kg", row["open_boundary"], row["density_kg_m3"], scene["speed"], scene["crr"], model,
                ), 0)
                self.assertEqual(row["open_boundary"] - row["open_boundary"], 0)
                self.assertNotEqual(row["parameter_margin"], 0)

    def test_original_proposal_and_nominal_screen_agree_on_the_sign(self) -> None:
        model = self.model
        scenes = {item["scenario_id"]: item for item in model["scenarios"]}
        checked = (
            ("mass_kg", "mass-kg", "1540", False),
            ("mass_kg", "mass-kg", "1455", True),
            ("mass_kg", "mass-kg", "1456", False),
            ("drag_area_m2", "drag-area-m2", "0.61", True),
        )
        for field, parameter, token, nominal_pass in checked:
            proposal = propose(PILOT, **{field: token})
            viewed = screen(PILOT, **{field: token})
            result = intent_limits(PILOT, intent(parameter, token))
            self.assertEqual(proposal["affected_case_count"], 4)
            self.assertEqual(proposal["unchanged_case_count"], 8)
            self.assertEqual(proposal["scientific_validation"], "unvalidated")
            self.assertEqual(proposal["results"], "unknown")
            self.assertEqual(proposal["invocations_started"], 0)
            self.assertIs(proposal["further_runs_authorized"], False)
            self.assertEqual(proposal["original"]["study_identity"], result["definition_identity"]["study_identity"])
            self.assertEqual(proposal["original"]["source_sha256"], result["source_bytes"]["source_sha256"])
            self.assertEqual(viewed["source"], "assumed")
            self.assertEqual(viewed["scientific_validation"], "unvalidated")
            self.assertEqual(len(viewed["scenarios"]), 4)
            self.assertIs(result["apertures"]["nominal_density"]["all_rows_strict"], nominal_pass)
            for scenario in viewed["scenarios"]:
                row = next(
                    item for item in result["apertures"]["nominal_density"]["rows"]
                    if item["scenario_id"] == scenario["scenario_id"]
                )
                scene = scenes[scenario["scenario_id"]]
                power = pair_margin(parameter, result["target"], model["rho"], scene["speed"], scene["crr"], model)
                self.assertEqual(sign(power), sign(row["parameter_margin"]))
                self.assertEqual(scenario["margin_after_W"] > 0, power > 0)
                self.assertEqual(scenario["margin_after_W"] < 0, power < 0)

    def test_syntax_identity_and_diagnostics_do_not_echo(self) -> None:
        legal = intent("mass-kg", "1455")
        rejected = (
            legal[:-1] + b',"extra":"1"}',
            legal.replace(b'"schema"', b'"schema":"rd72-design-intent-1","schema"', 1),
            intent("mass-kg", "1455").replace(b'"kg"', b'"m^2"'),
            b"\xef\xbb\xbf" + legal,
            intent("mass-kg", "14\r\r\n55"),
            b"",
            intent("mass-kg", "1550"),
            intent("mass-kg", "1600"),
            intent("mass-kg", "999"),
            intent("drag-area-m2", "0.62"),
            intent("mass-kg", "1455.1234567890123"),
        )
        for raw in rejected[:6]:
            with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")):
                with self.assertRaises(StudyError) as caught:
                    intent_limits(PILOT, raw)
            self.assertEqual(caught.exception.path, "$intent")
            self.assertNotIn(str(PILOT), str(caught.exception))
            if raw:
                try:
                    text = raw.decode("utf-8")
                except UnicodeError:
                    text = ""
                if text:
                    self.assertNotIn(text, str(caught.exception))
        for raw in rejected[6:]:
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, raw)
            rendered = str(caught.exception)
            self.assertNotIn(str(PILOT), rendered)
            self.assertNotIn(PILOT.name, rendered)
            self.assertNotIn(raw.decode("ascii"), rendered)
        with patch("tools.qa.rd72_intent_limits.all_case_targets", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError) as runtime:
                intent_limits(PILOT, legal)
        self.assertEqual(str(runtime.exception), "boom")
        with patch("tools.qa.rd72_intent_limits.all_case_targets", side_effect=SystemExit(7)):
            with self.assertRaises(SystemExit):
                intent_limits(PILOT, legal)
        with self.assertRaises(TypeError):
            intent_limits(PILOT, legal.decode("ascii"))
        with self.assertRaises(TypeError):
            intent_limits(os.fspath(PILOT), legal)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            forged = self.pilot_bytes.replace(b"Assumed", b"assumxx", 1)
            crlf = self.pilot_bytes.replace(b"\n", b"\r\n")
            crcrlf = self.pilot_bytes.replace(b"\n", b"\r\r\n")
            self.assertNotEqual(hashlib.sha256(forged).hexdigest(), EXPECTED_SHA256)
            self.assertEqual(crlf.replace(b"\r\n", b"\n"), self.pilot_bytes)
            self.assertNotEqual(crcrlf, crlf)
            for name, payload in (("forged.json", forged), ("crlf.json", crlf), ("crcrlf.json", crcrlf)):
                path = root / name
                path.write_bytes(payload)
                with self.assertRaises(StudyError) as caught:
                    intent_limits(path, legal)
                rendered = str(caught.exception)
                self.assertIn("SHA-256", rendered)
                self.assertNotIn(str(path), rendered)
                self.assertNotIn(name, rendered)
                self.assertNotIn(legal.decode("ascii"), rendered)
            directory = root / "pilot-dir"
            directory.mkdir()
            with patch("os.listdir", side_effect=AssertionError("listed")):
                with self.assertRaises(StudyError) as caught:
                    intent_limits(directory, legal)
            rendered = str(caught.exception)
            self.assertNotIn(directory.name, rendered)
            self.assertNotIn(str(directory), rendered)
        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")):
            with self.assertRaises(StudyError) as caught:
                intent_limits(Path("https://example.invalid/pilot.json"), legal)
        self.assertNotIn("example.invalid", str(caught.exception))
        with patch("tools.qa.rd72_all_case_targets.require_label", side_effect=StudyError(
            ErrorCode.INPUT, "$.candidates.lighter.overrides.mass-kg", "measured source or calibration is rejected",
        )):
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, legal)
        self.assertIn("measured", caught.exception.reason)
        self.assertNotIn(legal.decode("ascii"), str(caught.exception))

    def test_one_load_and_the_result_cannot_authorize(self) -> None:
        from tools.qa.rd72_proposal_input import read_bounded_bytes as real_read

        calls = {"read": 0, "plan": 0}
        from tools.design_study.planning import make_plan as real_plan

        def read(path, **kwargs):
            calls["read"] += 1
            return real_read(path, **kwargs)

        def plan(definition):
            calls["plan"] += 1
            return real_plan(definition)

        raw = intent("mass-kg", "1455.4")
        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", read), \
                patch("tools.qa.rd72_all_case_targets.make_plan", plan), \
                patch("tools.qa.rd72_proposal.propose", side_effect=AssertionError("proposed")), \
                patch("tools.qa.rd72_design_intent.propose", side_effect=AssertionError("proposed")):
            result = intent_limits(PILOT, raw)
        self.assertEqual(calls, {"read": 1, "plan": 1})
        self.assertEqual(result["target_token"], "1455.4")
        self.assertIs(result["further_runs_authorized"], False)
        self.assertIs(result["pilot_write_approved"], False)
        self.assertEqual(result["invocations_started"], 0)
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)
        ask = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1455","unit":"kg","further_runs_authorized":"true"}'
        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")):
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, ask)
        self.assertEqual(caught.exception.path, "$intent")
        self.assertNotIn("further_runs_authorized", str(caught.exception))

    def test_lf_crlf_and_illegal_crcrlf_stay_distinct(self) -> None:
        self.assertNotIn(b"\r", self.pilot_bytes)
        self.assertTrue(self.pilot_bytes.endswith(b"\n"))
        self.assertEqual(hashlib.sha256(self.pilot_bytes).hexdigest(), EXPECTED_SHA256)
        attribute = subprocess.run(
            ["git", "check-attr", "text", "--", "tools/qa/rd72/pilot.json"],
            cwd=ROOT, check=True, capture_output=True,
        )
        self.assertIn(b"text: unset", attribute.stdout)
        blob = subprocess.run(
            ["git", "rev-parse", "HEAD:tools/qa/rd72/pilot.json"],
            cwd=ROOT, check=True, capture_output=True,
        )
        hashed = subprocess.run(
            ["git", "hash-object", "--", "tools/qa/rd72/pilot.json"],
            cwd=ROOT, check=True, capture_output=True,
        )
        self.assertEqual(blob.stdout.strip(), hashed.stdout.strip())
        text = io.StringIO()
        text.write("line\n")
        self.assertEqual(text.getvalue().encode("utf-8"), b"line\n")
        binary = io.BytesIO()
        binary.write(b"line\r\n")
        self.assertEqual(binary.getvalue(), b"line\r\n")
        self.assertNotEqual(binary.getvalue(), text.getvalue().encode("utf-8"))
        wrapped = io.BytesIO()
        handle = io.TextIOWrapper(wrapped, encoding="utf-8", newline=None)
        handle.write("line\n")
        handle.flush()
        self.assertEqual(wrapped.getvalue(), b"line" + os.linesep.encode("ascii"))
        lf = intent("mass-kg", "1455", tail=b"\n")
        crlf = intent("mass-kg", "1455", tail=b"\r\n")
        left = intent_limits(PILOT, lf)
        right = intent_limits(PILOT, crlf)
        self.assertEqual(left["target"], right["target"])
        self.assertNotEqual(left["intent_summary"]["intent_sha256"], right["intent_summary"]["intent_sha256"])
        self.assertEqual(left["intent_summary"]["intent_sha256"], hashlib.sha256(lf).hexdigest())
        self.assertEqual(right["intent_summary"]["intent_sha256"], hashlib.sha256(crlf).hexdigest())
        illegal = intent("mass-kg", "14\r\r\n55")
        self.assertNotEqual(illegal, lf)
        self.assertNotEqual(illegal, crlf)
        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")):
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, illegal)
        self.assertEqual(caught.exception.path, "$intent")
        self.assertNotIn(b"\r\r\n", str(caught.exception).encode("utf-8"))

    def test_byte_ceiling_uses_stdin_max_before_decode(self) -> None:
        self.assertEqual(_STDIN_MAX, 4096)
        source = Path(inspect.getfile(intent_limits)).read_text(encoding="utf-8")
        self.assertLess(source.index("len(raw) > _STDIN_MAX"), source.index("parameter, token = _intent(raw)"))
        self.assertNotIn("strip(", source)
        body = intent("mass-kg", "1455")
        plain = intent_limits(PILOT, body)

        def sized(count: int, tail: bytes = b"", *, lead: bytes = b"") -> bytes:
            filler = count - len(body) - len(tail) - len(lead)
            self.assertGreaterEqual(filler, 0)
            raw = lead + body + (b" " * filler) + tail
            self.assertEqual(len(raw), count)
            return raw

        accepted = (
            sized(4095),
            sized(4096),
            sized(4096, b"\n"),
            sized(4096, b"\r\n"),
            sized(4096, b"\r\r\n"),
            sized(4096, lead=b" \t"),
        )
        from tools.qa.rd72_proposal_input import read_bounded_bytes as real_read

        digests = []
        for raw in accepted:
            calls = {"read": 0}

            def read(path, **kwargs):
                calls["read"] += 1
                return real_read(path, **kwargs)

            with patch("tools.qa.rd72_intent_limits._intent", wraps=_intent) as parsed, \
                    patch("tools.qa.rd72_proposal_input.read_bounded_bytes", read), \
                    patch("tools.qa.rd72_intent_limits.all_case_targets", wraps=all_case_targets) as bounds:
                result = intent_limits(PILOT, raw)
            self.assertEqual(parsed.call_count, 1)
            self.assertEqual(bounds.call_count, 1)
            self.assertEqual(calls["read"], 1)
            self.assertEqual(result["target"], plain["target"])
            self.assertIs(type(result["target"]), Fraction)
            self.assertEqual(result["target_token"], "1455")
            self.assertEqual(result["intent_summary"]["target"], "1455")
            self.assertEqual(result["intent_summary"]["schema"], "rd72-design-intent-1")
            self.assertEqual(result["intent_summary"]["intent_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertNotEqual(result["intent_summary"]["intent_sha256"], hashlib.sha256(body).hexdigest())
            self.assertEqual(result["scientific_validation"], "unvalidated")
            self.assertEqual(
                [item["parameter_margin"] for item in result["apertures"]["nominal_density"]["rows"]],
                [item["parameter_margin"] for item in plain["apertures"]["nominal_density"]["rows"]],
            )
            digests.append(result["intent_summary"]["intent_sha256"])
        self.assertEqual(len(set(digests)), len(accepted))

        def reject(raw: bytes) -> StudyError:
            with patch("tools.qa.rd72_intent_limits._intent", side_effect=AssertionError("decoded")), \
                    patch("tools.qa.rd72_intent_limits.all_case_targets", side_effect=AssertionError("targets")), \
                    patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")), \
                    patch("tools.qa.rd72_intent_limits.hashlib.sha256", side_effect=AssertionError("hashed")):
                with self.assertRaises(StudyError) as caught:
                    intent_limits(PILOT, raw)
            self.assertEqual(caught.exception.code, ErrorCode.INPUT)
            self.assertEqual(caught.exception.path, "$intent")
            self.assertEqual(caught.exception.reason, "invalid design intent")
            rendered = str(caught.exception)
            self.assertNotIn(str(PILOT), rendered)
            if not raw.startswith(b"\xff"):
                self.assertNotIn(body.decode("ascii"), rendered)
            return caught.exception

        reject(b"")
        for tail in (b"", b" ", b"\n", b"\r\n", b"\r\r\n"):
            reject(sized(4097, tail))
        reject(b"\xff" * 4097)
        with patch("tools.qa.rd72_intent_limits._intent", wraps=_intent) as parsed, \
                patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")):
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, b"\xff" * 4096)
        self.assertEqual(parsed.call_count, 1)
        self.assertEqual(caught.exception.path, "$intent")
        with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", side_effect=AssertionError("read")), \
                patch("tools.qa.rd72_intent_limits.all_case_targets", side_effect=AssertionError("targets")):
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, b" " * 4096)
        self.assertEqual(caught.exception.path, "$intent")
        with self.assertRaises(TypeError):
            intent_limits(PILOT, body.decode("ascii"))
        with self.assertRaises(TypeError):
            intent_limits(PILOT, bytearray(body))

    def test_short_filenames_keep_parameter_diagnostics(self) -> None:
        def parent_damage(text: str, path: Path, raw: bytes) -> str:
            cleaned = scrub(text, path)
            name = path.name
            if name and name not in {".", ".."}:
                cleaned = cleaned.replace(name, "$input")
            try:
                decoded = raw.decode("utf-8")
            except UnicodeError:
                decoded = ""
            if decoded:
                cleaned = cleaned.replace(decoded, "$intent")
            return cleaned

        samples = (
            intent("mass-kg", "999"),
            intent("mass-kg", "1550"),
            intent("mass-kg", "1600"),
            intent("drag-area-m2", "0.62"),
        )
        canonical = []
        for raw in samples:
            with self.assertRaises(StudyError) as caught:
                intent_limits(PILOT, raw)
            canonical.append(caught.exception)
        self.assertEqual(canonical[0].path, "--mass-kg")
        self.assertIn("[1000.0, 2000.0]", canonical[0].reason)
        self.assertNotIn("$input", canonical[0].path)
        self.assertNotIn("$input", canonical[0].reason)

        names = ("a", "e", "target", "mass", "kg", "range", "0", "1000", "m")
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            secret = root / "s3cr3t-token"
            nested = secret / "sub"
            nested.mkdir(parents=True)
            copies = []
            for name in names:
                path = secret / name
                path.write_bytes(self.pilot_bytes)
                copies.append(path)
            spaced = secret / "pilot copy.json"
            spaced.write_bytes(self.pilot_bytes)
            longer = secret / ("frozen-pilot-" + ("n" * 40) + ".json")
            longer.write_bytes(self.pilot_bytes)
            relative = nested / "kg"
            relative.write_bytes(self.pilot_bytes)
            for path, raw, expected in (
                (copy, sample, canon)
                for copy in copies
                for sample, canon in zip(samples, canonical)
            ):
                with self.assertRaises(StudyError) as caught:
                    intent_limits(path, raw)
                self.assertEqual(caught.exception.code, expected.code)
                self.assertEqual(caught.exception.path, expected.path)
                self.assertEqual(caught.exception.reason, expected.reason)
                rendered = str(caught.exception)
                self.assertNotIn(str(path), rendered)
                self.assertNotIn("s3cr3t-token", rendered)
                self.assertNotIn(raw.decode("ascii"), rendered)
                if expected.path == "--mass-kg" and path.name in {"a", "e", "target", "mass", "kg"}:
                    damaged_path = parent_damage(expected.path, path, raw)
                    damaged_reason = parent_damage(expected.reason, path, raw)
                    self.assertIn("$input", damaged_path + damaged_reason)
                    self.assertNotEqual(
                        caught.exception.path + caught.exception.reason,
                        damaged_path + damaged_reason,
                    )
            os.chdir(secret)
            try:
                for name, raw, expected in (
                    (name, sample, canon)
                    for name in ("a", "e", "target", "mass", "kg")
                    for sample, canon in zip(samples, canonical)
                ):
                    with self.assertRaises(StudyError) as caught:
                        intent_limits(Path(name), raw)
                    self.assertEqual(caught.exception.code, expected.code)
                    self.assertEqual(caught.exception.path, expected.path)
                    self.assertEqual(caught.exception.reason, expected.reason)
                    rendered = str(caught.exception)
                    self.assertNotIn(str((secret / name).resolve()), rendered)
                    self.assertNotIn("s3cr3t-token", rendered)
                    if expected.path == "--mass-kg":
                        bare = parent_damage(expected.path, Path(name), raw)
                        bare_reason = parent_damage(expected.reason, Path(name), raw)
                        self.assertIn("$input", bare + bare_reason)
                        self.assertNotEqual(
                            caught.exception.path + caught.exception.reason,
                            bare + bare_reason,
                        )
                self.assertEqual(scrub("--mass-kg", Path("a")), "--m$inputss-kg")
                with self.assertRaises(StudyError) as caught:
                    intent_limits(Path("sub") / "kg", samples[0])
                self.assertEqual(caught.exception.path, canonical[0].path)
                self.assertEqual(caught.exception.reason, canonical[0].reason)
                self.assertNotIn("s3cr3t-token", str(caught.exception))
            finally:
                os.chdir(previous)

            from tools.qa.rd72_proposal_input import read_bounded_bytes as real_read

            reused = intent("mass-kg", "1455")
            reference = intent_limits(PILOT, reused)
            calls = {"read": 0}

            def read_copy(path, **kwargs):
                calls["read"] += 1
                return real_read(path, **kwargs)

            with patch("tools.qa.rd72_proposal_input.read_bounded_bytes", read_copy):
                result = intent_limits(secret / "a", reused)
            self.assertEqual(calls["read"], 1)
            self.assertEqual(result["intent_summary"], reference["intent_summary"])
            for path in (secret / "a", spaced, longer, relative):
                result = intent_limits(path, reused)
                self.assertEqual(result["target"], reference["target"])
                self.assertIs(type(result["target"]), Fraction)
                self.assertEqual(result["target_token"], reference["target_token"])
                self.assertEqual(result["intent_summary"], reference["intent_summary"])
                self.assertEqual(result["parameter"], "mass-kg")
                self.assertEqual(result["scientific_validation"], "unvalidated")
                self.assertNotIn("s3cr3t-token", str(result))
                self.assertNotIn(str(path), str(result))
            with patch("tools.qa.rd72_all_case_targets.require_label", side_effect=StudyError(
                ErrorCode.INPUT,
                "$.candidates.lighter.overrides.mass-kg",
                "measured source or calibration is rejected",
            )):
                with self.assertRaises(StudyError) as caught:
                    intent_limits(secret / "a", reused)
            self.assertEqual(caught.exception.code, ErrorCode.INPUT)
            self.assertEqual(caught.exception.path, "$.candidates.lighter.overrides.mass-kg")
            self.assertEqual(caught.exception.reason, "measured source or calibration is rejected")
            self.assertNotIn("s3cr3t-token", str(caught.exception))
            damaged = parent_damage(caught.exception.path, secret / "a", reused)
            self.assertNotEqual(damaged, caught.exception.path)
            self.assertIn("$input", damaged)
            forged = secret / "a"
            forged.write_bytes(self.pilot_bytes.replace(b"Assumed", b"assumxx", 1))
            missing = secret / "absent-name"
            directory = secret / "e-dir"
            directory.mkdir()
            for path in (missing, directory, secret / "a b"):
                with self.assertRaises(StudyError) as caught:
                    intent_limits(path, reused)
                self.assertEqual(caught.exception.code, ErrorCode.IO)
                self.assertEqual(caught.exception.path, "$input")
                self.assertEqual(caught.exception.reason, "cannot read definition: $input")
                rendered = str(caught.exception)
                self.assertNotIn(path.name, rendered)
                self.assertNotIn(str(path), rendered)
                self.assertNotIn("s3cr3t-token", rendered)
            for leaf in ("a", "e", "target", "mass", "kg"):
                path = secret / "dirs" / leaf
                path.mkdir(parents=True)
                with self.assertRaises(StudyError) as caught:
                    intent_limits(path, reused)
                self.assertEqual(caught.exception.code, ErrorCode.IO)
                self.assertEqual(caught.exception.path, "$input")
                self.assertEqual(caught.exception.reason, "cannot read definition: $input")
                rendered = str(caught.exception)
                self.assertNotIn(str(path), rendered)
                self.assertNotIn("s3cr3t-token", rendered)
                if leaf in {"a", "e"}:
                    damaged = parent_damage("cannot read definition: " + leaf, path, reused)
                    self.assertNotEqual(damaged, caught.exception.reason)
                    self.assertIn("$input", damaged)
            with self.assertRaises(StudyError) as caught:
                intent_limits(forged, reused)
            self.assertIn("SHA-256", caught.exception.reason)
            self.assertEqual(caught.exception.reason, "input SHA-256 does not match the frozen pilot")
            self.assertNotIn("s3cr3t-token", str(caught.exception))
            self.assertNotIn(str(forged), str(caught.exception))
            self.assertNotIn("$input", caught.exception.reason)
            with patch("tools.qa.rd72_intent_limits.all_case_targets", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError) as runtime:
                    intent_limits(secret / "kg", reused)
            self.assertEqual(str(runtime.exception), "boom")


if __name__ == "__main__":
    unittest.main()
