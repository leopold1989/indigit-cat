# VALIDATION-PATH-003 v0.1：P0-3/P0-4 可执行路径事前登记（DRAFT / UNFROZEN）

| 项 | 登记 |
|---|---|
| 编号 / 版本 / 日期 | VALIDATION-PATH-003 / v0.1 / 2026-10-14 |
| 作者与授权 | Codex 代 twin-validation-pm；用户已批准的 NEXT_STEPS 当前周期 P0-3/P0-4 文档执行，不承担最终独立科学把关 |
| 结论 | **未验证 / 未经独立复核**。事前登记草案完整交付；所有车辆科学候选路径为 **NOT-RUNNABLE**，没有运行对照、计算车辆误差或拟合参数 |
| 已批准方法版本 / 内容哈希 | **缺失**；本稿 v0.1、EVD-002 v0.2 / EVD-003 v0.2.1 均 UNFROZEN。文件哈希只标内容，不是方法批准 |
| 方法批准人 / 日期 / 记录 | **缺失**。由用户按现行流程批准，vehicle-lead 留批准范围/记录；其他家族独立复核人及日期仍缺失，不由本文作者代签 |
| 现行合同 | PRD §5.1.1/§7.1、ACCEPTANCE §4；归一化定义和整车主要标量 ≤5% 保持冻结。ACC-REV-001 无执行效力 |
| 输入门 | [EPA-SOURCE-003 v0.1](EPA-SOURCE-003.md) G01–G10；所有官方数据引用 S1–S15 在该稿 §1.1 逐项展开 URL、访问日、原始 SHA-256、页/行/列 |

## 1. 本地能力证据索引与范围

本表 L 引用是2026-10-14本地读取的工程合同/源码，不冒充外部官方数据；路径、raw SHA-256 和精确定位一起使用。代码只读；历史构建/测试报告没有当成本轮重跑。初读L4为v0.2；其他agent并行修订到v0.2.1后，本轮只读核对其差异并刷新L4哈希，未改对方文件。完整输入清单另见审计目录 `input-inventory.json` 与 `local-source-index.json`。

| 引用 | 本地来源 / 访问日 | raw SHA-256 | 定位 |
|---|---|---|---|
| L1 | `docs/requirements/REQ-003.md` / 2026-10-14 | `d65b65560a9ec7263b29f09fb621152d327c82be1723c39593e19fcb431851d6` | §2–4；line18–52 |
| L2 | `docs/requirements/REQ-005.md` / 2026-10-14 | `24025b38106b5d7d622af2fe9982020a4207791ff852522d8b7b9f51fe16c57a` | §1.1–1.6 / §2 / §4–5 |
| L3 | `docs/DYNAMIC_FUEL_MODEL.md` / 2026-10-14 | `42053f8137107478b4e40fb7c73b0d9d75f0abb98a312436f63bf3a625624cc4` | line8–61 / 297–394 / 441–519 |
| L4 | `docs/evidence/EVD-003-method-draft.md` / 2026-10-14 | `b1b1303c4dadb16ff33b6b77d205685616ab58de0710eea02ce6ef7f188354cd` | v0.2.1 §1/§4–8/B0–B9 |
| L5 | `docs/evidence/EVD-002-method-draft.md` / 2026-10-14 | `8b466d7c00441c4f9b2e881a7383335c683ca89c18123216ff5a0804f42e6d08` | v0.2 §2/§3/§5–9 |
| L6 | `docs/design/DES-009.md` / 2026-10-14 | `27fa72686dba12d06a9e7f6a627f9bb1097e55ec4fcc9dc0f199b9191931f879` | §1/§3–8 |
| L7 | `docs/PRD.md` / 2026-10-14 | `035089608110079920ddfbaed03876cf7a4507fc22d3dca3a26bf828162c07bc` | §5.1.1 / §7.1 |
| L8 | `docs/ACCEPTANCE_CONDITIONS.md` / 2026-10-14 | `0c52080cfc3df2edeb90913d3ad474c4490571f4033db4e9eb739431efb1bfc9` | §4 |
| L9 | `src/headless.cpp` / 2026-10-14 | `7744f5bb7496147c94cba6791788199304ec091d0a97377dec1d0de4d546b0fc` | line61–94 / 130–173 |
| L10 | `adapters/dynamic/dynamic_config.cpp` / 2026-10-14 | `aa2720c86f3c54ebfd17a84e5411c9498e295e728a9cee88eaf3c19b658618c0` | line159–160 / 239–240 / 264–265 |
| L11 | `src/dynamic_recording.cpp` / 2026-10-14 | `2a5d7a85ddcc2a0431fea41c504dead57a72ac73d77e6d71eb2eb4b1596dc15e` | line212 / recording与replay逻辑 |
| L12 | `docs/BASELINE_PARAMETERS.md` / 2026-10-14 | `a5f09665cc19948ed2164d557eabd92887a5e4fbaf5cba4b328c833eff3690d6` | §2/§5–6 |

