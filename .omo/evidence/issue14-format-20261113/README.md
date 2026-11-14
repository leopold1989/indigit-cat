# Issue #14 macOS format verification

- Claimed `main` HEAD: `0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296`.
- Formatter: `clang-format 18.1.3` from the pinned `clang-format==18.1.3` Python wheel, installed only under `/private/tmp/issue14-format-20261113/tool`; executable SHA-256 `9a86b62fabad710562090621f7e75f6663b3455b3dc10b9625f78abdba85d9ac`.
- `before.log.gz` and `after.log.gz` preserve the complete raw configure, formatter and `format-check` command outputs and exit codes. Read with `gzip -dc`. `tests.log` preserves the build and selected CTest command outputs. `final-scope.log` records the committed diff scope and whitespace-only check.
- Within the eight issue paths, six files had violations and were reformatted; `include/vehicle/tire.hpp` and `src/tire.cpp` already passed. The pinned formatter now passes all eight (`exit=0`).
- The repository-wide `format-check` remains **failed** (`exit=1`): at the claimed main HEAD it reported 221 diagnostics in 42 files, and after this scoped fix 202 diagnostics in 36 other files. These other files were outside the authorized eight-file repair. This PR does not close the repository-wide formatting gate.
- The selected tire, dynamic, and manifest CTest cases passed; these tests and formatting are engineering checks only. Scientific acceptance remains `EXCLUDED`.
