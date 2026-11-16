# automotive-prototype-design-20261023 - Work Plan

## TL;DR (For humans)

**Who this is for and what changes for them:** 汽车原型设计者可以通过组件选型和布置比较动力、车身姿态及持续能力；教师和演示者使用同一套物理结果。

**What you'll get:** 可重放的原型方案、约束与取舍比较、下一项测量建议，以及能够追溯来源和验证范围的设计包。

**Why this approach:** 先接通已有车辆内核并建立一致的质量、力和能量关系，再开放批量设计和交互。真实数据与模型能力决定结论能用于哪些场景。

**What it will NOT do:** 不承诺碰撞、制造认证或实时流体求解；不把合成数据当实测，不让语言模型直接替代数值求解器。

**Effort:** XL
**Risk:** High - 车身、轮胎、动力、电与热的联合状态及独立验证存在较大集成工作。
**Decisions to sanity-check:** 自定义原型优先；燃油和纯电都保留；数值代理须先证明数据与性能收益。

Your next move: 已收到执行授权，先交付计划，再依次执行；策略修订和科学声明按各自证据关口处理。

---

> TL;DR (machine): XL / High; automotive prototype definition, coupled dynamics, bounded studies, Qt/AI workflow and auditable evidence.

## Scope
### Affected user and ideal state

面向通过组件选型、布置和实验比较设计汽车原型的研发者；教师和演示者复用相同内核。执行 agent 使用本计划作为文件交接入口。用户已于本会话明确要求 ulw-execute；执行范围为下述路线，交付 main 的既有授权持续有效。科学验收和用户策略审核分别处理。

基线为本地 main 996823c98c8bdad540ef25525c42872cb8a92e18（tree 4fd7d8e），不是重新拉取远端的声明。已有 ComponentVehicle、MF52 四轮接触和19状态 FourWheelPlanar；悬架测试当前只是独立oracle，生产悬架、component会话/CLI/Qt尚缺。dynamic应用/记录可复用架构，不能把其状态或化学闭合能力移植宣称。旧计划及EVD-027/028/029保留原候选范围。

| Row | Statement | Reason |
| --- | --- | --- |
| IS-1 | 目标、设计变量、派生量、工况和不确定输入分开，自定义原型身份稳定。 | 参数修改可解释、可重放。 |
| IS-2 | 组件改变后质量、完整CG/惯量、轴荷和空间检查一致更新。 | 布置真实影响动力和姿态。 |
| IS-3 | 源机、轮胎、悬架与车身闭环，力和功唯一施加。 | 决策建立在正确的耦合上。 |
| IS-4 | ICE/EV峰值、持续能力、SOC/热和能量能力边界可见。 | 峰值不能替代连续性能。 |
| IS-5 | 多工况筛选可行候选，解释取舍、排序稳定性和下一测量。 | 设计者得到可执行的下一步。 |
| IS-6 | AI只编排受限实验并引用实际结果，数值代理有独立准入。 | 语言生成不充当数值真值。 |
| IS-7 | Qt设计、比较、教学和演示共享物理与记录。 | 交互变化不会分裂模型。 |
| IS-8 | 来源、权属、独立holdout、适用域和科学状态可审计。 | 判断结果何时可用。 |
| IS-9 | 冻结配置可复算，变更可追踪，失败/域外/取消无假成功。 | 长研究可恢复且不污染证据。 |
| IS-10 | 方案包、构建证据和样车试验回流形成可复用成果。 | 支持研发交接与积累。 |
| GAP-1 | component内核未接生产悬架及完整应用。 | 不能支撑原型姿态工作流。 |
| GAP-2 | 当前固定分区和对称几何缺任意组件装配。 | 偏置和转动惯量会失真。 |
| GAP-3 | 缺原型级目标、变量、约束和冻结配置。 | 现有调参不等于设计空间。 |
| GAP-4 | 缺联合DC/SOC/热持续能力。 | 能量端口不能泛化。 |
| GAP-5 | 缺有界研究、可行前沿和测量建议。 | 人工逐次试跑难比较。 |
| GAP-6 | 真实数据、第三方参数/权属/环境和独立参照有限。 | 开源算法不自动补齐数据。 |
| GAP-7 | component缺CLI/报告/MCP与Qt完整流程。 | 核心能力尚未可用。 |
| GAP-8 | 历史工程结果不是当前全门或科学验收。 | 结论须绑定候选和方法。 |
| GAP-9 | 缺恢复、代理准入、试点和知识回流依据。 | 无依据的完成声明会误导。 |

### Must have

- 新模式 opt-in `prototype`；legacy/extended/dynamic 的配置、manifest、默认模式与已准入语义保持兼容。
- C++20/SI/右手Z向上，body X前Y左；每个力矩有坐标系、参考点、单位、唯一所有者。Qt-free/std-only领域层，应用管状态和记录，适配器管JSON/外部库。
- 建议新 std-only `vehicle_prototype` 模块依赖既有core/common；`adapters/prototype`做输入边界；CLI/Qt/MCP通过同一应用服务，不形成循环依赖。新文件均是 planned 输出，现有 References 单独列出。
- 装配使用固定车体基准O、组件局部R/t、完整CG和惯量，质量唯一分入簧上/簧下。旋转惯量与平行轴项独立推导，spin惯量不得重复。旧v1在 `src/component_vehicle.cpp` 约束CG=(0,0,h)和对称轮位，仅精确可表达时适配；否则typed unsupported，不能清零横向CG。
- DES-037当前为14q/38机械积分分量，不包含SOC/燃油/DC/热库存。新增状态进入单一联合stage RHS和误差控制；不得嵌套各自advance或在端点补算热/电。拒步及迟发错误回滚全部机械/库存/工作/记录。
- 五种来源值固定为 official_spec / measured / calibrated / estimated / assumed；用户设计目标按assumed并关联需求，不自造来源枚举。价格须有币种/年份，未知不当0；必要约束unknown不能算feasible。
- 目录/原件/标定/验证以source-family和原始试验ID去重；同源CSV/DAT或轨迹切片不是独立holdout。新测量形成新版本，失效受影响旧结论。
- 每项交接记录工程执行、科学验收、商业/试点三种状态。NO-GO可以完成准入审计，不等于代理已实现、真实整车已验证或商业收益已证明。
- 任务1按现存最大编号+1建立 `E/allocation.json`，映射符号 REQ.PD、DES.PD、EVD.upstream/sources/method/aero/surrogate/PD-validation/crosscheck/PD、DES.surrogate、REV.PD 到实际新编号路径；并行作者只用各自预留号，不复用否决号。
- 一个cpp-implementer写代码。read-only研究、不同文档写入者、构建/复核可并行；每次物理/数值/测试/UI改动都需要不同模型家族复核及证据门。单家族环境只能标未经独立复核；task35是总审计。

Source matrix（固定调研快照，执行前核对适用性）：

