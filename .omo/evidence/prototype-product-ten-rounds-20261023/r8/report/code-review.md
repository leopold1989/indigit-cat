# R8 supplementary engineering review

Date: 2026-10-24. Same-family development review only; 未经独立复核. This is a fresh R8 assessment, not an extension of the R8A approval.

SPEC: PASS. QUALITY: Approved. codeQualityStatus: WATCH (handoff identity typo only). recommendation: APPROVE. blockers: none.

## Exact scope and independently collected Git evidence

Worktree: `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`.
Base/actual parent: `eb51e51d7a864629bd08c1cc4a44f1fec3174521`.
Candidate: `2812e194c20cc85b342b8b2474f5cd6f07e32aa0`.
Tree: `aa9115330de4f4ed3e5eadbce910ade232fe555a`.

Reviewer independently ran `git rev-parse HEAD HEAD^{tree} HEAD^`, `git diff --name-status BASE HEAD`, and obtained the actual diff. `git diff --binary BASE HEAD | sha256sum` yielded `54c07e8e4ae8f58f10ee27575b784e1777c5a0baef2c82d38bbfc3e88292d838`. The delta is 13 files, 1018 additions/7 deletions: four new test_report modules; new DESIGN.md; README.md and cli.py changes; six new report implementation modules. All newly added files were read in full, both modified-file diffs inspected, and all 13 working-file byte streams independently compared equal to `git show 2812e19:PATH`. This report embeds the Git evidence rather than creating a second unauthorized artifact.

Actual `git status --short` before report creation:

```text
 M .omo/notepads/prototype-product-ten-rounds-20261023.md
 M .omo/plans/prototype-product-ten-rounds-20261023.md
?? docs/evidence/EVD-030.md
```

Those files are outside the reviewed delta and were not edited. Read the project instructions/environment, REQ-039.8, current task-8 brief (latest browser authorization governs), DESIGN.md and implementer handoff. Root owns loop state; no task-worktree loop was created/reset. Only this task-local review artifact is written.

## Findings by severity

- CRITICAL: none.
- HIGH: none.
- MEDIUM: none.
- LOW R8-L1 — `.superpowers/sdd/prototype-product-ten-rounds-20261023/task-8-report.md:13`: handoff calls `5c63658...` the direct parent and also lists an older review base. Actual parent is `eb51e51...`, independently verified above. This violates the handoff's exact-identity evidence requirement, not the REQ-039.8 product behavior. `root-qa.md:3` already explicitly corrects it. Preserve historical receipts, but use the actual parent/base in final delivery; this typo is not a product blocker.

## Specification and implementation assessment

- Same-index composition: `report.py:49` obtains one immutable snapshot; renderer consumes that object only. The existing snapshot composer builds evaluation/comparison/all declared sensitivities from its same current CaseRecord collection and rejects invalid sources and changed bindings. Pre/post-publication inspection rejects change rather than replacing individual report sections. No cached section bypass, solver call, replay call or state upgrade was introduced.
- Content: definition/canonical identity, five-kind source metadata, frozen options/budgets, case status/reasons, original metrics, exact float strings/units, column/zero-based row/endpoint/reduction/frame/hash lineage, four-state targets, per-scenario finite fronts and sensitivity baseline/point/matched-family evidence are rendered. Missing, partial, unknown, inapplicable and absent declarations remain explicit. Execution/integrity/reproduction/science/independence/commercial states stay separate; finite fronts and ranking stability do not imply scientific or numerical robustness.
- HTML boundary: `report_primitives.py:16` escapes external text; artifact links reject absolute/traversal/backslash/drive forms, prepend `./`, and URL-encode path bytes. Source/build/solver/reference strings are inert. Fixed CSS and restrictive CSP introduce no script, remote asset or runtime dependency. The typed Html wrapper is internal trusted composition, not an untrusted HTML-input API.
- Publication: `report.py:29` restricts a new direct-child .html; `local_path` checks the destination. Admission checks precede exclusive `xb`; HTML is capped at 16 MiB and included in the frozen disk allowance. Context-managed write/flush/fsync is followed by same-source and disk checks. Expected I/O/input/interruption failure cleans only the newly created destination; an already-created competing destination is preserved because `created` remains false. Cleanup errors do not become success. README accurately limits this to trusted local storage, not adversarial filesystem transactions or hard quotas.
- CLI: exact help and required arguments; JSON receipt binds path/bytes/hash, study identity and index identity. Generation success is not case feasibility/science success. Existing path/I/O errors and invalid input/budget errors retain separate nonzero handling.

