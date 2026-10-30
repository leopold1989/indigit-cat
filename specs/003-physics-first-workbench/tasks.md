# Tasks: 物理正确性优先的工程工作台改造

**Input**: `specs/003-physics-first-workbench/` 的 [spec](spec.md)、[plan](plan.md)、[research](research.md)、[data-model](data-model.md)、[contract](contracts/correctness-and-presentation.md)、[quickstart](quickstart.md)。

**Status**: 本轮只生成任务，所有实施项未开始。前置文档已经存在不等于执行期基线、正式编号交接或验证已完成。

**Tests**: spec FR-012明确要求测试。缺陷先RED后修复，新数学行为使用独立oracle；原实现已满足则保留并记录，不为制造RED破坏代码。Qt构建/启动限制未解除，后续Qt用例保持NOT-RUN直至有适用授权。

**Organization**: P1公式与数据→P2响应/安全→P3内容。路径相对仓库根；每任务均指定文件。`[P]`仅表示同一波次不同文件可并行，必须满足先决条件并登记独立工作树；不允许跨优先级抢做视觉功能。

## 任务总览

| 范围 | 数量 | 任务 |
|---|---:|---|
| Setup | 3 | T001—T003 |
| Foundational | 3 | T004—T006 |
| US1 / P1 | 14 | T007—T020 |
| US2 / P2 | 10 | T021—T030 |
| US3 / P3 | 8 | T031—T038 |
| Polish / 集成 | 4 | T039—T042 |
| 合计 | 42 | 12项标记[P] |

## Phase 1: Setup — 执行基线和单写者

目标：准备现有工程，不重新初始化项目，不安装额外依赖或清理用户数据。

- [ ] T001 核对执行时main相对`d02a48e`的增量、工作树和固定工具，创建 `specs/003-physics-first-workbench/validation.md` 记录源码/工具/输入身份及Qt授权状态；引用 `docs/ENVIRONMENT.md`，保留历史三项悬架超时与当前Qt未验证，不把旧通过数迁移到新候选。
- [ ] T002 从核对后的main建立独立实施分支/worktree，在新增 `specs/003-physics-first-workbench/dispatch.md` 登记每个任务的角色、实际模型/effort、文件与ignored输出目录；中央 `CMakeLists.txt`、`src/desktop.cpp`、`src/vehicle_scene.cpp`、公共头与汇总记录指定串行写者，保留 `.codex/.gitignore` 和 `car-data/Mean Results/`。
- [ ] T003 按 `docs/requirements/TEMPLATE.md` 和 `.github/agents/physics-architect.agent.md` 生成正式REQ/DES交接，扫描canonical目录取不复用编号，将实际文件路径、FR/SC映射及授权依据登记到 `specs/003-physics-first-workbench/dispatch.md`；不改 `docs/PRD.md` 或 `docs/ACCEPTANCE_CONDITIONS.md`，不把归档同号文件当批准。

## Phase 2: Foundational — 合同与测量协议（G0）

目标：公式/字段/性能三类证据入口齐备；T004—T006可在T003后独立写不同文件，不提前修改生产代码。

- [ ] T004 [P] 创建 `specs/003-physics-first-workbench/formula-audit.md`，按 `docs/design/SOLVER_CORE_OVERVIEW.md` 和 `docs/design/PHYSICS_AUDIT_2026-10-30.md` 列出本功能涉及的方程、文件/符号、单位/坐标/作用点、所有者、适用域、oracle及预先固定尺度/容差；已修复侧向/姿态问题只列回归，不重复计为新修复。
- [ ] T005 [P] 创建 `specs/003-physics-first-workbench/data-bindings.md`，逐项映射快照、桥、图表、PiP、压力及实测切片的字段/单位/支持性/时间域；严格记录“来源仅official_spec/measured/calibrated/estimated/assumed；来源与验证状态分开”，列明制动液压、水/油温、真实曲轴相位、完整Cd/Cl与下压力缺失，禁止默认值填补。
- [ ] T006 [P] 创建 `specs/003-physics-first-workbench/performance-baseline.md`，按 `docs/ACCEPTANCE_CONDITIONS.md` §1—3固定参考机/适配器、1080p、实际GL尺寸、600帧丢10/3次、1000反馈样本及阈值，补导入/暂停/100次开关/GL重建/队列/内存场景与测量范围；当前不运行Qt，现值写NOT-RUN，后续获准时须在T024—T026修改前用同环境取得原生基线。

