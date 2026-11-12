# Task 28 study happy: task20 manifest through MCP

- Scientific acceptance: EXCLUDED
- Evidence root:
  `.omo/evidence/remaining-prototype-tasks-20261111/task-28/task28-final-20261112/`
- Probe: `databases/877646dc88f7/study-http.json`
- Probe SHA-256:
  `3e2960bf68feb324466709cd1761505dbe20208b8624931c7befe66eb7230a8d`

## Observed result

- Submitted `tests/data/prototype/study-small.json` through `submit_case`
  using `prototype-study-scenario-1`.
- Study job: `8693f606-4512-469c-a270-72f47d791025`
- Terminal state: `succeeded`
- Study cases: 2
- Published artifacts: 23
- Downloaded `study/study-index.csv`: 343 bytes, one page
- Downloaded and declared SHA-256:
  `d5b7125109d24ff8b933df3fa92d3edb59acaa556c9100322b80ec2646e1cbca`
- MCP replay job: `e09d7b9c-0fcc-4230-8149-823646d2e5bf`
- Replay terminal state: `succeeded`
- Native case replays: 2, both exit code 0
- Cleanup: `runningAttempts=0`, `ownedLeases=0`,
  `serverThreadAlive=false`, `workerThreadAlive=false`

The study output includes the top-level study manifest/index, both generated
case configs, CSVs and run manifests, plus the process and replay receipts.
All published artifact bytes and hashes are validated before publication.

This is engineering-path evidence, not scientific validation.
