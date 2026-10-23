# R5 / REQ-039.5 实现交接

产品已提交，等待 root committed CLI QA / fresh scoped review；未 push，未进行科学或跨家族验收。

## 身份、范围与源码绑定

- base：`4b647e26548555fb88c2394dfa54e30fdd9c7002`
- candidate：`79275ea9a819e598edafbdeed593521316538438`
- tree：`6f217a7adbc278e470d9c5cc923d6d52b5a0a823`
- commit：`feat(study): evaluate explicit engineering targets`
- 仅5文件，453 additions / 3 deletions：`tools/design_study/targets.py`、`target_types.py`、
  `cli.py`、`README.md`、`tests/design_study/test_targets.py`。
- 全部产品文件最终 SHA256、native/build receipt及关键证据 hash 见
  `.omo/evidence/prototype-product-ten-rounds-20261023/r5/source-hashes.json`。
  最终源码 hash 在 targeted/full suite前、最终CLI后及commit后完全一致；没有测试后产品编辑。
  Git文本行尾归一化与实测工作树字节hash分开解释，不以本Python commit冒充native编译身份。

没有C++/CMake、模型、科学门槛、R4历史证据或ledger改动。root notepad和用户EVD-030保留未暂存；
root的R5 QA输入/intent及plan/progress不属于本提交。未委派nested agent，未安装依赖或清理其他人的scratch。

## API 与精确定义

`targets.evaluate_study(root: Path) -> target_types.Evaluation` 为归档信任入口：纯读当前冻结
definition，再通过R4 inspect_study重新校验实际原件；不接受cached index参数，不读取旧绝对
source/build/solver路径，不调用solver，不写索引/目标文件，不修改CSV/manifest/execution。
返回 `longitudinal-design-evaluation-1`，绑定definition/execution Artifact及fresh index字节SHA256。

`target_types.py` 的 frozen/slots snapshots包括TargetResult、Feasibility、CaseEvaluation、
CandidateEvaluation和Evaluation。纯判定helpers `evaluate_case` / `summarize_candidate` 消费
已校验typed records，用于内部组合与单测；它们不是绕过archive验证的CLI输入入口。

每个TargetResult保留原Target声明、固定reduction、四态status、完整Metric evidence、
machine reason_code和解释reason。evidence包含case/native column/SI unit/value/state/row/
end_time/frame/CSV hash；外层CaseEvaluation保留case/candidate/scenario、CSV/manifest Artifact、
record_status与execution_status。完整性、数值复现、科学状态独立：record_integrity_complete /
execution_status / numerical_reproduction / scientific_validation分列，后两项不因目标pass提升。
当前R4索引的not_checked原样保留，即使树里有旧replay目录，也不暗中推断已复现。

目标只能引用事前定义的注册metric，单位精确匹配，比较符为包含等号的>=或<=；不转换单位、
不加epsilon、不改阈值。named metric在schema1中固定记录内reduction：final_*是last_sample，
peak_*是sample_maximum，每个结果显式展开该方法并核对Metric evidence.method。
不增加用户可选reduction字段，不根据结果选择聚合方式。

逐candidate×scenario仅评估该Target.scenario_ids引用的目标，没有跨工况均值、最差数值或
其他隐式numeric reduction。工况未被引用的目标不产生结果，不伪装成能力inapplicable。

- pass / fail：该例记录complete且execution completed、指标available，直接比较得到。
- unknown：缺失/部分/无效/失败记录或无完整指标。真实前缀值可保留在evidence，但不能用于通过。
- inapplicable：完整有效记录中的真实能力不提供；例如extended EV的engine_K。保留R4能力理由，
  不用缺记录或任意异常来假造该状态。

逐例feasibility只有在至少一个required声明、记录完整有效且所有required都pass时为true。
required fail/unknown/inapplicable均infeasible/false；optional结果保留，但不推翻同一完整记录
已经通过的required约束。无目标或optional-only为not_assessed/false，reason_code=no_required_targets。
绝不通过all([])获得可行结论。Evaluation声明数及declaration_status区分no_targets/optional_only/required_targets。

root明确批准的候选汇总口径：scenario_ids/case_ids列出该候选全部声明工况；所有逐例feasible
才称全工况feasible。有已评估失败则infeasible；没有已评估失败但某工况无required则not_assessed。
即使其他工况全部required pass，也不能声称全工况可行。R6应使用其比较工况的逐例feasibility，
不能将此保守全场景汇总误用为全局candidate过滤器。没有额外可选聚合模式。

## CLI、预算与退出码

`C:/Python312/python.exe -m tools.design_study evaluate --study DIR`

stdout为完整JSON，限16MiB；沿用R4的定义256KiB、metadata16MiB、manifest1MiB、CSV/行数和
冻结disk预算。evaluate使用0次native调用，不消费run/replay预留，不改变durable marker/receipt。
输出binding是只读snapshot，不新增封存文件；后续报告/研究包消费者仍需重新验证原件。

- exit0：所有候选在明确的全工况集合上可行，仅是声明工程目标的结果，不是科学验收。
- exit1：混合可行/不可行，或任一required非pass、无required/not_assessed；仍输出所有逐项结果。
  target fail不是native求解失败。未被输入适配器归类的文件I/O失败也exit1。
- exit2：准入、单位、身份、预算或input_io错误，结构化stderr。缺失definition明确给实际路径，
  不再仅给path="$"。help退出0，不要求solver。

重复evaluate没有额外求解、重写或自动补目标。运行后改target改变study身份，已有execution不再
匹配会拒绝。工程练习threshold不是PRD/ACC科学门槛、实车保证、制造可行性或全局最优声明。

