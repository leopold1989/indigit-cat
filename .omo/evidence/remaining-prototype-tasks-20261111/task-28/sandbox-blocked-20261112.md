# Task 28 local HTTP attempt: sandbox blocked

- Attempt directory: `http-e2e-20261112/`
- Command target: real MCP Streamable HTTP on `127.0.0.1`
- Result: `PermissionError: [Errno 1] Operation not permitted` at socket bind
- Escalated retries: two automatic-approval review failures returned HTTP 502
  before either approved command was executed
- Credential files from the first sandboxed attempt were deleted after the
  initialization-order defect was observed
- A recheck after moving socket bind ahead of credential/lease creation
  produced only an empty runtime directory and no credential file
- Scientific acceptance: EXCLUDED

This is an environment-execution blocker record, not the task 28 failure-case
result and not evidence that the HTTP end-to-end happy path passed.
