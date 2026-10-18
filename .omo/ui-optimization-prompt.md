# Qt 显示与交互：十轮优化计划

日期：2026-10-18。任务基线：`6639a2e`（源码基线 `50ceeb4`）。
用户授权自主实施与本地提交；本任务不 push、PR 或 merge。唯一代码实现者：root / cpp-implementer。

## 不变量

- C++20 / Qt 6.8.3 / MinGW 13.1.0 / LLVM 23.1.3 / Windows PowerShell 5.1；安装仅恢复 ENVIRONMENT 已登记版本，不引入新依赖。
- 只修改显示和交互；SI、右手 Z 向上、X 前 Y 左不变。不得改变求解器、实验配置含义、冻结科学门槛、参数来源标签和科学状态。
- 原创程序化车壳；不下载厂家 CAD、贴图或第三方车模。显示变化不产生新的科学证据。
- 不删除/禁用失败测试，不放宽像素、几何、格式、性能要求。缺失数据继续显示“缺失”；保留“未验证 / 非 CFD”。
- 固定性能法：1920×1080 窗口、density 3、600 帧去前 10、3 次，CPU paintGL P95 ≤16.7 ms；反馈 1000 样本×3，P95 ≤100 ms。GPU 时间独立报告，不冒充端到端时间。
- 同家族审查不能满足跨家族独立复核；证据标注“未经独立复核”，科学状态不变。

## 设计决定

视口成为主布局的固定中心；配置、状态曲线与只读压力导入放入可切换的侧面板，小窗口默认收起。动作条保持可达。顶端仅保留短状态摘要，长说明可展开。烟流独立于数据色标，保留真实输入压力的数值含义。相机操作显式可见，帮助与快捷键一致。所有参数均为 assumed 显示常量，不传入求解器。

## 十轮提交与验收

| 轮次 | 有界改动 | 主要文件 | 验证 / 原生证据 | 状态 |
|---|---|---|---|---|
| 01 / P0-1 | 主视口布局、配置抽屉/标签、三档尺寸检查 | src/desktop.cpp、tests、CMakeLists.txt | 900×495、1200×800、1920×1080：视口可见非空；配置仍可操作 | 待执行 |
| 02 / P0-2 | 烟流亮度层次、低干扰网格、“仅烟雾” | src/vehicle_scene.*、desktop.cpp、smoke_geometry.hpp | 同视角前后；几何/相位/bounds/cache 回归；开关无求解副作用 | 待执行 |
| 03 / P0-3 | 警告摘要+详情、字体与信息层级 | desktop.cpp、desktop_theme.hpp、vehicle_scene.cpp | 展开/收起与动态会话说明；保留未验证/非 CFD/缺失 | 待执行 |
| 04 / P1-1 | 主光/填充/轮廓光、钛灰车漆、玻璃轮胎 | vehicle_scene.cpp | 前后斜视/侧视/近车截图、GL 回归 | 待执行 |
| 05 / P1-2 | 原创快背比例、肩线、轮拱、扩散器 | display_geometry.hpp、vehicle_scene.cpp | 几何 bounds/碰撞避让回归、多视角截图 | 待执行 |
| 06 / P1-3 | 确定性下游扩散与衰减 | smoke_geometry.hpp、tests | 确定性/相位/cache/bounds；同视角尾迹截图 | 待执行 |
| 07 / P1-4 | 相机预设/复位/快捷键帮助/tooltip | desktop.cpp、vehicle_scene.* | 原生点击与焦点内快捷键、暂停/重置截图 | 待执行 |
| 08 / P1-5 | 双车全窗口视图、A/B 与同步状态 | paired_window.*、tests | 双视图原生截图与已有 paired 回归 | 待执行 |
| 09 / P2-1/2 | 紧凑压力图例、125%/150% DPI、键盘焦点 | vehicle_scene.cpp、desktop_theme.hpp、tests | 有/无压力与烟流；两档 DPI；无数据色标含义变化 | 待执行 |
| 10 / P2-3/4 | 非阻塞 GPU 查询、大视口测量与交付 | vehicle_scene.*、desktop.cpp、tools/perf、证据/复核记录 | 全 CTest、format-check、diff-check、冻结性能×3、实测 GPU 能力 | 待执行 |

