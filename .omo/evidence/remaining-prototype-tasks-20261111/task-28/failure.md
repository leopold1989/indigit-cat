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

Follow-up lifecycle evidence is in
`.omo/evidence/remaining-prototype-tasks-20261111/task-28/study-failure.md`
and
`.omo/evidence/remaining-prototype-tasks-20261111/task-28/study-resume.md`.
It covers live study cancellation, repeated cancel, cancelled-job resume
rejection, interrupted-job resume, repeat-resume idempotency, and deadline
termination of an active process group.
