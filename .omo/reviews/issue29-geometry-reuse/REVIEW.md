# Issue #29 geometry/derivative reuse — independent engineering review

- Verdict: **APPROVE**
- codeQualityStatus: **WATCH**
- recommendation: **APPROVE**
- blockers: none
- Science: **EXCLUDED**
- This review does not merge, push, close #29, or close Task 34.

WATCH is only the non-blocking lifetime note in LOW. No CRITICAL, HIGH, or MEDIUM finding. Numerical order, the original 7200 s registration, and the evidenced equivalence checks hold.

## Identity

Reviewed worktree: `/Users/wuray/.codex/worktrees/issue29-reuse-grok-review/project`

| Item | Observed |
|---|---|
| HEAD | `1715849a4481109341a12ea82a810fbf5cf88c72` |
| Branch | detached HEAD |
| Worktree | clean (`git status --short` empty) |
| Base | `c192e6ec07e956f601236f6691958c90b2a3360a` (ancestor) |
| Product candidate | `30af133d36598204a535e615047005daf7a9c7d2` (ancestor) |
| `src/component_suspension.cpp` blob at HEAD and candidate | `ffa736f07aa18353426103aee78478366599d738` (identical) |
| Visible session | `CODEX_SESSION_ID=01a1c837-4170-7cf0-9da5-ef496a2b8281` |
| Visible thread | `CODEX_THREAD_ID=01a1e2c6-6eaa-7441-94f3-5a7f10f45f73` |

Model name and effort are not in the process environment. This report does not invent them. The directing task called this a fresh Grok review; the host session metadata is the receipt for the actual model and effort.

Range is two commits: `30af133` production/probe helpers, then `1715849` evidence. No non-`.omo` path changes between candidate and HEAD.

## Skill-perspective check

Ran. Loaded `git-master` (status/history only; no commit, rebase, or push), `programming`, and `remove-ai-slops`.

`programming` has no C++ language reference. Applied its review criteria anyway: no new or deleted suite tests, no brittle prompt/source-grep tests, no implementation-mirroring tests, no untyped escape hatch, and no new boundary parsing in production. `remove-ai-slops` overfit pass: no deletion-only tests, no tests that only certify a removal, no tautological or constant-mirroring tests, and no extra production parsing/normalization. The one new comment at `src/component_suspension.cpp:2400` states the reuse contract; it is not slop. The diff does not violate either skill perspective.

## Production diff

`git diff --name-only c192e6e 30af133 -- src tests include adapters CMakeLists.txt .github` returns only `src/component_suspension.cpp`. `CMakeLists.txt` diff against base is empty. Numstat for that file is **14 insertions / 12 deletions**. That is the 26-line diff region, not a 26-line net addition.

The product commit also adds evidence/probe files under `.omo/evidence/issue29-geometry-reuse-20261115/` (`prefix.cpp`, `alloc_counter.hpp`, `build-probes.sh`, `compare_pairs.py`, `monitor_run.py`, `run-pairs.sh`, `base.json`). Those are not production sources. `operator new` replacement exists only in the allocation probe (`-DCOUNT_ALLOCATIONS`), not in `libvehicle_core.a`.

Arithmetic inside `geometry()` is unchanged. The rate loop still does translating columns `p=2..9`, then a direction-free lift, then velocity columns `p=0..13`. Non-translating columns still come from one `mechanics<WideDual>` call, not from the reused `Geometry<Dual>`.

## Code checks requested

Confirmed by reading base `c192e6e` and candidate `30af133`, not by test passage.

1. **Zero-init of objects the output-reference geometry depends on.** `void geometry(..., Geometry<T>& k)` at line 752 does not itself zero `k`. Both current callers pass a value-initialized object: the retained wrapper does `std::make_unique<Geometry<T>>()` at line 821, and `mechanics()` does `std::make_unique<Mechanics<T>>()` before `geometry(d, x, in, z.k)` at line 841. `make_unique` value-initializes. The void overload is in the file-local namespace, so there is no external dirty caller. Equivalent to the old `make_unique` plus move into `z.k`.

2. **Partial `bodyB` / `Q` writes.** `bodyB` is still only assigned at `[2][2]`, `[4]`, and `[5]` (lines 797–799); the later loop copies those values into `carrierB` (lines 805–816). `Q` is written only for `AeroMode::PrescribedBodyFixedWrench` (line 793). Unwritten slots stay at the caller’s zeros. The Euler/vee check at lines 800–809 compares every `bodyB[a][j].value`, so those zeros are load-bearing and are present for the current callers.

