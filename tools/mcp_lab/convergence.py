import math
import sys
import hashlib
import json

from .oracles import result
from .contracts import canonical
from .files import sha256
from .recording import read_recording
from .candidate import CLI_SHA256


def smooth_bundle(recordings, scenarios):
    if len(recordings) != 3 or len(scenarios) != 3:
        raise ValueError("three actual records/scenarios required")
    mode = scenarios[0]["modelMode"]
    steps = [s["parameters"]["stepS"]["value"] for s in scenarios]
    if mode == "dynamic" or steps[2] < .0005:
        return {"check": result("convergence.smooth", "not_applicable", "no legal three-level public grid", threshold=.01), "quantities": {}}
    candidate_ids = set()
    for recording, scenario in zip(recordings, scenarios, strict=True):
        actual = read_recording(recording.path, scenario)
        if actual != recording or actual.manifest["step_s"] != scenario["parameters"]["stepS"]["value"]:
            raise ValueError("record object/grid differs from its actual native manifest/CSV")
        folder = recording.path.parent
        sealed = json.loads((folder / "record.json").read_bytes())
        expected_hash = hashlib.sha256(canonical(scenario)).hexdigest()
        if sealed["inputHash"] != expected_hash or (folder / "scenario.json").read_bytes() != canonical(scenario):
            raise ValueError("record input is not the corresponding frozen scenario")
        if sealed["parameterSnapshot"] != scenario["parameters"] or sealed["binaryHash"] != CLI_SHA256:
            raise ValueError("bundle parameter/binary identity differs")
        for name in ("trajectory.csv", "trajectory.csv.manifest.json"):
            artifact = next(a for a in sealed["artifacts"] if a["relativeName"] == name)
            if sha256(folder / name) != artifact["sha256"]:
                raise ValueError("bundle artifact differs from published record")
        candidate_ids.add(sealed["candidateId"])
    if len(candidate_ids) != 1:
        raise ValueError("bundle requires one candidate")
    controls = [{k: v for k, v in s.items() if k not in {"parameters", "caseId", "parentCaseIds"}} |
                {"parameters": {k: v for k, v in s["parameters"].items() if k != "stepS"}} for s in scenarios]
    if any(c != controls[0] for c in controls) or steps != [steps[0], steps[0] / 2, steps[0] / 4]:
        raise ValueError("bundle must differ only by case identity and h/h2/h4")
    if any(record.manifest["events"] for record in recordings) or mode != "legacy":
        return {"check": result("convergence.smooth", "unvalidated", "event/internal stepping domain not approved as a smooth triple", threshold=.01), "quantities": {}}
    last = [r.rows[-1] for r in recordings]
    quantities = ["position_x_m", "speed_x_m_s", "work_J", "dissipated_J"]
    output, errors, applicable = {}, [], True
    for key in quantities:
        y0, y1, y2 = [row[key] for row in last]
        d01, d12 = y1 - y0, y2 - y1
        platform = max(abs(d01), abs(d12)) <= 64 * sys.float_info.epsilon * max(abs(y0), abs(y1), abs(y2), 1)
        monotone = d01 * d12 > 0 and abs(d12) < abs(d01)
        p = math.log(abs(d01 / d12), 2) if monotone and not platform else None
        extrapolated = y2 + d12 / (2 ** p - 1) if p is not None else None
        output[key] = {"values": [y0, y1, y2], "d01": d01, "d12": d12, "platform": platform, "monotone": monotone,
                       "p": p, "richardson": extrapolated,
                       "gci": 1.25 * abs(d12) / max(abs(y2), 1) / (2 ** p - 1) if p is not None else None}
        applicable &= monotone and not platform
        errors.append(abs(d12) / max(abs(y2), 1))
    error = max(errors)
    status = "pass" if error <= .01 else "failed"
    if not applicable:
        status = "unvalidated"
    return {"check": result("convergence.smooth", status, "actual matched three-grid records; platform/nonmonotone never passes",
                           error, .01, quantities), "steps": steps, "quantities": output}
