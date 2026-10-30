# Implementation Plan: 物理正确性优先的工程工作台改造

**Feature ID**: 003-physics-first-workbench

**Date**: 2026-10-30

**Spec**: [spec.md](spec.md)

**Baseline**: `d02a48ed6e78b9b286cb041ec17e1516eaa919c8`，已fetch确认main与origin/main无差异。

**Stage**: 已确认分析方案的设计细化与任务生成；产品源码未修改。

## Summary

先核对已有求解/数据边界、补三项悬架未完成验证、建立最小显示数学合同；再修复有证据的导入/快照/Qt/GL/保存问题并通过构建机原生可靠性和性能门；最后完善时间曲线、动力观察和工程工作流。不迁移框架，不改变现有记录身份。

## Technical Context

- **Language/Version**: C++20；文档UTF-8；辅助验证只用现有Python3.12.6标准库/PowerShell。
- **Dependencies**: CMake/CTest3.31.6、Ninja、MinGW13.1.0、Qt6.8.3 Widgets/OpenGLWidgets/Qml/Quick/QuickWidgets及已有QtTest、clang-format23.1.3；以 [ENVIRONMENT](../../docs/ENVIRONMENT.md) 为准，不新增必需工具。
- **Architecture**: 求解器→应用层接受快照/科研记录→GUI桥→QML/QOpenGLWidget；UI不拥有可变求解器。
- **Storage**: CSV/manifest/JSON不变；显示历史非科研记录；原件留ignored build，仓库提交结果和身份。
- **Platform**: Windows桌面，核心可无Qt构建。本轮不构建/启动Qt；后续须有适用授权，不以offscreen/源码检查代替原生验收。
- **Testing**: 既有CTest+有意义的解析/反例；已存在和拟新增入口分列 [quickstart.md](quickstart.md)。
- **Performance**: 沿冻结方法：1080p、600帧丢前10、3次各P95≤16.7ms；1000反馈样本P95≤100ms；legacy/extended 600s/1ms场景实时比≥1。高精度悬架只报告工作量，不强加实时目标。

## Constitution Check

`.specify/memory/constitution.md`仍为模板，本轮不修改、不把占位符当规则。遵守 [AGENTS](../../AGENTS.md)、[项目契约](../../.github/copilot-instructions.md)、[PRD](../../docs/PRD.md)、[冻结验收](../../docs/ACCEPTANCE_CONDITIONS.md)。保留SI/坐标、五类来源、力唯一所有权、标定/验证分离和状态权限。

按 [MODEL_ROUTING](../../docs/MODEL_ROUTING.md) 分派：GPT-6.1 Sol high需求/设计/实现，DeepSeek Flash high复核/证据，构建low。既有账号不支持DeepSeek的限制不能以同族回退关闭；独立性不足允许有界开发，但不允许独立/科学完成声明。

## Implementation Decisions

### D1 — 先证据后修改公式

限定基础纵向、扩展/后驱/燃油功率、侧向/轮胎/接触、部件/悬架、AeroMap及此次展示消费。已正确实现仅回归，缺陷先RED再最小修复；新测试不用生产函数算期望。模型缺失不冒充实现错误，增加自由度另立需求。

悬架保留10s/500样本及原断言；先用已有`cost_trial`可执行选择器归因（非CTest名），记录阶段/矩阵/拒步/输出成本。`refinement`内部并发三个层级，CTest并行1不等于内部单线程。加运行预算不改科学门槛；无证据不换积分器/调松容差。

### D2 — 最小时间与遥测合同

新增标准库 `include/vehicle/engine_presentation.hpp` 管理展示相位，区分独立教学与接受快照派生估算，不扩求解器/科学schema。对明确线性插值的ω用梯形积分，线性ω解析oracle验证；稀疏UI样本只能称“快照派生显示估算”。缺测/断点停止积分并重新锚定，实验变化/时间回退复位；禁止RPM×总时间。复用已有四冲程几何及720°/半速凸轮。

新增标准库 `include/vehicle/telemetry_sample.hpp` 提供少量明确字段与带时间有界历史，复用Snapshot/ExtendedSnapshot，不建通用数据总线。保留QML120点容量，缺测断线。桥既有`speedHistory`不静默改类型，新增结构化属性连接图表；现有Widgets600点仍是显示历史。单位转换仅在显示边界，不把制动力/聚合温度/CdA冒充缺失指标。legacy/extended/dynamic功率关系按各自模型身份核查。

### D3 — 测量驱动的生命周期与性能修复