3. **`liftGeometry` overwrites derivative-bearing fields on every call.** Lines 1921–1950 write every `Jet2` field consumers read (`coordinates`, `R`, `increment`, `S`, `O`, `G`, `Q`, `Ri`, `W`, `U`, `A`, `axle`, `l`, `c`), including `value`, `mask`, all `g[i]`, and all `h[i]`. It also rewrites every `bodyB`/`carrierB` `.value` and `.g[b]`. `deltaArm`/`deltaOffset` are not lifted; they are never read after `geometry()` fills other fields, and on the Dual object they stay at the initial zeros. `First.mask` is not written. Old `liftGeometry` also left it at zero, and Dual consumers use `.value` and `.g` directly (`angular` at 1695, `forces` at 1809/1839), not `First` mask arithmetic. Reuse does not change that.

4. **Unwritten offsets stay zero.** Same as (2) and (3): unwritten `bodyB`/`Q` slots and unlifted `deltaArm`/`deltaOffset` remain value-initialized zeros. Each lift overwrites `Q` even when the source `Q` is zero.

5. **Dual conversion clears tangents.** In `jet()`, a null direction stores tangent `0` on `value` and every `g[i]`. `h[i] = val(...)` constructs `Dual(double)`, whose tangent is zero. The final `liftGeometry(k, *kd)` at line 2450 is the direction-free call and therefore clears tangents left by the translating loop at line 2409 before the velocity-column loop.

6. **Consumers are read-only.** `forces` takes `const Geometry<T>&` (line 1746). `storeColumn` takes `const auto& geometryD`. Nothing between lifts writes back into `kd`.

7. **Lifetime, exceptions, scratch.** `kd` is a local `unique_ptr` owned by this `evaluateAt` call (line 2401). `fail()` throws `FullError`; the existing `evaluateAt` catch destroys the local pointer. There is no cross-call or static geometry cache. Declared `evaluationScratchBytes()` at lines 2551–2552 is unchanged, as is the solver check at line 1384. `CMakeLists.txt:1132` still sets both long tests to `TIMEOUT 7200`; registration JSON has the same 7200 values. No test, Actions, or Qt reference deletion.

## Findings

### CRITICAL

None.

### HIGH

None.

### MEDIUM

None.

### LOW

- `src/component_suspension.cpp:2401`. `kd` is allocated before the translating / non-translating branch. In the non-translating branch, `Mechanics<WideDual> md` (line 2429) now overlaps that `Geometry<Dual>`. The old code allocated the final Dual geometry only after the `else` block destroyed `md`. This raises that branch’s simultaneous heap by one `Geometry<Dual>`. It does not change formulas, loop order, or the 7200 s registration. The unchanged scratch formula still includes two `Mechanics<Dual>` objects, which covers this extra object. Not a required fix for this candidate.

## Independent evidence checks

Fixed interpreter: `/Users/wuray/Downloads/digit-cat/project/tools/python/cpython-3.12.6-macos-x86_64-none/bin/python3.12`. No long test or compile was rerun. Builds, raw trajectories, and uncompressed environment originals were read from `/Users/wuray/.codex/worktrees/recent-main-integration/project`.

