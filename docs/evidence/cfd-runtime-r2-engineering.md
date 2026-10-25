# CFD runtime R2 engineering evidence (task23)

Status: **engineering incomplete / scientific unvalidated**. This card records software-delivery facts only; it is not a scientific acceptance card and does not carry `mapEligible` or `scientific_validated`.

## Delivered software increments (local commits, no push / no main merge)

| Area | Commit / evidence | Verified by |
|---|---|---|
| CFD result import precision | `b347842` (cfd-r2-data) | task14 independent review |
| Quality admission/rejection | `c750121` (cfd-r2-data) | task15 final review (140/140 probe) |
| Six-axis map build/rejection | `c4ffeb6` (cfd-r2-data) | task16 rereview2 confirmed (72/72) |
| C++ six-axis import/freeze/replay boundary | `c816e7c` (cfd-r2-core) | task17 confirmed (55/55 probe) |
| Qt field/mask/history inspection | `c571625` (cfd-r2-qt) | task18 confirmed |
| Qt map freeze/export + typed-unsupported CLI replay | `ceff4e0` (cfd-r2-qt) | task20 confirmed |
| Full software regression / deployment / launch | task21 REPORT (`270/270` CTest, format 0, release deploy, GUI/CLI launch, Python 243 OK) | build-runner evidence |

## Scenario dispatch (task23)

`tools/cfd/verify_integration.py` registers every approved-plan scenario. Scenarios whose complete interface is not implemented return nonzero `blocked` with **0 samples**; they are never fabricated as PASS. `tools/cfd/tests/test_integration_dispatch.py` asserts:

- all approved Q scenarios are registered;
- `bundle-*`, `application-freeze-replay`, `qt-map-export-replay` etc. without a complete consumer/G-PORTS stay blocked with zero samples;
- a registered CTest handler without a real build directory is blocked, not passed;
- relative evidence paths are rejected (`UnsafePath`);
- unknown scenarios are rejected.

Registered real-execution handlers (when the context provides an absolute `BuildDir` and `ctest`): `cfd.qt_job`, `cfd.qt_fields`, `cfd.qt_map_replay`. A passing handler is recorded as `passed_software` with `executedSamples=0` and a note that no live solver samples were produced.

## Scientific / blocked inputs

- G-PROFILE, G-REF, G-SOLVER, G-PORTS (DES-038, task19), G-RIGHTS are missing → scientific runs **NOT-RUN**, 0 samples.
- Original legacy C still fails the frozen 2% gate: declared 0.0707454, frozen-form recompute 0.7019875.
- Complete mechanical map replay and joint six-component/tyre-load/work target remain **NOT-RUN**.
- `scientificState=unvalidated`; two-gate same-family (DeepSeek) → not independently reviewed.

## F2 fix note (2026-10-25)

- CTest handlers now require --no-tests=error, a real CTestTestfile.cmake BuildDir identity and a parsed positive test count; empty/no-match/timeout cases are failed/blocked with 0 samples, never a false PASS.
- qt-map-export-replay/qt-map-unsupported-or-stale are blocked (complete consumer/G-PORTS missing); viewer-* handlers are fixture-only software checks with real solver fields NOT-RUN.
- Timeout kills the child and still writes scenario.json.
