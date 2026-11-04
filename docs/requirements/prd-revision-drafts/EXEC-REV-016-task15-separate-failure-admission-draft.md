# EXEC-REV-016 Task15 独立 failure 准入修订草案

- 状态：**准入实现已完成同家族源码复核，运行许可未获明确批准；未签发 failure grant、未运行 failure**。实现本身不替代单独运行授权。
- 背景：第 16 次单次 happy 在候选 `2beca4f6` 上已取得浏览器、Python 校验器和外层 supervisor 全部 PASS；Task15 尚需独立 failure 和最终复核。
- 既有运行授权与启动器限定 `happy`，不得复用 happy grant/lease 启动 failure，也不得直接把已有 grant 的 case 改名绕过核验。
- 科学状态：`unvalidated`；现有 GPT 家族复核仍为 **未经独立复核**。

## 1. 需要审议的有界增量

允许在同一 Task15 工程范围为 **一次 failure** 单独准备 source gate、context、packet、精确 argv、grant 和 ACQUIRED lease。它不是 happy 的自动后续命令；只有这份新包经核验后才能单独启动。

实施范围仅限既有 Task15 准入适配器、单次启动器和直接相关测试，不改产品或科学门槛：

1. Python 和 Node 的 live-window 校验同时支持显式登记的 happy/failure，但 grant.case、context 的 `task14_15.shipping.case`、实际 Python `--case` 和 Node 场景必须一致；缺失、错配或未登记 case 均拒绝，旧 happy 包不因此取得 failure 权限。
2. 外层启动器只从完整绑定的新 context 取 case，保留挂起创建 / OwnedJob / 唯一所有者 / marker 一次性领取 / 清理和首个非预期失败停止；不增加循环或自动重试。
3. 先静态审计 failure 路径及 application/admission/worker 数量，再冻结精确预算；沿用现有已授权时间和内存上限作为上界，不因名字叫 failure 就推断资源或更改数量可被省略。
4. 使用已有真实 UI failure 场景证明延迟旧快照、缺参数、重复 step、未确认 reset 和故障后的已接受前缀保留；原生记录、配置身份、下载及覆盖义务按实际执行分别记录。不用 fixture 通过代替真实 UI，也不自动恢复 unknown。

## 2. 验证要求

- 正例：独立 failure 包仅一次准入，实际命令与冻结 packet 完全一致。
- 拒绝例：happy grant 启动 failure、failure grant 启动 happy、case 字段/argv 不一致、旧 grant/过期窗口/已消费 marker/工具或候选变化。
- 原 happy 默认和既有拒绝测试必须保留；新增准入逻辑须完成源码复核，执行后保留完整清理和结果。
- 不覆盖第 16 次已成功的 happy 原件，不把后续代码变更后的候选冒称已在该次运行验证。

## 3. 声明边界与后续任务

本草案不签发运行权限，不使 Task15 状态变为完成，也不放行 Task20/25/26 的环境权限。只有 happy、独立 failure 和适用最终复核闭合后，才能依据任务卡判断是否进入 Task8 → 16 → 17 → 14 → 18；科学有效性仍需独立参考及正式证据门槛。

## 4. 实现与检查记录

- `task15_case` 只接受显式 happy/failure；外层从 packet 取 case 组装精确 argv；Python grant 核验后拒绝缺失、重复、错配或追加 `--case=` 的 argv；Node 另核对实际浏览器场景；原生 UI Python 入口在消费 lease/启动 Node 前拒绝传入的另一 case。
- 既有单次 marker、lease 消费、资源预算、响应原始字节与物理数值校验未放宽。新增 happy 包也必须有显式 case；旧包缺少该字段将被拒绝，不能重用，run16 历史原件不变。
- failure 源码审计：独立缺参数拒绝、held old GET、重复 singleStep、未匹配 reset ACK、缓存 GET 不能确认 reset、显式取消后保留 GUI 已确认前缀；随后共享六 specimen、两 unit 拒绝、613 cadence 观测和九下载流程。预算仍为 7 application / 9 admission、16 native worker 上界；未减少 157/376/533 覆盖义务。
- 针对性 Python 79/79、Node 39/39；这些是准入/观察器回归，不是 failure 真实运行结果。待完成实际 diff/status 源码复核和单独运行许可。

## 5. R1 复核发现及处置

`simulation-reviewer`（`gpt-6.1-sol`，high，同家族）R1 为 REQUEST_CHANGES：

- P1：同一单次授权可兑换不同 phase 的多个 grant。修复：签发前按稳定 `authorizationId` 原子领取永久 issuance marker，绑定 case、candidate 和唯一 phase；领取后中断也不释放，不自动换 phase 重试。既有 lease 单次启动保护保留；授权 marker 是额外的签发保护，不替代真实用户授权。
- P2：launcher 与 runtime issuer 未核对受审源码身份。修复：签发器在 source gate 之前强制检查原三适配器、launcher、runtime issuer 的受审 LF-normalized SHA256，纳入 review snapshot；同 HEAD 的工作区源码变化也拒绝。
- 新增无启动回归覆盖同授权跨 phase/candidate 重签拒绝、launcher/issuer 在同 HEAD 变化拒绝及缺失受审哈希拒绝。等待 R2 复核；不把 R1 请求修改写成批准。

## 6. R2 结果与许可边界

R2 为 **APPROVE_TWO_FIXES**，闭合上述两项源码阻断；最终针对性 Python 81/81、Node 39/39。完整处置及复核限制见 [源码复核记录](../../reviews/task15-failure-admission-exec-rev-016.md)。实际 failure 仍 NOT-RUN。

向用户单独申请批准本修订及一次 failure 运行，工具返回用户暂不可响应、要求自主推进，未取得明确的 case 专用许可。保留实现，不签发 live grant 或领取授权 marker；不得把通用自主推进指示或旧 happy 许可填为 failure 授权。
