# R8A verified report-data snapshot 交接

R8A库级增量已提交，未push；已停止产品编辑。**完整R8尚未完成**，本轮没有HTML/CSS/SVG、
DESIGN、CLI report、文件发布或浏览器实现/验收。用户样式及Vessel覆盖选择仍是后续UI依赖。

## 身份和范围

- base：`47638a65f53a726b96627188e679cadd90e5be9f`
- candidate：`e2446bba2ad8f40d20918c50c4c852629da805bf`
- tree：`9ae7eb61da235ae228c1860a3663d9d57745872c`
- commit：`feat(study): compose verified report data snapshots`
- 4文件，403 additions：`tools/design_study/report_snapshot.py`、`report_data.py`、
  `tests/design_study/test_report_snapshot.py`和直接相关README段。

root notepad/状态/plan/evidence及用户EVD-030保留未暂存；root-*及root准备的负例未动。
没有重构R4–R7、native/CMake/科学门槛变更、依赖安装、nested agent、loop操作或push。
证据根为`.omo/evidence/prototype-product-ten-rounds-20261023/r8/snapshot/`。
`final-source-hashes.json`绑定4项最终产品字节、driver源、完整验证/driver/清理证据及既有
native/build receipt共13项hash；测试前、driver、测试后及commit后产品字节完全一致。
提交后只有报告/hash落盘，没有产品编辑。Git行尾归一化与实测工作树字节hash分开。

## 库API和单一证据集合

`report_snapshot.compose_report_snapshot(root: Path) -> report_data.ReportSnapshot`

返回`longitudinal-design-report-snapshot-1`，包含冻结definition/重建plan、原StudyIndex
及其index_sha256、R5 Evaluation、R6 Comparison、全部显式声明的SensitivityAnalysis、
ReportProvenance、ReportStatuses及uncalibrated_research_prototype分类。
所有类型与继承的嵌套数据都是frozen/slots/tuple快照，不暴露可变JSON文档作为领域数据。

入口只加载当前定义和一份R4 inspect_study记录集。目标复用evaluate_case与
summarize_candidate；group/scenario前沿复用compare_points和同一逐例feasibility；
每个已声明敏感度按稳定ID顺序调用analyze_sensitivity(definition, original_index, declaration)。
从未独立调用evaluate_study/compare_study/sensitivity_study来混合不同时间读取的结果。
Evaluation/Comparison绑定与原index SHA一致，目标、objective和敏感度的Metric对象直接
来自原CaseRecord集合。目标/组/objective/敏感度缺省状态显式保留，无默认可行性。

校验定义身份、消费的execution/build元数据字节绑定、末端definition字节；最后第二次
inspect仅要求等于原索引，不用于替换任何section。CSV/manifest/执行/定义/build在组合期间
变化都拒绝。不提供恶意文件系统事务锁，也不声称未签名归档的外部真实性。

INVALID原记录（CSV/hash不符、未知native身份/schema、错误语义等）拒绝整个snapshot，
不是warning-colored成功结果。合法missing、accepted partial和failed可以描述，但保持
incomplete/unknown、非可行或不可判定；真实前缀不伪装成完整目标/前沿/差商。
EV能力缺失仍为inapplicable/null，不填零。Metric.row保持零起始数据行，初始化行为0，
不是物理CSV行号。所有本地Artifact继续采用经过校验的研究相对路径。

provenance只提取有界typed历史文本：source_root/build_directory/source_commit/tree/
source_association/solver/hash/build_provenance。不会访问旧绝对source/build路径、激活URL
或执行记录命令；输入中的脚本样式文本仍是普通字符串。库不做HTML转义或链接激活，未来
renderer必须自己落实转义与已批准本地链接合同。它不创建/封存/修改档案，不启动solver。

完整snapshot的确定性JSON数据表示最大16MiB；输入保留definition256KiB、metadata16MiB、
manifest1MiB及既有CSV/研究磁盘预算。超过组合上限抛StudyError，不返回成功对象。
这只是有界数据视图，不是将JSON stdout当作最终用户审阅报告。

## 分离状态与数值鲁棒性

ReportStatuses明确包含execution、integrity、numerical_reproduction、scientific_validation、
independent_review和commercial。完整原件为completed/complete，但目标和敏感度结果仍在
各自节内独立；缺失/失败不升级这些状态。当前数值复现保持not_checked，科学unvalidated，
独立性not_independently_reviewed；commercial固定not_assessed，没有商业批准输入或从
工程成功推断批准的入口。未知/未验证saved replay文件不提升数值状态。

