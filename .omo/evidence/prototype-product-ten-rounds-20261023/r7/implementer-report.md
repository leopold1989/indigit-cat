# R7 / REQ-039.7 实现交接

产品已提交、未push；已停止产品编辑，等待root committed QA与fresh scoped review。
科学状态仍unvalidated，跨家族gate仍未经独立复核，不继承R6 verdict。

## 身份、范围与证据绑定

- base：`7a1b458a34bdca8f9358cf0ed8aad65f35e4b5c7`
- candidate：`f0ad9d4c0c6a9fa8acc10f382a5d7205c1b73496`
- tree：`6c0e16f09826fac999a8da6b9f637b7183647d74`
- commit：`feat(study): analyze controlled parameter sensitivity`
- 14文件，1224 additions / 5 deletions：6个`sensitivity*.py`模块、definition/schema/planning、
  CLI/README、2个敏感度测试模块和`tests/design_study/fixtures/sensitivity.json`。

模块分别负责冻结类型、严格声明/单因素验证、sample/差分、matched-family排序、纯组合与当前
归档入口；拆分保持编程规则的文件边界，没有通用框架或新依赖。root notepad/状态/plan/progress、
root独立QA输入与用户EVD-030未暂存；C++/CMake/科学门槛及历史R3–R6原件/ledger未变。
无nested agent、安装、push或历史scratch删除。提交后仅生成报告/hash，未再编辑产品。

证据根`.omo/evidence/prototype-product-ten-rounds-20261023/r7/`；`source-hashes.json`包含14项
最终产品工作树字节SHA256、native/build receipt和15份本席证据，绑定candidate/tree。
测试前、最终CLI后和commit后14项hash相同；Git文本行尾归一化与实测字节hash分开。
各JSON保留完整命令、原始输出/退出码及最终验证UTC，本报告不复制长日志。

## 冻结输入、计划与兼容

可选顶层`sensitivities`每项恰含id/group_id/parameter/metric/baseline_level/levels/families；
family恰含id和`candidates:{level:candidateID}`。root冻结输入采用的syntax没有改变。
声明、level、family ID唯一；level至少2项且含显式baseline，family完整映射全部levels，
组内候选恰覆盖一次。拒绝未知/重复/缺失/额外映射和字段，parameter须为组内声明的已支持变量，
metric用完整既有registry。最多20声明、每数组最多20项，映射总量仍受最多20候选/组约束。

`StudyDefinition.sensitivities`是默认空tuple；缺输入字段时不修改raw对象、不注入canonical键。
旧study/case/plan身份不变：回归保留旧canonical原文结构，且按R1历史证据literal pin核对
four_cases study `b44e635919711f049b94d76b9fb1fb224a26a18781728dc46e2269ebeab0b0b2`
及4个case ID。新声明参与study identity；显式空数组仍是不同的输入内容，不会删除该键。

关系冻结在definition里，既有plan仍列完整candidate×scenario case/options/预算并绑定definition；
不向历史plan注入新空字段。`make_plan`在实际scenario展开后逐family比较各level与其显式
baseline，只有selected parameter可以变化。不同family允许自己的冻结设计差异。
baseline参数向量不是已运行的基准候选；不按数组位置、标签或中间数值猜基准。
共享level仅表示匹配关系，不暗示各family的参数值或扰动幅度相同。
零actual perturbation可以冻结/执行，但保留dx=0，不能产生可信差商。
所有点本来就在有限计划中逐例执行并计入既有run/replay预算，没有额外敏感度调用。
现有四模板未改，仍无敏感度声明；完整assumed教学定义作为新fixture提供。

## API与输出

`sensitivity_study(root, SensitivitySelection(group_id,parameter,metric,declaration_id=None))`
返回`sensitivity_types.SensitivityReport`。选择必须恰匹配一个事前声明；多个匹配需用CLI
`--declaration ID`选择已有声明，不能在运行后创建关系。缺匹配/歧义是结构化准入错误。

归档入口加载当前definition、一个fresh R4索引，在同一CaseRecord对象上取得R5可行性和全部
指标；按同一定义重建实际options，核对定义身份和分析末端definition字节。输出
`longitudinal-design-sensitivity-1`绑定definition/plan/execution Artifact、index SHA256和
全部冻结objectives。没有cached响应/判定输入，不读旧绝对构建路径，不改任何归档文件。
`analyze_sensitivity`/`local_response`是内部可信typed组合/算术入口，不是外部归档导入接口。