L1 规定 `--cycle-energy` 是按给定速度日程做轮端积分，含正/负能量、距离、时长；不是控制器跟随或实际再生/燃油/标签修正。L9 line61–94 只允许动态三个运行选项，line130–173 将 cycle 模式与仿真/重放分开；不允许把 cycle 与 dynamic CLI 拼接为循环油耗。

L3 line8–61、297–394、441–519 明确已具备合成固定后驱、严格高于怠速的接合域、实际后轴角速度、显式机械图/双向传动/BSFC或DFCO、同阶段求积和公共步原子提交、共享CLI/Qt及完整记录重算；亦明确无起步、零轮速、倒车、换挡、断开、怠速以下耦合或化学/热闭合。L10 line159–160/239–240/264–265 将来源策略固定为 Exploratory；L3 line310–312 的合成身份/来源限制不接受真实车型科学运行。L11 line212 核对 gearIndexApplicable=false 等能力，不能读成已存在真实8挡轨迹。

已有有限工程入口不是“无燃油实现”；其来源/域也不是330i真实循环能力。L2 早期尚无生产/Qt的历史语句不能覆盖L3后来交付；L4 v0.2.1 已保持这种区分。接触空间作用点未解、固定质量和化学能不闭合仍是限制，不能把空列写零。

## 2. P0-4 循环复核：只登记软件输入证据

本轮独立从 S12/S13 的原始时间/速度十进制 token 用 Fraction 复算，未调用生产解析/积分；S14/S15 解码与保留 PNG 逐像素比较，均523×275、0 mismatches，本轮 `view_image(detail=original)` 实际读取图注。S12–S15 的来源URL/日期/raw hash/原始行或像素位置见 EPA-SOURCE-003 §1.1；原件与 `car-data/epa/cycles/` 字节相同由本轮核对。没有重新取得这些日程的 HTTP 响应或单文件许可。

| 日程 | 原件行/像素与独立结果 | 既有 CLI 原始 stdout（本轮核对其字节，未重跑） | 有界观察 |
|---|---|---|---|
| UDDS | S12 line3–1372：1370样本，(0,0)→(1369,0)，每区间1s；D=187347479/15625 m=11990.238656 m；mile=134107/18000。S14顶端图注1369秒、7.45英里 | `cycle/udds.stdout.txt` line1–7：duration_s=1369，distance_m=11990.238656，scientific_validation=unvalidated；对应process.json记录exit0 | 时长等于图注，独立积分与CLI在两位小数英里显示7.45；不是未舍入官方距离相等 |
| HWFET | S13 line3–768：766样本，(0,0)→(765,0)，每区间1s；D=515829677/31250 m=16506.549664 m；mile=369241/36000。S15图注765秒、10.26英里 | `cycle/hwfet.stdout.txt` line1–7：duration_s=765，distance_m=16506.549663999998，scientific_validation=unvalidated；process记录exit0 | 两个米数字符串作为精确十进制差2E-12 m；解析binary64同为0x1.01ea32db1e9f2p+14，保留两个字符串。只确认10.26显示 |

方法 `D=0.44704×Σ((v_i+v_(i+1))/2×Δt)`；mile换算1609.344m，都是单位转换，非容差。Decimal `.2f` 只是公开的分析格式化操作，不能推导EPA舍入政策；不计算科学归一化距离误差，不事后补尺度。官方未舍入距离及舍入规则仍 **缺失**。诊断 `--mass 1 --road-load 0,0,0` 是任意 assumed 控制，输出能量不是车辆预测或参数。

既有真实命令逐字保存在 `build/next-cycle-20261014/cycle/{udds,hwfet}.process.json`：

