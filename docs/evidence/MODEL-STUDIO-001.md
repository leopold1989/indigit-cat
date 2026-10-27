# MODEL-STUDIO-001 — 原创车身与 I4 工作台工程证据

日期：2026-10-28（Asia/Shanghai）。需求 REQ-053，设计 DES-056。
实现：主会话 GPT 家族；独立代码复核：DeepSeek V4 Flash / high，
子代理 `01a17e06-0bd9-7ae2-b931-1058682192b1`。本卡由主会话汇编，
科学状态始终为 `unvalidated`，不能用作对外精度证据。

## 验证时点身份（提交前快照）

- 工作树：`C:/Users/94720/.codex/worktrees/vehicle-view-20261027`
- 分支：`feat/sculpted-body-teaching-engine-20261027`，基线 `b6609c0`，本轮修改尚未提交。
- 程序：工作树内 `build-view/vehicle_desktop.exe`；不是未经修改的基线二进制。
- 工具：既有 Qt 6.8.3、MinGW 13.1.0、CMake 3.31.6、LLVM 23.1.3；没有安装依赖。
- 可复现命令：[工作台说明](../MODEL_STUDIO.md)。来源/产物 SHA-256 见本机
  `build-view/model-studio-qa/source-manifest.json`；大型运行产物未加入 Git。

## 已执行检查

1. 桌面和纯数学测试目标构建成功；全工程 `format-check` 退出 0。
2. `scene.studio_model`：曲柄销圆轨迹、固定连杆长度、上/下止点、720° 重复定位、
   1-3-4-2 点火顺序、配气阶段、非有限输入拒绝、辅助曲线接缝、实际机盖斜率、
   座舱与机舱已知包络间隙、机盖刚性检查通过。
3. `desktop.model_studio`：真实 Windows Qt/OpenGL 生成 21 组视口 PNG、界面 PNG
   与身份 sidecar；GL 错误为空，暂停图像稳定、相位改变像素、播放推进/暂停停止均通过。
   报告 `build-view/model-studio-qa/studio-qa.json`。
4. `desktop.inspection_qa`：在原三维检查上增加主窗口按钮打开/关闭/重开工作台、
   对象释放、来源账本和暂停求解快照不变检查；最终结果在下方收尾记录。

以上为受影响检查，不是完整 303 项测试集通过，也不是实车或 CFD 验收。

## 画面检查

最终几何候选明确查看了 `body-front.png`、`engine-1.png`、`hood-open-overhead.png`、
`engine-3.png`、`engine-compact-bottom-ui.png`，另查看最终主窗口 `inspection-baseline.png`。
此前迭代也查看过后视、正交侧视、机盖开启与剖切图；21 组为生成数量，不是逐张人工验收数量。
修正了正交裁切、侧栏横向溢出、空座舱透见对侧轮胎、
机盖斜率硬切换、座舱互穿和爆炸态出口管分组。

原始文件位于 `build-view/model-studio-qa/`：`body-front.png`、`body-rear.png`、
`hood-open-overhead.png`、`engine-1.png`、`engine-2.png`、`engine-3.png`、
`engine-compact-bottom-ui.png`。Qt framebuffer 图包含视口文字；当前顶层 `grab()`
界面图未稳定包含 QPainter 叠字，因此二者一并保留，不把顶层图缺字视作完整界面证明。

系统级桌面操作时，工具未能把目标窗口置前，抓到了其他前台窗口；没有点击该窗口，
恢复激活也失败后停止桌面操作。未宣称鼠标/键盘实机人工验收通过；原生 Qt 控件检查
与截图不是该项的替代证明。

## 独立复核与问题闭环

首次 DeepSeek 复核未发现 P0，提出七项 P2/覆盖问题：机盖折痕、座舱互穿、爆炸排气管、
检视态配气机构、GL 分配失败文字不可见、播放/提前退出覆盖、生成目录未忽略。
均已针对性修正。最终独立复查结果在收尾记录，不将主会话自查冒充独立通过。

## 失败保留与边界

- 初次链接漏配 `GCC_EXEC_PREFIX`，曾无法找到 MinGW 系统对象/库；修复环境后构建成功。
  `emit` 与 Qt 宏冲突已改名。首轮失败不计入成功结果。
- 新增开关检查首轮失败：`inspection-qa-22630323887f/inspection-failure.txt` 为
  `closed model studio was not destroyed`。测试在外层回调内使用嵌套等待；后续显式验证
  close 接受、窗口隐藏与 WA_DeleteOnClose，并派发目标 DeferredDelete 后仍要求指针清空。
  最终回执记录派发前/后状态；没有删除生命周期断言或改为仅判断隐藏。
- 只验证原创假设模型的工程行为；未做厂家 CAD、工业 A 级曲面、真实配气接触、完整油水通道、
  真实装配干涉、CFD 新网格/压力映射、自动 LOD、跨 GPU 或端到端帧率验收。
- 不替换旧物理基线，不改变冻结误差门槛或科学目标状态。新模型在独立工作台可用，
  不是旧主场景已经切换到新几何的声明。

## 收尾记录

2026-10-28 00:09（+08）最终生命周期复跑通过：
`build-view/inspection-qa-8a24735db35c/inspection-qa.json`，耗时 14.26 s。
`modelStudioOpenCloseReopen=true`、`modelStudioLedgerUnchanged=true`；两次关闭均为
`pendingDeferredDelete=true` → `releasedAfterDispatch=true`。暂停仿真时间前后均为
0.59 s，原测试中的位置/速度不变断言也通过。此前新增测试失败被上述定向复跑取代，
失败原件保留。此后格式检查退出 0。

`scene.studio_model` 和 `desktop.model_studio` 最近一轮分别为 0.03 s、6.22 s 通过；
之后仅修改入口 QA 的延迟事件派发，不改几何/运动学/工作台逻辑，因此未重复这两项。

最终 DeepSeek 复核确认七项全部闭环，未发现 P0/P1；本工作台范围的代码工程门通过，
完整回执摘要见 [REV-077](../reviews/REV-077.md)。本证据卡不是独立把关 2，
不能宣称两关独立，证据门与科学边界仍开放。该验收时点绑定尚未提交的工作树，
当时不是已发布或已合并 main 的版本；后续 Git 归档见下节，不回写原始运行结果。

最终程序用 `--model-studio` 启动，进程 34860，窗口标题“数字汽车 · 造型与发动机工作台”，
`Responding=true`。这是启动与响应事实，不等于系统级输入操作已验证。

## Git 归档（2026-10-28）

实现已提交为 `b067c2ea68ef96455bb1211fa6a982610b7b27bc`。提交前逐文件 SHA-256
与上述已复核 `source-manifest.json` 一致，没有新增产品逻辑或改写历史测试结果。
用户已要求合并 main 并推送；本卡的源代码身份以该实现提交及后续保留它的合并历史为准。
本地 main 原有 64 个未推送历史提交包含 REV-076 的已知悬架 WIP 超时/未运行记录；
此次 Git 集成保留这些历史，不宣称全工程测试通过。
