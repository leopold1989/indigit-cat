"""Read the matched case-7 traces and keep mesh and error diagnostics separate."""
import csv
import json
import math
from pathlib import Path
from sys import argv

root = Path(argv[1])
old = Path(argv[2])
names = ("replay-7", "initial-7", "cap-7")
levels = ("h", "h2", "h4")
raw = ("actual-step-history.csv", *(f"{l}{suffix}.csv" for l in levels for suffix in ("", "-journal")))


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def near(a: float, b: float) -> bool:
    return abs(a - b) <= 16 * math.ulp(max(abs(a), abs(b), .001))


result = {"replay_byte_identical": {f: (root / names[0] / f).read_bytes() == (old / f).read_bytes() for f in raw}}
assert all(result["replay_byte_identical"].values())
series = {}
traces = {}
for name in names:
    p = root / name
    series[name] = {level: read(p / f"{level}.csv") for level in levels}
    trials = read(p / raw[0])
    traces[name] = {l: [r for r in trials if r["level"] == l] for l in levels}
    d = json.loads((p / "vector.json").read_text())["absolute_external_J"]
    result[name] = {"absolute_external_J": d, "actual_trace": json.loads((p / "trace-summary.json").read_text())}
    mesh = result[name]["adjacent_internal_endpoint_alignment"] = {}
    for a, b in zip(levels, levels[1:]):
        coarse, finer = ([float(r["time_s"]) for r in traces[name][l] if r["decision"] == "accepted"] for l in (a,b))
        mesh[f"{a}/{b}"] = {"matched": sum(any(near(t, u) for u in finer) for t in coarse), "coarse": len(coarse)}
    if name != names[0]:
        for level in levels:
            base, alt = series[names[0]][level], series[name][level]
            assert [r["time_s"] for r in base] == [r["time_s"] for r in alt]
            assert {k:v for k,v in base[0].items() if k != "snapshot_sha256"} == {
                k:v for k,v in alt[0].items() if k != "snapshot_sha256"}
        result[name]["first_trial_size_s_by_public_interval"] = {
            l: [float(next(r["h_s"] for r in traces[name][l] if r["public_step"] == str(i)))
                for i in range(1,5)] for l in levels
        }
    result[name]["signed_port_endpoints"] = read(p / "signed-port-power.csv")

(root / "case7-schedule.json").write_text(json.dumps(result, indent=2) + "\n")