每个SensitivityAnalysis的数值鲁棒性保留在
`snapshot.sensitivities[i].scenarios[j].ranking.numerical_robustness`，当前始终undetermined；
相邻limitation也保留。analysis.state/sensitivity_status可以是analyzed，表示有限记录点的
算术/匹配判定可完成，不表示解误差/参数不确定度有界，更不表示数值或物理鲁棒性已证明。
没有复用native replay1e-6作为敏感度噪声阈值，没有新科学或商业声明。

## TDD及最终验证

- `implementer-red.json`：10项因缺失snapshot入口明确失败，随后才实现生产模块。
- `implementer-green-initial.json`：10项初始GREEN。测试进一步将真实文件变动窗口扩展到
  CSV、manifest、execution、definition和build五类；不以调用次数作为一致性证明。
- `final-verification.json`：最终同字节执行
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_report_snapshot.py -v`
  **10/10，5.468s，exit0**；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v`
  **127/127，43.344s，exit0**。
- 同文件：`C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` exit0；
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study`
  exit0，50文件无违反。新增模块pure LOC为98/38，测试198；没有超250或warning-band文件。
- `git diff --cached --check`在测试前和提交前通过，仅分配4文件进入commit。

测试覆盖完整真实native字节的组合/共同Metric对象绑定、absent状态、全部声明、missing/
failed/accepted prefix、EV能力、hash篡改、未知manifest/execution schema、刷新hash后的
native语义错误、真实来源中途变化拒绝、缓存不能覆盖当前记录、只读、不访问旧source/build、
外来文本保持数据、冻结值及实际大小拒绝。absence/多声明测试使用明确命名的
synthetic_definition_envelope：围绕原native CSV软件夹具重建一致元数据，不冒充事前执行过
这些新声明的native科学证据。真实R7声明的完整链路由下面保留归档driver单独证明。

programming/TDD/verification/git技能落实为最小typed组合、先RED、精确边界和同字节验证；
既有项目stdlib/unittest/StudyError优先，不为技能默认栈引入Pydantic/pytest等新依赖。
职责为当前快照组合与冻结报告数据，重用已有算术；无Any/cast/ignore、宽泛异常或新logger。

## 保留真实归档library driver

`implementer-driver.py`是本席证据工具，不是产品CLI或报告导出器。完整命令/UTC/stdout/exit
见`implementer-driver-positive.json`和`implementer-driver-negative.json`。使用明确的
`PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe`从工作树调用库，
没有新增依赖或native运行。

正例读取原R7 root legacy目录`r7/root native 中文 sensitivity`及本席EV目录
`r7/studies/implementer EV sensitivity`；两者均为原先事前冻结、实际native执行过的6例归档，
本轮不重复执行。driver核对共同index绑定，以及target/objective/每个敏感度sample的Metric
对象确实来自返回的原记录集合，保留完整record/target/敏感度数据和source Artifact hash。

- library driver exit0，两份snapshot均接受；legacy JSON数据表示103873 bytes，SHA256
  `e3a02a364d3e04019073311f6328c4bcec70d2f322083045d65c62c70a3c635d`。
- EV为104701 bytes，SHA256
  `6131c26cdd202edf7f6888d99a483f7a38c492f096e653a019906a1c52983448`。
- 两份sensitivity_status均analyzed，但每工况ranking.numerical_robustness仍undetermined；
  science/commercial/独立复核状态没有升级。

自有负例`r8/snapshot/implementer tampered EV`是EV研究的独占副本，只将首例manifest的
csv_sha256改成64个0；未改原件或root副本。driver exit1，明确invalid native source /
CSV byte/hash mismatch，没有返回snapshot。测试中的unknown schema与刷新hash语义负例
仍分别证明不能只靠字节hash通过。

`final-cleanup-and-bindings.json`保存两份原R7研究及自有负例在driver/验证前后的全部文件hash
与目录列表，三树完全相同。新增native/replay调用都是0，已有execution/预算/ledger字节不变。
owned负例保留，临时测试目录由TemporaryDirectory清理；无历史scratch/root/user数据删除。
原native binary/build receipt hash仍为
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d` /
`d491d1a92b2de5a861fa1d5d4d90ae8256de9b5ed5e2231e80999c91e13738f6`，
其身份不是本Python commit的新构建声明。未运行C++ build/CTest。

## 剩余依赖与停止

R8A库级任务无实现阻塞，root接手committed driver QA/fresh scoped review/push。
完整REQ-039.8仍需用户样式/浏览器覆盖选择、受控转义HTML/有界独占输出、链接合同和实际
Vessel页面/脚本惰性/布局证据；本轮JSON/library proof不能关闭这些要求，也没有浏览器通过声明。
没有hostile-filesystem锁、签名真实性或最大规模压力认证。未运行不可用basedpyright/JSON LSP；
科学/跨家族gate仍未完成，原extended加速StepExhaustion未诊断或修复。
提交、报告和hash已交付，停止产品编辑；不扩展R8 UI、R9或loop状态。
