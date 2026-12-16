# RD72 Measurement Split（标定 / 留出复用筛查）

只读小工具：在**写入试点或实车之前**，对两份或多份已有单记录测量表单做跨用途复用筛查。复用 #172 的有限读取、`parse_record_bytes` 与 `diagnose`；不扫描目录，不把 `source_locator` 当路径或 URL 打开。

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
| `records[].sha256` | 原始字节摘要 |
| `records[].intended_use` | 解析后的用途 |
| `records[].single_verdict` | 该条 `diagnose` 结论 |
| `findings[]` | 复用/缺口条目（`code` / `confidence` / `indices` / `reason`） |
| `verdict` | 总览（见下） |
| `next_checks` | 人工核对项 |

**不输出**文件名、路径、`source_locator` 原文、`notes` 或其它自由文本来源。

### 判定要点

- **确定**：相同原始字节；同一 `record_id` 同时出现在 `calibration` 与 `holdout`；批次内重复 `record_id`。
- **高/可能**：标定与留出共享高度相同的观测+工况指纹；相同来源定位（可能是同原件不同试次）。
- **单独相同标量或相同轮胎身份 ≠ 复用。**
- **仅 ID 不同不能宣布独立**；缺身份/来源/单位/工况 → `insufficient_to_claim_independence` 类缺口。

### 退出码

| 码 | 含义 |
|---:|---|
| 0 | 未发现确定/高置信复用旗标（仍非科学通过） |
| 1 | 发现确定或高置信复用/冲突，或参数/预算错误 |
| 2 | 输入不可读 |
| 3 | 仅有缺口/低置信，不足以声称独立 |

单记录行为仍以 `rd72_measurement_check` 为准；本工具只读其接口。
