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
- **高**：标定与留出同时满足：轮胎身份相同；`inflation_control` 同为已知值（`capped` / `regulated` / `not_applicable`，不含 `unknown` 或缺失）；`thermal_steady_state` 同为 `steady` 或 `not_steady`（不含 `unknown` 或缺失）；`tire_specification` 均有且相同；垂向力与单位、充气压力与单位双方都有且按下列纯倍率相等；温度、路面种类与说明、修正及修正方法、试验类型、来源类别相同；观测值精确相等或属于允许的纯倍率。
- **不是高度相似**：`unknown` / 缺失、两份都缺垂向力或都缺胎压、同一 `record_id` 但规格冲突、不同充气控制或热状态、不同温度 / 路面说明 / 修正方法、很接近但不相等的数。缺资料仍按条保留人工复核（`indices`、`blocking_gap` 或单份待查），不把单份 pending 当成禁止一切高相似比较。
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

单记录行为仍以 `rd72_measurement_check` 为准；本工具只读其接口，不修改预检实现。
