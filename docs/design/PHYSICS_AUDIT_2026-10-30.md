# 2026-10-30 物理代码与公式检查任务记录

基线 `dae0c29`。用户要求检查物理代码与公式、补充并验证；禁止启动 Qt 桌面。保持 SI、右手 Z-up、C++20、冻结验收门槛；不以软件回归替代科学验收。

## 任务与写入登记

工作树：`C:/Users/leiwu/.codex/worktrees/e8aa/indigit-cat`；分支：`codex/physics-audit-20261030`。从已 fetch 且与 origin/main 一致的基线创建。

| 任务 | 责任 | 写入范围 | 验收 |
|---|---|---|---|
| PHY-1030-A | cpp-implementer：复现并修复独立侧向 API 非有限值传播 | `src/lateral.cpp`、`include/vehicle/lateral.hpp`、`tests/lateral_tests.cpp`；私有 `build-lateral-audit/` | 先证明非法输入/计算溢出未被拒绝，再最小修复；合法线性方程与正常结果不变，保留过多转向不稳定性研究；每项新增保护有直接回归 |
| PHY-1030-B | physics-architect：纵向/燃油/循环公式核对 | 只读 | 逐项给出公式、单位、实现和测试；实际缺陷给最小复现；假设与证据不足分开 |
| PHY-1030-A2 | 同一 cpp-implementer 顺序执行：三轴地图科学模式姿态合同 | `src/aero.cpp`、`tests/aero_tests.cpp`；私有 `build/physics-audit-20261030/lateral` 输出 | 先复现声明宽姿态有效域后非零姿态被静默接受；按既有 aero.hpp 合同拒绝科学模式非零姿态，保留零姿态结果、探索模式和六轴地图；不改气动公式 |
| PHY-1030-C | physics-architect：轮胎/气动/部件/悬架核对 | 只读 | 核对符号、坐标、功率和载荷唯一所有权；不将原型边界当作实现错误 |
| PHY-1030-D | 主代理：集成、无界面构建与记录 | `CMakeLists.txt`、本记录、相关模型说明及总览/导航；私有 `build-physics-audit/` | 登记新测试，读取完整结果，保留失败与未运行项，检查差异后提交推送 |

写者不得覆盖他人范围。所有编译使用现有固定工具；不安装依赖，不运行桌面程序/桌面 CTest。独立 DeepSeek 复核入口在前一任务已因账号不支持而被拒绝；不重复失败调用，不自动换模型，最终标记未经独立复核。

构建输出调整：原生 CMake 在 managed 工作树输出及系统 Temp 写入失败，未改变 ACL；改用主仓库内独占 `build/physics-audit-20261030/core` 与 `lateral` 子目录，并分别设置私有 TEMP/TMP 后配置成功。源码仍在上述工作树；原始失败日志保留。

## 验证顺序

1. 用原生产实现运行新回归并保留 RED；对疑点先建立实际证据。
2. 做最小修复，运行侧向解析、稳定性与新护栏用例。
3. 独立目录 `VEHICLE_DESKTOP=OFF` 构建；枚举 CTest 确认无桌面入口，再执行相关核心与记录回归。
4. 运行格式门；记录源码、工具、二进制身份和每个失败。后续长测试不能被短测试代替。
5. 将公式核对表、实际执行结果和未解决项补入本记录；不修改冻结科学状态。

## 公式与实现核对

以下为针对当前降阶模型的源码核对，不是对所有输入的数学证明，也不是对真实车辆的精度声明。每项单位采用 SI；状态、速度、力及力矩须按相应头文件指定坐标系读取。

