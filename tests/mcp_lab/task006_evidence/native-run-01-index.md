# TASK-006 native-run-01 登记索引说明

本说明对应 `tools/mcp_lab/csv-layouts.json` 的登记变更，且不是科学验收。

- 新 `binarySha256`：`b09fb10514343625949faf37a43ff67fde84ab0b933cf3ee260ae086d823f7d4`（本候选 fresh build 的 `build/vehicle_cli.exe`，与父线程部署产物 hash 一致）。
- 旧 `binarySha256`：`a735f2825313ea1bea496e1a9dfa671b9cd5608e79dbe72e721ded9eb9d325f9`（历史登记，保留在 `native-run-01/binary.json` 的 `registeredSha256`，未删除）。
- 新 `buildEvidence`：`tests/mcp_lab/task006_evidence/native-run-01-index.json`（本目录内最小可追溯索引）。
- 索引字段：binarySha256、registeredSha256、cacheSha256、ninjaSha256、head/mergeHead/patchSha256、python、sourceFileCount=97、sourceFilesSha256（97 源码文件绑定的聚合 hash）、8 场景结果（template/rows/csvSha256/manifestSha256/nativeReplay/grade）。
- 全量原始证据位于 `experiments/mcp-lab-qa/task006-current-main/native-run-01/`（git 忽略，含 binary.json/cache/ninja/summary.json 与各命令 process/stdout/stderr 及 input-binding.json 97 源码 hash）；exe 与巨大 CSV 不入 git。
- 状态：`mcpCandidateAdmission=not_run_registration_unchanged`、`providerCalls=0`、`scientificStatus=unvalidated`；历史失败与旧证据路径保留，不作为独立验收或科学通过。
