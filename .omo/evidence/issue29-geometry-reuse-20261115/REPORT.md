# #29 临时几何与导数存储复用：本机工程验证

状态：本候选两项持续唤醒长测均在原 7200 秒门内通过；独立 Grok 复核 APPROVE（codeQualityStatus=WATCH，无阻塞项）。科学验收 **EXCLUDED**。这是本机工程测试结果，不关闭整个 #29。

## 绑定与范围

- 已按用户批准将 #14/#25/#26/#27/#28/#29 环境、格式和既有诊断证据合入远端 main：`c192e6ec07e956f601236f6691958c90b2a3360a`。原主目录较早的未提交改动保留。
- 本轮独立分支：`codex/issue-29-geometry-reuse`；产品候选提交：`30af133d36598204a535e615047005daf7a9c7d2`。本候选未合入 main；含复核回执的 `52413c3` 已推送独立分支，发布回执见 ../../reviews/issue29-geometry-reuse/publication.json。
- 唯一产品改动为 `src/component_suspension.cpp`。不改原测试、CMake、计算公式、运算次序、误差控制、步长门或任何冻结容差；不改 GitHub Actions。
- 同一台 macOS、Apple Clang Release 构建；固定工具与完整命令见 `base.json`、构建日志、`build-identity.json`。`long-preflight-identity.json` 绑定正式重跑的库、二进制与源码哈希。

## 改动与可检验机制

1. 将几何构造算术体抽为写入输出引用的内部重载。`mechanics()` 直接写入本次新建且值初始化的 `Mechanics::k`，省去另一个同尺寸 `Geometry` 的分配、初始化和搬运。原返回拥有对象的包装保留给其他调用点。
2. 同一次 `evaluateAt()` 内复用一份局部 `Geometry<Dual>`：每个配置方向的 lift 与之后的速度方向 lift 覆盖原有字段。没有跨调用缓存、全局状态或线程共享存储。
3. 初值依赖保持：几何构造中依赖零初值的字段仍来自新对象值初始化；lift 中所有导数承载字段逐次覆盖；其不写的偏移字段仍为原来的零值。复核须特别核对此项，不能仅凭测试通过推定。

`candidate.diff` 保留实际差异。减少分配是 confirmed；完整长测是否消除超时以本轮退出码为准。

## 等价性与性能（完整长测之前执行）

`run-pairs.sh` 驱动原测试夹具的 0.2 秒前缀，公共采样间隔 0.02 秒，分别运行 prototype/suspension 的 drive/mode 场景。r1 为 ABBA 次序；r2、r4 使用同初态与对应步长细化。分配插桩单独执行，不作为计时样本。

总计 36 次执行、22 组严格比较（18 组 baseline/candidate 跨版本对照及 4 组 baseline 重复控制）全部通过（`comparison.json`）。比较包含配置/初态标识、38 状态量、四轮轮载、阶段字段的 binary64 位模式 SHA-256、接受/拒绝步计数、步长与误差摘要，以及每一个接受步 CSV 的逐字节一致性。阶段哈希覆盖 RHS、质量矩阵、Christoffel 项、势能梯度、非保守力、加速度、转向力矩/弹簧力/轮载/自转量、完整机械 Jacobian、端口时间导数、能量账本功率与能量/残差标量；不是所有公开几何字段的穷举证明。

| 0.2 秒前缀（r1） | baseline ABBA 均值/s | candidate ABBA 均值/s | 本轮耗时下降 |
|---|---:|---:|---:|
| prototype drive | 6.964523 | 5.052696 | 27.45% |
| prototype mode | 15.421502 | 13.851719 | 10.18% |
| suspension drive | 6.942530 | 5.413884 | 22.02% |
| suspension mode | 14.882164 | 13.919820 | 6.47% |

计时包含初始化后的采样输出与阶段哈希计算开销，并非独立内核计时。样本少且桌面后台负载非受控；这些是同机局部实测，不是普遍速度保证，也不能外推 10 秒测试一定满足 7200 秒门。

独立 scalar `operator new` 插桩：suspension mode 累计申请字节 80,935,385,840 → 15,680,763,120，drive 17,325,928,448 → 11,077,314,944（`allocation-summary.json`）。这是累计字节，**不是峰值内存**；不计直接 malloc/对齐分配；含相同前缀工具开销。