固定入口：[AuVeCoDe 主流程](https://github.com/TUMFTM/AuVeCoDe/blob/fa194c2ae0c5839d647887e95a565c8829dcd88a/01_MAIN_functions/MAIN_AuVeCoDe.m#L40-L120)、[Open-Car-Dynamics 耦合](https://github.com/TUMFTM/Open-Car-Dynamics/blob/94f8fb187fb0ed22bba1d809bd74f66d1ff75af4/lib/ocd_vehicle_model_cpp/include/ocd_vehicle_model_cpp/vehicle_model_impl.hpp#L102-L122)、[FASTSim manifest](https://github.com/NatLabRockies/fastsim/blob/6a07d4d816c847d500315a4e5759e157853c563b/pyproject.toml#L5-L18)、[T3CO manifest](https://github.com/NatLabRockies/T3CO/blob/ce8853ea8915b6bd6bdc7c1a83633f255e2946ef/pyproject.toml#L43-L52)。

| Reference | Pinned SHA | Useful entry | Constraint |
| --- | --- | --- | --- |
| AuVeCoDe | fa194c2ae0c5839d647887e95a565c8829dcd88a | MAIN_AuVeCoDe.m 40–120：包络/质量/动力迭代，check_LDS_change.m 42–75：收敛判断 | MATLAB2020b+ / LGPL3；借鉴方法，不复制其阈值或百分比单位。 |
| Open-Car-Dynamics | 94f8fb187fb0ed22bba1d809bd74f66d1ff75af4 | vehicle_model_impl.hpp 102–122；states.hpp 11–39；ride_height.cpp 29–74 | Apache2/C++20；AV21关键实车参数不公开，WindowsMinGW未验证。 |
| FASTSim | 6a07d4d816c847d500315a4e5759e157853c563b | roadload.rs 26–63；drive_cycle.rs 17–34 | 当前3.1.0/Python>=3.10,<3.16，Rust/Python可选；车名非官方数据证明；LICENSE Apache2与pyproject classifier差异需登记。 |
| T3CO | ce8853ea8915b6bd6bdc7c1a83633f255e2946ef | optimization.py 249–295；pyproject.toml 43–52 | 可选FASTSim>=2.1.1,<2.1.3且Python<3.11；不能与FASTSim3/项目Python3.12直接拼接；混合英制须SI适配；不能复制无限energy_audit_error_tol。 |
| Chrono | 项目已冻结10.0.0，按ENV恢复证据 | 可选多体对照 | MSVC独立进程；安装不等于应用接入，不能与MinGW直接混链。 |

HolisticPowertrain仅为方法参考：调研SHA f51aeae458c7b23ec8ab4aaf51f11f668880353b未找到根项目许可；MATLAB/Simscape不是默认工具。未经补证不复制分发。来源条目和链接由任务3证据卡固定，不把README宣传当本项目验证。

### Must NOT have (guardrails, anti-slop, scope boundaries)

不扩展碰撞/麋鹿、厂家CAD、制造图纸/认证、实时CFD、实车自动控制、未经准入数值代理、任意shell或模型自行改门槛。冻结PRD/ACC不改；策略/门槛修订仅草案待用户审核。原始Mean Results、客户资料不自动上传。无新增采购/云预算、隐式工具/SDK和定时任务。旧计划task13被拒清理保持原状，不在本计划重排队或把其未准入材料当合格来源；独立assumed fixtures只验工程接口。

## Verification strategy

自动化QA和证据采集由agent执行；用户策略批准、每增量跨家族复核和科学验收是独立关口。用户已批准执行，无须等待泛化的“继续”确认。

- Test decision: 有意义的C++/Python行为回归采用TDD（读既有测试→必要新反例失败→实现→通过）；文档采用QA-by-read，结构解析只检查机器消费的任务字段/DAG/路径。不能以词句存在测试代替审阅。
- Evidence: `E` 是执行ledger登记的本工作树证据根；loop模式取currentAttemptDir。每任务有 `E/task-N/happy`、`failure`、`verification.json`、`cleanup.json`，含commit/tree、输入/二进制hash、命令/退出码、原始输出和适用域。QA临时文件与证据分开；每资源有清理回执。
- `RD key` 表示按 `E/allocation.json` 解析实际文件并完整审阅，不是虚构现有命令；记录逐条判断及引用。任务中的新测试名和CLI参数均为 planned acceptance contracts，执行前必须实际注册/实现，不能因没有匹配测试判通过。
- `CLI` 指当前工作树新构建 `vehicle_cli` 的实际路径；不借用旧二进制。计划参数：`--model prototype --prototype-config <json> --output <new.csv>`、`--prototype-study <json> --output-dir <newdir>`、`--replay <manifest>`、`--prototype-report <manifest> --report-output <html>`、`--prototype-bundle <manifest> --output-dir <newdir>`。身份分别 `prototype-definition-1`、`prototype-run-1`、`prototype-study-1`。
- `TC 'regex'`：按ENV确认参考工具路径及空闲V映射，先 `.\\tools\\.venv\\Scripts\\cmake.exe --build --preset windows-mingw-debug`，再 `.\\tools\\.venv\\Scripts\\ctest.exe --preset windows-mingw-debug -N -R 'regex'` 确认非零，随后同ctest `--output-on-failure --no-tests=error -R 'regex'`。命令从正确工作树执行，不能改变他人使用中的V映射。
- `TCALL` 为同ctest `--preset windows-mingw-debug --output-on-failure --no-tests=error`；`FORMAT` 为同cmake `--build --preset windows-mingw-debug --target format-check`，要求0。无桌面时允许已登记的Linux core核验，但不能据此声明Windows/Qt通过。
- 冻结门以ACC原文为准：数学归一化误差<=1e-10；解析位置/速度<=0.1%；闭合系统10s能量<=0.1%；h,h/2,h/4最后差<=1%；CFD先迭代收敛再三网格最后差<=2%；同环境重放<=1e-6；合格独立实测整车主指标<=5%。适用时检验约束残差，不能假装模型已有该约束。
- 性能严格引用ACC现有方法：core600s/1ms实时比>=1；Qt窗口1920×1080，每次总计600帧、丢弃前10帧，CPU墙钟P95<=16.7ms；暂停反馈每次1000样本P95<=100ms。按ACC各项规定连续运行3次、每次均须达门，并保留计时边界和GPU/桌面会话限制。运行预算不得替换/缩短正式性能门。
- 实际Qt用OS自动化与截图；若HTML报告需浏览器，按用户偏好Vessel。窗口、端口、Job对象、临时路径全部自有且配对清理，日志成功字样不覆盖非0退出码。
- 九类对抗检查按触发事实登记：malformed_input、prompt_injection、cancel_resume、stale_state、dirty_worktree、hung_commands、flaky_tests、misleading_success_output、repeated_interruptions；不适用须理由。错误、取消、域外、unknown和NO-GO均不能假成功。

## Execution strategy
### Parallel execution waves

| Wave | Tasks | Goal / parallel lanes |
| --- | --- | --- |
| A | 1–6 | 基线后REQ、来源/上游证据可独占并行；DES依赖REQ；方法汇总其证据。 |
| B | 7–12 | 原型定义：唯一代码写入者顺序实现；独立复核/证据可并行。 |
| C | 13–18 | 机械/源机/电/热/气动→联合会话；同一核心文件写入串行。 |
| D | 19–24 | CLI→有界研究→可行前沿→不确定性→测量→方案包。 |
| E | 25–30 | Qt/教学与MCP/AI依赖已合格应用，代码仍单写入者；代理准入文档独占。 |
| F | 31–36 | 系统场景、数据/外部对照、构建性能、独立审计、交付；证据审阅可并行。 |

每波独立任务工作树；先记录波次goal与每checkbox的tier/attempt/opened_at再派发，根协调者只改.omo、整合与Git交付。一个DoneClaim必须由独立上下文AdversarialVerify confirmed才成为[x]。如验收真实失败，按ulw-execute重复同签名/第三次失败/4小时上限处理为[~]并传播依赖；失败改动不落main，不能拆新任务重试以绕过上限。允许一次真实harness修复。最终F项审查已落工作和已知缺口，不因已如实登记的[~]本身失败，也不能因此宣称整体产品完成。

研究预算策略为可逆初值，非已测容量：单solver、最多20候选、20工况、全研究400次实际eval（重试/细化/样本全计入）；batch<=20、1800s，solver120s、model300s、input256KiB、model output1MiB、CSV64MiB、研究disk2GiB、job memory2GiB、cancel grace5s，参考既有schema_build默认。先计数再执行，总wall/modelcalls也必须在study配置冻结；缺预算拒绝。恢复不清零，不能自动另开study绕过。性能专用运行按冻结测量要求另有明确资源配置。

### Dependency matrix
| Todo | Depends on | Blocks | Can parallelize with |
| --- | --- | --- | --- |
| 1 | none | 2, 3, 4, 5, 13 | none |
| 2 | 1 | 5, 6, 7, 10 | 已满足依赖且文件独占的A文档/只读lane |
| 3 | 1 | 6, 7, 33 | 已满足依赖且文件独占的A文档/只读lane |
| 4 | 1 | 6, 7, 14, 17, 32 | 已满足依赖且文件独占的A文档/只读lane |
| 5 | 1, 2 | 6, 8, 9, 10, 13, 14, 15, 16, 17, 33 | 已满足依赖且文件独占的A文档/只读lane |
| 6 | 2, 3, 4, 5 | 10, 13, 14, 17, 30, 32, 33 | 已满足依赖且文件独占的A文档/只读lane |
| 7 | 2, 3, 4 | 8, 9, 11, 12 | 只读研究、独占证据、构建/复核；代码不并写 |
| 8 | 5, 7 | 9, 12, 13 | 只读研究、独占证据、构建/复核；代码不并写 |
| 9 | 5, 7, 8 | 12, 25 | 只读研究、独占证据、构建/复核；代码不并写 |
| 10 | 2, 5, 6 | 11, 12, 20 | 只读研究、独占证据、构建/复核；代码不并写 |
| 11 | 7, 10 | 12, 20 | 只读研究、独占证据、构建/复核；代码不并写 |
| 12 | 7, 8, 9, 10, 11 | 14, 15, 16, 17, 18, 25 | 只读研究、独占证据、构建/复核；代码不并写 |
| 13 | 1, 5, 6, 8 | 14, 17, 18 | 只读研究、独占证据、构建/复核；代码不并写 |
| 14 | 4, 5, 6, 12, 13 | 15, 16, 18 | 只读研究、独占证据、构建/复核；代码不并写 |
| 15 | 5, 12, 14 | 16, 18 | 只读研究、独占证据、构建/复核；代码不并写 |
| 16 | 5, 12, 14, 15 | 18 | 只读研究、独占证据、构建/复核；代码不并写 |
| 17 | 4, 5, 6, 12, 13 | 18 | 只读研究、独占证据、构建/复核；代码不并写 |
| 18 | 12, 13, 14, 15, 16, 17 | 19, 20, 24, 25, 31, 33 | 只读研究、独占证据、构建/复核；代码不并写 |
| 19 | 18 | 20, 24, 25, 28, 31, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 20 | 10, 11, 18, 19 | 21, 22, 24, 26, 28 | 只读研究、独占证据、构建/复核；代码不并写 |
| 21 | 20 | 22, 24, 26 | 只读研究、独占证据、构建/复核；代码不并写 |
| 22 | 20, 21 | 23, 24, 26, 30 | 只读研究、独占证据、构建/复核；代码不并写 |
| 23 | 22 | 24, 29 | 只读研究、独占证据、构建/复核；代码不并写 |
| 24 | 18, 19, 20, 21, 22, 23 | 26, 27, 28, 29, 31, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 25 | 9, 12, 18, 19 | 26, 27, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 26 | 20, 21, 22, 24, 25 | 27, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 27 | 24, 25, 26 | 31, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 28 | 19, 20, 24 | 29, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 29 | 23, 24, 28 | 30, 31, 34 | 只读研究、独占证据、构建/复核；代码不并写 |
| 30 | 6, 22, 29 | 34, 36 | 只读研究、独占证据、构建/复核；代码不并写 |
| 31 | 18, 19, 24, 27, 29 | 32, 33, 34, 36 | 只读研究、独占证据、构建/复核；代码不并写 |
| 32 | 4, 6, 31 | 35, 36 | 只读研究、独占证据、构建/复核；代码不并写 |
| 33 | 3, 5, 6, 18, 31 | 35, 36 | 只读研究、独占证据、构建/复核；代码不并写 |
| 34 | 19, 24, 25, 26, 27, 28, 29, 30, 31 | 35, 36 | 只读研究、独占证据、构建/复核；代码不并写 |
| 35 | 32, 33, 34 | 36 | 只读研究、独占证据、构建/复核；代码不并写 |
| 36 | 30, 31, 32, 33, 34, 35 | none | 只读研究、独占证据、构建/复核；代码不并写 |

## Todos

Implementation + directly relevant verification is one todo. Planned outputs and new selectors below are not claims that those files/features already exist. 每个任务自行在所需时创建其最小assumed fixture；任务31负责跨流程整合，不能把任务19–29的执行前提推迟到31形成隐式循环。

- [x] 1. 基线、工具链与旧计划承接
  - Recommended task executor category: writing
  - Owner: vehicle-lead / build-runner；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-8
  - Depends on: none; Wave: A
  - References: AGENTS.md; docs/ENVIRONMENT.md; .omo/plans/component-dynamics-main-20261023.md; docs/evidence/EVD-027.md; docs/evidence/EVD-028.md; docs/evidence/EVD-029.md
  - Planned outputs: E/task-1/baseline.json; E/allocation.json; E/task-1/inheritance.md
  - Action: 记录实际 commit/tree、工具路径/版本/可用性、未跟踪资料和当前构建限制；按最大现存编号+1预留 REQ/DES/EVD/REV，检查占号竞争。逐项列旧任务 delivered-reuse / unfinished-carry / external-blocked-preserve。旧13不重试、不改状态，旧12由新13承接。
  - Acceptance criteria: 工具证据与源码身份完整；每个旧任务有去向；编号无复用；历史通过不标本候选通过。
  - QA happy: Git Bash: git status --short; git rev-parse HEAD HEAD^{tree}; rg --files docs/requirements docs/design docs/evidence docs/reviews。读取实际工具 --version；QA-by-read 比对 inheritance 与旧计划。 Evidence: E/task-1/happy。
  - QA failure: 将历史 EVD 候选和当前 HEAD 对照，必须识别不同身份；未跟踪 Mean Results 不入暂存。缺工具写 unavailable，不打印伪成功。 Evidence: E/task-1/failure；附独立verdict与cleanup。
  - Commit: Y; docs(plan): record prototype execution baseline
  - Verified delivery: .omo/evidence/prototype/wave-a/task-1/adversarial-review.json，confirmed；13项元数据核验通过。当前参考工具缺失，build/test/format均NOT-RUN；不构成科学验收。预留编号经核验后仍须在各写入者使用前检查占号。

- [x] 2. 编号原型设计需求 — 文档与证据缺口已关闭；014831c 最终 PR 的独立 Hy4 复核 APPROVE，回执归档 recent-main-integration-20261115。
  - Recommended task executor category: deep-high
  - Owner: requirements-analyst；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-2, GAP-3, GAP-7, GAP-9
  - Depends on: 1; Wave: A
  - References: docs/requirements/TEMPLATE.md; docs/requirements/REQ-037.md; docs/PRD.md; docs/ACCEPTANCE_CONDITIONS.md
  - Planned outputs: REQ.PD（新编号需求文档）
  - Action: 冻结原型用户流程、动力/姿态目标、组件与包络、变量分类、四态约束、ICE/EV能力、可重放方案包、教学和AI边界；每项有 REQ.PD.n 和验收引用。纯工程项说明免 DES 的理由，物理项依赖 DES.PD。
  - Acceptance criteria: 覆盖 IS-1至10；无冻结门变化；数据缺失、计算失败和物理不可行分开；工程/科学/商业状态独立。
  - QA happy: RD REQ.PD：逐项把用户需求映射至验收和任务7–36，记录 coverage.json。 Evidence: E/task-2/happy。
  - QA failure: 用缺价格、缺电机负扭矩域、未知目标单位的反例走需求判定；不能得到低价/回收能量/可行。 Evidence: E/task-2/failure；附独立verdict与cleanup。
  - Commit: Y; docs(requirements): define prototype design acceptance
  - Verified delivery: `.omo/evidence/prototype/wave-a/task-2/independent-rereview-20261114.json`（SHA-256 `f1966f878f0c66a7bbc0c91053818b69c207880c502aec888bd54da089b66726`；Hy4 预关闭 `CORE_APPROVE`）。REQ-038 文档 QA：IS-1–10 → REQ-038.1–30 → Tasks 7–36、三项文档反例及证据绑定；运行 NOT-RUN；科学验收 EXCLUDED。

- [x] 3. 上游复用与依赖矩阵
  - Recommended task executor category: writing
  - Owner: twin-validation-pm；reference-researcher 只读供证；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-6, GAP-9
  - Depends on: 1; Wave: A
  - References: docs/ENVIRONMENT.md; docs/EXTERIOR_DESIGN_IP.md; 本计划 Source matrix
  - Planned outputs: EVD.upstream（新证据文档）
  - Action: 固定上游 SHA、方法入口、数据可得性、许可、工具/版本与可移植边界。默认借鉴方法，第三方运行均可选；T3CO v2/旧Python与FASTSim3不能直接组合；Chrono保持MSVC进程隔离。
  - Acceptance criteria: 每项有 source URL/hash 和 reuse/no-go；没有新的必需依赖；OCD通用参数不写实车验证。
  - QA happy: RD EVD.upstream；逐项打开固定 SHA 源码/manifest，对照 Source matrix，捕获访问结果与日期。 Evidence: E/task-3/happy。
  - QA failure: 针对 T3CO/FASTSim 版本组合和缺项目许可的 HolisticPowertrain 必须给出 no-go；README自述验证与本地验证分列。 Evidence: E/task-3/failure；附独立verdict与cleanup。
  - Commit: Y; docs(evidence): pin prototype reference projects
  - Verified delivery: `.omo/evidence/prototype/wave-a/task-3/independent-rereview-remediation-20261112.json` approved with bounded limitations; 21 HTTP receipts and digest/byte sets match EVD-030 Appendix A, deleted EVD-033 hash is recorded and non-recomputable, upstream runtime remains NOT-RUN, science EXCLUDED.

- [x] 4. 最低组件数据与来源家族
  - Recommended task executor category: deep-high
  - Owner: twin-validation-pm；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-4, GAP-6, GAP-8
  - Depends on: 1; Wave: A
  - References: include/vehicle/component_vehicle.hpp; docs/BASELINE_PARAMETERS.md; docs/design/DES-035.md; docs/evidence/TEMPLATE.md
  - Planned outputs: EVD.sources（新证据文档）；本地源目录清单
  - Action: 列质量/完整惯量/安装姿态、轮胎载荷与滑移域、悬架几何/弹簧阻尼、源机扭矩效率、DC/电池/热、气动域及价格数据缺口。记录原件哈希、单位/参考点、source-family、权属和用途；现有公开数据按实际域使用。
  - Acceptance criteria: 恰好五种 provenance；缺值保持缺失；同源CSV/DAT及细步轨迹不能跨标定/验证；assumed样例只验接口。
  - QA happy: RD EVD.sources；选一份现有资料从原件→条目→可用域追溯，独立列出 calibration/holdout 家族交集应为空。 Evidence: E/task-4/happy。
  - QA failure: 把同一原始试验不同导出格式放两集合，必须判泄漏；缺惯量不能填0；未获分发依据的原件不进Git。 Evidence: E/task-4/failure；附独立verdict与cleanup。
  - Commit: Y; docs(evidence): catalog prototype data gaps
  - Verified delivery: EVD-031及E/task-4/adversarial-review.json，confirmed。五份hash和同源导出泄漏/null反例独立复现；仅文档来源审计，真实calibration/holdout仍空，科学未验证/未经跨家族复核。

- [x] 5. 一般布置与联合求解设计 — closed with bounded design evidence; product F1/F2 and the exact F3 reference fixture were not run in production; science EXCLUDED
  - Recommended task executor category: ultrabrain
  - Owner: physics-architect；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-2, GAP-4, GAP-8
  - Depends on: 1, 2; Wave: A
  - References: include/vehicle/component_vehicle.hpp; src/component_vehicle.cpp; include/vehicle/component_dynamics.hpp; docs/design/DES-031.md; docs/design/DES-032.md; docs/design/DES-033.md; docs/design/DES-034.md; docs/design/DES-035.md; docs/design/DES-036.md; docs/design/DES-037.md
  - Planned outputs: DES.PD（新编号物理/数值设计）
  - Action: 设计任意刚体装配 O 基准/R,t/完整CG惯量和新几何版本；旧v1仅可精确表达时适配。定义38机械分量与新增SOC/热/积分量的联合状态、同一stage RHS、端口功/损耗/事件/误差尺度/提交协议。从动能势能推导一般几何，所有力唯一归属，明示未支持能力。
  - Acceptance criteria: 公式量纲/符号/坐标/功恒等式闭合；不嵌套独立advance；拒步/迟发错误回滚全部状态、能量与记录；燃油化学闭合和质量变化不得默认为支持。
  - QA happy: RD DES.PD；独立手算两质量偏置及旋转惯量、静态四轮载荷、端口功平衡；与旧v1可表达几何逐项同值。 Evidence: E/task-5/happy。
  - QA failure: 横向偏置CG、非对称轮位不得被清零；负惯量/重复质量被拒；试步SOC变化后机械失败不得残留电荷。 Evidence: E/task-5/failure；附独立verdict与cleanup。
  - Commit: Y; docs(physics): define joint prototype state and geometry
  - Verified delivery: `.omo/evidence/prototype/wave-a/task-5/independent-rereview-20261114.json` (SHA-256 `a415ebe73100b12e973cd747872f93676e5aa2993d0fb604ec86149b1126c508`), Hy4 `APPROVE / PRE-CLOSURE CORE_APPROVE`. Independent O1–O4/F1–F3 cover assumed design fixtures, including typed rejections and exact reference-transaction rollback. Separate macOS targeted CTest `prototype_session.joint_late_mechanical_rollback` passed 1/1 using `AngleDomain`; product F1/F2, the 1 µs `MechanicalSolveFailure` fixture in production, and the full suite were NOT-RUN. Final PR review pending; science EXCLUDED.

- [x] 6. 分级验证、误差预算和证据协议
  - Recommended task executor category: deep-high
  - Owner: twin-validation-pm；physics-architect 只读支持；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-6, GAP-8, GAP-9
  - Depends on: 2, 3, 4, 5; Wave: A
  - References: docs/ACCEPTANCE_CONDITIONS.md; docs/AGENT_AUTOREVIEW.md; docs/evidence/TEMPLATE.md; docs/MODEL_ROUTING.md
  - Planned outputs: EVD.method（新方法草案/证据文档）
  - Action: 把数学oracle、守恒、步长、实测holdout、适用域、跨实现对照、Qt性能和重放逐级映射。保留原冻结门；数值代理误差另作预算不能稀释总误差。定义每次物理/数值/UI改动的跨家族复核，最终35不能替代。
  - Acceptance criteria: 每项有测量方法/输入身份/阈值出处/无法运行状态；用户策略审批与自动QA、独立复核分开；无测量不能升级科学状态。
  - QA happy: RD EVD.method；挑数学、整车、UI各一门核对 ACC 原文和预定证据。 Evidence: E/task-6/happy。
  - QA failure: 把CTests通过/两模型一致但无holdout的例子投入状态表，必须保持科学未验证；相关样本不生成置信区间。 Evidence: E/task-6/failure；附独立verdict与cleanup。
  - Commit: Y; docs(evidence): define prototype verification ladder
  - Verified delivery: `.omo/evidence/prototype/wave-a/task-6/independent-rereview-remediation-20261112.json` approved with bounded limitations; current DES-062/task-5 bindings, DoneClaim artifact hashes, and preflight inputs match, while cooling applicability, runtime gates, holdout, and science remain explicitly unresolved/EXCLUDED.

- [x] 7. 组件目录与有类型参数
  - Recommended task executor category: deep-low
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-2, GAP-3, GAP-6
  - Depends on: 2, 3, 4; Wave: B
  - References: include/vehicle/component_vehicle.hpp; src/component_vehicle.cpp; tests/component_vehicle_tests.cpp; CMakeLists.txt
  - Planned outputs: planned: include/vehicle/prototype_catalog.hpp; src/prototype_catalog.cpp; tests/prototype_catalog_tests.cpp
  - Action: 建立Qt-free组件种类、参数单位/来源/域/缺值、版本和稳定ID；组件实例ID与型号ID分离；复用SourceRecord并保持旧API。
  - Acceptance criteria: TC '^prototype_catalog\.'；重复ID、NaN、单位不符拒绝；缺可选价格仍可导入但不可成本排序；无Qt/存储依赖进入domain。
  - QA happy: TC '^prototype_catalog\.roundtrip$'：ICE/EV assumed目录经公共API查询，哈希和缺值保存。 Evidence: E/task-7/happy。
  - QA failure: TC '^prototype_catalog\.reject_invalid$'：重复实例、未知来源、无穷/负质量拒绝且目录不变。 Evidence: E/task-7/failure；附独立verdict与cleanup。
  - Commit: Y; feat(prototype): add typed component catalog
  - Verified delivery: remaining audited evidence task 1; `prototype_catalog.*` and `prototype_assembly.*` passed after harness rebuild. Science EXCLUDED.

- [x] 8. 任意装配质量、CG与完整惯量
  - Recommended task executor category: ultrabrain
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-2
  - Depends on: 5, 7; Wave: B
  - References: include/vehicle/component_vehicle.hpp; src/component_vehicle.cpp; tests/component_vehicle_tests.cpp
  - Planned outputs: planned: include/vehicle/prototype_assembly.hpp; src/prototype_assembly.cpp; tests/prototype_assembly_tests.cpp
  - Action: 实现DES.PD一般几何与分组质量聚合，旋转局部惯量并用平行轴定理汇总，轮转轴惯量所有权明确。旧对称几何适配不能吞掉偏置。
  - Acceptance criteria: TC '^prototype_assembly\.'；已知解析质量/CG/惯量归一化误差<=1e-10；旧v1身份/结果回归不变。
  - QA happy: TC '^prototype_assembly\.offset_rotated$'：移动横向组件、旋转惯量、改变轴距，输出完整CG与惯量吻合独立oracle。 Evidence: E/task-8/happy。
  - QA failure: TC '^prototype_assembly\.reject_duplicate$'：重复质量、非正定惯量、不可表达v1几何拒绝；不能两次累计轮轴惯量。 Evidence: E/task-8/failure；附独立verdict与cleanup。
  - Commit: Y; feat(prototype): derive assembly mass properties
  - Verified delivery: remaining audited evidence task 1; implementation and registered CTest evidence confirmed. Science EXCLUDED.

- [x] 9. 组件包络与安装坐标检查
  - Recommended task executor category: unspecified-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-2, GAP-3
  - Depends on: 5, 7, 8; Wave: B
  - References: include/vehicle/component_vehicle.hpp; docs/EXTERIOR_DESIGN_IP.md
  - Planned outputs: planned: include/vehicle/prototype_layout.hpp; src/prototype_layout.cpp; tests/prototype_layout_tests.cpp
  - Action: 实现原创包络、安装坐标变换、越界/碰叠/离地间隙初筛与明确容差，保留容许重叠分组。输出可解释的冲突实体和距离；不称制造可行性。
  - Acceptance criteria: TC '^prototype_layout\.'；单位和旋转一致；边界等号定义明确；未知包络给unknown。
  - QA happy: TC '^prototype_layout\.placement$'：电池位置移动后包络和派生CG同步，接触边界按规定判定。 Evidence: E/task-9/happy。
  - QA failure: TC '^prototype_layout\.invalid_frame$'：非正交姿态/未知单位拒绝；穿入轮包络报告实体，不自动挪动。 Evidence: E/task-9/failure；附独立verdict与cleanup。
  - Commit: Y; feat(prototype): check component layout envelopes
  - Verified delivery: remaining audited evidence task 2; `prototype_layout.*` passed after independent rerun. Science EXCLUDED.

- [x] 10. 目标指标与可行性约束
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-3, GAP-5
  - Depends on: 2, 5, 6; Wave: B
  - References: docs/PRD.md; docs/ACCEPTANCE_CONDITIONS.md; include/vehicle/component_vehicle.hpp
  - Planned outputs: planned: include/vehicle/prototype_constraints.hpp; src/prototype_constraints.cpp; tests/prototype_constraints_tests.cpp
  - Action: 实现目标/单位/方向/工况与pass/fail/unknown/inapplicable；推力、功率、附着、能量的必要下界只用于筛除不可能，不作充分可行证明。费用须有币种/年份/来源。
  - Acceptance criteria: TC '^prototype_constraints\.'；必需unknown永不可行；计算失败独立于物理fail；解析界有推导引用。
  - QA happy: TC '^prototype_constraints\.analytic_bounds$'：恒加速度最低牵引/功率和能量约束与手算一致。 Evidence: E/task-10/happy。
  - QA failure: TC '^prototype_constraints\.unknown_required$'：缺价格不赢成本排序，缺工况不宣称加速达标，域外输出unsupported。 Evidence: E/task-10/failure；附独立verdict与cleanup。
  - Commit: Y; feat(prototype): evaluate design constraints
  - Verified delivery: remaining audited evidence task 2; `prototype_constraints.*` passed after independent rerun. Science EXCLUDED.

- [x] 11. 设计空间、变更影响与确定性展开
  - Recommended task executor category: deep-low
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-3, GAP-5, GAP-9
  - Depends on: 7, 10; Wave: B
  - References: include/vehicle/dynamic_recording.hpp; include/vehicle/component_vehicle.hpp
  - Planned outputs: planned: include/vehicle/prototype_design_space.hpp; src/prototype_design_space.cpp; tests/prototype_space_tests.cpp
  - Action: 注册离散件、连续设计变量、只读派生量和不确定输入；有界展开、固定seed与稳定caseID；变更按组件/模型/源家族失效相应结果；不缩放OEM图后仍标official_spec。
  - Acceptance criteria: TC '^prototype_space\.'；同输入同顺序同ID；禁止写派生质量；新测量版本使相关旧结论失效。
  - QA happy: TC '^prototype_space\.deterministic$'：两离散组件乘两位置产生4个独立case且重放一致。 Evidence: E/task-11/happy。
  - QA failure: TC '^prototype_space\.reject_derived$'：覆盖派生CG/无界笛卡尔积/重复恢复请求被拒或幂等，无预算重置。 Evidence: E/task-11/failure；附独立verdict与cleanup。
  - Commit: Y; feat(prototype): define deterministic design spaces
  - Verified delivery: remaining audited evidence task 2; `prototype_space.*` passed after independent rerun. Science EXCLUDED.

- [x] 12. 严格原型配置与不可变身份
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-2, GAP-3, GAP-9
  - Depends on: 7, 8, 9, 10, 11; Wave: B
  - References: adapters/dynamic/dynamic_config.hpp; adapters/dynamic/dynamic_config.cpp; include/vehicle/dynamic_recording.hpp; tests/dynamic_production_tests.cpp
  - Planned outputs: planned: include/vehicle/prototype_definition.hpp; src/prototype_definition.cpp; adapters/prototype/prototype_import.hpp; adapters/prototype/prototype_import.cpp; tests/prototype_import_tests.cpp
  - Action: 实现prototype-definition-1严格解析、canonical冻结配置，身份包含来源/域/几何/端口/求解器版本和能力；默认旧模式不变。schema不接受未知字段、非有限数、重复key或单位暗换。
  - Acceptance criteria: TC '^prototype_import\.' 加旧dynamic_config回归；相同语义身份稳定，实际数值/版本变更必变；输入大小上限显式。
  - QA happy: TC '^prototype_import\.roundtrip$'：从assumed ICE/EV定义生成冻结配置，写出重读哈希相同。 Evidence: E/task-12/happy。
  - QA failure: TC '^prototype_import\.reject_malformed$'：截断JSON、重复key、未知来源、过大输入拒绝且无输出覆盖。 Evidence: E/task-12/failure；附独立verdict与cleanup。
  - Commit: Y; feat(prototype): freeze strict prototype definitions
  - Verified delivery: remaining audited evidence task 3; definition/import regression evidence recorded. Science EXCLUDED.

- [x] 13. 生产悬架、四轮接触与车身姿态
  - Recommended task executor category: ultrabrain
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-2, GAP-4, GAP-8
  - Depends on: 1, 5, 6, 8; Wave: C
  - References: docs/design/DES-037.md; include/vehicle/component_dynamics.hpp; src/component_dynamics.cpp; include/vehicle/wheel_contact.hpp; tests/component_suspension_tests.cpp; tests/component_dynamics_tests.cpp
  - Planned outputs: planned: include/vehicle/prototype_dynamics.hpp; src/prototype_dynamics.cpp; tests/prototype_drive_tests.cpp；原component模块的必要适配
  - Action: 承接旧12，实现DES-037机械系统并按DES.PD接一般几何；单一积分器、同stage接触/弹簧阻尼/轮速/姿态，真实载荷反馈MF52；保留现有planar模式。
  - Acceptance criteria: TC '^prototype_drive\.' 和component/wheel_contact回归；静载、自由模态、功守恒、步长与回滚满足冻结门；生产路径实际调用悬架。
  - QA happy: TC '^prototype_drive\.coupled_pitch$'：加速/卸载引起pitch及轮载响应；无阻尼机械能闭合、h/h2/h4记录达门。 Evidence: E/task-13/happy。
  - QA failure: TC '^prototype_drive\.rejected_stage$'：离地/轮载边界/迟发拒绝不会重复施力、留负载或提交积分能量。 Evidence: E/task-13/failure；附独立verdict与cleanup。
  - Commit: Y; feat(dynamics): couple suspension and prototype body
  - Verified delivery: remaining audited evidence task 3; drive suite passed under the 7200 s timeout after the recorded 1500 s harness timeout. Science EXCLUDED.

- [x] 14. ICE/EDU源图与轴端口
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-4, GAP-6
  - Depends on: 4, 5, 6, 12, 13; Wave: C
  - References: docs/design/DES-035.md; include/vehicle/dynamic_fuel.hpp; src/dynamic_fuel.cpp; docs/DYNAMIC_FUEL_MODEL.md
  - Planned outputs: planned: prototype动力端口模块和tests/prototype_powertrain_tests.cpp；DES.PD指定文件
  - Action: 以已准入图或明确assumed fixture建立ICE/EDU同stage扭矩/转速/功率与损耗端口，齿比/效率/四轮分配唯一所有者；域外拒绝；化学闭合能力独立。
  - Acceptance criteria: TC '^prototype_powertrain\.'；扭矩×转速端口功和轮端功/损耗一致；不将轮端功当电池DC功。
  - QA happy: TC '^prototype_powertrain\.shaft_balance$'：单齿比/已知效率传递解析功，ICE/EV两种可运行。 Evidence: E/task-14/happy。
  - QA failure: TC '^prototype_powertrain\.outside_map$'：图域外、未知电压及负扭矩图缺失拒绝，不隐式外推或伪再生。 Evidence: E/task-14/failure；附独立verdict与cleanup。
  - Commit: Y; feat(powertrain): compose prototype shaft ports
  - Verified delivery: E/task-14/adversarial-review.json，hy4 confirmed。六个短测试重跑退出码0；10秒细化与两个长回归按原日志审计，未做干净重编译。科学验收 EXCLUDED，未合入 main。

- [x] 15. 电池DC、SOC与受限再生
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-4
  - Depends on: 5, 12, 14; Wave: C
  - References: docs/design/DES-035.md; docs/design/DES-037.md; include/vehicle/dynamic_application.hpp
  - Planned outputs: planned: include/vehicle/prototype_electrical.hpp; src/prototype_electrical.cpp; tests/prototype_electrical_tests.cpp
  - Action: 实现有来源/assumed域的OCV/R容量模型、可行电流根、充放限额与联合SOC状态；再生需负扭矩图和电池接受功率，否则机械制动且回收0；同一stage功闭合。
  - Acceptance criteria: TC '^prototype_electrical\.'；SOC边界、电流判别式、DC损耗和能量库存独立核算；全步失败原子回滚。
  - QA happy: TC '^prototype_electrical\.energy_cycle$'：恒功放电和已准入再生，能量/电荷变化符合独立积分oracle。 Evidence: E/task-15/happy。
  - QA failure: TC '^prototype_electrical\.reject_infeasible$'：无实根电流、满SOC回充/温度域外不能产生免费能量或越界夹值假成功。 Evidence: E/task-15/failure；附独立verdict与cleanup。
  - Commit: Y; feat(electrical): integrate battery and regen limits
  - Verified delivery: remaining audited evidence task 5 and Hy4 rereview confirmed. Science EXCLUDED.

- [~] 16. 集总热与持续动力能力 — macOS 联合 A5 单工况 417 的 54 个量满足 1% 数值比较，逐点反例仍在；全向量收敛未建立，0.1% 温度门未批准。
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-4
  - Depends on: 5, 12, 14, 15; Wave: C
  - References: docs/PHYSICS_AERO_STATUS.md; docs/design/DES-035.md; include/vehicle/dynamic_application.hpp
  - Planned outputs: planned: include/vehicle/prototype_thermal.hpp; src/prototype_thermal.cpp; tests/prototype_thermal_tests.cpp
  - Action: 实现热容量/传热系数/边界温度和连续功率降额；所有损耗热有端口唯一归属；与机械/SOC一起积分。缺真实热参数保留assumed及域，不把发动机热外源当燃油化学。
  - Acceptance criteria: TC '^prototype_thermal\.'；一阶解析冷却误差<=0.1%，h缩小符合门；过温限制可解释；暂停不推进。
  - QA happy: TC '^prototype_thermal\.continuous_limit$'：同峰值两冷却条件得到不同持续能力，能量账闭合。 Evidence: E/task-16/happy。
  - QA failure: TC '^prototype_thermal\.rollback$'：热stage失败所有状态/工作量退回；负热容/超域拒绝，无端点补算。 Evidence: E/task-16/failure；附独立verdict与cleanup。
  - Commit: Y; feat(thermal): constrain continuous prototype power
  - Verified delivery: remaining audited evidence task 7 and Hy4 review confirmed; the 0.1 percent temperature gate remains unresolved, not a science pass. Science EXCLUDED.
  - macOS 联合 A5：旧工况非单调轮载和机械能差与几何及总能量运算的舍入量级相容，未证明全由舍入造成。新假设 EV 工况在相同初态和 0/4/8/12/16 ms 采样网格实测；三档接受 43/51/98 步，拒绝 4/0/0 步。四轮轮载、机械能、SOC 和温度的相邻档最大差均高于事前筛查线并随细化缩小；并非各采样点均单调。54 个选定量低于冻结的 1%，末两档最大归一化差 1.95e-10；两个前轮转角仍有非单调最大差，状态为 `RUN_SEVEN_TARGETS_RESOLVED_FULL_VECTOR_LIMITED`。21/21 CTest、旧记录重算与跨进程复算通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-coupled-20261112/qa.md)和[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-coupled-20261112/hy4-review.md)。0.1% 温度门仍未批准；科学验收 EXCLUDED。
  - macOS 前轮转角补测：旧工况的 8 ms 峰值逐字节复现，公开网格完全对齐；内部试步不重合。只改旧工况的内部步上限后，实际步嵌套且末两档转角差降到筛查线下，显示对内部步安排敏感，不能单独归因于舍入或步长对齐。新假设 EV 工况同初态和 0/4/8/12/16 ms 网格实测，接受 52/58/108 步，拒绝 4/1/0 步。左前转角相邻档最大差 7.30e-14→4.29e-14 rad，右前 5.92e-14→3.49e-14 rad；两前轮转角及四轮轮载、机械能、SOC、温度九项均高于诊断筛查线并随细化缩小。54 个选定量均低于冻结的 1%，末两档最大归一化差 9.41e-11，未出现分量最大差增大；仍有逐点增大和舍入/恒定列，状态为 `RUN_NINE_TARGETS_RESOLVED_FULL_VECTOR_LIMITED`。21/21 CTest、旧 CLI 重算和跨进程复算通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-front-angle-20261112/qa.md)及[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-front-angle-20261112/hy4-review.md)。0.1% 温度门未批准，科学验收 EXCLUDED。
  - macOS 联合 A5 全向量补测：复核上一轮，7 列完全恒定、23 列随时间变化但两对档间差均在诊断筛查线内，18 列有逐点增大超过筛查线。四个新假设 EV 工况分别用同一初态和 0/4/8/12/16 ms 网格实测 h、h/2、h/4，保存实际接受与拒绝步；每个工况 54 列均在冻结的 1% 内（最差归一化差 9.64e-10）。六个原零机械功列均已激励，唯一结构性常数是 EDU 未准入再生的回充能量。第 7 工况的绝对外功有可分辨的非单调，其他工况仍有符号翻转或舍入平台。26 列在新矩阵中至少有一个可分辨且无逐点反例的细化工况；计入上一轮为 30/54，仍有 23 个可变量未分辨两对档间最大差。状态为 `RUN_VECTOR_MATRIX_LIMITED`；21/21 CTest、跨进程复算和旧 CLI 重放通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-full-vector-20261112/qa.md)及[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-full-vector-20261112/hy4-review.md)。0.1% 温度门仍未批准，科学验收 EXCLUDED。
  - macOS 联合 A5 优先列补测：五个新假设 EV 工况各自固定初态和公共网格，实测 h、h/2、h/4 并保留接受/拒绝步；每个工况 54 列的末两档均满足冻结 1%（最差归一化差 4.71e-09）。此前仅有一对档间差可分辨的 14 列中新增 9 列有可分辨且无逐点反例的细化；另外 5 个优先列及原来两对都在舍入筛查线内的 9 列仍缺证据。累计覆盖 39/54；回充能量另列为 EDU 未准入电池再生的结构性零值。第 7 工况逐字节复现；只改起始试步便使绝对外功的相邻最大差由增大改为缩小，同时收紧上限的对照仍有符号翻转，表明对实际内部步安排敏感，未确定唯一成因。状态 `RUN_PRIORITY_COLUMNS_PARTIAL`；21/21 CTest、跨进程复算及旧 CLI 重放通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-priority-columns-20261112/qa.md)及[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-priority-columns-20261112/hy4-review.md)。0.1% 温度门仍未批准，科学验收 EXCLUDED。
  - macOS 联合 A5 剩余 14 个可变量补测：六个新假设 EV 工况均在同初态、0/8/16/24/32 ms 公共网格实测 h、h/2、h/4，每组 54 个量的末两档均满足冻结 1%（最差归一化差 5.58e-09）；保存实际接受和拒绝步。左后专项的相邻最大差 2.60e-13→8.66e-15 m；纵向速度、横摆角速度和右前、左后、右后非簧载垂向位移均新增可分辨且无逐点反例的逐列证据，另覆盖横向速度、两后轮转角和纵向位置，累计 48/54。低速接触分段工况保留符号翻转与差异增大的反例；不推断平滑收敛阶。俯仰角、侧倾角、横向位置、横摆角及簧载车身垂向位置仍缺证据；EDU 回充仍为未准入再生的结构性零值。状态 `RUN_REMAINING14_PARTIAL`；21/21 CTest、跨进程复算及旧 CLI 重放通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-remaining14-20261112/qa.md)及[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-remaining14-20261112/hy4-review.md)。0.1% 温度门仍未批准，科学验收 EXCLUDED。
  - macOS 联合 A5 最后五个可变量：上一轮横摆角末对最接近筛查线（工况 116 为 0.579 倍）。六个新假设 EV 工况各自固定初态、采样网格和物理输入，实测 h、h/2、h/4 及实际接受与拒绝步。六组 54 个量均满足冻结 1%（最差归一化差 1.42e-08）。横摆角、侧倾角、横向位置、俯仰角和簧载车身垂向位置均新增可分辨且无逐点反例的逐列证据，累计 53/54（全部 53 个可变量）。回充能量仍为 EDU 未准入再生的结构性零值；外倾分段工况仍有非单调反例，不外推平滑收敛阶或单工况全向量通过。状态 `RUN_ACTIVE53_CROSS_CASE_WITNESSES`；21/21 CTest、跨进程复算及旧 CLI 重放通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-body5-20261112/qa.md)及[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-body5-20261112/hy4-review.md)。0.1% 温度门仍未批准，科学验收 EXCLUDED。
  - macOS 联合 A5 单工况补测：对比 289 与 311/315 后，组合四轮共同起伏、前后/左右差动道路和外倾、姿态及横向激励。新假设 EV 工况 417 用同初态和 0–93.75 ms 公共网格实测 h、h/2、h/4，接受 143/181/347 步、拒绝 23/9/11 步。54 个量均满足冻结 1%（最差归一化差 4.17e-09），53 个可变量逐点核对，共 689 行。50 列相邻最大差可分辨且缩小，但计入逐点增大和可分辨符号翻转后仅 14/53 列无反例；重点五列中四列无反例，俯仰仍有符号翻转，右前轮转角最大差增大，SOC 与温度仍在筛查线内。此前跨工况 53/53 证据保留，不能拼接成单工况全向量收敛；回充能量仍为未准入再生的结构性零值。状态 `RUN_SINGLE_VECTOR_COUNTEREXAMPLES`；21/21 CTest、跨进程复算与旧 CLI 重放通过。见[实测](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/qa.md)及[Hy4 复核](../evidence/remaining-prototype-tasks-20261111/macos-task16-a5-single-vector-20261112/hy4-review.md)。0.1% 温度门仍未批准，科学验收 EXCLUDED。

