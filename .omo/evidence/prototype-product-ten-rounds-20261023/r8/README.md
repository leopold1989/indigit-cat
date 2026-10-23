# R8 offline report interface acceptance

Product candidate: `2812e194c20cc85b342b8b2474f5cd6f07e32aa0`.

Start with [root manual QA](report/root-qa.md), [supplementary engineering review](report/code-review.md), and the canonical happy/failure/regression/delivery/cleanup JSON files. The five actual HTML reports and their original local source records are under `report/root-windows-copies/`. They are synthetic engineering examples, not calibrated vehicle data.

`publication-manifest-v2.json` lists SHA256/bytes for every published report artifact and locally retained capture. Publication includes the original machine receipts, historical RED/blocker receipts, synthetic native studies, selected representative screenshots manually inspected by root, all12 actual metric-disclosure images and all18 final primitive images. The remaining automated captures are retained locally, not silently claimed present in Git. One deliberately corrupted CSV has a blank final line: its exact bytes are losslessly encoded in `report/original-raw-captures.json`, with the raw file retained locally. This preserves the negative fixture without weakening the Git whitespace check. `publication.mjs` only inventories this fixed evidence selection; it does not execute the product, replay a solver, modify loop state or stage Git. The initial publication manifest is local preparation history, not the published selection.

Final browser receipts cover five scenario matrices with63 captures/159 computed checks each. Those repeated matrices are not795 independent unit tests. Manual inspection was representative section/interaction coverage, not exhaustive pixel tiling. Chromium phone/DPR/touch emulation does not establish physical iPhone/Safari support. Real zoom, screen readers, print/PDF and Lighthouse were not run.

Earlier diagnostics remain historical; only the final v4 primitives and final report matrices support the current interface verdict. The historical handoff parent typo is corrected in root-qa.md without rewriting its original evidence. Software/interface acceptance does not change `UNVALIDATED`, `not_independently_reviewed` or `not_assessed`. R9/R10 remain separate open work.

## Verified main integration

The normal merge `f26afe794b000d54954a320079ede4595b882935` was pushed and its remote SHA verified. [Merged-main acceptance](main-acceptance.json) records a fresh153/153 Python run,13 unchanged product Git blobs and588 unchanged published report artifacts. [Integration delivery](main-integration-delivery.json) records the exact merge/tree, preservation scope and normal G010 completion. Browser actions were not rerun after this source/evidence identity check. Native build/CTest/format and R9/R10 remain outside this interface handoff.