**检查点G0**：执行身份、REQ/DES、单写者、公式与数据合同、测量协议可追踪。下述任务引用data-model约束原文，不留给实现者任意猜测。

## Phase 3: User Story 1 — 公式、数据和时间正确性（P1 / MVP）

**Goal**：闭环已知验证缺口，确证缺陷最小修复，并实现可单独测量的展示数学。

**Independent Test**：无Qt解析/守恒/原子性、三项悬架完整结果、导入与展示数学及CLI重算；仅此故事即可交付可审计的正确性增量，不依赖新UI。

### Tests / Evidence First

- [ ] T007 [P] [US1] 核对并仅补缺口于 `tests/simulation_tests.cpp`、`tests/extended_tests.cpp`、`tests/rwd_tests.cpp`、`tests/dynamic_fuel_tests.cpp`、`tests/cycle_tests.cpp`：有符号风阻/坡度、同轴功率、扩展功共轭、制动/滑移耗散、拒步不重复燃油/功、循环功率过零；期望值独立推导，记录到新增 `specs/003-physics-first-workbench/us1-power.md`，新缺陷先保留RED。
- [ ] T008 [P] [US1] 核对并仅补缺口于 `tests/wheel_contact_tests.cpp`、`tests/component_dynamics_tests.cpp`、`tests/lateral_tests.cpp`，验证坐标变换、作用点力矩、接触功率/耗散、外力平衡和拒绝步原子性；保留既有 `component_dynamics.closed_energy`、`rejected_stage_atomicity`，记录新增 `specs/003-physics-first-workbench/us1-contact.md`，不假造参数标定。
- [ ] T009 [P] [US1] 在 `tests/mean_flow_tests.cpp` 补两分量解析旋转场与三层细化，在 `tests/pressure_surface_tests.cpp` 核对负压/绕序/参考点oracle，并回归 `tests/aero_tests.cpp` 的单位/坐标/姿态准入；沿合同C1/C2登记误差尺度，保留遮罩/逆流/partial_surface边界，结果写新增 `specs/003-physics-first-workbench/us1-fields.md`。
- [ ] T010 [P] [US1] 新增 `tests/engine_presentation_tests.cpp`、`tests/telemetry_sample_tests.cpp`，扩展 `tests/studio_model_tests.cpp`，先定义常/线性ω积分、2π机械/4π配气、重复/回退/缺测/跨圈、120点边界和非均匀timeS的独立期望；包含9000RPM采样混叠及慢放身份，记录新增 `specs/003-physics-first-workbench/us1-presentation.md`，不得宣称插值消除混叠。
- [ ] T011 [US1] 按 `tests/component_suspension_tests.cpp` 现有`cost_trial`选择器及三项长测，单独测量阶段/矩阵/接受拒绝步成本并续跑，创建 `specs/003-physics-first-workbench/us1-suspension.md`；保留10s/500样本/原h细化与断言，说明`refinement`内部并发、CTest并行1不代表内部单线程，超时仍记未完成。

### Implementation / Verification