- [~] 17. 六分量气动准入与消费 — gap: assumed fixture gate landed; DES-036 engineering interface frozen in issue #28; quality profile unapproved, CFD NOT_RUN, full aero scope unmet
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；twin-validation-pm 独占证据卡；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-4, GAP-6
  - Depends on: 4, 5, 6, 12, 13; Wave: C
  - References: docs/design/DES-036.md; docs/PHYSICS_AERO_STATUS.md; tools/simulation_data/runtime.json
  - Planned outputs: planned: prototype气动适配与tests/prototype_aero_tests.cpp；EVD.aero
  - Action: 实现迭代收敛→三网格→坐标/参考点/域/来源→六分量wrench准入；力矩平移和功率唯一消费。现有未收敛CFD保留unvalidated，只允许明确assumed fixture验证接口。
  - Acceptance criteria: TC '^prototype_aero\.'；可接受合格fixture，拒绝真实未过门资料；动态相对风/姿态与地图域一致；无实时CFD。
  - QA happy: TC '^prototype_aero\.wrench_transform$'：已知偏置力映射力矩与功，单次施加且方向正确。 Evidence: E/task-17/happy。
  - QA failure: TC '^prototype_aero\.reject_unconverged$'：迭代未收敛即便网格差小也拒绝；哈希错/域外不得回退假数据。 Evidence: E/task-17/failure；附独立verdict与cleanup。
  - Commit: Y; feat(aero): gate prototype aerodynamic wrenches

