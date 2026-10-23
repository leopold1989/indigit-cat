# R6 / REQ-039.6 实现交接

产品已提交，未push；等待root committed CLI QA及fresh scoped review。此报告不继承R5 verdict，
科学状态仍unvalidated，跨家族gate仍未经独立复核。

## 身份与范围

- base：`2073e795a71b8aa7a63e7ce016fc2cef4c229c5a`
- candidate：`854ee422b494016b048168f330650538bef45293`
- tree：`82fbb2b424be8b7b5cca6753fdf3fb5891d2a938`
- commit：`feat(study): compare feasible design tradeoffs`
- 仅5文件，532 additions / 7 deletions：`tools/design_study/comparison.py`、
  `comparison_types.py`、`cli.py`、`README.md`、`tests/design_study/test_comparison.py`。

`comparison_types.py` 是直接必要的frozen/slots类型助手。无C++/CMake/模型或科学门槛变更；
root notepad、plan/progress、独立QA输入和用户EVD-030未暂存，历史R3–R5原件与ledger未改。
没有nested agent、安装依赖、删除历史scratch或push。提交后立即停止产品编辑，只生成本报告和证据。

证据根：`.omo/evidence/prototype-product-ten-rounds-20261023/r6/`。
`source-hashes.json` 绑定全部5项最终工作树源码、native binary/build receipt及16份本席证据。
测试前、最终CLI后、commit后产品hash完全一致；Git行尾归一化与实测字节hash分开，不把
Python提交冒充原生编译身份。完整argv、UTC、原始stdout/stderr/exit在各verification JSON，
本报告不复制长日志。

## API、快照与判定合同

`comparison.compare_study(root: Path) -> comparison_types.Comparison` 为归档信任入口：加载
当前冻结definition，调用一次R4 inspect_study，然后对同一批CaseRecord调用R5 evaluate_case。
objective证据直接取同一记录完整注册表，不要求objective也是target。没有两次inspection
拼接、cached feasibility/front或caller-edited index入口。前后核对definition身份/字节；
输出`longitudinal-design-comparison-1`，绑定definition/plan/execution Artifact和fresh index SHA256。

`compare_points(scope, objectives, points)` 是内部可信typed-record组合/单测入口，不是外部
归档导入接口。ComparisonScope/Point/Entry/ScenarioComparison/Comparison均不可变。
ComparisonEntry保留case/candidate/scenario、模型/动力/CSV身份、实际终点、执行/记录状态、
CSV/manifest Artifact、逐例Feasibility、每个objective完整Metric、disposition、reasons及dominated_by。
方向声明在顶层objectives冻结，Metric展开SI unit、column、fixed reduction、frame、row和CSVhash。

每个声明group×scenario独立计算，不将R5全场景candidate aggregate误作全局过滤器。
该工况required非pass、没有required/not_assessed、记录不完整/执行失败均排除。
objective缺失、unknown/partial/inapplicable、无有限值均排除，无零哨兵或默认成功。
非可行候选及未知objective仍保留实际证据与逐项原因；dominated点保留全部严格支配它的case ID。

各点先独立按冻结registry校验unit、column、reduction、frame及case/CSVhash/row/endpoint
lineage，不任意用第一个候选作语义标准。legacy work与extended delivered wheel work分属
不同能力/机械边界，不换名互比，不称燃油/电能。剩余合格点统一核对model、powertrain、
model_version、csv_schema、scenario_id、actual_endpoint_s及objective_semantics。
若存在多个不兼容fingerprint，整组incompatible/空front；输出全部differing字段，每个原本
合格点有incompatible_group原因，不选择隐含cohort。不同实际终点不加epsilon或时长归一化。

严格有限Pareto dominance：所有objective不劣且至少一个严格更好，按minimize/maximize
直接比较binary64有限值。无加权、容差、隐式偏好或tie-break；完全同向量均保留。
group/scenario/case ID稳定排序，frontier/domination ID也稳定。单个合格点可为有限集合front，
不解释为优越性或全局最优。sample_maximum只是记录样本最大值。

逐组状态明确区分compared、empty、no_objectives、no_feasible_candidates、
no_comparable_candidates、incompatible，带reason；非compared的front为空。
顶层无组为no_groups，无objective为no_objectives，其余所有组/工况均compared才是compared，
否则not_compared。科学/数值复现/完整性/独立复核分列保留，不由前沿成员资格升级。

## CLI与资源

`PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m tools.design_study compare --study DIR`

compare纯读、不调用solver、不封存文件、不改CSV/manifest/execution/index/ledger、不消费
run/replay预留。沿用definition256KiB、metadata16MiB、manifest1MiB和冻结磁盘/CSV预算，
stdout完整JSON最多16MiB，超出拒绝成功输出。

- exit0：全部声明group/scenario均有合格有限front；允许明确excluded或dominated的点。
- exit1：部分成功、空front、无组、无objective或实际输出I/O失败；比较结果仍完整输出。
- exit2：准入/身份/预算或input_io错误，结构化stderr，缺definition给实际文件路径。
- help exit0，不要求solver或存在研究树。

README已说明上述状态、兼容性策略、退出码和能力边界，并修正旧段落“只支持5个未来指标”的
过时描述，引用现行10项共享registry。没有增加aggregation/cohort选择模式。

## RED / GREEN与最终验证

- `comparison-red.json`：11项因实现缺失明确失败，先RED再实现。
- `comparison-green.json`：初始11项通过。
- `empty-groups-red.json`：扩展14项时no_groups原来只给not_compared的单独RED；修正显式状态。
- `final-verification.json`：同最终字节执行
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_comparison.py -v`
  **14/14，3.871s，exit0**；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v`
  **98/98，33.131s，exit0**。
