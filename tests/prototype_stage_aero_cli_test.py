"""Exercise only the assumed six-wrench fixture path, not real-CFD admission."""

import csv
import hashlib
import io
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys


def seal(payload):
    raw = json.dumps(payload, separators=(",", ":"))
    return {"fixtureBytes": raw, "sha256": hashlib.sha256(raw.encode()).hexdigest()}


def write(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def run_all(cli, data, scratch):
    config = json.loads((data / "ev-assumed.json").read_text(encoding="utf-8"))
    config["stepS"] = config["endTimeS"] = 1e-5
    config["initial"]["pitchRateRadS"] = 0.0
    shutil.copyfile(data / config["definitionPath"], scratch / config["definitionPath"])
    base = write(scratch / "base.json", config)

    fixture = {
        "schema": "prototype-stage-aero-wrench-fixture-1",
        "provenance": "assumed",
        "qualityProfile": "fixture_only",
        "frame": "BODY_X_FORWARD_Y_LEFT_Z_UP",
        "pointBodyFromO_m": [0.5, -0.2, 0.8],
        "forceB_N": [-20, 7, -11],
        "momentAtQ_B_Nm": [2, 3, -4],
        "uniformWindWorld_mps": [2, 0, 0],
        # World ground speed starts at 6.4; named air-relative speed is 4.4.
        "domain": {
            "U_mps": [4, 5],
            "beta_rad": [-0.1, 0.1],
            "height_m": [0.1, 2],
            "pitch_rad": [-0.1, 0.1],
            "roll_rad": [-0.1, 0.1],
            "alpha_rad": [-0.1, 0.1],
        },
    }
    aero = write(scratch / "fixture.json", seal(fixture))
    real = write(scratch / "real.json", {"schema": "aeromap-component-cell-2"})
    approved = write(scratch / "claimed-approved.json", seal(dict(fixture, qualityProfile="approved")))
    bad_hash = write(scratch / "hash.json", dict(seal(fixture), sha256="0" * 64))
    missing = write(scratch / "missing.json", seal(dict(fixture, momentAtQ_B_Nm=[2, 3])))
    outside = write(scratch / "outside.json", seal(dict(fixture, domain=dict(fixture["domain"], U_mps=[10, 12]))))
    static_pitch = write(
        scratch / "pitch.json",
        seal(dict(fixture, domain=dict(fixture["domain"], pitch_rad=[0.1, 0.1]))),
    )
    # Rigid point shift d=(0.3,0.1,-0.1) m.  d cross F=(-0.4,5.3,4.1)
    # N*m. The equivalent moment at Q+d is the original moment minus
    # d cross F. No stage provider is used to obtain these numbers.
    shifted = write(
        scratch / "shifted.json",
        seal(dict(fixture, pointBodyFromO_m=[0.8, -0.1, 0.7], momentAtQ_B_Nm=[2.4, -2.3, -8.1])),
    )

    def invoke(*args):
        result = subprocess.run([cli, *map(str, args)], capture_output=True, text=True, timeout=60)
        return result

    def run(name, cfg=base, paths=(), error=None):
        output = scratch / (name + ".csv")
        manifest = pathlib.Path(str(output) + ".manifest.json")
        options = [item for path in paths for item in ("--stage-aeromap", path)]
        result = invoke("--model", "prototype", "--prototype-config", cfg, *options, "--output", output)
        show = result.stdout + result.stderr
        if error is not None:
            assert result.returncode and error in show, (error, result.returncode, show)
            assert not output.exists() and not manifest.exists() and "Completed prototype" not in show
            return result
        assert result.returncode == 0, show
        assert "scientific_acceptance=EXCLUDED" in show, show
        rows = list(csv.DictReader(io.StringIO("".join(
            line for line in output.read_text(encoding="utf-8").splitlines(keepends=True)
            if not line.startswith("#")
        ))))
        assert len(rows) == 2, rows
        return rows[-1], manifest

    control, _ = run("control")
    positive, manifest = run("positive", paths=(aero,))
    inline = write(scratch / "inline.json", dict(config, stageAero=seal(fixture)))
    inline_row, _ = run("inline", cfg=inline)
    assert positive["snapshot_sha256"] == inline_row["snapshot_sha256"]
    moved, _ = run("moved", paths=(shifted,))
    actual = float(positive["aero_work_j"])
    # Initial omega is zero, so F dot vQ + MQ dot omega is -128 W.
    # This tiny interval is not a real accuracy claim; 1e-7 J allows
    # bounded first-order change in the integrated power.
    assert abs(actual - (-20 * 6.4 * 1e-5)) < 1e-7, actual
    assert abs(actual - float(moved["aero_work_j"])) < 1e-12
    assert float(control["aero_work_j"]) == 0.0
    assert positive["state_hex"] != control["state_hex"]
    run("duplicate_option", paths=(aero, aero), error="duplicate --stage-aeromap")
    run("duplicate_sources", cfg=inline, paths=(aero,), error="choose one source")
    run("real", paths=(real,), error="not admitted")
    run("claimed_approved", paths=(approved,), error="only an assumed")
    run("bad_hash", paths=(bad_hash,), error="declared SHA-256")
    run("missing_component", paths=(missing,), error="dimension")
    run("outside", paths=(outside,), error="stage.U")
    run("unsupported_attitude", paths=(static_pitch,), error="stage.pitch")
    moving = dict(config, initial=dict(config["initial"], pitchRateRadS=0.2))
    moving_input = write(scratch / "moving.json", moving)
    turning, _ = run("turning", cfg=moving_input, paths=(aero,))
    turning_moved, _ = run("turning_moved", cfg=moving_input, paths=(shifted,))
    assert abs(float(turning["aero_work_j"]) - float(turning_moved["aero_work_j"])) < 1e-12
    pure_pitch = write(
        scratch / "pure-pitch.json",
        seal(dict(fixture, forceB_N=[0, 0, 0], momentAtQ_B_Nm=[0, 3, 0])),
    )
    pitch_row, _ = run("pure_pitch", cfg=moving_input, paths=(pure_pitch,))
    assert abs(float(pitch_row["aero_work_j"]) - 3 * 0.2 * 1e-5) < 1e-7, pitch_row["aero_work_j"]
    narrow_domain = dict(fixture["domain"], pitch_rad=[-1e-12, 1e-12])
    late = write(scratch / "late.json", seal(dict(fixture, domain=narrow_domain)))
    before = set(scratch.iterdir())
    rejected = run("late_attitude_exit", cfg=moving_input, paths=(late,), error="stage.pitch")
    context = re.search(r"\bstage=(\S+) time_s=(\S+)", rejected.stderr)
    assert context is not None and "StagePortFailure:stage.pitch:" in rejected.stderr, rejected.stderr
    failure_time_s = float(context[2])
    assert math.isfinite(failure_time_s) and failure_time_s > 0, rejected.stderr
    assert set(scratch.iterdir()) == before, "late rejection left output artifacts"
    print(f"late rejection: stage={context[1]} time_s={failure_time_s:.17g}; no output artifacts")
    versioned = data.parents[2] / "adapters/aero/examples/assumed-stage.aeromap.json"
    run("versioned_not_consumed", paths=(versioned,), error="not admitted")
    aero.unlink()
    replay = invoke("--replay", manifest)
    assert replay.returncode == 0 and "REPRODUCED" in replay.stdout, replay.stdout + replay.stderr
    replay_metadata = json.loads(manifest.read_text(encoding="utf-8"))
    assert replay_metadata["scientific_acceptance"] == "EXCLUDED"
    assert math.isfinite(actual)
    print(f"fixture work={actual:.17g} J; shifted equivalent, real maps rejected, replay reproduced")


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory(dir=sys.argv[3]) as scratch:
        run_all(sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(scratch))
