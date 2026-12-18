#!/usr/bin/env bash
# Out-of-tree build and PHYS-CORE-1218-P3 probe. Does not modify production sources.
set -u
set -o pipefail

ROOT=/data1/physics-audit/P3
EVID=/data1/physics-audit/P3-evidence
HERE="$ROOT/tools/qa/physics_core/p3_aero_admission"
status=0

mkdir -p "$EVID/cmake-build" "$EVID/probe-build" "$EVID/p3_aero_admission" "$HERE/results"

{
  echo "g++ $(g++ -dumpversion)"
  cmake --version | head -1
  echo "ninja $(ninja --version)"
  echo "HEAD $(git -C "$ROOT" rev-parse HEAD)"
  echo "baseline 3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a"
} > "$EVID/p3_aero_admission/toolchain.txt"

if ! cmake -S "$ROOT" -B "$EVID/cmake-build" -G Ninja -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON; then
  status=1
fi
if ! ninja -C "$EVID/cmake-build" vehicle_prototype_aero_tests; then
  status=1
fi

ctest --test-dir "$EVID/cmake-build" -R '^prototype_aero\.(wrench_transform|reject_unconverged)$' --output-on-failure --no-tests=error \
  > "$EVID/p3_aero_admission/ctest.log" 2>&1
ctest_status=$?
cat "$EVID/p3_aero_admission/ctest.log"
if [[ "$ctest_status" -ne 0 ]]; then
  status=1
fi

bin="$EVID/cmake-build/vehicle_prototype_aero_tests"
"$bin" wrench_transform > "$EVID/p3_aero_admission/wrench_transform.log" 2>&1
wstatus=$?
cat "$EVID/p3_aero_admission/wrench_transform.log"
"$bin" reject_unconverged > "$EVID/p3_aero_admission/reject_unconverged.log" 2>&1
rstatus=$?
cat "$EVID/p3_aero_admission/reject_unconverged.log"
if [[ "$wstatus" -ne 0 || "$rstatus" -ne 0 ]]; then
  status=1
fi

if ! cmake -S "$HERE" -B "$EVID/probe-build" -G Ninja -DVEHICLE_REPO="$ROOT" -DVEHICLE_CORE_BUILD="$EVID/cmake-build"; then
  status=1
fi
if ! ninja -C "$EVID/probe-build" p3_aero_admission_probe; then
  status=1
fi

probe="$EVID/probe-build/p3_aero_admission_probe"
if [[ -x "$probe" ]]; then
  "$probe" "$HERE/inputs/normal_sample.json" "$HERE/results/compact.json" "$ROOT" \
    > "$EVID/p3_aero_admission/probe.log" 2>&1
  pstatus=$?
  cat "$EVID/p3_aero_admission/probe.log"
  if [[ "$pstatus" -ne 0 ]]; then
    status=1
  fi
  cp -f "$HERE/results/compact.json" "$HERE/results/summary.md" "$HERE/results/compact.json.sha256" \
    "$EVID/p3_aero_admission/" || status=1
else
  status=1
fi

{
  echo "ctest_exit=$ctest_status"
  echo "wrench_transform_exit=$wstatus"
  echo "reject_unconverged_exit=$rstatus"
  echo "probe_exit=${pstatus:-missing}"
  echo "script_exit=$status"
} >> "$EVID/p3_aero_admission/toolchain.txt"

exit "$status"
