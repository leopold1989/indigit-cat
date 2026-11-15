# Gate review: issue 29 full-format increment

- Verdict: **APPROVE**
- codeQualityStatus: **CLEAR**
- recommendation: **APPROVE**
- blockers: none
- Reviewed head: `e31c22d8b5375b0972279c73999f667b195ee36f`
- Base / origin/main: `4c38647c05bea0599fcf2f4d652aea68a111d839`
- Branch: `codex/issue-29-full-format` (one non-merge commit on that base; not on `origin/main`)
- Review worktree: `/Users/wuray/.codex/worktrees/issue29-full-format-review/project` (clean detached HEAD)
- Science: **EXCLUDED**. This does not approve scientific acceptance, and it does not close #29.

## Skill perspective

This check ran. `git-master` was loaded before any git command (status/history only; no commit, rebase, or push). `remove-ai-slops` and `programming` (`references/testing/junk-classes.md` plus the shared junk-test bar) were applied to the diff and the new evidence. `review-work` was used only as this session's checklist; no subreviewer was spawned.

The diff does not violate either skill perspective. It adds no tests, deletes no tests, and does not reshape an assertion. There is no deletion-only test, removal certificate, tautology, implementation-constant mirror, brittle prompt pin, untyped escape hatch, or new production parse/normalize path. The compact evidence is the requested audit record, not a production extractor. C++ is outside the programming skill's Python/Rust/TypeScript/Go write-gate; the junk-test table was still applied. `omo-agent-toolkit ulw-loop status` was not available, so this user-specified reviews path is the report location.

## Findings

### CRITICAL
None.

### HIGH
None.

### MEDIUM
None.

### LOW
None that require a change. Residual limits are listed below and are already inside the increment's stated non-goals.

## Verified scope

`git diff --name-only 4c38647..e31c22d` is 58 files: 42 C/C++ sources and 16 evidence files under `.omo/evidence/issue29-full-format-20261114/` (58874 bytes). No additions or deletions. Not touched: `.github/`, `CMakeLists.txt`, `.clang-format`, acceptance/PRD/physics status docs, test registration.

The 42 sources are exactly the files that failed pinned clang-format 18.1.3 on this base. `before.log.gz` has 221 `code should be clang-formatted` diagnostics, 42 paths, and a 231-file `format-check` command, then `exit=1`. Those 231 paths match the CMake `VEHICLE_QUALITY_SOURCES` glob on this tree.

Historical remaining 36, recovered from PR32 `d2b0f675:.omo/evidence/issue14-format-20261113/after.log.gz` (202 diagnostics, `exit=1`), equal `inventory.json` `historical_remaining36`. Current failures are that set plus six files. Those six also fail on this main, are absent from the historical 36, and are disclosed as PR32 overlap in `README.md` and `pr32-overlap.json`.

PR32 overlap is justified, not a silent logic import:

- `origin/main` did not change those six paths after PR32's merge-base `0f823a2`.
- Final bytes equal `git show d2b0f675:<path>` for all six.
- The same bytes equal clang-format 18.1.3 applied to the current main blobs. Including them does not revert later main edits and does not add non-format text from PR32.

No merge into main and no main push: `origin/main` is still `4c38647`. The feature branch exists as `origin/codex/issue-29-full-format`.

## Logic, macros, comments, tests

Independent spliced lexer over all 42 files: non-comment token streams match base. The only comment-text change is `tests/prototype_session_tests.cpp:434`, where the formatter completed `// namespace` to `// namespace prototype_session_test`, matching the namespace opened at line 14. No `__LINE__` and no `source_location` in the 42 files. The only `__FILE__` is `tests/tire_tests.cpp:175`, an unchanged path fallback; the nearby edit is pointer spacing only (`::*member`).

`src/wheel_contact.cpp:102` `WC_FIELD(n)` was reflowed to a backslash continuation and `{ #n, ... }`. A second formatter pass only inserts the space in `fields {{`. Pass 3 is stable. `clang -E` of the old and new macro forms differs by that one insignificant space between `{` and the stringified argument. Parameter, `#n`, and `&tire::Parameters::n` are unchanged. This is not a semantic edit. Raw lexing was not treated as whole-program proof; the macro was inspected directly.

