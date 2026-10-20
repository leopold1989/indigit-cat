# Chrono 独立离线适配器

实现范围为 [REQ-028](../../docs/requirements/REQ-028.md) / [DES-020](../../docs/design/DES-020.md)。这是独立 MSVC / C++20 工程，未接入默认 Qt/MinGW 应用。BMW E90 / TMeasy 是 `assumed` 示例，并非 US 2024 BMW 330i G20；真实参数、轮胎标定域和独立实验数据均缺失，状态始终 `uncalibrated/unvalidated`。软件检查不能关闭科学验收。

当前结果（2026-10-20，DES-020 §12）：三项实现的软件验收完成。修订后的完整 CTest 10/10、SDK-free 8/8、clang-format 23.1.3 检查通过。生产源码、车辆 exe 与 SDK DLL 与上一阶段逐项哈希一致；本次只改测试/说明。事前冻结的 6 s 零对照及 ±0.05 在第6000接受步逐轮模pi差均满足正/负因果方向，3001行事件前历史对齐，无分支跳变/半周歧义；原始角不扣初值、不扣零对照。原0.5仍成功6000行，实际轮角非零且非请求拷贝，车体/世界速度不同且逆旋算术通过。新证据在同级 `build/req028/evidence-task6-causal-20261020-01/`，包括原始六角、范围、差值、实际事件边界及哈希。最终代码未经独立复核；assumed、uncalibrated/unvalidated，不构成科学验收或bump steer定量证明。

§11 首轮历史记录（保留，非当前状态）：三项实现落盘后曾因动态绝对角同号断言阻塞。SDK-free 8/8、完整 CTest 9/10；+0.05末步 FL=-0.0023997364918381366 rad、FR=+0.052585975814394968 rad，yaw为正。原始负角、失败断言版本、manual FAIL 日志与全部哈希封存于同级 `build/req028/evidence-task6-completion-20261020-01/`。§12明确否决该过强动态判据并要求事前冻结的配对因果检查；历史失败不改写为通过。

补遗前历史验证边界（保留）：SDK 无关契约测试（7/7）与真实 Chrono 集成测试（chrono.contract.frame_ref、chrono.cli.real，合计 9/9）曾在本工作树实际构建并通过。真实构建使用隔离 SDK（Chrono 10.0.0 + 精确 Eigen 3.4.1，身份见 `.omo/evidence/EVD-chrono-build.md`），不再使用 `D:/数字汽车/tools/thirdparty` 的旧 DLL/头文件。旧结果不能作为本次补遗的通过记录。

## 输入、字段与生命周期

- `--steer` 和 `steeringNormalized` 的单位为 `1`，合法域 `[-1,1]`，正左负右，直接传入 Chrono 驾驶通道。实际 FL/FR 轮角由 `wheel.GetState().rot` 的局部 Y 轴经车体逆旋转投影取得，单位 rad，折叠到 `[-pi/2,pi/2)`；包含当前悬架/前束姿态，不扣初始值，不等于驾驶请求或滑移角。无接触、零速仍可定义；非法四元数或 XY 投影不超过 1e-12 使整候选失败。
- O 固定为主底盘 REF 原点。位置为 `GetPos()`，世界速度为 `GetPointVelocity(0)`；`q_bw=[w,x,y,z]` 表示车体到世界，`RotateBack` 将同一点世界速度变为车体速度。输出包含世界/车体三分量、带符号 `vel_body_x_mps`、非负 `speed_norm_mps`、姿态和 yaw。底盘 COM 相对 REF 偏移另记元数据。
- `du_body_dt_mps2` 是相邻接受步的车体纵向速度分量差分，非惯性加速度；首接受步为空且 `du_body_dt_available=0`，初始化不补造历史。差分用实际接受时间间隔。
- 四轮顺序 FL/FR/RL/RR。支承为地面对轮的世界 +Z 力分量 N；报告点 P 在接触时为轮心，零报告的 P 可为零。新增逐轮世界 XYZ 诊断 `M(O)=M(P)+(P-O)×F`，单位 N·m，O 为本行报告时刻底盘 REF；不是底盘实际受力矩或净力矩，不再施加。原始 F/P/M/O、中间杠杆臂及结果非有限均失败。400×80 m assumed 有限水平补片、轮心守卫和元数据共用常量，开区间 `(-200,200)×(-40,40)` m；不保证整个接触足迹有效。
- 保持 `Synchronize(t_n) → Advance(h) → ReportTireForce`。`force_kinematics_time_s=t_n`，`force_report_time_s=t_(n+1)`，`force_sampling=post_advance_cached_tmeasy`；不会额外同步或推进以伪造步末瞬时接触力。
- Chrono 拥有各质量部件重力、悬架/约束，TMeasy/车轮链拥有接触力，E90 拥有驱动/制动；气动禁用。内部 SI，右手 Z 上、车体 X 前 Y 左。无燃油、电量或能量账本副作用。
- 单一所有者串行调用 `initialize(config)`、`step()`、`cancel()`、`reset()`。Created / Ready / Cancelled / Failed 明确区分；只在全部必需通道校验后发布完整接受快照。失败保留最后接受时间/计数/快照并禁止继续推进，不承诺 Chrono 内部回滚。复位重建模型和地形，分配新 runId、清空历史；失败时旧快照仅保留在带旧身份的诊断里。初始化运动量单独可选返回，不是接受步。
- Ctrl+C 仅置标志，所有者在公共步边界确认取消；步内请求允许当前步结束，下一步前停止。取消退出 130 并保留部分结果。

