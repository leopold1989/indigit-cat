# RD72 speed crossover (`rd72_crossover`)

Read-only analytical report: for the two fixed assumed Crr values in the frozen #111 pilot scenarios, where does the lighter vs lower_drag preference flip as a function of speed?

## Command

```text
python -B -m tools.qa.rd72_crossover --input tools/qa/rd72/pilot.json
```

Stdout is one ASCII JSON object (`schema`: `rd72-crossover-1`). Exit `0` = command ok; exit `2` = failed input/identity/domain. Exit code is not scientific validation.

## Formula (v > 0)

At fixed Crr, mass and drag savings tie when:

\[
v^{\star 2} = \frac{2 g\,\mathrm{Crr}\,\Delta m}{\rho\,\Delta C_dA}
\]

Classification compares **exact** \(v^2\) to each boundary \(v^{\star 2}\). Display m/s and km/h may be approximate (`sqrt_status`); ties never use rounded display equality. \(v=0\) is not a valid crossover (common zero power).

`assumption_flip` is true only when the two Crr assumptions pick opposite winners (`lighter` vs `lower_drag`). A boundary **tie** sets `boundary_tie=true` and is **not** a strict flip.

Input bytes are hashed and parsed once via `load_side_snapshot` (same digest for identity and `input_sha256`). Success/error JSON uses `$input` — no host path or private filename.

## Regions

| Region | Meaning |
|---|---|
| below both boundaries | both Crr prefer `lighter` |
| at lower-Crr boundary | lower Crr ties; higher Crr still `lighter` (`boundary_tie`) |
| between boundaries | changing Crr assumption **strictly flips** the winner |
| at higher-Crr boundary | higher Crr ties; lower Crr prefers `lower_drag` (`boundary_tie`) |
| above both boundaries | both Crr prefer `lower_drag` |

Pilot sample speeds (60 / 100 km/h literals) are classified in `pilot_speed_samples`. Speeds outside those samples are analytical extensions of the constant-Crr, flat-road, zero-wind model — not CSV evidence, not measured confidence intervals, not driving recommendations.

## Labels

Always `assumed` / `analytical` / `scientific_validation=unvalidated`.
