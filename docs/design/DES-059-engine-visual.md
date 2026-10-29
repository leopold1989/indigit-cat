# Engine Visual Motion Implementation Plan

> For agentic workers: execute the scoped implementation and targeted checks below, with one writer for each file. Root coordinates integration and native GUI verification.

**Goal:** 让已有原创 I4 发动机的传动运动与四冲程过程在教学速度下更容易观察。

**Architecture:** 保持 `cylinderPose` 为既有机构位姿来源；新增旋转细节和流程提示只读取该位姿及同一个教学相位。Qt 控件控制教学速度、定位与显示开关，不连接车辆 session 或 CFD。新增图形保持固定数量、使用已有 OpenGL immediate-mode 工具，不增加 GPU 资源生命周期或第三方依赖。

**Tech Stack:** C++20，Qt 6.8.3，现有兼容 OpenGL；固定 MinGW 13.1.0 / CMake 3.31.6。

**Spec:** [REQ-057](../requirements/REQ-057.md)

## Global Constraints

- 内部 SI；右手 Z 向上，X 向前、Y 向左；不改变任何力、求解公式或数据来源。
- 所有新增视觉参数为 assumed；科学身份 unvalidated；真实燃烧、流量、温度和功率均不在本轮范围。
- 正文 11 pt、教学 16 pt，920×650 最小窗口；保留 REV-078 的实际绘制边界检查与原生截图。
- 不改 cylinderPose 函数、冻结门槛、实车数据及保存接口；不新增必需工具。
- 5/15/30 为教学 RPM，默认 15；只有一个教学相位，所有新动画共享它。

## 写入登记

基线 `cf51dc0`，分支 `codex/engine-visual-20261029`，工作树 `C:/Users/leiwu/indigit-cat-worktrees/engine-visual-20261029`。

- root：本需求/设计、交付与审核文档、最终构建输出 `build/engine-visual-20261029/`；集成并推送 main。
- cpp-implementer 实例：独占 `src/model_studio.cpp`、`include/vehicle/studio_model.hpp`、`tests/studio_model_tests.cpp`。不改 CMake、求解器或其他控件模块。单元输出独占 `build/engine-visual-20261029/worker/`；不运行 GUI，不写 root 的生成目录。
- 唯一跨家族把关入口仍是 DeepSeek V4 Flash；当前 ChatGPT 账号已明确拒绝，不能用 GPT 家族签发独立 APPROVE。保留未经独立复核。

## Review Focus

- 暂停、单步、速度切换和循环边界是否让多个动画各自漂移。
- 装配/检视/剖切/爆炸与车身视图切换后是否留下可运行但不可解释的时钟。
- 点火/进排气提示是否被误读为科学标量，是否在关闭开关后仍有残留像素。
- 大字与最小窗口下，新增控件、科学说明和底部冲程名称是否完整可见。
- 无效输入、窗口关闭和图形状态恢复是否破坏既有工作台或车辆实验。

## Task 1：发动机展示增量

**Files:** `src/model_studio.cpp`；仅确需可单测的展示映射/时钟小函数时修改 `include/vehicle/studio_model.hpp`；直接相关测试 `tests/studio_model_tests.cpp`。

**Interfaces:** 复用 `cylinderPose(int,double)`、`Stroke`、原图形工具及 StudioWindow。保持 cylinderPose 函数原文不变；新增教学事件与展示尺寸均不传入求解器。外观变化更新 engineId 的展示版本，避免旧导出身份冒充新资产。

- [x] 加入回归并确认旧实现失败：教学速度/单步状态、事件相位及开关、装配态实际旋转；验证既有机构结果未变化。
- [x] 增加原创旋转细节（轮辐、旋转标记、飞轮/可见传动轮）。凸轮与曲轴保持 1:2；爆炸态不得画出穿越已拆开零件的“真实传动带”。
- [x] 增加限量、确定性的进排气路径标记和点火提示；文字为“流程示意，非燃烧/CFD”，默认可见但可关闭。不得使用随机或墙钟独立动画。
- [x] 增加教学 RPM 选择与 90° 单步；单步暂停，变速不改当前相位；保持对象/结构切换暂停；保留 0–720° 定位。
- [x] 补充元数据及真实 QA：暂停像素稳定、同相位重复一致、开关造成可见差异、各教学速度有界推进、最小窗口与字体断言。
- [x] 使用固定编译器执行 studio_model 单测并 format-check；提交自己的三个文件，推送该工作分支，报告实际失败/通过与仍未验证项。

## Task 2：根会话集成与证据

- [x] 在独立新构建目录编译桌面与受影响目标。
- [x] 串行执行 `scene.studio_model`、`desktop.model_studio`、`desktop.inspection_qa`；检查新原生截图与未验证提示。根据实际影响追加检查，不盲目全量重跑。
- [x] 归档代码/二进制身份、原始结果、代表性截图和未关闭项；不把工程验收提升为科学验收。
- [x] 更新 REQ-057 状态，合并最新 main；确认远端提交后交付。
