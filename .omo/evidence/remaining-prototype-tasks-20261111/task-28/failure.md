# Task 28 failure: strict MCP rejection and idempotency

- Scientific acceptance: EXCLUDED
- Primary receipt:
  `.omo/evidence/remaining-prototype-tasks-20261111/task-28/http-e2e-final-20261112/http-e2e.json`

The same real HTTP test observed:

- repeating the same submit key returned the original job with
  `deduplicated=true`;
- repeating the same replay key returned the original replay job with
  `deduplicated=true`;
- `prototypeConfig=../ice-assumed.json` was rejected with
  `path_forbidden`;
- an extra `shell` scenario field was rejected with `schema_invalid`;
- a valid `reader` token could establish an MCP session but its
  `submit_case` call was rejected with `auth_forbidden`.

The run ended with both jobs `succeeded`, all attempts `succeeded`, zero
running attempts, zero owned leases, and zero model calls.

This run does not cover prototype-study cancellation/resume or a hanging
prototype child process. Those remain broader task 20/28 gaps and are not
converted into passes by this evidence.
