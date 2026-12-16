# RD72 Measurement Split（标定 / 留出复用筛查）

只读小工具：在**写入试点或实车之前**，对两份或多份已有单记录测量表单做跨用途复用筛查。复用 #172 的有限读取、`parse_record_bytes` 与 `diagnose`；不扫描目录，不把 `source_locator` 当路径或 URL 打开。数值等价比较见 `rd72_measurement_match`：同单位用精确有理数（含尾随零与科学计数）；仅下列纯倍率可跨单位。比较不改写原件，原始字节 SHA 与换算无关。

科学状态保持 `unvalidated`。`pilot_write_approved` 恒为 `false`。本工具**不能**证明独立，也不能当作科学验证通过。

## 命令

```text
python -B -m tools.qa.rd72_measurement_split --record A.json --record B.json
python -B -m tools.qa.rd72_measurement_split --record a.json --record b.json --record c.json
```

上限：最多 **8** 条 `--record`；单条仍受 #172 `MAX_RECORD_BYTES`（65536）约束；批次总字节 ≤ `8 × 65536`。每条输入只读一次。

## 输出（无路径 / 无自由文本来源 / 无备注）

成功时 stdout JSON（`schema=rd72-measurement-split-1`）含：

| 字段 | 含义 |
|---|---|
| `records[].index` | 输入顺序（从 1 起） |
| `records[].sha256` | 原始字节摘要（独立于数值归一） |
| `records[].intended_use` | 解析后的用途 |
| `records[].single_verdict` | 该条 `diagnose` 结论（与单份工具一致） |
| `findings[]` | 复用/缺口/单份拒绝条目（`code` / `confidence` / `indices` / `reason`） |
| `verdict` | 总览（见下） |
| `next_checks` | 人工核对项 |

**不输出**文件名、路径、`source_locator` 原文、`notes` 或其它自由文本来源。

### 判定要点

- **确定**：相同原始字节；同一 `record_id` 同时出现在 `calibration` 与 `holdout`；批次内重复 `record_id`；单份 `reject_structure` 传入批次。这些告警与高度相似分开保留。
- **高**：标定与留出同时满足：轮胎身份相同；`inflation_control` 同为已知值（`capped` / `regulated` / `not_applicable`，不含 `unknown` 或缺失）；`thermal_steady_state` 同为 `steady` 或 `not_steady`（不含 `unknown` 或缺失）；`tire_specification` 均有且相同；垂向力与单位、充气压力与单位双方都有且按下列纯倍率相等；温度与路面说明相同；接触、试验类型、来源类别都是**已明确条件**且相同；测量说明相同或两边都没有；观测值在预算内精确相等或属于允许的纯倍率。一致的已知方法、单位和物理定义仍保留这条强告警。
- **三层不要并成一层**。合法枚举（解析器接受的 `unknown`、`other`、`other_documented`、`test_type=other`）只说明字面值允许出现。已明确条件才是 `drum` / `flat_road` / `flat_belt`、具体试验类型（不含 `other`）、具体来源类别（不含 `other_documented`）。相同物理定义要求单位角色一致，且 `observed_detail` 两边都空或逐字相同。方法或边界无法证明时关系是 `incomplete` 或 `inconclusive`：保留单份人工复核与缺口，不报高度相似，不宣称独立，也不以退出码 0 放行。
- **不是高度相似**：两边同为 `unknown` 或 `other` 接触、同为 `test_type=other`、同为 `other_documented`、测量说明不同（例如 raw 与 adjusted）、两份都缺垂向力或都缺胎压、同一 `record_id` 但规格冲突、不同充气控制或热状态、不同温度 / 路面说明 / 修正方法、很接近但不相等的数、超出指数预算的数。缺资料仍按条保留人工复核（`indices`、`blocking_gap` 或单份待查），不把单份 pending 当成禁止一切高相似比较。不按自然语言相似度对齐说明，输出不含说明原文。
- **接触与力的单位**。比较层把 `flat_belt` 当作已明确接触，与 `drum`、`flat_road` 互不合并；两份都是平带且其余已明确条件一致时仍可高度相似。`lbf` 只在同单位下精确比较，不换算成 N，不与 `N/kN` 或无量纲 `1` 当成同一个 FR/FZ 方法，不新增修正公式。#200 的单条解析器当时不接受 `flat_belt` 与 `lbf`，那已不是现状。当前分支实测：单条检查接受合成平带和垂向力 `lbf`（退出 3，`condition_gaps_for_review`，`pilot_write_approved=false`，stderr 为空）。两份平带且垂向力同为 `lbf`、其余已明确条件一致时，拆分命令退出 1，给出 `highly_similar_observation_cross_use`，并保留单份待查；科学状态仍是 `unvalidated`。平带与转鼓、平带与 `flat_road` 都不报高度相似。同单位 `lbf` 只按精确值比较；垂向力 `lbf` 对 `N`，以及观测 `lbf` 对 `N/kN` 或无量纲 `1`，都是 `unsupported_unit_comparison`，不换算。`lb` 与 `lbm` 仍被拒绝且不映射。没有新增 `lbf`/`N` 或 `psi`/`kPa` 换算（`psi` 对 `kPa` 仍是未支持的单位对）。
- **指数预算**。比较前用记录本身的十进制元组。系数位数或十的幂超过既有 `|n| < 1e100` 预算（大于 100）时不构造大分母，标为未确定，不把原值收成 0，也不判相等。预算内仍精确比较，`0.011`、`0.0110`、`1.1e-2` 保持高度相似。
- **纯倍率**（`Decimal`→`Fraction`，无 float 容差，不依赖 Decimal 默认精度）：`4 kN = 4000 N`；`2.1 bar = 210 kPa`；`72 km/h = 20 m/s`。无量纲 `0.011` 与 `11 N/kN` 只在 `source_category`、`test_type`、`observed_detail` 都相同时按 1000 倍对齐。
- **不猜测**：`kgf`、`psi`、`mph`、其它观测单位对，以及 A/B/C 不同速度家族，不做换算。跨用途记 `unsupported_unit_comparison`（`possible`）：既不是高度相同，也不证明独立。同一单位（含这些单位）和同一 A/B/C 家族仍按精确有理数比较。
- **拒绝记录不参与高度相似比对。** 单独相同标量或相同轮胎身份 ≠ 复用。
- **仅 ID 不同不能宣布独立**；缺身份/来源/单位/工况或单份待查 → `insufficient_to_claim_independence` 类缺口。输出不含身份自由文本、规格原文或路径。

