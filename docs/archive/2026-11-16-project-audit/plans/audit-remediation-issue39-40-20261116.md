# audit-remediation-issue39-40-20261116 - Work Plan

> 会话职责已按用户最新指令固定：**当前会话是总设计师，只负责进度追踪、文档对齐、证据核对、依赖和任务详情；所有实施、测试、修复、工作树操作及合并由其他执行会话承担。** 下文的执行者、审查者和集成者均为其他会话。当前会话不会因后续收到“推进”或状态回复而自动接手实施。任务交接见[交接包](audit-remediation-issue39-40-20261116-handoff.md)，动态记录见[进度台账](../drafts/audit-remediation-issue39-40-20261116-tracker.md)。

> 2026-11-17 07:12 UTC 进展：H02 的最终候选 Mac 39/39 证据已核对，PR49 仍 Draft、未合入。用户已将 Windows 验证延期至其 Windows 机器，不再安排 CI 原因排查；Hy4 原 REJECT 保留待新范围补充。D1/D2 与固定温度身份 finding 处置仍待闭合，#40 不释放。详见[回执核对](../drafts/issue39-receipt-check-20261116.md)及[后续交接](issue39-h03-and-issue40-handoff-20261116.md)。下文审计起点保留为历史基线，当前状态以台账为准。

## TL;DR (For humans)
<!-- Fill this LAST, after the detailed plan below is written, so it summarizes the REAL plan. -->
<!-- Plain English for a non-engineer: NO file paths, NO todo numbers, NO wave/agent/tool names. -->

**Who this is for and what changes for them:** 项目所有者能够按同一版本的证据作出合入和投入决定；使用者获得能运行、批量比较、重放并正确拒绝失败的联合仿真入口。

**What you'll get:** 第一优先结果是联合命令行入口完成审查与合入，再由不同执行者证明运行、批量实验、重放和失败原子性。与此同时，数据和能量审查形成明确结论，首交付说明收敛对象、平台和科学声明范围。

**Why this approach:** 先复用现有交付并完成一条产品链，再增加气动和再生能力；审查绑定具体候选，失败返回明确责任者，避免重复研究和不同版本成果混算。

**What it will NOT do:** 本轮仅制定计划。后续仍保留现有科学门槛、历史原件和参考实现；新增计算、对外承诺及具体合并按各自决定处理。

**Effort:** XL
<!-- Effort is exactly ONE band, never hours/days. Quick = single edit, minutes of agent work; Short = one focused change, a few files; Medium = multi-file feature in one session; Large = several waves, one long session; XL = multi-session or architectural work. A written duration is rewritten to a band. -->
**Risk:** High - 实现与默认复核同家族、数值反例和数据身份问题仍可能阻断后继结果；计划不承诺科学问题一定通过。
**Decisions to sanity-check:** 最先确认独立把关安排；随后按具体候选批准合入。首交付对象、数据字段口径、计算预算和气动/再生顺序分别在相应工作启动前决定。

Your next move: 将交接包中的任务说明交给对应执行会话；总设计师根据回执核对证据、维护依赖和文档。最先处理独立审查安排，其余待决项按各自期限处理；未回答事项保持待决。Full execution detail follows below.

---

> TL;DR (machine): effort=XL; risk=High; waves=6; todos=12; final_verifiers=4; critical_path=1→2→3→4→5; first_milestone=M40_VERIFIED; H02_mac_evidence_verified; H03_pending; H04_not_released.

## Scope
### Affected user and ideal state
<!-- From the draft ledger: who this touches and how they use the result, then one IS row per property with its reason, then one GAP row per difference with its reason. Every todo below closes a GAP row; ## Success criteria proves every IS row. -->
**Affected user:** 项目所有者、CLI使用者、实现者和独立验证者；从分散回执转为有明确版本与边界的产品链证据。

| Row | Statement | Reason |
| --- | --- | --- |
| IS-1 | 所有者能把版本、产物、输入、测试与审查对应起来 | 避免旧版本全绿被转授新候选 |
| GAP-1 | 本地、线上主线和Draft PR各有版本；工具链回执也不同 | 任务1、2、3、5、12收口 |
| IS-2 | CLI使用者能运行四种机械/电/热组合，旧机械记录保持原身份 | 入口能力必须能实际使用 |
| GAP-2 | PR49尚为Draft，作者自测尚未形成合规合入证据 | 任务2、3收口 |
| IS-3 | 独立执行者证明run/study/replay、拒绝步和晚发失败原子性 | 防止自测、共享算法或只看退出码掩盖错误 |
| GAP-3 | 联合study和CLI晚发失败专属夹具缺失 | 任务4、5收口 |
| IS-4 | 作者、QA、两道把关与所有者批准各有明确身份 | 另开会话不等于跨家族独立 |
| GAP-4 | PR49作者记录为Grok，默认把关1也是Grok | 决策D1及任务3、5收口 |
| IS-5 | 数据、能量研究每次都产生可裁决的新证据或明确阻塞 | 减少重复盘点，维护科学边界 |
| GAP-5 | EVD-014未继承、来源枚举不一致、能量所有权待决 | 任务6、7、8、9、10收口；真实验收仍需实际数据 |
| IS-6 | 首个交付对象、可用范围、平台与后继投入有明确取舍 | 避免并行扩展淹没关键闭环 |
| GAP-6 | 首交付细节、部分实验投入及恢复条件待决定 | 任务11、12及D3–D6收口 |

**Affected user的具体范围：** 项目所有者、CLI使用者、实现者及独立验证者。本轮直接产物是整改计划；后续首个工程里程碑是#39→#40闭环。外部客户或教学对象由D3确认，不能将内部工程验证当作外部实车能力交付。

**计划状态：** 已成稿，待按决策表启动相应工作；本轮没有执行任务、修改产品或合并PR。依据2026-11-16审计快照，不声称重新刷新了线上状态。任务1必须先核对执行时的真实状态。

