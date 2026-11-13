# macOS service identity compatibility

- Scientific acceptance: EXCLUDED
- Code commit: `edfca3505e0d6f5f5e01450173c60dc0f39c4b3b`
- Test log:
  `unittest.stderr`
- Test log SHA-256:
  `2c1b3a3cacc7bd527007754a61ad4aff1b447882db5a4bd3f0fa5201f9fa6274`

The macOS implementation uses the system `libproc` APIs:

- `proc_pidinfo(PROC_PIDTBSDINFO)` supplies PID, process status, start seconds
  and start microseconds.
- `proc_pidpath` supplies the executable path, which is bound by SHA-256.
- Zombie processes and missing PIDs are not reported alive.
- A PID with a different start time or executable hash is not reported alive.

The Windows `win32api`/`win32event` path remains unchanged.

## Tests

`test_store`, `test_service_descriptor`, and `test_service_identity`
passed 25/25.

This includes:

- `store.status()` on macOS;
- current-process identity and liveness;
- PID-start-time mismatch rejection;
- missing-process rejection;
- live service descriptor discovery and offline transition;
- live batch-owner overlap prevention.

This is engineering/platform compatibility evidence, not scientific
acceptance.