### 退出码

| 码 | 含义 |
|---:|---|
| 0 | 未发现确定/高置信复用旗标（仍非科学通过） |
| 1 | 发现确定或高置信复用/冲突、单份结构拒绝，或参数/预算错误 |
| 2 | 输入不可读 |
| 3 | 仅有缺口/低置信/单份待查，不足以声称独立 |

### 批次材料预检失败时的序号

某一条输入在读取或解析失败时，stdout 仍只输出一条 JSON，stderr 为空。`error` 文本、退出码、`ok=false` 和 `pilot_write_approved=false` 与原来相同。能确定失败条目时增加 `record_index`：从 1 起，与成功结果的 `records[].index` 使用同一输入顺序。

读到第一条此类失败就返回，不打开后面的文件，也不把已经读入的记录做成 `records` / `findings`。序号不是路径、文件名、`record_id`、来源、备注或原文。

不能归到某一条的错误不写 `record_index`。这包括 `--record` 少于 2 条或多于 8 条、缺少参数和无法识别的选项。批次累计字节超限仍只报告 `total_byte_budget_exceeded`。

单记录行为仍以 `rd72_measurement_check` 为准。批次从同一次预检取出结构化物理原因，不另写规则，不解析提示句，也不把同一条原件再诊断一次。

## 可选：按记录解释物理原因

默认命令不带开关。成功和失败（含参数错误、坏记录序号、预算拒绝）的 stdout / stderr 与未加开关时逐字节相同。开关不能授权写入：`pilot_write_approved` 仍为 `false`，科学状态仍是 `unvalidated`。

操作者要看每条已经触发的物理原因时，在原命令上加**一次**精确的 `--explain-conditions`。它不进入 `-h`，因此原用法行不变。重复两次会拒绝，退出码 1，stdout 为 `repeated_explain_conditions`，不回显路径或原文。赋值形式（`--explain-conditions=true`）和缩写仍是无法识别的参数。

```text
python -B -m tools.qa.rd72_measurement_split --explain-conditions --record cal.json --record hold.json
```

只给**实际触发**的 `records[]` 增加 `physical_reasons`。这是短数组，按下面的固定顺序去重。没触发的条目没有该字段，不是空数组，也不是 null。数组里只有代码，没有原值、单位、路径、哈希、温度文字、输入原文或推断来源。缺失不当作零。压力基准未知，不做换算。

| 代码 | 已有事实 | 处理方向 |
|---|---|---|
| `below_absolute_zero` | 低于绝对零度 | 保留 `single_record_reject_structure`，同时给出这条矛盾。不要把该条拿去作高度相似比较。 |
| `equals_absolute_zero` | 恰等于绝对零度 | 边界交给人工复核。不是舒适区，也不是轮胎温度门槛。 |
| `zero_load` | 零载荷 | 不能做比值分母。缺失不是零，不要补成零。 |
| `zero_pressure` | 零压力 | 压力基准未注明，不要换算，不要推断基准。 |
| `negative_resistance_ratio_sign` | 负阻力比，符号待确认 | 保留原记录，不取绝对值。先核对符号定义。 |

复用告警保持独立。零载荷、零压力或负阻力比的同一观测分到 `calibration` 和 `holdout` 时，仍然同时有 high 复用疑点和每条 `blocking_gap`，对应记录上再看到具体代码。低于绝对零度仍是结构拒绝，再加上 `below_absolute_zero`。看到代码不等于独立，也不等于可以写入试点。

### 合成示例

两条合成记录，垂向力都写成零，其余已明确条件相同，一条 `calibration`、一条 `holdout`。不是实验室原件。命令即上一节。退出码 1。下面只摘录原因和复用字段：

```json
{
  "pilot_write_approved": false,
  "scientific_validation": "unvalidated",
  "verdict": "reuse_or_conflict_for_review",
  "records": [
    {
      "index": 1,
      "intended_use": "calibration",
      "single_verdict": "condition_gaps_for_review",
      "physical_reasons": ["zero_load"]
    },
    {
      "index": 2,
      "intended_use": "holdout",
      "single_verdict": "condition_gaps_for_review",
      "physical_reasons": ["zero_load"]
    }
  ],
  "findings": [
    {
      "code": "single_record_pending_review",
      "confidence": "blocking_gap",
      "indices": [1]
    },
    {
      "code": "single_record_pending_review",
      "confidence": "blocking_gap",
      "indices": [2]
    },
    {
      "code": "highly_similar_observation_cross_use",
      "confidence": "high",
      "indices": [1, 2]
    }
  ]
}
```

处理：每条 `zero_load` 单独看，零不能做分母，不要把缺失填成零；跨用途高度相似仍交给人工核对。不要因为多了原因代码就宣称独立或写入试点。
