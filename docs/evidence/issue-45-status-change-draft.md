# issue-45 状态变更草案

| 字段 | 内容 |
|---|---|
| 日期 | 2026-11-16 |
| 依据 | `docs/evidence/issue-45-parameter-source-matrix.md` |
| 源码 | main `c192e6ec07e956f601236f6691958c90b2a3360a` 上的只读盘点 |
| 建议 | **不修改**中央状态文档。本文件不是落盘后的状态 |
| 科学验收 | 保持 **EXCLUDED** |
| 独立复核 | 未做 |

中央状态写回仍由指定负责人串行处理。本草案不编辑 `docs/ACCEPTANCE_CONDITIONS.md`、`docs/PHYSICS_AERO_STATUS.md`、`docs/PRD.md` 或计划复选框。

| 文档与行 | 当前含义（本轮只读） | 建议状态 | 依据 |
|---|---|---|---|
| `ACCEPTANCE_CONDITIONS.md` §4 整车验证 | 阻塞，需授权参考数据 | 保持阻塞 | 质量、CdA、轮胎、滑行阻力仍缺失；求解器使用 assumed 值 |
| 同节 CFD 验证 | 阻塞，待网格研究 | 保持阻塞 | 完整风洞包、DrivAerML `run_1`、req033 原件未在本轮可用；历史末两级约 7.07% 不满足 2% 门；`map_eligible=false` |
| 同节横向 “`lateral.*` 6 项已通过” | 历史语句，参数为假设值 | 暂不改字 | 本轮 `ctest -N` 注册 15 个 `lateral.` 名，且测试 NOT_RUN。改字会碰到中央状态，需另一次串行写回，不能由本卡直接落盘 |
| 同节 1% 细化、0.1% 能量、2% CFD | 冻结 | 不改门槛 | 0.1% 温度门仍未批准，不新增 |
| `PHYSICS_AERO_STATUS.md` 与 DES-036 质量行 | 真实地图未准入 | 不改 | #42 待定。假定夹具不是气动验证 |
| `BASELINE_PARAMETERS.md` §1–§6 | 已填 EPA 标签，工程参数缺失，未接入动力学 | 保持这些结论 | 本轮只追加 §7 盘点指针，不填 `missing` |
| #39 CLI 电池/热/联合积分 | 库有模型，当前 `prototypeSession` 未填可选槽 | 待定，不标完成 | 等 #39 的实际补丁 |
| #42 阶段气动 CLI | 夹具接口在，真实数据 blocked | 待定 | 等 #42 |
| #43 受限再生联合链路 | 当前 CLI 夹具 `allowDcReturn=false`，且未接电池存量 | 待定 | 等 #43 |

不建议因本卡打开新的 REQ 或 DES。任意拓扑多体、瞬态或六分量轮胎、多节点热管理、物理差速器和换挡控制若要开发，先另立带验收条件的 REQ/DES 并单列预算。在那之前，它们只留在 issue-45 矩阵的缺口里。

本草案不构成 twin-validation-pm 已签发的证据，也不构成对外精度表述。
