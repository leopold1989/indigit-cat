"""Stdlib tests for tools.qa.rd72_crossover (RD72-G35). No native/network."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from unittest.mock import patch

from tools.qa import rd72_crossover as crossover
from tools.qa.rd72_interval_math import G, preferred, saving_drag, saving_mass

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
RHO = Fraction("1.225")
DM = Fraction(50)
DC = Fraction("0.03")
CRR_LO = Fraction("0.01")
CRR_HI = Fraction("0.012")
SPEED_V60 = Fraction("16.666666666666668")
SPEED_V100 = Fraction("27.77777777777778")


class CrossoverMathTests(unittest.TestCase):
    def test_v_star_squared_matches_algebra(self) -> None:
        for crr in (CRR_LO, CRR_HI):
            v_sq = crossover.speed_squared_critical(crr, RHO, DM, DC)
            self.assertEqual(v_sq, (2 * G * crr * DM) / (RHO * DC))
            # Exact tie at a perfect-square speed constructed for this Crr family.
            speed = Fraction(10)
            rho = (2 * G * crr * DM) / ((speed * speed) * DC)
            self.assertEqual(saving_mass(crr, speed, DM), saving_drag(speed, rho, DC))
            self.assertEqual(preferred(crr, speed, rho), "tie")

    def test_boundary_neighbors_by_exact_v_squared(self) -> None:
        v_lo_sq = crossover.speed_squared_critical(CRR_LO, RHO, DM, DC)
        v_hi_sq = crossover.speed_squared_critical(CRR_HI, RHO, DM, DC)
        # Speeds whose squares sit just below/above boundaries.
        below = Fraction(1)
        while below * below >= v_lo_sq:
            below = below / 2
        # grow below until just under
        speed_below = below
        while (speed_below * 2) * (speed_below * 2) < v_lo_sq:
            speed_below *= 2
        # binary refine not needed: pick Fraction speed with square near
        speed_below = Fraction(16)  # 256 < 266.84
        self.assertLess(speed_below * speed_below, v_lo_sq)
        row = crossover.classify_speed(
            speed_below, crr_lo=CRR_LO, crr_hi=CRR_HI, v_lo_sq=v_lo_sq, v_hi_sq=v_hi_sq, rho=RHO
        )
        self.assertEqual(row["relation"], "below_both_boundaries")
        self.assertEqual(row["preferred_at_crr_lo"], "lighter")
        self.assertEqual(row["preferred_at_crr_hi"], "lighter")
        self.assertFalse(row["assumption_flip"])

        mid = Fraction(17)  # 289 between 266.8 and 320.2
        self.assertTrue(v_lo_sq < mid * mid < v_hi_sq)
        row = crossover.classify_speed(
            mid, crr_lo=CRR_LO, crr_hi=CRR_HI, v_lo_sq=v_lo_sq, v_hi_sq=v_hi_sq, rho=RHO
        )
        self.assertEqual(row["relation"], "between_boundaries")
        self.assertTrue(row["assumption_flip"])
        self.assertEqual(row["preferred_at_crr_lo"], "lower_drag")
        self.assertEqual(row["preferred_at_crr_hi"], "lighter")

        above = Fraction(18)  # 324 > 320.2
        self.assertGreater(above * above, v_hi_sq)
        row = crossover.classify_speed(
            above, crr_lo=CRR_LO, crr_hi=CRR_HI, v_lo_sq=v_lo_sq, v_hi_sq=v_hi_sq, rho=RHO
        )
        self.assertEqual(row["relation"], "above_both_boundaries")
        self.assertEqual(row["preferred_at_crr_lo"], "lower_drag")
        self.assertEqual(row["preferred_at_crr_hi"], "lower_drag")

    def test_exact_boundary_marks_tie_without_display_rounding(self) -> None:
        v_lo_sq = crossover.speed_squared_critical(CRR_LO, RHO, DM, DC)
        v_hi_sq = crossover.speed_squared_critical(CRR_HI, RHO, DM, DC)
        # Use a speed whose square equals the boundary exactly via Fraction sqrt of perfect square —
        # invent speed = sqrt(v_lo_sq) only when perfect; else classify by injecting equality path:
        # classify_speed compares speed*speed == v_lo_sq, so construct speed with that property
        # by using Fraction whose square is exactly v_lo_sq when radicand is perfect square ratio.
        # For 28019/105, not a perfect square — simulate boundary by calling with speed such that
        # we patch... Better: use classify on a synthetic speed Fraction(0) invalid, and unit-test
        # the equality branch via a handcrafted pair where v_sq is a perfect square.
        crr = Fraction(1, 100)
        # Choose rho, dm, dc so v_sq is a perfect square Fraction.
        # v_sq = 2*g*crr*dm/(rho*dc) = 100 -> speed 10
        # Solve rho = 2*g*crr*dm/(v_sq*dc)
        v_sq = Fraction(100)
        rho = (2 * G * crr * DM) / (v_sq * DC)
        speed = Fraction(10)
        self.assertEqual(speed * speed, crossover.speed_squared_critical(crr, rho, DM, DC))
        self.assertEqual(saving_mass(crr, speed, DM), saving_drag(speed, rho, DC))
        self.assertEqual(preferred(crr, speed, rho), "tie")
        hi = crr + Fraction("0.002")
        v_hi = crossover.speed_squared_critical(hi, rho, DM, DC)
        row = crossover.classify_speed(
            speed, crr_lo=crr, crr_hi=hi, v_lo_sq=v_sq, v_hi_sq=v_hi, rho=rho
        )
        self.assertEqual(row["relation"], "at_lower_crr_boundary")
        self.assertEqual(row["preferred_at_crr_lo"], "tie")
        self.assertEqual(row["preferred_at_crr_hi"], "lighter")
        self.assertFalse(row["assumption_flip"])
        self.assertTrue(row["boundary_tie"])
        # Display rounding would make nearby floats look equal — still classified by v^2.
        near = speed + Fraction(1, 10**12)
        self.assertNotEqual(near * near, v_sq)
        row2 = crossover.classify_speed(
            near, crr_lo=crr, crr_hi=hi, v_lo_sq=v_sq, v_hi_sq=v_hi, rho=rho
        )
        self.assertNotEqual(row2["relation"], "at_lower_crr_boundary")

    def test_pilot_four_choice_samples(self) -> None:
        result = crossover.analyze(PILOT)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["study_identity"], crossover.EXPECTED_STUDY_IDENTITY)
        by_speed = {Fraction(s["speed"]["m_s"]["numerator"], s["speed"]["m_s"]["denominator"]): s for s in result["pilot_speed_samples"]}
        # Two unique speeds
        self.assertEqual(len(result["pilot_speed_samples"]), 2)
        v60 = result["pilot_speed_samples"][0]
        v100 = result["pilot_speed_samples"][1]
        self.assertEqual(sorted(v60["scenario_ids"]), ["v60_rr10", "v60_rr12"])
        self.assertEqual(v60["relation"], "between_boundaries")
        self.assertTrue(v60["assumption_flip"])
        self.assertFalse(v60["boundary_tie"])
        self.assertEqual(v60["preferred_at_crr_lo"], "lower_drag")
        self.assertEqual(v60["preferred_at_crr_hi"], "lighter")
        self.assertEqual(v100["relation"], "above_both_boundaries")
        self.assertFalse(v100["assumption_flip"])
        self.assertFalse(v100["boundary_tie"])
        self.assertEqual(result["input"], "$input")
        by_id = {r["id"]: r for r in result["regions"]}
        self.assertFalse(by_id["at_lower_crr_boundary"]["assumption_flip"])
        self.assertTrue(by_id["at_lower_crr_boundary"]["boundary_tie"])
        self.assertTrue(by_id["between_boundaries"]["assumption_flip"])
        # Literal pilot speeds preserved
        self.assertEqual(
            Fraction(v60["speed"]["m_s"]["numerator"], v60["speed"]["m_s"]["denominator"]),
            SPEED_V60,
        )
        self.assertEqual(
            Fraction(v100["speed"]["m_s"]["numerator"], v100["speed"]["m_s"]["denominator"]),
            SPEED_V100,
        )


class CrossoverCliTests(unittest.TestCase):
    def _run(self, argv: list[str], *, stdin=None) -> tuple[int, dict | None, str]:
        stdout = StringIO()
        stderr = StringIO()
        with patch("sys.stdin", stdin or StringIO()), redirect_stdout(stdout), redirect_stderr(stderr):
            code = crossover.main(argv)
        text = stdout.getvalue()
        payload = json.loads(text) if text.strip() else None
        return code, payload, stderr.getvalue()

    def test_cli_ok_pilot(self) -> None:
        code, payload, err = self._run(["--input", str(PILOT)])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(payload["command_status"], "ok")
        self.assertEqual(payload["schema"], "rd72-crossover-1")
        self.assertEqual(payload["input"], "$input")
        self.assertNotIn("MEAS_PATH", json.dumps(payload))

    def test_input_sha_bound_to_snapshot_not_reread(self) -> None:
        """#180: digest must match the bytes used for parse, not a later rewrite."""
        import hashlib
        from tools.qa import study_plan_input

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "MEAS_PATH_PRIVATE.json"
            original = PILOT.read_bytes()
            path.write_bytes(original)
            expected = hashlib.sha256(original).hexdigest()
            real_load = study_plan_input.load_side_snapshot

            def load_once(p: Path):
                digest, definition, plan = real_load(p)
                # TOCTOU probe: rewrite file after the snapshot was taken.
                path.write_text("{}", encoding="utf-8")
                return digest, definition, plan

            with patch("tools.qa.rd72_crossover.load_side_snapshot", side_effect=load_once):
                result = crossover.analyze(path)
            self.assertEqual(result["command_status"], "ok")
            self.assertEqual(result["input_sha256"], expected)
            self.assertEqual(result["input"], "$input")
            self.assertNotEqual(result["input_sha256"], hashlib.sha256(b"{}").hexdigest())

    def test_rejects_missing_and_bad_identity(self) -> None:
        code, payload, _ = self._run(["--input", str(ROOT / "no-such-pilot.json")])
        self.assertEqual(code, 2)
        self.assertEqual(payload["command_status"], "failed")
        with tempfile.TemporaryDirectory() as tmp:
            doc = json.loads(PILOT.read_text(encoding="utf-8"))
            # Keep Δm/ΔCdA valid so bind_study passes; identity must still miss the frozen pilot.
            doc["baseline"]["air-density-kg-m3"]["value"] = 1.226
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            code, payload, _ = self._run(["--input", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("study_identity", payload["error"]["path"])

    def test_rejects_nonfinite_and_one_crr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = json.loads(PILOT.read_text(encoding="utf-8"))
            for scenario in doc["scenarios"]:
                scenario["overrides"]["rolling-coefficient"]["value"] = 0.01
            path = Path(tmp) / "one.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            code, payload, _ = self._run(["--input", str(path)])
            self.assertEqual(code, 2)
            self.assertEqual(payload["command_status"], "failed")

    def test_restricted_encoding_stdout(self) -> None:
        buffer = BytesIO()
        wrapper = TextIOWrapper(buffer, encoding="ascii", errors="strict")
        with patch("sys.stdout", wrapper):
            code = crossover.main(["--input", str(PILOT)])
            wrapper.flush()
        self.assertEqual(code, 0)
        json.loads(buffer.getvalue().decode("ascii"))

    def test_v0_not_valid_region(self) -> None:
        v_lo_sq = crossover.speed_squared_critical(CRR_LO, RHO, DM, DC)
        v_hi_sq = crossover.speed_squared_critical(CRR_HI, RHO, DM, DC)
        row = crossover.classify_speed(
            Fraction(0), crr_lo=CRR_LO, crr_hi=CRR_HI, v_lo_sq=v_lo_sq, v_hi_sq=v_hi_sq, rho=RHO
        )
        self.assertEqual(row["relation"], "invalid_nonpositive_speed")


class IntervalStillOk(unittest.TestCase):
    def test_interval_discover_smoke(self) -> None:
        from tools.qa import rd72_interval as interval

        result = interval.analyze(PILOT, "0.010", "0.012")
        self.assertEqual(result["command_status"], "ok")


if __name__ == "__main__":
    unittest.main()