风洞已有候选、generation、单worker、取消和join；先真实测试，只改失败/剖析证明的问题。读取/解析/轨迹预计算不回GUI；worker不捕获场景裸指针，成功候选在GUI提交。GL缓存/释放保留，同窗口图形API一致，不迁移Quick3D。

显示事件与历史有界，科研记录独立背压/明确失败。真实QA覆盖坏QML/GL、导入取消关闭、记录满/写盘失败、暂停/重置、100次生命周期循环。记录对象/worker/GL资源/队列计数及内存，不安装新分析器。不得用减小物理工作量、丢科学样本或隐藏错误提速。

### D4 — 内容由G1/G2解锁

复用QML布局、主题、离线思源黑体、Model Studio及PiP。先时间曲线/身份，再动力内容和工作流。教学I4不自动匹配任意发动机，EV无配气/燃烧指标。道路轮转/位移来自接受快照；风机是assumed映射，实测仍两分量平均流。新增/修改风洞实体圆角≥0.0005m，保留离散验证局限。

## Gates / Order

| 门 | 条件 | 阻断规则 |
|---|---|---|
| G0 | 基线、正式REQ/DES引用、单写者、合同/测量协议齐全 | 不满足不改生产代码 |
| G1 | US1软件回归、三项悬架完整结论、公式/数值已确认问题全部处置 | 失败或超时未闭环可只读准备P2，不标P1完成、不提前做装饰增强 |
| G2 | 真实Qt异常/生命周期/冻结性能通过，无未解崩溃/丢数据/无界增长 | 未获Qt授权或未执行保持NOT-RUN，不开始P3生产增强；可准备其设计 |
| G3 | P3原生工作流/视觉/可访问性与受影响性能复验完成 | 源码或浏览器图不能代替Qt效果 |
| G4 | 集成回归、复核证据处置、提交/远端身份一致 | 缺独立家族/参考证据保留未经独立复核/未验证，不改科学状态 |

G1—G3只属本功能工程门，不关闭整车/CFD科学门。任务生成不执行这些未来门，所有实施任务保持未勾选。

## Project Structure / Ownership

| 范围 | 既有路径 | 拟新增源码 |
|---|---|---|
| 纵向/功率 | `src/simulation.cpp`, `src/extended.cpp`, `src/rwd.cpp`, `src/fuel.cpp`, `src/dynamic_fuel.cpp`, `src/cycle.cpp`及对应测试 | 无新求解器 |
| 接触/悬架/气动 | `src/wheel_contact.cpp`, `src/component_dynamics.cpp`, `src/component_suspension.cpp`, `src/lateral.cpp`, `src/aero.cpp`, `adapters/flow/mean_flow_import.cpp` | 仅确证缺陷补丁 |
| 显示数学 | `include/vehicle/studio_model.hpp`, `include/vehicle/tunnel_presentation.hpp` | `include/vehicle/engine_presentation.hpp`, `include/vehicle/telemetry_sample.hpp`, `tests/engine_presentation_tests.cpp`, `tests/telemetry_sample_tests.cpp` |
| GUI | `src/desktop.cpp`, `src/card_panel_bridge.hpp`, `src/card_panel_bridge.cpp`, `src/vehicle_scene.hpp`, `src/vehicle_scene.cpp`, `src/model_studio.cpp` | `tests/mean_flow_import_scene_tests.cpp` |
| 内容 | `qml/TelemetryChart.qml`, `qml/CardPanel.qml`, `qml/Card.qml`, `qml/ActionButton.qml`, `src/desktop_theme.hpp`, `src/desktop_font.hpp`, `include/vehicle/tunnel_geometry.hpp` | 优先复用组件 |
| 构建/验证 | `CMakeLists.txt`, `tests/tunnel_qt_test.cmake`, `tools/perf/analyze-frames.ps1` | 测试注册由集成者串行负责 |

执行期在`dispatch.md`登记实际worktree、分支、任务号、文件及输出目录；本轮仅root写本功能文档。`src/desktop.cpp`、`src/vehicle_scene.cpp`、CMake、公共头与汇总文档不得并行多写。正式REQ/DES/REV/EVD实施时扫描canonical目录分配下一号，不预占或复用归档号。

## Delivery

见 [tasks.md](tasks.md)。按故事增量提交，先定向再集成验证，不无理由重复全量。历史283/286及11/11不能当新候选证据；未运行写NOT-RUN。完成增量推送，最终main普通提交/快进或正常合并，不强推、不提交用户原始数据。
