# CFD 集成任务6：权属与再分发矩阵

| 字段 | 内容 |
|---|---|
| 编号 | CFD-RIGHTS-001（任务6权利矩阵） |
| 对应任务 | cfd-engineering-integration-20261024 task6 |
| 作者 | twin-validation-pm（DeepSeek 家族；声明 deepseek/deepseek-v4-flash，effort high） |
| 日期 | 2026-10-24（Asia/Shanghai） |
| 状态 | 来源许可已观察；具体可再分发制品仍按第三方范围逐项 blocked；不作法律结论 |
| 结论 | NACA0012 仓库自身观察到 CC0-1.0；这只证明仓库层面的许可声明，不自动解决 Ladson/Gregory/McCroskey 论文、实验原始数据或 PDF 的第三方权利。DrivAer 为 CC BY-NC 4.0，本地非商业研究可，再分发/商用不可；教育用途不等于商业许可。 |

本矩阵区分“观察到的许可”“项目推断”“具体制品决定”。观察不等于法律意见；没有明确许可或范围不清的制品，不进入再分发清单，也不进入科学依据清单。

## 1. 逐来源矩阵

| 来源 / 版本 | 观察到的许可与证据 | 本地研究 | 再分发 | 商业使用 | 科学使用 | 限制 / 缺口 |
|---|---|---|---|---|---|---|
| TMR NACA0012 页面、网格、表面点、Ladson CL/CD 文件 | 仓库 LICENSE=CC0-1.0；TMBWG-LICENSE.txt SHA-256 a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499；GitHub API SPDX CC0-1.0 | 允许 | **blocked**：仓库 CC0 不替第三方实验/PDF/原始数据范围作结论；本任务不把具体文件放入 distribution allowlist | 不推断；仓库 CC0 与第三方数据范围分开 | 允许作外部标准基准，限 Re=6e6/M=0.15 条件；正式 u 缺失 | 入口湍流、物性、匹配 Cp、Cf、六分量、正式 u 缺失 |
| Ladson NASA TM 4074；Ladson/Hill/Johnson NASA TM 100526；McCroskey AGARD CP-429；Gregory & O'Reilly；Abbott & von Doenhoff | 未下载论文正文；未观察到单独许可；仅引用书目信息与 TMR 数字化数值 | 仅引用 | **blocked**：不复制/不再分发 PDF 或大段原文 | 不评估 | 仅作参考书目/条件核对，不把论文 PDF 当数据许可 | 第三方论文权利范围未核 |
| Loughborough DrivAer（EVD-032） | CC BY-NC 4.0（EVD-032 与 DES-026-sources 的 API/README 记录） | 允许：内部非商业研究 | **禁止**：整包、ZIP、CSV/DAT、压力/流场原件均不得提交或再分发 | **禁止**；教育用途不等于商业许可 | 仅限 DrivAer 25% 几何、固定地面、40 m/s、零偏航等自身条件 | 无正式力不确定度；CSV/DAT 同实验；不可作基线整车 |
| AhmedML | CC BY-SA 4.0（DES-026-sources §1） | 允许；不下载 TB 级全集 | 若再分发衍生需 CC BY-SA 同条件；本任务不放入 allowlist | 不评估 | 仅 estimated/CFD 派生；不验证原创车壳 | 不是 measured；run_500 几何参数缺口 |
| DrivAerML | CC BY-SA 4.0 | 允许；不下载全集 | 衍生同 CC BY-SA；本任务不放入 allowlist | 不评估 | 仅 estimated；无三个力矩列 | 不是 measured；网格非论文实际求解设置 |
| WindsorML | CC BY-SA 4.0 | 允许；不下载 8 TB | 衍生同 CC BY-SA；本任务不放入 allowlist | 不评估 | 仅 estimated | 规模/方法不适合当前工程运行 |
| DrivAerStar | CC BY-NC 4.0；访问需申请 | 未取得；不确定 | **blocked/禁止** | **禁止** | 仅未来研究选项；<1.04% 为作者声明、未独立复核 | 8.7 TB + 2.71 TB；STAR-CCM+ 未核实 |
| ERCOFTAC Classic Case 30 | wiki 明示 CC BY-NC-SA 4.0（mace-case030.html，SHA-256 5461a746...）；页面归类 confined_flow | 允许非商业研究 | 仅 CC BY-NC-SA 同条件；本任务不放入 allowlist | **禁止** | 有 Cp ±0.009、Cf ±8%/±15% 不确定度；但非自由外流，不选为基准 | 数据文件第三方范围未逐项审 |
| C-aerodynamics 原包 | 项目原创矩形钝体；assumed；无 OEM CAD | 允许内部使用 | **不得再分发**：LICENSES-PENDING.txt 写明内测包免费、非商业、仅反馈、不得再分发；本任务不作对外分发批准 | 不评估；内测包本身为非商业 | 仅工程执行；科学 unvalidated；map_eligible=false | 7.07% 超门；无独立参考/holdout |
| OEM CAD（任何厂家） | 未取得；权利缺失 | **禁止** | **禁止** | **禁止** | **禁止** | 不以厂家 CAD 替换原创几何 |
| EVD-032 / CFD-BENCHMARK-CANDIDATES-001 / 本任务摘录 | 项目内部文档；摘录为短引文 | 允许 | 仅项目内部证据；未获对外分发批准；不复制第三方全文/原始数据 | 不评估 | 仅作来源与限制说明 | 第三方原文权利仍按上列处理 |

