# Issue29 temporary geometry / derivative reuse

Scope: independent branch after reviewed batch merged remote main c192e6e. No new merge authorization for optimization. C++20, unchanged arithmetic/order/7200/tolerances; science EXCLUDED.

Owner: main session cpp-implementer; exclusive write src/component_suspension.cpp, directly related tests/tools, and small .omo evidence. No parallel writers.

Hypotheses: H1 eliminate intermediate Geometry allocation/copy into Mechanics; H2 reuse one lifted Dual geometry across independent derivative columns within one evaluate; H3 environmental variability contributes, distinguish native ABBA with continuous monitoring and CPU/wall. No global/static scratch, no altered derivative arithmetic or branch logic.

References read: debugging main, native-binary macOS, 00-setup, 02-investigate; git-master; project contract/environment/routing. Runtime AppleClang21 Release C++20, existing CMake3.31.6/Ninja and macOS utilities.

Artifacts registered before use:
- build-reuse-baseline: unmodified merged-main binaries, retained read-only for comparisons (already configured in integration phase).
- build-reuse-candidate: new candidate build (temporary; preserve evidence before cleanup).
- .omo/evidence/issue29-geometry-reuse-20261115: small commands/logs/equivalence/profiles/environment/review receipts retained per user request; large full trajectories stay in build only with hashes.
- .debug-journal.md: archive to evidence/reviews before final, remove root copy.
- Temporary prefix harnesses and read-only allocator/profile instrumentation only in own build/evidence dirs, never product flags/thresholds.

Known failing proof: original e31 two full long tests timeout at7200, immutable logs archived; this is a new performance candidate, no test pass assumed.

Outcome: bounded numerical pairs exact, scalar allocation reduced, both awake target CTests passed original7200. Original clamshell-interrupted failure retained. Fresh independent Grok review pending. Build directories and unique raw trajectories retained locally; no global or thread-local scratch introduced.