No assertion, threshold, string literal, or numeric token change. `git diff --check` exit 0. No Actions or tolerance edits.

Formatter identity: `/private/tmp/issue14-format-20261113/tool/clang_format/data/bin/clang-format` version 18.1.3, SHA-256 `9a86b62fabad710562090621f7e75f6663b3455b3dc10b9625f78abdba85d9ac`, matching inventory. Replaying base bytes through that binary reproduces HEAD (41 files in one pass; `wheel_contact.cpp` in two). Every HEAD file is stable on another pass. Inventory before/after SHA-256 values match the git blobs.

## Commands and exit codes

Independent, this session:

| Command | Exit |
|---|---|
| `git status --short` in the review worktree | 0, clean |
| `git rev-parse HEAD` / `origin/main` | `e31c22d8…` / `4c38647c…` |
| `git diff --check 4c38647..e31c22d` | 0 |
| clang-format 18.1.3 `--dry-run --Werror` on 231 quality sources at HEAD | 0, 0 violations |
| stdin format replay of 42 base blobs, then stability replay | 0; only `wheel_contact.cpp` needed pass 2 |
| spliced non-comment token compare, 42 files | match; one disclosed comment completion |
| `clang -E` old vs new `WC_FIELD` | 0; whitespace-only expansion difference |

Audited committed logs, not re-executed:

| Log | Recorded exit | Checked content |
|---|---|---|
| `configure.log.gz` | 0 | AppleClang 21, build dir `build-format-macos` |
| `before.log.gz` | 1 | 221 diagnostics, 42 files, 231-file command using the pinned 18.1.3 binary |
| `intermediate-after.log.gz` | 1 | 23 diagnostics in 9 files; process stop, not the final tree |
| `after.log.gz` | 0 | same target comment; binary path is not repeated on the success line |
| `build.log.gz` | 0 | 214/214, in-process build |
| `final-build.log.gz` | 0 | 161/161 Release core rebuild after format writes |
| `fast-tests.log.gz` | 0 | 372 starts, 372 Passed, 0 Failed, real 246.09 s; `package.install_layout` passed |
| `diff-check.log` | 0 | `git diff --check exit=0` |

Writer `CMakeCache.txt` has `CLANG_FORMAT_EXE` pointed at the same 18.1.3 binary, `CMAKE_BUILD_TYPE=Release`, `VEHICLE_DESKTOP=OFF`, compiler `/usr/bin/clang++`. Writer sources for the sampled formatted files match HEAD, and corresponding `.o` files are newer than those sources. `desktop.cpp` and `model_studio.cpp` have no objects, which matches `VEHICLE_DESKTOP=OFF`. The writer `CTestTestfile.cmake` registers 372 `fast` and 7 `long` tests. The fast log's label summary is 372 fast tests only.

## Limitations

- Seven long tests, Qt configure/build/run, Linux rerun, performance gate, and full distribution packaging were **NOT_RUN**. `package.install_layout` is a fast test, not packaging acceptance.
- LLVM 23.1.3 from `docs/ENVIRONMENT.md` was not on this machine (`tools/llvm/bin/clang-format` absent). This increment proves the pinned 18.1.3 CMake gate, which is the baseline named in `.clang-format` and `CMakeLists.txt`. It does not prove a 23.1.3 dry-run. The project already says other major versions may differ.
- `after.log.gz` does not echo the formatter path on success. The binary is identified by `before.log.gz`, the cache, and this session's dry-run.
- Evidence token SHA-256 strings were not re-derived with the author's hash recipe. Token identity was rechecked with an independent spliced lexer instead.
- Fast CTest was not rerun. The committed log is consistent with the build directory's 372 fast registrations and with objects built from HEAD sources.
- #29 stays incomplete until an approved merge. Main still fails the format gate until then.
- Scientific acceptance remains excluded. No accuracy claim is made.

## Conclusion

The increment is formatting-only, scoped to the current 42-file 18.1.3 failure set, with the six PR32 overlaps disclosed and byte-justified. Approve this increment. Do not treat that as merge authorization, a 23.1.3 gate, Qt/long/package acceptance, or scientific acceptance.
