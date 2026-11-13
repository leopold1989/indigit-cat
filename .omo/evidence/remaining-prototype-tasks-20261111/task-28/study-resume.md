# Task 28 study recovery: interrupted job resumes in place

- Scientific acceptance: EXCLUDED
- Probe: `databases/2728e950b1eb/study-resume.json`
- Probe SHA-256:
  `e1dde9e88f452bc62d021c9c6afa0820cda859958c5b45aed1b1b39dd4fd7edf`

The real study process was interrupted while active. The job entered
`interrupted`, then `resume_job` returned it to `queued` without creating a
new job:

- Job: `b27e304c-65e8-49d8-8024-52f7b6bd16db`
- First resume: `deduplicated=false`, state `queued`
- Attempt states: `interrupted`, then `succeeded`
- Terminal state: `succeeded`
- Repeated resume after terminal: `deduplicated=true`, same job
- Cleanup: zero running attempts, zero owned leases, both service threads
  stopped

This validates explicit interrupted-job recovery and repeat-resume idempotency.