**版本基线：** 审计主线`4665a319b7f1d568a4cd339297456aab1428f29f`；本地checkout `1cc5f424c83f3482f4f49930e4e960621ab37845`，存在既有dirty文件；PR49 head `a9fee066b64118934bfd9abca0d6e6047cba0401`，原base `c192e6ec07e956f601236f6691958c90b2a3360a`。这些都是历史身份，执行时重新固定。

**证据入口：** 以下路径以项目根为基准。审计简称A=`docs/archive/2026-11-16-project-audit/`；报告[A/REPORT.md](../REPORT.md)、[issue台账](../ISSUE_REGISTER.md)、[冲突台账](../CONFLICT_REGISTER.md)。A中的文件只读，后续不回写历史快照。

### Must have
- 本计划12项任务，每项规定责任、依赖、文件边界、成功与失败证据；#39→#40为任务1→2→3→4→5关键链。
- 区分三个结果：`M39_MERGED`（入口合入）、`M40_VERIFIED`（独立产品链验证并按流程集成）、`PLAN_COMPLETE`（全部获准整改任务及最终核查完成）。前两个不等待所有后继科学任务；未决后继项保持DEFERRED/BLOCKED，不能勾成完成。
- 交付状态始终分为实现、执行、独立复核、科学验收、用户交付。科学状态保持原EXCLUDED/blocked；原1%细化门、2%CFD门、1e-6重放门不变，0.1%温度门未批准。
- 沿用已有Linux/Mac替代参考环境决定，Windows打包继续延后；不重新要求所有者批准这一既有决定。
### Must NOT have (guardrails, anti-slop, scope boundaries)
- 不重做PR49已有实现；先复核现有候选，有明确缺陷才限定修补。#39不顺手改联合求解器。
- 不以同家族换会话、换effort、局部重写或重新署名消除作者家族；不把Grok QA升级Astra当独立把关。
- 不降低验收门、不删除失败测试、不把CTest数量/issue关闭比例当项目完成百分比、不把fixture当实车。
- 不覆盖dirty工作树，不修改他人运行中的配置，不取消仍在运行的agent或用户Linux计算，不自动装新依赖或使用付费算力。
- 不删除Qt/C++参考、不扩展此轮UI/代理搜索/真实CFD地图，不改GitHub Actions。未来新增代码仍需编号需求和授权范围。
- 本计划不授予PR合并或对外发布权限；具体合并继续执行issue原有的逐次用户批准要求。

## Verification strategy
> Zero human intervention - all verification is agent-executed.
- Test decision: **tests-after**用于既有PR复核；确认缺陷时先保留失败复现再修补；#40新增测试必须由独立期望驱动，并证明至少一个断言能抓住真实错误。文档项不虚造产品测试。
- Evidence：每次尝试建立`.omo/evidence/audit-remediation-20261116/task-N/attempt-K/`，下文简称E_N。新attempt不覆盖旧失败。小型摘要入库，完整CSV、manifest、trial trace和日志留任务专属原始目录，在摘要里记录路径及哈希。
- 每份回执必须包括：完整source/base/head SHA、dirty状态、二进制SHA256、fixture/schema/hash、系统/工具版本、命令/退出码、匹配/通过/失败/超时/跳过数、执行者session与实际model/effort（不可查写unknown）、oracle来源、声明上限。
- 人只作产品/预算/规则/合并决定，测试和证据核对由执行者完成；不把用户点“同意”当测试通过。

### 固定命令入口

这些是**未来执行命令**，本轮未运行。任务1将下列变量绑定为经核验的绝对路径：`SRC`任务专属干净工作树、`B`其独占构建目录、`E`本次证据目录、`CMAKE`/`CTEST`/`NINJA`/`CXX`/`PY`/`FORMATTER`工具。`PATH`中的`python3`必须解析到本次记录的解释器，尤其PR49测试直接调用`python3`。记录Python3.12.3原回执与参考3.12.6差异，不能混称同一环境。

```bash
"$CMAKE" -S "$SRC" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON \
  -DCMAKE_CXX_COMPILER="$CXX" -DCMAKE_MAKE_PROGRAM="$NINJA" \
  -DCLANG_FORMAT_EXE:FILEPATH="$FORMATTER"
"$CMAKE" --build "$B" --parallel 2
"$CMAKE" --build "$B" --target format-check

R39='^(prototype_cli\.|prototype_session\.|prototype_recording\.|prototype_electrical\.|prototype_thermal\.|prototype_powertrain\.|dynamic_cli\.)'
R40='^(prototype_cli\.|prototype_joint_cli\.|prototype_session\.|prototype_recording\.|prototype_study\.|prototype_report\.cli_replay$)'
"$CTEST" --test-dir "$B" -N -R "$R39"
"$CTEST" --test-dir "$B" --show-only=json-v1 -R "$R39" > "$E/tests-39.json"
"$CTEST" --test-dir "$B" --no-tests=error --output-on-failure -j 1 -R "$R39" --output-junit "$E/tests-39.xml"
"$CTEST" --test-dir "$B" -N -R "$R40"
"$CTEST" --test-dir "$B" --show-only=json-v1 -R "$R40" > "$E/tests-40.json"
"$CTEST" --test-dir "$B" --no-tests=error --output-on-failure -j 1 -R "$R40" --output-junit "$E/tests-40.xml"

"$B/vehicle_cli" --model prototype \
  --prototype-config "$SRC/tests/data/prototype/mechanical-electrical-thermal.json" \
  --output "$E/joint.csv"
"$B/vehicle_cli" --replay "$E/joint.csv.manifest.json"
```

每条退出码分别保存，不因前条失败而伪造后条成功。Mac核心配置按当前已核对SDK显式追加`CMAKE_OSX_SYSROOT`；Linux/Mac结果分别记录。以上全量R39包含长项，遵守现有CTest超时；不将`-N`当执行。不要照抄历史39/39为当前预期数量；逐项比较当前注册及JUnit，任何应跑未跑不得通过。#40需确保新`prototype_joint_cli.*`真的出现，光R40非零匹配不够。

