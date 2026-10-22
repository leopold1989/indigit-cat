# Engineering hardening implementation plan

Goal: satisfy REQ-030 through reproduced fixes and std-only module boundaries.
Architecture: vehicle_common -> domain/import/config -> recording -> application -> CLI/Qt.
Tech stack: existing C++20/CMake/CTest; no additional required package.
Spec: `docs/requirements/REQ-030.md` (includes executable LangGPT prompt).

Executed 2026-10-22. Engineering result: 200/200 headless CTests and format-check passed on the documented diagnostic environment; cross-family review remains pending. Code commit `e44768f12c9ebcf36f42814817f32629f1a56a03` was pushed and its remote SHA verified. See `docs/reviews/REV-044.md` for findings and limitations.

## Task 1: Reproduce defects

- [x] Add `tests/engineering_hardening_tests.cpp` and CTest selectors.
- [x] Configure isolated headless diagnostic build with verified absolute tool paths.
- [x] Observe failures for integer precision/rejection, replay ownership, size and NUL boundaries.

## Task 2: Shared library and functional modules

- [x] Extract hash from manifest into `src/common/sha256.cpp`, public `include/vehicle/common/sha256.hpp`; keep app compatibility.
- [x] Add bounded read and owned scratch directory RAII, with standalone unit tests.
- [x] Split CMake targets for JSON, dynamic configuration, recording and application orchestration; importers no longer link application just to hash.
- [x] Migrate duplicate bounded readers and temporary-directory handling.

Interfaces: vehicle_common exposes std::string/path APIs only; recording consumes common and config; application retains a transitive compatibility facade.

## Task 3: Input and ownership fixes

- [x] Exact checked integer conversion, no floating-to-integer UB.
- [x] Require full CSV token consumption including embedded NUL bytes.
- [x] Use exclusively created scratch directory instead of predictable adjacent temporary file.
- [x] Enforce explicit bounded read policies; distinguish rejection from successful recording/replay.
- [x] Run all new regression cases and existing headless CTest.

## Task 4: Review and delivery

- [x] Record actual compiler/tool identities, full test counts, format results and limitations.
- [x] Fresh-context whole-branch engineering review; fix important reproducible findings.
- [x] Keep cross-family review pending; no scientific completion claim.
- [x] Commit and push `codex/engineering-hardening-modules-20261022`; verify remote SHA.

Review focus: allocation amplification, scratch cleanup ownership, failure paths, schema compatibility, static-library cycles and hidden application dependencies. Diagnostic tools do not replace the frozen reference build. Progress/evidence logs live under ignored `experiments/engineering-hardening/` during work; durable final summary goes in `docs/reviews/`.