| 模块 | 核对的公式/机制 | 对应验证入口与边界 |
|---|---|---|
| [基础纵向](../../src/simulation.cpp) | 路面切向重力 `-mg sin(theta)`、法向 `mg cos(theta)`；有符号风阻 `-rho CdA (v-w)|v-w|/2`；隐式中点的位移和功使用同一中点；机械账本 `DeltaK+U-W+D` | `physics.*`；聚合力模型没有解析接触力臂，不适用于直接验证悬架 |
| [扩展动力](../../src/extended.cpp) | 固定轴转矩分配使用功共轭的加权轮速；源功 `sum(T_i omega_i)`；滑移耗散 `Fx(R omega-v)`；包含车轮转动储能 | `extended.*`；不能将扭矩/轮径等效力再次当接地力施加 |
| [后驱传动](../../src/rwd.cpp) | `omega_s=G omega_r`；正驱 `Tr=eta G Ts`，反拖 `Tr=G Ts/eta`；`loss=Ps-Pr` | `rwd.*`；固定传动模型，静止带载拒绝，无真实换挡控制标定 |
| [燃油](../../src/fuel.cpp) / [动态燃油](../../src/dynamic_fuel.cpp) | `Ps=Ts omega_s`、`Pe=Ps+Pa`、`Te=Pe/omega_e`；BSFC 经 SI 转换后乘功率得到 kg/s；直接流率使用独立插值；DP 七阶段求积，公共成功后才扣库存 | `fuel.*`、`direct_rate.*`、`dynamic_fuel.*`；拒步不能重复消费燃油，化学能/排气能仍未闭合 |
| [循环能量](../../src/cycle.cpp) | 给定线性速度段，`P=(ma+A+Bv+Cv²)v` 为三次式；先按力零点分段，再三点 Gauss 积分，保持正/负功符号 | `cycle.*`；负轮端功不是已回收电能，循环不是向前求解的驾驶员模型 |
| [线性侧向](../../src/lateral.cpp) | `m(vy_dot+vx r)=Fyf+Fyr+Fy_ext`；`Iz r_dot=a Fyf-b Fyr+Mz_ext`；`alpha_f=delta-(vy+a r)/vx`、`alpha_r=(b r-vy)/vx`；`K=m/L(b/Cf-a/Cr)`，稳态增益 `v/(L+Kv²)` | `lateral.*`；Cf/Cr 是整轴刚度，不重复乘二；新增外力平衡与奇点/非有限值回归 |
| [轮胎](../../src/tire.cpp) / [接触](../../src/wheel_contact.cpp) | 公共侧偏角到 MF 只转换一次；轮轴转速包含轮架轴向角速度；半径力偶保持 `tau_spin=-Reff Fx`；`D=Fx(Reff omega-vx)-Fy vy`，`Pwheel-Proad=-D` | `tire.*`、`wheel_contact.*`；正载荷/前向域，温压仅域检查，没有 MF 原生回正矩 |
| [四轮平面](../../src/component_dynamics.cpp) | 车体科氏项 `vx_dot=r vy+Fx/m`、`vy_dot=-r vx+Fy/m`；接触/气动力矩只累计一次；源功使用相对自转速度 | `component_dynamics.*`；固定几何、规定轮荷与平面约束，不冒充悬架 |
| [悬架](../../src/component_suspension.cpp) | `Rz Ry Rx` 运动学、虚功 `J^T F+B^T M`、分区动能质量矩阵、Christoffel 项；对角缩放/正定检查后 Cholesky 求解；同阶段积分功与运动 | `suspension.*`；原型为受限导向轮系统，不是任意连杆多体；固定世界原点动量变化率的单位分别为 N、N·m |
| [气动力](../../src/aero.cpp) | `q=rho |vrel|²/2`、`F=q A C`、`M_CG=q A L CM+r_ref×F`；三轴与六轴地图的查询合同分开 | `aero.*`、`aeromap_integration.*`；修复科学模式姿态准入，不改公式/插值 |

