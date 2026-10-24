# R9 portable study: root acceptance

Scope: the approved REQ-039 R9 transport and replay integration. The R8 HTML renderer is unchanged. This is not a new interface design or a scientific acceptance result.

The final 21-file product identity is `825dee9553b2acb362619d78ed7552ddab5fe1078a38ff7382939d9ceef25a94` (SHA256 of the sorted compact path/hash JSON). `source-binding.json` binds those bytes to the committed candidate. Root performed these checks; the implementer's earlier 176-test result is historical, not the final result.

| Scenario | Actual action | Observed | Verdict | Evidence |
|---|---|---|---|---|
| Full Python regression | Python 3.12.6 unittest discovery on final sources | 180 tests, 128.652 s, exit 0; source hashes unchanged | PASS | `final-verification-1/full-python.json`, `receipt.json` |
| ICE and EV authorized bundles | CLI bundle, move owned output, rename owned source unavailable, verify with empty PATH | Both verified without native execution; operator rights / unvalidated / numerical not_checked retained | PASS | `root-cli-attempt-2/receipt.json`, command receipts |
| Matching external numerical replay | Six cases per moved ICE/EV bundle with the recorded external solver | 12 reproduced; original sealed bytes unchanged, six slots consumed per study, zero remaining | PASS | same receipt, command receipts and native output |
| Static seal and durable state | Verify after replay; repackage with current rights; exhausted replay; repackage lock | Old seal rejected; consumed budget and empty interruption lock preserved; no refund | PASS | same receipt, `lockedTree` includes empty directories |
| Rejection and data preservation | Denied/missing/stale rights, traversal/absolute/duplicate paths, missing records, altered CSV/log/HTML, executable, existing output | Rejected; user sentinel retained and original R8 trees unchanged | PASS | same receipt, negative command receipts |
| Windows path identity | Actual owned junction root/ancestor/source/verification cases | Reparse paths rejected before resolve; all test junctions removed | PASS | same receipt, junction and cleanup records |
| Responsive report transport | Open both sealed reports in owned Chromium; 390x844 DPR3 touch5, 1440x900 and 1920x1080 DPR1; light/dark | 44 captures and 226 checks; no page overflow, script execution, HTTP requests or JS errors | PASS | `browser-attempt-3/receipt.json` and PNGs |
| Real interactions | Section navigation, touch disclosure, original JSON link | Correct section, expanded frozen budget, actual bundled source opens; 17 links per report resolve inside bundle and hash-match | PASS | same receipt, navigation/touch/source captures |
| Manual visual inspection | Root opened the 28 PNGs listed below | Legible warnings and content; no blocking overlap/clipping; state distinctions preserved | PASS | named PNGs below |

## Manually inspected screenshots

All paths are under `browser-attempt-3/`. Root physically opened these images; the other 16 captures have automated checks only:

- `legacy-phone-light-top.png`, `legacy-phone-dark-top.png`, `ev-phone-light-top.png`, `ev-phone-dark-top.png`
- `legacy-desktop-light-top.png`, `ev-desktop-dark-top.png`
- `legacy-desktop-light-section-1.png` through `legacy-desktop-light-section-6.png`
- `ev-desktop-light-section-2.png` through `ev-desktop-light-section-5.png`
- `legacy-touch-disclosure.png`, `ev-touch-disclosure.png`
- `legacy-source-opened.png`, `ev-source-opened.png`
- `legacy-phone-light-end.png`, `legacy-phone-dark-end.png`, `ev-phone-light-end.png`, `ev-phone-dark-end.png`
- `legacy-wide-light-top.png`, `legacy-wide-dark-end.png`, `ev-wide-dark-top.png`, `ev-wide-light-end.png`

Phone cards use a single column. Long tables scroll within their own container. Narrow numeric cells wrap as in R8. Historical source/build paths remain legible and inert. Execution completion, numerical reproduction, independent review and scientific status are visibly distinct. Built-in JSON viewing is a browser feature, not an application styling claim.

## Failures retained, not relabelled

`root-cli-attempt-1` retains a real native replay failure (`WinError 145` at scratch removal). Deterministic failing tests then established two pre-existing lifecycle defects: disappearing temporary files during budget scanning and a zero-byte but nonempty scratch directory. The final implementation ignores only `FileNotFoundError` during enumeration and persists UNKNOWN results with consumed slots when native scratch remains. It does not delete that scratch or refund calls. `fresh-copy-diagnostic.json` records a separate successful six-case diagnostic, not proof that the earlier failure did not occur.

`browser-attempt-1` is a failed harness attempt: navigation reset a pre-navigation viewport emulation. Applying emulation after navigation fixed the harness. `browser-attempt-2` passed its image-dimension checks, but its receipt labels used overwritten CSS width/height keys. `browser-attempt-3` records explicit PNG dimensions and is the final browser evidence. No product change was made for either harness issue.

## Boundaries and cleanup

Browser: installed HeadlessChrome/152.0.7977.8 through an owned pipe/profile. The user authorized an alternative browser for this acceptance. Actual mobile devices, Safari, screen readers, print and browser zoom were not tested. Browser profiles were removed and processes closed; no user browser session was modified.

Native replay used retained solver SHA256 `a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`, built from historical source `64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`. R9 does not claim a current native rebuild or new CTest result. R10 requires a fresh build.

Only task-owned copies were moved. Original studies, raw Mean Results, the historical EVD-030 draft, shared SDK and denied old cleanup targets were preserved. Owned diagnostic fixture trees are retained until evidence delivery. Git does not preserve empty directories; the JSON inventories explicitly preserve their observed existence. None of these checks establishes calibration, physical accuracy, independent cross-family review, or legal attestation.
