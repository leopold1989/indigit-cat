#!/usr/bin/env bash
# Out-of-tree build and P2 probe. Does not modify the source tree's build files.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
PROBE_SRC="${ROOT}/tools/qa/physics_core/p2_combined_grip"
EVID="${P2_EVIDENCE_DIR:-/data1/physics-audit/P2-evidence}"
BUILD="${EVID}/build"
PROBE_BUILD="${EVID}/probe-build"
OUT="${EVID}/p2_combined_grip"

mkdir -p "${EVID}"
cmake -S "${ROOT}" -B "${BUILD}" -G Ninja -DVEHICLE_DESKTOP=OFF
ninja -C "${BUILD}" vehicle_extended_tests vehicle_wheel_contact_tests vehicle_component_dynamics_tests
set +e
ctest --test-dir "${BUILD}" \
    -R '^(extended\.lateral_turn|extended\.lateral_load_transfer|wheel_contact\.combined_slip|component_dynamics\.small_slip_limit)$' \
    --no-tests=error --output-on-failure | tee "${EVID}/ctest-p2.log"
CTEST_EXIT=${PIPESTATUS[0]}
set -e
cmake -S "${PROBE_SRC}" -B "${PROBE_BUILD}" -G Ninja \
    -DVEHICLE_SOURCE_DIR="${ROOT}" \
    -DVEHICLE_BUILD_DIR="${BUILD}"
ninja -C "${PROBE_BUILD}"
SHA="$(git -C "${ROOT}" rev-parse HEAD)"
"${PROBE_BUILD}/p2_combined_grip_probe" "${OUT}" "${SHA}"
mkdir -p "${PROBE_SRC}/results"
cp -a "${OUT}/cases.csv" "${OUT}/trajectory.csv" "${OUT}/friction_screen.csv" \
    "${OUT}/slip_samples.csv" "${OUT}/constitutive_signs.csv" "${OUT}/summary.md" \
    "${PROBE_SRC}/results/"
{
    echo "ctest_exit=${CTEST_EXIT}"
    echo "probe_tree=${SHA}"
    echo "cmake=$(cmake --version | head -1)"
    echo "gxx=$(g++ --version | head -1)"
    echo "ninja=$(ninja --version)"
    sha256sum "${OUT}/cases.csv" "${OUT}/trajectory.csv" "${OUT}/friction_screen.csv" \
        "${OUT}/slip_samples.csv" "${OUT}/constitutive_signs.csv" "${OUT}/summary.md"
} | tee "${OUT}/sha256.txt"
cp -a "${OUT}/sha256.txt" "${PROBE_SRC}/results/sha256.txt"
exit "${CTEST_EXIT}"
