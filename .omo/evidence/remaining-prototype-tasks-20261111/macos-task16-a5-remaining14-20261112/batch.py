"""Run independent cases with isolated outputs, then audit successful cases."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from sys import argv

s, v = map(Path, argv[1:3])
py = str(v / "python")


def run(spec: str) -> tuple[str, int]:
    label, m, schedule = spec.split(":")
    mode = int(m)
    out = s / label
    out.mkdir()
    command = [py, s / "receipt.py", s, label, s / "joint_probe", out, m, schedule]
    code = subprocess.run(command, check=False).returncode
    if code == 0:
        step = .004 if 125 <= mode <= 148 else .008
        intervals = 8 if 125 <= mode <= 148 else 4
        maximum = .000125 if schedule == "cap" else .004
        initial = .00014 if schedule == "initial" else maximum
        for script, args in (
            ("audit-vector.py", (out / "vector.json",)),
            ("compare_joint.py", (str(step), str(intervals))),
            ("verify_trace.py", (str(step), str(maximum), str(initial), str(intervals))),
        ):
            subprocess.run([py, s / script, out, *args], check=True)
    return label, code


with ThreadPoolExecutor(max_workers=5) as pool:
    for item in pool.map(run, argv[3:]):
        print(*item, flush=True)
