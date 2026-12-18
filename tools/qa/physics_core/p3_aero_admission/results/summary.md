# PHYS-CORE-1218-P3 compact results

scientific_validation: unvalidated

study_identity: not an RD72 study

execution_status: PASS

baseline: 3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a

Independent reference matches DES-036 section 8.1 table: yes

## Physical checks

| id | group | status | conclusion |
|---|---|---|---|
| legal_prescribed_fixture | legally_usable | PASS | REPRODUCED |
| legal_synthetic_grid | legally_usable | PASS | REPRODUCED |
| legal_planar_fixture | legally_usable | PASS | REPRODUCED |
| must_reject_nonfinite_coefficient | must_reject | FAIL | REPRODUCED |
| must_reject_not_a_number_scale | must_reject | PASS | REPRODUCED |
| must_reject_positive_overflow_scale | must_reject | FAIL | REPRODUCED |
| must_reject_finite_product_overflow | must_reject | FAIL | REPRODUCED |
| must_reject_moment_product_overflow | must_reject | FAIL | REPRODUCED |
| must_reject_digest_mismatch | must_reject | PASS | REPRODUCED |
| must_reject_missing_component | must_reject | PASS | REPRODUCED |
| must_reject_unconverged | must_reject | PASS | REPRODUCED |
| must_reject_real_or_unapproved_profile | must_reject | PASS | REPRODUCED |
| must_reject_repeated_histories_as_refinement | must_reject | FAIL | REPRODUCED |
| must_reject_unbound_scale_speed | must_reject | FAIL | REPRODUCED |
| must_reject_direct_plus_grid | must_reject | FAIL | REPRODUCED |
| must_reject_planar_unsupported_component | must_reject | PASS | REPRODUCED |
| must_reject_scientific_lookup_outside | must_reject | PASS | REPRODUCED |
| warning_only_exploratory_clamp | warning_only | LIMIT | REPRODUCED |
| real_cfd_contamination | not_assessed | NOT_ASSESSED | NOT_ASSESSED |

## Speed and source

Query, domain cap, and relative flow are 20 m/s, 20 m/s, and 20 m/s. Alternate scale speed is 40 m/s. Definition allows a different scale speed: false.

Independent force ratio of the 40 m/s scale to the 20 m/s scale: 4 (dimensionless, N/N).

| trial | threw | code | gridQualified | admitted cx | Fx class | scientific_validated |
|---|---|---|---|---|---|---|
| normal_prescribed | no | - | false | -0.5 | finite | false |
| scale_speed_40 | no | - | false | -0.5 | finite | false |
| qualified_grid | no | - | true | -0.5 | finite | false |
| direct_only | no | - | false | -0.5 | finite | false |
| both_grid_and_direct | no | - | true | -0.5 | finite | false |
| repeated_histories | no | - | true | -0.5 | finite | false |
| missing_component | yes | MissingWrench | - | - | - | - |
| unconverged | yes | IterationNotEstablished | - | - | - | - |
| missing_component_with_direct_force | no | - | false | -0.5 | finite | false |

## Non-finite and overflow

| trial | threw | code | Fx | consumed moment x | body power | boundary |
|---|---|---|---|---|---|---|
| nonfinite_coefficient_cx_not_a_number | no | - | not_a_number | finite | not_a_number | wrench published with a non-finite force and a finite consumed moment; no finite-output gate |
| nonfinite_coefficient_cy_not_a_number | no | - | not_a_number | finite | not_a_number | wrench published with a non-finite force and a finite consumed moment; no finite-output gate |
| nonfinite_coefficient_cz_not_a_number | no | - | not_a_number | finite | not_a_number | wrench published with a non-finite force and a finite consumed moment; no finite-output gate |
| nonfinite_coefficient_cmx_not_a_number | no | - | finite | not_a_number | not_a_number | wrench published with a finite force and a non-finite consumed moment; no product gate |
| nonfinite_coefficient_cmy_not_a_number | no | - | finite | not_a_number | not_a_number | wrench published with a finite force and a non-finite consumed moment; no product gate |
| nonfinite_coefficient_cmz_not_a_number | no | - | finite | not_a_number | not_a_number | wrench published with a finite force and a non-finite consumed moment; no product gate |
| nonfinite_coefficient_cx_positive_overflow | no | - | positive_overflow | finite | not_a_number | wrench published with a non-finite force and a finite consumed moment; no finite-output gate |
| nonfinite_scale_density_not_a_number | yes | MissingWrench | - | - | - | rejected by the scale predicate (value > 0) before a wrench is formed |
| nonfinite_scale_density_positive_overflow | no | - | not_a_number | not_a_number | not_a_number | wrench published with a non-finite component; no finite-output gate on the coefficient product |
| nonfinite_scale_speed_not_a_number | yes | MissingWrench | - | - | - | rejected by the scale predicate (value > 0) before a wrench is formed |
| nonfinite_scale_speed_positive_overflow | no | - | not_a_number | not_a_number | not_a_number | wrench published with a non-finite component; no finite-output gate on the coefficient product |
| nonfinite_scale_area_not_a_number | yes | MissingWrench | - | - | - | rejected by the scale predicate (value > 0) before a wrench is formed |
| nonfinite_scale_area_positive_overflow | no | - | not_a_number | not_a_number | not_a_number | wrench published with a non-finite component; no finite-output gate on the coefficient product |
| nonfinite_scale_length_not_a_number | yes | MissingWrench | - | - | - | rejected by the scale predicate (value > 0) before a wrench is formed |
| nonfinite_scale_length_positive_overflow | no | - | finite | not_a_number | not_a_number | wrench published with a finite force and a non-finite consumed moment; no product gate |
| direct_nonfinite_force | yes | MissingWrench | - | - | - | rejected by the direct-wrench finite gate before publication |
| finite_product_overflow_force | no | - | not_a_number | not_a_number | not_a_number | wrench published with a non-finite component; no finite-output gate on the coefficient product |
| finite_product_overflow_moment | no | - | finite | not_a_number | not_a_number | wrench published with a finite force and a non-finite consumed moment; no product gate |

## Planar entry

| trial | threw | warnings | Fx class | hypothesis |
|---|---|---|---|---|
| planar_clean | no | none | finite | planar evaluation published a wrench with no warning |
| planar_reject_cz | yes | - | - | planar entry rejected the map before evaluation |
| planar_reject_cmx | yes | - | - | planar entry rejected the map before evaluation |
| planar_reject_cmy | yes | - | - | planar entry rejected the map before evaluation |
| planar_scientific_outside | yes | - | - | planar evaluation rejected the query before a wrench was published |
| planar_exploratory_clamp | no | SpeedClamped | finite | warning clamps the lookup coordinate; dynamic pressure still uses the kinematic speed |

## Rule

One surface, one source. Coefficient speed, query speed, and relative flow are the same U. Direct load and grid qualification do not stay marked together. scientific_validation stays unvalidated.

Real CFD was not read or run. No contamination judgment is made.