- [ ] T012 [US1] 依据T007的确证问题最小修复 `src/simulation.cpp`、`src/extended.cpp`、`src/rwd.cpp`、`src/fuel.cpp`、`src/dynamic_fuel.cpp`、`src/cycle.cpp` 中实际命中的文件，保留受力/功率口径和公共步提交；每修复对齐RED与合法对照；无缺陷则在 `specs/003-physics-first-workbench/us1-power.md` 记录保留及证据，不强改公式。
- [ ] T013 [US1] 依据T008/T009只修复已复现的接触/场数据问题，范围为 `src/wheel_contact.cpp`、`src/component_dynamics.cpp`、`src/lateral.cpp`、`src/aero.cpp`、`adapters/flow/mean_flow_import.cpp`、`include/vehicle/pressure_surface.hpp`；保留源坐标/单位/准入、拒步原子性及partial_surface限制，结果分别回填两个对应US1记录，无缺陷不重构。
- [ ] T014 [US1] 根据T011确证问题最小修改 `src/component_suspension.cpp` 和必要的 `tests/component_suspension_tests.cpp`，区分计算成本与数学错误，禁止放宽容差或缩短用例；修复后完成三项，若无缺陷且T011已完整通过则保留实现和适用证据；若仍受预算/模型问题阻塞就在 `specs/003-physics-first-workbench/us1-suspension.md` 明示G1未通过，不用短测替代。
- [ ] T015 [US1] 新增 `include/vehicle/engine_presentation.hpp` 通过T010相位oracle，遵守“不以当前RPM乘总时间；720°配气周期；每个已接受时间区间最多累计一次”、“缺测/断点不跨缺口积分，恢复先锚定；回退/换实验复位”；按合同C2实现常/线性ω积分，教学输入沿现有5/15/30RPM或90°单步，与快照派生估算分开，不扩科学schema或回写求解器。
- [ ] T016 [US1] 新增 `include/vehicle/telemetry_sample.hpp` 通过T010数据oracle，逐条遵守“timeS有限且>=0；runId变化或时间回退开启新段；同时间刷新不追加样本”、“缺失/不支持/过期/错误不填0；有效值必须有限；内部单位为SI”、“每条曲线最多120点；缺测保留断点；横轴为timeS，不是样本序号”；`availability`为`available/missing/unsupported/stale/error`之一，`value`可缺失且单位、轴端位置、source和reason与值关联，来源仅official_spec/measured/calibrated/estimated/assumed；“重复time但内容冲突须诊断，不当新时间采样；缺少runId/time时不追加历史”，不建立泛型数据总线。
- [ ] T017 [US1] 由集成者串行更新 `CMakeLists.txt`，注册无Qt的`presentation.engine_phase`和`presentation.telemetry_samples`及其可执行目标，保持旧测试注册和纯核心依赖；用 `specs/003-physics-first-workbench/quickstart.md` 的枚举确认两项真实存在，未来Qt测试不混入OFF配置。
- [ ] T018 [US1] 按 `specs/003-physics-first-workbench/quickstart.md` 在新候选执行相关无Qt测试和 `dynamic_recording.*` / `cli.replay_determinism`，确认三项悬架完整结果适用最终受测源码/二进制；T011/T014后相关代码或输入改变才重跑，保存hash/结果到 `specs/003-physics-first-workbench/validation.md`；同环境旧合法场景按原重算合同比较，明确公式修复预期改变字段，不将差异藏在排除列表。
- [ ] T019 [US1] 汇总五份US1记录，更新 `specs/003-physics-first-workbench/formula-audit.md` 与 `docs/design/SOLVER_CORE_OVERVIEW.md` 的当前说明；实际修改模型才更新对应模型文档，保留历史审计原件、未验证/缺失及假设，不提升冻结状态。
- [ ] T020 [US1] 在 `specs/003-physics-first-workbench/validation.md` 逐项判定SC-001—003及G1，所有已确认公式/数值失败和三项超时均须有闭环；保存源码/输入/二进制身份、受影响格式检查和推送提交，缺项保持G1未通过并停止依赖实施，不宣称整车科学验收。

## Phase 4: User Story 2 — 流畅、稳定与保存安全（P2）

**Goal**：正确性通过后验证真正的GUI消费链，消除确证生命周期问题并测量性能。

