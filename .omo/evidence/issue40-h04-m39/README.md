# Issue 40 H04 receipt

Agent-E2E did not design or implement #39. Product sources were not changed. Raw traces stay in `/Users/wuray/Downloads/digit-cat/.omo/evidence/issue40-h04-m39-20261121/`.

Base and origin/main at execution: `0e884c79d6193c5f01bf7e9948516bbb5528177e`. Official R40 rerun: 34 registered, 34 executed, 0 failed, ctest exit 0. `scientific_acceptance` remains EXCLUDED. Windows was not run.

Q40-A, B, C, D, F, and G passed on the measured surfaces. Q40-E is not a full pass: mechanical late rollback was observed by `prototype_session.joint_late_mechanical_rollback` (`private-accepted=5`), but CLI stderr does not expose electrical or thermal private-prefix advancement. Those two clauses stay NOT_OBSERVED. Flat 290 K versus 310 K inputs share `configuration_sha256`; that is the unfixed #65 finding, not the Q40-G negative.

The Q40-G negative is an isolated mutant that drops the SOC entry check. The candidate test passes; the mutant fails the same assertion. The mutant is not in this commit.

format-check was not run: this Mac has no clang-format, so CMake did not create the target.

Independent review and Hy4 final review are not done. Do not merge from this receipt.