已有测试锚点：PR49完整CMake第406–409行`prototype_session.run_replay/cancel_atomic/joint_auxiliary_rejection/joint_late_mechanical_rollback/joint_stage_limits/joint_snapshot_compatibility`及`prototype_recording.write_failure`；第456行`prototype_study.budget_cancel_resume`；第496行`prototype_report.cli_replay`；第631–638行16个`prototype_cli.*`；第640行`prototype_study.matches_single_runs`。执行前再与固定候选核对。现有study仅机械配置、matches_single_runs没有逐case replay，不能继承为联合study证明。

### #40必须得到的证据矩阵

| 编号 | 具体行为 / 独立期望 | 成功、失败判定与证据 |
|---|---|---|
| Q40-A | 四种组合，旧机械记录 | 新联合hash非空、正确积分器；机械-only保持原身份/空电热列；旧manifest按原schema重放，不重绑版本 |
| Q40-B | 电/热解析子问题 | 选已准入常参数和恒定负载：Thevenin低电流根、SOC=q/Q；纯冷却T(t)=Tb+(T0−Tb)exp(−ht/C)，恒热源时加稳态项。从输入推导，不从被测输出倒推、不导入产品RHS。若当前端口不能实现该子问题，记录合同缺口，不能虚构适用性 |
| Q40-C | 单跑、联合study、逐case replay | 新建joint-study，至少两个有不同有效输入的case；与同一生成配置的单跑同口径比较，每个manifest单独replay；机械study原测试仍保留 |
| Q40-D | 实际拒绝步 | trace中有真实拒绝及其后接受步，时间/步长/原因一致；公开SOC、电功、热库存不计拒绝试步；不能硬编码“必须64接受1拒绝” |
| Q40-E | 晚发机械/电/热失败 | 分别在发生私有阶段推进后触发，区别入口校验失败；公开状态/日志/anchor不推进、不发布成功CSV/manifest。可观察不到的内部不变量用既有session测试补证，不谎称CLI已直接观察 |
| Q40-F | 输入、配置/manifest篡改、已有输出、写失败、取消 | 非零退出与诊断匹配；已有文件哈希不变，无伪成功/残留partial；保留取消恢复及旧快照兼容回归 |
| Q40-G | 测试能够抓错 | 在一次性隔离验证副本，针对实际已知的一个漏校验缺陷构造错误版本，负例应失败；正确候选通过。若无需改源码即可重现历史错误，优先用历史错误版本；测试故障副本不能进PR |

Q40-B的数值容差先按现有工程测试合同、解析误差及舍入界写入oracle说明，再运行比较；不引入新的整车温度精度门。Q40-E中的未支持失败注入如需扩大测试可观察接口，先提交finding和最小范围设计，不把不可观测写PASS。

## Execution strategy
### Parallel execution waves
> Size each wave to the todos that are independent of each other.

| 波次 | 工作 | 退出条件 |
|---|---|---|
| W0 基线 | 任务1 | 真实状态、候选与环境登记；其余工作有可用输入 |
| W1 入口候选＋并行审查 | 任务2；可并行6、7、11 | #39候选准备完毕；并行文档工作不成为#39硬前置 |
| W2 合入入口 | 任务3 | D1独立性解决、指定head通过检查且用户批准，实际合入并记录M39 |
| W3 独立验证 | 任务4 | #40全部适用行为有真实证据，失败已修复或保持阻塞 |
| W4 闭环收口 | 任务5 | 审查/批准/集成后绑定M40，首个工程里程碑完成 |
| W5 后继与交付 | 任务8、9、10、12按依赖；11补实际用户决定 | 数值/气动/再生各按自身证据交付；不提前升级科学状态 |

默认一个产品写者、一个独立QA执行者；文档可另开独占文件分支。长测/性能在同机串行，不占用户正在使用的Linux计算资源。#41可在固定M40只读工作树运行，#42在另一工作树开发；若共享同机资源则排队。#43在#42释放共享文件后开始；如需反序，执行前按D6记录新的文件交接，不改变科学门。

### 先停什么，以及何时恢复

| 暂停新的派工 | 原因 | 恢复条件 |
|---|---|---|
| 扩大UI面板、代理优化、泛化架构/新求解器 | 当前入口闭环不足，增加组合验证负担 | M40完成且任务11证明该扩展直接支持首交付；已有授权方向保留 |
| #41/#42/#43的正式产品复验或实现 | 共同依赖#39/#40；已有资料阅读/设计准备可继续 | M40完成；各自额外前置见任务8–10 |
| 没有新增问题/新来源的BMW/Tesla/EPA重复盘点 | 已有EVD-014及PR51增量未充分继承 | 任务7列出具体缺口、新来源和会改变的准入判断 |
| 完整CFD三网格、扩大真实AeroMap、付费算力 | 同配置数据/质量方法/预算仍不齐 | D5批准且数据、边界、质量profile均具备；#42的assumed fixture开发不受此项阻断 |
| 提高精度宣传、把GTM未知写事实、直接对外使用利润推算 | 事实及科学资格不足 | 任务11补真实输入、修正推算、由所有者批准具体对外版本 |
| 仅为总数好看而重复全仓长测 | 不能解除当前缺口且占用资源 | 新代码、失败定位或明确发布门要求时按影响范围运行 |

这里的“停”是队列优先级建议；不取消正在执行的agent、长测或用户计算，不废除已批准Qt/Three路线，不删除历史成果。

### 需要所有者拍板的事项

