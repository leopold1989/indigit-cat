# Task8 R3 工程修复与运行证据交接

日期：2026-11-05。执行候选 HEAD `69db20b572dfc9d2abf8913303d4cc24007e8470`
加本次未提交源码；精确身份以
[R3 摘要](../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/task8-r3.summary.json)
绑定的 context、source inventory、review diff/status 为准。发布时新增的文档不冒称已在该次运行中验证。

**结论：限定工程源码 `APPROVE_SOURCE`，注册 happy/failure 实跑 PASS；
Task8 整体验收仍 OPEN，科学 UNVALIDATED / 未经独立复核。**
实现与复核同属 GPT 家族；最终跨家族门由用户手动启动。
不改变 PRD、ACCEPTANCE、CFD 权限或 Task16/17 的验收前置状态。

## 问题与处置

| 轮次 | 问题 | 最终处置与直接回归 |
|---|---|---|
| R1 | 同向/反向重复面凭边计数伪闭合 | 在边计数和 pair certification 前按无序 exact normalized 坐标拒绝；两种 winding 都有真实反例 |
| R1 | 无 contact 的 `1e-100` 三角面因面积平方下溢被删除 | 无 contact 保留原面；裁剪退化用 exact orient2，已识别的不确定插值为 UNKNOWN；交叉、双向包含、分离与微小裁剪片回归 |
| R1 | suspended root 在 birth/attach 异常后隐式无界等待 | 移除 Popen context 等待，显式有界 root/OwnedJob 清理；6 类真实故障注入通过 |
| R2 P1 | 两个仅共享原点的闭合四面体通过材料二流形预检 | exact coordinate vertex link 必须非空、degree 2、单环连通；pinched fixture FAIL、topologyValid=false、visitedPairs=0；远处分离单四面体 PASS |
| R2 P3 | 重复面 collector 已保存的见证被 JSON 写成 null | serializer 保留两面坐标与输入顺序；native 与注册 Python 均检查实际保存 JSON |

R2 原结论 `REQUEST_CHANGES`，R3 为同一 reviewer
`5ec0dd52-6603-437d-a256-7c47bc6e5d06`、`gpt-6.1-sol` high 的同任务复查，
结论 `APPROVE_SOURCE`，限定新增两项修复与共享 `singleCyclicLink<Vertex>`。
reviewer 读取实际 diff/status、CTest 反例产物及构建回执，未编辑、执行或嵌套派发。
indexed-body 复用已有 link 语义，未加 epsilon 或 tolerance welding。

R3 diff SHA256：
`a27085b71c0895cae1dd92f5737bfa961c67fa1b882431be6bd724b5f91116e6`；
status SHA256：
`e2d56f77f02d094c4d1154a5d315f3313af66d284cfc5149e502410898515e38`。
原件在 `.omo/results/task8-ascii-r3-20261105/`，未随摘要打包。

## 实际运行范围

| 检查 | 当前 R3 结果 | 限定范围 |
|---|---|---|
| Qt/CLI/native 增量构建 | exit 0，21.812 s | 固定 Qt 6.8.3 / MinGW 13.1.0 / CMake 3.31.6；此前真实完整构建和 windeployqt 部署已通过 |
| 定向 CTest | 5/5 PASS，84.360 s | model/display/geometry/assembly/material hotspot，不是全套 CTest |
| 注册 happy | exit 0，112.532 s / 300 s | 3 个实际测试分别 125、322397、799 assertions；24 个 adapter assertions；1390 个产物 binding 最终逐项核验 |
| 注册 failure | exit 0，59.141 s / 240 s | 112 个测试 assertions、30 个 adapter assertions；22 条 admission 拒绝，6 次 CLI 教学 RPM 写 physical-config 拒绝；981 个产物 binding 最终逐项核验 |
| 当前 Qt 产物 | 69 captures 自动核验 | 20 phase metadata/像素、5/15/30 教学时钟、pause/play/single-step、missing geometry、EV 等实际断言 |
| 定向 Task8 adapter | 2 PASS | Unicode checkout 参数保持 ASCII 相对路径及 happy/failure 实际命令选择 |

happy run `task-8-26739e376a9f42b59cf93ae89307614b`；
failure run `task-8-f5a2f07c4bb44207a92ae0b4a04cce59`。
两个 outer 和内层均未超时，cleanup confirmed，OwnedJob 清理后活跃数 0。
native 120 s、Qt 90 s 原上限未改。context 逐项核对 1792 个候选文件，
native inventory 208 个；核验发生在发布文档编辑前，不覆盖旧 context。
空 stderr 依其声明的 0 字节和 SHA256 核验，不把工具输入的“必须非空”规则误套到日志。

## 图像与真实交互补充

reviewer 图像检查 **0 张**：其复查时 R3 Qt 目录尚未生成。
协调者随后实际查看 **8 张** R3 UI 图像：
`assembly-{0,1,2,3}-phase-180-ui.png`、`hood-open-ui.png`、
`ev-bay-ui.png`、`engine-missing-geometry-ui.png`、
`engine-minimum-projection-bottom-ui.png`。不是全部 69 张人工复核，也不是独立视觉验收。

