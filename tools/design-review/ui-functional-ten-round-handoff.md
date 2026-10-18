# Qt 三维检查十轮功能强化交接

任务来源：用户要求启动构建、实际自测并评分，对 3D 与多功能项做十轮强化，优先保证没有运行错误，最后推送 GitHub。分支 codex/ui-functional-ten-rounds-20261019；只改显示与检查层，不改变求解器、冻结配置、参数来源或科学状态。实现者为 DeepSeek V4 Flash；本项目单一家族环境不能关闭跨家族最终把关，结论仍标 **未经独立复核**。

## 基线与最终结果

| 项目 | 基线 | 最终 |
|---|---|---|
| 构建 | 既有 build 可用；cmake --build --preset windows-mingw-debug 退出 0 | 同一预设构建退出 0 |
| CTest | 202/202 通过（新增原生入口前） | **203/203 通过**，203.14 s |
| 原生 UI | --ui-qa-dir 通过 | desktop.ui_layout、desktop.inspection_qa、scene.camera_keyboard 全部通过 |
| 格式 | 既有树通过 | format-check 退出 0 |
| 3D 检查 | 相机、视角、结构透视、热图、压力、烟流 | 另加分解、剖切两侧、热点、射线测距、转台、方向标、功率流和视口导出 |
| 默认道路 600 帧 CPU P95 | — | 1.513 ms |
| 风洞满密度 600 帧 CPU P95 | 历史结果不适用于本候选 | 首轮 14.881 / 14.521 ms 通过；连续第 2、3 轮 20.6–21.7 ms，未通过 3/3 冻结门槛 |

本表是本次功能强化口径。上一轮显示优化的 78/100 是另一套评分，不与本次混算。

## 十轮强化

| 轮次 | 功能 | 可检查行为 | 结果与证据 |
|---|---|---|---|
| R1 | 检查面板与隔离基线 | “三维检查 · 显示专用”集中所有显示开关；显示操作不写回实验 | 原生布局与检查 QA 通过；暂停后显示操作前后 timeS/positionM/speedMps 一致 |
| R2 | 分解视图 | 滑块 0–100%，车身抬升、座舱上移后移、车轮外扩，内部结构同时显示；关闭恢复装配位置 | [分解截图](ui-functional-assets/screenshots/inspection-exploded.png)，QA 记录 exploded 与 75% |
| R3 | 剖切面 | 车体 X/Y/Z、偏移 m、保留侧翻转；只裁剪显示几何；与分解互斥 | [剖切截图](ui-functional-assets/screenshots/inspection-section.png)，QA 核对 X/0.80 m/翻转与冲突状态 |
| R4 | 部件热点 | 六个稳定锚点；点击显示名称、说明和“非物理量”边界；选择不改变求解 | [热点截图](ui-functional-assets/screenshots/inspection-hotspots.png)，selectedPart=front-axle |
| R5 | 两点测量 | 对原创车壳做屏幕射线–三角形求交；热点可吸附；显示连线和车体系距离；空命中给出原因 | [热点测距](ui-functional-assets/screenshots/inspection-measure.png) 2.800 m；[表面测距](ui-functional-assets/screenshots/inspection-surface-measure.png) 0.254 m |
| R6 | 自动环绕与方向标 | 相机约 9°/s 自动环绕；拖动/缩放/视角切换自动停止；X/Y/Z 方向标随相机转动 | QA 相机方位变化约 3.86°；键盘测试通过 |
| R7 | 轮端功率流 | 按正/负/零着色并流动；叠加实际 W/kW 和“轮端”边界 | [功率流截图](ui-functional-assets/screenshots/inspection-power-flow.png)，暂停样本约 2.286 kW |
| R8 | 视口导出 | 原子写当前视口 PNG，并写未验证元数据 sidecar；sidecar 失败移除 PNG；覆盖前确认 | [导出 PNG](ui-functional-assets/artifacts/viewport-export.png) 与 [元数据](ui-functional-assets/metadata/viewport-export.png.json) |
| R9 | 快捷键与 HUD 控制 | E 分解、C 剖切、H 热点、M 测量、P 功率流、T 环绕、F2 HUD；场景状态同步到控件 | scene.camera_keyboard 覆盖全部新快捷键并通过 |
| R10 | 原生 QA、回归与评分 | 真实启动、暂停、热点点击、表面射线测距、转台、PNG 导出和状态隔离；全量回归与性能收口 | [QA 报告](ui-functional-assets/metadata/inspection-qa.json)、[性能摘要](ui-functional-assets/performance/summary.json)、203/203、format-check 0 |

## 证据与复现