| 决策 | 具体问题及建议 | 何时需要 / 未决阻断 | 不阻断什么 |
|---|---|---|---|
| D1 独立性安排（最先） | **建议保留现行跨家族要求，为PR49安排未参与其设计/实现的非xAI把关1，Hy4继续单独终核。** 需要明确授权角色/模型/强度且工具确能派发；不能把Astra升级或momus计划审查冒称现行代码把关。另一选择是由你明确批准“仅本PR工程合入”的流程例外，采用Grok分会话＋Hy4，同时保留“无独立把关1”标签。默认不采取例外 | 任务3前；未决保持Draft/未经独立复核，阻断合入与#40正式执行。#40测试作者若为Grok，同类冲突还需对其候选另核，不自动沿用PR49例外 | #39定向实测与修补、数据/能量审查、交付说明起草 |
| D2 具体候选合并 | 对经过检查的完整PR head及目标main基线批准合并；分别处理PR49和后续#40 PR。**建议证据齐备后逐个批准**，不预授权未来未知head | 任务3、5实际合并前；候选代码、基线或测试改变后重新确认适用证据及批准 | 复核、问题定位、形成可审阅补丁 |
| D3 首交付对象/范围 | 下一份外部交付给哪位教学试点或工程使用者，帮助其完成什么决定？**建议先把CLI＋联合study＋重放报告作为内部工程里程碑，再选一个具名用户的单一任务交付**；Three方向、Qt参考和免费教学试点既有批准继续有效 | 外部范围/承诺或#29包装前；未决时任务11只交待审一页说明，任务12外部分发保持DEFERRED | #39→#40工程闭环、已批准参考环境验证 |
| D4 数据字段口径 | 是否采用“provenance维持现行五枚举，监管试验另记资料类型”的方案？**建议如此**，每项具体分类按证据裁决，不能批量把regulatory_test替换成measured | PR51合同修正合入/数据写回前；未决时可做审查但不新增中央枚举、不写入.params | 独立复算SI、继承EVD-014、#39/#40假设夹具 |
| D5 资源与科学方法 | #41获准机器和占用窗口是多少？将来CFD的计算预算、候选、质量profile分别是什么？**建议#41先一次三档基线＋有依据的控制实验申请，长测串行；完整CFD暂不开** | 超出已有授权的长算、占用用户机器、新依赖或付费支出前；预算未决只阻断相应计算，不阻断文档/夹具开发 | #39/#40既有范围验证；不重问已经批准的Linux/Mac参考方向 |
| D6 后继优先级 | #40后先做气动fixture消费还是受限再生？**建议#41只读数值证据与#42并行，#43等待能量合同和共享文件释放** | W5资源排程前；未决按建议形成队列，不擅自启动新增授权范围 | 任务6/7/11、#39→#40闭环 |

### 合并绑定、证据失效和返工

1. 任务2产出`H39`最终完整head与目标`B39`；测试、审查、用户批准都绑定两者。旧39/39在脚本内联前、最终16/16仅覆盖CLI，不满足对新最终候选的完整R39要求。
2. 任务3获准合入后登记实际`M39`。#40从**包含获准#39改动的执行时最新main**新建独占分支，记录祖先关系与额外差异；不能用原PR分支替代合并后main。
3. #40 finding必须含命令、输入/源码/二进制hash、实际与独立期望、首个错误公开状态及归属。入口/序列化缺陷交#39实现责任者修复；超出其允许范围的物理/求解器缺陷另立有证据的修复任务，等待相应授权。#40作者只修改测试范围，不修产品、不迎合错误。
4. 修复后使用新SHA，保留旧失败，重跑失败场景及受影响回归；基线、实现、测试、oracle或输入变动，旧证据不能自动转授。协调者逐项给出失效/仍适用依据；合并批准不得绑定已变化候选。
5. 在合并后候选再确认身份和受影响产品链；仅文档差异可用产品树/输入哈希证明复用范围，不重跑无关长测。产品树不同则重新验证。`M40_VERIFIED`只在#40各验收项和必要审查均满足后成立。

