# task-3 failure: EVD-030 rejection cases

- Reviewed SHA-256: `85e1ee6c44f145a133a43a60c68e16e9dabf4af01e9b77bc81633b6cf43b4e74`
- Scientific acceptance: EXCLUDED

## Required no-go cases

1. T3CO 2.1.0 FASTSim extra and FASTSim 3.1.0 / Python 3.12.6 are not treated as compatible.
2. HolisticPowertrain has no root license and remains no-go for copying, runtime integration or distribution.
3. OCD generic / confidential parameter gaps are not replaced with vehicle measurements.
4. A recorded hash for a deleted EVD-033 cannot be treated as a currently recomputable artifact.
5. Upstream README claims or source identity cannot be converted into measured vehicle accuracy.

Failure handling is document-level; no upstream code was copied or executed.
The source-plan task remains open until an independent review binds the current
document bytes.
