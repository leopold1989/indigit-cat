# 纵向设计研究与复现

从 [RD72 减重与减风阻对照](#rd72) 开始，或查看[可选安装与测试](#install)。其他章节按 REQ-039 的 R1–R10 组织。

本地、未校准研究原型。`template`、`validate`、`plan`、`preview` 不调用求解器；
`run` 在新独占目录顺序调用显式信任的本地原生 `vehicle_cli`。
不提供科学精度、燃油、SOC、续航或制造可行性结论。
`inspect` 校验本地记录并提取原生列指标；`replay` 消费预留调用进行原生数值重算。
`road-load` 只读核对初始阻力功率和同工况节省量，向 stdout 输出 JSON 或离线 HTML。
`evaluate` 从运行前冻结的目标与当前校验记录产生四态工程判定。
`compare` 在声明组/工况内计算满足显式工程目标的有限样本前沿。
`sensitivity` 分析事前冻结的单因素匹配家族，不产生额外调用。
`report` 从同一当前校验快照生成有界离线 HTML，不增加原生调用。
`bundle` 封装有明确再分发声明的研究记录；`verify` 非执行地校验便携包。

使用已核实 Python 3.12.6 标准库，不安装第三方包。从仓库根目录执行：

```powershell
C:/Python312/python.exe -m tools.design_study --help
C:/Python312/python.exe -m tools.design_study template --name legacy-ice --output assumed-ice-v1.json
C:/Python312/python.exe -m tools.design_study validate --input assumed-ice-v1.json
C:/Python312/python.exe -m tools.design_study plan --input assumed-ice-v1.json
C:/Python312/python.exe -m tools.design_study validate --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -m tools.design_study plan --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -B -m tools.design_study preview --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_definition.py -v
C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v
```

`validate` 成功向 stdout 输出 `status: valid`、`study_id`、SHA256 `study_identity`
和 `case_count`；它也检查展开计划的预算。`plan` 输出 `longitudinal-design-plan-1`
JSON，包括 study 身份、逐例 case 身份、候选/工况 ID、完整 13 项展开标量、原生
model/csv/manifest 身份、预计行数、总行数、预留调用次数和冻结资源上限。
这是输入准入和资源计划；不保证求解成功或实际 CSV 字节数低于预算。

`preview` 使用与 `plan` 相同的输入校验、案例身份和资源上限。输出包含基准参数的来源与校准状态、
候选覆盖、工况覆盖和每例展开值。每个比较组优先取 ID 为 `baseline` 的候选作基准，缺少该 ID 时
取组内 `candidate_ids` 的首项作为参照。在每个声明工况内逐个
与其余候选比较，列出实际差量所涉及的参数、原值、新值和单位，以及保持相同的参数。
只有恰好改变一个展开参数时，`single_variable` 为 `true`。若两个方案分别更改质量和 CdA，
它们各自可与基准构成单变量比较。两个非基准方案的互比涉及两个参数。
`estimated_runs` 和 `estimated_replays` 分列预算，`invocations_started` 恒为 0。
预览只写 stdout，拒绝时沿用现有 JSON 诊断。用 GitHub #111 的 `pilot.json` 可预览 12 例、
4 个工况和 8 对单变量比较，预算为 12 次运行和 12 次重放。

退出码：0 成功；2 输入、参数、引用或预算错误；1 输出 I/O 失败。
诊断仅输出到 stderr：`{"error":{"code":"...","path":"$.baseline.mass-kg.value","reason":"..."}}`。
定义/计划准入的 `code` 固定为 `invalid_input`、`invalid_json`、`duplicate_key`、`unsupported_schema`、
`out_of_domain`、`missing_input`、`resource_budget`、`input_io` 或 `output_io`。
命令行错误路径为 `$arguments`，未知模板名为 `$arguments.--name`；根 JSON 结构错误为 `$`。
文件 I/O 失败的 `path` 是实际输入/输出路径，stdout I/O 失败为 `$stdout`；所有错误均非成功。
不支持缩写选项、定义中的 solver 路径、任意命令或 shell 字段。

<a id="native-execution"></a>

## 有界原生执行（REQ-039.3）

先阅读下述构建收据合同，再准备实际构建原件；不会执行收据中的命令。
本机已编译入口为 `build/ten-rounds-baseline/vehicle_cli.exe`，编译源码为
`64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，tree 为
`a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`，exe SHA256 为
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`。
后续 Python 提交没有重新编译该原生源码。实际构建/配置原件及恢复的当时 argv 见
`.omo/evidence/prototype-product-ten-rounds-20261023/baseline*.json`。
那些原件与收据中的绝对路径是**当时主机**的证据，不得改写成其他检出“已验证”的路径，也不要把别人的
`--build-receipt` 或构建身份复制到本机当新运行输入。

下列命令块是历史原生 `run` 的路径写法示意，不是冻结 RD72 的只读复核步骤。
RD72 离线入口见 [`tools/qa/rd72/QUICKSTART.md`](../qa/rd72/QUICKSTART.md)：对 #111 试点只用
`validate` / `plan` / `preview` 与源码树内的只读 QA；**不要**再对试点执行 `run` / `replay`
（原生预算 24/24 已由 [#117](https://github.com/leopold1989/indigit-cat/issues/117) 用尽）。
SDK 根目录须由操作者提供并先按 [`docs/ENVIRONMENT.md`](../../docs/ENVIRONMENT.md) 核实版本与布局
（支持的便携写法是仓库内 `tools/`，或独立工作树中等价的已核实工具目录；见
[本地构建指南](../../docs/LOCAL_BUILD_GUIDE.md#design-study)）。不在此自动安装工具、不改全局
PATH、不把下述历史命令当作可复跑配方。

```powershell
# 操作者本机已核实的 SDK 根：仓库 tools/，或独立工作树的等价已核实目录（先读 ENVIRONMENT）
$sdk = (Resolve-Path './tools').Path
# 若工具不在本检出内：$sdk = '<operator-supplied verified tools root>'
$env:PATH = "$sdk/qt/Tools/mingw1310_64/bin;$sdk/qt/6.8.3/mingw_64/bin;$env:PATH"
$env:PYTHONDONTWRITEBYTECODE = '1'
C:/Python312/python.exe -m tools.design_study run --input tests/design_study/fixtures/four_cases.json --solver build/ten-rounds-baseline/vehicle_cli.exe --output 'study 中文 run' --build-receipt .omo/evidence/prototype-product-ten-rounds-20261023/r3/build-receipt.json
```

此收据含本机绝对构建/工具路径，其他机器必须提供**自己实际构建**的收据，不能照抄身份或 `--build-receipt`。
收据 schema 为 `vehicle-cli-build-receipt-1`，所有字段必填、拒绝未知字段和重复 key：

| 字段 | 冻结合同 |
|---|---|
| `source_root`、`source_commit`、`source_tree` | 显式本地原生源码的绝对 Git 根路径、40 位小写 commit/tree；固定只读 Git 检查实际对象关系及本地 `src/include/adapters/CMakeLists.txt/cmake/CMakePresets.json` 与该 commit 无差异、无未跟踪原生输入；不依赖 wrapper 安装位置 |
| `solver_sha256`、`build_directory` | 64 位小写 SHA256、source_root 内实际原构建目录；显式 solver 为 `vehicle_cli[.exe]`，可为安装目录中的同字节副本，原构建 exe 和实际运行副本分别验 hash，每例启动前再次检查运行副本 |
| `tools` | 至少 `cmake/ninja/cxx`，每项恰含 `name/version/path/sha256/measurement`；绝对现有文件，hash 实测匹配，`measurement` 固定 `current_measurement`，版本保留操作者记录；不会执行工具来推断历史版本 |
| `artifacts` | `{path,sha256}` 数组，绝对现有文件及匹配 hash；至少含原构建的 `vehicle_cli[.exe]/CMakeCache.txt/build.ninja`，cache 的源码根路径须匹配 |
| `invocation_record` | 一个 `{path,sha256}`，原始调用原件须含匹配的 `source_commit/source_tree` 与 `resolved_argv`（每项 `phase/argv/result`）；result 必须是相对原件所在目录的非空路径，解析后仍须在该目录内；可选 `result_sha256` 为原始结果的64位小写SHA256，有则必须匹配实际结果。本机原件为 `baseline-invocations.json`，其 result 为相邻结果文件名 |
| `commands` | 恰两个 `{phase,argv,cwd,result}`，phase 为 `configure/build`，argv 为非空字符串数组且逐项匹配原始调用原件，cwd 为源码根目录；result 为 `{path,sha256}`，其绝对路径解析后必须等于同 phase 原始 result 的解析位置，不能以另一个成功阶段的结果替代。随后检查实际 JSON 的 `exitCode/stdout/stderr/timedOut`，必须 exit0 且 timedOut=false；缺失/不匹配关联在创建输出或启动 solver 前拒绝 |
| `provenance` | 固定 `operator_record_not_attestation`：本地可核对的操作者证据，不是签名供应链证明或不可信程序认证 |

收据输入至多256 KiB，制品/工具文件各至多64 MiB；构建 result 至多256 KiB。
校验实际 Git 对象、native diff、构建制品和 exe 字节关联，不把任意 Git 字符串直接当构建证明。
来源仍依赖操作者真实记录；无法仅靠未签名收据证明构建作者或阻止伪造整套原件。
run 当前需要显式本地源码、原始构建证据和已核实 Git。未来纯 bundle verify 只核验包内
相对路径与字节，不应读取这些旧绝对路径；这不是本轮已实现的 verify 能力。

运行前冻结完整定义/计划、run/replay 调用与墙钟预留，当前不产生额外敏感度调用。
每例预留两次 native 调用；每次有效秒数为
`min(case_timeout_s,total_timeout_s/(2*case_count))`，run 与未来 replay 各预留
`case_count*有效秒数`，`run` 不能消耗 replay 预留。输入定义有256 KiB 上限，
日志每次总上限1 MiB（stdout/stderr 各半），另预留定义/计划/构建收据及每例诊断空间；
不足以保留诊断的磁盘预算在创建输出前拒绝。最大 CSV 及研究目录字节数在10 ms轮询和
进程退出后实测，越界即停止并保留失败前缀。这是检测后停止的字节预算，可能有写入超量，
不是 OS 硬磁盘配额。日志只保留有界前缀，超出即显式 `resource_limit`，不宣称记录完整。

仅支持可信、直接执行且不派生子进程的本地 vehicle_cli；不是任意程序沙箱，
没有内存/CPU 配额、恶意后代进程隔离或父进程硬崩溃恢复保证。使用 `Popen(argv,shell=False)`，
stdin=NUL，按自有 Popen 句柄 kill/wait 回收超时/取消进程，不按名字或任意 PID 清理。
允许环境仅 PATH/SystemRoot/WINDIR/TEMP/TMP/GCC_EXEC_PREFIX/LANG/LC_ALL；
其他变量不传递、不存入收据。当前环境 PATH 决定动态库加载，必须使用可信工具链路径。

独占目录发布不可覆盖的 `definition.json/plan.json/build-receipt.json/execution-start.json`、
`cases/<caseID>/intent.json`、`result.csv`、`result.csv.manifest.json`、`stdout.log/stderr.log`、
每例 `execution.json`，最后发布总 `execution.json`。CSV/manifest/log 引用全部是研究树内相对路径。
不可变是一次发布/冻结的数据合同，不是防管理员篡改的文件权限保证。
总收据为 `longitudinal-design-execution-1`，build_receipt_sha256 绑定已保存的规范 JSON 字节，
记录实际 solver/source/build、argv/cwd/允许环境、
PID、开始结束/耗时、exit、wait 回收结果和预算消耗。`result_types.py` 的 frozen 类型是后续读取接口；
replay 消费者必须在其新收据中扣减保留的次数与墙钟，不能修改本轮历史收据或产生未记账调用。

`completed` 仅表示全部原生 exit0 且 CSV/manifest 非空；不表示字节/结构/时间轴正确，
不提供 replay/目标/前沿结论。状态还包括 failed/timeout/cancelled/resource_limit/io_error/not_started。
非零退出保留日志/部分文件并继续其余案例；取消、资源/存储失败停止新调用并列出 not_started。
写盘完全不可用时最终收据可能无法发布，CLI 明确 output_io/exit1，已有 intent/部分文件保留。
run 成功 stdout 含 completed/调用数/unvalidated，退出0；执行失败退出1，stderr 为
`execution_failed` 并指向 execution.json；准入错误退出2。已有输出路径总是拒绝且不修改。

## 本地记录校验与指标（REQ-039.4）

```powershell
C:/Python312/python.exe -m tools.design_study inspect --study 'study 中文 run'
C:/Python312/python.exe -m tools.design_study inspect --study 'study 中文 run' --seal
C:/Python312/python.exe -m tools.design_study replay --study 'study 中文 run' --solver build/ten-rounds-baseline/vehicle_cli.exe
```

`inspect` 默认纯读；可在移动后的只读研究树上调用，不读取旧 source_root、build_directory、
工具或 solver 绝对路径，不重新认证原构建供应链。它重建定义/计划，检查执行身份、算例顺序、
调用参数/环境一致性与预留预算，并核验研究内相对 CSV/manifest。拒绝路径穿越、链接/reparse
点、重复 JSON key、未知 native 身份、重复/未知/改变的 manifest options、非有限/缺失数值、
错列序/行数/时间网格/终点、配置前导注释不一致、CSV 字节数/hash 不符。
只支持 legacy/extended 的 flat/constant-grade 四个明确布局，dynamic/mapped 不在范围内。
`hash_matches` 与 `semantic_matches` 分列；刷新 hash 不等于结构/选项正确，更不等于数值复现。

stdout 为 `longitudinal-design-index-1`（`record_types.StudyIndex`）；含定义、计划、execution、
execution-start、构建收据的相对路径/大小/hash 和逐例记录、指标。`complete=true` 要求执行完成
且所有记录完成。逐例状态为 complete/partial/missing/invalid。有效接受步前缀的指标标 partial；
缺失/无效指标为 unknown/null，不用零填补。能力不提供则为 inapplicable/null；extended EV 的
七个引擎/挡位列必须原样为空，伪造零会使记录 invalid。数值 reproduction 初始 not_checked，
科学状态固定 unvalidated。inspect 完整退出0；不完整但可报告的索引退出1；元数据准入错误退出2。

定义仍限256 KiB；执行、计划和索引等元数据每文件限16 MiB，native manifest 限1 MiB，
每字符串最多4096字符、JSON嵌套最多16层。16 MiB 覆盖最多200例重复进程/允许环境回执，
同时受冻结研究总磁盘预算约束；不继承定义的256 KiB小限额，也不解除大小限制。
CSV 还受每例 max_csv_bytes、预计行数和64 KiB行长约束。每次读取重新校验，不接受调用者缓存
索引绕过当前字节验证。`--seal` 才发布 `indexes/<index字节SHA256>.json`，xb+flush+fsync；
相同内容可复用，已有不同内容绝不覆盖。seal_index 先验证传入索引仍新鲜。

所有指标保留 case、native column、SI单位、last_sample/sample_maximum、零起始数据行号
（初始化行为0）、记录终点和 CSV SHA256；最大值取样本最大值而非绝对峰值，首次并列为准。
位置/速度/加速度在 flat 为 world_X，在 grade 为 road_tangent，其余为 scalar。

| 指标 | 原生列 / 单位 | 能力与含义 |
|---|---|---|
| final_time_s | time_s / s | 最后样本 |
| final_position_m | position_x_m 或 road_distance_m / m | 最后样本 |
| final_speed_mps、peak_speed_mps | speed_x_m_s 或 speed_t_m_s / m/s | 最后样本 / 样本最大值 |
| peak_acceleration_mps2 | acceleration_x_m_s2 或 acceleration_t_m_s2 / m/s^2 | 样本最大值 |
| final_legacy_work_j | work_J / J | 仅legacy；接受的驱动功加正向气动功，不是燃油/电能 |
| final_delivered_wheel_work_j | source_work_J / J | 仅extended；已交付车轮驱动功，不是燃油/电能 |
| peak_legacy_mechanical_power_w | mechanical_W / W | 仅legacy，样本最大值 |
| peak_delivered_wheel_power_w | wheel_source_W / W | 仅extended，样本最大值 |
| final_engine_temperature_k | engine_K / K | 仅extended combustion，最后样本；extended EV为inapplicable |

共享指标注册表允许目标与objective引用这些名称；目标判定与有限前沿见下文，不提供科学验收。

<a id="rd72"></a>

## 减重与减风阻的初始阻力功率对照（RD72）

将 [#111](https://github.com/leopold1989/indigit-cat/issues/111) 中唯一的 JSON 按 UTF-8 保存到工作树外的
`../evidence/pilot.json`。下列命令从源码根目录执行。先逐条检查退出码和输出。

```powershell
$py = 'C:/Python312/python.exe'
$pilot = '../evidence/pilot.json'
$study = '../evidence/rd72-study'
& $py -B -m tools.design_study validate --input $pilot
& $py -B -m tools.design_study plan --input $pilot
& $py -B -m tools.design_study preview --input $pilot
```

三步的 `study_identity` 应为 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。
逐例核对计划和预览的 `case_id` 与展开值。减重 50 kg 和 CdA 减少 0.03 m²
分别对照同工况基准，初速 60、100 km/h，滚阻系数 0.010、0.012。预计 12 例、48 行、8 对单变量比较，
预览启动 0 次。若使用已有研究，把 `$study` 指向已核验的目录。

本试点的原生计算和重放由 #117 独占执行，12 次计算及 12 次重放均已完成。
已有研究和回执可用下面的命令只读核对，已消费的 24 次机会不再可用。其他研究的运行和重放入口
见[有界原生执行](#native-execution)与 [Durable replay 合同](#durable-replay)。

从源码根目录或已配置[可选安装](#install)的目录运行。已有研究的最短只读入口为：

```powershell
& $py -B -m tools.design_study road-load --study (Resolve-Path -LiteralPath $study).Path --format brief
```

`longitudinal-road-load-brief-1` 在 stdout 给出本试点四工况的未舍入节省量、排序、补测依据和证据身份。
从 `comparisons[].case_ids` 查 `case_evidence`，按 `scope` 中的相对路径定位 CSV 和 manifest，
核对摘要及 `row_index`。数据行从 0 起计，第一行位于列标题之后。
`index_numerical_reproduction` 保留静态索引状态。分别看 `replay.receipts` 的逐张回执状态、序号、
相对路径与 SHA-256，以及 `replay.invocations_remaining` 和未归档项目。
该试点静态索引为 `not_checked`。同一张完整回执记录 12 例 `reproduced`，重放剩余 0，
科学状态为 `unvalidated`。重放结论以单张完整回执为依据，分批或中断的记录分别列出。
无回执时 `replay.status` 为 `not_checked`。

简报在记录完整且各工况可比时退出 0。对于可报告的缺项或不可比工况，仍输出简报并退出 1，
缺失值为 `null`，同时保留原因。路径无效、完整性校验失败或回执冲突时退出 2，
stderr 提供 JSON 诊断。默认 JSON 和 HTML 继续读取静态索引状态；
需要核对独立重放回执时使用简报。

`& $py -B -m tools.design_study road-load --study $study` 默认向 stdout 写 JSON，
加 `--format html` 写入离线 HTML。每次只从研究目录组装一次摘要。
输出都保存在研究目录外，以免影响便携包的文件清单。以下 PowerShell 示例保留 UTF-8 字节，
只创建新文件，避免旧版 PowerShell 重定向时改写编码。

```powershell
@'
from pathlib import Path
import subprocess
import sys

study = Path(sys.argv[1]).resolve()
for fmt in ("json", "html"):
    result = subprocess.run(
        [sys.executable, "-B", "-m", "tools.design_study", "road-load", "--study", str(study), "--format", fmt],
        stdout=subprocess.PIPE,
    )
    if result.returncode:
        sys.exit(result.returncode)
    with (study.parent / ("road-load." + fmt)).open("xb") as output:
        output.write(result.stdout)
'@ | & $py -B - $study
```

- `cases` 按 `case_id` 关联 `inspect` 的 `csv.path` 和 `manifest.path`。核对 CSV、manifest 的 SHA-256，
  以及 `index_sha256` 对应的规范索引。首个数据行编号为 0，跳过元数据和表头。仅取 `legacy`、
  平路、无风、零驱动制动、正初速、`time_s = 0` 的样本。沿行进方向 +X，阻力分量应非正。
  `power_W = −(rolling_x_N + aero_x_N) × speed_x_m_s`，单位为 N × m/s = W。
- `savings` 按 `scenario_id` 和 `candidate_id` 关联同工况基准与候选，`saving_W` 为基准功率减候选功率。
  `comparisons` 每工况一条，`preferred` 用未舍入的节省量判定，可能为 `lighter`、`lower_drag`、
  `tie` 或 `unknown`。HTML 的领先量是两项节省量之差的绝对值。点击工况 ID 后展开明细，可核对三例原始值及摘要。
- 全部记录完整且各工况可比时退出 0。缺件、部分执行或不适用时仍输出可用证据并退出 1，
  缺值保留 `null` 和原因，此时可分别检查两种 stdout。输出 I/O 失败也退出 1。记录校验失败、
  篡改、错误路径或超预算时退出 2，stderr 给出 JSON 诊断。上方导出示例只保存退出 0 的结果。
- 分列 `execution_status`、`record_integrity_complete`、`numerical_reproduction`、`scientific_validation`。
  重放收据独立核对。此次研究使用 `assumed` 参数，保留 `not_checked` 和 `unvalidated`，不能据此推断整车能耗或实车精度。

### 复查控制变量和解析对照

[可选安装](#install)包含 `tools.design_study` 的 `inspect`、`preview` 和 `road-load`。JSON 的
`measurement_findings` 与 HTML 的补测建议使用同一组工况、滚阻系数和案例 ID。固定初速、
其他展开输入、参数来源和两项对照时，只有两个不同滚阻系数下的未舍入胜者互换，
才建议优先补测滚阻系数。并列、同向、混杂和证据不足有各自状态。旧摘要缺少控制变量证据时，
仍显示已有数值。解析临界点与补测条件见[推导](../../tests/design_study/fixtures/rd72/MEASUREMENT.md)。

从当前提交的干净检出根目录运行 QA 对照。夹具目录中的三张具名 CSV 按原始字节检出，
可直接使用：

```powershell
& $py -B -m tools.qa.rd72_compare --study $study --reference-dir tests/design_study/fixtures/rd72
```

旧工作树可能仍保留转换过的 CSV。若有本地修改或摘要不匹配，可在已包含本节的提交上执行
`git worktree add --detach ../rd72-clean HEAD`，进入新检出根目录，重新设置 `$study` 使其指向已有研究，
再执行上面的对照命令。原工作树和研究目录均可保留。夹具字节可用下列只读测试独立核对：

```powershell
& $py -B -m unittest discover -s tests/design_study -p test_rd72_fixture_bytes.py -v
```

仓库 QA 命令单独读取已校验记录与参考字节，无需联网、求解或重放。JSON 的
`qualification.status` 标明对照是否符合正式 RD72 的来源与完整性要求。退出 0 表示已生成
对照或诊断，退出 2 表示命令失败。分别查看 `rankings`、`value_status` 和带单位的差量
（原生减解析）。报告列出未舍入差异，排序一致时仍可能有数值差异。归因和对照均保留
`unvalidated` 的科学状态。

<a id="durable-replay"></a>

## Durable replay 合同

`replay_study(root, solver)` 返回 `replay_types.ReplayReceipt`，不改历史 execution.json、CSV
或 native manifest。solver 必须为显式信任的 vehicle_cli[.exe]，SHA256与归档执行相同，
可为安装目录同字节副本；不执行任何收据中的命令。它不重新读取旧构建绝对路径。
环境只传 R3允许字段，每字段最多4096字符；TEMP/TMP/TMPDIR覆盖到自有 attempt/scratch，
使原生重算临时 CSV 留在预算监测树。成功由 native 删除临时文件，wrapper只rmdir空scratch；
非空/无法清理保留诊断，不能报告 reproduced。各 attempt result记录清理状态。

每研究树 `replays/lock` 独占 mkdir，冲突或中断遗留锁拒绝新请求。启动前发布并 fsync
`replays/attempts/0001/attempt.json`；该槽立即保守扣掉一次调用及完整有效秒数，未启动、
失败、崩溃或没有 result.json 都不退还。每例最多一个槽；后续请求扫描所有槽，不因日志缺失
或进程未启动而重试。每次请求另用剩余总墙钟截止时间限制启动与进程，不给每例重新领取总预算。
run和replay各最多case_count次；不存在未记账的探测调用。存储/锁/不明目录状态 fail closed。
不会自动删锁或恢复崩溃进程；即便操作者在确认无活跃进程后手动移除锁，合法旧marker仍计费。
损坏/不完整marker拒绝继续，不据其推断可用额度。保证针对同一保留研究树，不是防管理员删账、
复制研究目录或断电文件系统回滚的安全控制。

新 immutable `result.json` 记录实际process、原生数值结果、绑定的execution/index/CSV/manifest
hash、整槽扣账、输入未变检查；`receipt-<SHA256>.json` 汇总本次尝试和累计剩余额度。
索引封存显式发生在 replay 工作流中；日志和scratch沿用R3 no-shell直接进程的检测后停止预算，
另保守预留 `65536*(case_count+1)` 字节给回执，空间不足拒绝。不是恶意程序沙箱或硬磁盘配额。

仅解析唯一完整原生 Replay 行；exit、hash/structure、rows、差值、原生1e-6阈值与 verdict
必须一致，timeout/IO/资源失败不能被正向stdout覆盖。缺失/矛盾结果为unknown；真实数值差异为
mismatch。极端差值inf以JSON null保留且仍为mismatch，不伪造有限数。整研究只有完整且本次所有
算例均 reproduced 才为reproduced。replay stdout为完整回执：reproduced退出0，mismatch/unknown
退出1，准入/预算错误退出2，存储错误退出1；已有marker和日志保留。不同请求已完成的结果不被
暗中当作本次完整复现；不可恢复的旧尝试保持unknown。以上均不是科学验证或跨环境精度保证。

本轮真实schema夹具来自独立R4 native输出。原始extended加速输入出现StepExhaustion，原因
未建立、未修复；独立冻结的coast输入仅验证布局/EV空列与replay，不代表修好了该失败输入。

## 显式工程目标（REQ-039.5）

```powershell
C:/Python312/python.exe -m tools.design_study evaluate --study 'study 中文 run'
```

目标必须在 `run` 之前写进定义：`id/metric/unit/operator/threshold/required/scenario_ids`。
operator 只支持包含等号的 `>=` / `<=`，按同单位有限数值直接比较，不加epsilon、不自动换算。
目标单位必须恰与注册指标单位一致；例如 m/s 不能写成 km/h。运行后改变目标使定义身份与
执行回执不符，会拒绝 evaluate；不存在从命令行补目标或选择有利阈值的入口。
教学阈值必须标为 assumed 练习，不是 PRD/ACC 科学门槛、实车保证或制造可行性。

命名指标已固定记录内 reduction：final_* 为 last_sample、peak_* 为 sample_maximum。
无需也不接受另一个可选 reduction 字段；每个 TargetResult 显式展开 reduction，并保留原
Target声明及完整 Metric evidence（原列、SI单位、row、末端时间、frame、CSVhash/state/value）。
每个 candidate×scenario 单独判定其 scenario_ids 引用的目标，不做场景间平均、最差值选择或
其他隐式数值归约。未引用该工况的目标不产生结果，不伪装为 capability-inapplicable。

四态规则：

- pass：该例记录完整、有效且执行completed，已支持指标满足显式比较。
- fail：同样完整有效，但数值不满足比较。
- unknown：缺失/无效/部分/失败记录，或无完整指标；前缀值可在evidence中保留，但不用于通过。
- inapplicable：完整有效记录中的真实能力不提供，例如 extended EV 的 engine_K。
  保留能力/动力类型理由，不能用来绕过 required 目标。

逐例 `feasibility` 含 status、feasible、required_count、reason_code/reason。只有该工况存在
至少一个 required 声明、记录完整有效，且所有 required 结果都是 pass，才为 feasible/true。
required 的 fail/unknown/inapplicable 均是 infeasible/false；optional 结果仍显示，但不会否决
同一完整记录中已通过的全部 required 目标。无目标及 optional-only 均 not_assessed/false，
reason_code=no_required_targets；不是 all([]) 得到的“可行”。

候选汇总明确列出 scenario_ids / case_ids，范围为该候选全部已声明工况。所有逐例都可行才
称全工况可行；有已判定失败是 infeasible，有工况缺 required 且无已判定失败则 not_assessed。
即使其他工况 required 全通过，未评估工况也阻止全工况可行声明。该保守布尔汇总不是数值
归约；后续同工况候选比较必须使用逐例可行性，不能把候选全场景汇总误作全局过滤器。

`targets.evaluate_study(root) -> target_types.Evaluation` 是只读入口，每次直接调用 inspect_study
重新验证本地原件；不读调用者改写的 cached index，不启动solver、不消耗run/replay预留、不写
索引或目标文件、不改CSV/manifest/execution。输出 `longitudinal-design-evaluation-1` 绑定定义/
execution Artifact和当前索引字节SHA256，包含声明数/声明状态、逐例及候选结果。
declaration_status明确区分no_targets / optional_only / required_targets。
record_integrity_complete、execution_status、numerical_reproduction、scientific_validation 分列。
evaluate 不通过目标结果推断数值复现；当前R4索引的 not_checked 原样保留，即使存在旧 replay
目录也不暗中提升。科学状态始终unvalidated，independent_review保持未独立复核。

CLI stdout为完整JSON，最大16MiB；超过时拒绝输出成功，沿用定义/记录输入的既有大小与磁盘
预算。退出0仅表示所有候选在其明确全工况集合上可行；混合可行/不可行、任一unknown、
required-inapplicable、无目标或optional-only退出1且仍输出逐项判定。目标fail不是原生求解失败。
准入/单位/身份/预算错误（含元数据读取input_io）退出2，结构化诊断到stderr并指向实际输入；
未由输入适配器归类的文件I/O失败退出1。重复evaluate不产生
额外调用或覆写证据。未实现可选聚合模式、科学验收、目标反推输入或全局最优搜索。
平路 manifest 由原生程序省略零 road-grade；未来 replay 仅允许 `vehicle_cli --replay manifest`。

## 可行样本比较（REQ-039.6）

```powershell
C:/Python312/python.exe -m tools.design_study compare --study 'study 中文 run'
```

`comparison.compare_study(root) -> comparison_types.Comparison` 每次纯读当前定义及一个fresh
R4索引，直接对同一CaseRecord调用R5 evaluate_case；objectives从该记录完整注册指标中取值，
不要求它们也是target指标。不拼接两次独立检查中的feasibility/metrics，不读cached判定或front。
输出 `longitudinal-design-comparison-1` 绑定definition/plan/execution Artifact与同一index SHA256。
运行前冻结的objectives恰含metric和minimize/maximize方向；运行后编辑会因身份不符拒绝。

每个声明comparison_group×scenario独立输出，逐例使用该工况R5 feasibility，不使用候选的
全场景aggregate作为全局过滤器。别的工况失败不抹去本工况通过；本工况没有required目标则
不能进front。全部声明候选保留case/candidate/scenario、CSV/manifest、可行性、objective的
完整Metric evidence、disposition、reasons与dominated_by。不造零、不静默丢掉排除点。
记录不完整/执行失败、required非pass、objective未知/部分/缺失/能力不适用/非有限均排除。

每个objective先独立核对冻结registry的SI unit、原生column、fixed reduction和frame，以及
case/CSV hash/row/实际终点lineage，不以第一个候选的值作为单位或含义标准。legacy work和
extended已交付wheel work不能互换，也不是燃油/电能。合格点再共同检查model、model_version、
csv_schema、powertrain、scenario、actual_endpoint_s和objective_semantics。只要存在多种
不兼容fingerprint，保守拒绝整组、front为空，列出incompatible_fields且每个合格点标明
incompatible_group；不挑一个cohort冒充整组。不使用终点epsilon或按时长自动归一化，
较长案例不能仅因跑得久获胜。frame为world_X/road_tangent的不同工况不混排。

严格Pareto dominance：所有objective不劣且至少一个严格更好。直接比较有限binary64值，
无加权得分、epsilon、隐式偏好或打破同分的排序；相同向量都保留。group/scenario/case ID
稳定排序，frontier与dominated_by为case ID。单个合格点也可成为有限集合front，不表示优越性。
sample_maximum仍是记录内样本最大值，不是连续时间极值。

逐组status明确区分compared、empty、no_objectives、no_feasible_candidates、
no_comparable_candidates与incompatible，均给reason；除compared外front必为空。
顶层没有比较组为no_groups、无objective为no_objectives，其余只有全部组/工况compared才
为compared，否则not_compared。退出0表示每个声明组/工况都有可比较front，允许有被明确
排除或dominated的点；部分组成功、空前沿、无组/无objective退出1且保留完整JSON。
准入/身份/预算错误退出2，实际I/O失败沿用既有规则，help退出0。

compare最多输出16MiB，保留定义256KiB、metadata16MiB及原有磁盘/CSV预算；不发布文件、
不启动solver、不消耗run/replay槽，不改变历史execution/CSV/manifest/ledger。
record_integrity_complete、execution_status、numerical_reproduction与scientific_validation
独立保留；成员资格不提升not_checked/unvalidated或未经独立复核状态。这仅是有限声明样本
工程比较，不是全局最优、制造可行性、实车预测或科学验收。内部compare_points仅消费可信
typed快照，不是可绕过归档验证的外部结果导入API。

## 单因素敏感度与匹配排序（REQ-039.7）

```powershell
C:/Python312/python.exe -m tools.design_study validate --input tests/design_study/fixtures/sensitivity.json
C:/Python312/python.exe -m tools.design_study sensitivity --study 'study 中文 run' --group designs --parameter mass-kg --metric final_speed_mps
```

该命令要求研究在run前包含可选顶层`sensitivities`，完整教学定义见
[sensitivity.json](https://github.com/leopold1989/indigit-cat/blob/37ce67238f7c6db9ee0a49b9c114e162375d5084/tests/design_study/fixtures/sensitivity.json)。声明格式如下：

```json
{"sensitivities":[{"id":"mass_speed","group_id":"designs","parameter":"mass-kg","metric":"final_speed_mps","baseline_level":"baseline","levels":["low","baseline","high"],"families":[{"id":"a","candidates":{"low":"a_low","baseline":"a_base","high":"a_high"}},{"id":"b","candidates":{"low":"b_low","baseline":"b_base","high":"b_high"}}]}]}
```

每个声明最多20个levels/families，全部映射总量仍被比较组最多20候选及既有case预算约束；
最多20声明。levels至少2项、ID唯一且包含显式baseline_level；每family完整映射所有level，
每个组内候选恰映射一次，不许重复、未知、缺baseline/level或额外字段。
parameter必须是组varied_parameters中已支持的参数，metric引用完整既有registry。
`make_plan`按展开后的每family×scenario核对：基准到每level除该parameter外都相同。
不同family可保留冻结的设计差异。共享level标签只表示匹配关系，不保证x或delta相同。
baseline参数向量不是一个已执行基准候选；不按列表顺序、标签或中间数值猜基准。

缺sensitivities的旧定义仍有效，canonical JSON不注入空字段，study/case/plan身份保持不变。
新声明参与study身份；运行后增加/改写映射或基准会与execution身份冲突，不允许追补到旧研究。
已有四个模板仍无此声明，不默认为敏感度输入。CLI三个selector必须恰匹配一个冻结声明；
有多个时用`--declaration ID`选已有声明，不建立新关系。无匹配或仍有歧义退出2。
所有候选已经在candidate×scenario计划中逐例执行并保留run/replay预算；分析启动0次solver。

`sensitivity.sensitivity_study(root, SensitivitySelection(...)) -> SensitivityReport`纯读当前定义、
一个fresh R4索引及其实际记录，绑定definition/plan/execution Artifact和index SHA256。
不读cached响应/判定，不引用旧绝对构建路径，不改CSV/manifest/ledger或索引。
内部analyze_sensitivity/local_response消费可信typed快照，不是外部归档导入入口。
每sample明确family/level/candidate/case、实际参数值/SI单位、CSV/manifest、完整Metric
lineage、record/execution状态及同一记录的R5可行性。不同scenario分别分析，不跨工况推断翻转。

每个非baseline level输出实际`dx=x-x0`、`dy=y-y0`与`dy/dx`，基准与点的完整证据都保留。
单位显式为input_unit/output_unit/quotient_unit，例如`(m/s)/(kg)`；这是相对显式基准的
有限差商，不是解析导数或严格区间界。不提供百分比/relative change，零参考不需要人为分母。
零扰动保持dx=0、quotient=null/unavailable；不偷偷改变输入、加epsilon或推断有效斜率。
失败/缺失/partial/能力不提供指标不生成可信差商；不同模型/schema/metric/frame/实际终点
不兼容也不可用。完整但required失败的记录可显示局部响应，不冒充可行设计。
即使原输入有限，dx/dy或差商也可能非有限：对应字段为null并给nonfinite_*原因，不输出
Infinity、裁剪值、成功默认值或数值噪声阈值。输入/输出绝对差足够，不制造置信百分比。

ranking使用所选metric在冻结objectives中的方向；缺方向、少于两个family、匹配不完整、
任一需要的点不完整/不可行或跨level语义/终点不兼容时undetermined，绝不猜方向。
对同scenario同一对family列出每个level的a_better/b_better/tie/undetermined。
两种严格相反次序都出现才是reversal；全tie为tied；只有tie与单方向严格序转换为tie_changed；
其余相同严格序为unchanged。单曲线非单调或不同scenario相反次序不是此处的家族翻转。
三个以上family逐对保留结果，undetermined优先、其次reversal/tie_changed，再区分全tied与unchanged。
这是明确的完整匹配、可行样本排序口径，不把缺失family从比较范围悄悄移除。

每level用同一记录R5 feasibility和R6全部冻结objectives计算有限front，保留所有R6兼容性/
excluded原因，并将case ID映射回family ID后比较成员集合，不能仅因level的candidate ID不同
就称前沿变化。完整兼容证据下给changed/unchanged，否则undetermined；各level R6原结果保留。
任何差商不可用、ranking/front不可判定使整体analysis.state=undetermined/exit1，仍输出全部
响应及理由；完整有限分析为analyzed/exit0（无翻转也可成功）。准入/身份/预算/input_io退出2，
未归类实际I/O退出1，help退出0。输出完整JSON最多16MiB，沿用既有输入与磁盘预算。

numerical_robustness始终undetermined：精确记录并列与局部差分不等于数值/物理鲁棒性。
native replay的1e-6是复现验收，不是解误差/参数不确定度界，不能充当敏感度噪声阈值。
保留not_checked/unvalidated/未经独立复核；只描述已测试点，不作概率、全局稳定性或科学验收保证。

## 当前报告数据快照（R8A 库接口）

```python
from pathlib import Path
from tools.design_study.report_snapshot import compose_report_snapshot

snapshot = compose_report_snapshot(Path("existing study"))
```

这是库级、不可变的`longitudinal-design-report-snapshot-1`数据组合；R8 的 HTML 使用该组合，
不独立重新获取目标/前沿/敏感度 section。返回包含冻结definition/plan、
同一个fresh StudyIndex及其SHA256、R5 Evaluation、R6 Comparison、每个已声明R7分析和
typed provenance/statuses。目标/比较组/objective/敏感度缺省状态显式保留，不补默认可行性。
各节只由这一份CaseRecord集合计算，不拼接独立reread的现成结果或cached section。

CSV/hash不符、未知已消费schema或无效native语义拒绝整个snapshot；合法missing/partial/
failed记录仍可描述为incomplete/unknown，不填值或提升目标、前沿、差商。组合结束重新
校验定义字节、来源元数据及完整索引；第二次读取仅核对等于原索引，变化时拒绝而不替换某节。
这不是对恶意文件系统的事务锁或未签名原件的外部真实性证明。

完整snapshot的确定性JSON数据表示限制16MiB，沿用definition256KiB、metadata16MiB、
manifest1MiB及冻结研究磁盘/CSV预算。它不创建/封存/修改档案，不启动solver或消费replay。
execution、integrity、numerical_reproduction、scientific_validation、independent_review和
commercial分列；商业状态为not_assessed，没有商业批准输入或由工程成功推断批准的入口。
未验证replay文件不提升not_checked，科学状态保持unvalidated。

Metric.row是零起始数据行（初始化行为0），不是物理CSV行号。provenance中的source_root/
build_directory/solver等历史字符串只是文本，不会访问对应旧路径、激活URL或执行命令。
库保留外来文本原意，不作HTML转义；下述renderer在最终HTML边界转义。JSON/library验证
不能替代实际UI/浏览器要求。

## 离线审阅 HTML（REQ-039.8）

```powershell
C:/Python312/python.exe -m tools.design_study report --study 'study 中文 run' --output 'study 中文 run/review.html'
C:/Python312/python.exe -m tools.design_study report --help
```

`write_report(study: Path, output: Path) -> ReportReceipt` 在 `report.py`；
`render_report(snapshot: ReportSnapshot) -> bytes` 是纯渲染接口，只接收受信的 typed snapshot，
不代替公开发布入口的档案验证。CLI只能创建**已验证study目录的直接子级、新的`.html`文件**；
不创建父目录，不接受外部/嵌套/含`..`路径、reparse或任何已存在目标（含目录）。
路径相对当前工作目录解释，示例显式包含study目录。既有目标字节不会覆盖。

单个UTF-8 HTML最多16MiB，并计入冻结`max_disk_bytes`，原CSV仍受`max_csv_bytes`约束。
完整快照、HTML大小、当前来源绑定和磁盘余量准入失败不创建输出；发布采用独占`xb`，
flush/fsync，并在完成后复核同一来源索引与总磁盘预算。写入/同步/复核失败清理本次
独占创建的半成品，不能清理已有目标或其他研究文件；清理错误同样非成功。
这是受信本地文件系统上的有界发布，不是恶意并发文件替换的事务锁或硬磁盘配额。

返回`longitudinal-design-html-report-1` JSON：study identity、同一index SHA256、
新artifact相对路径/实际字节数/SHA256与未升级的科学/数值状态。退出0仅表示新报告生成，
即使存在合法missing/partial、失败工程目标或undetermined敏感度；不表示研究可行/科学通过。
非法/篡改/变化来源、未知schema、路径或预算错误退出2；既有目标、实际写入/清理I/O失败退出1；
help退出0。各status和每个case/target/front/sensitivity的原始理由保留，不能折成单个成功徽章。

完整定义、来源标记、冻结预算、实际case options、10项注册指标及其归约/列/零起始数据行/
实际终点/单位/坐标或机械意义/CSV hash、目标、逐组逐场景前沿和全部声明敏感度均在HTML中。
来源详情可用原生`summary`展开，宽表格只在自己的命名区域横向滚动；无脚本排序或隐藏数据。
family实际baseline和每点输入/指标、Δinput/Δoutput/差商单位、匹配level排名及前沿族集合
均保留。记录点顺序稳定与`numerical_robustness=undetermined`分列，无置信或全局稳定保证。

只有该快照校验过的CSV/manifest/metadata artifacts生成`./`开头、URL编码的study-relative链接；
HTML必须与完整研究目录一起移动才保留这些链接。历史source/build/solver/reference字符串
全部为转义纯文本，不激活URL、不访问旧绝对路径、不执行命令。页面有内联固定CSS和限制CSP，
无JavaScript、外部字体/脚本/图片/网络请求或安装依赖。HTML是生成时的审阅视图，不会自行
监测后来CSV变化；再次生成仍须重新核查，报告不是签名真实性证明。

局部设计契约见[DESIGN.md](DESIGN.md)。Python行为测试验证转义、数据和发布合同；
真实视觉/键盘/链接验收由root执行。用户已明确授权本轮使用其他隔离浏览器；root使用
已安装Chromium、task-owned profile与guarded omowright，不接管用户profile或新增工程依赖。
实际检查手机仿真/DPR/touch、桌面与主题矩阵，不由窄CSS布局或解析器冒充；未测
Lighthouse/读屏/打印等不宣称通过。Vessel Premium限制保留为历史工具证据。
研究包/便携独立verify留待后续轮次，当前报告不完成这些能力。

## 受控双动力模板

`template --name NAME --output NEW_JSON` 提供四个 `controlled-template-v1` 示例：
`legacy-ice`（legacy/combustion）、`legacy-ev`（legacy/electric）、
`extended-ice`（extended/combustion）、`extended-ev`（extended/electric）。
可审阅原件位于 [examples](examples/)；命令通过相同的 `load_definition` 和 `make_plan`
完整准入后，独占创建新的 UTF-8 JSON 文件，不覆盖已有文件或目录，也不创建缺失的父目录。
成功向 stdout 输出 `status: created`、输出路径与 study 身份；已有路径或写入失败退出 1，
`output_io` 指向实际文件。新文件写入中失败可能留下不完整文件，绝不返回 `created`；再次生成须选新路径。

所有物理记录均为显式 `source: assumed`、`calibration_status: unvalidated`，
引用写明示例路径和模板 v1。数值只是教学假设，不代表 BMW、Tesla 或其他真实车型，
不是基准性能数据。模板没有目标或目标函数，不能产生方案可行性结论。
未选择的动力/热/轮胎常量仍引用下文当前原生版本与 `native_defaults_reference`；
特别是 extended 空气密度输入的兼容字段限制仍适用。模板不是完整部件配置。

四模板使用同一组显式标量，动力类型由研究顶层冻结；禁止将不同动力或模型混为受控 A/B。
每个模板为三候选 × 三工况 = 9 例，预留 run/replay 共 18 次调用；只有 run 命令执行：

| 受控候选组 | 基准 | 唯一允许变化的候选输入 |
|---|---|---|
| `mass`：`base` / `light` | 1600 kg、CdA 0.65 m² | 质量降为 1400 kg |
| `drag`：`base` / `low_drag` | 1600 kg、CdA 0.65 m² | CdA 降为 0.55 m² |

共同输入：轮半径 0.31 m、滚阻系数 0.012、附着系数 0.9、兼容空气密度 1.225 kg/m³、
时长 2 s、步长 0.01 s、纵风 0 m/s。每例预计 201 行，总计 1809 行；
资源上限显式保存在 JSON，既不是实测资源消耗，也不是科学精度保证。
工况变化在 `scenarios.overrides` 独立保存，始终对同组候选使用同一工况：

| 工况 | 初速 m/s | 油门 / 制动（无量纲） | 坡度 rise/run |
|---|---:|---|---:|
| `acceleration` | 0 | 0.7 / 0 | 0 |
| `braking` | 20 | 0 / 0.5 | 0 |
| `uphill` | 0 | 0.7 / 0 | 0.05 |

制动为原生摩擦制动示例，不宣称 EV 再生制动；2 s 案例不承诺停车或完成百公里加速。
三种直线工况不表示完成首期六场景。转向、侧风、AeroMap、prototype/dynamic 字段仍拒绝。
质量/CdA 组只允许各自声明的候选数值差异；候选与工况同时覆盖同一字段即拒绝，
重复 JSON key、无效动力类型也由共用 R1 边界拒绝。标签变化只改变 study 身份，
展开 options 和 case 身份保持一致；这一点验证的是计划，不是求解结果。

## 定义 schema

完整、可机器读取的四例定义见 [four_cases.json](https://github.com/leopold1989/indigit-cat/blob/37ce67238f7c6db9ee0a49b9c114e162375d5084/tests/design_study/fixtures/four_cases.json)。
其所有数值为显式 `assumed` 教学输入，无厂家数据含义。

顶层恰好包含以下必填字段，所有对象拒绝未知字段：

| 字段 | 合同 |
|---|---|
| `schema` | 恰为 `longitudinal-design-study-1`；未知版本拒绝 |
| `study_id` | 1–64 个 ASCII 字母、数字、下划线或连字符 |
| `title` | 1–512 个有效 Unicode 字符 |
| `model` | `legacy` 或 `extended` |
| `powertrain` | `combustion` 或 `electric` |
| `baseline` | 下表全部 13 项参数记录，必须显式提供 |
| `candidates`, `scenarios` | 各 1–20 项 `{id,label,overrides}`，各自 ID 唯一 |
| `comparison_groups` | 最多 20 项 `{id,candidate_ids,scenario_ids,varied_parameters}` |
| `targets` | 最多 64 项 `{id,metric,unit,operator,threshold,required,scenario_ids}` |
| `objectives` | 最多 5 项 `{metric,direction}`，metric 唯一 |
| `limits` | 全部六个工程资源上限，见后表 |

另只允许可选`sensitivities`字段，严格结构与预算见REQ-039.7一节；缺字段不改变旧规范内容。

所有命名 ID（包括比较组和目标）均使用上述 ID 规则；同一集合内唯一。
`label` 为 1–512 字符。覆盖是参数名到完整参数记录的对象；可为空。
每例为 candidate × scenario，按定义列表顺序展开；候选与工况不能同时覆盖同一字段，
即使数值相同也拒绝。每个比较组的两个 ID 列表必须非空、无重复且引用已有项；
只有 `varied_parameters` 声明的候选标量允许不同，工况变化单独处理。
空目标、空目标函数、空比较组可用于仅规划研究，不产生可行判定。

每项参数记录恰为：

```json
{"value":1600,"unit":"kg","source":"assumed","reference":"synthetic teaching fixture","range":[1000,2000],"calibration_status":"uncalibrated"}
```

`value` 为有限 JSON 数值或显式 `null`；`null` 在加载定义时保留为缺失，
`validate`/`plan` 拒绝任何基准或覆盖中的缺失值，不用零或原生默认值补齐。
`range` 必须恰为两个有序、有限、使用同一 SI 单位的界限；value 和两个端点均须
处于所选模型的原生输入域，value 还须位于 range 内。range 是声明的适用范围，
不解释为概率、置信区间或科学验收阈值。
`source` 仅限 `official_spec / measured / calibrated / estimated / assumed`。
`reference` 为 1–2048 字符，`calibration_status` 为 1–128 字符；来源与校准状态独立保存。
布尔值、数值字符串、NaN、Inf 不作数值接收。

| 参数 | 精确 SI 单位 | legacy 原生域 | extended 原生域 |
|---|---|---|---|
| `mass-kg` | `kg` | >0 | [100,20000] |
| `wheel-radius-m` | `m` | >0 | [0.1,1] |
| `drag-area-m2` | `m^2` | ≥0 | [0,20] |
| `rolling-coefficient` | `1` | ≥0 | [0,0.2] |
| `friction-coefficient` | `1` | >0 | [0.01,2] |
| `air-density-kg-m3` | `kg/m^3` | >0 | [0.05,5]，兼容字段，见下文 |
| `initial-speed` | `m/s` | ≥0 | [0,100] |
| `duration` | `s` | (0,3600] | [最小正规 binary64 正数,3600] |
| `step-s` | `s` | [0.0001,0.01] | [0.0001,0.01] |
| `throttle`, `brake` | `1` | [0,1] | [0,1] |
| `wind` | `m/s` | 任意有限数 | [-100,100] |
| `road-grade` | `1` | [-0.30,0.30]，rise/run | 同左 |

单位精确匹配，不接受显示单位或别名。域来自 `src/simulation.cpp`、`src/extended.cpp`、
`src/manifest.cpp`；本层不放宽原生校验。仅支持直线、零转向、零侧风、无 AeroMap。
其他扩展选项和 dynamic/prototype 均拒绝。

未选择的原生动力、热、轮胎和几何常量沿原生模型版本使用，来源为 `assumed`，
并在计划 `native_defaults_reference` 中标明 `src/simulation.cpp`、
`include/vehicle/extended.hpp` 和 `src/extended.cpp::assumedExtendedDemo`。
本工具不另造这些物理默认值。特别是 extended 使用环境温度/海拔生成空气密度，
`air-density-kg-m3` 仅为原生兼容输入，并非该模型的实际空气密度控制量。

平路/非零坡道分别绑定当前原生合同（manifest 均为 `vehicle-experiment-manifest-1`）：

| 模型 | 平路 model / CSV | 坡道 model / CSV |
|---|---|---|
| legacy | `assumed-1d-v0.1` / `longitudinal-demo-1` | `assumed-1d-grade-v0.1` / `longitudinal-grade-demo-1` |
| extended | `assumed-fixed-split-slip-thermal-v0.8` / `longitudinal-slip-thermal-8` | `assumed-fixed-split-grade-slip-thermal-v0.5` / `longitudinal-grade-slip-thermal-5` |

目标与objective共享上文10项metric/unit注册表，包含运动、明确机械边界和引擎温度能力。
目标 operator 为 `>=` 或 `<=`，threshold 是有限数，required 必须为 JSON 布尔值，
scenario_ids 非空、唯一且有效。目标函数 direction 为 `minimize` 或 `maximize`。
当前从校验的原生记录取值；能力不提供保持inapplicable，不能当作零参与目标或前沿。

## 规范身份与资源

仅接收最大 256 KiB 的 UTF-8 JSON，最大嵌套深度 16；字符串/键绝对上限 4096 字符，
上表各字段采用更严限制。重复键（包括嵌套对象）、未知字段及非法 Unicode 拒绝。
所有 JSON 数值先转换为有限 binary64；`1`、`1.0`、`1e0` 等值编码一致，
`-0` 和 `0` 一致；数值超过 binary64 有限域拒绝，精度之外的不同十进制数可能归为同一值。
对象键排序、列表顺序保留、ASCII 转义、无空白分隔符，使用 Python 3.12
`json.dumps(..., sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':'))`。
定义 `study_identity` 为规范定义 UTF-8 字节的 SHA256，包括标签、来源、范围、schema 和预算。
案例身份为 schema、model、powertrain、原生 model_version/csv_schema、候选 ID、
工况 ID 和完整标量 options 的同规则 SHA256；标签变化不改变案例数值/案例身份。
同一内容可重复产生同一计划；身份不证明校准、科学准确或外部二进制匹配。

| limits 字段 | 必须显式提供；正数上限 |
|---|---|
| `max_cases` | 整数 ≤400 |
| `max_invocations` | 整数 ≤400；每例预留 run + replay 两次 |
| `case_timeout_s` | 秒 ≤120 |
| `total_timeout_s` | 秒 ≤1800 |
| `max_csv_bytes` | 整数 ≤67108864（64 MiB） |
| `max_disk_bytes` | 整数 ≤2147483648（2 GiB） |

每例行数按原生 public grid：先 `ceil(duration/step)`，再用 binary64 的 `n*step`
比较校正边界，最后加初始行；最后不足整步仍有终点行。不超过 200000 行。
四例夹具 duration=0.025 s、step=0.01 s，每例 4 行，共 16 行、8 次预留调用。
validate/plan 不启动进程；run 按上文执行有效墙钟、日志和测量停止字节预算。

## 模块与核心接口

`load_definition(path: Path) -> StudyDefinition`、`make_plan(study: StudyDefinition) -> StudyPlan`
和带 `code/path/reason` 的 `StudyError` 可从 `tools.design_study` 导入。
定义、参数、计划及其嵌套容器均不可变；异常自身保持 Python traceback 所需可变性。
`templates.py` 负责固定名称到示例的绑定，提供 `load_template(name) -> StudyDefinition`
和 `write_template(name, output: Path) -> StudyDefinition`；不复制参数域或原生版本元数据。

为保持每个实现文件不超过 250 非空非注释行，职责拆分为：`schema.py`（冻结类型）、
`json_input.py`（有界 JSON、基本字段、规范编码）、`parameters.py`（SI 参数域）、
`definition_parts.py`（集合与引用）、`definition.py`（定义组装）、`planning.py`（案例/预算）、
`errors.py`（诊断）、`cli.py`（命令与 JSON 输出）；`__main__.py` 只装配入口。

R3 的 `run_study(input_path,solver,output,build_receipt,cancel=None) -> ExecutionReceipt`
在 `execution.py`；它使用 `reserve_budget(plan)` 冻结有效调用额度，
`build_receipt.py` 核对本地构建证据，`process.py` 拥有每个直接原生进程与有界日志，
`result_types.py` 定义不可变的总收据、案例、进程与 run/replay 预留类型。
调用方可传 `threading.Event` 取消；CLI 的键盘中断同样保留取消状态和部分输出。
## R9：有明确再分发声明的便携研究包

```text
python -m tools.design_study bundle --study STUDY_DIR --output NEW_BUNDLE_DIR --rights RIGHTS.json
python -m tools.design_study verify --bundle NEW_BUNDLE_DIR
```

`RIGHTS.json` 放在研究树外。没有授权输入不会封装；`official_spec`、`measured` 等参数来源不是许可证。授权是操作者的声明（`operator_declared_not_independently_verified`），不是独立法律鉴证、签名或供应链证明。操作者必须检查内容及日志的再分发权和隐私；工具不提供通用凭据检测或法律判断。

授权 JSON 的严格 schema 为 `longitudinal-design-rights-1`，字段必须恰好为：

```json
{
  "schema": "longitudinal-design-rights-1",
  "study_identity": "64位小写十六进制研究身份",
  "operator": "实际作出声明的操作者",
  "metadata_rights": {
    "redistribution": "granted",
    "basis": "original_content",
    "authority": "有权声明的作者或许可来源",
    "terms": "实际适用的再分发条款"
  },
  "artifacts": [{
    "path": "definition.json",
    "size_bytes": 123,
    "sha256": "该文件实际64位小写SHA256",
    "redistribution": "granted",
    "basis": "original_content",
    "authority": "有权声明的作者或许可来源",
    "terms": "实际适用的再分发条款"
  }]
}
```

示例中的身份/hash/长度只是字段说明，必须替换为实际值，并为每个被封装的研究文件提供一项。`basis` 仅允许 `original_content` 或 `explicit_permission`；`redistribution` 必须明确为 `granted`。不接受默认同意、缺项、多余项、未知字段、重复或大小写/Unicode 别名路径、过期长度/hash。`operator` 最多128字符，`authority` 1024、`terms` 2048。`metadata_rights` 单独覆盖新生成的封装元数据；它不替代各原始文件的授权。

包根目录保留原研究相对结构，新增 `bundle.json`、原样的 `bundle-rights.json` 和 `RECONSTRUCT.txt`。manifest schema 为 `longitudinal-design-bundle-1`：列出文件相对路径、字节长度、SHA256、全部目录（包括空目录）、研究/index/外部 solver 身份及已消费/剩余 replay 槽位和中断锁状态。自描述 manifest 不包含自身 hash；CLI 回执另给 `bundle_manifest_sha256`，回执的 `file_count` 和 `total_bytes` 则包括 manifest 自身。 这些 hash 是完整性绑定，不是签名，不能阻止有写权限者连同授权和记录一起改写历史。

白名单只包括五个顶层定义/计划/执行/构建收据文件、每个 planned case 的 CSV、native manifest、stdout/stderr、intent 与逐案例 execution 收据、当前内容寻址 index、连续 replay marker/result/log/receipt，以及1–32份根目录 `.html`。HTML 必须与当前已验证记录的 R8 renderer 字节完全一致，不接受任意或陈旧页面。逐案例收据与顶层执行对象、intent 与进程及预算必须关联一致。未知文件/目录不会被静默遗漏，而是拒绝整个封装；不包含原生可执行文件、原始 Mean Results、下载数据、厂家 CAD、凭据文件或任意文件系统内容。原始研究缺任何 planned CSV/manifest 时拒绝；被现有记录校验接受的 partial 仍保持 partial，绝不变成完整或科学通过。

所有路径必须是无穿越的便携相对名；在 `resolve()` 前检查 root 及每级祖先，并拒绝链接、Windows reparse/junction 和非普通文件。路径最多16层/4096字符，拒绝 Windows 设备名、流名及大小写/Unicode 别名。总树最多8192条目、4096文件（含生成元数据），授权/封装 metadata 每份最多16MiB、native manifest 1MiB、日志1MiB、marker64KiB，CSV 使用研究冻结上限。所有文件（包括新增 metadata）计入冻结 `max_disk_bytes`。输出必须为父目录已存在的新独占目录，且不在源树内；不覆盖、不建立任意父目录。普通复制/源变更失败会清理仅本次创建的输出；清理异常仍失败。范围是可信本地存储、受信任 native solver，不是恶意管理员沙箱或硬 OS 磁盘配额。

`verify` 仅重新读取包内有限字节与结构、验证完整清单/授权/当前 native 记录和关联，不执行归档命令、不启动 solver/git，不访问历史 `source_root`、`build_directory`、tool 或 executable 绝对路径。包可移位、原源目录可不可用，离线 HTML 保留相对链接。运行需要外部 Python 3.12.6 标准库及本工具；数值重放另需同平台运行环境和与归档 SHA256 相同的受信任 `vehicle_cli`（不随包分发）。纯 verify 成功不等于重建旧构建、实际数值复现、科学验收或商业许可；`scientific_validation` 始终 `unvalidated`，本回执 `numerical_reproduction` 为 `not_checked`，不由历史 replay 文本自动升级。

先 verify，再明确选择有副作用的现有命令：

```text
python -m tools.design_study replay --study BUNDLE_DIR --solver TRUSTED_EXTERNAL_VEHICLE_CLI
```

replay 不会自动验证 bundle manifest；上述先验步骤不可省略。复制保留全部连续 marker 和空 `replays/lock`/scratch 目录，崩溃/未完成 attempt 也消费完整槽位；有锁时自动恢复/退款被禁止。重放新增文件后旧静态 manifest 通常验证失败，这是预期行为，不会偷偷重签或删除账本。需要再分发时，在树外为当前全部研究文件及新 replay 字节创建新授权，再执行：

```text
python -m tools.design_study bundle --study BUNDLE_DIR --rights UPDATED_RIGHTS.json --output NEW_BUNDLE_DIR
```

这条命令直接支持已重放的包：仅完整、已知 schema 的旧 `bundle.json` / `bundle-rights.json` / `RECONSTRUCT.txt` 三件套作为封装元数据排除并重建；不要求已失效的旧 manifest 继续通过，也不继承旧授权。其余记录、空目录、已消费账本全部重新验证并原样保留。部分三件套、未知封装版本、残留未批准 scratch 文件会拒绝，不提供版本迁移或自动删文件。CLI 成功返回0；输入/权限/完整性/预算拒绝返回2，输出 I/O 失败返回1；返回0只表示该操作的工程结果。

<a id="install"></a>

## R10：显式可选安装与完整练习链

两个 CMake 开关均默认 **OFF**，不会让既有 native-only configure/build/install 依赖 Python：

| 开关 | ON 时的行为 |
| --- | --- |
| `VEHICLE_INSTALL_DESIGN_STUDY` | 只复制显式清单内的工具/文档/六份JSON到 `PREFIX/share/vehicle/tools/design_study`；安装本身不查找或执行Python |
| `VEHICLE_ENABLE_DESIGN_STUDY_TESTS` | 要求 `BUILD_TESTING=ON`，显式查找 **Python3 3.12.6 EXACT Interpreter**，注册 `design_study.python` 完整 unittest discovery（300s超时） |

安装不含第三方Python依赖、Python解释器、源码Git库或编译证据；解释器仍是外部前提。native CLI与其既有运行时布局仍为 `PREFIX/bin/vehicle_cli[.exe]`。Python目录只包含当前显式列举的`.py`、README.md、DESIGN.md和四份旧模板加 `examples/workflow-ice.json`、`workflow-ev.json`；不安装测试、原始数据、构建目录或任意glob命中的新文件。`package.install_layout` 保持精确非runtime白名单，并逐文件比较这些安装字节与源码SHA256。

只安装 Python 工具时，配置后即可运行 `& $cmake --install $build --prefix $prefix --component design_study`。安装文件含 `road_load.py` 与 `road_load_report.py`。离开源码树后，将 `PYTHONPATH` 设为安装目录下的 `share/vehicle`。只检查这个组件的命令见[本地构建指南](https://github.com/leopold1989/indigit-cat/blob/main/docs/LOCAL_BUILD_GUIDE.md#design-study)。

以下是完整构建和安装的 Windows 示例。先替换示例路径，使用独占的新目录，SDK 只读。

```powershell
$src = (Resolve-Path 'C:/path/to/indigit-cat').Path
$sdk = 'C:/path/to/verified/tools' # 先按 ENVIRONMENT 核实工具版本
$build = Join-Path $src 'build/r10-owned' # 源码根内本次新独占构建目录
$prefix = 'C:/owned/r10-installed'
$python = 'C:/Python312/python.exe'
$format = 'C:/path/to/verified/clang_format/data/bin/clang-format.exe' # 核对 --version 为 18.1.3
$cmake = "$sdk/.venv/Scripts/cmake.exe"
$ctest = "$sdk/.venv/Scripts/ctest.exe"
$env:PATH = "$sdk/qt/Tools/mingw1310_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = "$sdk/qt/Tools/mingw1310_64/lib/gcc/"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
& $cmake -S $src -B $build -G Ninja -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON -DVEHICLE_INSTALL_DESIGN_STUDY=ON -DVEHICLE_ENABLE_DESIGN_STUDY_TESTS=ON -DPython3_EXECUTABLE=$python -DCMAKE_CXX_COMPILER="$sdk/qt/Tools/mingw1310_64/bin/g++.exe" -DCMAKE_MAKE_PROGRAM="$sdk/.venv/Scripts/ninja.exe" -DCLANG_FORMAT_EXE="$format"
& $cmake --build $build --parallel 2
& $ctest --test-dir $build --output-on-failure
& $cmake --build $build --target format-check
& $cmake --install $build --prefix $prefix
```

逐条检查原生命令退出码；注册测试不是测试通过。这段命令不自动生成合格build receipt。运行研究前还必须按R3契约提供操作者记录：当前冻结native Git commit/tree、一次实际configure与一次build的原始argv/cwd/零退出结果及关联、工具版本/hash、Cache/ninja/source与原构建/安装solver字节。保留本地源码/Git/构建文件；原native构建目录及证据必须留在源码根内，安装目录则可位于源外。不要把`source_root`改成安装模块目录，也不要伪造“当前HEAD已编译”。CMake/native输入修改后旧构建证据无效，需重新构建/记录。纯bundle verify不要求这些旧绝对位置可用。

以下在**源码树外**新工作目录执行；覆盖旧PYTHONPATH为安装根，不能意外从源码cwd导入。两份workflow是明确assumed/unvalidated的legacy机械滑行练习：10m/s初速、throttle0、0.025s、0.01s步长；两家族各baseline/low/high质量，共6例/12次run+replay预留、120s总墙钟、16MiB磁盘/每CSV1MiB。固定required速度目标≥0仅用于练习，不是科学门槛；objective最大final_speed，sensitivity `designs / mass-kg / final_speed_mps / mass_speed`。不替换四份旧template，不推断真实发动机、电池、燃油/SOC或科学/商业结论。

```powershell
$work = 'C:/owned/r10-workflow' # 新目录，在源码树和安装前缀之外
New-Item -ItemType Directory -Path $work | Out-Null
Set-Location $work
$env:PYTHONPATH = "$prefix/share/vehicle"
$solver = "$prefix/bin/vehicle_cli.exe" # 非Windows为vehicle_cli
$receipt = 'C:/owned/verified-build-receipt.json' # 上述真实本地构建证据；必须已存在
& $python -c "import tools.design_study.cli as c; print(c.__file__)"
# 输出必须为PREFIX/share/vehicle/tools/design_study/cli.py，而不是源码位置。
function Study {
    & $python -m tools.design_study @args
    if ($LASTEXITCODE -ne 0) { throw "Study CLI failed: $LASTEXITCODE" }
}
```

先核实你确实有权再分发下面自编synthetic练习的每个文件，包括日志与构建收据；不是对外来研究的自动授权。只有能诚实作出original_content声明时才填写以下三个明确输入；否则按R9许可来源提供explicit_permission，不得继续照抄grant。UTF8无BOM适配PowerShell5.1：

```powershell
$operator = Read-Host 'Actual operator making the redistribution declaration'
$authority = Read-Host 'Actual authorship/authority for these synthetic artifacts'
$terms = Read-Host 'Actual redistribution terms you authorize'
function WriteStudyRights($study, $rights) {
    $grant = @{ redistribution='granted'; basis='original_content'; authority=$authority; terms=$terms }
    $artifacts = @(Get-ChildItem -LiteralPath $study -Recurse -File | ForEach-Object {
        $relative = $_.FullName.Substring($study.Length + 1).Replace('\','/')
        if ($relative -notin @('bundle.json','bundle-rights.json','RECONSTRUCT.txt')) {
            @{ path=$relative; size_bytes=$_.Length; sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant(); redistribution=$grant.redistribution; basis=$grant.basis; authority=$grant.authority; terms=$grant.terms }
        }
    })
    $execution = Get-Content -LiteralPath "$study/execution.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $document = @{ schema='longitudinal-design-rights-1'; study_identity=$execution.study_identity; operator=$operator; metadata_rights=$grant; artifacts=$artifacts }
    [IO.File]::WriteAllText($rights, ($document | ConvertTo-Json -Depth 12), (New-Object Text.UTF8Encoding($false)))
}
foreach ($kind in @('ice','ev')) {
    $inputFile = "$prefix/share/vehicle/tools/design_study/examples/workflow-$kind.json"
    $study = "$work/study-$kind"
    $bundle = "$work/bundle-$kind"
    Study validate --input $inputFile
    Study plan --input $inputFile
    Study run --input $inputFile --solver $solver --output $study --build-receipt $receipt
    Study inspect --study $study --seal
    Study evaluate --study $study
    Study compare --study $study
    Study sensitivity --study $study --group designs --parameter mass-kg --metric final_speed_mps --declaration mass_speed
    Study report --study $study --output "$study/review.html"
    WriteStudyRights $study "$work/rights-$kind.json"
    Study bundle --study $study --output $bundle --rights "$work/rights-$kind.json"
    Study verify --bundle $bundle
    # 可先将自有bundle移到新路径，再verify；保留相对目录及全部账本。
    Study replay --study $bundle --solver $solver
    # replay后旧静态manifest预期失效；不把verify的非零当作重新封装成功。
    WriteStudyRights $bundle "$work/updated-rights-$kind.json"
    Study bundle --study $bundle --output "$work/repacked-$kind" --rights "$work/updated-rights-$kind.json"
    Study verify --bundle "$work/repacked-$kind"
}
```

每次研究的原始CSV/执行收据不变；重放后的新包保留6个已消费槽位，不能再次获得预算。打开各自`review.html`做实际离线浏览器检查，CLI成功不代替浏览器或科学验收。wrong solver/missing file必须非零且不启动solver；外部receipt缺本地Git/build证据时run应拒绝，不回退旧原生构建。可仅安装Python工具组件（不安装native binary）用于纯verify：`cmake --install BUILD --prefix NEW_PREFIX --component design_study`，前提仍是显式安装开关已ON。

直接Python测试仍可用：`python -m unittest discover -s tests/design_study -v`。安装集成测试仅在显式设置`VEHICLE_STUDY_CMAKE`时启用，另可指定`VEHICLE_STUDY_CMAKE_CXX_COMPILER`、`VEHICLE_STUDY_CMAKE_MAKE_PROGRAM`；可选CTest入口会传入当前已核实CMake/toolchain，运行真实Python-only组件安装和源外模块来源检查，不冒称已执行新native产品链。完整安装ICE/EV链、native CTest/format及浏览器证据须按实际冻结候选另记。