## 严格 CLI 与记录

| 选项 | 默认值 / 合法域 |
|---|---|
| `--duration` | 5 s；有限 `(0,60]` s |
| `--step` | 0.001 s；有限 `(0,0.01]` s；最多 1,000,000 公共步 |
| `--throttle` / `--brake` | 0.6 / 0.8；`[0,1]` |
| `--throttle-at` | 1 s；`[0,T]` s；固定爬升长度 1 s |
| `--brake-at` / `--steer-at` | 精确 `-1` 禁用，否则 `[0,T]` s |
| `--steer` | 0；`[-1,1]`，单位 1，正左 |
| `--output` | `chrono_check.csv`；非空新路径，目标及 `.partial` 都不得存在 |
| `--help` | 只能单独使用，不创建模型或文件 |

先完整验证所有输入和工作量，再创建模型和输出。数值完整消费十进制/科学计数法，拒绝空串、缺参、空白、十六进制、尾随垃圾、上下溢、NaN/Inf、未知或重复选项、位置参数、缩写和 `--key=value`。短工况必须显式传 `--throttle-at 0`，不会自动修正默认事件时间。

计划 `N=floor(T/h)`，若舍入后 `N*h>T` 再减一；拒绝零步，不补尾步。摘要和元数据明确请求时长、计划步数、有效时长和截尾量。输入在公共步起点取样，事件不切步；制动不隐式取消油门。每步检查有限、严格前进的目标时间及后端实际时间兑现。

CSV 小版本为 `chrono_offline_contract=3`，精确 48 列：保留原 34 列，随后为 FL/FR 轮角和按 FL/FR/RL/RR 各 XYZ 的 12 列世界力矩；使用 classic locale 和 `max_digits10`。schema 2 历史文件不改标、不追补。记录后端版本、源码提交/配置时脏状态、参数来源、求解设置、完整调度、REF/COM、数据身份和字段单位。每行仅在接受后流式写入，接受数与成功记录数分别统计。写入、flush、close 或 rename 失败退出 1；配置错误退出 2。`.partial` 以 `CreateFileW(CREATE_NEW)`（或 POSIX `O_CREAT|O_EXCL`）原子独占创建，写入走同一句柄，无“检查后截断打开”竞态；只有计划步全部接受/记录且成功关闭后，才以 `MoveFileExW` 非替换语义把 `<output>.partial` 改名为目标并打印完成摘要。失败/取消保留可辨部分结果和 stderr 诊断，目标目录不会自动创建。目标名是唯一持久完成标记；不承诺断电恢复。

冻结隐式线性 Euler / BARZILAIBORWEIN，最多 150 次迭代，记录后端实际容差；轮胎步 0.001 s。步长上限只是软件边界，不证明刚性稳定、接触收敛或能量守恒。

## 构建和本地测试

先读 [ENVIRONMENT](../../docs/ENVIRONMENT.md)。在已有 vcvars64 环境中使用绝对 CMake/Ninja 路径，`$source` 为本工作树 `adapters/chrono`，`$build` 为任务独占 ASCII 目录。共享 `V:` 指向主目录时不得改映射，也不要直接运行主目录构建脚本。

```powershell
$cmake = 'D:/数字汽车/tools/.venv/Scripts/cmake.exe'
$ctest = 'D:/数字汽车/tools/.venv/Scripts/ctest.exe'
$ninja = 'D:/数字汽车/tools/.venv/Scripts/ninja.exe'
& $cmake -S $source -B $build -G Ninja "-DCMAKE_MAKE_PROGRAM=$ninja" -DCMAKE_BUILD_TYPE=Release -DCHRONO_ADAPTER_CONTRACT_ONLY=ON -DBUILD_TESTING=ON
& $cmake --build $build
& $ctest --test-dir $build --output-on-failure --no-tests=error
```

此模式只有 `chrono_contract_tests`，没有 `vehicle_chrono_check`。八项 `sdk_free_fixture` 测试（含新增 `wheel_angles`）直接链接生产解析、角度/报告诊断、状态发布和 CSV 代码，用局部合成模型注入故障；其 `SDK_FREE_FIXTURE` / `SYNTHETIC_CONTRACT_FIXTURE_NOT_CHRONO` 记录仅用于软件检查。它们不验证 SDK 驾驶通道、REF API、轮胎时序或实际轨迹。