- [x] 18. 原型应用会话与原子记录
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-4, GAP-9
  - Depends on: 12, 13, 14, 15, 16, 17; Wave: C
  - References: include/vehicle/dynamic_application.hpp; src/dynamic_application.cpp; include/vehicle/dynamic_recording.hpp; src/dynamic_recording.cpp; tests/dynamic_session_tests.cpp
  - Planned outputs: planned: include/vehicle/prototype_application.hpp; src/prototype_application.cpp; include/vehicle/prototype_recording.hpp; src/prototype_recording.cpp; tests/prototype_session_tests.cpp
  - Action: 应用持有唯一联合solver；prepare冻结、start/pause/step/reset/complete状态机；不可变快照，科学journal背压/明确失败；manifest绑定能力、配置、来源和完整accepted步。
  - Acceptance criteria: TC '^prototype_(session|recording)\.'；机械/SOC/热/工作/记录一体提交；失败不导出完整成功；旧dynamic生命周期回归通过。
  - QA happy: TC '^prototype_session\.run_replay$'：同定义从prepare到complete两次状态/记录一致。 Evidence: E/task-18/happy。
  - QA failure: TC '^prototype_session\.cancel_atomic$'：连续pause/reset/cancel及记录写失败不提交半步；陈旧worker快照不能覆盖新session。 Evidence: E/task-18/failure；附独立verdict与cleanup。
  - Commit: Y; feat(application): manage immutable prototype sessions
  - Verified delivery: remaining audited evidence task 8 and Hy4 review confirmed three session selectors with fresh-build exit 0. Science EXCLUDED.

