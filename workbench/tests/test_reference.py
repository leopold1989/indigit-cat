"""Run: python -m unittest discover -s workbench/tests -p test_reference.py -v.

Analytic oracles use only their stated smooth regimes. Local Node comparisons
exercise implementation/serialization agreement, not real-vehicle validation.
THREE_WORKBENCH_SRC may point to the frozen sibling source during development.
"""

import copy
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import unittest

REFERENCE_PATH = Path(__file__).resolve().parents[1] / "reference.py"
SPEC = importlib.util.spec_from_file_location("reference", REFERENCE_PATH)
ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ref)


def config():
    vehicle = dict(mass=1000., wheelInertia=10., wheelRadius=.5, torque=100.,
                   power=500000., ratio=5., efficiency=.8, friction=1.4,
                   rolling=0., cd=0., frontalArea=2.,
                   rear=dict(enabled=False, area=.4, span=1.6, angleDeg=8.),
                   side=dict(enabled=False, area=.1, span=.45, angleDeg=6.))
    return dict(duration=1., dt=.01, sampleDt=.02, initialSpeed=2.,
                density=1.225, headwind=0., grade=0.,
                A=copy.deepcopy(vehicle), B=copy.deepcopy(vehicle))


def constant_force_envelope():
    """Closed-form F=800 N, effective mass=1040 kg; no drag/rolling/grade.

    All recorded fields are constructed analytically, without reference.evaluate
    or reference.step, so a shared numerical implementation is not the oracle.
    """
    c = config()
    acceleration = 800. / 1040.
    pairs = []
    for index in range(51):
        time = index * .02
        speed = 2. + acceleration * time
        distance = 2. * time + .5 * acceleration * time * time
        sample = dict(t=time, x=distance, v=speed, acceleration=acceleration,
                      driveForce=800., contactForce=800. - 40. * acceleration,
                      drag=0., downforce=0., rollingForce=0., gradeForce=0.,
                      normalForce=1000. * 9.80665, gripLimit=1.4 * 1000. * 9.80665,
                      wheelPower=800. * speed, sourcePower=1000. * speed,
                      driveEnergy=800. * distance, dragEnergy=0., rollingEnergy=0.,
                      gradeEnergy=0., energyResidual=0., holdForce=0., airSpeed=speed)
        pairs.append(dict(A=copy.deepcopy(sample), B=copy.deepcopy(sample)))
    payload = dict(schema=ref.SCHEMA, model=ref.MODEL, solver=ref.SOLVER,
                   runId="analytic-force-001", createdAt="2026-10-30T00:00:00.000Z",
                   configHash=ref.sha256(ref.canonical(c)), config=c,
                   inputProvenance="assumed", outputProvenance="estimated",
                   scientificStatus="unvalidated", frame=ref.FRAME,
                   units=copy.deepcopy(ref.UNITS), completion="completed", samples=pairs)
    return wrap(payload)


def wrap(payload):
    serialized = ref.canonical(payload)
    return dict(format=ref.FORMAT, payloadJson=serialized, sha256=ref.sha256(serialized))


def payload_of(envelope):
    return json.loads(envelope["payloadJson"])


def integrate(c, seconds):
    state = ref.initial_state(c)
    for _ in range(round(seconds / c["dt"])):
        state = ref.step(c, c["A"], state)
    return state


