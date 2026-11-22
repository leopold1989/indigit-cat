# Issue #39 CLI joint session receipt

Engineering check only. `scientific_acceptance=EXCLUDED`. No independent review.

## Claim

- Claimed `main`: `c192e6ec07e956f601236f6691958c90b2a3360a`.
- Branch: `codex/issue-39-cli-joint`.
- Session: `bc-eff345b3-d540-5d55-a064-ddbab9c87f4a`.
- Model recorded by this run: `grok-4.7-high-fast`.
- Machine: Ubuntu 24.04.5 LTS x86_64, kernel 6.12.113+, 4 vCPU, 15 GiB RAM, 246 GiB disk free.
- Toolchain used: `g++` 13.3.0, CMake 3.28.3, Ninja 1.11.1 (Ubuntu package `ninja-build` 1.11.1-2, installed for this run), `clang-format-18` 18.1.3 (package `1:18.1.3-1ubuntu1`, installed for this run), Python 3.12.3.
- Build: `/tmp/issue39-baseline`, Release, `VEHICLE_DESKTOP=OFF`. Cold configure+build 147 s, exit 0. Incremental `vehicle_cli` rebuild 9 s, exit 0.
- Final `vehicle_cli` SHA-256: `8df21eca7bcf7dd7e10455f2fbf0fb4aeb61a4b2d4b752bdb65644a84de11880`.
- `src/headless.cpp` SHA-256: `538478ce5427b514aeee8b393cbf1e7fc21351fa72a3bd73390f5125d34519ca`.

## Gap on the claimed main, before the edit

Baseline CLI SHA-256 `8cb91125d67a3400550ccd691a42947d13e46070bdbb7919b9b74b0c207ec567`.

`vehicle_cli --model prototype --prototype-config tests/data/prototype/ev-assumed.json` exited 0. Manifest integrator was `dormand-prince-54-full-guided-1`. `electrical_configuration_sha256` and `thermal_configuration_sha256` were empty. Adding `battery`, `thermal`, or `jointSolver` exited 2 with `unknown field` and published no CSV.

## Direct final CLI

```text
vehicle_cli --model prototype --prototype-config tests/data/prototype/mechanical-electrical-thermal.json --output /tmp/issue39-direct/joint.csv
vehicle_cli --replay /tmp/issue39-direct/joint.csv.manifest.json
```

Both exited 0. Replay: `max_normalized_difference=0`, tolerance `1e-6`, `REPRODUCED`. Integrator `dormand-prince-54-prototype-joint-1`. Electrical hash `d16e676f6c5ea3fedeccb315445f637009aa24888ab6101312eaacee191f3851`. Thermal hash `f6cb8cfb3e2e1363a497fc2e75617dbc95a1f13d0ca2173d1b1fab82b90d1eb4`. Journal SOC `0.5 -> 0.49999989999880917`, temperature `310 -> 308.42613664357606`. Decoded final snapshot trace: 64 accepted trials and 1 embedded-error rejection. Raw CSV/manifest stayed in `/tmp` and are not committed. Their SHA-256 values are `38ec0cd1eebd38d2a63ce3ddfef71ffda64f99c025de04a1bad5bbdf2037db3e` and `b37ba7181919820255c25a3017e02c859628621a2b4ab06178a17fdfaa7ffe12`.

Input SHA-256: joint fixture `7e6bfd46b8fb8af2a4856546a9498b8b8d13444abde7d31095d408f1fce065a4`, electrical `3ff65464bd5ea18b4ec4f3e0a786250bf36e3d141fc0ee71bffe71bfdb763050`, thermal `20226c16b39406348564a2a70e5f5ebe3099eb3f086d485486ed6afb96850f97`.

The same final binary replayed the pre-edit `ev-assumed` manifest with difference 0, and rewrote that config to a byte-identical CSV.

## CTest

`ctest -N -R '^(prototype_cli.|prototype_session.|prototype_recording.|prototype_electrical.|prototype_thermal.|prototype_powertrain.|dynamic_cli.)'` matched 39 tests.

Full run on this binary, before the assertion script was inlined into the CMake file: 39/39 passed, exit 0, 820.56 s. `prototype_powertrain.integration_refinement` passed in 813.33 s. The other 38 tests were `fast`, 7.23 s.

After inlining the same assertion/mutation script into `tests/prototype_cli_test.cmake` (no C++ or fixture change): `ctest -R '^prototype_cli\.'` 16/16 passed, exit 0, 3.19 s. That set includes the five existing selectors and the eleven new ones.

`cmake --build /tmp/issue39-baseline --target format-check` with `/usr/bin/clang-format-18` exited 0. Issue #14 remains open; this measurement does not close it. Issue #29 remains open; the #29 performance, package, and full-suite gates were not run.