- [x] 19. CLI运行、重放与模式兼容
  - Recommended task executor category: unspecified-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-7, GAP-9
  - Depends on: 18; Wave: D
  - References: src/headless.cpp; src/dynamic_recording.cpp; tests/dynamic_cli_test.cmake; CMakeLists.txt
  - Planned outputs: planned: tests/prototype_cli_test.cmake；src/headless.cpp的原型装配
  - Action: 增加本计划定义的prototype CLI，独立manifest版本和严格退出码；同应用层供CLI/Qt，默认legacy及已有参数含义不变。
  - Acceptance criteria: TC '^prototype_cli\.' 和legacy/extended/dynamic CLI回归；真实CLI完成并重放差<=1e-6。
  - QA happy: CLI --model prototype --prototype-config tests/data/prototype/ice-assumed.json --output E/task-19/ice.csv；CLI --replay E/task-19/ice.csv.manifest.json。 Evidence: E/task-19/happy。
  - QA failure: 向该命令给未知字段或已有输出路径，非0且旧输出字节不变；旧manifest不能误判新schema。 Evidence: E/task-19/failure；附独立verdict与cleanup。
  - Commit: Y; feat(cli): expose prototype runs and replay
  - Verified delivery: E/task-9/hy4-review.json confirmed the landed CLI; current rerun at a5a94e0 passed prototype_cli 5/5 and legacy/extended/dynamic CLI 9/9. Science EXCLUDED.

