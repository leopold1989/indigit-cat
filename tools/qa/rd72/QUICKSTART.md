# RD72 offline pilot input

Frozen copy of the unique `#111` study JSON. Use this path instead of pasting from the issue.

Expected **file** SHA-256 (UTF-8, no BOM, LF, one trailing LF):

`8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`

Expected **study_identity** (normalized; independent of file-byte SHA-256):

`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`

Parameters are `assumed` / `unvalidated`, SI units only. Do not treat results as vehicle calibration.

## Offline validate / plan / preview

From the repository root (stdlib only; no product install changes):

```bash
python -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
python -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
python -B -m tools.design_study preview --input tools/qa/rd72/pilot.json
```

Expect exit 0 on each: 3 candidates × 4 scenarios = 12 cases, 48 estimated rows, 8 single-variable comparison pairs, `invocations_started` = 0.

## Existing study (read-only)

If you already have a verified study directory from `#117`, inspect without launching solvers:

```bash
python -B -m tools.design_study inspect --study /path/to/verified-study
python -B -m tools.design_study road-load --study /path/to/verified-study
```

## Budget exhausted — do not run or replay

The original batch already consumed its 12 run + 12 replay slots (`#117`). **Do not** copy or re-issue `run` / `replay` commands against this pilot. Native execution and numerical replay are out of scope for this offline bundle. Do not change product install, CMake install lists, or solver packaging to use this example.
