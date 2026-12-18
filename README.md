# 数字汽车 · 车辆设计实验与复现

用一组有来源的参数定义车辆，在相同工况下改变一个设计变量，再从结果追溯到输入、原始记录和计算方法。项目用于车辆工程教学与设计探索，当前产品使用原创 `assumed` 参数，科学状态为 `unvalidated`。

[研究记录](docs/NEXT_STEPS.md) · [验证记录](docs/CURRENT_STATUS.md) · [文档导航](docs/README.md) · [代码索引](docs/CODE_INDEX.md) · [Agent 接手](docs/AGENT_HANDOFF.md)

## 先在本地预览一次

从仓库根目录运行以下命令。使用 Python 3.12.6 和标准库即可，不需要编译求解器。Windows 示例使用已核实的解释器路径，其他环境请换成同版本的实际路径。

```powershell
$py = 'C:/Python312/python.exe'
& $py -B -m tools.design_study preview --input tools/design_study/examples/legacy-ice.json
```

随库示例可离线展开 9 个案例、3 个工况和 6 对比较，`invocations_started` 应为 0。下面的 RD72 试点使用另一份输入。

## 从一个设计问题开始

[已完成的 RD72 研究 #111](https://github.com/leopold1989/indigit-cat/issues/111) 比较减重 50 kg 和降低风阻面积 CdA 0.03 m²。在平路、无风、零驱动和零制动条件下，初速取 60、100 km/h，滚阻系数取 0.010、0.012。目标是判断各工况下哪项更能降低**初始阻力功率**，以及滚阻系数的变化会不会改变排序。

使用已入树的[固定试点输入](tools/qa/rd72/pilot.json)，在仓库根目录依次检查定义、展开计划、预览配对与预算，无须从 Issue 复制 JSON。

```powershell
$py = 'C:/Python312/python.exe'
& $py -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
& $py -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
& $py -B -m tools.design_study preview --input tools/qa/rd72/pilot.json
```

本试点为 3 个候选 × 4 个工况，共 12 个案例、48 个数据行和 8 对单变量比较，与上面的默认 9 例示例不同。研究身份为 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。文件字节 SHA-256 见[输入说明](tools/qa/rd72/QUICKSTART.md)。预览的 `invocations_started` 为 0。

历史批次已完成 12 次原生运行和 12 次实际重放，消耗 24/24，余额 0。禁止重复调用、重试整批或重置账本。已有核验研究只能只读查询，命令及 UTF-8 导出步骤见[纵向设计研究指南](tools/design_study/README.md#rd72)。

**已取得的试点结果**　下表来自 [#117 原生 CSV 回执](https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956)，并与 [#114 独立解析对照](https://github.com/leopold1989/indigit-cat/issues/114#issuecomment-7764672280)逐项核对，四组排序一致。单位 W，显示保留六位，排序使用未舍入值。

| 初速 km/h | 假设滚阻系数 | 减重 50 kg 节省 W | 降低 CdA 0.03 m² 节省 W | 领先方案 |
|---:|---:|---:|---:|---|
| 60 | 0.010 | 81.722083 | 85.069444 | 降风阻 |
| 60 | 0.012 | 98.066500 | 85.069444 | 减重 |
| 100 | 0.010 | 136.203472 | 393.840021 | 降风阻 |
| 100 | 0.012 | 163.444167 | 393.840021 | 降风阻 |

计算取原生 CSV 数据行 0 的有符号纵向力，`P = -(rolling_x_N + aero_x_N) × speed_x_m_s`，以同工况基准减方案。力为 N，速度为 m/s，本组车体纵向与世界 X 同向。

**优先补测 60 km/h 的滚阻系数**，因为排序在两个假设点间反转。补测须控住空气密度、质量、路面、胎况、风和坡度。100 km/h 两点均为降风阻领先。这里只描述平路、无风、无驱动制动的初始阻力功率。参数为 `assumed`，不能推算真实油耗或整段节能。静态索引仍为 `not_checked`，独立重放回执为 `reproduced`。科学状态保持 `unvalidated`。

**交付记录**　[PR #380](https://github.com/leopold1989/indigit-cat/pull/380) 已合入 [main · 42774b30](https://github.com/leopold1989/indigit-cat/commit/42774b30b04552b7c1a1acb70680ccbb3957e37f)。[#162 的早期核验](https://github.com/leopold1989/indigit-cat/issues/162#issuecomment-7779312514)只覆盖当时的提交。最终工程检查及其局限见[当前状态](docs/CURRENT_STATUS.md)与[批次回执](https://github.com/leopold1989/indigit-cat/issues/111#issuecomment-7793662025)。

QA 工具与固定试点从源码使用，`design_study` 可选安装不包含 QA 工具或 Python 解释器，见[安装边界](tools/design_study/README.md#install)。离线合成答卷不代表模型分数。真实外部模型、最终树跨家族独立复核及独立科学验证均为 NOT_RUN。

## 选择入口

| 我想做什么 | 从哪里开始 | 结果与边界 |
|---|---|---|
| 让 Agent 设计并检查实验 | [Python 研究工具](tools/design_study/README.md) | 展开案例、检查预算、核查原生 CSV 和 manifest、生成离线对照。RD72 的 #117 已用完 24/24 次预算，仅查阅已有记录 |
| 做交互实验或查看造型 | [Three.js 工作台](docs/THREE_WORKBENCH.md) | 主页面提供浏览器实验，`/studio` 展示原创车身和教学运动。显示几何不会自动生成 CdA 或 CFD 证据 |
| 定位求解器和实验记录 | [架构与接口](docs/ARCHITECTURE.md) · [构建指南](docs/LOCAL_BUILD_GUIDE.md) | C++20 提供原生计算与重放。Qt 桌面保留为参考入口，浏览器记录另有契约 |
| 判断能否引用某项结论 | [项目摘要](docs/PROJECT_SUMMARY.md) · [冻结门槛](docs/ACCEPTANCE_CONDITIONS.md) | 先核对版本、车辆身份和证据范围。软件回归、数值重放与实车验证分开记录 |

## Qt/C++ 参考入口与边界

下表是 Qt/C++ 参考入口的索引。表中“已有”指源码能力；运行证据须按[状态表](docs/CURRENT_STATUS.md)中的具体提交查验。

| 功能 | 已有入口 | 边界与详细说明 |
|---|---|---|
| 单车实验 | Qt 运行/暂停/单步/重置；CLI legacy / extended | GUI 默认扩展燃油示例，CLI 默认 legacy；扩展燃油是**假设四驱8挡**，EV 为后驱单速，均非实车标定。见[模型总览](docs/MODELS_EXTENSIONS.md) |
| 动态燃油 | 显式导入 `tests/data/dynamic-d1.json` / `dynamic-d2.json`，CLI `--model dynamic` | 合成地图、固定质量、后驱固定挡；化学能未闭合，不提供真实 BMW 油耗。见[动态燃油](docs/DYNAMIC_FUEL_MODEL.md) |
| 恒坡道路 | legacy / extended 的 `--road-grade` | 已有恒定 rise/run 坡度及势能记账；dynamic 不支持，非零坡拒绝转向/横风/mapped 组合。见[道路模型](docs/ROAD_GRADE_MODEL.md) |
| 记录与重算 | CSV + manifest、CLI `--replay` | 配置冻结、记录身份与科学状态分离；重算一致不等于实车验证。见[记录契约](docs/ARCHITECTURE.md#9-实验数据与版本) |
| 离线报告 | Qt“已导出实验 → 单实验 / A/B 报告…”；CLI `--report-a` | legacy/extended manifest1/2；不支持 dynamic manifest3，不重新求解。见[报告交接](tools/design-review/experiment-report-handoff.md) |
| 双车对比 | Qt“双车对比 · 当前冻结配置…”；CLI `--compare-dir` | 共同动力/质量/环境，只放开手动 CdA；相同动力配置不保证瞬时挡位或轮端功率相同，车壳不自动推导 CdA。见[双车交接](tools/design-review/dual-vehicle-handoff.md) |
| 风洞与局部压力 | 原创外壳、烟流、局部压力导入、Pa 色条、键盘相机 | 烟流为示意；局部压力保持导入工况与几何身份，不计算实时 CFD 或自动整车下压力。见[七轮源码交接](tools/design-review/seven-round-handoff.md) |
| 独立数据适配 | 循环轮端能量、平面 AeroMap、参数文件检查 | [循环格式](adapters/cycle/README.md)、[AeroMap](adapters/aero/README.md)、[参数格式](adapters/params/README.md)；原件存在不等于车型适用或已验证 |

原型已有联合机械、SOC 和热状态的部分工程证据。[Task 16 仍为部分完成](docs/CURRENT_STATUS.md)。Chrono、VTK、HDF5 和 OpenFOAM 的独立演示或安装记录不代表已接入默认桌面应用。源码、模型假设与未验证边界见[物理/气动状态](docs/PHYSICS_AERO_STATUS.md)。

## 运行与开发

先查[构建环境](docs/ENVIRONMENT.md)。研究预览不依赖 Qt 或原生二进制。Linux 无桌面构建及 Windows 参考机的使用条件见[本地构建指南](docs/LOCAL_BUILD_GUIDE.md)。使用 Windows Qt 入口时，确认 `V:` 空闲或已映射到本检出，再从根目录执行。

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

`build.ps1` 会检查映射、编译、测试和部署 Qt。已有匹配的桌面构建时可直接运行 `run.ps1`。运行中配置冻结，修改条件需重置为新实验。

## CLI 常用入口

以下命令供**已构建的对应版本**使用，不表示本次文档整理执行过它们。输出文件/目录使用新的路径，错误必须检查退出码。

```powershell
.\build\vehicle_cli.exe --powertrain electric --duration 10 --output build\electric.csv
.\build\vehicle_cli.exe --model extended --powertrain combustion --duration 10 --output build\combustion.csv
.\build\vehicle_cli.exe --replay build\electric.csv.manifest.json
.\build\vehicle_cli.exe --report-a build\electric.csv.manifest.json --report-html build\electric-report.html
.\build\vehicle_cli.exe --compare-dir build\body-comparison --model extended --powertrain combustion --cda-a-m2 0.588 --cda-b-m2 0.748 --duration 10
```

最后一个例子的 CdA 是人工假设，不是车型数据。双车包包含 A/B CSV、各自清单、HTML 报告与最后完成标识 `comparison.json`；可分别重算两份清单。dynamic、mapped AeroMap、转向和横风不属于该受控对比入口。

更多命令、单位、限额和失败契约见各模型/适配器说明；整理前所有 CLI 示例、科学 SDK 操作及历史进展完整保存在[首页原文](docs/archive/2026-10-18/original/README.md)。

## 验证状态

[当前工程状态](docs/CURRENT_STATUS.md)按提交列出测试、失败和未执行项，含历史 Linux 长测与 Workbench 记录。[车辆身份说明](docs/BASELINE_PARAMETERS.md)说明 2026-12-02 退役的两款实车基线。现有材料不能证明整车精度或科研版已通过验收。使用[原创车身](docs/EXTERIOR_DESIGN_IP.md)时，外观、工程网格与车辆参数分别管理。

## 文档与协作

[PRD](docs/PRD.md) 与[验收条件](docs/ACCEPTANCE_CONDITIONS.md)规定产品范围和冻结门槛。[AGENTS](AGENTS.md)、[仓库指引](.github/copilot-instructions.md)和[任务分工说明](docs/MODEL_ROUTING.md)规定协作范围。历史原文和待审提案由[文档导航](docs/README.md)统一索引。

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="数字汽车--c-m0-原型"></a>[数字汽车 · C++ M0 原型](docs/archive/2026-10-18/original/README.md#数字汽车--c-m0-原型)
- <a id="运行"></a>[运行](docs/archive/2026-10-18/original/README.md#运行)
- <a id="无界面计算"></a>[无界面计算](docs/archive/2026-10-18/original/README.md#无界面计算)
- <a id="循环轮端能量req-003"></a>[循环轮端能量（REQ-003）](docs/archive/2026-10-18/original/README.md#循环轮端能量req-003)
- <a id="可选平面-aeromapreq-004--des-001"></a>[可选平面 AeroMap（REQ-004 / DES-001）](docs/archive/2026-10-18/original/README.md#可选平面-aeromapreq-004--des-001)
- <a id="已实现边界"></a>[已实现边界](docs/archive/2026-10-18/original/README.md#已实现边界)
- <a id="验证"></a>[验证](docs/archive/2026-10-18/original/README.md#验证)
- <a id="科学工具链状态2026-10-11-准备"></a>[科学工具链状态（2026-10-11 准备）](docs/archive/2026-10-18/original/README.md#科学工具链状态2026-10-11-准备)
- <a id="p0-集成验证m0-决策门证据2026-10-11"></a>[P0 集成验证（M0 决策门证据，2026-10-11）](docs/archive/2026-10-18/original/README.md#p0-集成验证m0-决策门证据2026-10-11)
- <a id="p1-进展2026-10-11"></a>[P1 进展（2026-10-11）](docs/archive/2026-10-18/original/README.md#p1-进展2026-10-11)
- <a id="原生多模型编排"></a>[原生多模型编排](docs/archive/2026-10-18/original/README.md#原生多模型编排)
- <a id="交接文档索引"></a>[交接文档索引](docs/archive/2026-10-18/original/README.md#交接文档索引)
- <a id="近期变更2026-10-12"></a>[近期变更（2026-10-12）](docs/archive/2026-10-18/original/README.md#近期变更2026-10-12)
- <a id="w1-变更2026-10-127-天计划-d1d7"></a>[W1 变更（2026-10-12，7 天计划 D1–D7）](docs/archive/2026-10-18/original/README.md#w1-变更2026-10-127-天计划-d1d7)
- <a id="状态2026-10-15"></a>[状态（2026-10-15）](docs/archive/2026-10-18/original/README.md#状态2026-10-15)

</details>

## 许可与商用

**专有软件 · 当前内测包仅限获准的非商业评估。** 访问仓库不自动取得商业使用或再分发许可。项目原创部分由相应权利人保留权利，第三方代码、字体和数据遵循各自的许可。详见[权利声明](LICENSE)、[版权说明](COPYRIGHT)、[内测限制](LICENSES-PENDING.txt)和[第三方告知](THIRD_PARTY_NOTICES.md)。

商业部署、教育合作和数据授权须另行确认。仓库中的[协议草案](legal/README.md)供内部审阅，当前[商业发布检查](compliance/THIRD_PARTY_REVIEW.md)仍有未决项。

[贡献与权属](CONTRIBUTING.md) · [安全报告](SECURITY.md) · [依赖清单](compliance/DEPENDENCY_LICENSES.md) · [数据来源](compliance/DATA_PROVENANCE.md)
