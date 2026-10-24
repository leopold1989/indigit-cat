# CFD-BENCHMARK-CANDIDATES-001：学术 CFD/ML 基准候选登记（均非 measured 基线）

| 字段 | 内容 |
|---|---|
| 编号 / 日期 | CFD-BENCHMARK-CANDIDATES-001 / 2026-10-24（Asia/Shanghai） |
| 作者 / 授权 | twin-validation-pm（DeepSeek 家族，high；按 2026-10-24 路由声明 deepseek-v4-flash）；只读候选登记，不改模型、参数或验收状态 |
| 结论 | 本次补充未发现可新增为当前项目 measured 验证基线的数据。AhmedML / WindsorML / DrivAerStar 均登记为只读学术 CFD/ML 基准候选（provenance estimated/derived，不是独立风洞测量，不能单独证明原创车身模型精度）；DrivAerStar 的作者"风洞验证误差低于 1.04%"声明标"待独立核验"，不作为已验证精度 |
| 状态 | 未验证 / 未经独立复核（两关同族，详见第 7 节） |

## 1. 判定总览

| 来源 | 登记 | provenance | 用途边界 |
|---|---|---|---|
| DrivAerNet++ | 已登记，不重复（DATA_DOWNLOADS §7 O-011、DES-026） | estimated | CFD/估算见证数据，非独立风洞测量 |
| AhmedML | 已在 DES-026-sources §1；本卡补记候选边界 | estimated | 只读导入解析 / 字段处理 / 钝体方法对照，非整车验证 |
| WindsorML | 新登记为只读候选 | estimated | 学术 CFD/ML 基准，规模方法不作当前工程运行依赖 |
| DrivAerStar | 新登记为只读候选；作者精度声明标"待独立核验" | 作者报告，未独立核验 | 未来研究选项，不纳入当前基线 |

## 2. 各候选记录

### AhmedML

500 个 Ahmed body 变体，OpenFOAM 瞬态混合 RANS–LES，表面 / 体积场与系数数据，约 3.1 TB，CC BY-SA 4.0。数据页注明 run 500 缺少逐算例几何参数文件。几何是 Ahmed 钝体，不是整车，不能替代整车风洞验证。已在 DES-026-sources §1 以固定 revision（02688c727cdb8dc8678e28abc6bbbb7e93c5fa15）与 provenance estimated 记录；本卡补记：仅在有编号 REQ 后评估轻量子集，不全量下载，且不因规模大而升级来源等级。

### WindsorML

355 个 Windsor body 变体，GPU WMLES，约 280–300M cells/case，总量约 8 TB，CC BY-SA 4.0。目录目前 350 个边界场文件可用，最后 5 个缺少对应公开边界 VTU。适合作为学术 CFD/ML 基准候选；其规模与方法不适合作为当前工程运行依赖，也不能直接验证本项目车身。来源：NeurIPS 2024 Datasets and Benchmarks（42a59a5f35b1b3c3fd648397c88a7164）、caemldatasets.org/windsorml/。

### DrivAerStar

12,000 次 STAR-CCM+ 模拟，含发动机舱与冷却流动，作者报告风洞验证误差低于 1.04%。此精度目前仅视为作者报告，尚未独立审查方法、测量不确定度或复现。数据访问需申请且为 CC BY-NC 4.0（非商业）；数据分片约 8.7 TB 与 2.71 TB。仓库列出 Blender、STAR-CCM+、PyVista、ParaView 等依赖，项目环境未核实具备 STAR-CCM+。列为未来研究选项，不纳入当前基线。来源：drivaerstar.github.io、github.com/DrivAerStar/DrivAerStar、huggingface.co/datasets/drivaerstar000/drivaerstar。

## 3. DrivAerStar 作者精度声明（待独立核验）

作者报告的"风洞验证误差 <1.04%"未满足可宣称条件：无独立复核的方法、无测量不确定度链、无独立复现记录；且该声明对应 DrivAerStar 自身几何与风洞工况，不自动适用于本项目原创车壳或 BMW 330i / Model 3 基线。在独立核验方法、不确定度与复现前，不得引用该数字作为本项目任何精度表述；本项目对外精度仍须先有 twin-validation-pm 证据卡。

## 4. 已登记不重复

DrivAerNet++（NeurIPS 2024，8,000 设计、流场 / 表面场、>39 TB）已在 DATA_DOWNLOADS.md §7（O-011）与 DES-026 登记，本卡不重复登记。其余本轮筛查项（Loughborough DrivAer 实验、FASTSim 等）已分别由 EVD-032 与 EVD-030 覆盖。

## 5. 不能宣称项

以上候选均为 CFD/ML 派生数据，不是 measured 风洞测量，不得填入 baseline 缺项、不得充当官方或实测来源、不得验证原创车壳或基线整车。CC BY-SA 与 CC BY-NC 许可边界分别保留；无编号 REQ 前不评估下载，DrivAerStar 依赖（STAR-CCM+）未在项目环境核实前不作为运行依赖。

## 6. 状态变更建议

| 文档与行 | 当前状态 | 建议状态 | 依据 |
|---|---|---|---|
| ACCEPTANCE_CONDITIONS / PHYSICS_AERO_STATUS 各状态列 | 保持原状 | 不变 | 无新科学运行、无新 measured 参照 |

## 7. 独立性与限制

把关 1 与把关 2 均为 deepseek-v4-flash（DeepSeek 家族），两关同族，本登记结论标"未经独立复核"；deepseek-v4-pro 与 GLM 已停用，第三审计模型 disabled / reserved。本卡为只读候选登记，未运行下载 / 构建 / 测试 / 仿真命令，未提交、未推送、未外发。