**Independent Test**：实际候选Qt窗口/工作线程/GL/失败保存场景及冻结测量；无原生证据不能关闭本故事。T021—T027可准备源码，禁止Qt限制下执行Qt命令。

### Tests First

- [ ] T021 [P] [US2] 新增 `tests/mean_flow_import_scene_tests.cpp`，覆盖合法场后坏包、启动前/运行中取消、清除、连续新请求、关窗口、销毁场景和旧代次迟到，检查原场身份、worker退出及候选提交；使用真实VehicleScene/Qt事件循环与bounded假设夹具，不把未运行测试写通过。
- [ ] T022 [P] [US2] 扩展 `tests/card_panel_bridge_tests.cpp` 和 `tests/dynamic_session_tests.cpp`，验证时间样本接口兼容、缺失/回退、宿主销毁/线程错误、暂停/重置、容量满/写盘失败和科学记录不丢样；仅对缺陷要求RED，保留既有边界与状态机。
- [ ] T023 [P] [US2] 扩展 `tests/tunnel_qt_test.cmake` 的原生场景调度与结果检查，明确合法/失败上下文、隐藏重现、GL重建和100次开关/切换循环需要的资源计数与证据字段；复用当前lifecycle/fallback/timing入口，缺少场景在T026补齐，不用脚本退出0冒充窗口验收。

### Implementation / Native Gate

- [ ] T024 [US2] 按T021缺陷最小修复 `src/vehicle_scene.cpp` 和 `src/vehicle_scene.hpp` 的导入生命周期，严格保持“每批最多24片；仅一个worker；仅保留最新待处理请求；旧代次不得提交”；解析/示踪不进GUI，取消与join正确、失败保留原场，已有满足路径不重复重写。
- [ ] T025 [US2] 在 `src/desktop.cpp`、`src/card_panel_bridge.cpp`、`src/card_panel_bridge.hpp` 接入T016结构化时间样本并保持旧`speedHistory`属性合同，限定显示缓存/事件排队；根据T022修复确证的宿主/暂停/重置/保存问题，不改科研日志背压、schema或私自丢样。
- [ ] T026 [US2] 依据T023与实际剖析在 `src/vehicle_scene.cpp`、`src/model_studio.cpp` 补GL/worker/队列诊断及最小缓存/释放修复，避免每帧网格/资源重建和阻塞I/O；保留同窗口OpenGL与上下文生命周期，不新增引擎；无性能证据不作猜测性重构。
- [ ] T027 [US2] 串行更新 `CMakeLists.txt` 注册拟新增`flow.qt_import_lifecycle`及目标，沿已有QtTest和Windows原生入口；保持 `VEHICLE_DESKTOP=OFF`不启Qt，更新 `specs/003-physics-first-workbench/quickstart.md` 为实际注册名称和包路径。
- [ ] T028 [US2] 仅在后续明确获准的构建机按 `docs/ENVIRONMENT.md` 编译/部署同候选Qt，与T024—T026修改前登记的原场景基线比较，执行T021—T023及现有card/pressure/session/GL原生矩阵和100次循环，记录对象/worker/GL计数、内存/队列、原始日志到新增 `specs/003-physics-first-workbench/us2-native.md`；缺修改前数据不得宣称性能改善，未获授权或未执行保持NOT-RUN。
- [ ] T029 [US2] 按 `specs/003-physics-first-workbench/performance-baseline.md` 和 `tools/perf/analyze-frames.ps1` 实测固定场景三次渲染/1000反馈及legacy/extended实时比，补导入负载、实际帧间隔/可见反馈/高水位；每次分别判定冻结门，失败回到T024—T026对应根因，不改阈值，原件写入新增 `specs/003-physics-first-workbench/us2-performance.md`。
- [ ] T030 [US2] 在 `specs/003-physics-first-workbench/validation.md` 判定SC-004—005/G2，汇总失败处置、当前包hash和推送提交；任何崩溃/死锁/数据损失/无界增长/性能失败或Qt未执行都不能关闭G2，P3生产增强保持等待。