- desktop.inspection_qa 在 Windows 原生 Qt 下启动主窗口，开始短暂运行后暂停，依次开启分解、剖切、热点、测距、功率流、转台、HUD 隐藏，并保存 8 张检查截图、1 张用户路径 PNG 和 sidecar；最终物理快照与基线完全一致。
- [QA 报告](ui-functional-assets/metadata/inspection-qa.json)：passed=true、6 个热点、front-axle 选中、热点距离 2.800 m、表面射线距离 0.2536 m、转台方位变化约 3.86°、暂停时间 0.58 s 前后不变。
- [性能摘要](ui-functional-assets/performance/summary.json)：1920×1080 请求窗口、实际 1514×805 视口、DPR 1、风洞满密度、600 帧丢弃前 10 帧；同机两组各三次连续运行中，每组首轮 P95 为 14.881 / 14.521 ms，通过；后续四次为 20.611–21.694 ms，超过 16.7 ms。全部帧仍为 enhanced smoke、零 fallback，说明不是画质降级换取数字。CPU 为 paintGL 墙钟，GPU 为命令区间，不是端到端帧时间。
- 构建与测试日志在本地 build/qa/review3-build.log、build/qa/release2-ctest.log、build/qa/release-format.log；不提交二进制或构建目录。
- 公开外壳配置 VEHICLE_INTERNAL_ORIGINAL_BODY=OFF 在补齐 neutralBody 可写性后完成编译链接；未把未部署 Qt DLL 的独立运行记为通过。

## 自评分

| 维度 | 权重 | 基线 | 最终 | 扣分依据 |
|---|---:|---:|---:|---|
| 构建与回归 | 20 | 18 | 20 | 203/203、格式门与原生 QA 均实际通过 |
| 3D 检视能力 | 25 | 7 | 23 | 已有分解/剖切/热点/射线测距/方向标；仍非实体 CAD 剖切或整车网格全量拾取 |
| 交互与反馈 | 15 | 10 | 13 | 控件、快捷键、状态同步和说明卡；侧栏在矮窗口仍偏密 |
| 求解隔离与来源 | 15 | 14 | 15 | 显示操作不改暂停快照，非 CFD/非验证标签保留 |
| 视觉与可读性 | 10 | 7 | 8 | 检查层可读；车壳仍有折面，烟流体积感有限 |
| 性能 | 10 | 9 | 7 | 首轮 P95 通过；同机连续重复出现 20.6–21.7 ms，未满足 3/3 门槛 |
| 证据与可复现 | 5 | 2 | 4 | 有自动化原生 QA 和原件；跨家族复核缺失 |
| **合计** | **100** | **67** | **90** | 实现者自评，不是独立验收或科学结论 |

## 复核处置

同家族 simulation-reviewer 的原始复核在 [REV-027](../../docs/reviews/REV-027.md)。复核指出深度缓冲读取、测距 QA 覆盖、分解+剖切错位、剖切轮廓 GL 状态泄漏等问题。处置如下：

- 深度反投影已替换为对原创车壳的 CPU 射线–三角形求交；原生 QA 实际命中非热点表面，距离 0.2536 m。
- 测距 QA 同时保留热点吸附与任意表面路径；两者都进入报告和 CTest 断言。
- 分解与剖切在界面、键盘和绘制层均互斥，QA 显式验证冲突状态。
- 剖切轮廓改用 glPushAttrib/glPopAttrib 恢复状态。
- 视口 PNG 使用 QSaveFile 原子写入，sidecar 失败时移除 PNG；GUI 覆盖已有文件前确认。
- 测量状态串、轮端标签和转台提示已修正。
- 仍缺方向/速率控制、实体剖切补面和单默认 DPI 之外的检查 QA；已作为剩余项保留。

## 边界与剩余缺口

- 热点是投影到车体的六个固定显示锚点，不是逐三角面分割或传感器；点击结果是显示部件说明。
- 剖切只裁剪 OpenGL 显示，不生成实体截面、材料截面或 CAD 布尔结果；翻转只改变保留侧。
- 测距的射线求交针对原创车身壳与显示坐标，不覆盖轮胎、悬架或座舱内部全部组件，也不是工程测量；热点测距仍可用。
- 功率流来自 ExtendedSnapshot::sourcePowerW（轮端驱动功率）或 legacy mechanicalPowerW，不是电池功率、燃油化学功率或能量闭合。
- 视口截图与 sidecar 明确 unvalidated；截图、CTest、自评分都不等于 CFD 或实车验证。
- 风洞满密度连续 3 次性能门槛未通过：两组首轮均低于 16.7 ms，但各自第 2/3 次升到 20.6–21.7 ms；原失败记录保留，未用首轮低值替代冻结 3/3 结论。
- 当前只有 DeepSeek 同家族开发与审查，simulation-reviewer 和 twin-validation-pm 的跨家族最终把关仍未关闭。

## 操作入口

主窗口左侧“三维检查 · 显示专用”：分解滑块、剖切轴/偏移/翻转、部件热点、两点测量、清除、功率流、自动环绕、方向标、隐藏 HUD、保存视口 PNG。视口获得焦点后可使用 R9 的快捷键；输入框内快捷键仍保持原用途。
