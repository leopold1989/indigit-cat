# 所有者待办（OWNER_ACTIONS）

本文件只列出 agent **因权限或物理条件无法完成**、必须由仓库所有者亲自处理的事项。agent 每完成一个阶段就追加；所有者处理后把状态改为"已完成"并写日期（或告诉 agent 代改）。
其他所有决策由 agent 做出（见 `docs/STRATEGY.md` §5）。

| # | 阶段 | 事项 | 为什么 agent 做不了 | 怎么做 | 完成后解锁 | 状态 |
|---|---|---|---|---|---|---|
| O-001 | A | 批准 `windows-build` 运行 | Copilot 推送触发的运行为 `action_required`，需所有者批准 | GitHub → Actions → windows-build → 待批准的运行 → Approve and run | Windows 45/45 在 CI 上确认 | 待办 |
| O-002 | A | 合并 PR #1 到 `main` | agent 只能推送工作分支 | O-001 变绿后，在 PR #1 点 Merge | 阶段 A 前半部分进入 main | 待办 |
| O-003 | A | 参考机性能实测 | 需要在参考机（真实显示器/GPU）上运行 | 在 `V:\` 下按 `docs/NEXT_STEPS.md` §2.1 的命令各运行 3 次，把输出目录（CSV/报告）提交或发给 agent | `ACCEPTANCE_CONDITIONS.md` §3 两项改为"已测" | 待办 |
| O-004 | A/B | 下载 EPA Test Car List（2024 款） | 沙箱无法访问 epa.gov | 直接下载 `https://www.epa.gov/system/files/documents/2025-05/24-testcar-2025-05.xlsx`（agent 2026-10-12 `curl -I` 核实 HTTP 200；若失效，到 https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy 页面找 "2024" 的 Test Car List 文件），放到 `car-data/epa/test-car-list/`，保持原文件名。直链与处理说明见 `docs/DATA_DOWNLOADS.md` §1 | 两款基线车的试验质量与滑行阻力系数 A/B/C 可作为 `official_spec` 入库 | 待办 |
| O-005 | B | 下载 Argonne D3 原始时序（与 RWD 基线匹配的 Model 3，若有） | 页面为 Box 嵌入且有 Cloudflare 校验 | 浏览器打开 https://www.anl.gov/taps/d3-2020-tesla-model-3 （curl 访问 403，须人工浏览器），从页面的数据链接下载原始时序，放到 `car-data/argonne-d3/raw/` | 第三张证据卡（双电机长续航，需先建前电机模型，与第一/二卡并行推进）；**不阻塞**第一张证据卡 | 待办 |
| O-006 | B | 下载 EPA 城市/公路循环工况 | 沙箱无法访问 epa.gov | 下载 `https://www.epa.gov/sites/default/files/2015-10/uddscol.txt` 与 `https://www.epa.gov/sites/default/files/2015-10/hwycol.txt`（agent 2026-10-12 `curl -I` 核实 HTTP 200；原名 2015-08 目录已失效；若失效，到 https://www.epa.gov/vehicle-and-fuel-emissions-testing/dynamometer-drive-schedules 页面下载 UDDS 和 HWFET 的 txt 版本。FTP/US06/换挡文件备用，同见 `docs/DATA_DOWNLOADS.md` §2），放到 `car-data/epa/cycles/`，保持原文件名 | REQ-003 能用真实工况算轮端循环能量；与 O-004 合起来可出第一张证据卡 | 待办 |
| O-011 | D | 下载 DrivAerNet++ 气动系数与迎风面积 CSV | 沙箱与本机 Dropbox 均不可达（403/超时），须在能访问 Dropbox 的机器下载（HuggingFace 本机也不可达） | 下载 `DrivAerNetPlusPlus_Drag_8k.csv`（或 `DrivAerNetPlusPlus_Cd_8k_Updated.csv`）与 `DrivAerNetPlusPlus_CarDesign_Areas.csv`（Dropbox 直链见 `docs/DATA_DOWNLOADS.md` §7），放到 `car-data/drivaernet/`，保持原文件名；只取小体积 CSV，不下 STL/VTK | 解锁数据核实与转换设计（表头/单位 → 符号映射）；**不直接生成**合规 `aeromap-1` 样本（三轴契约缺口见 `docs/requirements/REQ-008.md` 开放问题 3） | 待办 |