```text
D:\数字汽车\build\vehicle_cli.exe --cycle-energy C:\Users\94720\.codex\worktrees\president-cycle-20261014\数字汽车\car-data\epa\cycles\uddscol.txt --road-load 0,0,0 --mass 1
D:\数字汽车\build\vehicle_cli.exe --cycle-energy C:\Users\94720\.codex\worktrees\president-cycle-20261014\数字汽车\car-data\epa\cycles\hwycol.txt --road-load 0,0,0 --mass 1
```

这是build-runner历史记录，非本轮调用原D:目录的授权。process记录二进制SHA-256 `c55deaea5d60e7b3c87b4a1b9149d7a732ea0c87b9bafa272bcc79979fec28e8`。本轮未访问/执行该二进制；校验process输出与stdout/stderr保留字节相同，并独立核对原始输入/结果，不能认证其构建来源或退出码真实性。历史相邻VERSION标识陈旧、无可用--version、无车辆manifest；**isolated worktree本轮无build/vehicle_cli.exe**。不能把历史c1f63eb1哈希和当前记录当同一构建。

五个对抗夹具 `missing-unit / nonincreasing-time / negative-speed / nonfinite-speed / insufficient-samples` 的fixture、process、stderr、stdout均已读取/散列；process记录exit2、空stdout、明确Configuration error。本轮逐项核对输出原始字节与记录一致，没有重跑拒绝测试；软件拒绝记录不证明车辆科学状态。EVD-004 的历史限制原文不改；本稿提供新的复算/读像素事实，不追溯修改它的结论。

### 2.1 循环复核剩余阻塞（不阻塞本次草案交付）

| ID | 精确缺口 | owner / 关闭证据 |
|---|---|---|
| C01 | 官方未舍入距离、EPA公布的舍入政策未取得，当前只能显示精度核对 | reference-researcher向EPA取得带URL/日期/hash/页行的原始参考或明确规则；PM另版预登记，不能事后补容差 |
| C02 | 历史borrowed binary无可信build-to-source证明、无可用版本，当前worktree无CLI | build-runner在批准范围/隔离位置构建或取得可审计构建attestation，留binary hash、源码commit+diff、完整configure/build logs、编译器/依赖和运行argv；本轮不触碰D: |
| C03 | cycle模式没有车辆manifest或科学执行路径；历史process/exit本轮未复跑 | 唯一cpp-implementer按批准REQ设计真实场景记录；runner在隔离目录实际运行并保存原始进程/CSV/manifest/replay证据。单有process记录不能认证历史执行 |
| C04 | EVD-004历史正文仍有旧“未读像素”等限制，与本次新事实需分版本解释；D3候选曾使用同编号 | vehicle-lead/相应文档所有者依据本稿与新原件另案处理引用/编号；保留EVD-004历史事实，不覆写旧作者观察，不给D3复用编号 |

## 3. 任一科学路线的运行前封存表（缺一项即 NOT-RUNNABLE）

