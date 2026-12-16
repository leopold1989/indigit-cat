# 所有者待办（OWNER_ACTIONS）

先看[当前执行顺序](NEXT_STEPS.md)。RD72 的工程工作已按子单分工，无需所有者补录 EPA 车型参数或重新批准旧排期。实际采购、外部服务、发送邀请和发行仍以具体授权为准。

## 需要所有者判断的事项

| 触发条件 | 对应事项 | 尚缺什么 |
|---|---|---|
| 准备外发或演示 | O-003、O-007、O-008 | 确认目标环境和显示路径，核查指定候选的干净机结果、许可与实机演练。[替代参考环境](REFERENCE_ENVIRONMENT.md)记录 Windows 打包延后的条件 |
| 准备联系机构或批准预算 | O-009、O-010、O-013 | 确认发送对象、内容、用途或实际支出。历史签批不覆盖新的外部请求 |
| 重新开展实车验证 | O-004、O-005、O-012 | 需另行授权车辆身份、数据许可和独立留出用途。两款 US 2024 实车基线已于 [2026-12-02 退役](BASELINE_PARAMETERS.md) |

## 原编号与历史处理记录

<details>
<summary>展开 2026 年 10 月的逐项台账</summary>

O-004 和 O-012 关于旧车型的后续取数工作已退出当前队列。O-005 的 D3 材料只作独立历史来源。表中的“待办”“当前”和本机路径均对应登记时点，不能直接用作本轮任务或外发授权。

