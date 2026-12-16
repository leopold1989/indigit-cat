# 数字汽车 · C++ / Qt 工程原型

**2026-12-16 研发方向更新**　本轮优先让 AI Agent 调用汽车原型设计、仿真和证据查询工具。首轮比较减重与降低风阻对行驶阻力功率的影响，并找出可能改变选择的待测参数。详见[研发工时分配与四周计划](docs/NEXT_STEPS.md#rd-20261216)和[产品战略](docs/STRATEGY.md)。

模型负责提出实验和解释已有证据，C++20 求解器负责计算，Qt 与 [Three.js Workbench](docs/THREE_WORKBENCH.md) 用于查看和核对结果。保留本地 CLI、教学与复现入口。该方向仍在研发，真实模型端到端能力待验证。现行输入采用原创 `assumed` 参数，科学状态保持未验证。车壳用途见[外形说明](docs/EXTERIOR_DESIGN_IP.md)。

[文档分类总入口](docs/README.md) · [当前进度与下一步](docs/NEXT_STEPS.md) · [构建环境](docs/ENVIRONMENT.md) · [Agent 接手](docs/AGENT_HANDOFF.md)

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

新版原型计划包含联合机械、SOC 和热状态的部分工程证据；[Task 16 仍为部分完成](docs/CURRENT_STATUS.md)。Chrono、VTK、HDF5 和 OpenFOAM 的独立演示或安装记录不代表已接入默认桌面应用。源码、模型假设与未验证边界见[物理/气动状态](docs/PHYSICS_AERO_STATUS.md)。

## 运行与开发

按模块定位实现与测试，请查阅[代码索引](docs/CODE_INDEX.md)。

先读[环境清单](docs/ENVIRONMENT.md)。参考机使用 Qt 6.8.3、MinGW 13.1.0、CMake/CTest 3.31.6；其他 clone 不自动具备 SDK。新环境需要 Git、Python 3.12、网络及空闲或已映射到本检出的 `V:`，在仓库根目录执行：

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

已有环境只需 `run.ps1` 打开窗口。`build.ps1` 创建/检查 `V:` 映射、编译、运行 CTest 并部署 Qt；用户禁止构建的任务不要运行它。版本、ABI、可选依赖及格式工具以环境清单为准。运行期间配置冻结；修改条件需重置为新实验。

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

> 历史合入基线 `0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296` 和以下实测记录各有适用版本，详见[工程状态及证据表](docs/CURRENT_STATUS.md)。

该轮 Linux 只读复验绑定 `a7e4f38fc10fd59f4a452eb6243bfe5c2274d1cd`（2026-11-13）。记录在 [Cursor 云端运行](https://cursor.com/agents/bc-01ad1c40-bacf-56bd-809e-ec64e2ad38e6) 与 [Drive 摘要 `verify_a7e4f38_summary.md`](https://drive.google.com/file/d/1tBHSxu9RsUUnpLGJ4lRcCyxdKcKaQmHT/view)（目录 [2026-11-13 复验](https://drive.google.com/drive/folders/1jLX_j72pFdCT0kyPwpb5k-m_j9rDLhdZ)）。环境为 Linux、4 CPU、g++ 13.3.0、CMake 3.28.3、Ninja；Release 构建 87 s，退出 0。CTest 379 项分为 372 项 `fast` 与 7 项 `long`，未标签 0；`fast` 372/372、71 s；`long` 七项都有最终断言并通过，逐项耗时见[状态证据表](docs/CURRENT_STATUS.md)。同一提交随后用官方 CPython 3.12.6 重跑 Workbench（`python --version` 为 `Python 3.12.6`）：`cd workbench && npm ci && npm run check` 退出 0。`tsc` 通过；Node 报告 478 项、471 通过、0 失败、7 跳过（约 24.8 s）；`check-reference.mjs` 20 项 OK。此前 8 项失败现已通过。7 项跳过是 Windows 原生夹具（缺少 pywin32、MinGW、`taskkill`、`rtk`）。15 个 `.mjs` QA 文件仍不计入 Node 计数。`npm ci` 打印 EBADENGINE（包要求 Node 24.20.0，运行环境为 22.23.4），未使本次失败。该次 `a7e4f38` 记录的默认解释器是 PATH 上的 `python`，且须为 3.12.6。其后 `workbench/tests/records.test.ts` 与 `workbench/server.mjs` 改为与其余入口相同：有 `WORKBENCH_PYTHON` 就用它，否则 Windows 用 `python`、其他平台用 `python3`。`server.mjs` 仍要求所选解释器报告 Python 3.12.6。2026-11-14 在 Linux 上复跑该改动：PATH 没有 `python`，`python3 --version` 为 `Python 3.12.6`（官方源码包 MD5 `c2f1dd5c8807ee50b778684b7958ee28`），Node v22.23.4；`cd workbench && npm ci && npm run check` 退出 0。`tsc` 通过；Node 478 项、471 通过、0 失败、7 跳过（约 22.8 s）；`check-reference.mjs` 20 项 OK。`npm ci` 再次打印 EBADENGINE（包要求 Node 24.20.0，运行环境为 22.23.4），未使本次失败。记录见 [第二次云端运行](https://cursor.com/agents/bc-858ece60-e04a-5871-9b5e-1b6b747332f4)、[摘要 `verify_a7e4f38_py3126_summary.md`](https://drive.google.com/file/d/10ANyjk3KGLbPkStVkP36LMYl1JwAc3k2/view) 与 [日志 `wb-check-py3126.log`](https://drive.google.com/file/d/14JLprxJNfZ1ucbQZlJ-F3wvFOeFPBwUH/view)。`format-check` 未在该提交重跑，仍为未验证；历史任务见 [#14](https://github.com/leopold1989/indigit-cat/issues/14)。该摘要未记录 Qt 桌面构建。Task 16 仍为部分完成，**0.1% 温度门未批准**，科学验收 **EXCLUDED**；macOS **21/21** 仅为定向回归。当时的开发方向是 [Three.js Workbench](docs/THREE_WORKBENCH.md)，Qt/C++ 保留为参考。GLM 已[退役](docs/MODEL_ROUTING.md)。下方保留历史记录。

2026-10-21 的 [REQ-029 双模型 MCP 实验室](docs/requirements/REQ-029.md) 记录了当时的路由与预算。固定 Codex 已实际完成项目 MCP 配置加载、七工具连接、C++ 求解与原生 replay；[REV-041](docs/reviews/REV-041.md) 对该固定宿主增量限定通过。完整真实双模型批次与定时运行尚未通过。现行[模型路由](docs/MODEL_ROUTING.md)仍停用真实双模型批次。

真实参照核查见 [EVD-014](docs/evidence/EVD-014.md)，方法与误差门槛提案见 [DES-023](docs/design/DES-023.md)。同身份独立实测、原始时序及测量不确定度仍缺失；新门槛仍是待审核草案，现行冻结门槛未放宽，科学状态保持 `unvalidated`。以下表格保留各历史版本的证据范围。

| 证据 | 适用版本与结论 |
|---|---|
| [ENVIRONMENT](docs/ENVIRONMENT.md)、[REV-015](docs/reviews/REV-015.md) | 历史 `7712c99`：158/158 CTest、部署和 Qt 启动；当时参考格式门有失败记录 |
| [EVD-008](docs/evidence/EVD-008.md) | 历史烟流代码 `9965686`：专项12/12、全套190/192、当时格式通过；两个失败与当前源码修正分开看 |
| [EVD-009](docs/evidence/EVD-009.md)、[REV-020](docs/reviews/REV-020.md) | 七轮源码至 `50ceeb4`：同家族静态复查与纯 PowerShell 合成夹具自检；**C++/CTest/Qt/真实 QA 未运行，未经跨家族独立复核** |

各版本结果不能相加或相互覆盖；截图、源码注册、哈希与多个 agent 同意均不是科学验收。2026-10-18 的文档整理未构建、未运行仿真或升级科学/商业状态；后续实施与未完成项见[当前任务](docs/NEXT_STEPS.md)。

## 文档与协作

产品要求及冻结门槛见 [PRD](docs/PRD.md) / [ACCEPTANCE](docs/ACCEPTANCE_CONDITIONS.md)；角色权限见 [AGENTS](AGENTS.md)，项目契约见[仓库指引](.github/copilot-instructions.md)，模型路由见[MODEL_ROUTING](docs/MODEL_ROUTING.md)。完整的文档分类、历史/草案辨识与清单集中在[文档入口](docs/README.md)。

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
