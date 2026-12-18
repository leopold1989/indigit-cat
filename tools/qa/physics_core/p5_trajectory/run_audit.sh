#!/bin/bash
# Out-of-tree build and P5 trajectory probe. Does not modify the source tree's
# solvers, headers, root CMake, or CI, and does not run RD72.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
EVID="${P5_EVIDENCE:-/data1/physics-audit/P5-evidence}"
cmake -S "$ROOT" -B "$EVID/build" -G Ninja -DVEHICLE_DESKTOP=OFF
ninja -C "$EVID/build" vehicle_extended_tests vehicle_grade_tests vehicle_component_dynamics_tests
cmake -S "$ROOT/tools/qa/physics_core/p5_trajectory" -B "$EVID/probe-build" -G Ninja \
    -DVEHICLE_SOURCE_DIR="$ROOT" \
    -DVEHICLE_BUILD_DIR="$EVID/build"
ninja -C "$EVID/probe-build"
"$EVID/probe-build/p5_trajectory_probe" "$EVID/p5"
ctest --test-dir "$EVID/build" \
    -R '^(extended\.(energy|lateral_turn)|physics\.grade_extended|component_dynamics\.straight_oracle)$' \
    --no-tests=error --output-on-failure