- 同文件：`C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` exit0；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study`
  exit0，39文件无违反。
- `final-cli.json`：最终源码hash绑定的真实happy0、全非可行空front1、bad input2、help0。
  `git diff --cached --check`在测试前及提交前均通过；最终commit只含5个指定产品文件。

手选五点(MAX speed/MIN work)：a(10,5)、b(8,6)、c(12,8)、d(10,5)、e(9,9)，
预期front=a/c/d，b被a/d支配，e被a/c/d支配。排列不改变结果，精确并列保留。
其他测试覆盖全不可行/无required、未知/partial/能力不适用/None/NaN/Inf/缺指标、
unit/reduction/frame/column/hash/row/endpoint、不同模型/CSV/powertrain/终点整组拒绝、
scenario隔离、失败记录、无objective/empty/no groups、非target机械objective、
逐例可行但全工况aggregate false、当前CSV缺失不能被伪cached front绕过、只读、
事后objective编辑和inspection后definition字节变化拒绝，以及CLI正负路径。
少量mock仅用于无组组合与真实inspection后单变量字节变动，不将其计为native支持证据。

TDD固定了先失败的行为；programming技能约束落实为stdlib-only、typed frozen快照及方向
穷举。SI/数值技能约束为精确单位/有限值/机械含义隔离，本轮没有新物理公式或求解器改动。

## 独立native证据（不与手选点算术混为一类）

`implementer-qa-intent.json`和两份definition均在run前冻结，`implementer-frozen-inputs.json`
保留输入SHA、study identity和计划调用。源于已支持R5 extended EV coast，仅换study身份、
练习targets/objectives；物理配置不变：初速10m/s、throttle/brake0、duration0.0003s、
step0.0001s、mass1600/1400kg；主研究flat/uphill4例。全部参数与阈值为assumed练习，非科学门槛。

- 主输入SHA `a649fea368a7026cf86982fdd665887ff2b32f29967369464e1d6a43f03501f8`；
  identity `c9dd63e0bdbe1ba83025df28f3a430dd407b9b9b8023ffffff68c89751c8b2ef`。
  required speed>=0；objective MAX final_speed / MIN delivered_wheel_work，后者不是target。
- 独立失败输入SHA `aff74e628c5f3fc790cb9b1b5ab6c09f745671deef8d64a9c44159dd6abd189b`；
  identity `6eea6cfba1c719dc6389130d56f0d4ae2f844e426e76dd542d10fc9eda74aa59`。
  flat2例，required speed>=1000故意不可能，objectives不变；预算在run前改为2例/4预留/40s。

首次调用因自有studies父目录不存在而output_io/exit1，日志`implementer-native-run.json`
原样保留；没有启动solver。创建该owned父目录后，`implementer-native-run-after-parent.json`
记录主研究4次调用completed/exit0；`implementer-native-failure-study.json`记录2次completed/exit0。
这次失败是执行准备错误，不是新增产品回归捕获。没有重试既有研究路径或更改冻结输入。

真实run完整argv（包括受信PATH前缀）、stdout/UTC保存在上述JSON，输出为r6/studies/
`implementer EV comparison`与`implementer no feasible`。native source仍是
`64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，tree
`a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`；binary SHA256
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`，build receipt SHA256
`d491d1a92b2de5a861fa1d5d4d90ae8256de9b5ed5e2231e80999c91e13738f6`。
没有重新编译或重复宽泛CTest；本轮真实6次native调用仅用于新Python比较链路。

`implementer-compare.json` / `implementer-empty-front.json`分别exit0/1。
主研究flat base/light末速度9.99999122944659 / 9.999990184261156 m/s，
uphill为9.999844502495195 / 9.99984348406634 m/s，两个工况base均front、light均dominated。
wheel work所有点都是0J，因此这是真实记录/lineage支持，**不是观测到双objective tradeoff**；
跨越权衡和精确并列由独立手选算术测试证明，不靠修改coast物理来造结果。
失败研究原生计算完整，但所有required失败，两个候选excluded，no_feasible_candidates/空front。
target不通过与native求解失败明确分开。

`implementer-native-oracle.json`直接读取真实CSV最后数据行，独立核对值、row、endpoint、
CSV SHA与预期front；未调用产品dominance作为oracle。全部6个child reaped=true。
`implementer-readonly-snapshots.json`及`final-cleanup-and-budget.json`记录两研究树文件/目录
hash在全部compare前后完全一致，主研究replay仍4次/40s、失败研究仍2次/20s；没有replays目录。
owned研究和证据故意保留，临时单测目录由TemporaryDirectory清理，无历史目录删除。
root的独立R6六例QA尚待root执行，未触碰或当成本席通过证据。

## 限制和停止条件

没有实现阻塞。有限采样/假设教学输入不证明全局最优、制造可行性或实车表现；缺真实用户目标、
独立验证数据和跨家族gate。原extended加速StepExhaustion原因仍未建立/未修复，coast支持
不冒充该失败的修复。numerical_reproduction维持not_checked，science为unvalidated。
最大200例×20比较组/16MiB输出压力未实跑；明确有界拒绝保留，但不声称最大规模负载认证。
没有基于任意伪造typed对象的安全承诺，也不证明整套未签名归档的外部真实性。
未安装或运行不可用的basedpyright/JSON LSP；无新依赖或安全扫描声明。
不实现R7敏感度/R8报告/R9包或额外aggregation模式。root接手committed QA及fresh review；
本席产品已提交、报告与hash交付，停止编辑。
