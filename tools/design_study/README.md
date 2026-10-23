# 纵向设计研究：模板、计划与有界执行（R1–R3）

本地、未校准研究原型。`template`、`validate`、`plan` 不调用求解器；
`run` 在新独占目录顺序调用显式信任的本地原生 `vehicle_cli`。
不提供科学精度、燃油、SOC、续航或方案可行性结论。
记录校验、replay、指标、目标判定、报告和研究包尚未实现。

使用已核实 Python 3.12.6 标准库，不安装第三方包。从仓库根目录执行：

```powershell
C:/Python312/python.exe -m tools.design_study --help
C:/Python312/python.exe -m tools.design_study template --name legacy-ice --output assumed-ice-v1.json
C:/Python312/python.exe -m tools.design_study validate --input assumed-ice-v1.json
C:/Python312/python.exe -m tools.design_study plan --input assumed-ice-v1.json
C:/Python312/python.exe -m tools.design_study validate --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -m tools.design_study plan --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_definition.py -v
C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v
```

`validate` 成功向 stdout 输出 `status: valid`、`study_id`、SHA256 `study_identity`
和 `case_count`；它也检查展开计划的预算。`plan` 输出 `longitudinal-design-plan-1`
JSON，包括 study 身份、逐例 case 身份、候选/工况 ID、完整 13 项展开标量、原生
model/csv/manifest 身份、预计行数、总行数、预留调用次数和冻结资源上限。
这是输入准入和资源计划；不保证求解成功或实际 CSV 字节数低于预算。

退出码：0 成功；2 输入、参数、引用或预算错误；1 输出 I/O 失败。
诊断仅输出到 stderr：`{"error":{"code":"...","path":"$.baseline.mass-kg.value","reason":"..."}}`。
定义/计划准入的 `code` 固定为 `invalid_input`、`invalid_json`、`duplicate_key`、`unsupported_schema`、
`out_of_domain`、`missing_input`、`resource_budget`、`input_io` 或 `output_io`。
命令行错误路径为 `$arguments`，未知模板名为 `$arguments.--name`；根 JSON 结构错误为 `$`。
文件 I/O 失败的 `path` 是实际输入/输出路径，stdout I/O 失败为 `$stdout`；所有错误均非成功。
不支持缩写选项、定义中的 solver 路径、任意命令或 shell 字段。

## 有界原生执行（REQ-039.3）

先阅读下述构建收据合同，再准备实际构建原件；不会执行收据中的命令。
本机已编译入口为 `build/ten-rounds-baseline/vehicle_cli.exe`，编译源码为
`64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，tree 为
`a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`，exe SHA256 为
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`。
后续 Python 提交没有重新编译该原生源码。实际构建/配置原件及恢复的当时 argv 见
`.omo/evidence/prototype-product-ten-rounds-20261023/baseline*.json`。

```powershell
$sdk = 'C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools'
$env:PATH = "$sdk/qt/Tools/mingw1310_64/bin;$sdk/qt/6.8.3/mingw_64/bin;$env:PATH"
$env:PYTHONDONTWRITEBYTECODE = '1'
C:/Python312/python.exe -m tools.design_study run --input tests/design_study/fixtures/four_cases.json --solver build/ten-rounds-baseline/vehicle_cli.exe --output 'study 中文 run' --build-receipt .omo/evidence/prototype-product-ten-rounds-20261023/r3/build-receipt.json
```

此收据含本机绝对构建/工具路径，其他机器必须提供自己实际构建的收据，不能照抄身份。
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
`case_count*有效秒数`，本轮不能消耗 replay 预留。输入定义有256 KiB 上限，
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
平路 manifest 由原生程序省略零 road-grade；未来 replay 仅允许 `vehicle_cli --replay manifest`。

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

完整、可机器读取的四例定义见 [four_cases.json](../../tests/design_study/fixtures/four_cases.json)。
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

目标 metric/unit 注册表仅有 `final_time_s`(`s`)、`final_position_m`(`m`)、
`final_speed_mps`(`m/s`)、`peak_speed_mps`(`m/s`)、`peak_acceleration_mps2`(`m/s^2`)。
目标 operator 为 `>=` 或 `<=`，threshold 是有限数，required 必须为 JSON 布尔值，
scenario_ids 非空、唯一且有效。目标函数 direction 为 `minimize` 或 `maximize`。
这些是将来的摘要名称，当前尚不读取原生记录，也不输出目标结果。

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
