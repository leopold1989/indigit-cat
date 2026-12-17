# Q3 交接：REQ-052 卡片读回与可访问性

基线 b81846a88ce29fcf2ee9578602846d240cc8bda4；工作树 qtclose-cards-20261026；分支 codex/qtclose-cards-20261026。仅改分配的五个产品/测试文件及本任务 .omo 文件；未改 Host/Scene/CMake/物理/include，未合入 D，未 push/merge。scientificStatus=unvalidated，未经本轮独立复核。

## 接口及行为

- Bindings 与 DES-054 四个 Scene public API 不变。Host 继续将 partStateJson().toVariantMap() 并入 pushTelemetry；桥完整替换快照，parts、selectedPart、selectedInstance 及 parts[].spinRateDegPerSec 原样透传。
- 选中真值为 canonical selectedPart + selectedInstance（轮组为空字符串，轮实例 FL/FR/RL/RR）；不使用 inspectionState().selectedPart。缺部件、轮选择字段或有限且在 [0,180] 的速率读回时，速率编辑/应用禁用，不推断速率 0。
- requestedRate 只作编辑草稿；换目标/实际速率变化时同步读回；相同宿主刷新不会覆盖尚未应用的速率草稿。设置宿主值不发用户命令，不通过 onValueChanged 发命令。旧 FL 不再支配 native FR/RL/RR/轮组选择。
- 桥从现有真实控件派生 ui.numberEnabled（wind/crosswind/mass/throttle/brake/grade/density）、ui.flagEnabled（tunnel/airflow/smokeOnly/structure/thermal）。这是显示读回，无新增 Bindings，无 Host 新接口，无第二会话状态机。
- 原有所有动作和视觉体系保留。暂停标签明确为拆解时间轴；分析自转独立，未改 std 模型。新增稳定 objectName：runDiagnostic、partVectorDiagnostic、partTimelineStatus、partSelectionStatus。诊断可选中/Tab 访问，原始几何距离标签保留并换行。
- LOW-1：本树基线没有构造调用者；Q2 的 GUI 宿主负责构造。公共构造契约仍可被 worker 调用违反，已用 Release 原码复现；现在在首次读取控件之前抛明确 std::logic_error，禁止空 Bindings 伪成功。原有跨线程调用拒绝、QPointer 与可重入销毁保护保留。
- LOW-2/3：旧版真实 QQuickWidget 事件分别复现 15→0、FR 读回却向 FL 发 spin；新代码相同测试通过。

## 实际验证

所有 shell 使用 rtk 和显式工作目录。V:/tools 固定 Qt 6.8.3、GCC 13.1、CMake/Ninja、LLVM 23.1.3 只读。私有项目 .omo/q3/CMakeLists.txt；Release/QT_NO_DEBUG，windows QPA。不改仓库 CMake，不安装工具。LSP status：0 installed/0 active，使用编译诊断与 qmllint。

1. 修改前：`rtk powershell -NoProfile -ExecutionPolicy Bypass -File .omo/q3/run.ps1 -Stage baseline`，原 bridge 全套通过，artifact 场景设置真实输出路径；原断言未弱化。原意图：真实 Widget 转发、所有 availability 组合、NaN/Inf/越界/禁用、host/bridge 销毁、worker 调用、最多 120 UI 历史。
2. 修改后：同命令 `-Stage final-verified`：configure/build/desktop.card_bridge/q3.native_components 均 exit 0（各 CTest 1/1，--no-tests=error）。精确命令、退出码见 final-verified/*.json。组件 QtTest 10 passed/0 failed/0 skipped（含 init/cleanup），原始记录 final-verified/components-qttest.txt。
3. `rtk powershell -NoProfile -ExecutionPolicy Bypass -File .omo/q3/checks.ps1`：固定 SDK qmllint 全七组件 exit 0；LLVM 三个 C++ 文件 --dry-run --Werror exit 0。非全仓 format-check 声明。
4. RED：probe.ps1 分别加载 git archive b81846a 的 QML，red-rate/qttest.txt 与 red-wheel/qttest.txt exit 1，记录实际 0 vs 15 与 spin/wheels/FL vs FR。red-thread/qttest.txt 为原 Release bridge 的 worker 构造回归 exit 1。失败不由缺测试、常数比较或源码 grep 产生。
5. 组件实际事件：select/clear、展开/合拢/暂停/继续/reset、手动进度文本输入、begin/cancel/default/vector 三坐标、spin/axis/rate、宿主更换轮目标、pending rate 草稿、缺/非法速率、merged/empty、Tab/Shift+Tab、长诊断无横向溢出。使用真实桥 + std DisplayParts 的私有测试适配器，不是 Scene/MainWindow。

中间失败保留在 green-2..7、probe-1..3：首次 CTest 缺 console 输出，增加独立 QtTest 文件保存后确认实际失败；数组严格比较不适合浮点，改为逐坐标 QtTest 比较；等待原生 focus/布局事件完成后发送下一组按键。初始 fixture 析构次序造成的 ui=null 警告已由先销毁 QML 根解决。一次错误的逗号串用例参数产生 Function not found（red-qml），不作为缺陷 RED。一次私有 RED 项目重复 AUTOMOC 头导致构建失败，调整为所选 CPP 同目录头后才执行 RED；不把基础设施失败当产品回归。

## 限制及清理

不宣称 MainWindow/真实 Scene 的组合通过：待父先集成独立核验 Q1/Q3，再由 Q2/父执行 HostGUI、旧 layout/inspection/camera/pressure 等全受影响集、1200×760/1920×1080 @1/1.25/1.5、viewport 快捷键隔离、原始距离数值/锚点、部署与性能门。组件 focus 测试不能证明 Host shortcut 上下文；私有 std 适配器不覆盖 Q1 Scene 的重编辑回滚包装。没有系统截图或完整视觉 QA PASS。

已读 frontend、visual-qa、computer-use；仅采用保持组件体系、焦点可见、长文本和真实表面原则。Web/React/HTML 重设计、浏览器检查、第三方依赖和子代理不适用且未使用。数值五技能已读，无物理/求解/能量改动。OpenGL FIX.md 已读，不改驱动、BlackApps、全局设置/服务。

Computer-use 只读过窗口列表，无任何输入/截图；短暂启动的私有 manual 模式未做交互即停止，不计验收，不占 GUI 租约（manual-cleanup.json）。只清理自有进程、Y: ASCII alias 和 .omo/q3/tmp；不删工作树/他人文件/构建/映射。原始日志与私有二进制保留在 ignored .omo/q3，便于父独立核查；内容哈希见 hashes.json，产品实际 diff 见 actual.patch。
