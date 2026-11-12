# EVD-PD-validation-draft: validation readiness draft (not an accepted evidence card)

## Decision

`scientificAcceptance=blocked`.

This file is a task-32 status-change draft for REQ-038.26. It is not an
accepted evidence card and does not authorize a status change. The engineering
gate can reject an invalid holdout and retain an over-threshold failure, but it
does not certify a scientific result.

## Missing real holdout inputs

- Same-identity component, subsystem, and prototype measured holdout runs are
  missing. No authorized raw measurement file, dataset ID, source-family ID, or
  original test ID is available for this draft.
- The responsible measurement source is absent. There is no accountable
  laboratory or data owner to supply the required measurement.
- Instrument identity and calibration traceability are missing.
- Test-condition identity, synchronized timing, sampling, alignment, and the
  predefined primary scalar are missing.
- Measurement uncertainty reporting and the applicable physical error scale
  are missing.
- The predefined validation method version and its frozen identity are missing.
- Calibration/holdout source-family isolation is unproven. Calibration sets,
  synthetic sets, assumed fixtures, file renames, slices, and derived data are
  not accepted as measured vehicle data.

The frozen 0.05 vehicle-error-fraction threshold remains 0.05. It is not
rewritten here. No measured comparison was made, and no 5 percent gate passed.

## Recheck command

```sh
ctest --output-on-failure -R '^prototype_validation\.'
```

This checks the engineering gate tests only. A passing ctest result proves the
gate behavior, not vehicle validation or scientific acceptance.
