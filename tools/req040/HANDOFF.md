# REQ-040-UI 实现登记与交接

- 日期：2026-10-25；用户批准需求 SHA256：`31da99d0c3720865984b50920e0e1425caea5521b167f7e306fc3e40d381b664`。
- worktree：`C:/Users/94720/.codex/worktrees/req040-qt-layout/数字汽车`；分支：`codex/req040-qt-layout`。
- 改前源码基线：`105f48ab8aebff8da84e7b0d102cd39bcac40db1`（fetch 后 origin/main），作为统一验证阶段可重建的基线。原主工作区保持原样；其 DrivAer 未提交改动不在本增量中。
- 唯一实现写者：本聊天 cpp-implementer，gpt-6.1-sol / high。已核对当前聊天状态及 worktree：没有其他 active 桌面写者；其他任务的不同 worktree 保留。
- 独占写入：`src/desktop_theme.hpp`、`src/desktop.cpp`、`tests/desktop_ui_test.cmake`、`src/vehicle_scene.cpp`、`src/vehicle_scene.hpp`；本交接目录 `tools/req040/`。`CMakeLists.txt` 仅三项布局测试的执行时限纳入本实例串行修改（2026-10-25：五尺寸/四工作区/顶底/交互截图数量增加）；不新增测试入口。`src/desktop_workbench.hpp` 暂不修改。
- 依赖：既有 C++20、Qt 6.8.3 Widgets/OpenGL、项目 MinGW/Python/CMake/LLVM。无新依赖；独立 worktree 使用共享 SDK 只读，不改 V: 映射，不共享生成目录。
- 批准 REQ 原字节复制到本树，仍由 requirements-analyst 持有；不更改批准内容。工程 UI 任务按 REQ §1.2 跳过新增物理 DES。
- 时序：全部产品代码及测试代码完成后，固定同一候选，再交 build-runner (deepseek/deepseek-v4-flash / low) 统一执行；开发中不运行测试、UI、DPI、截图或性能测量。
- 统一验证：三项 desktop.ui_layout*（九组合 + 1200×800、1920×1080 + 900×495 最小约束）；工作区/相机/会话/导入导出；集成 CTest、format-check；原有性能入口。改前/改后源码、二进制、环境、逐项 JSON、截图、字体/颜色和状态不变证据一并交接。
- 独立复核：simulation-reviewer (deepseek/deepseek-v4-flash / high)；证据链同家族，按 MODEL_ROUTING §4 记录“两关同族 / 未经独立复核”，不升级科学状态。
- 开发状态：产品代码与测试代码已补齐，进入统一验证阶段。开发中只读源码、静态审阅、clang-format 写入格式和 git diff --check；未执行构建、测试、原生 UI、DPI、截图或性能。

## 改动与不变项

追加独占范围（统一回归失败后，2026-10-25）：`src/paired_window.cpp` 仅视口页与外框布局间距。旧 760×640 双车原生断言因 11 pt 字体挤压 scene 高度而失败；保留原字体、操作、导出和 viewport ≥40% 断言，缩小两层布局间隙恢复视口空间。本实例为该文件唯一写者；不修改 PairSession/配置/命令/记录代码。