class AnalyticPhysicsTests(unittest.TestCase):
    def test_constant_force_full_record_has_independent_analytic_oracle(self):
        verdict = ref.inspect_envelope(constant_force_envelope())
        self.assertEqual(verdict["status"], "accepted", verdict)
        self.assertLess(verdict["maxReferenceError"], 1e-10)

    def test_quadratic_coastdown_matches_speed_distance_and_work(self):
        c = config()
        c.update(initialSpeed=35., duration=5., dt=.01)
        c["A"].update(torque=0., power=0., cd=.7, frontalArea=3.)
        mass = 1040.
        k = .5 * c["density"] * .7 * 3. / mass
        time = 5.
        speed = 35. / (1. + k * 35. * time)
        distance = math.log1p(k * 35. * time) / k
        state = integrate(c, time)
        self.assertAlmostEqual(state["v"], speed, delta=1e-9)
        self.assertAlmostEqual(state["x"], distance, delta=1e-8)
        self.assertAlmostEqual(state["dragEnergy"], .5 * mass * (35. ** 2 - speed ** 2), delta=1e-5)
        self.assertEqual(state["driveEnergy"], 0.)

    def test_pure_power_oracle_in_power_limited_domain(self):
        c = config()
        c.update(initialSpeed=10., duration=5.)
        c["A"].update(torque=1000., ratio=15., power=60000.)
        mass, power, time = 1040., 48000., 5.
        speed = math.sqrt(100. + 2. * power * time / mass)
        distance = mass * (speed ** 3 - 10. ** 3) / (3. * power)
        state = integrate(c, time)
        self.assertAlmostEqual(state["v"], speed, delta=1e-8)
        self.assertAlmostEqual(state["x"], distance, delta=1e-8)
        self.assertAlmostEqual(state["driveEnergy"], power * time, delta=1e-6)
        final = ref.evaluate(c, c["A"], state, time)
        self.assertAlmostEqual(final["wheelPower"], power, delta=1e-10)
        self.assertAlmostEqual(final["sourcePower"], 60000., delta=1e-10)

    def test_rk4_refinement_reduces_quadratic_coastdown_error(self):
        c = config()
        c.update(initialSpeed=50., duration=5., density=1.5, dt=.02)
        c["A"].update(mass=600., wheelInertia=0., torque=0., power=0., cd=.8, frontalArea=4.)
        exact = 50. / (1 + (.5 * 1.5 * .8 * 4. / 600.) * 50. * 5.)
        coarse = abs(integrate(c, 5.)["v"] - exact)
        c["dt"] = .01
        fine = abs(integrate(c, 5.)["v"] - exact)
        self.assertGreater(coarse, 1e-12)
        self.assertLess(fine, coarse / 8)

    def test_grip_uses_contact_force_and_retains_rotational_inertia(self):
        c = config()
        c["A"].update(friction=.2, torque=1000., ratio=15., wheelInertia=30.)
        sample = ref.evaluate(c, c["A"], ref.initial_state(c), 0.)
        self.assertAlmostEqual(sample["acceleration"], .2 * 9.80665)
        self.assertAlmostEqual(sample["contactForce"], sample["gripLimit"])
        self.assertGreater(sample["driveForce"], sample["gripLimit"])
        self.assertAlmostEqual(sample["driveForce"] - 120. * sample["acceleration"], sample["contactForce"])

    def test_wings_add_mass_drag_normal_load_and_rolling_load(self):
        c = config()
        c.update(initialSpeed=30.)
        c["A"]["rolling"] = .02
        before = ref.evaluate(c, c["A"], ref.initial_state(c), 0.)
        c["A"]["rear"]["enabled"] = True
        c["A"]["side"]["enabled"] = True
        after = ref.evaluate(c, c["A"], ref.initial_state(c), 0.)
        self.assertEqual(ref.vehicle_mass(c["A"]), 1007.5)
        self.assertGreater(after["drag"], before["drag"])
        self.assertGreater(after["downforce"], 0.)
        self.assertAlmostEqual(after["normalForce"], 1007.5 * 9.80665 + after["downforce"])
        self.assertAlmostEqual(after["rollingForce"], .02 * after["normalForce"])
        self.assertGreater(after["gripLimit"], before["gripLimit"])

    def test_stationary_parking_constraint_does_no_work(self):
        c = config()
        c.update(initialSpeed=0., grade=.1, headwind=10.)
        c["A"].update(torque=0., power=0., cd=.3, rolling=.01)
        state = integrate(c, 1.)
        sample = ref.evaluate(c, c["A"], state, 1.)
        self.assertGreater(sample["holdForce"], 0.)
        self.assertEqual(state, ref.initial_state(c))
        self.assertEqual(sample["wheelPower"], 0.)
        self.assertEqual(sample["energyResidual"], 0.)

    def test_stop_event_and_reverse_grip_are_explicit_errors(self):
        c = config()
        c.update(initialSpeed=.001, grade=.15)
        c["A"].update(power=0., torque=0., rolling=.04)
        with self.assertRaisesRegex(ValueError, "stop event"):
            ref.step(c, c["A"], ref.initial_state(c))
        c.update(initialSpeed=50., headwind=30., grade=.15)
        c["A"].update(mass=600., wheelInertia=30., wheelRadius=.2,
                      cd=.8, frontalArea=4., friction=.2)
        with self.assertRaisesRegex(ValueError, "negative drive|reverse grip"):
            ref.evaluate(c, c["A"], ref.initial_state(c), 0.)