| 登记项 | 需要写定的内容 / 二元放行观察 | 当前与责任人 |
|---|---|---|
| D0 方法与授权 | 唯一已批准route/method version/content hash、批准人/日期/原始记录、其他家族复核人/结论；不能只给文件名 | **缺失**；用户批准、vehicle-lead留档，simulation-reviewer与独立PM分别把关 |
| D1 身份与事件 | US2024指定车型、驱动、完整配置/子配置、事件键、轮胎规格/状态/压力、质量/载荷；EPA来源门引用G01–G09关闭证据 | **未通过**；用户/数据持有人提供，reference-researcher取证，PM判门 |
| D2 数据许可/来源 | 每个输入和参照原件的URL/访问日/页行列/raw bytes/hash、五类来源、单位/口径、适用域、许可/不确定度；与G10逐文件账本相符 | 原件事实部分齐，科学输入/许可账本 **缺失**；PM / 用户授权负责人 |
| D3 模型与域 | 模型/backend/build、实际能力、声明域、边界/初态/终止/环境/轮胎、试验道路或测功机角色、全部地图覆盖；拒绝域外而非钳位 | 真实车型设计/数据及scientific装配 **缺失**；physics-architect设计，requirements-analyst编号，唯一cpp-implementer实现 |
| D4 日程/实际轨迹 | 具体程序、cold/hot/预热/重复/phase/权重、目标与实际跟随车速、驾驶/制动/挡位/锁止事件；实际轨迹跟随判据在批准REQ/DES中事前写定 | 日程原件可读；实际试验轨迹/程序映射及完整跟随能力 **缺失**。不把报告Part86速度容限挪为新软件门槛 |
| D5 能量/燃料站点 | contact F·v、轴端T·ω、燃油kg/s或电池DC、墙端AC分列；附件/传动/再生/充电损失唯一归属，化学/热缺项不得伪零 | 真实maps/规则及跨边界量链 **缺失**；architect定稿；模型/数据持有人核准 |
| D6 参考与误差 | 唯一原始reference列或报告字段、单位/调整状态/边界、采样对齐/统计量/物理尺度/绝对容差/测量不确定度；参照与仿真同量 | **缺失**；PM提出预登记，用户批准；不可看结果后改 |
| D7 标定/验证隔离 | 先划分train/validation原件/事件ID/哈希与用途，拟合目标/参数/范围和方法，冻结后只评价holdout；同EPA链相关性披露 | 当前未标定、未建立实车验证集，不能填“已分离”；PM与数据持有人登记，独立PM审核 |
| D8 可执行与完整记录 | 指定worktree有效binary/build provenance、唯一共享应用入口、exact argv/cwd/env、solver/step/seed/threads、完整raw CSV/manifest/hash、accepted/rejected/事件、execution/recording/quality分列，失败无Completed | synthetic生产记录存在；真实科学配置与循环/加速driver及可重算清单 **缺失**；implementer/runner交付 |

这些是前置数据/工程/批准要求，不是新增数值门槛。后续的所有参数缺项保持缺失，不选测试行、不写data/baseline，不把数字看起来合理当补齐。

## 4. 必需模型能力、SI与坐标/适用域

| 能力 | 真正车辆对比须具备 | 当前有界子集与残缺（L1–L5） |
|---|---|---|
| real cycle following | 时间驱动目标→驾驶/制动控制→真实动态车速；记录目标/实际轨迹与跟随差、事件和失败；程序phase/暖机匹配 | REQ-003只强制指定速度积分；dynamic有真实DP54推进，**缺循环控制/科学入口** |
| shift / gear path | 每挡实车挡比/主减速、正反效率、转速/转矩边界、升降挡图、锁止/耦合/断扭相位；后驱前轴驱动为0；试算不提交事件 | 当前固定挡、无真实挡位索引，不支持起停/换挡。旧演示8挡和前35%/后65%不得移入330i |
| idle / DFCO | 怠速量、低速分离/拖转、起步/停车/怠速燃油、发动机制动与显式DFCO规则/域/滞回；negative torque不自动等于fuel=0 | 燃油模块有显式怠速映射/DFCO分支能力，dynamic只高于怠速且接合；真实低速/规则数据 **缺失** |
| ICE maps | 同车型机械扭矩/功率二维工况图、单一BSFC或等价消耗图、温度/冷启动域、附件归属和双向传动效率；不同时叠加φ与BSFC | 合成机械/BSFC/DFCO存在，车型maps **缺失**；η_peak/φ先验不是消耗映射 |
| EV maps | 真实motor/inverter/battery效率/功率/热/SOC域、regen/brake分配、附件与充电链，DC与AC各站点一致积分；label调整另定 | REQ-003无这些能力；旧演示/assumed效率链不是本车验证路径 |
| 原子提交 / recording | 试算/拒绝不改变燃油、电量、质量、挡位或累计；接受只提交一次；完整终止与记录封存后才能Completed，失败/丢样明确诊断 | synthetic路径已有有限事务/记录能力；真实场景与scientific数据还需新批准路径，不绕合成导入拒绝 |

内部SI：t s、位置/作用点m、v m/s、m kg、角速度rad/s、转矩N·m、力N、功率W、能量J、油率kg/s、单位距离能量J/m、温度K、压力Pa；控制量/传动比无量纲。原始mph/lbf/lb/rpm/Wh/mi/MPG/g/kWh仅在adapter边界保存并用预登记定义转成SI，保存原值与转换表达式，**不换算未核准ETW或任何系数入库**。燃油kg转体积/mpg另须同燃料/温度密度和加仑定义，不借历史0.75kg/L填空。

