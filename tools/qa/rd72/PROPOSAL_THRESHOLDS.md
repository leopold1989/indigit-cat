# RD72 proposal crossing thresholds

Analytical initial road-load criterion for the frozen pilot. Each row changes one absolute target. The other accepted candidate stays at its recorded override. Inputs are `assumed`. `scientific_validation` stays `unvalidated`. `results` stay `unknown`. Issue 228 code was not used.

Equality uses the exact rational. Speed, mass, drag area, density, and rolling resistance are the shortest decimals written in `pilot.json`. `g` is `9.80665` m/s². Baseline minus target is that decimal subtraction. A binary64 difference is not the reduction used for the tie.

Scope: legacy model, flat road, still air, positive speed, zero throttle, zero brake, and the initial instant. One of mass or drag area changes. The comparison is initial resistance power against the original baseline, in watt. It does not extend to a combined redesign, a trajectory, fuel, efficiency, or a vehicle measurement.

```inputs
mass_baseline_kg=1600
mass_accepted_kg=1550
drag_baseline_m2=0.65
drag_accepted_m2=0.62
rho_kg_m3=1.225
g_m_s2=9.80665
pilot_sha256=8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38
study_identity=d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933
```

Mass saving, with absolute target `m` kg:

` (1600 - m) * 9.80665 * Crr * v `

Drag saving, with absolute target `A` m²:

` 1.225 * (0.65 - A) * v^3 / 2 `

When `m` changes, `A` stays `0.62`. When `A` changes, `m` stays `1550`. The two savings are equal at:

` m* = 1600 - (1.225 * (0.65 - 0.62) * v^2) / (2 * 9.80665 * Crr) `

` A* = 0.65 - (2 * (1600 - 1550) * 9.80665 * Crr) / (1.225 * v^2) `

Positive saving means less initial resistance power than the original baseline. The preferred name is the larger exact saving: `lighter`, `lower_drag`, or `tie`.

## Scenarios

| scenario_id | speed_m_s | crr | accepted_prefers |
| --- | --- | --- | --- |
| v100_rr10 | 27.77777777777778 | 0.01 | lower_drag |
| v100_rr12 | 27.77777777777778 | 0.012 | lower_drag |
| v60_rr10 | 16.666666666666668 | 0.01 | lower_drag |
| v60_rr12 | 16.666666666666668 | 0.012 | lighter |

`accepted_prefers` compares the recorded pair `1550` kg and `0.62` m². `v60_rr12` is the only scenario in which that pair prefers `lighter`.

## Direction

Lowering the edited absolute target raises that candidate's saving. The accepted proposal reverses when the new target and the accepted target are on opposite sides of the exact tie.

| edited_parameter | compared_with_tie | preferred |
| --- | --- | --- |
| mass-kg | below | lighter |
| mass-kg | above | lower_drag |
| drag-area-m2 | below | lower_drag |
| drag-area-m2 | above | lighter |

An accepted proposal target is strictly below the baseline, inside the declared range (`mass-kg` `[1000, 2000]`, `drag-area-m2` `[0, 1]`), different from the current override, and a plain decimal whose value equals the shortest JSON decimal of `float(token)`. `#212` `tools.qa.rd72_proposal` is the acceptance check. Exit 0, empty stderr.

## Exact ties

All eight ties are inside that acceptance set. None is a finite decimal, so none can be submitted as a lossless target that lands on the tie. `low_token` and `high_token` are the shortest decimal-place pair that this acceptance check passes and that stands strictly on opposite sides of the tie.

```exact
exact v100_rr10 mass-kg 407794740740740734259259259259259/280190000000000000000000000000
exact v100_rr10 drag-area-m2 172738223456790151543209876543211/270061728395061771604938271604940
exact v100_rr12 mass-kg 165818513580246911419753086419753/112076000000000000000000000000
exact v100_rr12 drag-area-m2 57392614485596717181069958847737/90020576131687257201646090534980
exact v60_rr10 mass-kg 10843016666666666608333333333333331/7004750000000000000000000000000
exact v60_rr10 drag-area-m2 1509813611111111363888888888888899/2430555555555555944444444444444460
exact v60_rr12 mass-kg 4361512222222222202777777777777777/2801900000000000000000000000000
exact v60_rr12 drag-area-m2 498601370370370454629629629629633/810185185185185314814814814814820
```

| scenario_id | parameter | domain | lossless_exact | accepted_vs_tie | low_token | low_prefers | high_token | high_prefers | round_token | round_boundary | round_would_prefer |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| v100_rr10 | mass-kg | inside | no | above | 1455 | lighter | 1456 | lower_drag | 1455.4 | 1455 | lower_drag |
| v100_rr10 | drag-area-m2 | inside | no | below | 0.63 | lower_drag | 0.64 | lighter | 0.6397 | 0.64 | lower_drag |
| v100_rr12 | mass-kg | inside | no | above | 1479 | lighter | 1480 | lower_drag | 1479.6 | 1480 | lighter |
| v100_rr12 | drag-area-m2 | inside | no | below | 0.63 | lower_drag | 0.64 | lighter | 0.638 | 0.64 | lower_drag |
| v60_rr10 | mass-kg | inside | no | above | 1547 | lighter | 1548 | lower_drag | 1547.96 | 1548 | lighter |
| v60_rr10 | drag-area-m2 | inside | no | below | 0.621 | lower_drag | 0.622 | lighter | 0.6211 | 0.621 | lighter |
| v60_rr12 | mass-kg | inside | no | below | 1556 | lighter | 1557 | lower_drag | 1556.7 | 1557 | lighter |
| v60_rr12 | drag-area-m2 | inside | no | above | 0.615 | lower_drag | 0.616 | lighter | 0.6151 | 0.615 | lighter |

