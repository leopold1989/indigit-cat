<p align="center">
  <a href="docs/THREE_WORKBENCH.md#studio">
    <img src="docs/assets/readme/indigit-cat.svg" width="100%" alt="indigit-cat 数字汽车，原创教学车身侧视图，图中 2.80 m 轴距仅属于展示模型">
  </a>
</p>

<h1 align="center">数字汽车 · 车辆设计实验与复现</h1>

<p align="center">
  改动一个设计参数，在相同工况下对比两辆车，再从结果追溯到输入、模型和原始记录。
</p>

<p align="center">
  <a href="#快速开始"><strong>快速开始</strong></a>　·　
  <a href="#交互工作台">交互工作台</a>　·　
  <a href="#从一个设计问题开始">设计案例</a>　·　
  <a href="docs/README.md">文档</a>　·　
  <a href="docs/CODE_INDEX.md">代码索引</a>
</p>

**indigit-cat** 面向车辆工程教学与原型设计。你可以在浏览器里调参数、看曲线，也可以和 AI Agent 一起用 Python 规划实验，再用 C++20 求解和重放。

> [!NOTE]
> 当前使用原创假设参数（`assumed`），科学状态为 `unvalidated`。重放能检查计算是否一致，实车精度仍需独立测量验证。

<a id="先在本地预览一次"></a>

## 快速开始

只需 **Python 3.12.6** 和标准库。在仓库根目录运行以下命令，先看看一组设计参数如何展开成可比较的实验。

```sh
python -B -m tools.design_study preview --input tools/design_study/examples/legacy-ice.json
```

如有多个 Python 版本，请先检查解释器路径。Windows PowerShell 可将 `python` 换成 `& 'C:/Python312/python.exe'`，Linux 和 macOS 可用 `python3.12`。

| 设计方案 | 工况 | 案例 | 配对比较 | 求解器调用 |
|:---:|:---:|:---:|:---:|:---:|
| 3 | 3 | 9 | 6 | 0 |

