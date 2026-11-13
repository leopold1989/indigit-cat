# Task 28 happy: real MCP Streamable HTTP single-run chain

- Branch: `codex/prototype-powertrain-task14`
- Head during final run: `2b507a1f21b6108fcfbba56167f36a5e1f3c5dbe`
- Runtime: project-isolated `.venv`, Python 3.12.6, `mcp==2.3.0`,
  `httpx2==2.15.1`, `uvicorn==0.54.0`, `anyio==4.15.1`
- Native CLI SHA-256:
  `c790165a9a5f320010b759244077d18a3f73b3aa0d96d7ad51efce66b0e67e4d`
- Scientific acceptance: EXCLUDED

## Command

```text
PYTHONPATH=<task14-mac>:<task14-mac>/tests/mcp_lab \
MCP_LAB_QA=<task-28>/http-e2e-final-20261112 \
VEHICLE_CLI_BINARY=<task14-mac>/build-mac-qt-default-sdk/vehicle_cli \
VEHICLE_CLI_SHA256=c790165a9a5f320010b759244077d18a3f73b3aa0d96d7ad51efce66b0e67e4d \
<task14-mac>/experiments/mcp-lab-runtime/.venv/bin/python \
-m unittest test_prototype_http_e2e -v
```

Exit code: `0`; one test passed.

## Observed protocol and transport

- Actual MCP protocol version: `2025-11-25`
- Official SDK client with Streamable HTTP over real loopback TCP
- Two MCP sessions, each with initialize/notification/GET/DELETE traffic
- 38 traced HTTP responses: 32 POST 200, 2 GET 200, 2 DELETE 200,
  2 accepted notifications
- No token or bearer value appears in the retained receipt or artifact logs

## Job and artifact chain

- Submit job: `510e261c-4901-4bdc-ad62-f6faaac3ea93`
- Submit terminal state: `succeeded`
- Recording state: `complete`
- Scientific status: `unvalidated`; scientific acceptance: `EXCLUDED`
- Native replay exit embedded in the record: `0`
- CSV: 14,715 bytes,
  `sha256:3a6632cd5fd7c812449092ff378cb29449ce5fe80fc125fd7c1df652803247f5`
- Manifest: 519,294 bytes,
  `sha256:85b5ad7d389712e55fd34b489cd7c8a70c43c9272e58356463fa555e9acee4f6`
- Downloaded artifact: `candidate.json`, 2 pages, 29,122 bytes,
  `sha256:cd3d214edb04605c788b4017890da0729689656b9d85b58581f7aa215e1604de`;
  downloaded bytes and declared digest match
- Replay job: `40158205-1bd7-40f8-91ff-d9ed2ba84be7`
- Replay terminal state: `succeeded`; native exit: `0`

Primary receipt:
`.omo/evidence/remaining-prototype-tasks-20261111/task-28/http-e2e-final-20261112/http-e2e.json`

`sha256:6bf9b6cf94e347849da0843cff3ff8a34e86dbba4a1359ebf5ad30e707a29dd1`

Follow-up study evidence is in
`.omo/evidence/remaining-prototype-tasks-20261111/task-28/study-happy.md`.
The task20 study manifest is now submitted through the same MCP HTTP boundary,
validated case-by-case, downloaded through `get_artifact`, and replayed.
This remains engineering evidence, not scientific acceptance.
