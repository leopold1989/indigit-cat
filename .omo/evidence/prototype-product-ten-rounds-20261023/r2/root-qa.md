# R2 root real-surface QA

Archive note: identity-red.txt and identity-red-isolated.txt remain local original captures; their exact bytes, sizes and SHA256 are stored losslessly in identity-red-captures.json (base64). This preserves native trailing spaces without editing historical output. Git source/document whitespace checks remain enabled.

Candidate fb3a654792dd6b181fc5464cb8165d872b3dfdb8, tree aed654970fa3f9c0a2b61378991fea78f9ad76bd. Date2026-10-23. All observed after product commit; no product edits during QA.

Four actual template/validate/plan sequences exited0, each9cases/18reserved native calls. Paths contain spaces and Chinese. Case model/schema contracts and controlled variation covered by30/30 Python tests (8.650s);6/6 adjacent native regression tests passed (0.90s). Actual --help0. Existing template output rejected with exit1/output_io and identical SHA256 d03ca28ca012ceb4b54baaebbe065135163e29ba141c2443f118c5cc5a645bec. Traversal-like template name rejected exit2/invalid_input, no stdout. Raw commands/results are happy/failure/regression.json.

Ruff diagnostics on three changed Python files: no diagnostics. No strict type checker available. C++ solver remains compiled baseline64b096e; no scientific claim or independent-family review. User EVD-030 and main raw Mean Results remain outside this commit.
