# Seven-round source handoff (2026-10-18)

Baseline: `b8733b6`; branch: `codex/seven-round-20261018`; requirement: REQ-025.
Only the assigned cpp-implementer edits C++/tests/tools. All scientific claims,
frozen acceptance gates, model domains and record identities stay unchanged.

| Round | Source result and static root cause | Commit | Checks / execution |
|---|---|---|---|
| 1 | `paired.invalid` wrongly applied extended's CdA upper bound to legacy. `PairedExperiment::Impl` creates both real backends; `simulation.cpp` accepts finite nonnegative CdA while `extended.cpp` accepts [0,20]. Test A/B separately for negative/nonfinite inputs, 0/small positive/20, nextafter(20)/21. Production code unchanged. | `393aa702a02db8379d5ddc8c0c3ca5701035f022` | `git diff --check` exit 0; clang-format 21.1.8 changed-region check exit 0. C++ / CTest **NOT-RUN**. |
| 2 | `report.degenerate` searched all HTML for `nan`, matching `parameter_provenance`. Existing `Axis` scales before subtraction and pads constant axes; no production defect established. Replace the prose search with strict finite numeric parsing of actual polyline points, circle cx/cy/r and text x/y. Require exactly two charts, one series per chart, all expected original samples, two visible endpoint markers matching the plotted endpoints, and nonempty axis labels. Keep plot bounds for data, metadata, empty-record rejection, single/zero/nonzero-constant fixtures and the opposite-sign extreme finite fixture. Production code unchanged. | This round's commit; obtain hash with `git log --oneline -- tests/experiment_report_tests.cpp`. | `git diff --check` exit 0; clang-format 21.1.8 changed-region check exit 0. C++ / CTest **NOT-RUN**. |
| 3 | Typed constexpr RGB UI/chart/HUD tokens in existing theme header; QSS installation and main QPainter chart share named values. Native control states retained; no mirror-constant tests. | `3be6c24` | diff-check and auxiliary header format exit 0; runtime **NOT-RUN**. |
| 4 | Pure C++20 Scale/map/valueAt/LUT/status API with finite/extreme/constant/invalid regression sources and headless registration. | `bbc02f5` | diff-check and auxiliary format exit 0; C++/CTest **NOT-RUN**. |
| 5 | Import caches shared scalar colors; actual scale/read-only face colors inspectable. HUD uses same valueAt/map, actual Pa ticks, constant neutral strip and per-viewport automatic-range identity. Opaque/unlit pressure drawn after translucent layers, GL state restored. | This round commit | Static checks below; Qt/GL **NOT-RUN**. |
| 6 | Focus-local deterministic camera keys; existing presets and mouse limits preserved; all paths use finite-checked setCameraState/notify. Native camera regression source added to existing adapter target. | This round commit | diff-check and auxiliary changed-region format exit 0; Qt **NOT-RUN**. |
| 7 | Pending implementation. | Pending | **NOT-RUN**. |

Historical failing logs are absent here. Root causes are established by static
source tracing, not by reproducing the historical test runs. Regression source
is written first; no red/green execution is claimed under the user's no-build
instruction. No configure, compiler, CTest, Qt, old executable, install or download
was run. Auxiliary clang-format 21.1.8 does not close the reference LLVM 23.1.3
gate. Development review and final cross-family review remain separate; this
handoff is **not independently reviewed**, with no scientific validation claim.
Changed-region formatting avoids unrelated baseline formatting churn; it is
not a whole-repository or reference-machine format gate. Rounds 1/2 are explicit
existing-contract repairs, so no new physical/numerical design was introduced.

After build execution is authorized on the reference machine, use the documented
`V:` mapping and project tools:

```powershell
.\tools\build.ps1
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^paired\.' --output-on-failure
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^report\.' --output-on-failure
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
```

These commands are pending, not results. The build script includes full CTest;
targeted commands are localization entries when needed. Preserve raw outputs
and the selected/executed/disabled test list for the actual tested commit.

Round 3: changes limited to `src/desktop_theme.hpp`, `src/desktop.cpp` and this ledger. Ruling: RGB triples are typed compile-time data; QColor conversion does not parse strings, while QSS string replacement occurs only in `theme()` at installation. Colors and sizes are assumed presentation choices, independent from scientific LUT. `git diff --check` and auxiliary clang-format 21.1.8 on theme header exit 0. Pending: reference-format gate and native control-state/main-chart inspection.