## Quality and test relevance

Consulted `programming` (including Python reference) and `remove-ai-slops` perspectives before judging quality. Project stdlib argparse/json/unittest and environment constraints take precedence over generic third-party/tool defaults. Review-only use: no cleanup, delegation or new prerequisite installation.

No material violation of either perspective found. Frozen typed receipt/HTML structures, narrow boundary errors and context-managed resources fit the existing architecture. Rendering modules have concrete separate responsibilities and shared primitives; they do not duplicate physics, metric reduction, input normalization or target/front algorithms. Dense declarative table expressions are a readability cost, but no demonstrated maintenance failure or needless abstraction warrants a MEDIUM finding.

Tests distinguish actual byte preservation, failed admission, source mutation, hash/schema rejection, inert hostile text, encoded links, missing/inapplicable/partial states and all declared sensitivities. Fault injection is limited to relevant I/O/race seams. No deletion-only tests, prompt prose pins or tautological expected-result tests were found. The source-anchor class assertion covers a real CSS attachment seam previously missed by navigation-only styling; it is complemented by real measured hit targets, not presented as visual proof by itself. Renderer-to-snapshot comparisons appropriately test data binding, not independent physical accuracy.

## Evidence actually inspected

Paths below are relative to this report directory.

- `implementer-final-v4-verification.json`: raw targeted stderr shows 36 tests/OK, full stderr 153 tests/OK; exit0 Ruff and 60-file no-excuse audit. Older pre-navigation final receipts were not substituted. Independently parsed the final CLI receipt's 13 source SHA256 entries and recomputed all 13 matches against current candidate bytes. No redundant suite was rerun.
- `root-report-cli-qa.json` and driver: 13 real report CLI invocations: five generation exit0, five overwrite exit1, CSV tamper and unknown schema exit2, help exit0; five read-only snapshot oracle imports. Independently recomputed all five generated HTML SHA256 values against receipts. Preservation checks compare source maps and repeated-output trees, rather than treating successful exit alone as proof.
- Five `owned-report-{legacy,ev,missing,comparison,malicious}-v1/{audit,receipt}.json`: each audit has 159 checks, passed=true and no failures. Raw receipts show 60/60/60/60/40 original metric rows, no binding mismatches or extras, 17/17/15/17/13 contained artifact links, no runtime errors, sourceUnchanged=true, browserClosed=true and profileRemoved=true. Inspected the DOM binding oracle and contained-link checks in `owned-browser-qa.mjs`. These establish 280 display bindings and 79 local links, not an independent physical oracle.
- `owned-primitives-v4/audit.json`: 110 checks and no failures. `owned-report-details-v1/receipt.json` and `root-qa.md` distinguish real disclosure input and retained captures from string-only HTML parsing. Root's documented manual view pass is representative report views plus all 12 disclosure and 18 final primitive images, not all 327 captured report/disclosure views.
- `root-qa.md` explicitly separates Chromium phone emulation/DPR/touch, desktop/theme/keyboard/scroll/navigation/source-link checks and 32px font-size reflow from physical-device, browser-zoom or exhaustive screenshot claims. Reviewer audited source and receipts, did not personally rerun browser actions or claim a fresh manual pixel pass.

## Deliberate exclusions and residual limits

No C++/physics changes, new build/CTest or native replay conclusion. No full maximum-scale memory/performance experiment, power-loss crash recovery guarantee, hostile concurrent replacement defense, OS-enforced disk quota or signed supply-chain authenticity claim. Static HTML is generation-time evidence and cannot monitor later CSV changes. Source checks are bounded rereads, not filesystem locking.

R9 root/ancestor admission, allowlisted portable bundles/verification and R10 installation are explicitly excluded, not silently approved. Physical Safari/iPhone, screen readers, print/PDF, Lighthouse, actual browser 200% zoom and exhaustive pixel inspection remain NOT RUN. Basedpyright/LSP and dedicated security scanner were not run; source security review and recorded lint/audit are not substitutes for those tools.

Science remains UNVALIDATED/unvalidated; commercial not_assessed; independent cross-family gates 未经独立复核. This supplementary engineering approval neither closes those gates nor changes frozen thresholds. No product/history/plan/status changes were made. Stop condition reached.
