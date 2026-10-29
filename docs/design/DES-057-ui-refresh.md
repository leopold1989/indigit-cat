# 桌面视觉统一实施方案

> **For agentic workers:** 使用项目 AGENTS 的文件所有权协议执行；原生集成按 executing-plans 留证，QML 为独立并行范围。所有任务都有实际软件验证，不能以设计稿代替运行结果。

**Goal:** 将现有卡片和经典工作台统一为清晰、克制的深色工程界面，突出真实实验状态、车体视图和遥测。

**Architecture:** `src/desktop_theme.hpp` 是展示 token 的唯一来源，既生成 QSS，也通过 `qmlTheme()` 的 QVariantMap 提供给 QML 上下文 `uiTheme`。业务 bridge、求解器和数据契约保持原样。

**Tech Stack:** C++20、Qt 6.8.3 Widgets/Quick/OpenGL，现有构建工具；不新增运行时依赖。

**Spec:** [REQ-055](../requirements/REQ-055.md)。用户此前已授权自主判断与执行，本次具体设计由执行者决定，不把选择记录为用户逐项批准。

**后续范围与结果：** 本文保留最初方案与过程记录。用户追加的统一功能导航、开源字体、涡轮及最终状态以 [REQ-056](../requirements/REQ-056.md) 和 [交付记录](UI-REFRESH-2026-10-29.md) 为准，覆盖原方案的系统字体与模式切换约定。实现、构建、针对性验证和截图已完成；完整 150% 尺寸矩阵与跨家族复核仍保留未完成状态，不能以任务打勾代替验收。

## 参考与设计取舍