`report.analysis.declaration`保留原映射；`.scenarios[]`分别包含samples、responses、ranking、
fronts和frontier_state。每sample保留family/level/candidate/case、实际parameter_value/unit、
CSV/manifest、完整Metric、模型/schema/frame/末端兼容身份、执行/记录状态和同一记录的R5
feasibility。每response包含显式baseline与point的全部证据，而不是仅给一个无来源斜率。

局部算术为dx=x-x0、dy=y-y0、quotient=dy/dx，单位如`(m/s)/(kg)`。没有百分比或relative
change；零参考不需要人为分母。零扰动、失败/缺失/partial/能力不提供记录或语义/终点不兼容
时state=unavailable、quotient=null且给原因。完整但required失败的记录仍可显示局部响应，
不称可行设计。即使输入有限，dx/dy或差商非有限仍用null与nonfinite_*明确记录，不输出
Infinity、裁剪值、epsilon分母或默认成功。这是相对已测基准的binary64有限差商，不是解析导数、
误差界、概率分布或范围端点的严格性能上下界。

ranking方向只取selected metric的冻结objective；少于两个family、缺方向、匹配不完整、
所需点不完整/不可行或跨level metric/实际终点不兼容时undetermined。本轮固定采用完整匹配
可行样本的保守排序口径，没有可选aggregation/cohort模式，也不静默丢掉某个缺失family。
逐family pair列各level的a_better/b_better/tie/undetermined。出现相反严格次序才是reversal；
全并列tied；并列与单向严格序转换为tie_changed；相同严格序unchanged。多pair优先保留
undetermined，其次reversal/tie_changed，再区分全tied与unchanged。非单调单曲线或不同
scenario相反次序不证明家族翻转，各scenario独立。

每level用R6全部冻结objectives和真实R5 feasibility计算front，保留R6兼容性/excluded理由。
再把case ID映射回family ID比较成员集合，避免仅因level candidate ID不同便称前沿改变。
完整兼容证据下frontier_state为changed/unchanged，否则undetermined；各level原R6结果仍保留。
numerical_robustness始终undetermined；exact记录次序/并列不等于数值或物理鲁棒性，native
replay的1e-6从未用作解误差/敏感度噪声阈值。完整性、执行、数值复现、科学/独立复核分列保留。

## CLI、预算与退出码

`PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m tools.design_study sensitivity --study DIR --group designs --parameter mass-kg --metric final_speed_mps`

纯读分析0次native调用，不封存、不改CSV/manifest/execution/index/ledger。沿用definition
256KiB、metadata16MiB、manifest1MiB、CSV与冻结研究磁盘预算；stdout完整JSON最多16MiB。
全部局部响应可用、ranking/front可判定为analysis.state=analyzed/exit0；没有翻转也可成功。
任一差商不可用或ranking/front不可判定为undetermined/exit1，仍输出完整证据。准入/身份/
预算/input_io退出2，未归类实际I/O退出1，help退出0。缺definition给实际文件路径。

## RED/GREEN与最终验证

- `sensitivity-red.json`：初始14项，2 failures / 11 errors / 1 pass，原因是新声明未知、旧类型
  没有字段及尚无法到达后续分析；它是缺功能RED，不宣称当时已观测到数值求解故障。
- 声明实现后6项通过；`sensitivity-green-initial.json`记录14项通过。
- `tie-cli-red.json`：两个具体RED：新CLI/help缺失；tie到strict转换仍被误称unchanged。
  增加CLI与tie_changed，随后扩展的19项全部通过（`sensitivity-green-expanded.json`）。
- `final-verification.json`最终同字节执行
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_sensitivity*.py' -v`
  **19/19，2.664s，exit0**；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v`
  **117/117，37.749s，exit0**。
- 同文件：`C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` exit0；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study`
  exit0 / 47文件无违反。初始unused import诊断已在最终验证前移除，无抑制。
- `final-cli.json`绑定最终14项source hash：真实happy0、缺CSV1、事后改baseline_level2、
  缺definition2、help0。`git diff --cached --check`在测试前与提交前均通过。

