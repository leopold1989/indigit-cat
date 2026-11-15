#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
# Run: python3 tools/issue27_a5_analyze.py REPO RAW_RUN > summary.json
"""Project raw controls to a compact comparison without changing the archived screen."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import csv
import json
import math
from pathlib import Path
import sys

LEVELS = ("h", "h2", "h4")
FOCUS = ("pitch_rad", "pitch_radps", "wheel_angle_fr_rad", "wheel_spin_fr_radps",
         "slip_J", "temperature_K", "soc")
POSITIONS = ("pitch_rad", "wheel_angle_fr_rad")


@dataclass(frozen=True, slots=True)
class Pair:
    time: float
    coarse_mid: float
    mid_fine: float
    screen: float


@dataclass(frozen=True, slots=True)
class Step:
    start: float
    end: float
    left_gamma: tuple[float, ...]
    right_gamma: tuple[float, ...]
    left_contact: tuple[float, ...]
    right_contact: tuple[float, ...]
    state: tuple[float, ...]


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def is_clean(points: list[Pair], multiplier: float) -> bool:
    a = max(points, key=lambda p: abs(p.coarse_mid))
    b = max(points, key=lambda p: abs(p.mid_fine))
    return (
        abs(a.coarse_mid) > multiplier * a.screen
        and abs(b.mid_fine) > multiplier * b.screen
        and abs(b.mid_fine) < abs(a.coarse_mid)
        and not any(is_exception(p, multiplier) for p in points)
    )


def is_exception(point: Pair, multiplier: float) -> bool:
    a, b, q = point.coarse_mid, point.mid_fine, point.screen * multiplier
    return abs(b) - abs(a) > q or (abs(a) > q and abs(b) > q and a * b < 0)


def screen_metrics(points: dict[str, list[Pair]], multiplier: float) -> list[int]:
    return [
        sum(is_clean(p, multiplier) for p in points.values()),
        sum(abs(p.mid_fine) - abs(p.coarse_mid) > multiplier * p.screen for ps in points.values() for p in ps),
        sum(abs(p.coarse_mid) > multiplier * p.screen and abs(p.mid_fine) > multiplier * p.screen
            and p.coarse_mid * p.mid_fine < 0 for ps in points.values() for p in ps),
    ]


def summaries(path: Path) -> dict[str, list[Pair]]:
    audit = json.loads(path.read_text())
    return {key: [Pair(p["time_s"], p["coarse_minus_mid"], p["mid_minus_fine"], p["screen"])
                  for p in entry["pairs"]] for key, entry in audit.items() if key != "dc_return_J"}


def absmax(points: list[Pair]) -> list[float]:
    return [max(abs(p.coarse_mid) for p in points), max(abs(p.mid_fine) for p in points)]


def case_summary(directory: Path) -> dict[str, object]:
    points = summaries(directory / "vector.json")
    samples = [rows(directory / f"{level}.csv") for level in LEVELS]
    trace = rows(directory / "actual-step-history.csv")
    accepted = [[float(r["time_s"]) for r in trace if r["level"] == level and r["decision"] == "accepted"]
                for level in LEVELS]
    contacts = [rows(directory / f"contact-{level}.csv") for level in LEVELS]
    fine = samples[-1]
    return {
        "points": len(fine),
        "maxima_classes": dict(Counter(x["class"] for k, x in json.loads(
            (directory / "vector.json").read_text()).items() if k != "dc_return_J")),
        "screen": screen_metrics(points, 1.),
        "focus": {k: {"max": absmax(points[k]), "end_signed": [points[k][-1].coarse_mid, points[k][-1].mid_fine],
                      "reversal_ms": [1000 * p.time for p in points[k] if p.coarse_mid * p.mid_fine < 0
                                      and min(abs(p.coarse_mid), abs(p.mid_fine)) > p.screen]}
                  for k in FOCUS},
        "worst_frozen": max((abs(float(b[k]) - float(a[k])) / max(abs(float(b[k])), 1), k, float(b["time_s"]))
                            for a, b in zip(samples[1], fine, strict=True) for k in points),
        "accepted": [len(a) for a in accepted],
        "rejected": [sum(r["level"] == level and r["decision"] != "accepted" for r in trace) for level in LEVELS],
        "max_step_us": [1e6 * max(float(r["h_s"]) for r in trace if r["level"] == level and
                                r["decision"] == "accepted") for level in LEVELS],
        "nested_shared": [len(set(a) & set(b)) for a, b in zip(accepted[:-1], accepted[1:], strict=True)],
        "max_accepted_embedded_norm": max(float(r["joint_error"]) for r in trace if r["decision"] == "accepted"),
        "accepted_embedded_above_one": sum(float(r["joint_error"]) > 1 for r in trace if r["decision"] == "accepted"),
        "rejected_mech_dominates": sum(float(r["mechanical_error"]) > float(r["auxiliary_error"])
                                       for r in trace if r["decision"] == "embedded_error"),
        "min_public_normal_N": min(float(row[f"normal_{wheel}_N"]) for level in samples for row in level
                                   for wheel in ("fl", "fr", "rl", "rr")),
        "min_public_transport_mps": min(float(row[f"transport_vx_{wheel}_mps"]) for level in contacts
                                       for row in level for wheel in ("fl", "fr", "rl", "rr")),
    }


def screen_controls(directory: Path) -> dict[str, object]:
    points = summaries(directory / "vector.json")
    samples = [rows(directory / f"{level}.csv") for level in LEVELS]
    keys = list(points)
    increase = {k for k, ps in points.items() if any(abs(p.mid_fine) - abs(p.coarse_mid) > p.screen for p in ps)}
    reversal = {k for k, ps in points.items() if any(p.coarse_mid * p.mid_fine < 0 and
                min(abs(p.coarse_mid), abs(p.mid_fine)) > p.screen for p in ps)}
    clear = {k for k, ps in points.items() if is_clean(ps, 1.)}
    # Round the same serialized values, leaving the frozen screen in the units of the original.
    rounded = {}
    for digits in (15, 16, 17):
        rounded[str(digits)] = screen_metrics({
            k: [Pair(p.time, x - y, y - z, p.screen) for p, (x, y, z) in zip(
                points[k], (tuple(float(format(float(row[k]), f".{digits}g")) for row in level)
                            for level in zip(*samples, strict=True)), strict=True)] for k in keys
        }, 1.)
    rounding_error = max(
        abs((Decimal.from_float(float(a[k])) - Decimal.from_float(float(b[k]))) -
            (Decimal(a[k]) - Decimal(b[k]))) / Decimal.from_float(p.screen)
        for pair in zip(samples[:-1], samples[1:], strict=True) for i, (a, b) in enumerate(zip(*pair, strict=True))
        for k in keys for p in (points[k][i],)
    )
    scale_control = {}
    for k in (*POSITIONS, "temperature_K", "temperature_rise_K", "soc"):
        a, b = samples[1:]
        y = [float(row[k]) for row in a]
        z = [float(row[k]) for row in b]
        scale_control[k] = {
            "fine_abs_max": max(abs(u-v) for u, v in zip(y, z, strict=True)),
            "frozen_unit_floor": max(abs(u-v)/max(abs(v), 1.) for u, v in zip(y, z, strict=True)),
            "no_floor_nonzero": max(abs(u-v)/abs(v) for u, v in zip(y, z, strict=True) if v),
            "scale_by_peak_excursion": max(abs(u-v) for u, v in zip(y, z, strict=True)) /
                max(abs(v-z[0]) for v in z),
        }
    return {
        "screen_multipliers": {str(q): screen_metrics(points, q) for q in (0., .25, .5, 1., 2., 4.)},
        "serialization_significant_digits": rounded,
        "decimal_subtraction_max_fraction_of_screen": float(rounding_error),
        "raw_increase_rows": sum(abs(p.mid_fine) > abs(p.coarse_mid) for ps in points.values() for p in ps),
        "column_sets": {"increase_only": sorted(increase - reversal), "reversal_only": sorted(reversal - increase),
                        "both": sorted(increase & reversal), "floor_or_max_only": sorted(set(keys)-clear-increase-reversal),
                        "clean": sorted(clear)},
        "normalization": scale_control,
    }


def accepted_steps(path: Path) -> list[list[Step]]:
    result: list[list[Step]] = [[], [], []]
    for line in path.read_text().splitlines():
        if line.startswith("STEP,"):
            level, *values = map(float, line.split(",")[1:])
            result[int(level).bit_length() - 1].append(Step(
                values[0], values[1], tuple(values[2:6]), tuple(values[11:15]),
                tuple(values[6:11]), tuple(values[15:20]), tuple(values[20:24]),
            ))
    return result


def event_summary(meshes: list[list[Step]]) -> list[dict[str, object]]:
    return [{
        "crossings_ms": [[wheel, 1000 * step.start, 1000 * step.end] for step in mesh
                         for wheel, (a, b) in enumerate(zip(step.left_gamma, step.right_gamma, strict=True))
                         if a * b <= 0.],
        "rf_min_max": [[min(s.right_contact[i] for s in mesh), max(s.right_contact[i] for s in mesh)]
                       for i in (0, 1, 2)],
    } for mesh in meshes]


def hermite(left: Step, right: Step, t: float, slot: int, quintic: bool) -> float:
    dt = right.end - left.end
    u = (t - left.end) / dt
    y, z = left.state[slot], right.state[slot]
    p, q = left.state[slot + 1], right.state[slot + 1]
    if quintic:
        a, b = (dt * dt * step.right_contact[3 + slot // 2] for step in (left, right))
        residual = (z - y) - dt * p - a / 2
        slope = dt * (q - p) - a
        accel = b - a
        return y + u * (dt * p + u * (a / 2 + u * (
            10*residual - 4*slope + accel/2 + u * (
            -15*residual + 7*slope - accel + u * (6*residual - 3*slope + accel/2)))))
    return y + u*u*(3-2*u)*(z-y) + dt*u*(1-u)*((1-u)*p-u*q)


def dense_summary(meshes: list[list[Step]], original: Path) -> dict[str, object]:
    times = [[step.end for step in mesh] for mesh in meshes]
    result: dict[str, object] = {}
    targets = [i/256 for i in range(1, 25)]
    originals = [rows(original / f"{level}.csv") for level in LEVELS]
    for slot, key in ((0, "pitch_rad"), (2, "wheel_angle_fr_rad")):
        direct = [[float(r[key]) for r in ls[1:]] for ls in originals]
        fits: dict[str, list[list[float]]] = {}
        for name, quintic in (("cubic", False), ("quintic", True)):
            states = []
            for mesh, axis in zip(meshes, times, strict=True):
                y = []
                for t in targets:
                    i = bisect_left(axis, t)
                    y.append(mesh[i].state[slot] if axis[i] == t else hermite(mesh[i-1], mesh[i], t, slot, quintic))
                states.append(y)
            if any(s[1::2] != o for s, o in zip(states, direct, strict=True)):
                raise RuntimeError(f"common public endpoints differ from the captured accepted endpoints: {key}")
            fits[name] = states
        a, b, c = fits["quintic"]
        result[key] = {
            "max": {name: [max(abs(u-v) for u, v in zip(x, y, strict=True))
                           for x, y in zip(ls[:-1], ls[1:], strict=True)] for name, ls in fits.items()},
            "interpolant_disagreement": [max(abs(u-v) for u, v in zip(x, y, strict=True))
                                        for x, y in zip(fits["cubic"], fits["quintic"], strict=True)],
            "delta_quintic_interpolated": [[t, u-v, v-w] for t, u, v, w in zip(targets, a, b, c, strict=True)][::2],
        }
    return result


def reference_errors(work: Path, cases: list[str]) -> dict[str, object]:
    ref = rows(work / "reference/h4.csv")
    result: dict[str, object] = {}
    for label in cases:
        samples = [rows(work / label / f"{level}.csv") for level in LEVELS]
        result[label] = {k: [
            [max(abs(d) for d in gaps), gaps[-1]] for ls in samples
            for gaps in [[float(ls[i][k])-float(r[k]) for i, r in enumerate(ref)]]
        ] for k in FOCUS}
    return result


def main() -> None:
    archive, work = map(Path, sys.argv[1:])
    cases = sorted(p.parent.name for p in work.glob("*/vector.json"))
    base = work / "trace-417"
    original = archive / "formal-417"
    def same(left: Path, right: Path) -> list[str]:
        return sorted(p.name for p in original.iterdir() if p.is_file() and
                      (right / p.name).is_file() and (left / p.name).read_bytes() == (right / p.name).read_bytes())

    before, split = (accepted_steps(work / f"{name}.stderr") for name in ("mesh-replay", "mesh-split-joins"))
    additions = []
    for unsplit, split_mesh in zip(before, split, strict=True):
        ends = {step.end for step in unsplit}
        split_ends = {step.end for step in split_mesh}
        if not ends <= split_ends:
            raise RuntimeError("camber split replay lost an original accepted endpoint")
        additions.append(sorted(split_ends - ends))
    if len(additions[0]) != 3 or not all(joins == additions[0] for joins in additions):
        raise RuntimeError("camber split replay did not add exactly the same three boundaries")
    print(json.dumps({
        "camber_split_added_s": additions,
        "archived": case_summary(original),
        "archive_fresh_identical": same(original, work / "fresh-417"),
        "fresh_trace_identical": same(work / "fresh-417", base),
        "replay_numeric_equal": [
            all({k: v for k, v in a.items() if k != "snapshot_sha256"} ==
                {k: v for k, v in b.items() if k != "snapshot_sha256"}
                for a, b in zip(rows(base / f"{level}.csv"), rows(work / "mesh-replay" / f"{level}.csv"), strict=True))
            for level in LEVELS
        ],
        "controls": {label: case_summary(work / label) for label in cases if label != "fresh-417"},
        "screen_controls": screen_controls(original),
        "events": {label: event_summary(accepted_steps(work / f"{label}.stderr")) for label in
                   ("trace-417", "camber-joins", "mesh-split-joins", "no-camber-cusp", "reference") if label in cases},
        "dense": dense_summary(accepted_steps(work / "trace-417.stderr"), work / "fresh-417"),
        "common_time_rate_integrals": {
            k: [sum((ps[i].time - ps[i-1].time) * (getattr(ps[i], field) + getattr(ps[i-1], field)) / 2
                    for i in range(1, len(ps))) for field in ("coarse_mid", "mid_fine")]
            for k, ps in summaries((base / "vector.json")).items() if k in ("pitch_radps", "wheel_spin_fr_radps")
        },
        "reference_errors": reference_errors(work, [label for label in
                             ("trace-417", "nested", "offset", "reference", "camber-joins", "mesh-split-joins", "tight") if label in cases]),
    }, indent=2))


if __name__ == "__main__":
    main()
