# UI 工作台十轮交接（2026-10-23）

基线 main 1ec9fdc；需求 REQ-034，设计 DES-029，证据 EVD-017。
分支 codex/ui-ux-10rounds-20261023。用户批准每轮推送，减少本地测试交构建机。

## 状态

十轮源码已实现，提交/推送逐轮核对；最终开发复查见 REV-046。Qt 编译、行为测试、当前截图、DPI、性能及参考格式门 NOT-RUN。未经独立复核；科学状态 unvalidated。不能据此合并为“已通过运行验收”的版本。

## 逐轮记录

- R01：配置/视图/结果/证据四页；显示控件不再挤占参数首屏；原有工具保留，原生 QA 详情断言更新。git diff --check 执行通过；Qt NOT-RUN。
- R02：公共表单标签/辅助名称/范围单位说明、Enter 确认数值草稿；修正前轮角误称方向盘角；主题补搜索框焦点和字号。新增真实 Qt 控件测试（NOT-RUN）；git diff --check 通过。
- R03：按标签/单位筛选全部三组参数，匹配计数、空状态与清除恢复；过滤不修改值或启用状态。Qt 搜索行为测试已写未运行；git diff --check 通过。
- R04：草稿修改计数、冻结配置说明、撤销至已应用值；成功建会话后才记录快照；阻断恢复时预设信号副作用；QPointer 防悬空引用。真实控件恢复测试已写未运行；git diff --check 通过。
- R05：Ready 下运行/单步一致应用；Paused 沿用冻结配置；运行/在途命令/失败等可用性、导出条件与操作文案统一；暂停请求防连点。状态矩阵测试已写未运行；git diff --check 通过。
- R06：表面/结构部件/动力流温度三个显示预设，独立停止相机环绕；不切换外形、不清除压力、不暂停物理。原生检查验证时间/质量/记录数/压力摘要不变（入口 R10 注册；NOT-RUN）；git diff --check 通过。
- R06 修正：自查发现 QA 调用了不存在的 turntableEnabled；对照声明/原使用处改为 turntable，并单独提交推送。不是编译通过声明。
- R07：5/10/20 秒显示窗、车速/温度通道、实/虚/点/点划线及空状态；明确 GUI 抽样 600 点而非完整科学记录；数轴裁剪、显示过滤/去重/回卷检查已写未运行。git diff --check 通过。
- R08：能力边界按实际会话说明，显式区分未支持俯仰/侧倾、显示烟流、只读压力、缺失验证；复制冻结来源到本机剪贴板；比较入口显示已应用参数与未带入草稿提醒。原生复制检查恢复原剪贴板 MIME 内容，NOT-RUN；git diff --check 通过。
- R09：动作区按实际按钮 sizeHint 自动换行，保留对象/连接；Ctrl+1…4 导航、Ctrl+F 搜索、键盘帮助，不增加全局运行/重置快捷键。真实 Qt 窄/宽重排测试已写未运行；git diff --check 通过。
- R10：注册 desktop.workbench_native，真实操作草稿恢复、Ready/Paused 单步、冻结导出、显示隔离、曲线、复制与四页截图；记录二进制 SHA256/退出码/错误，失败不出 passed。修正动作区最小宽度以允许从宽屏收窄；构建机清单如下。

## 实际本地检查与裁定

| 轮次 | 推送提交 |
|---|---|
| R01 工作区 | e58b111 |
| R02 公共控件 | d9bf2da |
| R03 参数检索 | 4d74092 |
| R04 草稿 | cd5d8e6 |
| R05 生命周期 | fcd46bc |
| R06 显示预设 | af30421（修正 47ba04a） |
| R07 曲线 | d0819db |
| R08 证据/比较 | ab4bdff |
| R09 键盘/布局 | 525dc21 |
| R10 原生 QA/交接 | 93d8a06 |

- 每轮 git diff --check 退出 0，并核对 push 后远程分支 SHA 与本地 HEAD。
- 收口以 git diff --check 1ec9fdc 检查整个分支，而非仅最后一轮：发现并去除新文档 EOF 空行；随后该完整差异检查退出 0。
- 项目 Qt/MinGW/venv 未安装，没有拿历史二进制验证新源码，没有当前运行截图。
- 补充发现全局 CMake 3.31.10、clang-format 21.1.8，与 ENVIRONMENT 的 CMake 3.31.6 / LLVM 23.1.3 不同。仅用全局 CMake 执行新脚本无参数拒绝路径，实际退出 1 且提示 DESKTOP/BINARY_ROOT 缺失；调用包装检查该预期退出通过。这不是原生 QA 或参考工具链验收。
- 未使用全局 formatter 改写历史代码，也未把其结果算参考格式门。未安装新工具、未新增依赖。
- Ruling：按用户授权把 Qt 原生 RED/GREEN、编译、全套回归、截图/DPI 留给构建机；代价是编译/运行问题延迟发现。每轮仅交付源码，不标测试通过。