- U1–U3：背景 #181a1e、面板/HUD #1d2024、输入 #22252a；正文 #dee3e8、次级 #c6cdd5、辅助 #b1bac4；青色 #46d1d9、hover #7be1e7、深色按钮文字 #132226；警告/错误沿原语义色。正文/控件/自绘 HUD 11 pt，品牌 16 pt、指标 17 pt、比较页标题 14 pt 粗体。现有系统 Microsoft YaHei UI，实际 fallback/font metrics 由候选原生报告确定。
- 间距：主布局边缘 12/8、间隔 6；表单纵间距 12；同类面板圆角 7、按钮 5、输入 4；无新图标库、字体、动画或装饰渐变。指标及科学曲线/温度映射的语义色不作为第二品牌色。
- U4–U7：默认 1496×999，最小 1200×760；侧栏初值/未调整恢复 360，拖动范围最小 320、最大 420 或按实际 scene 包装开销收窄；约束按 scene 控件 / splitter 主内容区计算；折叠不发求解命令。操作/状态在侧栏 scroll 之外，11 pt 度量驱动控件高度。
- U8：默认 HUD 保留实时状态/速度/时间、assumed/未校准、未验证/非 CFD/下压力/Cp 缺失及来流；顶部同时保持实车数据缺失摘要。详细模型/几何/热读数与原温度教学色标迁至“显示详情”可滚动证据块；全部原说明保留，帮助单独按需展开。压力色标、力向量数值和三维材质/几何未改；错误 smoke reason 保持可见全文换行。
- U9：无领域/求解/能量/记录/实验生命周期改动。新增原生回归记录暂停快照全部 motion 字段、配置来源账本、接受记录数及事件；运行布局操作只允许显式 Start/Pause 两条新增事件。

## build-runner 统一执行合同

1. 本文件所在 worktree 为唯一候选。先记录 commit/tree、全部改动和文件哈希、批准 REQ 哈希、编译器/Qt/LLVM/屏幕/DPI；所有输出写入本 worktree 独立构建/测量目录（不入库）。共享 `D:/数字汽车/tools` SDK 只读，`V:` 保持原映射；可用任务专属 ASCII 路径/别名与显式 CMake 变量，记录实际入口，不引入工具依赖。
2. 现在已到用户允许的统一测试阶段。先编译/部署，再运行三项 desktop.ui_layout*。每项新脚本五个尺寸，前三项对应合同矩阵；四个工作区各顶/底截图、折叠/两端真实 splitter 事件/恢复、显示详情、原告警与导入失败、smoke 颜色保持、相机/焦点、Ready/Paused/Reset 及布局状态隔离；不能删断言或按整体 passed 省略逐项结果。测试时限 180 s / CTest 210 s 是为截图覆盖增加，不改变性能门槛。
3. 运行受影响 desktop.workbench、desktop.workbench_native、desktop.inspection_qa、scene.camera_keyboard、pressure Qt 导入、dynamic_session、paired/export 回归及完整集成 CTest、format-check。保留失败原件；修复由实现者负责。
4. 逐 DPI 记录实际 DPR 与 requested/actual 客户区；不得改 minimumSize、虚拟屏幕、字体或接受被 OS 截断的客户区来凑通过。报告将完整 QWidget 抓图与真实屏幕操作分列；屏幕不能容纳者原生操作 NOT-RUN/受限。JSON、PNG 和实际字体/颜色由本候选产生，不能挪用历史通过。
5. baseline `105f48ab8aebff8da84e7b0d102cd39bcac40db1` 在本候选开发前已冻结；统一阶段重建并取相同 DPR/客户区/配置/暂停快照/相机/图层的改前图（旧 baseline 默认不含新字号/最小值；字体分别登记）。若原入口无法采同尺寸/同状态，逐项记录受限，不冒称配对；不得将历史 PNG 拉伸作 baseline。
6. 性能沿 ACCEPTANCE §2/3：1920×1080、600 帧丢前10、连续3次每次 P95≤16.7 ms；命令反馈3×1000样本 P95≤100 ms；如运行实时比则沿600 s/1 ms/3次既有方法。可用入口 --bench-dir/--bench-frames/--bench-size、--latency-dir/--latency-samples；保留实际 GL 表面、GPU/主显示适配器及 CPU 提交计时限制。真实显示工作区不足/工具缺失者 NOT-RUN。
7. 回传绝对证据路径、实际命令及退出码、所有失败/NOT-RUN、构建/二进制身份；不修代码，不宣称科学验收。后续将这些原件 + diff/status/untracked 一并交 simulation-reviewer。