右手世界/车体Z上，车体X前/Y左，body→world四元数[w,x,y,z]。道路阻力是车体X方向的被动载荷；contact、轴扭矩、重力、滚阻、空气阻力、附件和损失必须各有唯一拥有者，声明frame/作用点或轴线/参考点，只施一次；不可把轮端F·v与有滑移时的实际轴T·ω合并。空间作用点缺失的模型不宣称全空间有效。这里引用L2/L3/L6/L7，不新增物理模型。

真实域上下限目前 **缺失**，不得从synthetic夹具盒或第三方峰值抄来。当前dynamic只在显式正前向、固定挡接合且实际发动机轴速严格高于怠速、全地图和紧域交集内成立；whole UDDS/HWFET含零速端点（S12/S13），因此当前域不覆盖完整循环。纯R2从静止加速亦不能删去起步来适配该域。燃油固定质量不是已批准EPA质量方法；道路时变质量与已接受燃油扣减需另设计。

## 5. 候选路径与明确 NOT-RUNNABLE 清单

下表每行都是候选，**没有自动“取第一可用者”规则**。科学driver目前不存在/未批准时，命令栏明确缺失，不能将命令规划写成已实现。所有共用 D0/D2/D6/D7/D8 仍缺；逐行额外前置列出，不靠换参照绕过。

