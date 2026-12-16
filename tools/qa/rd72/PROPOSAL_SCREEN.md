# RD72 initial-road-load screen

Estimate one absolute mass or drag edit against the frozen pilot. The command calls `rd72_proposal.propose` once and reads only that result: the original identity, the checked parameter, the prechecked definition, the four affected cases, and the fixed `vehicle` comparison. It does not reopen the pilot, accept a proposal document, copy the planner, or start a solver.

Positive saving is the initial resistance-power reduction versus the original baseline. `change_in_saving_W` is after minus before and may be negative. `margin_after_W` is the edited candidate's after-saving minus the unchanged candidate's saving. `preferred_before` and `preferred_after` are `lighter`, `lower_drag`, or `tie` by exact Fraction comparison. A six-decimal display tie is not a tie.

Deltas use the shortest decimal of each accepted number, especially speed and the absolute target. `parameter.absolute_reduction` is copied with the full proposal parameter and is not the delta: binary64 `0.65 - 0.61` is not `0.04`.

Mass saving is `delta_mass_kg * 9.80665 * Crr * v`. Drag saving is `rho * delta_cda_m2 * v^3 / 2`. This is the initial instant only: legacy model, flat road, calm wind, positive speed, zero throttle and brake, one changed variable. It is not a combined edit, a trip-energy total, a measurement, a vehicle efficiency, or an economic result. `scientific_validation` stays `unvalidated`.

## Command

```text
python -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --mass-kg 1540
python -B -m tools.qa.rd72_proposal_screen --input tools/qa/rd72/pilot.json --drag-area-m2 0.61
```

Pass one local `--input` and one of `--mass-kg` or `--drag-area-m2`, each once. Repeated flags, abbreviations, a missing flag, both targets, a remote or URI path, a no-op equal to the current override, a value outside the declared range, a value not strictly below baseline, and a target that cannot round-trip as a JSON number are the same rejections as the proposal command.

Exit 0 writes one deterministic ASCII JSON object to stdout and leaves stderr empty. Exit 2 writes nothing to stdout and one bounded ASCII JSON object to stderr. The error does not echo the input, the path, or the rejected token. Output is key-sorted, finite, indented JSON plus one trailing newline, at most 16384 bytes.

## Fields

| Field | Value |
| --- | --- |
| `schema` | `rd72-proposal-screen-1` |
| `original_study_identity` | frozen pilot identity |
| `source_sha256` | SHA-256 of that one pilot read |
| `proposal_study_identity` | identity after the one checked edit |
| `parameter` | full proposal parameter, including its recorded reduction fields |
| `precision` | `decimal-as-recorded` |
| `scope` | `analytical_initial_road_load_only` |
| `source` | `assumed` |
| `scientific_validation` | `unvalidated` |
| `results` | `unknown` |
| `invocations_started` | 0 |
| `further_runs_authorized` | false |
| `pilot_write_approved` | false |
| `scenarios` | four rows sorted by `scenario_id` |

Each scenario row carries `scenario_id`, `before_case_id`, `after_case_id`, `candidate_id`, `other_candidate_id`, `speed_m_s`, `crr`, `rho_kg_m3`, `before_saving_W`, `after_saving_W`, `change_in_saving_W`, `other_saving_W`, `margin_after_W`, `preferred_before`, `preferred_after`, and `preference_changed`. Case ids are the proposal's before and after ids for that scenario. Speed, rolling resistance, and density are the recorded scenario and baseline values. The initial-speed domain is the open-closed pilot range `(0, 30]` m/s; rolling resistance is `[0, 0.02]`; air density is `[1, 1.3]` kg/m^3.

Recompute a row from those recorded decimals and the formulae above. Do not treat the JSON numbers as a measurement.