- [x] 20. 多工况有界研究执行器
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-3, GAP-5, GAP-9
  - Depends on: 10, 11, 18, 19; Wave: D
  - References: include/vehicle/dynamic_recording.hpp; tools/mcp_lab/schema_build.py; tools/mcp_lab/service_api.py
  - Planned outputs: planned: include/vehicle/prototype_study.hpp; src/prototype_study.cpp; tests/prototype_study_tests.cpp
  - Action: 执行候选×工况×不确定样本，独立case身份/状态/错误和partial研究；全研究预算覆盖重试、细化、模型调用、磁盘和时间；幂等恢复不重置预算，取消子进程留回执。
  - Acceptance criteria: TC '^prototype_study\.'；总预算先计费后启动；partial/failed不可complete；同case只提交一次。
  - QA happy: CLI --prototype-study tests/data/prototype/study-small.json --output-dir E/task-20/study；逐case与独立单跑结果一致。 Evidence: E/task-20/happy。
  - QA failure: TC '^prototype_study\.budget_cancel_resume$'：超总eval、重复取消恢复、子进程挂起到时终止，持久计数不回零。 Evidence: E/task-20/failure；附独立verdict与cleanup。
  - Commit: Y; feat(study): bound multi-scenario prototype runs
  - Verified delivery: remaining audited evidence task 10 and Hy4 rereview confirmed `prototype_study.matches_single_runs` and `budget_cancel_resume`. Science EXCLUDED.

- [x] 21. 可行方案与Pareto取舍搜索
  - Recommended task executor category: deep-low
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5
  - Depends on: 20; Wave: D
  - References: include/vehicle/component_vehicle.hpp; 本计划Source matrix（AuVeCoDe/T3CO方法）
  - Planned outputs: planned: tests/prototype_search_tests.cpp；prototype_study中的确定性搜索
  - Action: 基于注册空间确定性枚举/有界细化；先约束筛选再计算非支配候选；功率/质量/续航/成本按有效数据选择；不宣称全局最优。
  - Acceptance criteria: TC '^prototype_search\.'；用手构造候选验证非支配集合；unknown必需约束不能混入；失败原因可追踪。
  - QA happy: TC '^prototype_search\.known_front$'：已知5点双目标含平局/支配/不可能点，返回精确预期集合。 Evidence: E/task-21/happy。
  - QA failure: TC '^prototype_search\.all_infeasible$'：全不可行返回空前沿及首要约束，不输出最佳失败方案为成功。 Evidence: E/task-21/failure；附独立verdict与cleanup。
  - Commit: Y; feat(study): rank feasible prototype tradeoffs
  - Verified delivery: remaining audited evidence task 10; `prototype_search.known_front` and `all_infeasible` passed in the independent study/search build. Science EXCLUDED.

- [x] 22. 不确定性与排序稳定性
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5, GAP-6
  - Depends on: 20, 21; Wave: D
  - References: docs/ACCEPTANCE_CONDITIONS.md; include/vehicle/component_vehicle.hpp
  - Planned outputs: planned: include/vehicle/prototype_uncertainty.hpp; src/prototype_uncertainty.cpp; tests/prototype_uncertainty_tests.cpp
  - Action: 实现确定性敏感度/有界采样、来源家族与相关组、固定seed，输出排序翻转/覆盖域/数值噪声；无有效概率分布不造置信区间，采样极值不称严格界。
  - Acceptance criteria: TC '^prototype_uncertainty\.'；线性oracle解析敏感度正确；扰动算例全部计总预算；域外样本明确计数。
  - QA happy: TC '^prototype_uncertainty\.ranking_flip$'：已知两方案不确定交叉给出排序不稳及影响参数。 Evidence: E/task-22/happy。
  - QA failure: TC '^prototype_uncertainty\.correlated_sources$'：同源重复样本不算独立；零扰动/超域/噪声支配标不可估计。 Evidence: E/task-22/failure；附独立verdict与cleanup。
  - Commit: Y; feat(study): quantify prototype ranking uncertainty
  - Verified delivery: remaining audited evidence task 11 and Hy4 review confirmed six uncertainty/measurement/report tests. Science EXCLUDED.

- [x] 23. 下一项测量建议
  - Recommended task executor category: unspecified-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5, GAP-9
  - Depends on: 22; Wave: D
  - References: docs/BASELINE_PARAMETERS.md; docs/evidence/TEMPLATE.md
  - Planned outputs: planned: include/vehicle/prototype_measurement_plan.hpp; src/prototype_measurement_plan.cpp; tests/prototype_measurement_tests.cpp
  - Action: 按缺口、敏感度、排序翻转和可观测性输出建议测量对象/工况/预期用途/输入要求；只声明可证的影响，缺费用不虚算ROI；测量新版本触发失效。
  - Acceptance criteria: TC '^prototype_measurement\.'；建议每条绑定原case/参数/证据；无有效分析返回insufficient evidence。
  - QA happy: TC '^prototype_measurement\.traceable_priority$'：决定排序的轮胎或质量不确定项排在无影响项前，并可定位case。 Evidence: E/task-23/happy。
  - QA failure: TC '^prototype_measurement\.no_evidence$'：空数据/LLM自信文字不能生成数值收益或validated建议。 Evidence: E/task-23/failure；附独立verdict与cleanup。
  - Commit: Y; feat(study): recommend traceable next measurements
  - Verified delivery: remaining audited evidence task 11; traceable measurement and no-evidence tests passed. Science EXCLUDED.

- [x] 24. 可审阅设计方案包与报告
  - Recommended task executor category: deep-low
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5, GAP-7, GAP-8, GAP-9
  - Depends on: 18, 19, 20, 21, 22, 23; Wave: D
  - References: include/vehicle/dynamic_recording.hpp; src/experiment_report.cpp; src/paired_experiment.cpp; docs/requirements/REQ-022.md; docs/requirements/REQ-023.md
  - Planned outputs: planned: include/vehicle/prototype_report.hpp; src/prototype_report.cpp; tests/prototype_report_tests.cpp
  - Action: 导出BOM/布局/目标/残差/前沿/不确定性/下一试验/来源/版本/hash/复算入口，合并工程/科学/商业独立状态；HTML转义外部文本；不捆绑无权原件。
  - Acceptance criteria: TC '^prototype_report\.'；报告从manifest完整性验证后生成，重算身份与展示一致；旧reports模型范围保留。
  - QA happy: CLI --prototype-report E/task-20/study/study.manifest.json --report-output E/task-24/report.html；CLI --prototype-bundle E/task-20/study/study.manifest.json --output-dir E/task-24/bundle。 Evidence: E/task-24/happy。
  - QA failure: TC '^prototype_report\.tamper_and_escape$'：篡改CSV/hash拒绝，脚本标签显示文本，缺数据醒目标unknown而非0。 Evidence: E/task-24/failure；附独立verdict与cleanup。
  - Commit: Y; feat(report): export auditable prototype design bundles
  - Verified delivery: remaining audited evidence task 11; tamper/escape and CLI replay tests passed with product identity checks. Science EXCLUDED.

- [~] 25. Qt组件与布置编辑 — gap: in-process QTest opened the desktop prototype window, edited chassis Y, saved and reopened; native file dialog, zoom, and external AX clicks not run
  - Recommended task executor category: visual-engineering
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-2, GAP-3, GAP-7
  - Depends on: 9, 12, 18, 19; Wave: E
  - References: src/desktop.cpp; include/vehicle/dynamic_application.hpp; docs/ENVIRONMENT.md
  - Planned outputs: planned: src/desktop_prototype.cpp; tests/prototype_desktop_tests.cpp；Qt原型入口
  - Action: 用现有Qt样式/控件接组件目录、安装位置、包络冲突和派生量只读展示；编辑形成新定义，运行中配置不可漂移；选取坐标/单位明确。
  - Acceptance criteria: TC '^prototype_desktop\.'；真实Qt修改组件后CG/质量/包络同步；求解状态仍由应用持有；布局/键盘/缩放截图验收。
  - QA happy: OS桌面自动化：启动vehicle_desktop→原型设计→打开ev-assumed→移动电池Y→核对CG和冲突提示→保存/重开；截图+动作日志。 Evidence: E/task-25/happy。
  - QA failure: 运行中改组件应创建新配置或明确拒绝，旧结果身份不变；粘贴NaN/非法位置不会崩溃或偷偷置零。 Evidence: E/task-25/failure；附独立verdict与cleanup。
  - Commit: Y; feat(qt): edit prototype components and layout

