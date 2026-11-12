# task-6 failure: EVD-038 rejection cases

- Reviewed SHA-256: `94d1c1714a5b3acbe8b08ec7ea426b044d01b384e03d662070affe3ee9d1b111`
- Scientific acceptance: EXCLUDED

## Required failure behavior

1. CTest success without an independent measured holdout cannot upgrade a scientific state.
2. Two models agreeing, replay success or screenshots cannot replace the frozen validation gates.
3. Missing probability distributions or correlated independent samples cannot be converted into confidence intervals.
4. A cooler temperature error cannot be used to infer the unresolved 0.1% temperature gate.
5. An external or stale review hash cannot approve the current EVD-038 bytes.
6. Product build, Qt, CFD and real holdout remain NOT RUN until actual artifacts exist.

## Manual judgments

| Case | Expected judgment | Current outcome |
|---|---|---|
| CTest passes but independent holdout is absent | scientific state remains blocked | blocked; no holdout |
| Two models agree or replay succeeds | does not replace the frozen gate | not accepted as science |
| Cooling error is small | does not settle the unresolved temperature threshold | `pass=null` |
| Stale external review hash | reject for current bytes | must be replaced by current sidecar |
| Runtime/rollback raw is absent | keep `NOT_RUN` | absent |

The current document remains a method candidate. A new independent sidecar must
bind the final current hash and the completed `DoneClaim.json` before
source-plan task 6 can close.