- [Dribbble · Musemind AutoPulse](https://dribbble.com/shots/27613046-AutoPulse-Automotive-Dashboard)：采用车辆视图优先、主指标突出及辅助信息分组的层级；公开主图已读取。不复制车辆照片、装饰光晕和画面中的虚构数值。
- [Behance · Gary Gurman AEROX-F1](https://www.behance.net/gallery/250841441/AEROX-F1-AI-Race-Strategist-Telemetry-Suite)：采用深色仪表工作台、网格对齐与清晰遥测区域；页面及设计说明已读取。参考作品的 AI 功能或准确性不是本项目能力。

主平台为 Windows 桌面，矩形窗口、桌面观看距离、中文优先、鼠标和键盘；保留已有 1200×760 / 1920×1080 及 1/1.25/1.5 DPI 验证矩阵。主色为石墨蓝，交互强调薄荷青，警告保留琥珀色并附文字。使用系统字体，遵守 REQ-040 已批准的正文、控件与辅助说明 11 pt；卡片标题 13.5 pt，主指标 25.5 pt。以少量平面层次和 8/12/16 px 间距建立层级，不给数据区域增加高成本模糊。

## 全局约束

- C++20、Qt 6.8.3；无新字体、库、生成器或应用依赖。
- 单位、坐标、数据来源、公式和冻结门槛不变；未验证/缺失仍明确显示。
- objectName、信号/命令、输入校验、生命周期、焦点保护、数据保存语义不变。
- 保留 reduced-motion 开关；动画只用于反馈，不在每帧构造主题。
- 未成功运行的验证不记为通过；历史显示失败保留。

## 写入登记与依赖

基线为最新 main `4ff2740`。根协调者先写本需求和方案，然后按下表执行；同一文件只有一个写者。

| 实例 | worktree / 分支 | 写入范围 | 依赖 |
|---|---|---|---|
| root 实现与集成 | `C:/Users/leiwu/.codex/worktrees/ui-refresh-20261029` / `codex/ui-refresh-20261029` | `src/desktop_theme.hpp`、`src/desktop.cpp`、`tests/desktop_workbench_tests.cpp`；本需求/方案、直接相关验证文档 | 提供下述 token 接口；独占测试、生成目录与集成 |
| QML 实现 | `C:/Users/leiwu/.codex/worktrees/ui-qml-refresh-20261029` / `codex/ui-qml-refresh-20261029` | 现有七份 `qml/*.qml` | 只读本方案；使用 `uiTheme`，不得改 CMake、C++ 或测试门槛 |

共享 SDK 安装于主检出 `tools/.venv`、`tools/qt`，只由 root 维护。独立构建目录位于主检出 `build/ui-refresh-20261029/{baseline,candidate}`；worktree 的构建写权限及系统临时目录存在限制，因此使用这些可写输出目录和各自 `tmp`，不改 ACL，不重映射 V:。

## 共享接口

`vehicle::desktop::qmlTheme()` 返回 `QVariantMap`，在加载 CardPanel.qml 前注册为上下文属性 `uiTheme`；只有展示值，不包含业务状态。

颜色键：`background`、`panelBackground`、`cardBackground`、`inputBackground`、`border`、`inputBorder`、`text`、`secondaryText`、`mutedText`、`accent`、`accentText`、`accentHover`、`buttonBackground`、`buttonBorder`、`buttonHover`、`buttonPressed`、`disabledBackground`、`disabledText`、`disabledBorder`、`selectionBackground`、`focus`、`warningText`、`warningBackground`、`warningBorder`、`chartSpeed`、`chartGrid`。颜色按 `QColor::name()` 传字符串，适用于 QML 和 Canvas。

字号键：`bodyPointSize=11`、`captionPointSize=11`、`headingPointSize=13.5`、`metricPointSize=25.5`。正文使用 `font.pointSize`，不在高 DPI 下反向缩小字号。禁止在 QML 再创建另一份同值调色板。

## 重点复核

1. 窄窗口和 150% DPI 下标题、动作栏、数值编辑器可达，焦点随滚动可见。
2. 禁用、焦点、悬停三种状态有区分；颜色不是状态唯一载体。
3. 缺失值、长诊断和运行失败仍明确显示，不被装饰隐藏。
4. QML 加载失败能按原逻辑回到经典面板；共享主题不能影响错误路径。
5. 改样式后输入冻结、草稿应用、暂停/恢复和保存限制保持。

## 任务

### T1 共享主题与窗口层级

- [ ] 在既有 Qt workbench 测试中新增共享主题可用性及关键文字/焦点对比度检查；运行红灯证据。
- [ ] 完成 `qmlTheme()`、统一 QSS；调整主窗口品牌/状态/视口区域层级，将 `uiTheme` 注入 QML。
- [ ] 用固定工具链构建并运行 `desktop.workbench`、`desktop.card_bridge` 等实际注册的相关测试。
- [ ] 逐文件检查差异后提交。

### T2 QML 卡片与控件

- [ ] 将七个组件的展示颜色和字体迁移到共享上下文，改善运行指标分组、卡片留白、表单和趋势图可读性。
- [ ] 保留命令和输入处理；保留 objectName、空状态、错误诊断、无动画模式和焦点跟随滚动。
- [ ] 不为纯视觉值编写镜像式测试；集成后运行原生 card/fallback 与尺寸/DPI QA，检查真实截图。
- [ ] 子分支提交并推送；由 root 按依赖集成。

### T3 集成、验收与交付

- [ ] 构建未改基线，留取本机 before 图和实际基线失败；再构建候选。
- [ ] 执行受影响 Qt 单元检查、窗口适配、卡片/经典/回退/造型工作台 QA 及固定格式检查，不泛化历史结果。
- [ ] 查看实际 Qt 截图；根据看到的问题修正。软件截图不替代科学验收。
- [ ] 请求项目要求的跨家族复核；入口不可用则记录原始限制并保留未经独立复核。
- [ ] 写入参考、改动与验证文档；提交推送，集成 main 后核对远端提交和路径。

## 执行记录

- 2026-10-29：确认数据已在远程 main；创建两个独立 worktree。Vessel 浏览可用，截图/DevTools 为 Premium 限制，未使用其他浏览器绕行；参考图片通过公开资源读取，产品用 Qt 原生截图。
- 初始准备阶段源码及界面尚未修改；首次清华 PyPI 下载长时间无进展，停止本次进程后换阿里云国内镜像，未放宽版本固定。后续安装与实测另行记录，不把准备状态当作最终结果。
- 已恢复 Python 3.12.6、aqtinstall 3.3.0、CMake 3.31.6、Ninja 包 1.11.1.3、Qt 6.8.3 qtbase/qtdeclarative、MinGW GCC 13.1.0。Python 包使用阿里云，Qt/MinGW 使用南京大学镜像；Qt 官方仅提供校验元数据。清华 Qt 归档 SHA-256 不匹配的失败日志保留，未使用失败包。原版和候选桌面均构建成功。
- 质量工具恢复为固定 clang-format 23.1.3，使用阿里云 `clang-format==23.1.3` wheel，位置 `tools/llvm/python/clang_format/data/bin/clang-format.exe`，包元数据为 Apache 2.0，许可证随包保留。CMake 显式指定该路径；未以全局 21.1.8 替代参考门。初版完整 `format-check` 退出 0。
- 对比度回归：原版输入边界比值 2.2661529568，新版 3.500321；相同新增 C++ 测试在原版头文件下编译执行退出 1，诊断为输入边界不可辨识；候选 `desktop.workbench` 退出 0。隔离红灯探针位于本机 `build/ui-refresh-20261029/contrast-red`，未修改原版源文件。
- 首轮候选 17 项 Qt 检查为 12 通过、5 失败。100% 卡片、故障回退、工作台、造型、检查工具、对比窗口和三个窗口适配均通过。经典布局失败暴露初稿的 12/10.5 pt 与 REQ-040 的 11 pt 合同冲突，已恢复 11 pt，未改测试断言；125% 卡片报告 `QML target clipped: setupApply`，150% 还报告 1920×1080 超过本机可用逻辑屏幕，继续按原门排查。
