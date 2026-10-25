# Status change draft — CFD runtime R2 (task23)

| Field | Current | Proposed | Justification |
|---|---|---|---|
| engineering status | incomplete | incomplete (explicit delivery package) | software increments delivered and regression-tested, but task19 G-PORTS and scientific runs remain NOT-RUN |
| scientific validation | unvalidated | **unvalidated (no change)** | G-PROFILE/G-REF/G-SOLVER missing; 0 scientific samples |
| 2% frozen gate | fail (old C) | **no change** | old C declared 7.07% / frozen recompute 70.2% > 2%; gate not relaxed |
| mapEligible | false | false | fixture-only maps and no approved profile; complete mechanical replay NOT-RUN |
| deployment | unverified | verified software deployment fact (task21) | release windeployqt deploy, deployed GUI/CLI launched; not a science claim |

No status column may be changed to validated/eligible by this draft; it only records the engineering delivery and the exact unmet scientific inputs.
