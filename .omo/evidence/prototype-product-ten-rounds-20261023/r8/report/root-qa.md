# R8 committed report interface acceptance

Candidate: `2812e194c20cc85b342b8b2474f5cd6f07e32aa0`; tree `aa9115330de4f4ed3e5eadbce910ade232fe555a`. Actual parent from Git is `eb51e51d7a864629bd08c1cc4a44f1fec3174521`; the implementer handoff's parent `5c63658` is a documentation typo, not the tested commit. All paths below are relative to this report evidence directory. Root owns this manual QA, not the implementer/reviewer.

Verdict: PASS for the scoped offline report interface and CLI on the recorded Chromium environment. This is not scientific, independent-family or commercial acceptance. Separate engineering code review is pending at creation of this record.

## Environment and authority

The user explicitly authorized an alternative browser for interface acceptance. Already-installed Chromium headless shell1237 reported `HeadlessChrome/152.0.7977.8`; exact binary hash/version and Node24.14.1 are in each receipt. Root used the official guarded `loadOmowright` library and owned `connectPipe` browser with fresh temporary profiles, no exposed debugging port and no user profile. No dependency was installed or added to the project. The absent js-eval tool required calling the same guarded library from Node. Historical Vessel Premium/scheme/close-approval failures remain historical; its blank tab was not touched.

## Commands and observable results

`node root-report-cli-qa.mjs` (from the repository root, using the evidence-relative path) exited0. It invoked the actual Python report CLI13 times, plus5 read-only snapshot oracle imports. Five new `root-windows-copies/{legacy,ev,missing,comparison,malicious}/review 中文.html` files were created. Their unchanged original files, report receipt hashes and before/after maps are in `root-report-cli-qa.json`. Repeated output was rejected without mutation; corrupted CSV and unknown schema were rejected without creating HTML; help exited0. No solver or replay was called by report generation. The malicious study's4 native cases had been genuinely executed during preparation; its hostile text was frozen before that run, not retrofitted scientific evidence.

For each of those five HTML files, root ran `node owned-browser-qa.mjs SOURCE NEW_DIRECTORY report` then `node audit-owned-qa.mjs NEW_DIRECTORY`, all exit0. Exact argument paths, sources, PNG hashes, states, interactions and cleanup are in `owned-report-NAME-v1/receipt.json` and `audit.json`. Each contains63 captured views and159 passing computed checks. This is five repeated scenario matrices, not795 independent unit tests.

| Scenario | Expected and observed | Result and artifact |
|---|---|---|
| Legacy6-case study |60 original metric rows, exact values/units/states and8 provenance facts per row;17 contained source links | PASS; `owned-report-legacy-v1` |
| EV6-case study |60 rows/17links; schema/model distinction and unavailable fields preserved | PASS; `owned-report-ev-v1` |
| Missing baseline study |60 rows/15links; unavailable metrics remain unavailable, sensitivity undetermined | PASS; `owned-report-missing-v1` |
| Mixed comparison6-case study |60 rows/17links; per-group states/frontier ties and absent sensitivity declarations retained | PASS; `owned-report-comparison-v1` |
| Hostile title/reference4-case study |40 rows/13links; script/img/javascript text inert, Chinese/quotes readable | PASS; `owned-report-malicious-v1` |
| Publication negatives | Existing file unchanged; bad CSV/schema no output | PASS; `root-report-cli-qa.json` |
| Metric disclosure actions | Real mouse input opens first original-metric lineage, all8 fields visible, no document overflow | PASS; `owned-report-details-v1/receipt.json`,12PNGs |
| Adjacent software regression | Final153/153 tests,36/36 targeted, Ruff0 and60-file audit0 | PASS; `implementer-final-v4-verification.json`, source bindings in the recorded CLI driver |

The280 rendered original-metric rows match the read-only composed snapshot byte-for-byte as displayed strings. This is binding verification, not a second physical solver or scientific truth oracle. The79 source links resolve inside their respective study roots. Each browser run actually clicked a manifest link and checked the resulting local URL/content, and clicked the comparison section navigation. All original report bytes stayed unchanged.