| 路径 / method候选 | reference精确列/字段、物理量与有效域 | 精确 unmet prerequisite / owner与关闭证据 | 命令能力 / 结论 |
|---|---|---|---|
| Q0 真实车辆轮端输入QA（REQ-003；非车辆验证） | 同一已核准场景的m_eq与A/B/C转录；输出E+/E− J、D m，只是机械积分；没有独立车辆参照列 | G01–G05/G09/G10未过：需官方事件/质量/系数角色/轮胎、许可、SI转录verify。researcher/architect/PM按G门关闭 | 现有形式`vehicle_cli --cycle-energy <trace> --road-load <SI A,B,C> --mass <m_eq>`；真实车辆输入 **NOT-RUNNABLE**。1kg诊断不属于这行放行 |
| ICE-R1（EVD-003 v0.2.1 R1） | 候选同事件热机未调整highway mpg；S3 AT38/AU38或AT41/AU41仅候选单元，**未批准选列/事件**；燃油积分经已核准密度/体积/里程边界才能得到同量 | BMW G01、ETW/TargetSet/轮胎/许可；2024 AT/AU未调整语义/暖机程序；真实跟随/8挡/锁止/怠速DFCO/机械+BSFC/附件/双向效率；D0–D8。architect/implementer补批准场景，用户/研究者补数据，PM冻结参照 | 科学循环油耗driver/argv **缺失**，现有dynamic无法读cycle；**NOT-RUNNABLE** |
| ICE-R1b（EVD-003 R1b） | S1 `/vehicle/comb08=29`或highway08=34仅为调整标签候选；必须在方法中选唯一标量与完整标签定义，不取代R1 | R1全部共用前置，另缺cold-start/热状态、全程序/分项及label调整/权重路径；EPA/用户给程序，architect/implementer给能力 | 标签油耗driver **缺失**；**NOT-RUNNABLE** |
| ICE-R2（EVD-003 R2） | 授权独立0–60/0–100等加速时序/时间字段；精确文件/列/起终点/统计量 **缺失**，单位转换后m/s、s；需匹配质量/轮胎/环境 | 真实动力图/传动/起步/换挡及匹配科学输入/记录；独立实测时序、条件/不确定度、time尺度/对齐及方法批准。用户/数据持有人→researcher/PM，architect/implementer交场景。**纯加速不额外强制BSFC或EPA事件**；不输出燃油结论 | 加速对照driver/argv **缺失**；合成固定挡从静止不可用；**NOT-RUNNABLE** |
| ICE-R3（EVD-003 R3 输入一致性） | 同行原单元/参数转录，不是独立验证；模型输入与自身比较没有独立reference | 仍缺G01/G04/G05/G09/G10与批准的转录/参数适配；PM/implementer另案核准。已完成原件核对不是已完成车型参数转录 | 真车转录driver **缺失**；**NOT-RUNNABLE**；永不单独生成整车误差卡 |
| EV-R1-DC（EVD-002试验能耗候选） | S4 p23 UDDS weighted DC Wh/mi / p25 HWFE average DC Wh/mi是**可见评论字段候选**；S3 AT3262:3263/AU仍MPG，不替代DC列 | G02/G03/G04/G05/G08/G09/G10；缺DC原始时序/phase权重/程序→日程映射/SOC修正/不确定度和完整电驱/再生/附件路径。不能直接跑一遍1369/765s对MCT评论平均值。用户/Tesla/EPA给原件，architect/implementer补路径，PM预选唯一reference | 同边界DC循环driver **缺失**；**NOT-RUNNABLE** |
| EV-R2-AC（EVD-002标签分项候选） | S2 `/vehicle/cityE`或`highwayE`原token；标签wall-AC边界S5/S10成立，但唯一分项reference未批准 | EV-R1共用身份/质量/道路负荷/轮胎/许可；另缺充电/EVSE/车载charger/附件和label调整、程序/积分窗口。D6能量尺度缺失；不可拿DC直接对AC | 同墙端AC标签driver **缺失**；**NOT-RUNNABLE** |
| EV-R3-COMB（EVD-002综合标签候选） | S2 `/vehicle/combE=25.4472`原token，S10显示25kWh/100mi；保留原/显示值而不替换；综合reference须事前唯一锁定 | EV-R2共用前置；另缺各程序配对/冷热/label权重与调整；不得自行0.55/0.45加权或因仅有综合值而换路线。EPA/architect/PM提供审批链 | 综合标签driver **缺失**；**NOT-RUNNABLE** |
| EV-V1/V2/V3（EVD-002 assumed效率链中心/角点/结构差） | 所需参照与前3EV路线同样须锁定；E+/E−来自同一积分、同一已核准A/B/C/m_eq，不能相互配错；仅条件计算记录 | G门/参考/尺度/方法均未批准；效率/regen/charger/附件先验不是实车maps，连续域联合包络未建立。PM/architect先独立复核方法与不确定度；不复制候选参数或按参照调整 | 批准计算driver **缺失**；**NOT-RUNNABLE**。带宽覆盖/宽度不能成为≤5%或全模型精度 |
| EV-V4（EVD-002反解先验相容） | 原始同边界E_ref,total J与同积分N=−E− J；完整附件区间/所有端点和负域原样保留；没有新reference列 | 仍缺批准参照总量、同事件输入/距离/边界与方法；先验相容不是独立验证或参数辨识，不能用ref反解后再验证ref。PM/独立reviewer判门 | 已批准反解driver **缺失**；**NOT-RUNNABLE**，不修订旧先验/失败 |
| D3 独立授权实测候选（另立方法，不复用EVD-004编号） | 实测文件/列/单位/时序/条件/许可/不确定度 **缺失**。L12 §2记2020 Dual Motor LR与US2024 RWD身份不同 | 需目标车独立授权测试；若另车另立目标/REQ/方法并批准，不搬用2020质量/传动/电机值填后驱基线。用户/数据持有人与PM关闭身份和数据门 | 目标模型/driver与授权数据 **缺失**；**NOT-RUNNABLE** |
| B-Chrono（DES-009） | 约束诊断/科学共享后端与匹配实车数据；E90 standalone smoke不是330i reference | L6 §1/§3/§7/§8：第一张有效纵向卡+lead确认、新编号REQ/工程批准、共享应用/诊断/记录、真实参数/约束定义及独立review **缺失**。lead/requirements/architect/implementer/runner分工 | 未来F1 driver当前不存在；**NOT-RUNNABLE**，不能靠本草案触发应用实现 |
| B-CFD / AeroMap（DES-009） | 授权标准外流reference、稳定窗口、三级同族网格关键系数/域；cavity不产validated整车图 | 新REQ/批准、几何许可/参考数据/稳定性及尺度、升级runner资源/失败契约、三个完整载荷研究、图转换与quality绑定 **缺失**。用户数据、architect设计、implementer/runner执行、PM卡 | 旧runner可做有界工程，F2科学证据driver不存在；**NOT-RUNNABLE**科学路径，不放宽≤2%或M5门 |

## 6. 误差、物理尺度与标定/验证分离（尚未批准）

仅当某路径所有前置关闭后，事前方法才可使用现行 `err=abs(y_sim−y_ref)/max(abs(y_ref),S_y)`；同一单位、相同边界，按批准时间轴与统计方式计算。整车主要标量门仍≤5%，没有本轮数值结果。波形/相位/测量不确定度分别报告，不用单标量覆盖全域。

