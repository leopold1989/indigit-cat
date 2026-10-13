# PRD-REV-001：新增来源等级 `simulated`（仿真/CFD）— 修订草案

> **本次合并不是本草案审批。** 保留历史提案/原话，现行PRD与代码仍采用五类来源；不得用“high/low”直接替代不确定度、数值/实验验证或真实性鉴定。任何正式修订须另行批准，不能从用户“合并分支”推导为来源体系已生效。

| 字段 | 内容 |
|---|---|
| 编号 | PRD-REV-001（修订草案 v0.1） |
| 目标文件 | `docs/PRD.md` §5.1.1（冻结文件，**未经所有者批准不得落盘**） |
| 需求来源 | 用户 2026-10-13 原话："同时要estimated和simulated 等级分别为low high"（对应 `docs/requirements/REQ-008.md` 开放问题 1） |
| 状态 | **草案，待所有者审批**；批准后由 vehicle-lead 落盘；代码侧同步 `src/aero.cpp` 的 `isKnownProvenance` |
| 红线自查 | 不修改任何冻结门槛数值；仅扩展来源等级枚举（五级 → 六级） |

## 1. 背景与动机

- 现行枚举（`docs/PRD.md` §5.1.1）：`official_spec` / `measured` / `calibrated` / `estimated` / `assumed`。
- REQ-008（DrivAerNet++ CFD 数据导入）需登记公开 CFD 结果。已发表的 RANS 基准数据集质量高于 `estimated`（无仿真依据的估计）、低于 `measured`/`calibrated`，现行枚举无处安放——误标 `estimated` 丢信息，或阻塞。
- 用户决议（2026-10-13）：`estimated`（低置信）与 `simulated`（高置信）并存。

## 2. 拟新增内容

PRD §5.1.1 枚举五级 → 六级，在 `calibrated` 与 `estimated` 之间插入 `simulated`：

> `simulated`（仿真）：来自结构化仿真/CFD 的结果（如经求解器设置、网格、边界条件、验证与确认说明的公开基准数据集）。置信高于 `estimated`，低于 `calibrated`/`measured`。单独不得作为对外验证依据（对外精度表述仍须 twin-validation-pm 证据卡）。

## 3. 与现有条款的关系（不修改清单）

- §5.1.1 五级原文句落盘时同步扩展；落盘前 REQ-008 A3 门槛原文引用保持五级原文不变。
- 校准/验证分离、不编造厂家数据等红线不变；`simulated` 数据同样不能既用于标定又用于验证。
- 代码影响：`src/aero.cpp` `isKnownProvenance` 需接受新枚举（实现期任务，不属本草案落盘范围）。

## 4. 风险与边界

1. 表述风险：`simulated` 高置信 ≠ 验证。缓解：对外精度表述仍须证据卡；REQ-008 已声明不认领气动/整车验证。
2. 置信分级口径：`estimated`=low / `simulated`=high 为用户口径；具体数据按来源文档质量判定，判定理由写入证据卡。

## 5. 审批流

1. 所有者批准/驳回（驳回理由存档，草案标"已否决"）。
2. 批准 → vehicle-lead 落盘 `docs/PRD.md` §5.1.1（单独提交，注明 PRD-REV-001）+ cpp-implementer 同步 `isKnownProvenance`。
3. REQ-008 引用本草案；落盘后 REQ-008 来源等级由"拟用"转"生效"。