## Visual and interaction inspection

Root personally opened representative final report PNGs with `view_image`: legacy light/dark phone and desktop headers; wide dark header; all7 desktop section starts; phone definition, records, targets, comparison, sensitivity and sources; footer; enlarged text; first keyboard focus; touch-open budget; horizontally keyboard-scrolled table; opened source manifest. Additional actual views included EV phone dark header, missing-baseline sensitivity, mixed-comparison frontier and absent-declaration sensitivity, and hostile title/reference in phone/desktop themes. Root also opened all12 actual metric-lineage disclosure images across legacy/EV/missing and both devices, and all18 v4 primitive images. The remaining automatically captured views are retained but are not claimed individually hand-inspected. Captures are viewport/section samples, not exhaustive full-page pixel tiling.

| Check | Observation | Verdict |
|---|---|---|
| Phone layout |390x844 CSS viewport, DPR3, touch5; body17px/secondary15px; document width390px | PASS (Chromium emulation) |
| Desktop layout |1440x900 and1920x1080; bounded reading width, visible source and state separation | PASS |
| System themes/contrast | Light/dark semantic tokens;7 text/background pairs >=4.5:1; unknown/failure states have labels | PASS |
| Navigation and source targets |44x44px minimum checked in actual layouts; short status link regression fixed | PASS |
| Keyboard | Visible3px focus, skip link, Tab traversal, Enter disclosure open/close, ArrowRight changes table scroll position | PASS |
| Touch | Actual touch events open native disclosure | PASS (emulation) |
| Wide tables/long hashes | Horizontal region scroll with cue/focus; long strings wrap; no document-level horizontal overflow | PASS |
| Enlarged text | Root font32px probe reflows without page overflow | PASS for text-size probe, NOT browser zoom |
| Reduced motion | Static interface remains usable with reduced-motion preference | PASS; no animation |
| Local/offline/security |0script nodes, undefined injection marker,0runtime exceptions; only file requests | PASS in recorded scenarios |
| Cleanup | Every owned browser closed and exact owned temporary profile removed | PASS |

Long reports intentionally retain complete evidence; chapter navigation and native disclosures make them inspectable. Long precision values may wrap in narrow table cells. That is a readability limitation, not a changed/rounded value or missing record. No global design retrofit or additional product polish was performed after the final targeted fix.

## Findings resolved and limits

The earlier CP936-generated primitive harness produced mojibake; strict UTF-8 regeneration fixed only the harness. The actual source anchor was21px high and the short navigation target34px phone/32px desktop. The sole implementer fixed source anchors/mobile typography and then navigation44x44. Original RED/diagnostic receipts remain separate; final v4 proof is in `primitive-visual-proof.md`. No overflow-hiding workaround or weakened threshold was introduced.

Physical iPhone/Safari, screen-reader use, print/PDF, Lighthouse, real browser200% zoom and exhaustive pixel inspection are NOT RUN. No claim is made for them. Node/browser/private lint tooling here is QA tooling, not a new required project dependency. No new native build/CTest was needed for these Python/report changes; old compiled solver identity remains64b096e, not current HEAD. R9 bundle portability/root-ancestor admission and R10 installed workflow are still pending.

Science remains `unvalidated`, independent-family review `not_independently_reviewed`, commercial `not_assessed`; report integrity is not numerical replay. User EVD-030 draft/raw Mean Results, other worktrees and previously denied cleanup paths were preserved.

## Terminal engineering review and delivery

The fresh R8-only supplementary review has now returned SPEC PASS / QUALITY Approved, no blockers. Its only LOW finding R8-L1 is the historical handoff parent typo already corrected in this record's opening paragraph. No product revision is needed. `code-review.md` is the exact-candidate review; this is still same-family development review, not an independent scientific gate.

Product2812e194c20cc85b342b8b2474f5cd6f07e32aa0 was pushed to `codex/prototype-product-10rounds-20261023`; `git ls-remote` returned the same SHA. The canonical R8 happy/failure/regression/delivery/cleanup records accompany this report. Evidence publication is separate from the product commit. R9/R10 are not counted as complete.
