# R3 revision-1 controller QA

Candidate 35781b63a63b335ec9294fa0dc137ee0bbbd5a7b; tree 6d86549ceed8882a0a6d74889ba72c25c9d09989.

Actual committed CLI: four native cases completed, all exited 0 and were reaped. Swapped configure/build result receipt: exit 2, invalid_input at $.commands.result, output absent. Reusing successful output: exit 1 and all 29 file hashes unchanged. See root-qa.json and retained root corrected native 中文 study.

Root read the actual 48/48 Python suite, 3/3 targeted receipt tests, audit0 and meaningful three-branch RED. All four final product hashes matched. The new test file had only one trailing LF removed after testing; root reconstructed its previous bytes by adding LF and verified the previous SHA256. This is recorded explicitly rather than changing historical receipts. No unchanged native suite was repeated; earlier 266/266 and format0 refer to the separately identified unchanged native baseline. Strict type-checking NOT-RUN.

R3-H1 now awaits scoped re-review. Historical initial rejection and evidence remain under parent r3; this revision does not overwrite them. Root retained only its scoped output for proof. No task-owned background service. Scientific UNVALIDATED; cross-family final gates 未经独立复核.