| # | 阶段 | 事项 | 为什么 agent 做不了 | 怎么做 | 完成后解锁 | 状态 |
|---|---|---|---|---|---|---|
| O-001 | A | 批准 `windows-build` 运行 | 原历史运行需批准；现 `gh` 已登录并可执行 | 修复 PR #3 的 push 38281671483 / PR 38281680437 已成功，53/53；旧主干失败原因是 CRLF 回放，不再等待批准或盲重跑 | 新用例 Windows CI 已确认 | 已解决（2026-10-13） |
| O-002 | A | 合并 PR #1 到 `main` | 原历史待办 | Git 历史已含合并提交 `75db0a9`，本次拉取已包含 | 阶段 A 前半部分已进入 main | 已完成（历史核对，2026-10-13） |
| O-003 | A | 参考机性能实测 | 原需参考机运行；本机现可执行 | 已各 3 次实测，原件 `build/plan-perf-20261013/`，证据 PERF-001。主显示适配器仍未独立确认；GL 区域变化另记风险 | ACCEPTANCE §3 两项已按证据更新为本机当前会话已测，独显复测限制保留 | 已完成当前会话测量（2026-10-13）；显示路径确认待办 |
| O-004 | A/B | 下载 EPA Test Car List（2024 款） | 原沙箱无法访问；本机现可访问 | 原件已保存至 `car-data/epa/test-car-list/24-testcar-2025-05.xlsx`；直链、SHA-256 与核查说明见 `docs/DATA_DOWNLOADS.md` §1、§2.1 | 解除下载阻塞；两款车仍需车型行选择、单位转换及转录核对后才能填入参数 | 已完成下载（agent，2026-10-12）；参数提取待办 |
| O-005 | B | 补齐 Argonne D3 原始时序并核准车型适用性 | 子集已落地；全量访问仍需可通过 Box/Cloudflare 的环境或数据持有人 | 2026-10-14整合main带入 `car-data/argonne-d3/raw/` 的4个Extended TXT（62005011/12/19/21）和XLSX summary；见 `docs/DATA_DOWNLOADS.md` §5。补齐On-Road/DC Fast/其余Extended，提供原件/许可/hash与独立用途划分；历史四TXT散列不符已在2026-10-15恢复记录中处理；2026-10-18只读复算D3与DrivAerNet共11项，11/11匹配。该结果仅证明与仓内清单字节一致，外部原件认证/许可与用途划分仍待核准 | D3为2020双电机长续航，不能补US2024 RWD基线；另案建模/方法及证据卡编号；**不阻塞**第一张EPA证据卡 | 部分下载已落地；当前仓内散列匹配（2026-10-18）；全量、外部原件身份/许可及适用性仍待核准 |
| O-006 | B | 下载 EPA 城市/公路循环工况 | 原沙箱无法访问；本机现可访问 | UDDS/HWFET 与备用 FTP/US06、两份换挡参考均已保存至 `car-data/epa/cycles/`，原名与原始字节不变；SHA-256 与结构统计见 `docs/DATA_DOWNLOADS.md` §2.1 | 解除循环下载阻塞；REQ-003 A5 独立核对与证据卡方法复核仍待办 | 已完成下载（agent，2026-10-12） |
| O-007 | C | 在干净 Windows 机器上验证内测包 | 当前开发机不能代表无SDK干净机器；本轮无可用VM/Sandbox入口 | 按 `docs/evidence/status-change-drafts/BETA-PKG-001.md` §6交接：精确候选 `build/next-cycle-20261014/package/DigitalVehicle-0.1.0-Windows.zip`（`VEHICLE_INTERNAL_ORIGINAL_BODY=OFF`，16,789,901 bytes，SHA-256 `145F8C4EA6DBC27D4B4579F269221D59EC2BF7B3EB7387BB7F3FC01AFE6B71A2`，构建 `7be8226`）及包外D1/D2夹具，在未装Qt/MinGW/Python的Windows 10/11 x64执行已列命令和GUI步骤；回传系统/显卡、完整输出/退出码、CSV/manifest、截图及失败记录。该ZIP不代表后续轮胎交付或当前HEAD；许可未齐，内部交接不得作为外发批准 | 实际证据核准后才处理REQ-009 A3/A4；干净机与逐依赖license/notice审查均关闭前不外发 | 具体操作交接已具备；干净机验证暂缓至外发前（2026-10-15 用户决定：开发阶段仅需本地构建），许可审查仍待办 |
| O-008 | C | 参考机全流程演练 + 备用录屏 | 需要真实显示器与人工讲解 | 在参考机上按 `docs/beta/DEMO_SCRIPT.md` 完整走一遍（同时完成 O-003），录制 15 分钟备用录屏（只用中性车身） | 客户演示可用 | 待办 |
| O-009 | C | 确定 1–3 家内测机构并发出邀请 | agent 无法联系客户 | 填写 `docs/beta/OUTREACH.md` §2 联系清单，用 §3 邮件草稿发出；签署前请专业人员审阅 `docs/beta/BETA_AGREEMENT.md` | 阶段 C 门槛（至少一所机构试用并有结构化反馈）开始计数 | 待办 |
| O-010 | C/E | 审阅已有商业计划书、推广稿与战略提案 | 战略/商业文件由所有者审核（AGENTS.md） | 审阅 [商业计划书](business/BUSINESS_PLAN.md)、[推广稿](business/PROMOTION_AND_VC_OUTREACH.md) 与 [现行战略](STRATEGY.md)；ALIGNMENT 保留为早期对齐底稿，意见按既有审核渠道记录 | 计划书与产品对齐定稿 | 待办 |
| O-011 | D | 下载 DrivAerNet++ 气动系数与迎风面积 CSV | ~~沙箱与本机 Dropbox 不可达~~ 已解决：本机系统代理 `127.0.0.1:10808` 可达 | 已落地 6 文件到 `car-data/drivaernet/`（2026-10-13，agent 经本机代理）：`DrivAerNetPlusPlus_CarDesign_Areas.csv`、`DrivAerNetPlusPlus_Cd_8k_Updated.csv`、`DrivAerNet_ParametricData.csv` + train/val/test splits；`Drag_8k` 旧直链无 `st=` 签名返回 HTML 页，已弃用（系数列由 ParametricData 覆盖）；详表见 `docs/DATA_DOWNLOADS.md` §7 | 数据核实完成：表头已实测（Areas `Car Design,Frontal Area (m2)`）；**不直接生成**合规 `aeromap-1` 样本（三轴契约缺口见 `docs/requirements/REQ-008.md` 开放问题 3） | 已下载（agent 2026-10-13）；转换/核准待 REQ-008 流程 |
| O-012 | B/D | BMW候选标量准确车型/原件核准 | 当前未归档且US2024身份未核准；仅agent尝试失败或需认证时才请所有者 | 先由agent尝试获取DATA_DOWNLOADS §4.1 PDF并逐字段核准；必要人工归档只取公开标量，不厂商CAD | 不自动解锁官方入参，真实适用身份/许可仍须证据 | 未核准；不是立即需要用户下载 |
| O-013 | 本轮证据交付（2026-10-15） | ~~PR 合并决定~~：已完成（PR #13=`ee1da6d`、PR #15=`b2421d2`）；~~灰名单 G1–G14 逐项签批~~：已完成（2026-10-15 用户全项同意委派判断）；~~G8/G11/G13 文本签批~~：已完成；~~PRD-REV-002 试点定义签批~~：已完成；剩余（暂缓）：干净机验收（开发阶段本地构建即可，外发前再补）；外部请求实际发送授权＝所有者；实际预算支出（采购/测量/外部服务）＝所有者 | 干净机环境及访问权限由所有者提供或批准；发送外部请求与花钱需单独授权 | 按 `docs/evidence/status-change-drafts/LICENSE-LEDGER-001.md` O-007 交接提供无 SDK Windows 环境/权限；[OUTBOX-001](evidence/status-change-drafts/OUTBOX-001.md) 已登记2026-10-15两封数据请求SENT（本次未访问邮箱验证），当前按记录待回复；其他后续外部请求仍按具体授权执行；执行需预算的测量/采购前给出报价并获批准 | 仅解锁明确授权项的后续执行；干净机实测、许可与科学门槛仍分别核验，不因签批或合并宣称通过 | 签批与合并已完成（2026-10-15）；两封数据请求已登记发送、未登记回复；干净机 NOT-RUN，任务 6 已解锁待排期；冻结门槛不变 |

</details>