| Claim | Independent result |
|---|---|
| 36 short runs, all exit 0 | 36 expected labels from `run-pairs.sh` all have `.exit` `0` and a log |
| 22 strict pairs = 18 cross-version + 4 baseline repeats | Recomputed from logs and the CSV paths in `.command` files. All 22 byte-equal on numerical lines, numeric summary fields except wall/cpu, and accepted-step CSVs. No missing traces |
| ABBA 6.47–27.45% | Recomputed from r1 `summary wall_s`: prototype drive 27.45%, suspension drive 22.02%, prototype mode 10.18%, suspension mode 6.47%. Small sample; harness includes output and stage-hash time |
| Allocation bytes are cumulative, not peak | `allocation-summary.json` scope string says scalar `operator new` cumulative requested bytes, not RSS. mode 80935385840 → 15680763120; drive 17325928448 → 11077314944 |
| 35 non-long = 21 + 14 | `targeted-fast.xml` tests=21 failures=0; `caller-regression.xml` tests=14 failures=0. Both monitor `exit-code.txt` are 0 |
| Derivative diagnostics | `baseline-derivatives/command.log` and `candidate-derivatives/command.log` are 705 bytes and SHA-256 `6b48911aa2e3749cea1b762e9dc08860c890ac038531bcfc02a8dfa50c9810ab`. Both exits 0. Text has two offsets, 18 axes, 153 mixed pairs |
| Original coupled sleep run stays failed | `long-coupled/exit-code.txt` and `result.json` exit 8, monitor elapsed 6931.503182498971 s. XML status fail, message Timeout, time 31657.3 s. `LastTest.log` contains program `PASS` and then `Test Failed.` Program PASS does not override the timeout |
| Suspension | XML time 6006.88 s, failures 0, exit file 0. `LastTest.log` has `oracle_pass=true` and `Test Passed.` Monitor elapsed 6007.213423679001 s is a different clock, not a contradiction |
| Awake coupled | XML time 5985.43 s, failures 0, exit file 0. `LastTest.log` has program `PASS` and `Test Passed.` Monitor elapsed 5985.831470459001 s |
| Later two rounds, no observed clock break, limit 100 | From gzip environment records: suspension 594 samples, awake 592; both speed limit min=max=100, below-100 count 0, clock discontinuities over 5 s = 0, query exits 0. Max UTC gaps 10.4491 s and 10.206381 s |
| Sleep run retained as interrupted | 681 samples; speed limit histogram `{100: 567, 20: 114}`; 29 UTC/monotonic gaps over 5 s; max UTC gap 1806.515505 s |
| powermetrics | Archived exit 1, log `sudo: a password is required`. Temperature and true frequency are unavailable |
| 12 CSV equality is candidate/candidate only | Hashed the sleep-interrupted and later `Testing/Task13/ctest` copies. All 12 SHA-256 pairs match `long-summary.json`. This is not baseline/candidate full-duration equivalence |
| Drive difference stays non-monotonic | Both coupled `LastTest.log` files: coarse `2.931603363906491e-13`, fine `2.4013440027349926e-12`, threshold `.01`. Engineering assertion only, not scientific convergence |
| Frozen binaries | On-disk `build-reuse-candidate/libvehicle_core.a` SHA-256 `e15fa9f3a2310ee357352562760d055502235958ec114b9a850cd4817f971a08`, 3805552 bytes, matches `build-identity.json` and `long-preflight-identity.json`. Suspension test binary matches the preflight hash `a801408d...`, not the earlier short-comparison hash; that is the recorded diagnostic `VEHICLE_SOURCE_HEAD` relink, not a core-library change. Source SHA-256 `16227506cc0736ef9004392858adb85d84447f82849d44e7567dba9e4ee9a874` |
| Gzip environments | All 12 manifest gzip entries decompress to the recorded uncompressed SHA-256 and byte count |
| Task 34 / #29 | Plan checkbox remains `[~]`. `status.json` source-plan SHA matches the plan file. Ledger event says `merge: false`, `science: EXCLUDED`, review pending. 600 s / 1 ms × 3, full current-candidate suite, Qt, and packaging stay unfinished. 0.1% temperature gate is not approved. 1% and other frozen tolerances are unchanged |
| Whitespace check | `git diff --check c192e6e HEAD` exit **2**, 87 notes, all in archived logs. No `src/`, `tests/`, `CMakeLists.txt`, or `.github/` path. Product `final-build.exit` is 0; `final-build.log` ends at `clang-format --dry-run (read-only)`. That is not the same check as the archive whitespace failure |

## Commands and exits

| Command | Exit |
|---|---|
| `git status --short --untracked-files=all` in the review worktree | 0, empty |
| `git rev-parse HEAD` | 0, `1715849a4481109341a12ea82a810fbf5cf88c72` |
| `git diff --name-status c192e6e 30af133` | 0; only the cpp file plus seven evidence/probe files |
| `git diff --name-only 30af133 HEAD -- ':!.omo'` | 0, empty |
| `git diff --check c192e6e HEAD` | **2** |
| Fixed Python recomputation of pairs, XML, hashes, gzip, and environment samples | 0 |
| Long tests / configure / build | not run; forbidden for this review |

## Limits

- Short equality is the 0.2 s probe linked to the frozen core libraries. It is not a full-domain proof.
- Stage hashes do not enumerate every public geometry field.
- CTest XML truncates awake and suspension `system-out` at 1024 bytes. Full markers used here are in `LastTest.log`.
- Ten-second environment samples cannot exclude changes between samples.
- The exact cmake argv for the final format step is not stored beside `final-build.log`. The log’s last step is the read-only clang-format invocation, and the build exit is 0.
- No temperature, frequency, scientific acceptance, or whole-#29 closure claim follows from this review.

## Git state at review end

```
HEAD 1715849a4481109341a12ea82a810fbf5cf88c72
DETACHED
git status --short
(empty)
```