## Phase 5: User Story 3 — 工程内容与清晰现代界面（P3）

**Goal**：G1/G2满足后，在既有架构上增强可解释内容和完整工作流。

**Independent Test**：同实验从配置到导出全流程，真实时间图/缺测/模式/动力学身份、DPI键盘、几何及受影响性能可复验。

### Tests First

- [ ] T031 [P] [US3] 在 `tests/card_ui_native_tests.cpp`、`tests/desktop_card_ui_test.cmake` 准备实际图表/卡片的非均匀时间、缺测断线、切实验、冻结/未应用配置、缺失指标及键盘/DPI场景；期望值来自T005合同，不只检查控件存在。
- [ ] T032 [P] [US3] 在 `tests/studio_model_tests.cpp`、`tests/tunnel_geometry_tests.cpp` 准备动力模式/慢放/相位重置及新修改实体的圆角、法线、厚度/扫掠间隙检查；复用已完成几何与教学oracle，不把新视觉内容当真实厂家几何或制造认证。

### Implementation / Acceptance

- [ ] T033 [US3] 修改 `qml/TelemetryChart.qml` 及必要的 `src/card_panel_bridge.cpp` 接线，按实际timeS绘制单位/坐标轴、缺测断线和独立实验段，保留120点上限/旧属性及“仅UI历史、非科学记录”；不在QML计算物理量，不额外复制全部科研时序。
- [ ] T034 [US3] 在 `src/vehicle_scene.cpp`、`src/vehicle_scene.hpp`、`src/model_studio.cpp` 消费T015相位，分别提供既有教学与明确标注的快照派生显示估算，复用四冲程几何/配气；9000RPM不是红线，慢放倍率可见，缺匹配几何/数据则维持示意，EV不显示燃烧/凸轮。
- [ ] T035 [US3] 在 `qml/CardPanel.qml`、`src/desktop.cpp`、`src/card_panel_bridge.cpp` 完成现有配置→检查→冻结→观察/回放→比较→导出入口与状态说明，逐项应用T005字段支持性；风洞示意/实测/压力身份不混用，不显示假水油温、液压或完整气动系数，保留数据保存和错误可达。
- [ ] T036 [US3] 在 `src/desktop_theme.hpp`、`qml/Card.qml`、`qml/ActionButton.qml`、`include/vehicle/tunnel_geometry.hpp` 及必要 `src/model_studio.cpp` 调整信息层级、焦点和低动态控制，沿用 `src/desktop_font.hpp` 离线字体；新增/修改风洞实体圆角≥0.0005m、光滑法线/间隙检查，禁止引入大面积实时模糊或全新渲染依赖。
- [ ] T037 [US3] 在有适用Qt授权的构建机执行T031/T032对应真实工作流、100/125/150%DPI/键盘/低动态和动力相位/暂停/切片场景，重跑新增内容影响的帧预算与生命周期，结果写新增 `specs/003-physics-first-workbench/us3-native.md`；缺视觉/性能原件不写完成。
- [ ] T038 [US3] 在新增 `specs/003-physics-first-workbench/delivery.md` 逐项映射SC-006及G3，说明操作入口、现有/新增能力、时间/数据边界与未完成项，记录提交/包身份；新内容不得回退G1/G2，不将概念图或历史截图当本候选验收。

## Phase 6: Polish & Cross-Cutting Concerns — 集成与交付