## 构建机接手（同一源码 SHA）

先在独立干净检出切换本分支，记录 git rev-parse HEAD 和 git status --short。按 docs/ENVIRONMENT.md 核对工具版本、图形会话、Qt/MinGW PATH、空闲 V:；不要覆盖其他工作树的 V: 映射。缺环境时先按已有 setup 流程部署，不改变依赖版本。

```powershell
# 完整构建与全套 CTest 执行一次；失败保留日志，不跳过失败项。
.\tools\build.ps1
# build.ps1 已映射并切换 V:；后续在该源码根执行。
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -N
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug --output-on-failure -R '^(desktop\.|paired\.qt_native|scene\.camera_keyboard|pressure\.qt_import_transaction)'
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
```

新注册：desktop.workbench（真实 QWidget，不需 OpenGL；Windows 用 windows 平台插件，其他平台用 offscreen）、desktop.workbench_native（Windows 图形会话，含真实 OpenGL 和交互导出）。保留已有 desktop.ui_layout、DPI125/150、desktop.inspection_qa、paired.qt_native、动态导入/失败 smoke 和风洞回归。

检查 build/workbench-<随机>/ 下 executable-sha256.txt、退出码、stdout/stderr、artifacts/workbench.json、四页 PNG 和 accepted.csv + manifest。必须核对当前构建制品 SHA 与测试记录；QA JSON passed 只是软件断言，不代表科学验收。新目录不会覆盖历史证据。

人工复核清单（均待执行）：

1. 1920×1080、1200×800、900×495，100/150/200% DPI；侧栏四页可滚动，操作按钮无裁切，中央视口仍可用。自动原布局测试只覆盖其登记的 DPI；200% 需另测。
2. Tab/Shift+Tab、Ctrl+1…4、Ctrl+F；输入参数时方向键不控制相机；动态/运行状态搜索禁用说明可见；关闭弹窗焦点合理。
3. 编辑质量/预设/模型，清空搜索与撤销不丢值；Ready Start 和 Step 使用同一草稿；Paused Continue 不重新应用；快速连点不重复新建会话。
4. legacy、extended EV/ICE、动态 JSON；动态不使用隐藏的演示草稿，只有完整记录可导出；导入失败旧会话保持。重新确认 reset 清除未导出记录的说明。
5. 显示预设不改 pressure identity/质量/冻结记录；显示相机停止不停止求解；不把烟流、功率流或车壳姿态宣称为 CFD/悬架求解。
6. 曲线时间窗/通道/空状态、超范围温度裁剪、线型/标签可辨；CSV 接受步记录不随图表过滤减少。
7. A/B 显示已应用参数，草稿不带入；动态比较禁用；HTML 只读取支持版本的导出记录；复制来源仅本机剪贴板。
8. 三个代表性分辨率截图由图像输入模型/人复查；全套测试与性能门按 PRD/ACCEPTANCE 原阈值，不以本分支文档放宽。

最终独立 simulation-reviewer 与 twin-validation-pm 必须由其他模型家族对同一 diff、构建日志和制品重新执行。本分支无科学状态变更。

## 最终开发复查处置

REV-046：GPT 家族 fresh-context 只读复查，未发现高置信 Critical；Important F1 已修正为参考 Windows 插件配置。依据是项目已有 REV-015 缺 qoffscreen 的实际故障记录，不是本次原生通过证据。

Minor F2（延期）：当前显示预设 QA 只比较未加载压力时的摘要；尚需加入真实已加载合成压力 fixture 后的保留断言。代码复查未发现预设清除压力行为；人工清单仍要求核对。不要将现有断言表述为“已证明保留导入压力”。

Ruling：既有 dynamic 对非零演示坡度的导入拒绝策略不改 — 它属于基线物理/导入契约，而非本次 UI 功能 — 代价：导入前仍需把演示坡度置零。性能/科学精度、跨家族把关及运行视觉结论统一保持未验证，不以本次开发复查代替。
