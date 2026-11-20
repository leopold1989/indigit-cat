# #39 回执核对与 #40 释放判断

核对时间：2026-11-17 07:12 UTC（本地 2026-11-16）。总设计师仅读取 GitHub、执行会话、原始证据并维护文档；本轮未执行产品测试、修改产品、派发会话或写入 GitHub。

## 结论

H02 的最终候选 macOS 工程验收证据已核对，原“最终版本缺完整 R39”缺口关闭。H03 仍待完成独立把关安排、按用户 Windows 延期决定补充复核，以及指定候选合并批准；PR49 仍 Draft、未合并，M39 尚不存在。H04/#40 仅准备交接，不释放执行。科学状态保持 EXCLUDED。

## 来源和版本

- [GitHub 新回执](https://github.com/leopold1989/indigit-cat/issues/39#issuecomment-6940984514)，JUnit SHA256 与本地原件一致。
- [PR49](https://github.com/leopold1989/indigit-cat/pull/49)：open、draft=true、merged=false，head `a9fee066b64118934bfd9abca0d6e6047cba0401`。
- 当前远端 main `4665a319b7f1d568a4cd339297456aab1428f29f`；PR 报告 base `c192e6ec07e956f601236f6691958c90b2a3360a`。执行回执与 Hy4 报告确认二者仅差五个气动资料文件，产品/测试净差异为空。
- `9d8ccd931348e3fd1c8fe584f18a18752105d936` 为 GitHub 合成预览，不是实际合入 M39。
- [#40](https://github.com/leopold1989/indigit-cat/issues/40) 当前 open、0 评论，正文仍要求 #39 经用户批准合并后，由不同于 CLI 实现者的会话从最新 main 认领。无已登记的 #40 认领回执。
- H02 执行会话 `01a1e805-7288-7951-91a0-d9a5a63ee384`；实测会话 `01a1e809-45dd-7a12-b97c-ae67fa298e98`。身份回执分别记录 `gpt-6.1-sol / xhigh`、`ccs-xai/grok-4.7 / xhigh`。原 PR 作者仍是 Cursor/Grok，不能因换 QA 协调者而改写作者家族。
- 原始证据入口（本地归档）、身份（本地归档）、Hy4 原审查（本地归档）。此次快照与文件校验另存 核对数据（本地归档）。

## 已核对证据及适用范围

| 项目 | 总设计师核对结果 | 范围 |
|---|---|---|
| 最终候选完整 R39 | 注册 JSON 与 JUnit 的 39 个名称完全一致；均为 run；0 failure/error/skip；CTest 退出 0 | 绑定当前 PR head 的 macOS 结果，不替代 Windows |
| JUnit 身份 | SHA256 `2052c93f39b2ba238e26eeb22c4a99ea2b434a7f72c80b0bd82147a13c7d3fdb` | 与线上新回执相同 |
| 长项保留 | integration_refinement 注册 RUN_SERIAL=true、TIMEOUT=3600；回执实耗 1512.57 s | 不删长项、不放宽超时 |
| 构建、格式、重放 | 保存的 build、format-check、R39、新联合/主线机械重放退出码均为 0；重放日志记录差值 0、门 1e-6 | 读取已有命令与产物，没有重跑 |
| 二进制与联合产物 | 候选/主线二进制重算 SHA256 与身份回执一致；联合 CSV hash、字节数及会话规范字节 hash 与 manifest 一致 | 防止版本/产物混配 |
| 四组合、拒绝、失败保护 | R39、QA 矩阵与 Hy4 原审查互相对应；联合记录有 SOC/温度变化、64 接受/1 拒绝观测 | 本轮不重新执行、不把该计数设为固定门 |
| 科学验收 | 联合 manifest 仍 EXCLUDED | 1%/2%/1e-6 不变；0.1% 温度门未批准 |

## 后续用户决定与审查口径

在执行会话读取到两条实际用户指令：先授权 Hy4 复核并发布 #39 回执，要求“PR 保持 Draft……不合并、不启动 #40”；后在 turn `01a1e852-f16c-71d3-8917-18cbba5d8146` 明确：**“暂时不考虑windows ci失败原因，后续我会在windows机器构建”**。后一条已纳入当前排程：Windows 为 `DEFERRED_BY_OWNER / NOT_VERIFIED`，不安排 CI 根因排查或重跑。它不等于 Windows 已通过，也不等于指定 SHA 的合并批准。

[Windows #433](https://github.com/leopold1989/indigit-cat/actions/runs/43823600843/job/133152087612) 历史状态仍 failure；同 head，API 返回 steps=[]、日志 BlobNotFound。此次读取 check-run/annotations 端点被连接器路径限制拒绝，不能由此推断 CI 原因。在读到用户延期决定后停止追查。

Hy4 审查会话 `01a1e837-edba-7203-8f40-0c68ccdacb51` 已结束，原结论 REJECT：A–E 和 macOS F 通过，唯一产品就绪阻断为原因未明的 Windows CI。派发字段是 `ccs-opencode/hy4 / high`，母会话报告运行记录已核实；审查文档本身的 runtime 字段仍 unknown，后续 sidecar 应补齐对应运行证据引用。原 REJECT 保留，不能由总设计师改写成 APPROVE；H03 应请审查者按 Windows 延期的新范围补充结论，不要求重跑未变候选的整套 Mac 测试。

D1 仍未解决：已有 Grok 分会话复核不满足项目把关1的跨家族要求；单次授权 Hy4 不能自动计算成两道把关。D2 未取得对该 head 的合并批准。

## 固定温度身份缺口：F39-TEMP-ID

已核对两份原始 JSON 仅 `/batteryTemperatureK` 为 290/310 不同；两者原始输入 hash 和 CSV hash 与各自 manifest 一致且彼此不同，规范会话字节重算均正确，但 `configuration_sha256` 相同。这是有效物理输入未被完整纳入会话身份的问题，影响只按该 hash 区分实验的消费者，不是 SHA256 算法发生随机碰撞。

执行与 Hy4 报告定位到既有 `JointSolver::freezeIdentity`，并确认 PR49 未改相关应用层源码。Hy4 定级 MEDIUM、认为不违反本次 A–F，不阻当前 #39 工程合入，建议另行兼容修复；该判断不等于缺陷已修复。

总设计师建议单列兼容性任务：明确哪些有效输入必须进入身份、固定温度与热模块模式边界、旧 manifest/快照/重放兼容策略；用 290/310 成对输入及原始输入篡改拒绝证据验收。未经新任务授权，不把此修复塞进 #39 或 #40 的只读产品范围。#40 必须保留它为已知缺口，区分 CLI 原始输入绑定与规范会话身份；不能用“两个 hash 相同”为正确期望使测试全绿。是否随 #39 一并阻断，待所有者采纳/调整 Hy4 的分拆建议。

另记录一项文档不一致：原 H02-manual-qa 将固定温度探针列为 C failed，而摘要 C PASS。Hy4 已明确将其归为范围外 finding；本核对采用该有界口径，执行者应通过追加说明对齐，保留原始失败探针和历史报告。

## 下一步和释放条件

1. H02 不返工、不无因重跑：当前版本本地证据已接受；H01 只确认了 #39 所用版本/环境/工作树，不能推定其他并行任务的占用已统一清查。
2. H03 准备审查补充：D1 独立把关1安排、Hy4 对 Windows 延期后的范围结论、F39-TEMP-ID 分拆处置、文档口径与模型 sidecar。Windows 本机验证由用户后续提供。
3. 审查材料齐备后再提交指定 head 的 D2 批准请求；批准不预置。若候选/目标 main 变更，先评估证据失效范围，由执行者补所需测试。
4. 获准实际合入并交付 M39、最新 main 包含关系和文件占用交接后，才释放 H04。#40 的独立验证不等于独立终审。

可转交任务详情见 [H03 后续与 #40 条件交接](../plans/issue39-h03-and-issue40-handoff-20261116.md)。