已有手工导数诊断在 baseline/candidate 均退出 0，stdout 逐字节相同。它覆盖两个几何偏移夹具、18 轴、153 个混合 Hessian 对及完整 28×28 Jacobian 有限差分趋势。该诊断不新增或批准科学门槛。

## 针对性回归与证据工具自检

- 21/21 受影响非 long 测试通过，退出 0：含 joint late mechanical rollback、辅助状态拒绝、力/力矩和接触所有权、失败原子性等；见 `targeted-fast/`、`targeted-fast.xml`。
- 14/14 邻接调用方测试通过，退出 0：powertrain、aero、electrical、thermal、recording；见 `caller-regression/`、`caller-regression.xml`。
- 最终重新配置/构建与全仓 format-check 退出 0；正式测试前核心库与短对照使用的核心库字节相同。悬架测试重新编译仅刷新诊断用源码 head 标记为 `30af133`，哈希变更已明确记录。
- 监控器成功/失败控制分别传播退出 0/7；失败控制持续 11 秒，得到两次环境快照。
- 对照比较器在独立复制的输入上：未篡改控制退出 0；改动一条接受步的 h 后退出 1。正式原件不变（`comparator-control.json`）。

## 正式长测与环境记录

原命令入口为 `sh .omo/evidence/issue29-geometry-reuse-20261115/run-long.sh`，两项串行；CTest 注册仍为 `TIMEOUT=7200`、`RUN_SERIAL=true`。`caffeinate -i` 仅在所属命令生命期防止空闲睡眠，不改变求解行为或 CTest 时间限制。第一项失败后继续第二项，两项现均已结束。因已确认的合盖睡眠污染了 coupled 原轮的连续墙钟验证，悬架轮结束后通过 `run-awake-coupled.sh` 在新目录追加一次持续唤醒重跑；追加轮亦已正常结束，运行中未重启。原失败记录与 12 份 CSV（86,932,338 字节）已完整归档，重命名前后哈希核对成功（`sleep-interrupted-trajectories.json`），不以新结果覆盖。

| 测试 | 本轮状态 | CTest 退出码 | 实测耗时 |
|---|---|---|---|
| prototype_drive.coupled_pitch（睡眠干扰原轮） | CTest Timeout；程序输出 PASS 不覆盖失败 | 8 | CTest 31657.28s；monitor 6931.50s |
| suspension.refinement | CTest Passed | 0 | 6006.88s |
| prototype_drive.coupled_pitch（追加持续唤醒轮） | CTest Passed | 0 | 5985.43s |

每项独立保存 invocation、完整 stdout/stderr、CTest XML/LastTest、真实 CTest 聚合退出码与约每 10 秒一条环境记录。CTest 的退出码不是被超时终止的测试进程的直接 wait 状态；这里分别记录 CTest 聚合退出码和程序文本，不伪造测试进程的直接 wait 状态。样本包含 load average、所属进程 CPU/RSS、电源、系统调度/速度限制及高占用进程名称，不记录进程参数或环境变量。

`powermetrics` 无密码能力探测失败，故实际 CPU 温度/频率**不可用**。pmset 限制值 100 不能证明没有温度影响。监控查询若超时会明确记录不可用；十秒采样无法排除样本之间的短暂变化。

## 本轮运行中的环境异常

系统日志确认 2026-11-15 09:40:57 -0800 发生 Clamshell Sleep，随后多次短暂 DarkWake 后继续睡眠（`sleep-wake-events.log`）。原 coupled 轮 UTC 总历时 31656.932410 秒、监控 monotonic 历时 6931.503182 秒、CTest 计时 31657.28 秒（XML 四舍五入为 31657.3）；最大 UTC 采样间隔 1806.515505 秒，29 个相邻样本的 UTC 与 monotonic 增量差大于 5 秒。这里的 5 秒只用于诊断时钟间断，不是新增验收容差。114 个样本记录到 `CPU_Speed_Limit=20`。不据此推断 CTest 内部计时实现，也不将此运行判为连续墙钟性能门通过。

`caffeinate -i` 只阻止空闲睡眠，不能阻止合盖睡眠。原进程保留至结束；用户随后开盖保持唤醒。悬架轮最大 UTC 采样间隔 10.4491 秒、无上述时钟间断，全部速度限制样本为 100，环境查询均退出 0。两项已结束回执的完整统计见 `original-run-results.json`；三轮最终统计见 `long-summary.json`。

