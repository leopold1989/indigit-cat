# REQ-023 / DES-014 双车对比源码交接

2026-10-16；分支 `feat/experiment-comparison-report`。本轮唯一 `cpp-implementer` 写源文件；保留 REQ-022 与其他角色已有未提交修改。所有执行与科学状态分开：源码已接通待构建；构建、CTest、原生 Qt、性能、参考机 LLVM 23.1.3 格式门全部 `NOT-RUN`。未安装、下载、配置 CMake、编译、启动 Qt、提交或推送。GPT 家族静态复核不构成跨家族把关；未经独立复核，科学验证未完成。

## 入口与实际行为

- 主窗口按钮：**双车对比 · 当前冻结配置…**。`MainWindow::openPaired()` 仅按值复制 `SimulationSession::config()/extendedConfig()`，不读取待应用表单，不向原 worker 发命令。dynamic 明确拒绝；mapped、非零转向和横风由共享应用层拒绝。
- 新顶层 `PairedWindow`：左右两套既有 `VehicleScene`，原创 Coupe/Fastback/Track 显示外壳、基础 CdA/共同附件/总面积、共同条件、共享仿真时间、A/B 速度/距离、A−B 差值与真实时间速度曲线。默认两个 CdA 均等于源配置，外壳选择不推导物理参数。未编辑的精确源数值保留，不因 spinbox 显示位数悄然改变配置。
- 默认新对比时长 `min(源冻结 duration,20 s)`，Ready 可编辑；开始/单步/导出之前形成新的冻结配置。接受步非零后禁用物理与外壳编辑；Reset 经 worker 确认后才恢复 Ready。原 session 不被重置或暂停。
- Start/Pause/Step/Reset 作用于同一配对应用对象；运行循环使用独立 `advance()` 一次推进一对，不混用用户 Step。一个 `std::jthread` 串行处理最多32条命令，每一公共步前检查队列和停止请求。关闭停止 timer/相机 callback、请求停止、notify、join，再销毁视图。
- 相机默认同步旋转/缩放/既有视角预设；`VehicleScene::CameraState` 是显示值接口，目标侧默认 `notify=false`，不递归，不发物理命令。
- 图表仅显示有界至约2000对的采样并保留初点/当前点；完整 journal 每个接受步都保留，导出不使用显示采样。气流继续明确标“示意，非 CFD”。

CLI 同享应用层，例如（仅命令说明，本轮未执行）：

```powershell
vehicle_cli --compare-dir NEW_DIR --model extended --powertrain combustion --duration 20 --step-s 0.001 --cda-a-m2 0.4 --cda-b-m2 0.9 --body-a coupe --body-b fastback
vehicle_cli --replay NEW_DIR/A.csv.manifest.json
vehicle_cli --replay NEW_DIR/B.csv.manifest.json
```

`--compare-dir` 或任一 A/B CdA/body 参数预扫描触发专用严格解析；model、目录和两个 CdA 必填。拒绝重复参数（含 ambient/steer/tire-pressure 物理别名）、缺参、未知参数、非法数字、其他模式及单独 `--drag-area-m2`。普通共享条件仍交 `parseOptions`，legacy 不吞 extended 参数。CLI 不自动缩短默认60s，因此 extended 默认可能被容量预检拒绝，须显式给合法时长或步长。

## 配对事务与包

`include/vehicle/paired_experiment.hpp` / `src/paired_experiment.cpp` 为 std-only 应用层。实际 A/B 请求仅设置各自 CdA，extended.base 为事实源，重建派生选项。独立逐字段核对 Config、ExtendedConfig、八挡数组和 lateral 参数，并复核规范选项、模型版本与积分器；不使用含填充 struct 的 memcmp。

每一步先复制两个后端为私有候选；A/B 均成功后校验完整数值/公共时间/终点，分配完整不可变 frame 与审计事件，插入预留 journal，最后用无抛所有权交换提交。B 或记录准备失败时舍弃两个候选，保留上一完整索引和数值；Failed 是独立控制状态，不回写历史记录。Failed 仅允许 Reset，不导出正常包。

完整 journal 上限60002对、审计上限60002；预检准确终点网格与报告64 MiB、200000行限制，header 预算64 KiB、legacy每行1024 B、普通extended每行3072 B。extended最多21824条（含初点），20s/1ms为20001条。后端固定网格和预检使记录自然越界不可达；测试精确填满不追加，并用真实事务记录准备故障验证前缀保留，没有生产容量修改口。CSV writer固定classic locale；SHA256 hex也固定classic locale，避免自定义全局数值分组污染摘要。