- [ ] T039 更新 `docs/CODE_INDEX.md`、`docs/README.md` 和 `specs/003-physics-first-workbench/delivery.md` 的真实文件/符号/测试入口，检查链接；只记录已有证据，不改冻结状态，不把拟新增API留成已完成。
- [ ] T040 按 `specs/003-physics-first-workbench/quickstart.md` 对最终集成候选运行受影响无Qt/获准Qt回归与 `CMakeLists.txt` 的format-check，必要时完整回归一次；在 `specs/003-physics-first-workbench/validation.md` 保存提交/二进制/输入hash和完整失败清单，零发现与NOT-RUN不得关闭完成门。
- [ ] T041 按 `docs/AGENT_AUTOREVIEW.md` 将实际diff/status和原件交给不同家族的simulation-reviewer及twin-validation-pm，实际REV/EVD路径登记 `specs/003-physics-first-workbench/dispatch.md`，处置意见写 `specs/003-physics-first-workbench/delivery.md`；账号不可用保留未经独立复核，不静默换模型、不以同族意见提升科学状态。
- [ ] T042 检查远端main最新状态，按依赖集成并普通提交推送每个已完成增量，更新 `specs/003-physics-first-workbench/delivery.md` 的代码/证据提交身份并回读远端；未完成Qt/独立门与对应任务保持未勾选，发布状态如实说明，保留原始数据/他人改动，不强推或重置覆盖。

## Dependencies & Execution Order

```mermaid
flowchart LR
  S[Setup T001–003] --> F[Foundation T004–006 / G0]
  F --> A[US1 T007–020 / G1]
  A --> B[US2 T021–030 / G2]
  B --> C[US3 T031–038 / G3]
  C --> D[Integration T039–042 / G4]
```

- T001→T002→T003；T004/T005/T006同波并行，三者完成才能进入US1。
- US1：T007/T008/T009/T010可并行；T011长测独占构建输出和重负载时间段。T012依赖T007，T013依赖T008+T009，T014依赖T011，T015/T016依赖T010；T017在四组测试/接口确定后串行注册，缺实现测试可先以临时明确链接命令获得RED。T018等待T012—T017，T019→T020。
- US2：G1后T021/T022/T023可并行准备；T024依赖T021，T025依赖T022，T026依赖T023且与T024共享scene必须串行；T027等候注册输入齐备；T028→T029→T030。获准Qt后先按T006在修改前采基线并运行最小复现，再改T024—T026；未获授权只能准备测试/诊断，不能凭猜测优化。最终整套QA不是测试首次运行。
- US3：G2后T031/T032可并行；T033依赖T031，T034依赖T032，T035依赖T033/T034，T036与其共享文件故串行；T037→T038。实现前在获准环境运行相应用例，新增行为/缺陷保留RED。
- T039→T040→T041→T042；T041不可用时开发增量可如实推送，但任务/独立完成声明不能关闭。每个故事完成即可提交推送，不等到T042才保存工作。

## Parallel Execution Examples

| 波次 | 可并行任务 | 独占文件与限制 |
|---|---|---|
| Foundation | T004 / T005 / T006 | 各自公式台账、字段映射、性能协议；不同时写validation/dispatch |
| US1 | T007 / T008 / T009 / T010 | 纵向测试、接触测试、流/压力测试、展示数学测试各自独占；每实例独立worktree/build，不并行修改CMake |
| US2 | T021 / T022 / T023 | 新导入测试、桥/session测试、Qt测试调度文件互不重叠；scene生产实现串行 |
| US3 | T031 / T032 | 卡片原生测试与教学/几何测试互不重叠；后续desktop/scene/bridge共享实现串行 |

任一并行者不覆盖他人修改；需要扩大文件范围先更新dispatch并等待原写者交接。并行测试编写不等于可并行运行所有重负载性能测试。

## Implementation Strategy / MVP

MVP为T001—T020：给出公式/数据/相位合同与完整数值证据，不需要新桌面效果。G1未闭环就保持数值优先；G2未完成不提前做P3视觉增强。Qt限制仅影响需要它的未来任务，当前文档生成和无Qt实施可独立开展。

所有任务使用pass/fail/not_run、实际提交/日志和原因，不按“写完代码”勾选需运行的验收项。UI暂未编译、跨家族入口不可用或科学参考缺失时，如实保留限制；不得为了任务全勾而放宽门槛。每项增量完成后推送，最终按用户要求集成main。
