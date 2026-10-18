> HISTORICAL SNAPSHOT / 历史原文：`docs/AGENT_HANDOFF.md` @ `8752261`. [归档说明](../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# Agent 接手文档：数字汽车原型

更新：2026-10-11。本文是当前本地工作成果、用户决策和验证证据的交接，不代表完整科学平台已实现。接手时先检查实际文件与工作区，不能只凭本文宣称完成。

## 1. 当前结论与用户目标

项目已有可运行的 Windows C++20 / Qt 桌面与无界面纵向模拟。最新完成原创 **G80 M3 风格近似车**及假设四驱／8挡燃油扩展。不是厂家 CAD、宝马标定模型或 CFD。

用户的重要决策：

- 最初要求根据中文 docs 生成代码、启动查看效果，并上传到 `https://github.com/leopold1989/indigit-cat.git`。
- 要求协调其他 Agent 改善多因素模型、车身、道路和内部结构，以及胎温、引擎温度、气流动画。
- 曾选择 F80，之后指定日本 BMW G80 官网；最新明确：“你只需要模仿g80m3，不需要完全一致”。
- 最新范围确认：**原创 G80 风格展示与假设四驱8挡物理同时完成**。已经实施。
- 第三方精细模型路线曾调查并暂缓，现改为原创程序化近似；没有下载、购买或接入调查的 Sketchfab 宝马资产。
- BMW 330i 与后驱 Tesla Model 3 首期基线保留，G80 是额外展示／探索候选，不替换基线。

原来用户认为 F80 外壳与内部结构过于粗糙。当前 G80 版本已由本会话实际查看前、后和内部截图，但**用户尚未对最新版视觉效果作出评价**。不要把自检当作用户验收。

## 2. 必读资料与约束

| 文件 | 用途 |
|---|---|
| `docs\PRD.md` | 范围、模式、可测验收门槛、里程碑和未决输入 |
| `docs\ARCHITECTURE.md` | 技术边界、物理约定、数据／能量语义、验证策略 |
| `README.md` | 实际运行、构建、CLI、截图检查与已实现限制 |
| `docs\DRIVING_FACTORS.md` | 多因素全景；列表不等于已实现 |
| `docs\MODEL_SELECTION.md`、`docs\MODELS_EXTENSIONS.md` | 模型分级与扩展范围 |
| `docs\MODEL_ROUTING.md`、`.github\agents` | 仓库原生 Agent 职责与路由；模型目录是历史快照 |
| `.github\copilot-instructions.md` | 项目约束 |

必须使用 C++，相关文档保持中文一致。域／应用不依赖 Qt、OS 或存储；UI 只消费不可变快照、发送命令，不能持有可变求解器。内部 SI，右手 Z 向上，车体 X 前、Y 左，姿态序列化 `[w,x,y,z]`。力、力矩必须明确坐标与参考点，禁止重复施力。

参数来源 `official_spec`、`measured`、`calibrated`、`estimated`、`assumed` 与验证状态分开。不得用缺失数据的默认数值冒充厂家数据；渲染质量不证明科学精度。物理时间独立于渲染，拒绝／试算步不得累计两次能源。科学记录不能静默丢样本。

## 3. Git 与工作区状态

- 本地仓库：`D:\数字汽车`；Windows 环境，命令和文件路径使用反斜杠。
- origin：`https://github.com/leopold1989/indigit-cat.git`。
- 最新本地提交仍为 `de03326f7ae9aba6efb2a896b2c300b58bb12f31`，标题 `Initial C++ vehicle dynamics desktop prototype`。
- 初始提交当时已推送并核对远端 SHA；**后续扩展、G80 图形／物理和当前交接文档未提交、未推送**。本次没有重新核查远端是否有别人的新提交。
- 不要直接 `git add .`。本地包含其他安装 Agent 的改动，先分类再提交，禁止回滚或覆盖不属于本任务的文件。

本轮相关新增源码：

`include\vehicle\extended.hpp`、`include\vehicle\extended_csv.hpp`、`src\extended.cpp`、`tests\extended_tests.cpp`、`src\vehicle_scene.hpp`、`src\vehicle_scene.cpp`。

相关修改包括桌面、CLI、CMake、README、PRD、ARCHITECTURE、模型选择、行驶因素和 Copilot 指令。初始 legacy 的 `src\simulation.cpp`、`include\vehicle\simulation.hpp` 与原物理测试未作功能替换。

其他 Agent 安装工作需要保留／单独核查：`.gitignore`、`CMakePresets.json`、CMake 可选 GoogleTest、`tests\gtest_demo.cpp`、`tools\build-sci.ps1`、`tools\versions.json` 和 `gt_build.log`／`gt_cfg.log`／`gt_inst.log`。交接时另发现 `tools\verify\`、`vcpkg.json`、`vcpkg_installed\`，**本会话未检查其内容或验证成功**，不能认领、删除或直接上传。

## 4. 可用环境与准确命令

当前原型已经装好项目隔离的 Qt 6.8.3、MinGW 13.1.0、Python 工具虚拟环境、CMake 3.31.6、Ninja。未来 VTK／Chrono／HDF5／MSVC／CFD 等不能根据安装清单就认为可用；不是当前桌面运行的必要条件。

```powershell
# 项目根目录；只有新环境或缺失依赖时才需要 setup
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

构建脚本保留 `V:` 到项目根的映射，规避中文 MinGW SDK 路径。必须保留 `GCC_EXEC_PREFIX` 的 ASCII 工具链路径；仅通过映射盘调用 g++ 不足以解决 Unicode 链接问题。预设包含构建所需环境。不要占用别人使用的 `V:`，脚本会核对映射。

```powershell
# 已有 V: 映射时的增量构建与测试
Set-Location V:\
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug --output-on-failure
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^extended\.' --output-on-failure

# CLI 默认 legacy；启用扩展必须明确指定
.\build\vehicle_cli.exe --model extended --powertrain combustion --duration 60 --output V:\build\g80-inspired-assumed.csv

# 创建窗口，运行／暂停／单步，导出截图和 JSON 后退出
$p = Start-Process V:\build\vehicle_desktop.exe -ArgumentList '--smoke-dir','V:\build\smoke' -Wait -PassThru
$p.ExitCode
```

截图检查可加 `--electric`、`--legacy`、`--hot-demo`。后者是显式高初温教学工况，不是正常驾驶实测。Windows CLI 使用 `wmain` 与 MinGW `-municode`，文件路径从宽字符构造，勿破坏中文输出路径。

Qt 部署应使用 `V:\build\vehicle_desktop.exe` 这样的 ASCII 路径；`windeployqt` 直接收到中文路径曾出现误导性的部分成功。没有现成 lint／format 目标。

项目最近实际启动过，窗口响应正常，随后进程正常退出 0。**交接时不保证有活跃窗口**，可用 run 脚本打开。

## 5. 代码地图与执行架构

| 文件／组件 | 当前职责 |
|---|---|
| `include\vehicle\simulation.hpp`、`src\simulation.cpp` | 保留 legacy 纵向固定挡模型／应用对象，隐式中点路径 |
| `include\vehicle\extended.hpp`、`src\extended.cpp` | 独立 `ExtendedExperiment`，轴组滑移／热／增压／换挡／固定理想四驱 |
| `src\desktop.cpp` | worker 中唯一可变模型、命令、快照、配置冻结、曲线、原子 CSV、桌面 smoke |
| `src\headless.cpp` | 不加载 Qt；共享同一应用对象；legacy 默认、extended 显式选择 |
| `include\vehicle\extended_csv.hpp` | 扩展专用列、完整冻结输入和能量语义 |
| `src\vehicle_scene.*` | 只读快照的兼容 OpenGL 2.1 场景、原创网格、HUD、动画／检查视角 |
| `tests\extended_tests.cpp` | 11 个可选择 extended 案例，新增 AWD 检查嵌入原案例 |

桌面默认扩展燃油，60 s，公共步长 1 ms。配置改变必须重置新实验。显示缓冲允许覆盖旧快照，科学记录保留每个接受步；当前有界记录容量 60002、命令队列 32。桌面 CSV 通过临时文件和 `QSaveFile` 原子提交，需暂停；CLI 失败可留下不完整文件且返回非零。

## 6. 扩展物理：必须保持的语义

目前只有平路前向纵向运动，前后各一个“两轮聚合轴组”。静态前后等轴荷；不包含横摆、垂向、动态负荷转移、空间接触或真实悬架。轮组惯量／温度是聚合值。

滑移：

- `s = Rω − v`；`κ = s / max(|v|, regularization)`。
- 接触力为假设 `μ(T) Fz tanh(Cκ κ / (μ(T) Fz))`，不是标定 Pacejka。
- 实际滑移耗散 `Fx*s ≥ 0`，80% 输入胎温节点。
- 滚阻和制动是轮上被动扭矩，不再作为车身外力加一次。
- 车身仅由实际轮胎接触力、气动力和显式前向域支承反力驱动。

燃油新默认：

- 假设8挡比 `{4.8, 3.1, 2.2, 1.7, 1.3, 1.0, 0.82, 0.68}`，主减速 3.46。
- `frontDriveTorqueFraction = 0.35`，前35%／后65%固定理想分配；驱动和发动机制动同权重。
- 理想耦合轴速 `gearing * (f*ωfront + (1-f)*ωrear)`。
- `sourcePowerW = Σ axle.driveTorqueNm * axle.wheelSpeedRadS`；发动机制动功亦按各轴求和。不同轮速时不能再用总扭矩乘后轮速。
- 发动机 idle floor 只用于扭矩包络／热源／附件的假设替代，不是实际耦合轴速，更不是动态曲轴／离合器。
- 固定分配不是中央差速器、M xDrive 动态控制或厂家扭矩分配；所有比值均 `assumed`。
- EV 工厂默认前分配为0，后驱单速比9；非零 EV 前分配显式拒绝，避免暗改既有路径。

ICE 包络 rpm 节点 `{800,1500,2500,4500,5500,6500,7200}`、Nm `{140,220,360,390,370,310,0}` 完全假设。增压一阶迟滞、公共步边界换挡、断扭和驻留时间是现象学近似。外部引擎热源约 `8000 W + 0.30*(接合时油门*包络扭矩*lookup轴速)`，冷却随温差／车速变化；不是燃油化学能、效率或油耗反推。

环境包含干湿雪冰附着乘数、海拔标准压力／理想气体密度、固定胎压滚阻、载荷、附件和额外风阻面积。无真实湿度／水滑或动态胎压。

DP5(4) 自适应嵌入误差控制，刚性估计限定微步；零速事件显式定位。所有连续运动、温度和能量状态用同一 tableau 积分，接受公共步原子提交，失败／拒绝不重复积累。

### 快照／CSV 易错点

`ExtendedSnapshot.motion.driveForceN`、`brakeForceN`、`rollingForceN` 是扭矩除半径的**等效量，不是实际接触外力**。真实前后接触力在 `axles[a].longitudinalForceN`。渲染已使用真实接触力与域反力。

机械预算包含平动＋两轴旋转动能、驱动功／气动功与滑移／制动／滚阻／发动机制动耗散。热预算独立。legacy 的功率／滚动角身份式不能用于 extended；车轮角来自各轴积分，不是位移除半径。

新 CSV：

- schema `longitudinal-slip-thermal-4`（W1 D3 起；新增世界 X 与左右轮荷列）
- model `assumed-fixed-split-slip-thermal-v0.3`
- 冻结 split、比值、求解器、热参数和来源；每轴实际驱动／发动机制动扭矩有独立列。
- EV 引擎相关列为空／不可用；不允许伪造引擎、SOC 或燃油输出。
- 无实验包、哈希校验、导入重算、HDF5 或回放。

## 7. 图形实现与已解决问题

原创 G80 风格：平滑冠形车身／车顶、斜玻璃、纵向双格栅、细化灯组／进气口、宽轮拱、分叉轮辐；座舱有桶形座椅、后座、仪表台、中控与近似右舵。结构模式有直六层叠罩、进排气管、双涡轮、散热器／风扇、管路／支撑和传动示意。

主外壳 9760 四边面／39040 顶点（7744 不透明、2016 玻璃），附加细节另行缓存。采用逐顶点法线、上下文拥有的 display list、网格尺寸透明排序缓冲；不要恢复原先768固定排序数组。上下文销毁需释放缓存，Qt 绘制后应显式重置相关 GL 状态。

重要故障与解决：

- 曾把 helper 定义误插进 `cylinder`／`ellipsoid` 内，首次整合编译失败；现已移到 namespace 层并真实编译成功，不能仅靠源码脚本宣称编译通过。
- 直接在 `paintGL` 用 QPainter 的 HUD 曾不可见，采用鼠标透明、半透明子 `HudOverlay QWidget` 修复。不要未经实际截图检查就移回原路径。
- 新玻璃在 MSAA 4 下重复暂停帧出现少数 RGB 通道±1的差异，导致严格整帧相等 smoke 失败。当前明确使用 **samples=0** 并重置 GL 状态，最终四条显示路径严格冻结检查均通过。若重启 MSAA，需真实复验，不能放宽检查隐藏问题。

所有热／气流动画用快照仿真时间与位移；不使用渲染帧数或墙钟。气流是相对风的解析示意，非 CFD；温度颜色／等值线不代表轮胎红热、烟雾或表面温度场。正常热源不会为了好看凭空放大。

`VehicleScene::setInspectionView(int)`：

- 0 前三分之四；1 后三分之四；2 高位近侧座舱视角。
- 结构透视用 `showStructure` 单独控制；摄像机动作不推进物理。
- EV 结构保留电池／后电驱；legacy ICE 为后驱示意，扩展 ICE 为假设 AWD 示意。

## 8. 实际验证证据

（W1 更新：现注册 45 项 CTest——13 physics、14 extended、9 CLI、6 lateral、3 aero，Linux 45/45；以下为 W1 前记录。）本次最终完整构建成功，默认 **37/37 CTest**：13 physics、13 extended（含 `extended.load_transfer` 纵向载荷转移、`extended.lateral_turn` 侧向接入）、5 CLI、6 lateral（横向二自由度模型，见 `docs/LATERAL_MODEL.md`）。额外 GoogleTest 非默认依赖。这不是整车标定或科学验收。

AWD 检查包含0／1分配边界、非等轮速功率闭合、驱动／发动机制动分配、非法分配、EV拒绝非零分配与第8挡边界；位于原 `extended.launch_slip`、`extended.shift_boost` 等案例，无新增测试注册。

最终实际桌面 smoke：

| 目录 | 路径 | 结果 |
|---|---|---|
| `build\g80-final-default` | 扩展 ICE | 成功、窗口有效、暂停整帧相等、单步1 ms |
| `build\g80-final-electric` | 扩展 EV | 同上 |
| `build\g80-final-legacy` | legacy | 同上 |
| `build\g80-final-hot-demo` | 显式高初温 | 同上；不是正常工况 |

每组含 `desktop.png`、`structure.png`、`bodywork.png`、`rear.png`、`interior.png`、`desktop.csv`、`desktop-smoke.json`。早期 `g80-smoke` 至 `g80-smoke4` 是**失败诊断过程**；`g80-smoke5` 开始冻结通过，以 `g80-final-*` 为最终证据。

独立60 s CLI 输出 `build\g80-awd-assumed.csv` 实际完成：末速约59.0041 m/s、挡位7、引擎333.543 K、前胎293.873 K、后胎296.328 K；最终机械残差约 `6.04e-8 J`、热残差 `-4.18e-7 J`。这些是默认假设模型输出，**不是宝马实测或0–100验收**。8挡存在不意味着默认60 s必须升到8挡。

此前 F80 v0.2 曾做 GUI／CLI逐行一致比较；本次 v0.3 没有重做该项，不能直接继承为新版证据。完整独立 simulation-reviewer 报告也没有取得；实现 Agent 自检不能当独立复核。

分段包络／换挡处收敛仍显式未验证，不得把光滑测试推广为全域。1080p 帧时 P95 已有测量（VTK 基准与应用场景，见 `docs/ACCEPTANCE_CONDITIONS.md` §2；有一次瞬时抖动原因未明）；10 分钟实时性、响应 P95、实验数据校准尚未测定。

## 9. 官方参考与未验证信息

用户指定：

https://www.bmw.co.jp/ja/all-models/m-series/bmw-3-series-m-models/bmw-m3-sedan.html

直接读取页面可确认标题 G80、车型 BMW M3 Competition M xDrive Sedan，配置中出现32HJ，以及直六 M TwinPower Turbo、8速 M Steptronic Drivelogic、M xDrive 等公开描述。内部路由含2024-g80 **不能据此冻结实际年款**。

搜索摘要曾混入全球／第三方尺寸、功率和质量，未直接核实日本对应版本，所以没有作为模型参数。不要复用“530 PS／650 Nm”等摘要并直接标 `official_spec`，须找到匹配年款／市场／配置的原始来源。

Sketchfab 调查仅验证公开元数据许可证标注，未证明上传者原创权利或内部几何。下载端点需要登录返回401。当前用户选原创近似，**无需继续该下载路线，也无需索取账号、Cookie或访问令牌**。

## 10. 接手后的优先动作

1. 读本文、PRD、ARCHITECTURE；`git status --short` 分类当前工作区，保留其他安装 Agent 的成果；不要将工具／依赖安装目录整包提交。
2. 运行窗口查看最新版前后／内部结构，获得用户具体视觉反馈；不要重复盲改相同粗糙原语，也不要声称照片级渲染。
3. 后续物理改动先说明模型／能量／坐标语义，再做针对性测试；尤其 AWD 非等轮速、拒绝步原子性和显示暂停。
4. 若准备提交／上传，先审查资产许可、安装目录忽略规则和改动归属；本交接请求不等于授权本次提交／推送。
5. 科学后续方向仍为模型身份冻结、官方／测量数据来源、负荷转移、真实悬架／多体、燃油与冷却、离线气动图，而不是靠更精细渲染填补精度。

委派建议：小任务直接做；大任务按职责划分不重叠文件。`physics-architect` 做实质物理设计，`cpp-implementer` 有界实现，`reference-researcher` 核实来源，`simulation-reviewer` 独立复核，`build-runner` 执行命令。明确工具可用性与停止条件；研究 Agent 曾因没有联网工具而返回未验证，主会话后来直接核查，不能把该 Agent 报告当已验证资料。

## 11. 可直接交给下一位 Agent 的启动提示

> 请先读 `docs\AGENT_HANDOFF.md`、`docs\PRD.md`、`docs\ARCHITECTURE.md`、`README.md`，并检查 `git status`。项目是未校准的 C++20／Qt Windows 纵向原型，当前原创 G80 风格近似展示和假设35%前／65%后四驱8挡已落地，legacy与后驱EV保留。请勿下载宝马资产、冒充厂家参数或将渲染当科学验证；勿覆盖其他Agent的安装改动。根据用户下一条具体需求继续，先核查现有源码与实际截图证据，使用现有构建／测试命令，明确区分实现完成、软件检查通过、用户验收与科学验证。
