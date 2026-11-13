"""Prove the diagnostic internal meshes are nested to time-arithmetic rounding."""
import csv
import json
import math
from pathlib import Path
from sys import argv

root, output = map(Path, argv[1:])
with (root / "actual-step-history.csv").open(newline="") as stream:
    rows = list(csv.DictReader(stream))
receipt = {}
for level, step in (("h",.00025),("h2",.000125),("h4",.0000625)):
    trials = [r for r in rows if r["level"] == level]
    assert all(r["decision"] == "accepted" for r in trials)
    assert len(trials) == round(.016/step)
    error = max(abs(float(r["time_s"]) - i*step) for i,r in enumerate(trials,1))
    assert error <= 4 * math.ulp(.016)
    receipt[level] = {"steps":len(trials), "step_s":step,
                      "max_time_rounding_s":error, "rejections":0}
output.write_text(json.dumps(receipt, indent=2)+"\n")
