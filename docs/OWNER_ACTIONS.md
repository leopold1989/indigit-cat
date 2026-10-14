# 所有者待办（OWNER_ACTIONS）

本文件只列出 agent **因权限或物理条件无法完成**、必须由仓库所有者亲自处理的事项。agent 每完成一个阶段就追加；所有者处理后把状态改为"已完成"并写日期（或告诉 agent 代改）。
其他所有决策由 agent 做出（见 `docs/STRATEGY.md` §5）。

| # | 阶段 | 事项 | 为什么 agent 做不了 | 怎么做 | 完成后解锁 | 状态 |
|---|---|---|---|---|---|---|
| O-001 | A | 批准 `windows-build` 运行 | 原历史运行需批准；现 `gh` 已登录并可执行 | 修复 PR #3 的 push 38281671483 / PR 38281680437 已成功，53/53；旧主干失败原因是 CRLF 回放，不再等待批准或盲重跑 | 新用例 Windows CI 已确认 | 已解决（2026-10-13） |
| O-002 | A | 合并 PR #1 到 `main` | 原历史待办 | Git 历史已含合并提交 `75db0a9`，本次拉取已包含 | 阶段 A 前半部分已进入 main | 已完成（历史核对，2026-10-13） |
| O-003 | A | 参考机性能实测 | 原需参考机运行；本机现可执行 | 已各 3 次实测，原件 `build/plan-perf-20261013/`，证据 PERF-001。主显示适配器仍未独立确认；GL 区域变化另记风险 | ACCEPTANCE §3 两项已按证据更新为本机当前会话已测，独显复测限制保留 | 已完成当前会话测量（2026-10-13）；显示路径确认待办 |
| O-004 | A/B | 下载 EPA Test Car List（2024 款） | 原沙箱无法访问；本机现可访问 | 原件已保存至 `car-data/epa/test-car-list/24-testcar-2025-05.xlsx`；直链、SHA-256 与核查说明见 `docs/DATA_DOWNLOADS.md` §1、§2.1 | 解除下载阻塞；两款车仍需车型行选择、单位转换及转录核对后才能填入参数 | 已完成下载（agent，2026-10-12）；参数提取待办 |
| O-005 | B | 下载 Argonne D3 原始时序（与 RWD 基线匹配的 Model 3，若有） | 页面为 Box 嵌入且有 Cloudflare 校验 | 浏览器打开 https://www.anl.gov/taps/d3-2020-tesla-model-3 （curl 访问 403，须人工浏览器），从页面的数据链接下载原始时序，放到 `car-data/argonne-d3/raw/` | 第三张证据卡（双电机长续航，需先建前电机模型，与第一/二卡并行推进）；**不阻塞**第一张证据卡 | 待办 |
| O-006 | B | 下载 EPA 城市/公路循环工况 | 原沙箱无法访问；本机现可访问 | UDDS/HWFET 与备用 FTP/US06、两份换挡参考均已保存至 `car-data/epa/cycles/`，原名与原始字节不变；SHA-256 与结构统计见 `docs/DATA_DOWNLOADS.md` §2.1 | 解除循环下载阻塞；REQ-003 A5 独立核对与证据卡方法复核仍待办 | 已完成下载（agent，2026-10-12） |
| O-007 | C | 在干净 Windows 机器上验证内测包 | 当前开发机不能代表无SDK干净机器 | 在一台未装 Qt/MinGW/Python 的 Windows 10/11（或新建虚拟机）上解压 `DigitalVehicle-*-win64.zip`（对外包必须以 `-DVEHICLE_INTERNAL_ORIGINAL_BODY=OFF` 构建后执行 `cpack -G ZIP`；包名带 `-INTERNAL-not-for-distribution` 的不得外发），按 `docs/beta/QUICKSTART.md` 第 1–4 节执行，把结果（能否启动、`--replay` 输出）发给 agent | REQ-009 A3/A4关闭；许可审查与干净机器验证前不外发 | 待办 |
| O-008 | C | 参考机全流程演练 + 备用录屏 | 需要真实显示器与人工讲解 | 在参考机上按 `docs/beta/DEMO_SCRIPT.md` 完整走一遍（同时完成 O-003），录制 15 分钟备用录屏（只用中性车身） | 客户演示可用 | 待办 |
| O-009 | C | 确定 1–3 家内测机构并发出邀请 | agent 无法联系客户 | 填写 `docs/beta/OUTREACH.md` §2 联系清单，用 §3 邮件草稿发出；签署前请专业人员审阅 `docs/beta/BETA_AGREEMENT.md` | 阶段 C 门槛（至少一所机构试用并有结构化反馈）开始计数 | 待办 |
| O-010 | C/E | 审阅商业计划书对齐表；如有现成计划书放入 `docs/business/` | 战略/商业文件由所有者审核（AGENTS.md） | 审阅 `docs/business/ALIGNMENT.md` 与 `docs/STRATEGY.md` v0.2，意见写在 PR 评论 | 计划书与产品对齐定稿 | 待办 |
| O-011 | D | 下载 DrivAerNet++ 气动系数与迎风面积 CSV | ~~沙箱与本机 Dropbox 不可达~~ 已解决：本机系统代理 `127.0.0.1:10808` 可达 | 已落地 6 文件到 `car-data/drivaernet/`（2026-10-13，agent 经本机代理）：`DrivAerNetPlusPlus_CarDesign_Areas.csv`、`DrivAerNetPlusPlus_Cd_8k_Updated.csv`、`DrivAerNet_ParametricData.csv` + train/val/test splits；`Drag_8k` 旧直链无 `st=` 签名返回 HTML 页，已弃用（系数列由 ParametricData 覆盖）；详表见 `docs/DATA_DOWNLOADS.md` §7 | 数据核实完成：表头已实测（Areas `Car Design,Frontal Area (m2)`）；**不直接生成**合规 `aeromap-1` 样本（三轴契约缺口见 `docs/requirements/REQ-008.md` 开放问题 3） | 已下载（agent 2026-10-13）；转换/核准待 REQ-008 流程 |
| O-012 | B/D | BMW候选标量准确车型/原件核准 | 当前未归档且US2024身份未核准；仅agent尝试失败或需认证时才请所有者 | 先由agent尝试获取DATA_DOWNLOADS §4.1 PDF并逐字段核准；必要人工归档只取公开标量，不厂商CAD | 不自动解锁官方入参，真实适用身份/许可仍须证据 | 未核准；不是立即需要用户下载 |
