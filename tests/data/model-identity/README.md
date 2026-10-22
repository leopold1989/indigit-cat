# Task 2 身份夹具（REQ-035 / DES-030）

以下记录任务 2 交付时的历史事实；任务 3 当前行为见末段。

`c939731/` 是在本轮生产代码编辑前，由 task1 已构建的真实 CLI 生成的原始
CSV、manifest、输入和回执。`receipt.json` 记录命令、退出码、原始文件字节数 /
SHA256、源码 SHA 和二进制 SHA256；生成后所有七组记录均用该旧二进制成功回放。
这些文件不得随 current 常量更新或重标。原件同时保留在
`.omo/evidence/component-dynamics/c939731/run-01/task-2/prechange/`。

任务 2 当时没有改变物理。集中合同位于 `include/vehicle/model_identity.hpp`，任务 2 时全部
旧基线接受。测试只在独占临时目录复制 manifest 并重定位输入路径，原始身份、
CSV 与源字节不变。`identity.mixed_contract` 验证全部真实基线的零差回放；
`identity.unchanged_legacy` 验证两条 legacy 及旧可选字段缺省兼容。

`identity.unsupported_version` 的反例是明确标注的变异副本，不是历史导出。
已查仓库历史：manifest 导出从 `dd34fd9` 的 extended v0.4 开始；v0.3 CSV
存在于更早源码，但没有对应历史 manifest 导出器。任务 2 时真实“不支持旧物理版本”的完整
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


任务 3 实际改变算法后，E/G/A/D 更新为 5/2/2/2，并追加
`;load=contact_root_v1`。本目录所有原件、标签、receipt 均保持不变。
`identity.unsupported_version` 直接使用 genuine extended/grade/mapped/dynamic
原件验证 UnsupportedModelVersion；`identity.mixed_contract` 改为先用生产路径
生成新 CSV+manifest，再逐字段制造混合合同。legacy 两原件继续零差回放。
任务 3 的独立新证据位于 `.omo/evidence/component-dynamics/f9bd040/run-01/task-3/`，
没有搬用旧成功记录；本目录不构成物理科学验证。


任务 4 实际增加全生命周期严格正轮载后，E/G/A/D 为 6/3/3/3，并再追加
`;contact=strict_positive_v1`。本目录 c939731 原件仍不可修改；任务 4 修改前，
834e8db 的真实七组旧 CSV/manifest/输入及旧二进制回执另封存于
`.omo/evidence/component-dynamics/834e8db/run-01/task-4/prechange/`。
它们分别代表任务 3 的 5/2/2/2，不允许重新标成任务 4 导出。legacy 继续兼容。

任务5实施端点 ay 与实际区间 CG 输入一致性后，E/G/A/D 为 7/4/4/4，再追加
`;ay=force_endpoint_v1`。任务4的真实 6/3/3/3 七组修改前导出保存在
`.omo/evidence/component-dynamics/ec7aae8/run-01/task-5/prechange/`；本目录及所有
历史原件不重标。当前重算明确拒绝旧受影响合同，legacy 仍保持兼容。

任务6可表示终段实际积分后，当前 E/G/A/D 为 8/5/5/5，完整合同再追加
`;terminal=representable_v1`。0608e82 的真实七组 CSV/manifest、输入、旧二进制及回执
保存在 `.omo/evidence/component-dynamics/0608e82/run-01/task-6/prechange/`。
本目录历史原件不变；直接 CLI QA 用新候选拒绝五条受影响旧记录、零差复算两条 legacy。