手构oracle：maximize时low A10/B9、baseline A9/B10、high A8/B11，必须报reversal，
family前沿从A变B。手选值通过纯typed组合测试，不冒充原生CSV输出。测试还覆盖不同实际delta/
单位/lineage、旧canonical与case pins、重复/未知/不完整映射、单因素不变量、域/预算、
零扰动、失败/partial/缺指标、1e-320非零分母导致商溢出、有限输入/输出相减溢出、零参考、
精确tie/tie_changed、缺方向、终点不兼容、非目标metric、非可行记录与局部响应分离、
跨工况不误报翻转、非单调单曲线不误报翻转，以及唯一冻结声明选择/歧义和CLI诊断。
programming/TDD技能用于先RED后实现和有界typed分层；SI/数值技能用于有限量纲算术与
不可判定边界，没有新物理公式、数值噪声门槛或第三方依赖。

## 实际native证据、只读与清理

`implementer-sensitivity-definition.json`和`implementer-qa-intent.json`在run前冻结；输入SHA256
`f25eb8e474accadca427a40c312514f99d734955df6aca40468e371ef53e521f`，study identity
`2ff477a199d2d2a41924eab39f1c78b81cc9f09347447dcfd20f2a1ee1d80f28`。
`implementer-frozen-inputs.json`列6个实际case ID、family×level候选映射和质量。
独立于root legacy coast QA，本席沿用已支持extended EV coast工况，flat、初速10m/s、
throttle/brake0、duration0.0003s、step0.0001s。A drag0.65m²、质量1400/1600/1800kg；
B drag0.55m²、质量1350/1500/1700kg。全部参数/threshold为assumed教学输入，不是车型数据。
预先声明MAX final_speed，required speed>=0；6例/12次run+replay/120s预算，分析不另跑点。

`implementer-native-run.json`保留完整PATH前缀、argv、UTC、run stdout/exit；真实6次调用全部
completed/exit0。输出为`r7/studies/implementer EV sensitivity`。native源码仍为
`64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`、tree
`a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`，binary SHA256
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`，build receipt SHA256
`d491d1a92b2de5a861fa1d5d4d90ae8256de9b5ed5e2231e80999c91e13738f6`。
本轮未重新构建或重复CTest，Python commit不冒充新的原生编译身份。

`implementer-sensitivity-result.json`记录首个真实成功结果；最终结果另保留在final-cli，含
最终顶层全部objectives。`implementer-native-oracle.json`直接读取真实plan options与CSV末行，
独立核对参数值、dx/dy/商、原列、row、endpoint、CSVhash及家族次序/前沿，不调用产品
local_response/rank_families作为oracle。

| family/level | 实际dx kg | 实际dy m/s | 差商 (m/s)/kg |
|---|---:|---:|---:|
| A low | -200 | -1.0451854333126676e-6 | 5.225927166563338e-9 |
| A high | 200 | 8.131857445192736e-7 | 4.065928722596368e-9 |
| B low | -150 | -7.335895890747679e-7 | 4.890597260498453e-9 |
| B high | 200 | 7.769840202342948e-7 | 3.884920101171474e-9 |

真实B在三个level都严格更快，ranking/frontier_state都是unchanged，不伪造实测翻转。
微小差值保留，既不借1e-6抹成零，也不由此声称数值/物理显著性；numerical_robustness为undetermined。

两个独立owned copies用于负例：missing output只把首例CSV改名result.csv.omitted保留，
实际exit1/undetermined；changed declaration只改副本baseline_level，实际exit2，plan身份
不符。没有改原研究或历史证据，没有新增native调用。改写canonical单行副本的首次小片段patch
未匹配而没有写入，随后以完整原行patch成功；不是产品失败或新增回归捕获。

`final-cleanup-and-budget.json`保留最终CLI前后三个owned树文件hash/目录快照，全部一致。
6个原生child全部reaped；run6次，replay仍6次/60s，没有replays目录。复制收据不是额外运行。
研究/负例/证据故意保留，单测TemporaryDirectory清理自有临时目录，无历史scratch或用户数据删除。
root冻结的独立QA尚待root在commit上执行，未触碰或作为本席通过证据。

## 剩余限制与停止

无实现阻塞。排序/前沿/差商只覆盖有限记录点；无解误差/不确定度界、真实用户目标、独立验证
数据或科学验收，not_checked/unvalidated/未经独立复核保留。原extended加速StepExhaustion
未诊断/未修复；本席coast支持不冒充其修复。最大200例、20声明及16MiB输出压力未实跑。
内部typed助手不是抵抗伪造任意内存对象或整套未签名归档的安全入口。未运行不可用的
basedpyright/JSON LSP，也没有安全扫描或跨环境鲁棒性声明。R8报告/R9包不在本轮；
root接管真实committed QA和fresh review，本席已提交、交付报告/hash并停止产品编辑。
