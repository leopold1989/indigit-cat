from pathlib import Path
from collections import Counter
from sys import argv
import json
focus = ("pitch_rad","roll_rad","yaw_rad","y_m","z_s_m")
for folder in map(Path,argv[1:]):
    for path in sorted(folder.glob("p*.command.json")):
        receipt = json.loads(path.read_text())
        case = folder / receipt["label"]
        if not case.name[1:].isdigit():
            continue
        if receipt["exitCode"]:
            print(case.name,"FAIL",(folder/receipt["stderr"]).read_text().splitlines()[-1])
            continue
        if not (case/"vector.json").is_file():
            continue
        data = json.loads((case/"vector.json").read_text())
        data.pop("dc_return_J")
        clean = lambda d: d["class"] == "resolved_decreasing_maxima" and not (
            d["pointwise_increase_above_floor_s"] or d["resolved_sign_reversal_s"])
        print(case.name, sum(map(clean,data.values())), sum(clean(data[k]) for k in focus),
              [(k,round(data[k]["mid_fine_max_over_floor"],2),clean(data[k])) for k in focus],
              Counter(d["class"] for d in data.values()))
