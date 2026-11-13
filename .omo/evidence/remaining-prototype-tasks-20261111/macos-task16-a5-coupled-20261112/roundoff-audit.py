"""Quantify differences in the prior case against component and operand scales."""
import csv
import json
from math import ulp
from pathlib import Path
from sys import argv

prior, replay, out = map(Path, argv[1:])
levels = ("h", "h2", "h4")
baseline = {}
instrumented = {}
for label in levels:
    with (prior / (label + ".csv")).open(newline="") as f:
        baseline[label] = list(csv.DictReader(f))
    with (replay / (label + ".csv")).open(newline="") as f:
        instrumented[label] = list(csv.DictReader(f))
    assert len(baseline[label]) == len(instrumented[label])
    for old, new in zip(baseline[label], instrumented[label], strict=True):
        assert all(new[k] == v for k, v in old.items()), (label, old["time_s"])
    for suffix in ("-journal.csv",):
        assert (prior / (label + suffix)).read_bytes() == (replay / (label + suffix)).read_bytes()
assert (prior / "actual-step-history.csv").read_bytes() == (replay / "actual-step-history.csv").read_bytes()
result = {}
for name in ("normal_fl_N", "normal_fr_N", "normal_rl_N", "normal_rr_N", "mechanical_delta_energy_J"):
    pairs = []
    for left, right in zip(levels, levels[1:]):
        records = []
        for a, b in zip(instrumented[left], instrumented[right], strict=True):
            x, y = float(a[name]), float(b[name])
            if name.startswith("normal_"):
                # In the old fixture N = N_pre + 200000*c; the evaluated c
                # comes from geometry involving body/wheel positions in metres.
                # One ULP at 1 m propagated through k is an order-of-magnitude
                # sensitivity scale, not an error bound or a tolerance.
                quantum = 200_000 * ulp(1.)
            else:
                quantum = max(ulp(float(a[k])) for k in ("energy_total_J", "energy_anchor_J"))
            records.append((abs(x-y), float(a["time_s"]), abs(x-y)/ulp(max(abs(x), abs(y), 1.)),
                            quantum, abs(x-y)/quantum))
        diff, at, output_ulps, quantum, operand_units = max(records)
        pairs.append({"pair": [left, right], "absolute_difference": diff, "time_s": at,
                      "output_ulps": output_ulps, "operand_quantum_estimate": quantum,
                      "operand_quantum_units": operand_units})
    result[name] = pairs
out.write_text(json.dumps({"baseline_replay": "original columns, full journals and trace byte-identical",
                           "findings": result,
                           "classification": "Roundoff-compatible at upstream operand scales; deterministic replay and scale comparisons do not prove every discrepancy is roundoff."}, indent=2) + "\n")
