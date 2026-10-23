# 纵向设计研究：定义与计划（R1）

本地、未校准研究原型。当前仅实现 `validate`、`plan`；均不调用求解器，
不创建 CSV、manifest 或运行目录。不提供科学精度、燃油、SOC、续航或方案可行性结论。
后续轮次的执行、指标、目标判定、报告和研究包尚未实现。

使用已核实 Python 3.12.6 标准库，不安装第三方包。从仓库根目录执行：

```powershell
C:/Python312/python.exe -m tools.design_study --help
C:/Python312/python.exe -m tools.design_study validate --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -m tools.design_study plan --input tests/design_study/fixtures/four_cases.json
C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_definition.py -v
```

`validate` 成功向 stdout 输出 `status: valid`、`study_id`、SHA256 `study_identity`
和 `case_count`；它也检查展开计划的预算。`plan` 输出 `longitudinal-design-plan-1`
JSON，包括 study 身份、逐例 case 身份、候选/工况 ID、完整 13 项展开标量、原生
model/csv/manifest 身份、预计行数、总行数、预留调用次数和冻结资源上限。
这是输入准入和资源计划；不保证求解成功或实际 CSV 字节数低于预算。

退出码：0 成功；2 输入、参数、引用或预算错误；1 输出 I/O 失败。
诊断仅输出到 stderr：`{"error":{"code":"...","path":"$.baseline.mass-kg.value","reason":"..."}}`。
`code` 固定为 `invalid_input`、`invalid_json`、`duplicate_key`、`unsupported_schema`、
`out_of_domain`、`missing_input`、`resource_budget`、`input_io` 或 `output_io`。
命令行错误路径为 `$arguments`；根 JSON/文件错误为 `$`；所有错误均非成功。
不支持缩写选项、solver 路径、任意命令或 shell 字段。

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
时间/磁盘/CSV 上限是后续执行器的实际停止预算，R1 不执行因而不声称已强制进程资源限制。

## 模块与核心接口

`load_definition(path: Path) -> StudyDefinition`、`make_plan(study: StudyDefinition) -> StudyPlan`
和带 `code/path/reason` 的 `StudyError` 可从 `tools.design_study` 导入。
定义、参数、计划及其嵌套容器均不可变；异常自身保持 Python traceback 所需可变性。

为保持每个实现文件不超过 250 非空非注释行，职责拆分为：`schema.py`（冻结类型）、
`json_input.py`（有界 JSON、基本字段、规范编码）、`parameters.py`（SI 参数域）、
`definition_parts.py`（集合与引用）、`definition.py`（定义组装）、`planning.py`（案例/预算）、
`errors.py`（诊断）、`cli.py`（命令与 JSON 输出）；`__main__.py` 只装配入口。
