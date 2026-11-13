# Task 28 study failure: cancel and active-process deadline

- Scientific acceptance: EXCLUDED

## Cancel while the real study process is active

- Probe: `databases/2976f1069c55/study-cancel.json`
- Probe SHA-256:
  `3159c1a6a9b6075663716b9eeb943e5715ab48e8a672443ae0ae3254860ddbac`
- Job: `9b86f600-d43d-40ed-8e52-2b2d0a105a77`
- First `cancel_job`: `currentState=running`,
  `terminalConfirmed=false`
- Terminal state after process-group termination: `cancelled`
- Repeated `cancel_job`: same request ID,
  `terminalConfirmed=true`
- `resume_job` on the cancelled job: rejected with `config_invalid`
- Active process receipt: `terminationReason=cancelled`,
  `nativeExitCode=-15`, `processGroupActive=false`,
  `activeAfterCleanup=0`

## Active process exceeding the worker deadline

- Probe: `databases/00394b04e83c/study-timeout.json`
- Probe SHA-256:
  `24bcf3d19e59f1b75657f724b7944280da161aa11c60ea9f7c5de469de07aaad`
- Job: `194acc86-d913-4029-a495-c6464847bfdd`
- Terminal state: `failed`
- Error: `deadline_exceeded`
- Active process receipt: `terminationReason=deadline_exceeded`,
  `nativeExitCode=-15`, `processGroupActive=false`,
  `activeAfterCleanup=0`

Both services ended with zero running attempts and zero owned leases.