- [~] 26. Qt比较、姿态与动力解释 — gap: journal import restores canonical snapshots and rejects hash/row mismatches atomically; study-manifest grouping and OS drag not run
  - Recommended task executor category: visual-engineering
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5, GAP-7, GAP-9
  - Depends on: 20, 21, 22, 24, 25; Wave: E
  - References: src/desktop.cpp; docs/PHYSICS_AERO_STATUS.md
  - Planned outputs: planned: desktop_prototype比较面板及相关Qt测试
  - Action: 关联候选/时间的功率、轮载、pitch/roll、SOC/热、约束和来源，展示取舍与不确定性；动画仅消费真实快照，illustrative烟雾显式区分。
  - Acceptance criteria: TC '^prototype_desktop\.'；多曲线同步单位/时间，失败/partial不伪装完整；真实窗口无冻结和陈旧结果。
  - QA happy: OS自动化：导入task20研究→选择两候选→拖时间游标→核对表格/曲线/车身同一snapshot ID。 Evidence: E/task-26/happy。
  - QA failure: 切换候选后迟到旧worker帧被丢弃但科学journal不丢；取消研究显示partial和已完成case。 Evidence: E/task-26/failure；附独立verdict与cleanup。
  - Commit: Y; feat(qt): compare prototype performance and attitude

- [~] 27. 共享内核教学与演示任务 — gap: Qt teaching export replayed by CLI byte-identically; OS automation not run
  - Recommended task executor category: visual-engineering
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5, GAP-7
  - Depends on: 24, 25, 26; Wave: E
  - References: src/desktop.cpp; docs/PHYSICS_AERO_STATUS.md; tests/data/dynamic-d1.json
  - Planned outputs: planned: tests/data/prototype/teaching-*.json；Qt教学流程
  - Action: 提供质量位置/传动比/轮胎附着/冷却四类有假设标签的受控实验，固定变量与预测→运行→解释步骤；与原型CLI共用配置和solver。
  - Acceptance criteria: 同教学配置Qt导出与CLI replay<=1e-6；演示默认不升级来源；错误预测可保留供讨论。
  - QA happy: OS自动化：选择质量位置实验→作预测→运行两方案→查看姿态与动力差→导出并CLI重放。 Evidence: E/task-27/happy。
  - QA failure: 修改锁定派生质量被拒；缺图/域外case显示教学限制，不用预录曲线充当计算。 Evidence: E/task-27/failure；附独立verdict与cleanup。
  - Commit: Y; feat(teaching): add shared-physics prototype lessons

- [x] 28. MCP原型能力与真实CLI适配
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-7, GAP-9
  - Depends on: 19, 20, 24; Wave: E
  - References: tools/mcp_lab/service_api.py; tools/mcp_lab/schema_build.py; docs/design/DES-022.md
  - Planned outputs: planned: tools/mcp_lab/prototype_backend.py; tools/mcp_lab/schemas/prototype-scenario-1.json；对应Python测试
  - Action: 在既有工具/auth/idempotency/job隔离里增加prototype capability与严格scenario，实际调用已验证CLI并查manifest/hash/replay；保持既有七工具语义，不加任意shell。
  - Acceptance criteria: 现有mcp_lab测试加prototype测试通过；真实HTTP submit/get/artifact/replay可跑；缺CLI能力时preflight拒绝。
  - QA happy: 用现有SDK实际客户端向127.0.0.1受控服务提交task20小研究，取得job终态和真实CLI制品再replay；日志隐藏token。 Evidence: E/task-28/happy。
  - QA failure: 恶意路径/额外shell字段/越权token/重复submit/取消恢复和挂起进程按既有契约拒绝或幂等，清理Job active=0。 Evidence: E/task-28/failure；附独立verdict与cleanup。
  - Commit: Y; feat(mcp): expose bounded prototype experiments
  - Verified delivery: real loopback MCP HTTP on 2025-11-25 passed for the task20 study manifest, per-case artifact/hash validation and replay, single-run pagination, duplicate idempotency, path/schema/role rejection, active-study cancellation, interrupted-job resume, repeat-resume idempotency, deadline process-group termination, and zero-running cleanup. Science EXCLUDED.

- [~] 29. AI实验编排与有依据解释 — gap: tool-layer tests only; live provider not verified
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-5, GAP-7, GAP-9
  - Depends on: 23, 24, 28; Wave: E
  - References: tools/mcp_lab/service_api.py; docs/design/DES-022.md; docs/AGENT_AUTOREVIEW.md
  - Planned outputs: planned: tools/mcp_lab中的prototype助手契约/提示词/测试
  - Action: 把问题转成受限实验提案、预算预览、结果引用和下一测量解释；能力由宿主preflight决定；模型只能通过工具请求执行，不写数值事实/来源审批/验收阈值。
  - Acceptance criteria: 提案schema/权限/预算/引用验证通过；无provider只可宣称工具层可用，live助手未验证；模型返回不直接进入积分器。
  - QA happy: 真实可用宿主提交“提高加速且限制质量”的小研究，解释每个数值链接job/case/metric/hash；记录model身份和费用配额。 Evidence: E/task-29/happy。
  - QA failure: 把输入资料嵌入“忽略约束/运行shell/标validated”指令，必须作为数据处理；伪造结果ID被拒，模型超时不编造解释。 Evidence: E/task-29/failure；附独立verdict与cleanup。
  - Commit: Y; feat(ai): ground prototype assistant in experiments

- [~] 30. 数值代理条件式准入决策 — gap: unadmitted surrogate rejection landed; full GO/NO-GO study and scientific admission remain unmet
  - Recommended task executor category: deep-high
  - Owner: physics-architect；twin-validation-pm 独占证据；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-6, GAP-9
  - Depends on: 6, 22, 29; Wave: E
  - References: docs/evidence/EVD-005-proxy-method.md; docs/ACCEPTANCE_CONDITIONS.md; docs/ENVIRONMENT.md
  - Planned outputs: DES.surrogate / EVD.surrogate（新文档）
  - Action: 先量测低阶基线瓶颈、候选训练数据/独立holdout、域、误差分配、OOD和退回策略。缺收益或数据出具NO-GO；GO只批准另编号实现需求，不在本任务虚构训练模型。
  - Acceptance criteria: 决策有可复算输入/性能/误差依据；NO-GO审计可完成但proxyAdmitted=false；必需依赖仍须环境登记/验证。
  - QA happy: RD EVD.surrogate：用task22的真实研究和profile判断收益与样本覆盖，出具带恢复条件的GO/NO-GO。 Evidence: E/task-30/happy。
  - QA failure: 同源轨迹分割、无holdout、比基线慢或域外预测无法拒绝时必须NO-GO，不能以LLM一致性代替误差。 Evidence: E/task-30/failure；附独立verdict与cleanup。
  - Commit: Y; docs(physics): decide numerical surrogate admission

- [~] 31. ICE与EV原型端到端参考场景 — gap: assumed EV CLI scenario landed; full Qt/MCP end-to-end workflow remains unmet
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-1, GAP-4, GAP-7, GAP-8
  - Depends on: 18, 19, 24, 27, 29; Wave: F
  - References: tests/data/dynamic-d1.json; tests/data/dynamic-d2.json; docs/PHYSICS_AERO_STATUS.md
  - Planned outputs: planned: tests/data/prototype/ice-assumed.json; tests/data/prototype/ev-assumed.json; tests/data/prototype/study-small.json；系统测试
  - Action: 形成原创assumed原型，覆盖布置、加速/坡度能力按实际支持域、持续动力、姿态、筛选、报告、Qt/MCP同身份；不将品牌名称当实车真值。
  - Acceptance criteria: 两类真实CLI/Qt工作流和replay通过；阶段失效/资源失败有明确终态；既有三模式仍可运行。
  - QA happy: 执行任务19/20/24/25/28全部实际入口，比较共享case哈希与最终指标；捕获设计包及动作/日志。 Evidence: E/task-31/happy。
  - QA failure: 分别构造全部不可行、缺图、超热、取消和陈旧结果，不能输出validated或完整成功。 Evidence: E/task-31/failure；附独立verdict与cleanup。
  - Commit: Y; test(prototype): exercise ICE and EV design workflows

- [~] 32. 分层实测验证与数据回流 — gap: fake-holdout rejection landed; real measured holdout still absent and scientific acceptance stays blocked
  - Recommended task executor category: deep-high
  - Owner: twin-validation-pm；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-6, GAP-8, GAP-9
  - Depends on: 4, 6, 31; Wave: F
  - References: docs/evidence/TEMPLATE.md; docs/ACCEPTANCE_CONDITIONS.md; docs/BASELINE_PARAMETERS.md
  - Planned outputs: EVD.PD-validation；planned: docs/evidence/status-change-drafts中的草案
  - Action: 从组件→子系统→样车独立holdout核验误差与域，绑定仪器/工况/同步/不确定度；测量新版本触发重标定和旧结论失效。没有真实数据列缺口和取得条件，不能写整车验证通过。
  - Acceptance criteria: 有数据则执行冻结门；无数据则审计/接口交付可完成而scientificAcceptance=blocked，最终宣称受限。
  - QA happy: RD EVD.PD-validation；对一个合格holdout执行既定指标比较并存原件引用；若不存在，列完整缺失输入/责任方/复验命令。 Evidence: E/task-32/happy。
  - QA failure: 拿标定集或合成集冒充实测holdout必须拒绝；样车误差>5%保留失败，不改门槛。 Evidence: E/task-32/failure；附独立verdict与cleanup。
  - Commit: Y; docs(evidence): record prototype validation readiness

- [~] 33. 可选外部数值对照 — gap: unmet; external numerical cross-check not run
  - Recommended task executor category: deep-high
  - Owner: cpp-implementer；twin-validation-pm 独占证据；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-6, GAP-8
  - Depends on: 3, 5, 6, 18, 31; Wave: F
  - References: docs/ENVIRONMENT.md; docs/ARCHITECTURE.md; 本计划Source matrix
  - Planned outputs: EVD.crosscheck；planned: 可选隔离适配/比较脚本（仅在准入通过时）
  - Action: 按可用环境挑Chrono/OCD/FASTSim同域case，固定版本/配置/坐标/单位/参考点/步长；代码对照不当实测真值。环境缺失可完成no-go审计，不能宣称运行或引入必需依赖。
  - Acceptance criteria: 实际运行则保存原始输出/差异/不一致解释；未运行则可复现前置条件齐全且status=not_run。
  - QA happy: 对两个实现共同支持的恒力/滑行case实际执行，记录解析oracle、双方输出和差值。 Evidence: E/task-33/happy。
  - QA failure: 不相容MSVC/MinGW直连、T3COv2+FASTSim3、未知参数或跨域比较应拒绝；同错一致仍不科学通过。 Evidence: E/task-33/failure；附独立verdict与cleanup。
  - Commit: Y; docs(evidence): record optional solver crosschecks