只接受全新目录，已有空目录也拒绝；父目录须存在。先原子取得新目录，再取得私有暂存子目录，写本代真实 journal 的 A/B CSV、既有 manifest1/2、REQ-022 HTML。包成员经不覆盖硬链接逐个发布，`comparison.json` 最后发布。它是逻辑完成标识，不声称多文件系统调用原子事务。文件系统不支持硬链接则明确失败，无覆盖式回退。

清理只删除本次成功拥有的成品及私有暂存固定文件；未知同名文件不登记为owned，不覆盖、不误删，非空目录保留并诊断。失败不留下本次完成标识。A/B manifest 仅使用既有字段，真实 `stopAfterSteps`、事件、partial/completed状态和摘要；comparison元数据另存，来源均 assumed / 未校准，真实车型资料“缺失”。报告读取本次CSV，不重算。用户取消文件选择不调用导出。

## 文件清单与待执行回归

新增源文件：`include/vehicle/paired_experiment.hpp`、`src/paired_experiment.cpp`、`src/paired_window.hpp`、`src/paired_window.cpp`。

修改接线：`src/desktop.cpp`、`src/headless.cpp`、`src/vehicle_scene.hpp/.cpp`、`include/vehicle/csv_writer.hpp`、`include/vehicle/extended_csv.hpp`、`src/manifest.cpp`、`CMakeLists.txt`。未改物理方程或冻结门槛。

新增回归源码：`tests/paired_experiment_tests.cpp`、`tests/paired_cli_test.cmake`、`tests/paired_qt_test.cmake`。注册 `paired.equality/swap/invalid/atomicity/lifecycle/limits/bundle/cli/qt_native`。全部 `NOT-RUN`，未观察 red/green。

- equality：legacy/extended × ICE/EV，每步相同运动；独立后端和Reset再现；bundle另以完整CSV摘要核对extended所有序列化字段。
- swap：预定legacy EV初速20m/s、rolling0、throttle0.4、2s、1ms，CdA0.4/0.9实际求解序列互换、差值变号；不宣称全工况单调或整车精度。
- invalid/atomicity/lifecycle/limits：坏CdA、动力/质量/初态/热/挡位/lateral/步长不一致，unsupported组合，B试算故障、记录准备故障完整前缀，重复控制/暂停单步/Running拒绝，精确容量/超一条/审计到限。
- bundle/cli：Ready单点、Paused前缀、completed、非零grade legacy/extended旧replay与报告，classic locale、极小/最大CdA、负风，阶段写入故障、已有目录/缺父目录/并发sentinel保留。
- native源码入口 `vehicle_desktop --paired-smoke-dir NEW_DIR`：两个真实GL场景、相机同步、小窗口760×640、开始/暂停/单步/Reset/导出、真实导出错误→Reset后不残留旧诊断、worker join；主窗口被动验证原session不变，未应用mass编辑不进入子窗口manifest。Windows注册原生平台测试；非Windows禁用该需图形桌面的检查。高DPI、鼠标交互、保存取消、关闭在途步骤和多窗口长时运行仍需人工原生核查。

`VEHICLE_INTERNAL_ORIGINAL_BODY=ON/OFF` 均沿用既有 `neutralBody` 默认与原创profile显示路径，不新增运行时图像依赖；两种宏配置均未构建验证。`tools/design-review/dual-vehicle-concept.png` 是从已选第一张概念原图复制，原文件保留；仅布局交接，不是实际Qt截图或科学证据。

## 静态检查与限制

已执行宿主 `C:/Program Files/LLVM/bin/clang-format.exe --version`：21.1.8；对新增五个C++头/源/测试做格式化及 `--dry-run --Werror`，退出0。已有文件只按改动行辅助排版。`git diff --check` 退出0。它们均不是参考机23.1.3正式格式门、编译、CTest、原生Qt、性能或科学验收。

最终实际状态与完整差异由 `git status --short`、`git diff` 和未跟踪新文件读取交付；不stage、不commit。既有REQ-022未提交文件继续保留。双GL帧耗时、暂停P95、内存/导出耗时、宏ON/OFF、Windows参考机与Linux核心回归均待获准后执行；旧单车性能不得复用为双车结果。