`round_boundary` is the tie rounded half-up to the same decimal places as that shortest pair. `round_token` is an accepted target strictly between the exact tie and that rounded boundary. `round_would_prefer` is the name that boundary would assign. The exact saving assigns the other name, so the rounded boundary changes the conclusion.

`accepted_vs_tie` is the side of the recorded override (`1550` kg or `0.62` m²). A new target on the opposite side reverses `accepted_prefers`.

## Worked targets

`1540` kg and `0.61` m² are stronger than the recorded overrides. `1599` kg is weaker than the previous mass override `1550` kg (exact reduction `1` kg against `50` kg). `0.6499999999999999` m² is an accepted plain decimal just below the `0.65` m² baseline; its exact reduction is `1/10000000000000000` m².

| scenario_id | parameter | token | role | exit | prefers | accepted_prefers | changed | exact_reduction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| v100_rr10 | mass-kg | 1540 | stronger_than_accepted | 0 | lower_drag | lower_drag | no | 60 |
| v100_rr12 | mass-kg | 1540 | stronger_than_accepted | 0 | lower_drag | lower_drag | no | 60 |
| v60_rr10 | mass-kg | 1540 | stronger_than_accepted | 0 | lighter | lower_drag | yes | 60 |
| v60_rr12 | mass-kg | 1540 | stronger_than_accepted | 0 | lighter | lighter | no | 60 |
| v100_rr10 | drag-area-m2 | 0.61 | stronger_than_accepted | 0 | lower_drag | lower_drag | no | 1/25 |
| v100_rr12 | drag-area-m2 | 0.61 | stronger_than_accepted | 0 | lower_drag | lower_drag | no | 1/25 |
| v60_rr10 | drag-area-m2 | 0.61 | stronger_than_accepted | 0 | lower_drag | lower_drag | no | 1/25 |
| v60_rr12 | drag-area-m2 | 0.61 | stronger_than_accepted | 0 | lower_drag | lighter | yes | 1/25 |
| v100_rr10 | mass-kg | 1599 | weaker_than_previous | 0 | lower_drag | lower_drag | no | 1 |
| v100_rr12 | mass-kg | 1599 | weaker_than_previous | 0 | lower_drag | lower_drag | no | 1 |
| v60_rr10 | mass-kg | 1599 | weaker_than_previous | 0 | lower_drag | lower_drag | no | 1 |
| v60_rr12 | mass-kg | 1599 | weaker_than_previous | 0 | lower_drag | lighter | yes | 1 |
| v100_rr10 | drag-area-m2 | 0.6499999999999999 | near_baseline | 0 | lighter | lower_drag | yes | 1/10000000000000000 |
| v100_rr12 | drag-area-m2 | 0.6499999999999999 | near_baseline | 0 | lighter | lower_drag | yes | 1/10000000000000000 |
| v60_rr10 | drag-area-m2 | 0.6499999999999999 | near_baseline | 0 | lighter | lower_drag | yes | 1/10000000000000000 |
| v60_rr12 | drag-area-m2 | 0.6499999999999999 | near_baseline | 0 | lighter | lighter | no | 1/10000000000000000 |

`changed` is whether `prefers` differs from `accepted_prefers`. `exact_reduction` is the baseline decimal minus the token.

## Propose signatures

The original `#212` command accepts each worked token. `recorded_absolute_reduction` is the JSON number from that command. `reduction_equal` says whether that JSON number is the exact decimal reduction. For `0.61` and `0.6499999999999999` it is not, and that recorded difference is not the tie test. Full stdout and commands stay outside this source tree.

| token | parameter | exit | stdout_sha256 | recorded_absolute_target | recorded_absolute_reduction | exact_reduction | reduction_equal | affected_case_count | proposal_study_identity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1540 | mass-kg | 0 | d50762395b79b1c7bf2976dd13836b261b69a60fe56caed7bb4025d910e821e3 | 1540.0 | 60.0 | 60 | yes | 4 | 1dd031d7d35fe8a56a118facd26a76c85eeb21fb25c4073b7e95d08c433df334 |
| 1599 | mass-kg | 0 | 0db556026955993edff679f76f0d021336e07af3cc3bc4dc2946af3cf2beda0d | 1599.0 | 1.0 | 1 | yes | 4 | 7a77dd22181d090c4faefd516edd69241e0cad743104de4aab3c0f6976a5c63e |
| 0.61 | drag-area-m2 | 0 | 3bc779f1158259f9a11c88258b05bcccb1d2a8063c9459142fb2ac23d7094973 | 0.61 | 0.040000000000000036 | 1/25 | no | 4 | 02402a29e752b0852707af9c33e92fbe9fcaa1f8c08fdfc0a744cf4dc8a601a9 |
| 0.6499999999999999 | drag-area-m2 | 0 | 0a6cee98efdea0f83e008631479cde93d1f4ff830a854085aabe025f46b0b81e | 0.6499999999999999 | 1.1102230246251565e-16 | 1/10000000000000000 | no | 4 | 69f5b6ca5596b9d70a0d2aaf6d9ab26f39857b1cddbacb4834d2c3fe1f55b1c7 |