class RecordValidationTests(unittest.TestCase):
    def setUp(self):
        self.envelope = constant_force_envelope()

    def rejection(self, envelope, code=None):
        result = ref.inspect_envelope(envelope)
        self.assertEqual(result["status"], "rejected", result)
        self.assertFalse(result["checks"][-1]["passed"])
        if code:
            self.assertEqual(result["checks"][-1]["code"], code, result)
        return result

    def test_hash_tampering_and_noncanonical_payload(self):
        for edit in (lambda e: e.update(sha256="0" * 64),
                     lambda e: e.update(payloadJson=e["payloadJson"] + " ")):
            e = copy.deepcopy(self.envelope)
            edit(e)
            self.rejection(e, "envelope")
        e = copy.deepcopy(self.envelope)
        e["payloadJson"] = e["payloadJson"].replace('"mass":1000', '"mass":1000.0')
        e["sha256"] = ref.sha256(e["payloadJson"])
        self.rejection(e, "envelope")

    def test_missing_unknown_keys_and_malformed_types(self):
        for key in ("format", "payloadJson", "sha256"):
            e = copy.deepcopy(self.envelope)
            del e[key]
            self.rejection(e, "envelope")
        for bad in (None, [], 3, True, {}, dict(self.envelope, extra=1)):
            self.rejection(bad, "envelope")
        p = payload_of(self.envelope)
        del p["configHash"]
        self.rejection(wrap(p), "identity")
        p = payload_of(self.envelope)
        del p["samples"][3]["B"]["driveForce"]
        self.rejection(wrap(p), "samples")

    def test_identity_units_provenance_and_timestamp_are_strict(self):
        cases = {"schema": "legacy", "model": "dynamic-fuel", "solver": "rk4-variable",
                 "frame": "left-handed", "inputProvenance": "measured",
                 "outputProvenance": "calibrated", "scientificStatus": "validated",
                 "runId": "short", "createdAt": "not-a-date", "completion": "partial"}
        for key, bad in cases.items():
            with self.subTest(key=key):
                p = payload_of(self.envelope)
                p[key] = bad
                self.rejection(wrap(p), "identity")
        p = payload_of(self.envelope)
        p["units"]["v"] = "km/h"
        self.rejection(wrap(p), "identity")

    def test_config_hash_ranges_boolean_and_integer_time_grid(self):
        cases = [("mass", True), ("mass", 599.), ("power", -1.),
                 ("efficiency", 1.01), ("wheelRadius", 0.), ("wheelInertia", 31.)]
        for key, bad in cases:
            with self.subTest(key=key, bad=bad):
                p = payload_of(self.envelope)
                p["config"]["A"][key] = bad
                p["configHash"] = ref.sha256(ref.canonical(p["config"]))
                self.rejection(wrap(p), "configuration")
        for key, bad in (("dt", .003), ("sampleDt", .03), ("headwind", -1.), ("grade", .16)):
            p = payload_of(self.envelope)
            p["config"][key] = bad
            self.rejection(wrap(p), "configuration")
        p = payload_of(self.envelope)
        p["config"]["A"]["rear"]["area"] = .02
        self.rejection(wrap(p), "configuration")
        p = payload_of(self.envelope)
        p["configHash"] = "0" * 64
        self.rejection(wrap(p), "configuration")

    def test_duplicate_keys_nonstandard_constants_overflow_and_trailing_json(self):
        for text in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}',
                     '{"a":-Infinity}', '{"a":1e999}', '{} {}'):
            with self.subTest(text=text):
                result = ref.inspect_text(text)
                self.assertEqual(result["status"], "rejected")
                self.assertEqual(result["checks"][-1]["code"], "json")
        e = copy.deepcopy(self.envelope)
        e["payloadJson"] = e["payloadJson"].replace('"completion":"completed"', '"completion":"completed","completion":"completed"')
        e["sha256"] = ref.sha256(e["payloadJson"])
        self.rejection(e, "envelope")
        for token in ("NaN", "Infinity", "1e999"):
            e = copy.deepcopy(self.envelope)
            e["payloadJson"] = e["payloadJson"].replace('"x":0', '"x":' + token, 1)
            e["sha256"] = ref.sha256(e["payloadJson"])
            self.rejection(e, "envelope")

    def test_sample_time_initial_state_force_and_boolean_corruption(self):
        mutations = [(5, "t", .08), (5, "t", .100001), (5, "v", True),
                     (0, "x", 1.), (0, "driveEnergy", 1.), (5, "driveForce", 1000.),
                     (5, "v", -1.), (5, "x", -1.)]
        for index, key, bad in mutations:
            with self.subTest(index=index, key=key):
                p = payload_of(self.envelope)
                p["samples"][index]["A"][key] = bad
                self.rejection(wrap(p), "samples")

    def test_independent_reintegration_rejects_locally_consistent_fake_position(self):
        p = payload_of(self.envelope)
        p["samples"][10]["A"]["x"] += .05
        result = self.rejection(wrap(p), "reference")
        self.assertGreater(result["maxReferenceError"], 1e-8)
        self.assertIn(".x", result["checks"][-1]["detail"])

    def test_cancelled_complete_prefix_quarantined_and_truncation_rejected(self):
        p = payload_of(self.envelope)
        p["completion"] = "cancelled"
        p["samples"] = p["samples"][:12]
        self.assertEqual(ref.inspect_envelope(wrap(p))["status"], "quarantined")
        p["samples"] = p["samples"][:1]
        self.assertEqual(ref.inspect_envelope(wrap(p))["status"], "quarantined")
        p["samples"] = []
        self.rejection(wrap(p), "samples")
        p = payload_of(self.envelope)
        p["samples"].pop()
        self.rejection(wrap(p), "samples")
        p = payload_of(self.envelope)
        p["completion"] = "cancelled"
        self.rejection(wrap(p), "samples")

    def test_historical_review_never_overrides_actual_checks(self):
        e = dict(self.envelope, review=dict(status="rejected", checks=[]))
        self.assertEqual(ref.inspect_envelope(e)["status"], "accepted")
        e["sha256"] = "0" * 64
        e["review"] = dict(status="accepted", checks=[])
        self.rejection(e, "envelope")

    def test_stdin_cli_always_emits_one_json_verdict_and_exit_zero(self):
        for data, status in ((json.dumps(self.envelope).encode(), "accepted"),
                             (b'{"bad":NaN}', "rejected"), (b'\xff', "rejected")):
            process = subprocess.run([sys.executable, str(REFERENCE_PATH)], input=data,
                                     capture_output=True, check=True)
            self.assertEqual(process.stderr, b"")
            self.assertEqual(len(process.stdout.splitlines()), 1)
            self.assertEqual(json.loads(process.stdout)["status"], status)


class JavaScriptDifferentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which("node")
        if not cls.node:
            raise RuntimeError("Node 24 is required for the registered cross-language tests")
        cls.source = Path(os.environ.get("THREE_WORKBENCH_SRC", REFERENCE_PATH.parent / "src")).resolve()
        if not (cls.source / "model.ts").is_file() or not (cls.source / "records.ts").is_file():
            raise RuntimeError("Frozen model.ts/records.ts missing; set THREE_WORKBENCH_SRC for an isolated worktree")

    def node_json(self, source, data=None):
        process = subprocess.run([self.node, "--input-type=module", "-e", source],
                                 input=json.dumps(data) if data is not None else None,
                                 capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(process.stdout)

    def test_number_canonicalization_matches_binary64_javascript_vectors(self):
        # RFC 8785-style boundary vectors, powers of ten and deterministic raw
        # binary64 samples catch errors hidden by comparing Python JSON alone.
        values = [0., -0., 5e-324, -5e-324, sys.float_info.max, sys.float_info.min,
                  1e23, 1e21, 1e20, 1e-6, 1e-7, 333333333.33333329,
                  295147905179352825856., 1.7976931348623157e308]
        for exponent in range(-323, 309, 7):
            value = 10. ** exponent
            if math.isfinite(value) and value > 0:
                values += [value, math.nextafter(value, 0.), math.nextafter(value, math.inf)]
        rng = random.Random(59061)
        for _ in range(10000):
            value = struct.unpack(">d", rng.getrandbits(64).to_bytes(8, "big"))[0]
            if math.isfinite(value):
                values.append(value)
        bits = [struct.pack(">d", value).hex() for value in values]
        actual = self.node_json("""
            import {readFileSync} from 'node:fs';
            const bits=JSON.parse(readFileSync(0,'utf8'));
            console.log(JSON.stringify(bits.map(h=>JSON.stringify(Buffer.from(h,'hex').readDoubleBE()))));
        """, bits)
        for value, expected in zip(values, actual):
            self.assertEqual(ref.js_number(value), expected, struct.pack(">d", value).hex())

    def test_node_records_recompute_default_wings_grade_coastdown_and_power(self):
        model = json.dumps((self.source / "model.ts").as_uri())
        records = json.dumps((self.source / "records.ts").as_uri())
        envelopes = self.node_json(f"""
            import {{defaultConfig,simulate}} from {model};
            import {{makeEnvelope}} from {records};
            const variants=[];
            const base=defaultConfig(); variants.push(base);
            const hill=defaultConfig(); hill.duration=3; hill.initialSpeed=4;
            hill.headwind=12; hill.grade=.08; hill.B.rear.angleDeg=12;
            hill.B.side.angleDeg=12; variants.push(hill);
            const coast=defaultConfig(); coast.duration=3; coast.initialSpeed=30;
            for(const id of ['A','B']) {{coast[id].power=0; coast[id].torque=0;coast[id].rolling=0;coast[id].rear.enabled=false;coast[id].side.enabled=false;}}
            variants.push(coast);
            const power=defaultConfig(); power.duration=3; power.initialSpeed=15;
            for(const id of ['A','B']) {{power[id].power=50000;power[id].torque=1000;power[id].rolling=0;power[id].cd=0;power[id].rear.enabled=false;power[id].side.enabled=false;}}
            variants.push(power);
            const out=[];
            for(let i=0;i<variants.length;i++) out.push(await makeEnvelope(variants[i],simulate(variants[i]),'node-reference-'+i,'completed'));
            console.log(JSON.stringify(out));
        """)
        self.assertEqual(len(envelopes), 4)
        for index, envelope in enumerate(envelopes):
            with self.subTest(variant=index):
                result = ref.inspect_envelope(envelope)
                self.assertEqual(result["status"], "accepted", result)
                self.assertLessEqual(result["maxReferenceError"], 1e-8)


if __name__ == "__main__":
    unittest.main()
