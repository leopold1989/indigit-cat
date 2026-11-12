# task-5 failure: DES-062 rejection cases

- Reviewed SHA-256: `e9a825dc558013675e9a99149da07b5417f3b4ade7c634108b734c465ab3ae53`
- Scientific acceptance: EXCLUDED

## Required counterexamples

1. A lateral CG offset must not be rounded to zero by the legacy adapter.
2. Duplicate mass ownership and non-positive-definite inertia must be rejected.
3. A private prefix that already changes SOC/Qout must roll back completely when a later mechanical stage fails.
4. Missing geometry, source, domain or port ownership must remain unknown/unsupported, not be defaulted.
5. A design formula or oracle is not evidence that the production joint solver ran.

These remain design-level requirements. The joint solver and rollback runtime
are NOT RUN and cannot be inferred from this document.