每轮提交 footer：`Plan: .omo/ui-optimization-prompt.md`。行为变化先增加有意义的回归；低影响样式不新增镜像实现的测试。每轮保存构建/针对性回归与截图，最终再运行全套检查。不将旧截图或生成图当作原生程序证据。

## 构建、证据与评分

- 使用项目 venv 的 `cmake --preset windows-mingw-debug`、`cmake --build --preset windows-mingw-debug`、`ctest --preset windows-mingw-debug --output-on-failure`；本 worktree 路径为 ASCII，使用预设时无需改变其他 checkout 的 V: 映射。
- `cmake --build --preset windows-mingw-debug --target format-check` 和 `git diff --check` 必须退出 0。Qt 部署使用同 SDK 的 windeployqt。
- 原始日志、PNG、CSV/JSON 存在任务 worktree `build/ui-optimization/`；可复查摘要与相对路径清单写入 `tools/design-review/ui-ten-round-handoff.md`。记录实际提交/工作树状态/工具版本/OS/GPU/驱动/窗口与 GL 像素尺寸/DPR，不套用参考机历史性能。
- GPU 查询依据 [Qt 6.8 QOpenGLTimerQuery](https://doc.qt.io/qt-6.8/qopengltimerquery.html)，查询未就绪不等待；不支持时明确缺失，不使用 CPU 数字代替。
- 自评分 100 分：可用性 30、车体与烟流视觉 25、交互与双视图 15、稳健性与可访问性 10、性能与证据 20。逐项引用实际检查；缺失、失败、未独立复核分别列明。自评分不是验收或科学验证。

## 执行记录

- 准备：固定工具链恢复完成；官方 LLVM 23.1.3 已校验。当前 GPU 为 GTX 745 / NVIDIA 456.71，与参考机不同。旧代码 198/198 CTest 通过；新增布局检查在旧布局失败（预期）。
- R1：三档完整可见，原生回归/构建/官方格式门通过；截图和尺寸见交接。每轮单次性能仅作诊断，最终三次冻结法才作性能结论。宿主默认隐藏进程导致首轮性能试运行异常，保留原件，后续显式显示被测原生窗口。
- R2：烟流对比、暗网格、仅烟雾及天空背景修正完成；开关回归先红后绿，14 项针对性回归通过，背景修正后 3 项再通过。单次 CPU P95 2.347 ms；尚不替代三次最终测量。
- R3：摘要/详情、紧凑 HUD 与全局通知完成；真实非法导入的错误可见性和旧会话保持回归通过。单次 P95 1.785 ms，采集脚本空退出码误报单列保留。REV-022 的通知可见性 F1 交辅助复查；仍未经独立复核。
- R4：照明与材质完成；5 项 GL/深度/压力回归通过，原生多视角与单次 P95 1.848 ms。R3 辅助复查关闭 F1，另发现详情横向裁切 F2 与动态 tooltip 时序 F3，下一有界修正处理。
- R5：原创轮廓与显示身份 v2 完成；13 项回归及实际外壳/流线包络检查通过，旧压力版本不能套用新壳。P95 单次 1.934 ms。R3 F2/F3 修正已本地提交，真实动态原生路径通过，待辅助复核确认。
- R6：只在渲染端做尾流宽度/透明度/柔边/色调变化，纯几何与相位不改。7 项回归与单次 P95 1.914 ms。辅助复核指出纯压力测试仍把 v1 当当前壳；已复现失败，下一独立提交补充 v1 拒绝/v2 接受，不改变积分精度门槛。