外部公式对照仅作推导参照，不提供本车参数或科学验收：[NASA 风阻公式](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/modern-drag-equation/)与[相对空气速度说明](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/factors-that-affect-drag/)支撑阻力大小与相对速度定义；[MathWorks 车辆动力学示例](https://www.mathworks.com/help/ident/ug/modeling-a-vehicle-dynamics-system.html)用于核对侧向/横摆的牛顿方程及小角侧偏关系，按本项目的整轴刚度与坐标约定转换，不照搬示例参数或惯量近似。DP5(4) 系数对照 [SciPy v1.16.2 RK45 实现](https://github.com/scipy/scipy/blob/v1.16.2/scipy/integrate/_ivp/rk.py#L377)；误差向量可整体反号，后续绝对值误差范数不变。

## 已复现与修复的两类问题

### A. 独立侧向 API 非有限值与稳态奇点

原 API 的非法状态、阶段/端点溢出和部分解析计算没有明确诊断，可能返回 NaN、Inf；精确 `L+Kv²=0` 时，半径公式甚至返回零，容易被误读为可用稳态转弯结果。

新增七个负例分别在原实现退出 1，再修复输入有限性、力/导数/候选有限性及解析零分母检查。错误输入用 `invalid_argument`，计算非有限用 `runtime_error`，无有限稳态解的精确奇点用 `domain_error`。没有人为引入“接近零”容差；`isStableAtSpeed` 在临界点仍返回 false，有限负分母的过多转向解析结果仍可取得。合法公式及计算顺序保留。

新增两个独立正例：手算 `L=2 m,K=-0.5 s²/m` 的临界前后增益/半径；默认模型在 `vx=10 m/s,vy=±0.2 m/s,r=±0.1 rad/s,delta=0` 时，以 `Fy_ext=±3720 N,Mz_ext=±1854 N·m` 平衡轮胎力，核对四个 RK4 阶段、端点及输入不变。预设归一化容差 `1e-10`，不调用生产辅助函数生成期望值。

### A2. 三轴 AeroMap 科学模式接受未建模姿态

原三轴表可声明宽 pitch/roll 有效域；在范围内的非零姿态，Scientific 查询会静默返回不随姿态变化的系数，违反 [aero.hpp](../../include/vehicle/aero.hpp) 的既有承诺。新增 `aero.unsupported_attitude` 证明正负 pitch/roll 四种情况原先均未拒绝，再在 Scientific 分支显式拒绝非零姿态。

零姿态系数、Exploratory 原行为及六轴地图均保留；未改变插值、参考点力矩、schema 或数值门槛。现有 extended 消费者此前已经要求姿态范围 `[0,0]`，所以本轮修复的是公共查询边界，不声称发现了已有车辆运行的气动力误算。

## 烟雾风洞：哪些应由物理计算承担

真实绕流显示应使用测量或 CFD 得到的速度场驱动示踪。车辆动力学计算车体状态，CFD 计算空气速度/压力；烟雾可视化计算被动粒子输运。单个 Cd 或六分量载荷系数不能恢复空间流场，不能把车辆求解器直接当流体求解器。

| 当前通路 | 实际计算 | 物理含义 |
|---|---|---|
| 主 Qt 风洞 | [vehicle_scene.cpp](../../src/vehicle_scene.cpp) 从快照取相对风、时间与相对路程；[smoke_geometry.hpp](../../include/vehicle/smoke_geometry.hpp) 按障碍包围盒、平滑门函数、正弦偏移生成路径，shader 再调纹理 | 程序化显示；尾涡形状不是计算得到的涡量，透明度不是烟雾浓度；本次未启动 Qt |
| 离线二维平均流场 | [mean_flow.py](../../tools/cfd/mean_flow.py) 提取固定来源 DAT；[smoke_flow.js](../../tools/cfd/smoke_flow.js) 双线性采样并用中点 RK2 解 `dx/dt=u_mean(x,z),dz/dt=w_mean(x,z)` | 基于实测平均场的二维被动示踪；保留逆流、零速、缺测遮罩，不能推导真实瞬态湍流或三维整车流场 |

主显示相位含固定横向显示速度 `2.5 m/s` 与正弦尾流偏移，属于已声明的 assumed 风格，并非错误的流体求解公式。两个通路没有相互接入；二维包的 `source_xz` 坐标不能默认当车体坐标，也没有足够信息恢复整个车身表面载荷。

建议后续最小接入：有来源的只读速度场（身份/hash、几何/工况、SI、坐标、稳态/时序、遮罩）→ 独立被动示踪 → 渲染；气动力则单独由压力/剪切或积分载荷生成。只允许同身份工况的数据互相对应。缺测/场外必须明确停步或诊断，不能悄悄退回程序化烟雾并继续标“物理解”。三维风洞需要三分量空间速度场；二维资料先保留为切面。没有瞬态流场时，不得用随机扰动冒充 LES 或真实尾涡。

上述分工与 [OpenFOAM streamLine](https://doc.openfoam.com/2306/tools/post-processing/function-objects/field/streamLine/) 的“给定速度场输运示踪”相符；[VTK vtkStreamTracer](https://vtk.org/doc/nightly/html/classvtkStreamTracer.html)也是对已有向量场积分，不是流体方程求解器。这些参考不意味着当前应用已接入相应库。

本轮额外运行：二维示踪 Node 测试 24/24、平均流场 Python 测试 12/12 通过；Node 实际 `24.14.1`，与环境清单历史 `24.20.0` 分列，不安装或升级。读取用户本地固定 DAT 成功通过原有 SHA256 准入，提取为 `435×265` 网格，69093 有效点、46182 遮罩点。固定九个种子请求推进 0.001 s，6 个完成、3 个因起点遮罩返回 invalid/elapsed=0；没有补造缺测速度。原始数据与派生包留在 ignored 的本地 build 目录，不提交。该执行只能证明提取与示踪通路运行，仍为 `unvalidated`。

本地原件：`build/physics-audit-20261030/real-mean-flow/flow.json`；源 DAT SHA256 `25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc`；派生包 SHA256 `03cae550724dc71b5e49c25043e0a1dc5dc10e68858d1dda01f4e66f71679de0`。种子与结果见同根 `flow/real-smoke-check.json`，不能据包散列宣称完整 ZIP 已独立验真。

## 本轮构建与执行证据

执行日期为 2026-10-30，Windows / MinGW GCC 13.1.0，CMake 3.31.6，Python 3.12.6，clang-format 23.1.3。源码为上述基线加本轮补丁；构建目录为主仓库下 `build/physics-audit-20261030/core`。构建开启 `BUILD_TESTING=ON`、`Release`，明确设置 `VEHICLE_DESKTOP=OFF`。枚举了全部 286 个已配置测试，未发现 Qt 桌面启动入口；本轮没有启动 Qt，也没有运行 CFD 求解器。

| 检查 | 实际结果 | 可据此宣称的范围 |
|---|---|---|
| 新增回归在原实现上复现 | 侧向 7 个负例分别退出 1；气动姿态负例退出 1 | 修复前缺陷已复现；2 个侧向手算正例在原实现上已通过 |
| 针对性修复回归 | 侧向 15/15、气动 7/7 通过 | 所列输入、奇点、溢出和合法解析结果回归通过 |
| 完整已配置无桌面构建 | 112/112 构建动作完成，退出 0 | 本机工具链可编译、链接；不涉及未启用的外部后端 |
| 全工程 `format-check` | 退出 0 | 固定格式工具检查通过 |
| 全部已配置 CTest | **283/286 通过，3 项超时；退出 8**，总墙钟 885.04 s | 软件回归未全绿；3 项长测验证未完成 |
| 二维示踪 Node 测试 | 24/24 通过 | 含模拟 DOM 的软件测试，未进行实际界面验收 |
| 平均流场 Python 测试 | 12/12 通过 | 提取、格式与异常处理回归通过 |
| 本地实测 DAT 提取与示踪 | 提取退出 0；9 个种子中 6 个完成、3 个按遮罩拒绝 | 数据通路运行；不提升流场科学状态 |
| 文档/索引 | 本轮 4 份文档的 168 个本地文件链接存在；代码索引 34 项检查无错误 | 文件路径检查，不包括外部 URL、锚点或图形呈现 |

CTest 对每项施加的 600 s 是本轮执行预算，**不是科学验收阈值**。以下三项被 CTest 终止，日志尚未报告物理断言失败，也不能据此认为物理断言已通过：

| 未完成测试 | CTest 用时 | 最后已输出的进度 |
|---|---|---|
| `suspension.static_equilibrium` | 600.020 s | `static10`：50/500 样本，物理时间 1 s；接受 14750、拒绝 0；该进度墙钟约 302.966 s |
| `suspension.coupled_energy` | 600.018 s | `conservative-mode`：50/500 样本，物理时间 1 s；接受 15823、拒绝 9779；该进度墙钟约 389.483 s |
| `suspension.refinement` | 600.019 s | `refine-mode-r1`：50/500 样本，物理时间 1 s；接受 15823、拒绝 9779；该进度墙钟约 412.106 s |

物理步长、模拟时长、样本数及验收阈值均未缩减。当前证据尚不能区分并行资源竞争、实现成本和积分工作量对耗时的贡献；未进行性能归因。已完成的悬架单凸包、加减速和左右载荷用例分别用时约 124.97、280.58、283.57 s。三项长测应在充足预算的构建机上单独续跑，并保留全部结果。

### 可复现入口与身份

本机实际配置与全套运行命令如下；变量路径区分源码和可写输出，不新增依赖：

```powershell
$auditSource = 'C:/Users/leiwu/.codex/worktrees/e8aa/indigit-cat'
$auditTools = 'C:/Users/leiwu/indigit-cat/tools'
$auditBuild = 'C:/Users/leiwu/indigit-cat/build/physics-audit-20261030/core'
New-Item -ItemType Directory -Force -Path "$auditBuild/tmp" | Out-Null
$env:TEMP = "$auditBuild/tmp"
$env:TMP = "$auditBuild/tmp"
$env:PATH = "$auditTools/qt/Tools/mingw1310_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = "$auditTools/qt/Tools/mingw1310_64/lib/gcc/"
& "$auditTools/.venv/Scripts/cmake.exe" --fresh -S $auditSource -B $auditBuild -G Ninja -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON -DCMAKE_BUILD_TYPE=Release "-DCMAKE_CXX_COMPILER=$auditTools/qt/Tools/mingw1310_64/bin/g++.exe" "-DCMAKE_MAKE_PROGRAM=$auditTools/.venv/Scripts/ninja.exe" "-DCLANG_FORMAT_EXE=$auditTools/llvm/python/clang_format/data/bin/clang-format.exe"
& "$auditTools/.venv/Scripts/cmake.exe" --build $auditBuild --parallel 6
& "$auditTools/.venv/Scripts/cmake.exe" --build $auditBuild --target format-check
& "$auditTools/.venv/Scripts/ctest.exe" --test-dir $auditBuild --output-on-failure --parallel 4 --timeout 600 --output-junit "$auditBuild/results.xml"
```

以下为**尚未执行**的长测续跑入口，沿用上面的环境变量；7200 s 只增加执行预算，不保证足够，也不改变任何科学阈值：

```powershell
& "$auditTools/.venv/Scripts/ctest.exe" --test-dir $auditBuild --output-on-failure --parallel 1 --timeout 7200 -R '^suspension\.(static_equilibrium|coupled_energy|refinement)$' --output-junit "$auditBuild/results-long.xml"
```

本机 `core/identity.json` 记录 169 个 CMake/C++/头文件/测试 CMake 文件的散列及 39 个可执行文件的散列；测试结束后逐文件重核对，源码不一致数为 0。源码集合指纹为 `8711f97249c04c46f9049f6ba3eeedc94d93297ed30bc02e343ad4189975a178`。构建对应基线 `dae0c29` 加本轮已验证补丁，不把随后文档提交的身份冒充编译时身份。

| 已测试二进制 | SHA256 |
|---|---|
| `vehicle_cli.exe` | `541244691d0bf2f1b6b77c2f2a3380a3c47cfb75297ab991300af5d38038f592` |
| `vehicle_lateral_tests.exe` | `65e6e7d96a3b4e4cbc38acde83588ca1ee1631fe52e15539c59a02aaf06d79e0` |
| `vehicle_aero_tests.exe` | `39eb4cadcf12da2af2e7e8a746cccd46e94d277410427f846205bfccc807543a` |
| `vehicle_component_suspension_tests.exe` | `0d55e7511cd8e094d7ae368fce62bbafdd61214a0dfe8de89255fe6d480fbbf1` |

原始日志在主仓库 ignored 目录 `build/physics-audit-20261030/`：`core/configure-local-temp.log`、`core/build.log`、`core/format-full.log`、`core/ctest-all.log`、`core/results.xml`、`core/Testing/Temporary/LastTest.log`、`core/identity.json`；针对性 RED/GREEN 日志在 `lateral/`；示踪测试在 `flow/node-smoke.log`、`flow-python/mean-flow.log`，实际数据执行在 `real-mean-flow/` 与 `flow/real-smoke-check.json`。这些本地原件未纳入 Git；远端仅保存本报告中的结果摘要和身份，其他机器需要按命令复现。早期输出目录/TEMP 权限失败及一次宏引号编译失败日志也保留，不计作成功构建。

最终生产链只读检查查看了六个代码/测试/CMake 文件的实际差异，未发现阻断项：确认有限负分母仍可用、正常 RK4 算式保持、异常类型与头文件一致，气动负例确实位于声明域内且登记名称匹配。该检查来自同一 GPT 家族，不作为项目要求的独立把关，也不补足三项未完成长测。

## 尚未关闭的边界

- 世界显示轨迹使用公开步端点速度/航向更新，而纵向路程由 DP 积分；直线加速时两者单步通常相差约 `a h²/2`。原合同用于显示，故本轮不更改物理/记录身份。若世界位置用于科学比较，需先规定精度与耦合合同再改积分。
- 真实轮胎/动力/悬架/气动的同身份参数、测量不确定度和独立留出数据仍不齐；化学能、真实控制器、完整三维流场和产品部件接入未因本次回归完成。
- 三项悬架长测在本轮执行预算内未完成；不能宣称全套回归通过或相关长期收敛/能量验收通过。
- 独立 DeepSeek 复核入口仍不可用；GPT 设计链核对和软件测试不能替代两道独立把关。本轮保持 **未经独立复核**，不更新冻结科学状态。
