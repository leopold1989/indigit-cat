# task-3 happy: EVD-030 source and dependency audit

- Reviewed document: `docs/evidence/EVD-030.md`
- Reviewed SHA-256: `85e1ee6c44f145a133a43a60c68e16e9dabf4af01e9b77bc81633b6cf43b4e74`
- Scientific acceptance: EXCLUDED
- Upstream runtime: NOT RUN

## Checks

- The document fixes upstream identities by commit/tag rather than `latest`.
- It distinguishes method reuse, code reuse, runtime admission and distribution.
- It records the T3CO/FASTSim version incompatibility as `no-go`.
- It records the HolisticPowertrain missing root license as `no-go`.
- It records OCD example parameters as generic data, not vehicle validation.
- It keeps source audit, runtime execution, scientific validation and commercial use separate.

## Historical HTTP receipts

Source: EVD-030 Appendix A. Access time: 2026-11-09 11:01:24 UTC. These are
historical receipts, not a new network run. All HTTP results below were 200 in
that recorded audit.

| # | Project / commit | Path | HTTP | Bytes | SHA-256 |
|---:|---|---|---:|---:|---|
| 1 | AuVeCoDe / `fa194c2ae0c5839d647887e95a565c8829dcd88a` | `01_MAIN_functions/MAIN_AuVeCoDe.m` | 200 | 4575 | `7f51da1357e80fa1570dbc42b0454e3a3e519b2412274f7e4b51abacd034268e` |
| 2 | AuVeCoDe / `fa194c2ae0c5839d647887e95a565c8829dcd88a` | `01_MAIN_functions/06_Convergence/check_LDS_change.m` | 200 | 5293 | `dc1d57373f05d333060bf6a8d4319ea73b9d5a99efa34cd332fa8e7fa392d795` |
| 3 | AuVeCoDe / `fa194c2ae0c5839d647887e95a565c8829dcd88a` | `LICENSE` | 200 | 7817 | `7d3a95e5e06978064ed3f8e2b7c8f845e7fd8a405294727cc708f94cb83b8059` |
| 4 | OCD / `94f8fb187fb0ed22bba1d809bd74f66d1ff75af4` | `lib/ocd_vehicle_model_cpp/include/ocd_vehicle_model_cpp/vehicle_model_impl.hpp` | 200 | 8366 | `488f8cb7c31507a18238c1d287f70809c8ee3b442679584034a52f557892f5e7` |
| 5 | OCD / `94f8fb187fb0ed22bba1d809bd74f66d1ff75af4` | `lib/ocd_vehicle_dynamics_double_track_cpp/include/ocd_vehicle_dynamics_double_track_cpp/states.hpp` | 200 | 2760 | `69192832a2e2f5498ca789454e590a930a598761f47772454dfc64e9a38994e6` |
| 6 | OCD / `94f8fb187fb0ed22bba1d809bd74f66d1ff75af4` | `lib/ocd_aerodynamics_models_cpp/src/ride_height.cpp` | 200 | 6603 | `04cd5fadbe1bcfac77f662843586223baa7c2c2172b5d559c96845e19d54e73b` |
| 7 | OCD / `94f8fb187fb0ed22bba1d809bd74f66d1ff75af4` | `LICENSE` | 200 | 11357 | `58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd` |
| 8 | FASTSim / `6a07d4d816c847d500315a4e5759e157853c563b` | `pyproject.toml` | 200 | 9163 | `dd3a01d244a4f103d2f63f20c91ca1090a07ad81c4c18e9dcfdcbdbee01e61ad` |
| 9 | FASTSim / `6a07d4d816c847d500315a4e5759e157853c563b` | `fastsim-core/src/simdrive/roadload.rs` | 200 | 6417 | `47c41269d94ad4e16db71e4fa2d9e1aabd392399f095d834247b265d214e0cd7` |
| 10 | FASTSim / `6a07d4d816c847d500315a4e5759e157853c563b` | `fastsim-core/src/drive_cycle.rs` | 200 | 84148 | `0339c4ed4e1aa79d57992121e530a797db82795a2612a0d80f896261d57e81cb` |
| 11 | FASTSim / `6a07d4d816c847d500315a4e5759e157853c563b` | `LICENSE` | 200 | 11357 | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` |
| 12 | FASTSim / `6a07d4d816c847d500315a4e5759e157853c563b` | `NOTICE` | 200 | 610 | `fe55689c75832dd11b37e4f417aff0b05277e4831c226a2d16bae1f422ecb5b6` |
| 13 | T3CO / `ce8853ea8915b6bd6bdc7c1a83633f255e2946ef` | `pyproject.toml` | 200 | 2488 | `53b72e55fd3d27f0502e7edc0ad689217a0770ee33c902a62ff21881593ade0e` |
| 14 | T3CO / `ce8853ea8915b6bd6bdc7c1a83633f255e2946ef` | `src/t3co/optimize/optimization.py` | 200 | 17626 | `a7e7d266d3aec40b190cb294cf43056dc011bce2115941e40fb957a5d567e6ac` |
| 15 | T3CO / `ce8853ea8915b6bd6bdc7c1a83633f255e2946ef` | `src/t3co/energy_models/fastsim_model/fastsim_wrapper.py` | 200 | 11408 | `72bb6775689d6ea8fa5c4166ce0d59eea22f157c2e3a367729187099c6579421` |
| 16 | T3CO / `ce8853ea8915b6bd6bdc7c1a83633f255e2946ef` | `LICENSE` | 200 | 1523 | `ca7c447b86e9ec64ca6ede439070129066ef3df87699e70e2531a80f3b3b7144` |
| 17 | Chrono / `9faf13dd8f1128dd75ed233a9627027b0422c3f7` | `CMakeLists.txt` | 200 | 11710 | `113134b202974c7d296cd28db04aba8e3c35a5f4ecd6e5a8c227ddd264249180` |
| 18 | Chrono / `9faf13dd8f1128dd75ed233a9627027b0422c3f7` | `src/chrono_vehicle/ChVehicle.h` | 200 | 19441 | `c479c84403b0ea4c4149caca644d710f2c9c6822226013b7ed7abb9887f96e20` |
| 19 | Chrono / `9faf13dd8f1128dd75ed233a9627027b0422c3f7` | `src/demos/vehicle/wheeled_models/demo_VEH_Wheeled.cpp` | 200 | 14963 | `4eec58b258b6027496e7b77ac08379a9e6e14aef361e19a9febefcd962e4913a` |
| 20 | Chrono / `9faf13dd8f1128dd75ed233a9627027b0422c3f7` | `LICENSE` | 200 | 1485 | `5f625eb4c9e0ddf86db9d1ed9b6adb5b30296ea81919282b2f38c977136bf079` |
| 21 | HolisticPowertrain / `f51aeae458c7b23ec8ab4aaf51f11f668880353b` | `README.md` | 200 | 2408 | `f969f79d68bc5e7415fdcd8c8dbe86e5816968f0e26a54e3263245b26576c6f2` |

## Deleted-card hash evidence

`docs/evidence/EVD-033.md` was deleted after its task-3 facts were merged into
EVD-030. The historical file SHA-256 is
`20afb92cb23fc3493f00fa7acebcd19bcbfe78230e5004cf223e6c57a51109e3`.
The deleted bytes are not present in this worktree, so this is a recorded
historical identity, not a recomputable current artifact.

## Verdict

Document source audit: PASS for the checked scope.
Independent review: pending new sidecar bound to the updated bytes.
