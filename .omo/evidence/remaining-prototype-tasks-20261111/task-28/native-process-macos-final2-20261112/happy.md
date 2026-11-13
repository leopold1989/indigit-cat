# macOS native_process compatibility

- Scientific acceptance: EXCLUDED
- Code commit: `7e90f19e4ac2b95e85f361c1003a81afe8cc8f0d`
- Test log: `unittest.stderr`
- Test log SHA-256:
  `bf9b92c1ddb6f19522deb983a4f5977bfcdd9af2f2f36d24c88e3f90364d3189`

## macOS implementation

- `native_process` now dispatches to a POSIX implementation on macOS while
  retaining the Windows Job Object implementation unchanged.
- Every child starts in a new POSIX process group.
- Descendants are enumerated through `libproc.proc_listpgrppids` and identified
  by PID, start time and executable SHA-256.
- Cancellation, deadline expiry and memory/disk/log violations terminate the
  full owned process group and require observed exit before completion.
- Memory is enforced by resident-memory observation across the process group;
  the receipt reports `memoryEnforcement=observed_resident` rather than
  pretending this is a Windows hard Job memory limit.
- Stdin is hash-checked and copied to an anonymous temporary stream before the
  child starts, so later writes to the source file cannot change child input.
- Output files are created exclusively and existing files are never
  overwritten.

## Verification

Combined regression: 26/26 passed.

- `test_native_process_bytes`: 13/13
- `test_native_process_posix`: 5/5
- `test_runner`: 1/1, all six real CLI modes plus replay
- `test_guard_slot`: 4/4, including real OS crash handling
- `test_oracles`: 3/3, including actual CLI replay
- 60 retained process receipts all have `activeAfterCleanup=0`

This is engineering/platform compatibility evidence, not scientific
acceptance.
