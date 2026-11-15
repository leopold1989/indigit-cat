# Reproduce Issue #27

From the checkout, on macOS or Linux with a C++20 compiler, Python 3.12, CMake and Ninja already installed:

```sh
python3 tools/issue27_a5_diagnose.py
```

The runner verifies the archived fixture and raw formal hashes, builds Release with `VEHICLE_DESKTOP=OFF`, builds the archived probe and a separate instrumented probe using the existing target's flags, and runs all controls plus targeted CTest. Raw data, diagnostic source copies, compiler invocations, command exit codes, stdout/stderr sizes and SHA-256 digests are in the printed `/tmp/issue27-runs-…` directory. Read `analysis.stdout` for the numeric summary and `manifest.json` for the raw receipts. It is safe to rerun: every run has a fresh output directory. Results can differ at floating-point scale across platforms. The archive and the fresh controls are always recorded separately.

The macOS run used the existing pinned project tools outside this worktree. Its explicit arguments were:

```sh
tool=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin
"$tool/python" tools/issue27_a5_diagnose.py \
  --build /private/tmp/issue27-a5-build --jobs 6 \
  --cmake "$tool/cmake" --ninja "$tool/ninja" \
  --clang-format /Library/Developer/CommandLineTools/usr/bin/clang-format
```

`--clang-format` additionally executes the repository-wide read-only format gate. This base has existing violations, so the command returns nonzero with that option on this Mac; the diagnostics and their exit codes are still collected. The default test subset does not write to the checkout. Use `--full-ctest` only in a disposable checkout: the existing `prototype_drive.coupled_pitch` test writes Task 13 output under the source path. No Qt, remote calls, third-party Python packages or new build dependencies are required.

The diagnostic copy of the joint integrator is linked only into the probe; it does not change repository source, product binaries or any frozen criterion. Mesh replay reads the original accepted times and step sizes and asserts the embedded/rate/domain checks. Numerical output matches the original, while snapshots containing solver traces can hash differently because the discarded attempts are absent. The forced split run inserts only the three common approximate camber-zero times and retains all original accepted endpoints. The fixed-step experiments use a separately labelled diagnostic error scale so the controller cannot determine the mesh. All fields remain in SI.
