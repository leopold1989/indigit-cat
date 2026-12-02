# Agent 接手入口

更新：2026-10-18。项目是未校准的 C++20/Qt 车辆降阶原型；完整科学平台仍为目标。本文提供阅读顺序和源码定位，任务优先级见 [NEXT_STEPS](NEXT_STEPS.md)，文档分类见 [docs/README](README.md)。

## 1. 先读什么

1. [AGENTS](../AGENTS.md) 与 [项目指令](../.github/copilot-instructions.md)：角色写入范围、物理约定、交接与独立性红线。
2. [ENVIRONMENT](ENVIRONMENT.md)：参考机工具、固定版本、构建入口及已知失败；不能假定当前 checkout 自带这些工具。
3. [PRD](PRD.md)、[ACCEPTANCE_CONDITIONS](ACCEPTANCE_CONDITIONS.md)：范围和冻结门槛；[ARCHITECTURE](ARCHITECTURE.md)：边界与目标设计，候选技术不等于已接入。
4. [PROJECT_SUMMARY](PROJECT_SUMMARY.md)、[PHYSICS_AERO_STATUS](PHYSICS_AERO_STATUS.md)、[NEXT_STEPS](NEXT_STEPS.md)：分别确认五类状态、模型适用域和当前行动。
5. 当前任务对应的 [REQ](requirements/)、[DES](design/)、[复核](reviews/)、[证据](evidence/)；涉及委派再读 [MODEL_ROUTING](MODEL_ROUTING.md)。

先执行只读的 `git status --short`、`git log -5 --oneline` 核对工作区和提交身份，保留其他作者改动。不能把本文的固定快照直接当作未来 HEAD 或远端同步证明。

## 2. 本次交接的版本与证据边界

| 项 | 可核对事实 |
|---|---|
| 七轮最终源码 | `50ceeb4d7a24eb10fd479c5cb054354cccfbf06c`；对应 [REQ-025](requirements/REQ-025.md)、[源码交接](../tools/design-review/seven-round-handoff.md) |
| 本轮整理前文档交接 | `8752261`；后续文档提交不会改变被测源码/二进制的身份 |
| 当前开发复查 | [REV-020](reviews/REV-020.md)：GPT 家族静态复查未发现未处理的高置信阻断；不是跨家族最终把关 |
| 当前执行 | [EVD-009](evidence/EVD-009.md)：七轮 CMake/C++/CTest、原生 Qt、真实 QA、截图/性能均 NOT-RUN；仅 Windows PowerShell5.1 合成证据夹具直接自检退出0，不增加 CTest 通过数 |
| 历史执行 | [EVD-008](evidence/EVD-008.md)：源码 `9965686`，风洞12/12、全套190/192，两项失败；不能覆盖七轮修正后的源码 |
| 独立性与科学 | 两道最终跨家族把关仍缺；同身份授权数据、冻结方法与独立验证集仍缺。保持未验证/未经独立复核 |

本次仅整理文档，遵守不构建要求；不启动旧二进制、不重算历史测试，不升级冻结状态。参考机早期158/158及格式失败的适用版本见 ENVIRONMENT；历史卡的原件未在此工作树复核，详见 EVD-009。

## 3. 稳定源码地图

以下路径按本次实际文件核对，职责描述不表示本轮运行通过。模型方程、schema 和参数细节以专门文档与代码为准。

| 文件/组件 | 定位用途 |
|---|---|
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

当前任务和待验清单以 NEXT_STEPS 为准；工程执行获准后按 ENVIRONMENT 与对应功能交接验证，提交实际版本、命令、退出码、原生原件及失败路径。没有运行证据就保留 NOT-RUN；没有不同家族最终结论就保留“未经独立复核”。源码入库、推送 main、软件执行和科学验收分别记录。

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
