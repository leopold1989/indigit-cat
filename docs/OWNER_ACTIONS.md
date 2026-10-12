# 所有者待办（OWNER_ACTIONS）

本文件只列出 agent **因权限或物理条件无法完成**、必须由仓库所有者亲自处理的事项。agent 每完成一个阶段就追加；所有者处理后把状态改为"已完成"并写日期（或告诉 agent 代改）。
其他所有决策由 agent 做出（见 `docs/STRATEGY.md` §5）。

| # | 阶段 | 事项 | 为什么 agent 做不了 | 怎么做 | 完成后解锁 | 状态 |
|---|---|---|---|---|---|---|
| O-001 | A | 批准 `windows-build` 运行 | Copilot 推送触发的运行为 `action_required`，需所有者批准 | GitHub → Actions → windows-build → 待批准的运行 → Approve and run | Windows 45/45 在 CI 上确认 | 待办 |
| O-002 | A | 合并 PR #1 到 `main` | agent 只能推送工作分支 | O-001 变绿后，在 PR #1 点 Merge | 阶段 A 前半部分进入 main | 待办 |
| O-003 | A | 参考机性能实测 | 需要在参考机（真实显示器/GPU）上运行 | 在 `V:\` 下按 `docs/NEXT_STEPS.md` §2.1 的命令各运行 3 次，把输出目录（CSV/报告）提交或发给 agent | `ACCEPTANCE_CONDITIONS.md` §3 两项改为"已测" | 待办 |
| O-004 | A/B | 下载 EPA Test Car List（2024 款） | 沙箱无法访问 epa.gov | 直接下载 https://www.epa.gov/sites/default/files/2024-05/2024_test_car_list_data.xlsx （链接来自搜索结果，agent 未能直接访问核实；若失效，到 https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy 页面找 "2024" 的 Test Car List 文件），放到 `car-data/epa/test-car-list/`，保持原文件名 | 两款基线车的试验质量与滑行阻力系数 A/B/C 可作为 `official_spec` 入库 | 待办 |
| O-005 | B | 下载 Argonne D3 原始时序（与 RWD 基线匹配的 Model 3，若有） | 页面为 Box 嵌入且有 Cloudflare 校验 | 打开 https://www.anl.gov/taps/d3-2020-tesla-model-3 ，从页面的数据链接下载原始时序，放到 `car-data/argonne-d3/raw/` | 第二张证据卡（双电机长续航，需先建前电机模型）；**不阻塞**第一张证据卡 | 待办 |
| O-006 | B | 下载 EPA 城市/公路循环工况 | 沙箱无法访问 epa.gov | 下载 https://www.epa.gov/sites/default/files/2015-08/uddscol.txt 与 https://www.epa.gov/sites/default/files/2015-08/hwycol.txt （来自搜索结果，未直接核实；若失效，到 https://www.epa.gov/vehicle-and-fuel-emissions-testing/dynamometer-drive-schedules 页面下载 UDDS 和 HWFET 的 txt 版本），放到 `car-data/epa/cycles/`，保持原文件名 | REQ-003 能用真实工况算轮端循环能量；与 O-004 合起来可出第一张证据卡 | 待办 |
| O-007 | C | 在干净 Windows 机器上验证内测包 | 沙箱没有 Windows | 在一台未装 Qt/MinGW/Python 的 Windows 10/11（或新建虚拟机）上解压 `DigitalVehicle-*-win64.zip`（对外包必须以 `-DVEHICLE_INTERNAL_ORIGINAL_BODY=OFF` 构建后执行 `cpack -G ZIP`；包名带 `-INTERNAL-not-for-distribution` 的不得外发），按 `docs/beta/QUICKSTART.md` 第 1–4 节执行，把结果（能否启动、`--replay` 输出）发给 agent | REQ-004 A3/A4 关闭；可以发内测包 | 待办 |
| O-008 | C | 参考机全流程演练 + 备用录屏 | 需要真实显示器与人工讲解 | 在参考机上按 `docs/beta/DEMO_SCRIPT.md` 完整走一遍（同时完成 O-003），录制 15 分钟备用录屏（只用中性车身） | 客户演示可用 | 待办 |
| O-009 | C | 确定 1–3 家内测机构并发出邀请 | agent 无法联系客户 | 填写 `docs/beta/OUTREACH.md` §2 联系清单，用 §3 邮件草稿发出；签署前请专业人员审阅 `docs/beta/BETA_AGREEMENT.md` | 阶段 C 门槛（至少一所机构试用并有结构化反馈）开始计数 | 待办 |
| O-010 | C/E | 审阅商业计划书对齐表；如有现成计划书放入 `docs/business/` | 战略/商业文件由所有者审核（AGENTS.md） | 审阅 `docs/business/ALIGNMENT.md` 与 `docs/STRATEGY.md` v0.2，意见写在 PR 评论 | 计划书与产品对齐定稿 | 待办 |