看到 `"invocations_started": 0` 表示只预览了计划。下一步可以[查看输入文件](tools/design_study/examples/legacy-ice.json)、[运行原生计算](#运行与开发)，或打开下面的工作台。

## 交互工作台

**试着给对比车减重 50 kg。** 在 [Three.js 工作台](docs/THREE_WORKBENCH.md)里，你可以同时看两车的位置、车速曲线和差值。

准备好 Node.js 24.20.0、npm 10.9.2、Python 3.12.6 和支持 WebGL2 的浏览器。在 Windows PowerShell 中从仓库根目录启动服务。首次启动会安装锁定的前端依赖并构建页面。

```powershell
$env:WORKBENCH_PYTHON = 'C:/Python312/python.exe'
.\workbench\start.ps1
```

1. 打开 [本地工作台](http://127.0.0.1:4173/)，点击 **复制 A 参数到 B**。
2. 选择 **B · 对比车**，只将 **裸车质量** 调低 50 kg。
3. 点击 **生成并校验**，拖动回放时间轴，在同一时刻查看两车的车速和位置差。结束后回到终端按 `Ctrl+C` 停止服务。

<details>
<summary><strong>查看双车工作台实图</strong> · 参数、同步回放和速度曲线</summary>

![浏览器工作台实图，左侧是车辆参数，中间是双车轨迹与回放时间轴，右侧是同步读数](docs/evidence/data-checks/three-workbench-20261030/gui-20261031/final-default-curves.jpg)

图为既有默认示例的运行记录。上面的减重练习需要单独设置参数。

</details>

浏览器直线实验由 Web Worker 积分，Python 独立复算。想看原创车身、车尾方案或直四机构，请按[造型工作室指南](docs/THREE_WORKBENCH.md#studio)配置 C++ 展示导出器，再进入 [`/studio`](http://127.0.0.1:4173/studio)。展示几何不会自动生成风阻系数或 CFD 数据。

## 从一个设计问题开始

### 减重 50 kg，还是把风阻面积 CdA 降低 0.03 m²？

[四工况研究 RD72](https://github.com/leopold1989/indigit-cat/issues/111) 比较了两种方案能节省多少**初始阻力功率**。车辆在平路、无风、无驱动和无制动条件下滑行，表中数值越大，节省的功率越多。

| 初速 | 假设滚阻系数 | 减重节省功率（W） | 降风阻节省功率（W） | 领先方案 |
|---:|---:|---:|---:|:---|
| 60 km/h | 0.010 | 81.722083 | **85.069444** | 降风阻 |
| 60 km/h | 0.012 | **98.066500** | 85.069444 | 减重 |
| 100 km/h | 0.010 | 136.203472 | **393.840021** | 降风阻 |
| 100 km/h | 0.012 | 163.444167 | **393.840021** | 降风阻 |

**最值得补测的是 60 km/h 时的滚阻系数。** 两个假设值给出了相反的排序。到了 100 km/h，降低风阻面积在两个工况下都更有效。以上结果仅描述滑行初始时刻，不能直接推算整段行程能耗或真实油耗。

[原生 CSV 读数](https://github.com/leopold1989/indigit-cat/issues/117#issuecomment-7766483956) · [独立解析对照](https://github.com/leopold1989/indigit-cat/issues/114#issuecomment-7764672280) · [只读查询与导出](tools/design_study/README.md#rd72)

<details>
<summary><strong>复查计算方法、固定输入和运行预算</strong></summary>

逐组读取原生 CSV 第 0 行，用有符号纵向力计算 `P = -(rolling_x_N + aero_x_N) × speed_x_m_s`。力用 N，速度用 m/s，该工况下车体与世界 X 同向。用同工况基准功率减去方案功率，以未舍入值排序。补测时须控制空气密度、质量、路面、胎况、风和坡度。

以下命令只校验[固定试点输入](tools/qa/rd72/pilot.json)并展开计划，不调用原生求解器。

```powershell
$py = 'C:/Python312/python.exe'
& $py -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
& $py -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
& $py -B -m tools.design_study preview --input tools/qa/rd72/pilot.json
```

应得到 3 个方案、4 个工况、12 个案例、48 行预计数据、8 对比较和 `invocations_started=0`。规范研究身份为 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。文件字节 SHA-256 另见[输入说明](tools/qa/rd72/QUICKSTART.md)。

**历史预算已用完（24/24）**。12 次原生运行和 12 次重放均已完成。只读查阅已有记录，禁止追加调用、重试整批或重置账本。静态索引仍为 `not_checked`，独立重放回执为 `reproduced`，科学状态为 `unvalidated`。

[交付 PR #380](https://github.com/leopold1989/indigit-cat/pull/380) · [合入版本](https://github.com/leopold1989/indigit-cat/commit/42774b30b04552b7c1a1acb70680ccbb3957e37f) · [早期核验范围](https://github.com/leopold1989/indigit-cat/issues/162#issuecomment-7779312514) · [批次回执](https://github.com/leopold1989/indigit-cat/issues/111#issuecomment-7793662025)

QA 工具和试点输入从源码使用。[Python 可选安装](tools/design_study/README.md#install)不含 QA 工具或 Python 解释器。离线合成答卷不能用于评价外部模型。该批次的真实外部模型评估、最终树跨家族独立复核与独立科学验证均为 `NOT_RUN`。

</details>

<a id="选择入口"></a>

## 运行与开发

| 目标 | 入口 | 能得到什么 |
|---|---|---|
| 让 Agent 规划研究 | [Python 研究工具](tools/design_study/README.md) · [接手指南](docs/AGENT_HANDOFF.md) | 案例、预算、配对计划和离线对照 |
| 比较车辆和查看造型 | [浏览器实验](docs/THREE_WORKBENCH.md) · [工作室设计](docs/THREE_WORKBENCH.md#studio-design) | 同步曲线、直线轨迹、车尾候选方案 |
| 求解、重算和导出 | [C++ 架构](docs/ARCHITECTURE.md) · [模型说明](docs/MODELS_EXTENSIONS.md) | 原生 CSV、配置清单与回放结果 |
| 检查结果的适用范围 | [项目摘要](docs/PROJECT_SUMMARY.md) · [物理核心审计](tools/qa/physics_core/p7_recheck/README.md) | 适用条件、数值问题和待测参数 |

### CLI 常用入口

以下 Linux 示例用 C++20、CMake 和 Ninja 构建命令行程序，运行 10 秒电驱仿真，再从清单重放同一次实验。其他环境见[本地构建指南](docs/LOCAL_BUILD_GUIDE.md)。

```sh
cmake -S . -B build-linux -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=OFF
cmake --build build-linux --target vehicle_cli
./build-linux/vehicle_cli --powertrain electric --duration 10 --output build-linux/electric.csv
./build-linux/vehicle_cli --replay build-linux/electric.csv.manifest.json
```

请使用新的输出路径并检查退出码。原生实验的 CSV 与同名 `.manifest.json` 配套保存。[记录契约](docs/ARCHITECTURE.md#9-实验数据与版本)与浏览器导出格式各自独立。

<details>
<summary><strong>Windows CLI</strong> · 单车实验、重放、HTML 报告与双车对比</summary>

使用已构建的对应版本。先检查[构建环境](docs/ENVIRONMENT.md)，再从仓库根目录运行。

```powershell
.\build\vehicle_cli.exe --powertrain electric --duration 10 --output build\electric.csv
.\build\vehicle_cli.exe --model extended --powertrain combustion --duration 10 --output build\combustion.csv
.\build\vehicle_cli.exe --replay build\electric.csv.manifest.json
.\build\vehicle_cli.exe --report-a build\electric.csv.manifest.json --report-html build\electric-report.html
.\build\vehicle_cli.exe --compare-dir build\body-comparison --model extended --powertrain combustion --cda-a-m2 0.588 --cda-b-m2 0.748 --duration 10
```

双车示例只改变手工假设的 CdA。输出包括 A/B 两组 CSV 和清单、HTML 报告及完成标识 `comparison.json`。两份清单可以分别重算。此入口不支持 dynamic、mapped AeroMap、转向或横风。

</details>

<a id="qtc-参考入口与边界"></a>

<details>
<summary><strong>Qt 桌面与 C++ 模型</strong> · 安装、参数和支持范围</summary>

Windows Qt 参考环境要求 `V:` 空闲或已映射到本检出。`build.ps1` 会检查映射、编译、测试并部署 Qt。已有匹配构建时可直接运行 `run.ps1`。运行中配置冻结，修改条件需重置为新实验。

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

| 入口 | 适用范围 |
|---|---|
| [单车实验](docs/MODELS_EXTENSIONS.md) | Qt 默认扩展燃油示例，支持运行、暂停、单步和重置。CLI 默认 legacy。扩展燃油为假设四驱八挡，电驱为后驱单速。 |
| [动态燃油](docs/DYNAMIC_FUEL_MODEL.md) | `--model dynamic` 显式导入 [D1](tests/data/dynamic-d1.json) 或 [D2](tests/data/dynamic-d2.json)。合成地图、固定质量、后驱固定挡，化学能未闭合。 |
| [恒坡道路](docs/ROAD_GRADE_MODEL.md) | legacy 和 extended 支持 `--road-grade`。非零坡度拒绝转向、横风或 mapped 组合。dynamic 不支持。 |
| [离线报告](tools/design-review/experiment-report-handoff.md) | 从已有 legacy / extended 清单生成单车或 A/B 报告，不重新求解。支持 manifest1/2，不支持 dynamic manifest3。 |
| [双车对比](tools/design-review/dual-vehicle-handoff.md) | 冻结动力、质量与环境，只放开 CdA。相同动力配置仍可能产生不同的瞬时挡位和轮端功率。 |
| [风洞与局部压力](tools/design-review/seven-round-handoff.md) | 烟流用于示意，局部压力仅适用于导入的几何和工况。没有实时 CFD 或自动整车下压力计算。 |
| 数据适配 | [循环轮端能量](adapters/cycle/README.md) · [平面 AeroMap](adapters/aero/README.md) · [参数格式](adapters/params/README.md) |

机械、SOC 和热状态联合原型仅有部分工程证据，[Task 16 仍为部分完成](docs/CURRENT_STATUS.md)。Chrono、VTK、HDF5 和 OpenFOAM 的独立演示与安装记录不能证明默认应用已集成这些工具。详见[物理与气动状态](docs/PHYSICS_AERO_STATUS.md)。

</details>

## 验证状态

[工程记录](docs/CURRENT_STATUS.md)按提交列出已通过、失败和未执行的检查。[两款实车基线](docs/BASELINE_PARAMETERS.md)已于 2026-12-02 退役。[原创车身](docs/EXTERIOR_DESIGN_IP.md)的展示外形、工程网格与车辆参数分别管理。首页图中的 2.80 m 轴距取自[教学展示模型](include/vehicle/studio_model.hpp)，不代表实验车辆的统一轴距。

## 文档与协作

- **工程与需求**　[文档导航](docs/README.md) · [代码索引](docs/CODE_INDEX.md) · [产品需求](docs/PRD.md) · [验收条件](docs/ACCEPTANCE_CONDITIONS.md)
- **参与开发**　[环境清单](docs/ENVIRONMENT.md) · [协作约定](AGENTS.md) · [仓库指引](.github/copilot-instructions.md) · [任务分工](docs/MODEL_ROUTING.md)
- **研究与分发**　[研究记录](docs/NEXT_STEPS.md) · [历史首页](docs/archive/2026-10-18/original/README.md) · [内测包许可与分发限制](LICENSES-PENDING.txt)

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
