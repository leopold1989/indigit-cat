# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# How to run: rtk R:/.venv/Scripts/python.exe -X utf8 -B <this-file>
"""Bind all original failure groups to the implemented construction controls."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
TRIAGE: Final = HERE.parent / "assembly-material-triage-20261103T0011Z/evidence.json"
MATRIX: Final = {
    "G01": ("Front block coolant neck, above the retained flange", ["G01-coolant-clears-retained-flange", "source-mode-0-socket-28-host-joint", "source-mode-0-route-14-end-1-clamp"]),
    "G02": ("Complete supported harness with real coil-entering boots", ["G02-complete-supported-harness", "actual-supported-harness-clears-rail", "source-mode-0-support-*"]),
    "G03": ("Separate head coolant and intake approaches", ["G03-coolant-clears-complete-intake", "source-mode-0-route-13-end-1-joint", "actual-route-remote-intrusion"]),
    "G04": ("Four distinct plenum runner necks and trimmed terminals", ["source-mode-*-socket-1-host-joint", "source-mode-*-socket-5-host-joint", "source-mode-*-socket-9-host-joint", "source-mode-*-socket-13-host-joint"]),
    "G05": ("Separate plenum charge end face and runner side-face ports", ["G05-distinct-plenum-circuits", "common-host-is-not-transitive", "source-mode-0-socket-24-host-joint"]),
    "G06": ("Independent constant-X runners feeding four collector ports", ["G06-G10-complete-exhaust-cast-corridors", "actual-route-remote-intrusion", "common-host-is-not-transitive"]),
    "G07a": ("Real collector, outlet neck, separate connector, radial casting entry", ["G06-G10-complete-exhaust-cast-corridors", "source-mode-*-socket-16-host-joint", "source-mode-*-socket-17-host-joint"]),
    "G07b": ("Collector corridor outside the complete remote scroll material", ["G06-G10-complete-exhaust-cast-corridors", "cast-mode-*-turbo-exhaust-complete"]),
    "G08": ("Finite annular axial throat with occupied engagement in all64 sectors", ["cast-mode-*-turbo-exhaust-complete", "cast-mode-*-turbo-exhaust-engagement.csv"]),
    "G09": ("Radial shoulder engages only sectors62/63 of each complete casting", ["cast-mode-*-turbo-*-radial-*-removed", "cast-mode-*-turbo-*-radial-*-restored", "cast-mode-*-turbo-*-radial-engagement.csv"]),
    "G10": ("Axial tangent clears full exhaust volute before descending", ["G06-G10-complete-exhaust-cast-corridors", "source-mode-*-route-9-end-0-joint"]),
    "G11": ("Independent axial raw inlet, external clamp and complete route", ["G11-raw-inlet-clears-compressor-casting", "source-mode-0-socket-20-host-joint", "source-mode-0-route-10-end-1-clamp"]),
    "G12": ("Actual compressor discharge neck and inserted hot-charge terminal", ["source-mode-0-socket-21-host-joint", "source-mode-0-route-11-end-0-joint"]),
    "G13": ("Actual axial exit neck and trimmed tangent downpipe", ["source-mode-*-socket-18-host-joint", "source-mode-*-route-9-end-0-joint"]),
    "G14": ("Downpipe outside all retained mount paths and rubber/pin bodies", ["G14-downpipe-clears-retained-mounts", "actual-pin-segment-connected-without-joint", "actual-pin-segment-finite-joint"]),
    "G15": ("Filter between mount corridors, connected by actual rib/boss neck", ["G15-filter-clears-retained-mounts", "source-mode-*-support-*"]),
    "G16": ("Reservoir return physically separate from oil filter", ["G16-reservoir-return-clears-filter", "source-mode-0-route-15-end-1-joint"]),
    "G17": ("Reservoir return physically separate from four mount units", ["G17-reservoir-return-clears-mounts", "source-mode-0-socket-30-host-joint"]),
    "G18": ("Separated cooling housings with actual tower/fan/intercooler supports", ["G18-complete-cooling-and-supports", "actual-cooling-stack-separated", "source-mode-0-support-*"]),
    "G19": ("Cold-charge complete path outside radiator material", ["G19-cold-charge-clears-radiator", "source-mode-0-route-12-end-0-joint"]),
    "G20": ("One airbox outlet and a downstream path that does not re-enter it", ["G20-raw-route-leaves-airbox", "source-mode-0-socket-19-host-joint"]),
    "G21": ("Hot-charge route clears airbox and its real mounting supports", ["G21-hot-charge-clears-airbox", "actual-clamp-in-unrelated-structure"]),
    "G22": ("Airbox clear of unchanged tower, with two actual supports", ["actual-airbox-clears-fixed-tower", "G18-complete-cooling-and-supports", "source-mode-0-support-*"]),
    "G23": ("Distinct raw-inlet and boosted-charge material including all clamps", ["G23-complete-distinct-raw-and-charge", "actual-inlet-charge-separated", "actual-inlet-charge-crossing-negative"]),
}


def main() -> None:
    diagnosis = json.loads(TRIAGE.read_text(encoding="utf-8"))
    request = json.loads((HERE / "LEASE_REQUEST.json").read_text(encoding="utf-8"))
    source = json.loads((HERE / "source-recipe.json").read_text(encoding="utf-8"))
    assert len(diagnosis["groups"]) == len(MATRIX) == 24
    assert sorted(pair["rawIndex"] for pair in diagnosis["pairs"]) == list(range(94))
    assert all(pair["nativeOutcomeUnchanged"] == "FAIL" for pair in diagnosis["pairs"])
    assert sorted(index for group in diagnosis["groups"] for index in group["rawIndices"]) == list(range(94))
    rows = []
    for group in diagnosis["groups"]:
        construction, controls = MATRIX[group["id"]]
        rows.append({"group": group["id"], "oldRawIndices": group["rawIndices"], "oldClassification": group["category"],
                     "oldResult": "FAIL_IMMUTABLE", "currentConstruction": construction, "actualControlArtifacts": controls,
                     "currentNativeControlStatus": "AWAIT_CURRENT_CANDIDATE_EXECUTION", "sourceOwner": "engineBayConstruction / StudioDraw::engineStatic, turboScroll, sourceBayConnections",
                     "removalControls": "Every actual socket/route/support joint has explicit -removed/-joint-removed controls; cast shoulder and occupied interior probes are explicit. No graph-transitive permission."})
    manifest = []
    for row in diagnosis["boundNativeArtifacts"]:
        path = Path(row["path"])
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        assert sha == row["sha256"]
        manifest.append({"path": str(path), "sha256": sha, "bytes": path.stat().st_size})
    report = {"schema": "task8-current-construction-control-matrix-1", "recordedUtc": datetime.now(timezone.utc).isoformat(),
              "sourceFingerprint": request["sourceFingerprint"], "candidateDigestIncludingTests": request["candidateDigestIncludingTests"],
              "triageSha256": hashlib.sha256(TRIAGE.read_bytes()).hexdigest(), "oldNativeArtifacts": manifest, "groups": rows,
              "oldConnectionInputs": source["all676ConnectionInputsReconciled"], "oldCaseJoinInputs": source["all144JoinInputsReconciled"],
              "allModeControlCatalogs": ["connection-catalog-mode-" + str(mode) + ".json" for mode in range(4)],
              "newHostControlCatalogs": ["host-control-catalog-mode-" + str(mode) + ".jsonl" for mode in range(4)],
              "sourceRouteBound": str(HERE / "route-bounds.json"), "sourceReady": False, "fullTask8": False,
              "remaining": "Current complete local control evidence, independent Flash/high review, separate full affected native acceptance/continuous gates/registered cases/current Qt and final independent gate."}
    assert len(report["oldConnectionInputs"]) == 676 and len(report["oldCaseJoinInputs"]) == 144
    (HERE / "construction-matrix.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"groups": len(rows), "oldPairs": 94, "oldConnections": 676, "oldJoins": 144, "oldRawBindingsVerified": len(manifest), "sourceReady": False}))


if __name__ == "__main__":
    main()
