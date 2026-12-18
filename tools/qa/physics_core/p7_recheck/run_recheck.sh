#!/bin/sh
# Rebuild the unmodified baseline solver and rerun the P7 recheck.
# Evidence stays outside the worktree. Product sources are not edited.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/../../../.." && pwd)
EVIDENCE=${P7_EVIDENCE:-/data1/physics-audit/P7-evidence}
mkdir -p "$EVIDENCE"
python3 "$HERE/identity_check.py" "$EVIDENCE/identity.json"
cmake -S "$ROOT" -B "$EVIDENCE/build" -G Ninja -DVEHICLE_DESKTOP=OFF
ninja -C "$EVIDENCE/build" vehicle_core
cmake -S "$HERE" -B "$EVIDENCE/probe-build" -G Ninja \
  -DVEHICLE_ROOT="$ROOT" \
  -DVEHICLE_BUILD="$EVIDENCE/build"
ninja -C "$EVIDENCE/probe-build"
"$EVIDENCE/probe-build/p7_recheck_probe" "$EVIDENCE/observations"
python3 "$HERE/analytic_check.py" \
  "$EVIDENCE/observations" \
  "$EVIDENCE/identity.json" \
  "$HERE/results"
cp "$EVIDENCE/observations/observations.tsv" "$HERE/results/observations.tsv"
cp "$EVIDENCE/observations/steps_p5_accel.tsv" "$HERE/results/steps_p5_accel.tsv"
cp "$EVIDENCE/observations/steps_p5_uniform.tsv" "$HERE/results/steps_p5_uniform.tsv"