## RED / GREEN 与验证证据

证据根为 `.omo/evidence/prototype-product-ten-rounds-20261023/r5/`，完整命令/原始输出/exit
保存在JSON，不在报告复制长日志。

- `target-red.json`：11项因四态模块尚不存在而明确失败。随后核心判定GREEN。
- `first-green-oracle-error.json`：两条错误测试预期的保留记录，不是产品失败或新增回归捕获。
  native legacy uphill实际末速度为0.02362914008530349 / 0.029173494094051025，都通过原冻结
  0.01目标；纠正CLI预期为exit0。工况一过一败的纯判定练习明确使用0.03（不写回真实已执行定义）。
- `target-green.json`：初始12项通过。后续覆盖15项：精确边界比较、fail、partial/missing/invalid/
  failed/未知指标、EV能力inapplicable、required非pass、无目标/optional-only、optional fail不否决
  required pass、固定reduction/lineage、工况独立、保守candidate汇总、cache不能绕过当前CSV、
  只读、事后target编辑与单位拒绝、CLI混合结果、实际输入路径诊断。
- `cli-path-red.json`：新CLI缺失definition原来只报path="$"的独立RED，修正仅evaluate分支的
  input_path映射。之前83项候选的 `verification.json` 原样保留，不能代替最终候选验证。
- `final-verification.json`：最终同字节候选执行
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_targets.py -v`
  **15/15，3.853s，exit0**；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v`
  **84/84，29.486s，exit0**。
- 同文件：`C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` exit0；
  `C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study`
  exit0 / 36文件。新增判定、类型、测试模块均低于200 pure LOC；CLI沿用原有结构，不做无关重构。
- `final-cli.json`：最终源码hash绑定的实际evaluate happy0 / missing1 / bad2 / help0，bad给出实际
  missing definition路径；这组发生在全部最终代码/文档编辑之后，commit没有后续产品变更。

TDD使关键判定与诊断先RED再GREEN；programming规则落实为typed frozen snapshots、穷举指标状态/
比较符、复用R4可信解析及stdlib-only。SI技能约束为精确同单位比较，没有引入新物理公式或转换。

## 实际 native / 只读正负例（与纯判定单测分开）

独立 `implementer-target-definition.json` 和 `implementer-qa-intent.json` 在run前落盘。
输入SHA256 `68c007407823aa3359d6a8710fca77580dbfe75f75d16e4d35363e7d28c814f7`；
study identity `a1ecbe6792df04300ea4e9c54d337ad5ae00a9a0ade565073d0b4b52450ff032`。
从R4已支持的extended EV coast输入只改id/title和练习目标，物理配置不变：2候选×flat/uphill4例。
目标事前标明assumed practice：required final speed>=0 m/s；optional peak speed>=1000 m/s故意
不可能；optional engine temperature<=400 K用于真实EV能力inapplicability。不是科学验收阈值。

`implementer-native-run.json` 为真实run exit0 / 4 invocations，输出位于含空格中文的
`r5/studies/implementer EV 目标`。所有4例产CSV/manifest并completed。使用未变native baseline：
source `64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`、tree `a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`，
binary SHA256 `a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`；build receipt
SHA256 `d491d1a92b2de5a861fa1d5d4d90ae8256de9b5ed5e2231e80999c91e13738f6`。
未新增native build或重跑CTest；本轮是Python目标消费，不携带R4通过作为本轮新验证。

最终实际evaluate四例均为 `[pass, fail, inapplicable]` 且逐例/两个候选均可行、exit0。
这证明optional的fail与真实EV缺引擎能力不会推翻已完整通过的required目标；也不伪造engine温度。
原始required-inapplicable非可行的直接测试使用完整真实EV字节夹具，不用fake异常作能力理由。

负例为独立owned copy `implementer missing output`，仅将首例CSV改名为result.csv.omitted保留，
没有删除原研究或修改其targets/execution。实际evaluate exit1：首例三个unknown、required不通过，
其candidate false，另candidate仍true，明确混合 `[false,true]`，不将全研究失败扩散为虚假零值。

`implementer-readonly-snapshots.json` 和 `final-cleanup-and-budget-utf8.json`：正/负两个研究树各29
文件及目录列表在所有evaluate前后完全一致，4个真实native child全部reaped=true。
run调用4、replay仍剩4次/40s，没有replays目录；evaluate未产生求解或清理活动。
新建研究/evidence故意保留，临时测试目录由TemporaryDirectory清理，没有删除历史scratch。
首次只读检查器用Windows默认GBK读含中文JSON失败，原日志 `final-cleanup-and-budget.json` 保留；
明确指定UTF8后检查通过，只修检查命令，未改变产品。

root事先准备的独立R5 QA定义/intent未执行、未改写、未作为本席通过证据，留给root在commit后执行。

## 限制与停止条件

没有实现阻塞。缺真实用户目标/科学验证数据；练习阈值仅是assumed教学输入。scientific_validation
仍unvalidated，跨家族gate仍未经独立复核，旧native StepExhaustion未诊断或修复。
本轮不实现前沿、敏感度、report/bundle，不重新认证旧构建供应链，不提供hostile-process sandbox。
最大200例/64目标的native压力或16MiB最大输出场景未实跑；有界输入/输出拒绝合同保留。
未安装或运行不可用的basedpyright / JSON LSP。root后续做committed真实QA与fresh scoped review；
本席未自行派reviewer、未push。产品、报告和源hash已交付，停止编辑。