### Dependency matrix
| Todo | Depends on | Blocks | Can parallelize with |
| --- | --- | --- | --- |
| 1 | 执行授权，审计快照 | 2–12的正确基线 | 无 |
| 2 | 1 | 3 | 6、7、11 |
| 3 | 2、D1、D2(PR49) | 4 | 6、7、11 |
| 4 | 3、不同执行者 | 5 | 6、7、11 |
| 5 | 4、合规审查、D2(#40) | 8、9、10、12；M40 | 6、7、11 |
| 6 | 1；#43完成后由10补最终合同差异 | 10的能量合同 | 2–5、7、11 |
| 7 | 1；字段修正合入需D4 | 实车数据准入；不阻断2–5 | 2–6、11 |
| 8 | 5、#27已归档诊断；必要D5 | 数值结论 | 9（隔离版本和资源） |
| 9 | 5、#28接口已合入、共享写锁 | 10共享文件交接 | 8、11、12（资源允许） |
| 10 | 5、6、9释放写锁、D6、已批准再生合同 | 后续再生交付 | 与8错开同源码测量；其余独占文档 |
| 11 | 1、外部承诺需D3 | 12发布范围 | 2–10 |
| 12 | 5、11已批准范围；采用8/9/10能力时另依赖对应结果 | 发布候选和状态收口 | 独占机器条件下并行资料工作 |

## Todos
> Implementation + Test = ONE todo. Never separate.
<!-- APPEND TASK BATCHES BELOW THIS LINE WITH edit/apply_patch - never rewrite the headers above. -->
- [ ] 1. 固定执行基线、环境和职责，整理当前状态入口（P0，#24/#46，#29必要子集）
  - Recommended task executor category: writing — 以版本和证据登记为主，不开发产品。
  - 责任/范围：独立基线核查会话＋build-runner核对线上main、PR49及相关issue；复用任务专属且无并发写者的checkout，否则使用Codex `create_worktree`工具创建适用的任务分支/工作树，已有分支不重建，不手工覆盖当前dirty目录。登记每项独占文件。总设计师核对回执并串行对齐当前文档。
  - 依赖/关闭差距：W0；GAP-1、4。执行时先读AGENTS、OMO_ROUTING、最新ENVIRONMENT/REFERENCE_ENVIRONMENT及后继集成回执；旧MODEL_ROUTING只作历史入口。
  - References：A/manifest.json；A/CONFLICT_REGISTER.md C01/C05/C06/C09；A/sources/remote-main/.omo/evidence/recent-main-integration-20261115/integration.json；AGENTS.md §2/§5。
  - Acceptance：登记完整基线、实际工具路径/版本、dirty保护、作者家族与D1状态；#14/#25–28有界关闭及#29长测5PASS/2TIMEOUT被正确区分。共享配置漂移形成单独修订草案，不借修改共享TOML改变正在运行的任务。
  - QA happy：只读`git rev-parse HEAD`、`git status --short`、工具`--version`及线上PR状态逐项对照；产出E_1/identity.json、routing.md、write-ownership.csv。QA failure：将旧checkout/旧测试回执作为反例，确认状态表拒绝把它认作本次候选；缺工具、权限或实际模型回执分别标BLOCKED/unknown，不静默补全。此处不启动全仓长测。
  - Commit: Y | docs(status): bind remediation baseline and ownership；只提交获准状态增量，原始dirty文件排除。

- [ ] 2. 复核现有PR49，补足最终候选的#39证据（P0）
  - Recommended task executor category: unspecified-high — 有界CLI、fixture与回归，复杂缺陷再按难度升级。
  - 责任/范围：Agent-CLI；复用现有PR49和原作者交付，不平行重写。只允许issue39列出的headless.cpp、必要application.hpp/recording.cpp、prototype_cli_test.cmake、独立fixture和串行CMake；联合求解器及物理代码只读。
  - 依赖/关闭差距：1；GAP-1/2；阻断3。无#44/#45/#50、真实CFD、完整#29分发前置。
  - References：A/github/issue-39.md；A/sources/pr-49/.omo/evidence/issue-39-cli-joint/README.md；A/sources/pr-49/tests/prototype_cli_test.cmake；A/sources/pr-49/CMakeLists.txt:631。
  - Acceptance：当前main确实缺口才修补；四组合和五项旧CLI模式保留；缺字段/错类型/未知字段/非法SOC或温度/非正容差/缺DC端口均拒绝；真实联合运行产生正确hash、积分器、SOC/T变化及接受/拒绝步；新旧记录均满足原1e-6重放；格式目标exit0；最终head上完整R39有执行结果，不用历史39/39与后来的16/16拼接。
  - QA happy：执行固定命令R39及真实joint→replay，核对生成CSV/manifest而非只读stdout；证据E_2/tests-39.xml、direct-run.json、identity.json。QA failure：运行全部7个`prototype_cli.joint_*`拒绝模式、existing_output与old_manifest；保留错误诊断和无成功文件证明；必要修补前保存失败后再转绿。缺陷越界时交finding，不在本PR扩求解器。
  - Commit: Y（仅有真实修补时）| fix(cli): close reviewed joint-entry gaps；无修补则仅新增证据回执，不制造空功能提交。

- [ ] 3. 完成#39合规审查、指定head批准和实际合入（P0）
  - Recommended task executor category: git — 合并与证据绑定，不开发能力。
  - 责任/范围：独立集成会话＋D1批准的把关1＋Hy4把关2；两道审查均不由作者家族冒充。D1未决时可做普通Grok代码检查，但必须标“同家族分会话检查”。总设计师只核对审查/批准/集成回执并对齐文档，不执行合并。
  - 依赖/关闭差距：2、D1、D2(PR49)；GAP-1/2/4。只操作获准PR及小型审查/集成回执。
  - References：AGENTS.md §5；docs/OMO_ROUTING.md；A/github/issue-39.md交付规则；PR49作者回执；本计划“合并绑定”。
  - Acceptance：审查明确head/base、范围、未决finding和家族边界；产物/工具/输入绑定一致；用户批准具体候选后才实际合并；记录M39及其包含关系、产品树和后继main差异；#39只关闭入口范围，不写EV完整模型或科学完成。
  - QA happy：使用GitHub连接器读取PR实际合入状态，配合`git merge-base --is-ancestor`核对当前main（squash按获准产品树与PR合并记录绑定），生成E_3/merge-identity.json。QA failure：候选改变、审查只含旧head、Grok冒充独立或批准缺失时保持Draft/WAITING，不启动4；证据E_3/gate.json。
  - Commit: N（协调动作）；审查摘要可单独docs提交。禁止直接推main、强推或auto-merge；批准不包含未审新增提交。

- [ ] 4. 独立实施并执行#40产品链验证（P0）
  - Recommended task executor category: deep-low — 独立oracle、产品行为和原子性共享推理，保持一项完整验证任务。
  - 责任/范围：不同于#39作者的Agent-E2E，复杂QA按Grok4.7/xhigh配置；新增`tests/prototype_joint_cli_test.cmake`、`tests/data/prototype/joint-*`，必要扩展prototype_study_cli_test.cmake，CMake串行。headless/application/recording/joint源码只读。
  - 依赖/关闭差距：3已实际合入；GAP-3/4。认领执行时最新main，固定M39包含关系及新候选`H40`。
  - References：A/github/issue-40.md；本计划Q40-A至G；A/sources/pr-49/CMakeLists.txt:406/456/496/640；tests/prototype_joint_tests.cpp和prototype_session_tests.cpp的现有原子性入口须在新基线重核。
  - Acceptance：Q40-A至G全部形成逐项PASS/FAIL/NOT_RUN；新注册名拟定`prototype_joint_cli.identity_oracle`、`study_replay`、`rejected_step_atomicity`、`late_mechanical_failure`、`late_electrical_failure`、`late_thermal_failure`、`tamper_and_existing_output`，这些是拟新增，不声称当前存在。取消/写失败/旧快照回归按现有名实际匹配。任何关键未跑项阻断5。
  - QA happy：完整R40；`vehicle_cli --prototype-study <新joint-study.json> --output-dir <未存在目录>`，读取每case路径后独立单跑和逐个`--replay`；解析已发布CSV/state_hex/manifest与独立oracle比较；E_4/acceptance-matrix.csv、oracle.md、tests-40.xml、trial-trace.json。
  - QA failure：Q40-D/E/F实际触发；Q40-G证明抓错能力，保留错误版本/正确版本身份。若测试暴露产品缺陷，按返工规则交回实现者，任务4保持FAIL/BLOCKED；不得用修改oracle、吞异常或放宽阈值转绿。证据E_4/findings/及negative.json。
  - Commit: Y | test(prototype): verify joint CLI study replay and atomicity；一个独立#40 Draft PR，产品修复不混入。

- [ ] 5. 复核并集成#40，签发有界工程闭环回执（P0）
  - Recommended task executor category: unspecified-high — 需要核查真实产品证据与测试有效性。
  - 责任/范围：未参与#40测试设计/执行的审查会话及独立集成会话，独立性按实际家族重核；总设计师核对回执并维护状态与文档。#40执行者不是自己的终核者。
  - 依赖/关闭差距：4全部适用验收满足、合规审查、D2(#40)；GAP-1/3/4。有缺陷退回4或产品修复队列。
  - References：issue40完整验收；E_4及当前H40；AGENTS §5；本计划Q40矩阵和失效规则。
  - Acceptance：复核解析oracle不复用产品算法、真实trace和失败无泄漏、负例有抓错证据、旧模式兼容；批准后实际合入形成M40。若合并产品树有差异，重跑受影响R40和直接CLI链；若无差异，记录复用证据的哈希范围。发布`M40_VERIFIED / scientific_acceptance=EXCLUDED`，不写真实车精度。
  - QA happy：审查者实际从固定M40运行joint→study→replay最小链，与E_4核对；E_5/closure.json写每条验收证据与审查结论。QA failure：注入一条来源错误或旧head回执到待审证据清单，确认不接受其作为当前结果；零匹配、关键skip、缺失败原子性证据均拒签。
  - Commit: Y | docs(evidence): record bounded joint-product verification；需发布issue状态时先准备具体草稿，外发按明确授权执行。

- [ ] 6. 定向复核PR48能量边界，明确后继实现合同（P1，可并行）
  - Recommended task executor category: deep-low — 核对账本所有权和独立代数关系。
  - 责任/范围：physics-architect/独立核算者；仅PR48现有DES-064、核算卡和专属oracle；中央状态交协调者。只读产品，不发明燃油化学模型。
  - 依赖/关闭差距：1；GAP-5。当前边界审查不等待#43；#43完成后由任务10提交对应合同差异，避免循环依赖。
  - References：A/github/issue-44.md；A/sources/pr-48/docs/design/DES-064-issue-44-energy-boundary.md及tools/issue-44-energy-boundary-oracle.py。
  - Acceptance：四模型链分开，内部交换/外功/耗散/库存有唯一所有者；dcBoundaryPowerW与电池dcPowerW的关系明确或显式未决；prototype燃油库存/化学闭合继续unsupported；给#43列出不可绕过的已批准边界。完成本任务不自动关闭等待后继合同的全部#44范围。
  - QA happy：在固定PR48候选运行`"$PY" tools/issue-44-energy-boundary-oracle.py happy`，预期0，并独立复算至少一组公式；E_6/happy.json、ownership.csv。QA failure：同脚本`failure`预期2，必须是捕获约定错误而非脚本崩溃，1表示oracle漏检；E_6/failure.json。不以代数脚本代替产品能量闭合。
  - Commit: Y（有实质修订时）| docs(energy): resolve ownership and preserve unsupported boundaries。

- [ ] 7. 复核PR47/PR51，纠正知识继承并形成数据缺口行动表（P1，可并行）
  - Recommended task executor category: writing — 来源证据与准入决定整理，不填猜测参数。
  - 责任/范围：数据证据负责人；PR47矩阵与BASELINE_PARAMETERS独占增量、PR51准入卡与专属换算工具；不改.params或求解器。任务来源依次继承EVD-012/014、10/29数据复查、#31盘点、PR47/51。
  - 依赖/关闭差距：1；D4只约束字段合同修正；GAP-5。与#39/#40无硬依赖，矩阵接口变化以后补差异。
  - References：A/github/issue-45.md、issue-50.md；A/sources/remote-main/docs/evidence/EVD-014.md、DATA-CHECK-2026-10-29.md；A/sources/pr-47及pr-51交付。
  - Acceptance：纠正#50背景的旧事实，保留PR51新增价值；每一缺口列“既有结论、新信息、下一来源、决定者、可改变的门、停止条件”。优先crosswalk、2024字段定义、不确定度、独立holdout；同PDF/XLSX来源家族不重复算独立。暂无新证据可交付明确blocked，不能用assumed补缺；本项完成不是G-LONG完成。
  - QA happy：在固定PR51树运行`"$PY" tools/issue-50-coastdown-si.py car-data/epa/test-car-list/24-testcar-2025-05.xlsx`，预期0，核对原SHA、行号、单位与独立手算SI；E_7/conversion.txt、admission.csv。QA failure：对本次临时目录内复制并损坏一个字节的工作簿再运行，预期2且诊断SHA mismatch；原件哈希保持不变。另核对无holdout时准入表仍blocked，未将ETW当整备质量或名义轮胎几何半径当受载半径。
  - Commit: Y | docs(data): inherit prior evidence and identify admission blockers；修改工具时须按编程技能门补真正行为测试。

- [ ] 8. 在固定M40上执行#41单工况数值复验（P1，后继）
  - Recommended task executor category: deep-low — 已有诊断基础上的有界数值实验。
  - 责任/范围：数值实验者独占`tools/joint_cli_a5_*`、新assumed配置及小型证据；产品求解器只读。
  - 依赖/关闭差距：5、#27诊断、所需D5；GAP-5。不把全向量一定通过作为可承诺结果。
  - References：A/github/issue-41.md；A/sources/remote-main/.omo/evidence/remaining-prototype-tasks-20261111/issue27-a5-diagnosis/report.md；冻结ACCEPTANCE §4。
  - Acceptance：同物理输入、初态、公共采样网格跑h/h2/h4；分别记录53可变量筛查、回充列、冻结1%比较和舍入不可分辨，不改变分母/插值掩盖反例。每项confirmed/likely/unresolved；仍有反例则交部分证据和剩余阻塞，不把执行完成称收敛完成。
  - QA happy：对三份专属配置逐次运行固定CLI命令并`--replay`；先`ctest -N`再实际执行issue41原正则`^(prototype_session\.|prototype_electrical\.|prototype_thermal\.|prototype_powertrain\.|prototype_drive\.|suspension\.)`，长项按标签串行。E_8/refinement.csv、commands.json。QA failure：保留非单调/符号翻转/噪声平台原样，验证汇总不会误报全通过；每轮控制实验须说明新假设和区分能力，无新信息不自动重复长算。
  - Commit: Y | docs(numerics): record version-bound joint refinement evidence。

- [ ] 9. 执行#42气动fixture产品消费，真实CFD准入继续分开（P1，后继）
  - Recommended task executor category: unspecified-high — 有界阶段端口/CLI接线，复杂实现按用户路由用Grok/xhigh。
  - 责任/范围：Agent-AERO；issue42列出的prototype_aero、stage_ports必要增量、headless及适配器/测试，公共文件串行。保留旧extended路径。
  - 依赖/关闭差距：5、#28已合入接口、写锁释放；GAP-5/6。不以真实数据准入为assumed fixture接入前提。
  - References：A/github/issue-42.md；DES-036；A/sources/remote-main/docs/evidence/public-aero-packages-20261116/README.md。
  - Acceptance：真实CLI同阶段消费合法六分量fixture；独立核算偏置力矩和功率，载荷只施加一次。缺数据身份/许可/hash/域/质量方法的真实图必须拒绝；2%及质量待决项保持原状态，不启动完整CFD。
  - QA happy：先列再运行`^(prototype_aero\.|aero\.|aeromap\.|prototype_cli\.|prototype_session\.|prototype_drive\.|suspension\.)`，新CLI正例实际运行与重放；E_9/force-moment-power.json。QA failure：域外、缺分量、hash错、重复施力/未支持姿态各有负例，无成功产物；E_9/rejections.json。产品改动后按实际作者家族重新审查并由用户批准合并。
  - Commit: Y | feat(aero): connect bounded stage fixture consumption。

- [ ] 10. 执行#43受限再生，并回写对应能量/来源合同差异（P2，后继）
  - Recommended task executor category: deep-high — 功率方向、充电接受与制动分配需一致的物理合同。
  - 责任/范围：Agent-REGEN；issue43限定powertrain/electrical/joint_stage/端口及测试；缺控制分配合同先提交设计，不凭实现猜测。更新任务6/7相关卡由原文档所有者串行完成。
  - 依赖/关闭差距：5、6的已批准边界、9释放共享文件、D6；GAP-5/6。避开#41同一候选的在测修改。
  - References：A/github/issue-43.md；DES-035/DES-037；PR48能量边界与任务6结果。
  - Acceptance：区分外部DC台架与电池回充；负扭矩图、反向传动损耗、充电域、机械制动分配有明确来源/assumed身份；真实CLI SOC/回充库存符号正确；满SOC、缺图、功率限额、无电流根按已批准合同拒绝或回退；拒步/迟发失败不重复回充。化学闭合仍unsupported。
  - QA happy：实际CLI再生工况＋独立轴/轮/DC/热核算，并执行issue43在认领时核对的完整测试表达式及#40联合场景；E_10/energy.json。QA failure：上述缺图/满SOC/越域/无根及拒绝重试负例；原正功率回充仍为0；E_10/rejections.json。更新DES/数据卡后再核对账本所有权，不能用启用布尔值冒充闭环。
  - 测试命令：先`ctest -N -R '^(prototype_powertrain\.|prototype_electrical\.|prototype_thermal\.|prototype_session\.|prototype_cli\.|prototype_joint_cli\.)'`核对，再用相同正则、`--no-tests=error --output-on-failure -j 1`实际执行；包含integration_refinement和新联合细化场景，正负功率循环均有实际结果。
  - Commit: Y | feat(regen): implement admitted battery return boundary；按独立审查和指定head批准后合入。

- [ ] 11. 确定一页首交付说明，修正商业草案事实资格（P1，可并行）
  - Recommended task executor category: writing — 产品取舍与事实登记，批准由所有者作出。
  - 责任/范围：vehicle-lead起草`docs/requirements/`下依编号规则的新交付条目/修订草案；商业负责人整理GTM本地待审包。冻结PRD和既有免费教学试点批准不直接改。
  - 依赖/关闭差距：1、D3；GAP-6。D3未答先提供明确推荐稿与待填字段，不把具名用户/预算编造为事实。
  - References：A/REPORT.md §2.6/§3；REQ-038/059；PRD-REV-002；本地docs/business/gtm-2026-10-26/README.md及BUSINESS_PLAN/ALIGNMENT。
  - Acceptance：一页列用户、任务、输入、输出、工况、当前平台、安装/运行/导出/重放、科学声明上限与反馈方法；区分内部M40与外部交付；未知商业输入仍未知，收入/成本/利润口径一致；Three当前方向、Qt参考及退出条件有明确归属。
  - QA happy：逐字段与批准记录和实际M40能力交叉核对，E_11/delivery-contract.md及claims.csv；补齐实际用户决定后才标批准。QA failure：用“完整EV已验证”“无公司主体”“30万收入等于纯利”等原草案反例检验事实资格表，缺证据必须拒绝外发；不进行外部联系。
  - Commit: Y | docs(product): define first-delivery decision and verified claims。

- [ ] 12. 按首交付范围完成环境/分发剩余项并同步状态（P1，闭环后）
  - Recommended task executor category: unspecified-high — 同一发布候选上的环境、包装和状态集成。
  - 责任/范围：build-runner做#29获准的性能/ZIP/干净运行；协调者串行更新CURRENT_STATUS、README、NEXT_STEPS及#24/#46回执草稿。#22/#23按其原范围决定是否已有充分关闭证据，不重复创造需求。
  - 若首交付需要的联合配置/定义/运行资源未进入包，先记录包装缺陷；仅在D3确认的范围内，由实现者独占CMake安装规则与相关package测试做必要修补，重新审查后交build-runner验证。不得从源码目录临时借数据冒称干净包可运行。
  - 依赖/关闭差距：5＋11批准的交付范围；若交付包含气动/再生/数值结论，再依赖对应任务；GAP-1/6。
  - References：A/github/issue-22.md、issue-23.md、issue-24.md、issue-29.md、issue-46.md；REFERENCE_ENVIRONMENT及后继integration.json；冻结性能条款。
  - Acceptance：选定平台/版本的软件门、性能、安装/ZIP解压后启动/重放各有证据；5PASS/2TIMEOUT历史不抹除，当前超时不得转PASS；Windows保持已批准DEFERRED。对外范围未确定时只更新内部M40状态，外部分发仍待决，不算任务全部完成。
  - QA happy：按已批准参考手册，`ctest -R '^package\.install_layout$' --no-tests=error`、`cpack --config <B/CPackConfig.cmake> -G ZIP -C Release -B <独占packages目录>`，解压至新空目录，用包内CLI跑joint和replay；性能按既有600s/1ms/连续三次门执行，不替代Qt图形门；E_12/package.json、performance.json。QA failure：缺运行资源/损坏输入/既有输出均显式失败，原目录不被覆盖；依赖发布的未完成门必须列BLOCKED。
  - Commit: Y | docs(status): reconcile delivered scope and remaining gates；GitHub状态/评论按明确发布授权执行，不因文档更新自动关闭科学任务。

## Final verification wave
> Runs in parallel after ALL todos. ALL must APPROVE. Surface results and wait for the user's explicit okay before declaring complete.
- [ ] F1. Plan compliance audit
  - 核查12项任务、D1–D6、写入范围、版本/证据链和暂停恢复表；未执行或未获准项不能勾完成。E_final/compliance.md；发现漏项返回责任任务。
- [ ] F2. Code quality review
  - 按实际作者/设计者家族独立复核本计划产生的每个代码/测试增量，使用固定diff和测试证据；同家族只能普通复核，不能凑独立关。E_final/review.md；不再重复审查无变化代码。
- [ ] F3. Real manual QA
  - 对实际交付候选跑真实CLI→joint-study→逐case replay与一个晚发失败案例；如交付含气动/再生再加入对应路径。复用仍有效回执，仅对新变化重跑；E_final/product-qa.json。
- [ ] F4. Ideal-state fidelity
  - 对下表IS逐一检查；M40工程证据、科学边界、用户交付范围不得混称。未满足则回责任任务或登记明确DEFERRED，不能将整个计划宣告完成。E_final/ideal-state.md。

以上四项用于**全计划收口**；不把后继尚未批准的任务反向添加为M39/M40的前置。各PR先按任务3/5/9/10自身审查门执行。终审家族不足就保留未独立复核，不自动换模型；所有者决定不能替代可复现QA。

## Commit strategy
- 一issue一分支/PR，保留已有PR49/47/48/51；同一文件单写者，CMake、headless、共享头、schema和中央状态串行。依赖分支集成后检查新base与候选，不批量cherry-pick冒充已审。
- 先读git-master；优先复用适用的任务专属checkout，新工作树用Codex `create_worktree`。不覆盖当前dirty工作树、不直接push main、不强推、不自合并。
- 复杂开发和实测QA按Grok4.7/xhigh；边界小的实现按已批准角色DeepSeek/GLM；只有明确失败按用户回退表有限尝试，记录真实角色/模型/effort。未知不猜，不改共享配置作临时换模。
- 执行前保留所有参与作者/设计家族；审查角色按D1和AGENTS核定。Astra未明确失败不能宣称不可用；Kimi停用，禁止Grok4.6回退；Grok复核或Hy4终核失败时不自动换独立家族。
- 每次合入先形成具体diff、QA与审查回执，再请求该完整head的批准。总体执行授权不能代替issue已有的逐次合并批准。
- 当前计划只写`.omo/`，不发布GitHub消息。未来若获准执行，GitHub评论/状态仍需符合用户明确外发授权；可先完成可审阅草稿。
- 执行交接属于其他会话；总设计师不调用`ulw-execute`、不启动实现/QA子agent、不代替执行会话测试或合并。本轮只生成可转交任务详情，不自动创建会话或向未指定会话发送任务。

## Success criteria
> One row per IS row. The plan is complete only when every IS row has a delivering todo and a proving QA scenario; F4 checks the delivered behavior against these rows 1:1, and a shortfall becomes new `- [ ] N.` rows, never a note.
| IS | Delivering todo(s) | Proving QA scenario | Evidence |
| --- | --- | --- | --- |
| IS-1 | 1/2/3/5/12 | 新旧head不混用；合并与产品树身份核对 | E_1/identity.json、E_3/merge-identity.json、E_5/closure.json |
| IS-2 | 2/3 | 四组合、旧记录重放及输入拒绝 | E_2/tests-39.xml、direct-run.json |
| IS-3 | 4/5 | Q40-A至G、独立实际重放及晚发失败 | E_4/acceptance-matrix.csv、oracle.md、E_5/closure.json |
| IS-4 | 3/5及每个后继代码PR | D1实际安排、家族身份、固定head审查与批准 | E_3/gate.json、E_5/closure.json、E_final/review.md |
| IS-5 | 6/7/8/9/10 | 独立能量/单位复算、反例保留、缺来源真实地图拒绝 | E_6/ownership.csv、E_7/admission.csv、E_8/refinement.csv、E_9/rejections.json、E_10/energy.json |
| IS-6 | 11/12 | 具名交付合同、科学声明对照、包内真实运行 | E_11/delivery-contract.md、E_12/package.json、E_final/ideal-state.md |

计划验收（本轮）另行核对：12个任务行＋4个最终核查行、依赖无环、每项含责任/依赖/验收/正反QA/提交策略、未决决策有明确阻断范围、所有新增测试标为拟新增、引用存在。本轮不以计划结构检查宣称产品测试通过。