| 路线 | y_sim / y_ref定义需要锁定 | 物理尺度、对齐/统计量目前 |
|---|---|---|
| ICE-R1/R1b | 积分燃油kg与同试验密度/体积、里程→mpg或已批准SI消费标量，参照同步转换同量；不能比较轮端J与mpg | S_fuel **缺失 / 未批准**；旧10mpg仅历史候选，未写测试；全窗口/预热/phase/统计量缺失 |
| ICE-R2 | 同一批准起终点的elapsed time s，与授权时序计算同事件 | S_time s **缺失**；时间插值/采样/起终点/误差统计缺失；不事后省略起步/换挡 |
| EV-R1-DC | 同事件/phase的net DC J/m（是否net及SOC补偿由批准原件明确），与同量参考 | S_DC J/m **缺失**；phase权重/时序/积分窗口未锁定 |
| EV-R2-AC / R3-COMB | 完整程序/充电/调整链的wall-AC J/m与锁定label参考同量，保留原单位表达 | S_AC J/m **缺失**；旧0.15kWh/mi仅EVD-002候选；不转换它当已批准尺度 |
| Q0/R3转录、周期显示、V4相容 | 不是整车独立reference与y_sim | 不借数学1e-10、整车5%、收敛1%或诊断尺度充当车辆门槛 |

拟合前必须登记train/validation事件/文件ID及SHA，参数和目标函数、来源/范围、数据使用历史与访问权限。路阻/质量若来自EPA输入，mpg/DC/label来自同EPA测试链，要披露相关性；不同列/文件不自动证明独立。任何用于拟合BSFC、φ、效率、怠速、DFCO、换挡、质量/道路负荷或用参照挑输入的数据，不再作该结果的独立holdout。冻结参数、method内容与版本后，保留失败和域外结果；新数据/方法只能开启新登记，不追溯升级旧运行。当前无实车train或holdout划分，也无标定结果；不宣称已经完成隔离。

## 7. 关闭阻塞后的可执行交接（本轮不执行）

1. 用户/授权数据持有人取得G01–G10和路线特有原件，researcher保存字节/定位，PM形成逐字段许可/identity清单；不能选数值有利的事件。
2. requirements-analyst在可得事实内编号REQ，architect写定跟随/换挡/低速耦合/站点/域/质量与失败契约，取得有限工程批准；唯一implementer实现科学输入与相应共享driver，保持缺图不可用。
3. runner对**批准真实场景**捕获binary/build identity、exact argv/cwd/env、stdout/stderr/exit、完整时序/清单/失败/重放与所需收敛原件；其他家族simulation-reviewer审实际diff/status及场景证据。现有synthetic截图/CTest不替代这一步。
4. 用户批准事前reference/尺度/对齐/统计/分离及method version/hash，PM确认所有该route门关闭后才运行对比；独立PM据原件出三档之一的正式卡，lead按原流程落科学状态。作者自查不是两道独立结论。

真实driver未知时不列伪CLI，待编号实现后将**实际存在命令**写入新的已批准版本。一次命令成功而原件缺失/空白或记录不完整不能算完成；质量失败可与execution completed并存，不改成科学成功。

## 8. 本轮文档与证据交付

只新增EPA-SOURCE-003和本稿；执行器要求的审计产物在`.omo/evidence/twin-validation-pm-p0-3-p0-4/`（不入参数、不改科学状态）。本轮原件/hash/循环复算命令：

```powershell
& ./.omo/evidence/twin-validation-pm-p0-3-p0-4/verify-inputs.ps1
# success: 四原件哈希/全表与PDF、两循环exact Fraction、两GIF/PNG零差、五历史拒绝字节一致；exit 0
# 仅文档/原件检查，不调用vehicle_cli

git diff --check
# 新增未跟踪稿还须逐份 git diff --no-index --check -- <owned-empty-file> <draft>
```

证据场景、exact invocation、二元观察、非空artifact路径、实际exit与自有scratch清理实录见`receipt.md`；最终完整内容和SHA另留审计副本。方法最终批准、数据门、模型/driver、车辆对比与独立把关都未完成，不能被文档PASS覆盖。原D:未编辑；没有编译/CTest/车辆CLI、委派、提交、推送、合并、外发或停机。文档任务跳过实现/构建/最终独立科学把关并明确保留“未经独立复核”。