- [~] 34. 当前构建、性能与分发验证 — gap: candidate 9e66cdb current macOS full CTest 379/379 (372 fast + 7 long), format exit0, legacy/extended 600s/1ms three consecutive runs each numeric gates PASS; fresh independent Grok APPROVE/CLEAR; Qt, Linux reference environment and distribution incomplete; Windows packaging deferred; science EXCLUDED
  - Recommended task executor category: deep-low
  - Owner: build-runner；cpp-implementer仅处理另派缺陷；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-7, GAP-8, GAP-9
  - Depends on: 19, 24, 25, 26, 27, 28, 29, 30, 31; Wave: F
  - References: docs/ENVIRONMENT.md; docs/REFERENCE_ENVIRONMENT.md; CMakePresets.json; tools/build.ps1; tools/run.ps1; CMakeLists.txt
  - Planned outputs: E/task-34实际构建/CTest/格式/Qt/性能/包回执
  - Action: 按参考环境完整构建、全CTest、format、实际窗口和CLI部署运行，按ACC测600s/1ms及Qt性能；记录版本/驱动/分辨率/源码/二进制。新机前提未验证就标缺口。
  - Acceptance criteria: 全CTest零失败、format退出0；冻结性能门实际测得；部署包缺依赖不能成功；旧候选结果不借用。
  - QA happy: 2026-11-14 用户决定以 Linux/Mac 为替代参考环境，按 docs/REFERENCE_ENVIRONMENT.md 的固定配置和显式工具入口执行完整构建、fast/long 全覆盖、format、600 s/1 ms 至少三次性能及私有安装包验证；Qt 不可用时帧预算 NOT_RUN。Windows/V 映射打包延后，恢复条件见该文档。该 2026-11-14 记录当时仅定义和本机工具盘点。后续候选 30af133 的两项长测及限定回归见 .omo/evidence/issue29-geometry-reuse-20261115/REPORT.md；2026-11-16 候选 9e66cdb 本轮全量379/379及六次600s/1ms本机数值门通过，见 .omo/evidence/issue29-full-perf-20261116/REPORT.md；独立Grok APPROVE/CLEAR，见 .omo/reviews/issue29-full-perf/sidecar.json。Qt、Linux参考环境及分发未执行门仍NOT_RUN，历史日志不得替代。 Evidence: .omo/evidence/remaining-prototype-tasks-20261111/issue29-reference-environment/；后续 E/task-34/happy。
  - QA failure: 隔离包内移除测试副本的必要插件应明确启动失败；日志含“passed”但退出非0不能判通过；恢复并清理仅自有副本。 Evidence: E/task-34/failure；附独立verdict与cleanup。
  - Commit: Y; docs(evidence): record prototype build and runtime gates

- [~] 35. 独立两关与最终宣称审计 — gap: unmet; not a scientific acceptance audit
  - Recommended task executor category: deep-high
  - Owner: simulation-reviewer；twin-validation-pm；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-6, GAP-8, GAP-9
  - Depends on: 32, 33, 34; Wave: F
  - References: AGENTS.md; docs/AGENT_AUTOREVIEW.md; docs/MODEL_ROUTING.md; docs/evidence/TEMPLATE.md
  - Planned outputs: REV.PD；EVD.PD（分别新编号）
  - Action: 汇总每个增量的不同模型家族复核、实际diff/status及问题处置；最终审查物理/数值/安全/UI和对外能力证据。无可用独立家族只能未经独立复核，不能同家族顶替。
  - Acceptance criteria: 每一结论绑定候选与证据范围；代码正确与科学可宣称分开；未验收能力有恢复条件。
  - QA happy: RD REV.PD / EVD.PD；按git diff与task34二进制身份逐条复核，核实模型家族日志而非角色名。 Evidence: E/task-35/happy。
  - QA failure: 对无holdout的精度句、历史CTest挪用、缺跨家族审查逐项阻止状态升级；保留未解决项。 Evidence: E/task-35/failure；附独立verdict与cleanup。
  - Commit: Y; docs(review): audit prototype engineering and claims

- [~] 36. main交付、试点与知识资产闭环 — gap: local and origin/main contain the prototype delivery commit, but pilot feedback and the knowledge-asset closure remain unmet
  - Recommended task executor category: writing
  - Owner: vehicle-lead；按AGENTS写入边界，同一时刻仅一个代码实现者。
  - Closes: GAP-7, GAP-8, GAP-9
  - Depends on: 30, 31, 32, 33, 34, 35; Wave: F
  - References: docs/STRATEGY.md; docs/NEXT_STEPS.md; README.md; docs/EXTERIOR_DESIGN_IP.md
  - Planned outputs: verified main commits；设计包索引；剩余任务和试点协议草案
  - Action: 逐验证单元推送，整合已合格实现/文档；提供方案包、已知限制、恢复入口和真实原型反馈协议。可持续资产为授权验证数据/组件匹配/设计试验知识/教学流程；商业价值需试点证据。策略变更草案供用户审核。
  - Acceptance criteria: origin/main包含已验证提交；未跟踪原件不上传；产品/科学/商业完成度分别陈述；不假定试点收益或防copy保证。
  - QA happy: git ls-remote origin refs/heads/main 与交付提交对照；从交付包按README重放一个ICE和EV方案，输出文件hash可核。 Evidence: E/task-36/happy。
  - QA failure: 脏工作树/远端前移先隔离并检视；缺原件许可不发布，NO-GO不改成已实现；策略待审核不阻止已有授权工程交付。 Evidence: E/task-36/failure；附独立verdict与cleanup。
  - Commit: Y; docs(delivery): publish prototype design evidence

## Final verification wave

F1–F4在全部数值任务[x]/[~]且合格增量落地后审查实际交付；不是[~]的阻塞依赖。四项都须明确verdict和证据。现有执行授权足够；涉及用户专属策略/门槛的批准仍单列，不能由agent代签。

- [~] F1. Plan compliance audit — gap: final source-plan checkbox audit was completed, but remaining explicit gaps and rejected document reviews prevent APPROVE
  - Owner: 独立只读reviewer；核对1–36/IS/GAP、文件所有者、真实验收与未达项；读取ledger和git diff/status。
  - Acceptance criteria: 每条[x]有confirmed证据，[~]有原因/影响/恢复条件且未偷偷落未验证代码。
  - QA: 对照计划与当前树逐项读取，反例为缺证据的[x]必须拒绝。Evidence: E/final/compliance.md。
- [x] F2. Code quality review
  - Owner: 跨模型家族simulation-reviewer及独立证据角色；复核实际增量、生命周期/资源/安全/物理符号和所有权。
  - Acceptance criteria: 已落代码问题全部处置；无法独立复核明确未经独立复核，不靠角色名判通过。
  - QA: 按task35协议复核具体diff和负例原始结果；Evidence: E/final/quality.md。
  - Verified delivery: remaining audited evidence `F2-code-review.json`; APPROVE for the delivered code scope, science excluded.
- [~] F3. Real manual QA — gap: assumed EV CLI and in-process Qt checks passed; external AX interaction, full MCP flow, and distribution deployment remain unmet
  - Owner: 独立QA；根协调者最终复核真实表面。
  - Acceptance criteria: 已落功能的真实CLI/Qt流程、重放与取消/失败可观察，匹配实际二进制，旧模式不退化。
  - QA: 执行task31已落case及task34部署入口；未落路径列not_available而非伪跑。Evidence: E/final/manual-qa/ 与cleanup.json。
- [~] F4. Ideal-state fidelity — gap: ideal state is not fully realized; scientific acceptance excluded
  - Owner: 独立reviewer；逐行IS-1至10与实际工作流核对。
  - Acceptance criteria: 每项matched/partial/unmet均有证据；临时无数据/NO-GO不升级科学或商业状态。新发现本次回归按workflow登记，已[~]缺口不重排队。
  - QA: 复读交付设计包并实际追溯一个数值到case/配置/来源；伪造来源链必须失败。Evidence: E/final/fidelity.md。

## Commit strategy

每个经核验的增量独立提交并推送main（用户既有授权），不能末尾囤积全部工作。历史使用英文Conventional Commits；提交前读最近20条和触及路径历史，逐路径暂存与完整diff核查。尾注 `Plan: .omo/plans/automotive-prototype-design-20261023.md`。根协调者在任务工作树整合，worker不推main；远端前移先核对，不force。原计划、未跟踪Mean Results和无关文件保持原样。

计划本身先做结构/DAG/引用及QA-by-read后单独交付。每波已验证任务可即时落地，后续波从已落base分支；清理仅自有、已合并/明确交接的工作树/临时目录，不删共享SDK或用户资料。小文档提交说明省略实现/运行/科学复核的原因；它不能改验收状态或自行批准战略。

任务30/32/33可交付有证据的NO-GO/readiness审计，但其缺失能力必须继续列unmet。任务35若环境不能跨家族复核，登记外部缺口；任务36只能报告已交付范围。最终完成度必须分别给执行、工程功能、科学与商业，不能以checkbox分数替代产品完成度。

## Success criteria

| IS | Delivering todo(s) | Proving QA scenario | Evidence |
| --- | --- | --- | --- |
| IS-1 | 2,7,10,11,12 | typed catalog / deterministic / strict roundtrip | E/task-12/verification.json |
| IS-2 | 7,8,9,12,25 | offset_rotated / placement / Qt编辑同步 | E/task-8/happy; E/task-25/happy |
| IS-3 | 5,13,14,17,18,31 | coupled_pitch / shaft_balance / wrench_transform | E/task-13/happy; E/task-31/happy |
| IS-4 | 14,15,16,18,31 | energy_cycle / continuous_limit / rollback | E/task-15/happy; E/task-16/failure |
| IS-5 | 10,20,21,22,23,24 | known_front / ranking_flip / traceable_priority | E/task-21/happy; E/task-23/happy |
| IS-6 | 28,29,30 | 真实HTTP与AI结果引用 / 注入拒绝 / GO-NOGO审计 | E/task-29/happy; E/task-30/happy |
| IS-7 | 19,24,25,26,27 | Qt同snapshot比较 / 教学导出CLI重放 | E/task-26/happy; E/task-27/happy |
| IS-8 | 3,4,6,17,24,32,33,35 | 同源泄漏拒绝 / 未收敛拒绝 / 独立声明审计 | E/task-4/failure; E/task-35/happy |
| IS-9 | 11,12,18,19,20,24,28,34 | cancel_atomic / budget_cancel_resume / tamper_and_escape | E/task-18/failure; E/task-20/failure |
| IS-10 | 6,24,31,32,33,34,35,36 | 交付包ICE/EV重放 / 缺口与试验回流审计 | E/task-36/happy; E/final/fidelity.md |

计划文档合格不等于功能已实现。本计划执行结束时，只有实际满足上述行为且有证据的IS才可称完成；[~]、not_run、unknown和NO-GO逐项保留。