## 2. 三个清单

### 2.1 本地研究可用（不等于可分发）

- TMR NACA0012：页面、网格入口、表面点、CL/CD 参考。
- Loughborough DrivAer：仅内部非商业研究，限其自身几何与条件。
- C-aerodynamics 原包：内部工程执行；不作为科学参考。
- ERCOFTAC Case 30：仅非商业研究，限其自身 confined-flow 条件；本任务不选。

### 2.2 科学依据可用（有明确适用域）

- NACA0012 CL/CD：可作外部标准基准的参考，但正式 u、匹配 Cp、Cf、六分量缺失；不得外推为整车/六分量验证。
- DrivAer：只可用于其 25% 几何与固定地面/40 m/s 条件；不得作 BMW 330i / Model 3 或原创车壳的验证。
- C 包：只作“执行完成但科学 unvalidated、7.07% 超门”的事实记录，不作合格依据；受 LICENSES-PENDING.txt 的不得再分发约束。
- AhmedML / DrivAerML / WindsorML / DrivAerStar：只作 estimated/派生候选，不作 measured 科学依据。

### 2.3 具体再分发 blocked

- 任何第三方论文 PDF、出版社排版、实验原始 ZIP/DAT/CSV，除仓库明确许可覆盖且范围已核者。
- Loughborough DrivAer 整包及任何原件（CC BY-NC，禁止再分发/商用）。
- DrivAerStar 数据（访问申请、CC BY-NC、STAR-CCM+ 依赖）。
- ERCOFTAC Case 30 数据/页面（CC BY-NC-SA，且本任务未选）。
- 任何 OEM CAD 或权利缺失的几何。
- 任何未逐项核对范围与第三方权利的 NACA0012 具体制品（仓库 CC0 观察不替代该核对）。

## 3. 负例与拒绝规则

以下规则已在 E/task-6/qa/check_preregistration.py 中实际执行，负例 exit 2：

| 负例 | 必须拒绝的动作 | 实际结果 |
|---|---|---|
| rights_missing_cad | 把权利缺失的 CAD 同时标 scientific_use=true/redistribution=true | REJECTED，exit 2 |
| same_family_holdout | 把 Ladson 80/120 grit 或 DrivAer CSV/DAT 拆成标定/独立验证 | REJECTED，exit 2 |
| unknown_cofr | 未知力矩参考点却声称力矩转换已验证 | REJECTED，exit 2 |
| unapproved_profile | DES-036 PROPOSED 却标 approved=true | REJECTED，exit 2 |
| missing_scale | 近零尺度为空/0 却允许 grid PASS | REJECTED，exit 2 |
| budget_overflow | 每块 solver 启动 2 次或超 7200 s | REJECTED，exit 2 |
| permissive_claim | allowed 列表出现“six-component validated” | REJECTED，exit 2 |
| baseline_vehicle_claim | 无匹配 CFD 数据却把 baseline_vehicle_comparison=true 并声称 BMW 已验证 | REJECTED，exit 2 |

## 4. 观察 vs 推断

- 观察：TMR 仓库 LICENSE 文本为 CC0 1.0 Universal；GitHub API SPDX 为 CC0-1.0。
- 推断：仓库内文件可按该许可研究使用；具体第三方实验数据/论文 PDF 的权利不由此自动解决。
- 观察：DrivAer API/README 为 CC BY-NC 4.0。
- 推断：内部非商业研究可用；商业、对外分发、教育发行包均需另审；“教育”不产生商业许可。
- 观察：ERCOFTAC wiki 为 CC BY-NC-SA 4.0。
- 推断：非商业研究可用；本任务不选其 confined-flow 案例，也不把其数据放入可分发包。
- 观察：C 包为项目原创、assumed，无 OEM CAD。
- 推断：可作为项目内部制品；不因“原创”自动获得 measured 或科学合格身份。

## 5. 缺口与恢复

| 编号 | 缺口 | 恢复输入 |
|---|---|---|
| R1 | TMR 具体制品第三方范围 | 逐文件权利审查或明确的项目分发政策 |
| R2 | 论文/PDF 再分发 | 出版方许可或明确禁止记录 |
| R3 | DrivAer 商用/对外分发 | 权利方书面许可；不得用教育用途替代 |
| R4 | DrivAerStar 访问与运行 | 访问批准、许可确认、STAR-CCM+ 环境核实 |
| R5 | OEM CAD | 不取得；继续原创几何；权利缺失写“缺失” |
| R6 | 开源/教育发行包清单 | 仅列已逐项核清许可的制品；当前不把上述第三方原件放入 |

本矩阵不构成法律意见；所有具体再分发在权利审查完成前保持 blocked。

## 任务22追加（2026-10-25）

| R7 | 真实几何/CAD（科学案例） | 未取得所有权/再分发权；G-RIGHTS 缺失，保持 blocked | 不下载、不提交、不用于科学案例 |