真实构建（已在本工作树验证）使用隔离 SDK 安装根 `C:/Users/94720/.codex/worktrees/chrono-offline-contract/chrono-offline-sdk/install`。该 SDK 的 `cmake/ChronoConfig.cmake` 曾因 `EIGEN3_INCLUDE_DIR` 的反斜杠路径而无法解析；Task7 恢复已修复安装包入口，现可正常导入。适配器仍保留历史规避方式：显式设置固定的 Eigen 导入目标、查找 OpenMP，并直接 `include` 隔离 SDK 的 `ChronoTargets.cmake`，维持现有固定目标导入方式。历史失败记录保留。在已有 vcvars64 环境中配置：

```powershell
& $cmake -S $source -B $build -G Ninja "-DCMAKE_MAKE_PROGRAM=$ninja" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON -DChrono_DIR=<install>/cmake -DEIGEN3_INCLUDE_DIR=<eigen-3.4.1>
& $cmake --build $build
& $ctest --test-dir $build --output-on-failure --no-tests=error
```

CMake 输出实际 Eigen include 并拒绝非 3.4.1，同时断言 `chrono/ChVersion.h` 的 `CHRONO_VERSION` 精确为 `10.0.0`（冻结）。真实测试 `chrono.contract.frame_ref`（真实 `GetPointVelocity(0)` / `GetFrameCOMToRef()` 路径，含非零线速度 + 非零角速度 + COM≠REF 换点断言：独立 ω×杠杆臂公式、COM 偏移符号、q/-q，再加静止平地直行四轮正支承）与 `chrono.cli.real`（加速/制动/正负转向/重复/静直/截尾/非法输入/输出失败）连同 7 项 SDK-free 共 9/9 通过；真实 CLI 工件保存于构建目录 `real-cli-*`。实测加速 5 s 末速 12.088 m/s，静直支承 FL/FR/RL/RR ≈ 5337/5347/4781/4788 N 全正，左转 yaw ≈ +0.262、右转 yaw ≈ -0.319，正左映射成立。计划 steer 0.5 工况在 400×40 m 补片内于 t≈5.6 s 越过 ±20 m 横向边界，适配器按域检查以退出 1 + 诊断 + 保留 `.partial` 正确拒绝（`real_cli.cmake` 的 `steer-half-domain` 显式覆盖该偏离，不以 0.05 静默替代）。这些均为软件运行事实，不是科学验证。

## 2026-10-20 §11 首轮历史执行记录（当时 Task6 阻塞）

上述 400×40 / schema 2 / 9 项通过及 0.5 越界段落属于补遗前历史。新 400×80 / schema 3 二进制已原样执行 `--duration 6 --steer-at 3 --steer 0.5`：exit=0，planned=accepted=recorded=6000，6000 行、每行 48 列，最终实际时间 6.0000000000003384 s，完成目标存在且无 `.partial`。不覆盖旧 5604 接受步 / 尝试 5605 步失败日志及文件。

独立加速两次 CSV 字节一致；制动、1 s 固定步、±0.05 均 exit=0 且完整记录，必需数值有限、首行导数为空、元数据和双时间标签一致。±0.05 的绝对轮角同号要求仍失败：正请求 FL=-0.0023997364918381366、FR=+0.052585975814394968；负请求 FL=-0.050948871446536675、FR=+0.0044897473133740321 rad，yaw 分别为正/负。未调整物理模型、角度偏置或断言；父任务已要求等待书面架构增补。11 个非法输入 exit=2 / 无输出；同输出路径并发 exit=0/2 且完成 CSV 与独占加速结果字节一致。完整 CTest 不因该已知失败重复执行。

## 历史记录（2026-10-11，非本次结果）

`evidence/brake.csv` 和 `evidence/brake-downsampled.csv` 原样保留。以下是旧实现的历史记载，字段定义存在原型缺陷，不能作为修复后运行或科学结论。

| 历史场景 | 原记录 |
|---|---|
| 直线加速 5 s（1 s 起 throttle 0.6） | 末速 12.088 m/s；末差分 2.142 m/s²；四轮载荷和 18748 N |
| 4 s 起 brake 0.8 | 末速约 -0.14 m/s；前轴 7273→11504 N，后轴 11438→7254 N |
| 3 s 起转向请求 0.05 | 历史说明误写为“0.05 rad”，实际是无量纲驾驶请求；历史 yaw 0.262 rad 未重新测得 |

旧速度取世界 X 的 COM 速度，却与 REF 位置混用；旧“加速度”包含伪造首样本差分。上述载荷和不能用来宣称守恒，历史轨迹不能证明修复后正左映射。当前工作尚未经跨模型家族独立复核。
