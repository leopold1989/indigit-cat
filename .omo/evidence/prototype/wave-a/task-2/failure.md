# task-2 failure: REQ-038 rejection cases

- Reviewed SHA-256: `45d5365711aaae14e6edf4e4d6a3e967dbc8575ae320fac42c1cca005cb896f9`
- Scientific acceptance: EXCLUDED

## Required negative behavior

1. A missing price cannot win a cost ranking or be treated as zero cost.
2. A missing motor negative-torque map cannot produce regeneration or recovered energy.
3. An unknown unit cannot be silently accepted as a dimensionless value.
4. Missing required inputs produce `unknown`, not physical `fail` or implied `pass`.
5. No requirement row may change a frozen PRD/ACC threshold or promote a scientific state.

These are document-contract expectations. No runtime implementation is claimed
by this failure note. The independent reviewer must verify the wording against
the current document bytes before source-plan task 2 can close.
