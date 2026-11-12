# task-19 failure: CLI rejection behavior

- Head: `a5a94e0961a23aaaad660ee454b19c77a3ea562f`
- Scientific acceptance: EXCLUDED

The passing `prototype_cli` suite includes:

- unknown config field exits 2 and publishes neither CSV nor manifest;
- existing output exits 3 and preserves both previous files byte-for-byte;
- an old session manifest exits 3 rather than being accepted as a new prototype manifest;
- invalid and write-failure legacy CLI cases exit as registered;
- dynamic Unicode and replay regressions pass.

These are protocol and reproducibility checks, not accuracy or holdout evidence.