注册 Qt QA 的 canvas save 不替代真实文件选择器。因此另以 Computer Use
启动同一候选桌面，实际点击保存、在 QFileDialog 指定新目标并保存。
`interactive-body.png` 为有效 PNG，配套 JSON 为 object 0 / 燃油完整车身、
hood 0°，source fingerprint 与当前 Qt 产物一致，
`solverReady=false`、`mapEligible=false`、unvalidated。
**这不是发动机对象的交互保存证据**：对象下拉尝试未确认切换，未伪报成功。
再次打开保存对话框，输入 `interactive-cancel.png` 后 Cancel，
确认 PNG/JSON 均未生成；返回仿真工作区、状态就绪，正常关闭自身主窗口，
最终窗口枚举无 vehicle_desktop。没有启动仿真实验或记录。
此补充受 Computer Use 交互控制，**不是 OwnedJob 注册 case**；文件身份见摘要。

## 保留失败与未关闭门

- 中文绝对路径 MinGW argv、AutoMoc 的 cc1plus/moc 输出路径失败保留。
  CTest 与 Task7/8 adapter 数据参数改为所有权范围内的 ASCII 相对路径；
  Qt 构建用本工作区临时独占 W: 别名，未修改共享 R:/V:，未引入或升级依赖。
- 首个注册 context 将带额外属性的 registry entry 当 FileBinding，preflight 拒绝，
  未启动 native/Qt。后续重新核对工具字节、使用严格 canonical path/bytes/sha256，
  未放宽入口判等；R2 运行仅为历史，R3 各有新的 source-bound 单次运行。
- 固定 LLVM 23.1.3 的 **全仓 format-check 仍 FAIL**；本轮修改 C++ dry-run PASS
  不能替代全仓门。完整 adapter suite 的 import/environment 及既有分区失败保留，
  不宣称全 suite PASS。非阻断部署警告亦保留在原日志。
- 最终跨家族源码/证据/视觉复核未执行；Task8 整体验收和 Task16/17 依赖验收未关闭。
  几何仍 assumed，非厂家 CAD、非 CFD、非实车验证；冻结 1 mm、seam、
  projection、2M cell、phase/hood 域及未知不能 PASS 的规则不变。

## 后续机器门收口：当前工程完成，最终独立复核仍由用户启动

用户要求继续修复而非在失败门处结束。本轮直接修复必要机器门，
没有改变前述 R3 原始结果；当前绑定见
[machine-gates 摘要](../../codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104/task8-machine-gates.summary.json)。

- 固定 LLVM 23.1.3 全仓 `format-check` **exit 0 / 1.968 s**。
  八个失败文件仅作工具格式化；七个忽略空白后字节相同，
  `studio_geometry_tests.cpp` 另由 formatter 添加 namespace 关闭注释，
  排除这条注释后非空白代码字节也相同。未修改断言、公式或验收阈值。
- 共享 QA 注册补入两条 recording-v2 worker happy 和一条实际 HTTP
  export happy，真实方法库存保持无遗漏、happy/failure 不相交。
  旧 fixture 不再要求未授权 Task15 接受通用 Release：它现在明确断言
  runtime authorization / qualified producer proof 拒绝，保留 Task9/14 正向控制。
  缺失、空或非对象 proof 由生产入口抛明确 `QaError`，不放宽历史 pin、
  source inventory、shipping Debug 身份或 grant/lease 条件。
- 使用既有注册 Python/runtime，正确设置 `PYTHONNOUSERSITE=1` 与
  `WORKBENCH_RUNTIME_SITE` 后，完整 adapter **71/71 PASS / 19.422 s**；
  Task15 entrypoint/launcher 与 Task8 有界清理 **58/58 PASS / 11.875 s**。
  内部刻意失败/skip 的 detector fixture 不等于外层 suite 失败。
  没有安装依赖，没有启动新的 Task15 live happy/failure 或复用已消费许可。
- 新独占 `machine-gates-20261105` build 重新编译 10 个目标，
  **exit 0 / 184.860 s**，真实 windeployqt 部署通过；
  五个 Studio 加六个 dynamic_recording CTest **11/11 PASS / 91.079 s**，
  原生 recording-format 检查 **exit 0 / .718 s**。
  不是全套 CTest，也不是完整 Task9/11 实跑。
- 当前 source-bound Task8 happy
  `task-8-b7dd12de3ccd47b2a060b5affa6684e2` **112.437 s / exit 0**，
  failure `task-8-3d911c81d3e04902bbe4bb0469b98194` **59.375 s / exit 0**。
  assertions 与 R3 同范围，1390/981 个产物 binding 已逐项核验；
  1793 候选/208 native 文件在后续文档编辑前核验。
  两次无自动重试、无超时，cleanup confirmed、OwnedJob 清理后活跃数 0。
- 新 Qt 69 captures 自动核验，全部 capture 的 display source/body/engine
  identity 与 R3 一致；**本轮人工图像 0 张**，未把 R3 的 8 张和真实
  QFileDialog 补充重新标为本轮执行。旧二进制、R3 原件与所有历史失败保留。
  临时 W: 映射已移除，共享 R:/V: 原样。

本轮实际 diff/status 有绑定，只有协调者本地自检，
**不是新的独立 `APPROVE_SOURCE`**，也不继承 R3 review 覆盖新差异。
用户已指定最终跨家族源码/证据/视觉复核最后手动启动，因此将它作为
用户负责的独立后续门保留，不自动调用替代模型或伪造完成。
**获授权的工程修复及机器检查已完成；Task8 独立整体验收仍 OPEN，
Task16/17 验收前置不关闭，科学 UNVALIDATED / 未经独立复核。**
