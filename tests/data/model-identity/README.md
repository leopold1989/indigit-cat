# Task 2 身份夹具（REQ-035 / DES-030）

`c939731/` 是在本轮生产代码编辑前，由 task1 已构建的真实 CLI 生成的原始
CSV、manifest、输入和回执。`receipt.json` 记录命令、退出码、原始文件字节数 /
SHA256、源码 SHA 和二进制 SHA256；生成后所有七组记录均用该旧二进制成功回放。
这些文件不得随 current 常量更新或重标。原件同时保留在
`.omo/evidence/component-dynamics/c939731/run-01/task-2/prechange/`。

当前任务没有改变物理。集中合同位于 `include/vehicle/model_identity.hpp`，全部
旧基线仍应接受。测试只在独占临时目录复制 manifest 并重定位输入路径，原始身份、
CSV 与源字节不变。`identity.mixed_contract` 验证全部真实基线的零差回放；
`identity.unchanged_legacy` 验证两条 legacy 及旧可选字段缺省兼容。

`identity.unsupported_version` 的反例是明确标注的变异副本，不是历史导出。
已查仓库历史：manifest 导出从 `dd34fd9` 的 extended v0.4 开始；v0.3 CSV
存在于更早源码，但没有对应历史 manifest 导出器。真实“不支持旧物理版本”的完整
manifest/CSV 原件仍缺失，不能把当前 v0.4 原件改标签后冒充。后续任务 3 实际改变
算法并升级身份时，本目录的 extended/grade/mapped/dynamic 原件才成为真实旧版本
拒绝回归；未变 legacy 继续接受。每个后续任务还需封存其修改前的有效版本。

每个构建只接受实际实现的完整组合。按 DES-030，任务 2 的 E/G/A/D 为 4/1/1/1，
任务 3–6 各自实施时同步更新 schema 后缀、model version、integrator 语义标签；
dynamic 另更新 backend version 和 integration identity。不能预先接受未来里程碑。
manifest 容器 1/2/3 独立于物理版本。报告仍仅支持 manifest1/2；component 尚未实现，
不能借 dynamic3 或任何已有 schema 进入回放。身份错误采用 `UnsupportedModelVersion`、
`MixedIdentityContract`、`SourceIdentityMismatch`，不使用数值容差。

能力边界保持不变，以下为实现限制，不是科学验收：

| 路径 | 固定质量 | 轮端机械 | DC-link→EDU | SOC / 真实再生 | 燃油化学闭合 |
|---|---|---|---|---|---|
| legacy / extended | 支持，assumed | 支持，各自原有简化合同 | 缺失 | 缺失 | 缺失 |
| dynamic 固定后驱平路 | 支持，燃油库存变化不改变车重 | 支持，逐阶段端口 / 燃油率 | 不适用（燃油路径） | 不适用（燃油路径） | 缺失 |
| component | 尚未实现 | 尚未实现 | 尚未实现 | 尚未实现 | 尚未实现 |

所有原件为 assumed / estimated 合成数学配置，科学状态保持 unvalidated。
CTest 或同二进制回放不构成整车验证。任务 3–6 的物理修复不属于本次改动。
