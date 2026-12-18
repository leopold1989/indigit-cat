#!/usr/bin/env bash
# Out-of-tree probe for PHYS-CORE-1218-P4. Does not configure the vehicle tree.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
EVID="${P4_EVIDENCE:-/data1/physics-audit/P4-evidence}"
BASELINE="${P4_BASELINE:-3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a}"
cmake -S "$(dirname "$0")" -B "$EVID/probe-build" -G Ninja \
    -DVEHICLE_ROOT="$ROOT" -DVEHICLE_BUILD="$EVID/build" -DP4_BASELINE="$BASELINE"
ninja -C "$EVID/probe-build" p4_geometry_probe
mkdir -p "$EVID"
"$EVID/probe-build/p4_geometry_probe" | tee "$EVID/p4_geometry_probe.txt" | tee "$(dirname "$0")/results.txt"
sha256sum "$EVID/p4_geometry_probe.txt" | tee "$EVID/p4_geometry_probe.sha256"