## 状态边界

本轮仅解决 #29 的两个本机长测耗时问题与候选优化验证。短前缀严格相等不证明所有输入全域等价，也不能用历史长测通过替代当前候选结果。#29 的 600 s/1 ms 至少三次正式性能协议、完整 Linux/Mac 参考环境、Qt 帧预算、打包等未满足条目仍单独记录，不能由本轮 7200 s 长测时限验证代替；不因此关闭整个 #29。0.1% 温度门仍未批准，1% 和其他冻结门槛不变。科学验收 EXCLUDED。

独立复核：[Grok 原文](../../reviews/issue29-geometry-reuse/REVIEW.md)，APPROVE / WATCH，被审提交 `1715849a4481109341a12ea82a810fbf5cf88c72`。另开会话 `01a1e2c6-6eaa-7441-94f3-5a7f10f45f73`，运行元数据记录 `ccs-xai/grok-4.7` / `high`；sidecar 与模型回执见同目录。复核与实现不同模型家族；这是一次工程复核，不冒充两道相互独立的科学把关。

## 最终实测与结论边界

追加 coupled 轮的 UTC 总历时为 5985.830588 秒，monitor 为 5985.831470 秒，CTest 为 5985.43 秒。592 个环境样本均为交流电，速度限制均为 100，环境查询均退出 0；最大相邻 UTC 采样间隔 10.206381 秒，无上述 UTC/monotonic 间断。最后一次采样至结束 8.039146 秒。十秒采样仍不能排除间隙内变化。

- **confirmed**：冻结候选的 suspension.refinement 与追加 coupled_pitch 均满足原 7200 秒 CTest 门；原睡眠轮仍为 Timeout/exit8。全部冻结输入及 baseline 构建产物哈希核验通过。
- **confirmed（限定范围）**：18 组跨版本短前缀及 4 组 baseline 重复控制严格一致；同一候选的两轮完整 coupled 12 份 CSV 逐字节一致，覆盖六档采样和接受步轨迹。后者是 candidate/candidate 重复性，不能冒充 baseline/candidate 全时域等价。大体积轨迹保留本地，不入 Git。
- **confirmed（限定范围）**：短前缀 ABBA 样本耗时降低，scalar-new 累计申请量减少；不能据此分离两个优化各自贡献，或推导完整运行普遍加速比例。
- **unresolved / 未执行**：全输入域等价证明、无环境扰动的全时域 baseline/candidate 性能对照、当前候选全仓/全部七项 long 回归、600 s/1 ms 至少三次协议及完整参考环境/Qt/包验证均不由本轮替代。

完整 coupled 的 mode 接受步为 164328/328409/656567，drive 为 23055/45642/90863，各档拒绝步均为 0。drive 的末两档差异仍有非单调（约 2.93e-13 → 2.40e-12），仅说明现有工程测试满足其原 1% 断言，**不是**联合 A5 全向量科学收敛结论。悬架独立日志的 oracle_pass=true 同样只按其工程测试范围解释。

小体积归档：environment.jsonl 的无损 gzip 副本入库，原件仍留本机；manifest.json 记录归档文件哈希及解压后原件哈希。复算完整汇总需保留的本机构建/轨迹和固定 Python（collect_long.py），不得自动重跑长测以补文件。

归档空白检查：git diff --cached --check 退出 2，原因仅为原始 CTest/pmset 输出的行尾空白或末尾空行；为保留原件未改写日志。该归档检查未通过，不混同已退出 0 的产品 format-check。详见 archive-diff-check.log/.exit。

复核保留的 LOW：非平移分支中 Geometry<Dual> 与 Mechanics<WideDual> 的存活期有重叠，现有 scratch 声明覆盖；无需为此改动已测候选。复核限制也保留：JUnit system-out 有截断，完整 PASS/FAIL 文本以 LastTest.log 为准；long-summary.json 的 stdout_prototype_pass_marker 仅扫描 XML，不能作为完整输出中不存在该标记的证明。最终 format 构建的精确 cmake argv 未单独存档，现有证据是实际构建输出及退出码，不伪造命令回执。
