# EXEC-REV-016 独立 failure 准入源码复核

## 范围和身份

显式 case 的 context/packet、grant、Python argv、Node 场景一致性；外层单次启动器；执行根签发器；相关测试。未修改物理、产品 UI、冻结预算或 run16 历史原件。实际 diff/status（含未跟踪文件内容和 runtime issuer 差异）保存在本会话 `exec-rev-016-r1.diff/status`、`exec-rev-016-r2.diff/status`。

源码评审均为 `simulation-reviewer`、`gpt-6.1-sol`、high。用户允许自主选择复核模型；这些是同家族源码复核，**未经独立复核**，不关闭最终科学或跨家族门禁。

## R1：REQUEST_CHANGES

agent `18c92af5-240f-4294-bf99-0b1c81439d93`：

- P1：一次用户授权可以跨 phase 重复兑换 grant/lease。处置：按稳定 `authorizationId` 原子领取永久 issuance marker，绑定 case、candidate、唯一 phase；重签或领取后中断均不释放、不自动重试。
- P2：launcher/运行时 issuer 未纳入受审源码字节核验。处置：签发前强制核对原三适配器、launcher、runtime issuer 的受审 LF-normalized SHA256 与 candidate，五项身份纳入 review snapshot。
- 其余有界核对未发现正常入口跨 case 落入 happy、覆盖旧 grant 的路径；7 application / 9 admission / 16 worker、9 下载、533 槽位在静态上可成立，不证明实际 failure 资源消耗。

原 R1 为同步 agent，后续 `write_agent` 被工具拒绝（仅支持 background agent）；未切换模型或回退。R2 使用相同获准模型，仅复核上述两项修正，不重复全量评审。

## R2：APPROVE_TWO_FIXES

确认 marker 仅按稳定授权 ID 定位，使用排他创建，先领取后写 grant，无释放路径；确认五项受审源码身份在 gate 前强制核验并持久化。测试源码覆盖同授权跨 phase/candidate 拒绝、同 HEAD 的 launcher/issuer 变化拒绝、缺失哈希拒绝以及 CRLF 规范化。

协调者实际运行：Task15 Python **81/81**、Node 指定三套观察器/绑定回归 **39/39**，浏览器脚本与 runtime issuer 语法检查通过。评审者未重跑这些命令，未签发或启动 live 任务。

## 运行许可和剩余门禁

单次 failure 的授权询问没有取得用户明确批准；工具返回用户暂不可响应、要求自主推进。该通用指示不扩展先前明确限定为 happy 的运行许可。因此只交付准入实现和复核记录，**未签发 failure grant、未领取 live 授权 marker、未运行 failure**。执行根 issuer 要求含稳定授权 ID 的 case 专用授权记录，不能拿旧 happy 许可填充。

run16 happy 工程证据及限定视觉复核已批准，另有非阻断 P3 提示遮挡未修复。Task15 仍 open；failure 为 NOT-RUN、科学状态 `unvalidated`、**未经独立复核**。后续任务及 Task20 环境权限未被本记录放行。

## 后续实际运行（不改写上述历史 HOLD）

用户于 2026-11-05 10:10:03（UTC+8）明确授权独立 failure；以唯一授权 ID 领取新的 issuance，新 phase `current-candidate-task15-acceptance-20261105T021021Z` 在 `ffc6466d` 单次执行，10:41:15 完成。浏览器、Python、outer 全部 PASS/exit 0，清理确认，无自动重试。[原件绑定与计数](../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/task15-failure-run1.summary.json)。

协调者核对 receipts、shipping summary、failure-confirmed-state 与 cleanup；generation 1 / step 2 的 GUI 前缀在后台 generation 2 reset 后仍保留且 unknown 只读。此核对不是独立评审或全量截图人工检查。最终跨家族复核按用户决定手动启动，仍未关闭。

## 手动最终复核输入与停止条件

- 分别从 happy/failure summary 的 `artifactBindings` 取 receipt、context、grant、lease、source gate、native audit、domain coverage、download metric、original-response-verification、images 与清理原件；不以 summary 替代原始证据。原件未上传仓库，复核须在可访问执行机的环境进行。
- happy 候选 `2beca4f6` 的原有源码复核及 35 张限定视觉结论见 [happy 复核记录](task15-happy-run16-evidence-review.md)。failure 候选 `ffc6466d` 的实际 delta 应用 `git diff 2beca4f6..ffc6466d`，同时提交当前 `git status --short` 和未跟踪内容；不能只给摘要。执行根 runtime issuer 的受审哈希在 failure 的 `review/REVIEW_SNAPSHOT.json`，其源码不在仓库，本次执行身份必须一并核对。
- 复核 case/argv/packet 与一次性授权、157/376/533 逐槽证据、原始响应/下载字节、已接受前缀、真实缩放及实际像素、全部清理与无未知进程；核对 happy/failure 候选差异是否影响既有 happy 范围。不自动重复已消费运行。
- 科学与声明把关仍需要不同于设计/实现的模型家族。若不能访问原件、不能确认独立模型身份或存在阻断缺陷，返回 REQUEST_CHANGES/缺失，不把角色名称、同家族意见或 CTest 当作科学验收。P3 提示重叠须明确接受为非阻断或要求修复，不能隐去。
- 只有适用最终门禁有明确结论后才更新 Task15 整项验收；不得更改冻结科学门槛或把 `unvalidated` 改成已校准。