Round 4 files: `include/vehicle/scientific_colormap.hpp`, `tests/scientific_colormap_tests.cpp`, `CMakeLists.txt`, ledger. Ruling: preserve observed extrema; default zero-centered two-half mapping only for strict negative/positive spans, otherwise linear. Constant fields retain actual minimum=midpoint=maximum and neutral color. Missing/invalid have explicit status and NaN fraction; out-of-range clips color with explicit status. Normalization halves only overflowing spans, preserving adjacent/subnormal spans. RGB LUT is original, assumed encoded display RGB, with no perception/calibration claims. Range/units and automatic labeling remain the adapter's responsibility. No pressure/model changes. Pending tests: `pressure.colormap_range`, `pressure.colormap_constant`, `pressure.colormap_invalid`, `pressure.colormap_extreme` (`-R '^pressure\.colormap_'` after authorized build). No red/green execution claimed.

Round 5 files: `src/vehicle_scene.hpp/.cpp`, `tests/pressure_import_tests.cpp`, ledger. Read-only `pressureScale()` and `pressureFaceColor(face)` validate compatibility and expose the real cached display values. Existing summary Fbody/M/reference point, gauge reference, static flow/time, provenance/source/file/SHA256 remain; Cp stays missing. Imported field, integral and source hash untouched. Tests inspect constant and mixed-sign actual face caches, failed import clears scale/cache, and camera/visibility changes preserve complete summary. Ruling: independent automatic ranges are labeled per viewport; no common A/B scalar range is claimed. Legend samples real representable values through map(), so narrow floating-point intervals do not promise exact fractional inverses. Original assumed encoded RGB passes through fixed-function colors without light/fog/blend/texture tint; no colorimetric calibration claim. Server/client state and program restored. Minimum scene size remains 580x420; compact pressure layout keeps status above separate bottom scalar band; native size/DPI and GL state checks are pending. Existing `pressure.qt_import_transaction` now covers new source; no new Qt dependency. Static diff-check and auxiliary clang-format 21.1.8 changed-region checks exit 0; full reference format, C++/Qt/GL/visual/performance checks NOT-RUN. Ledger table updated to actual round3/4 commits (previous literal range line was not replaced).

Round 6 files: `src/vehicle_scene.hpp/.cpp`, `tests/camera_input_tests.cpp`, `tests/pressure_import_tests.cpp`, `CMakeLists.txt`, ledger. Keys when viewport focused: R/Home reset to original front {-38,22,8.4}; 1..6 preserve all six original presets; arrows orbit 5 degrees within original mouse ranges [-175,175]/[9,68]; +/- (= also zooms in) and PgUp/PgDn use existing exponential zoom factor and [5.9,24] m limits. Ctrl/Alt/Meta combinations and keys delivered to an unfocused viewport are passed on. Click explicitly focuses viewport. Generic setCameraState retains [-180,180]/[6,68] preset envelope, validates all fields before any mutation and only notifies on request; peer updates retain notify=false. No smoothing, timers, threads or solver changes. Tooltip/accessibility description and HUD show camera help. Native `scene.camera_keyboard` uses the existing QApplication target and sendEvent, not QtTest; validates six presets, repeated reset, finite rejection atomicity/no notifications, finite clamps, key bounds, input-box editing, no peer notification recursion and unchanged published motion fields. Non-Windows native test explicitly disabled as existing paired native checks; not counted as runtime pass. Pending authorized command: ctest preset `-R '^scene\.camera_keyboard$' --output-on-failure`, plus paired native synchronization and real focus/DPI review. All C++/Qt execution NOT-RUN.

Development-review correction after round 6 (round 5 compact HUD): reviewer found the compact-layout guard hid smoke fallback/cleared reasons. Remove that guard and render two visible lines in [12,64,width-24,46]: fallback/cleared identity and elided actual reason; pressure legend begins at h-132 (288 at minimum 420 height), leaving no overlap. Full layout retains wrapped reason. Native `scene.smoke_qt_fallback` source now imports a real synthetic pressure fixture at 580x420 in both shader/depth failure cases, retains existing fallback/GL invariants, and reports pressureLoaded/width/height checked by CMake. Fixture JSON and actual native PNGs will be retained by round7 archiving. Static diff-check/auxiliary changed-region formatting exit 0. Native rendering/visual check NOT-RUN; no scientific claim.

Round6 development-review correction: compact pressure HUD must keep the airflow identity through normal and fallback states. Its fixed line at y=53 now says `Airflow schematic / NOT CFD | pressure unvalidated / Cp missing`; fallback notice starts y=64, so it does not cover the identity. Keyboard help remains separately available. `scene.smoke_qt_fallback` adds a compact pressure/failure combination and screenshot evidence entry; it checks pressure/size/fallback invariants, NOT actual warning text pixels. Actual text visibility still requires native image review. Static diff-check exits 0; Qt/visual execution NOT-RUN.
