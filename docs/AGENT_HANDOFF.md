# Agent 接手入口

接手时先确认用户分配的工作、GitHub 子单和实际检出。当前研究围绕[四工况设计实验 #111](https://github.com/leopold1989/indigit-cat/issues/111)展开。只需查进度时读[下一步](NEXT_STEPS.md)，只需查测试证据时读[当前状态](CURRENT_STATUS.md)。

## 1. 先读什么

1. [AGENTS](../AGENTS.md) 与 [项目指令](../.github/copilot-instructions.md)规定写入责任、物理约定和证据要求。[模型路由](MODEL_ROUTING.md)区分任务要求与本地配置。
2. [ENVIRONMENT](ENVIRONMENT.md)和[本地构建指南](LOCAL_BUILD_GUIDE.md)列出工具、前置条件及历史环境。先核实解释器和工作树，不能假定工具随 clone 安装。
3. [PRD](PRD.md) 与 [ACCEPTANCE_CONDITIONS](ACCEPTANCE_CONDITIONS.md)规定产品范围和冻结门槛。[架构](ARCHITECTURE.md)区分实际入口与候选路线。
4. 处理设计研究时，读 [REQ-039](requirements/REQ-039.md)、[运行与导出指南](../tools/design_study/README.md#rd72)和子单最新回执。其他任务按[代码索引](CODE_INDEX.md)找对应需求、实现和测试。

## 2. 本次交接的版本与证据边界

```sh
git status --short --branch
git worktree list
git log -5 --oneline
git rev-parse HEAD
git merge-base --is-ancestor 37ce67238f7c6db9ee0a49b9c114e162375d5084 HEAD
```

最后一条用于检查当前检出是否包含 RD72 的固定集成提交。退出 0 表示包含，1 表示不是祖先，其他错误应查明对象是否存在、是否为浅克隆。包含提交也不能证明手头的可执行文件来自该工作树。

- **领取**　只在分配给自己的子单中按正文领取，先读现有评论。核对最早有效的 `CLAIM`，续接沿用同一条回执。记录工作树、分支、基线 SHA 和写入范围。Issue 不指定具体模型版本。回执要求的实际模型与 effort 无法核实时写 `unknown`。
- **权限**　RD72 的 [#114](https://github.com/leopold1989/indigit-cat/issues/114) 只做独立解析对照。[#117](https://github.com/leopold1989/indigit-cat/issues/117) 是唯一可启动本批原生运行和重放的任务，须先核对收据、复用资格和预算。其他任务可以预览、做离线测试和读取已存在的研究。不得把旧脚本当成自动领单或重跑授权。
- **验证**　用固定输入比较 `plan` 和 `preview` 的研究身份、案例及配对。对现有研究先 `inspect`，再生成 `road-load` JSON 或 HTML。报告另存到研究目录之外，保留原始记录、索引和重放账本。工作台导出和裸 JSON 不能直接充当该研究目录。
- **交接**　更新原回执，保留首次时间，写明提交、变更路径、命令、退出码、证据摘要和未执行项。按 `PASS / FAIL / BLOCKED / NOT_RUN` 区分结果。RD72 免除额外独立复核，科学状态保持 `unvalidated`。

## 3. 稳定源码地图

| 文件/组件 | 定位用途 |
|---|---|
| [cli.py](../tools/design_study/cli.py)、[planning.py](../tools/design_study/planning.py) | 展开实验、预览单变量配对和调用预算 |
| [build_receipt.py](../tools/design_study/build_receipt.py)、[integrity.py](../tools/design_study/integrity.py)、[records.py](../tools/design_study/records.py) | 区分构建收据、当前研究索引和已核验的原生数据行 |
| [road_load.py](../tools/design_study/road_load.py)、[road_load_report.py](../tools/design_study/road_load_report.py) | 第 0 行阻力功率、同工况差量和纯 HTML 渲染。[测试目录](../tests/design_study/)含合成夹具 |
| [Workbench](../workbench/server.mjs)、[Studio](../workbench/studio-service.mjs) | 浏览器实验与造型导出，见[工作台说明](THREE_WORKBENCH.md) |
| [simulation.hpp](../include/vehicle/simulation.hpp)、[simulation.cpp](../src/simulation.cpp) | legacy 纵向模型与实验对象 |
| [extended.hpp](../include/vehicle/extended.hpp)、[extended.cpp](../src/extended.cpp)、[extended_csv.hpp](../include/vehicle/extended_csv.hpp) | 假设轴组滑移/热/传动模型及专用记录；边界见 [MODELS_EXTENSIONS](MODELS_EXTENSIONS.md) |
| [dynamic_application.hpp](../include/vehicle/dynamic_application.hpp)、[dynamic_fuel.cpp](../src/dynamic_fuel.cpp)、[dynamic_recording.cpp](../src/dynamic_recording.cpp) | 动态燃油应用、求解与记录；见 [DYNAMIC_FUEL_MODEL](DYNAMIC_FUEL_MODEL.md) |
| [headless.cpp](../src/headless.cpp)、[desktop.cpp](../src/desktop.cpp) | CLI 与原生 Qt 入口；UI 发送命令/消费快照，求解状态由 worker 管理 |
| [paired_experiment.cpp](../src/paired_experiment.cpp)、[paired_window.cpp](../src/paired_window.cpp) | 共享配对实验与原生双视窗；见 [双车交接](../tools/design-review/dual-vehicle-handoff.md) |
| [manifest.hpp](../include/vehicle/manifest.hpp)、[manifest.cpp](../src/manifest.cpp)、[experiment_report.cpp](../src/experiment_report.cpp) | 导出身份/重算与离线报告；见 [报告交接](../tools/design-review/experiment-report-handoff.md) |
| [lateral.cpp](../src/lateral.cpp)、[tire.cpp](../src/tire.cpp)、[road.hpp](../include/vehicle/road.hpp) | 受限横向/轮胎与共用道路几何；见 [LATERAL_MODEL](LATERAL_MODEL.md)、[ROAD_GRADE_MODEL](ROAD_GRADE_MODEL.md) |
| [aero.cpp](../src/aero.cpp)、[aero adapter](../adapters/aero/README.md)、[pressure_surface_import.cpp](../src/pressure_surface_import.cpp) | 图谱消费与局部压力导入；适用域见 PHYSICS_AERO_STATUS |
| [vehicle_scene.cpp](../src/vehicle_scene.cpp)、[desktop_theme.hpp](../src/desktop_theme.hpp)、[scientific_colormap.hpp](../include/vehicle/scientific_colormap.hpp)、[smoke_geometry.hpp](../include/vehicle/smoke_geometry.hpp) | 原创场景、主题、标量颜色与烟流示意；不是 CFD 或车辆参数来源 |
| [adapters](../adapters/)、[tests](../tests/)、[CMakeLists](../CMakeLists.txt)、[tools](../tools/) | 外部格式/后端边界、测试定义、注册与脚本；可选后端是否可用须另查 ENVIRONMENT 和实际运行证据 |

物理与记录语义不能从画面推断：参数来源与验证状态分开，接受步原子提交，拒绝步不重复累计；legacy 与 extended 能量身份不能混用。共用约定以项目指令为准。

## 4. 继续工作与历史入口

[2026-10-18 交接](https://github.com/leopold1989/indigit-cat/blob/40b2c7790c520db00cfb2cf53e60890162e591cd/docs/AGENT_HANDOFF.md)中的 `50ceeb4`、[REV-020](reviews/REV-020.md) 与 [EVD-009](evidence/EVD-009.md)只对应当时的七轮改动。历史测试、当时未运行的检查和今天的证据须按提交分别读取。

[2026-10-11 完整交接原文](archive/2026-10-18/original/docs/AGENT_HANDOFF.md) 保存当时用户选择、`de03326` 工作区、37/37及W1注记、G80视觉/物理细节、历史命令/截图和旧工具调查。“未提交”“无manifest”“无format目标”等只属于当时快照；不据此判断今天的工程，也不把旧第三方安装或目录视为当前可用。原文写明 BMW 330i 与后驱 Tesla Model 3 首期基线保留、G80 不替换该基线；该句只属于当时快照。2026-12-02 所有者决定：这两款退出现行实车验证 / 参数基线。现行外形仍为原创程序几何（`original-sculpted-fastback-display-v1` / `original-sculpted-fastback-engineering-v2`），不是厂家 CAD，也不再把上述两车当作当前必须对齐的目标。

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="agent-接手文档数字汽车原型"></a>[Agent 接手文档：数字汽车原型](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#agent-接手文档数字汽车原型)
- <a id="1-当前结论与用户目标"></a>[1. 当前结论与用户目标](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#1-当前结论与用户目标)
- <a id="2-必读资料与约束"></a>[2. 必读资料与约束](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#2-必读资料与约束)
- <a id="3-git-与工作区状态"></a>[3. Git 与工作区状态](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#3-git-与工作区状态)
- <a id="4-可用环境与准确命令"></a>[4. 可用环境与准确命令](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#4-可用环境与准确命令)
- <a id="5-代码地图与执行架构"></a>[5. 代码地图与执行架构](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#5-代码地图与执行架构)
- <a id="6-扩展物理必须保持的语义"></a>[6. 扩展物理：必须保持的语义](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#6-扩展物理必须保持的语义)
- <a id="快照csv-易错点"></a>[快照／CSV 易错点](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#快照csv-易错点)
- <a id="7-图形实现与已解决问题"></a>[7. 图形实现与已解决问题](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#7-图形实现与已解决问题)
- <a id="8-实际验证证据"></a>[8. 实际验证证据](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#8-实际验证证据)
- <a id="9-官方参考与未验证信息"></a>[9. 官方参考与未验证信息](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#9-官方参考与未验证信息)
- <a id="10-接手后的优先动作"></a>[10. 接手后的优先动作](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#10-接手后的优先动作)
- <a id="11-可直接交给下一位-agent-的启动提示"></a>[11. 可直接交给下一位 Agent 的启动提示](archive/2026-10-18/original/docs/AGENT_HANDOFF.md#11-可直接交给下一位-agent-的启动提示)

</details>
