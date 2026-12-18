#!/bin/bash
# Rebuild the unmodified solvers, rerun the existing filtered tests, and run the P1 probe.
set -euo pipefail
ROOT=/data1/physics-audit/P1
EVID=/data1/physics-audit/P1-evidence
SRC="$ROOT/tools/qa/physics_core/p1_lateral_stability"
mkdir -p "$EVID" "$SRC/results"

cmake -S "$ROOT" -B "$EVID/build" -G Ninja -DVEHICLE_DESKTOP=OFF
cmake --build "$EVID/build" --target vehicle_lateral_tests vehicle_extended_tests
set +e
ctest --test-dir "$EVID/build" \
    -R '^(lateral[.]|extended[.](endpoint_ay.*|lateral_turn)$)' \
    --output-on-failure --no-tests=error \
    | tee "$EVID/ctest.txt" "$SRC/results/ctest_original.txt"
ctest_status=${PIPESTATUS[0]}
set -e
if [[ "$ctest_status" -ne 0 ]]; then
    echo "ctest failed: $ctest_status" >&2
    exit "$ctest_status"
fi

cmake -S "$SRC" -B "$EVID/probe-build" -G Ninja \
    -DVEHICLE_INCLUDE="$ROOT/include" \
    -DVEHICLE_CORE_LIB="$EVID/build/libvehicle_core.a" \
    -DVEHICLE_COMMON_LIB="$EVID/build/libvehicle_common.a"
cmake --build "$EVID/probe-build"
"$EVID/probe-build/p1_lateral_reference" "$EVID/reference.csv" | tee "$EVID/reference.log"
"$EVID/probe-build/p1_lateral_probe" "$SRC/results" | tee "$EVID/probe.log"
cmp "$EVID/reference.csv" "$SRC/results/analytic_reference.csv"

if nm -C "$EVID/probe-build/p1_lateral_reference" | grep -q 'lateral::advance'; then
    echo "reference binary references lateral::advance" >&2
    exit 1
fi

{
    echo "solver_source_commit=$(git -C "$ROOT" rev-parse HEAD)"
    echo "scientific_validation=unvalidated"
    echo "parameter_source=assumed"
    echo "rd72_study=not_applicable"
    cmake --version | head -n 1
    g++ --version | head -n 1
    ninja --version
    echo "reference_calls_lateral_advance=0"
} > "$SRC/results/toolchain.txt"

(
    cd "$SRC/results"
    sha256sum analytic_reference.csv comparison.csv piecewise.csv entry_freeze.csv reachability.csv \
        extended_dynamic.csv summary.md execution.txt execution_checks.csv ctest_original.txt toolchain.txt \
        > SHA256SUMS
)
echo "probe_results=$SRC/results"
echo "evidence=$EVID"
