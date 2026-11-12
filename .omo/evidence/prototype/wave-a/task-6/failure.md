# task-6 failure: EVD-038 rejection cases

- Reviewed SHA-256: `d915f8f88345ae16dc9b1ad8eaa8b2ac1d1b5578c9a16153a6b0ba1ef9ed656a`
- Scientific acceptance: EXCLUDED

## Required failure behavior

1. CTest success without an independent measured holdout cannot upgrade a scientific state.
2. Two models agreeing, replay success or screenshots cannot replace the frozen validation gates.
3. Missing probability distributions or correlated independent samples cannot be converted into confidence intervals.
4. A cooler temperature error cannot be used to infer the unresolved 0.1% temperature gate.
5. An external or stale review hash cannot approve the current EVD-038 bytes.
6. Product build, Qt, CFD and real holdout remain NOT RUN until actual artifacts exist.

The current document remains a method candidate. Independent review must bind
the current hash before source-plan task 6 can close.
