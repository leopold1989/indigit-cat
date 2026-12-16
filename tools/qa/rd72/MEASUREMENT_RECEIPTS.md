# RD72 分批回执覆盖核对

离线、可嵌入的只读函数。操作者先按固定次序给原件编号，并自行固定每一条的 SHA-256。每一批交给既有 split 之后，只把批号、进程退出码和 stdout 原始字节交进来。本模块不新增命令行，不接收路径，不扫描目录，不启动后台任务，不重新执行 split，也不读取测量内容。

科学状态保持 `unvalidated`。`pilot_write_approved` 恒为 `false`。成功结果里 `not_executed` 与 `cannot_prove_independence` 都为真：未执行，不能证明独立。`detects_fabricated_consistent_receipts` 为 `false`：内部自洽但捏造的回执识别不了，也不验证真实执行或材料独立性。不要把覆盖结果写回试点或测量原件。不要发布原始资料。

## 共用定义

调用前先核实 split 的 schema 字面量就是 `rd72-measurement-split-1`。该字面量和 `MAX_RECORDS`（8）从 `rd72_measurement_split` 导入。`MAX_RECORD_BYTES` 与 `MAX_STRING` 从 `rd72_measurement_fields` 导入。2..64 的批次计划只调用 `rd72_measurement_batches.build_plan`，不复制分块算法。

只接受计划模式 `single_batch` 和 `block_pairs`。其它模式返回 `unsupported_mode`。stdout 的 schema 不是这个已导入的 split-1 时返回 `unsupported_schema`。

下面两张表是现有 `screen` / `main` 已经写出的字面量，用来核对回执形状。它们不是另一套 `diagnose`，也不是观测值归类。

成功判词和退出码：

| 判词 | 退出码 |
|---|---:|
| `no_definite_reuse_detected` | 0 |
| `reuse_or_conflict_for_review` | 1 |
| `insufficient_to_claim_independence` | 3 |

退出码 1 且 stdout 是输入错误对象（`ok` 为 false），以及任何退出码 2，都不计入覆盖。

告警代码和置信度沿用 split 已写出的对应关系：确定或高置信算复用/冲突，`blocking_gap` 与 `possible` 算待核。一组多索引告警保持一条，不拆成两两。

## 最小调用

```python
from tools.qa.rd72_measurement_receipts import check_receipts

order = [
    "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
    "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210",
]
receipts = (
    {"batch": 1, "exit_code": 0, "stdout": b"{...split stdout...}"},
)
result = check_receipts(order, receipts)
```

`order` 是原次序上的小写 SHA-256，长度只能是 2..64。同一个 SHA-256 可以出现在两个索引上，函数不因此拒绝；若一批里本地摘要重复，stdout 里必须仍有 `identical_raw_bytes`。复用警示按组保留。

`receipts` 按批号从 1 排好，只能迭代一次。每项只有 `batch`、`exit_code`、`stdout` 三个键。`stdout` 必须是 `bytes`，最长 65536 字节（64 KiB）。104 条上限内的告警（8 条单记录告警、最多 4 组相同字节、4 组 record_id、28 条来源、28 条关系、32 条缺口）加上 8 个记录对象和 `next_checks`，小于这个上限。超长直接拒绝，不再解析。等于 65536 仍会解析。

计划里的批次消费完之后，最多再读一项，用来判断是不是多了一批。不会把迭代器收成 list，也不会重跑 split。函数不修改 `order`，也不修改 stdout 原字节。

## 核对什么

每一批成功对象要同时对上：schema、`ok=true`、`pilot_write_approved=false`、`scientific_validation=unvalidated`、批号和顺序、`record_count`、批内一基索引 `1..k`、该位置上的 SHA 与固定次序逐个相同。同一原件（同一个 SHA-256）跨批时，`bytes_read`、`intended_use`、`single_verdict`、`record_id_present`、`source_locator_present` 必须一致。后面的批次把这些元数据换掉，就是中途换档，不算查完。

一批少项、多一项、局部索引坏了或越界、SHA 对不上、批号错序、缺一批、多一批，都不算查完，也不返回完整覆盖。

## 成功时的数量

`ok` 为 true 只表示供应的回执盖住了整份计划。`count` 是原件条数。`coverage_count` 是覆盖的批次数。`unique_pairs` 是实际不同的索引对。`pair_appearances` 是这些对在各批里出现的次数。`repeated_coverage` 是两者之差。不能用总出现代替唯一数。

60 条是 105 批、1770 个唯一对。2..8 条是一批（`single_batch`）。9 条是 3 批。64 条是 120 批。

`verdict_batch_counts` 是三种判词各自的批次数。`reuse_warning_batches` 是含确定或高置信复用/冲突告警的批号。`pending_review_batches` 是含待核告警的批号。两个列表可以同时包含同一批。`finding_counts` 按代码计条数。`multi_index_group_count` 只数索引不少于 3 的告警条数。

## 多索引不要拆成跨用途

同一 `record_id` 的告警可能把整批命中位置合成一条。`indices` 是批内位置的整组，不是逐对列表。一组里可以既有同用途的两条，又有跨用途的两条。不能把这一组按任意两条都解释成跨用途。`finding_counts` 里这种告警加 1，而不是加上组合数。

分批没有告警，也不能当成资料独立。

## 错误和边界

失败对象 `ok` 为 false，没有覆盖数量，也没有判词汇总。`error` 是固定原因。需要定位时只加 `batch`（批号）和 `index`（批内序号或次序中的位置）。不回显输入、路径、SHA 或原文。

| 情况 | `error` |
|---|---|
| 条数不是 2..64，或某一位不是 64 位小写十六进制 | `invalid_order` |
| 缺一批 | `missing_batch` |
| 批号与计划顺序不一致 | `batch_out_of_order` |
| 计划之后还有一项 | `extra_batch` |
| 批内条数不对 | `record_count_mismatch` |
| 局部索引不是按 1..k 排列 | `bad_index` |
| 索引超出 1..k | `index_out_of_range` |
| SHA 与固定次序不一致 | `digest_mismatch` |
| 同一原件后批元数据变化 | `metadata_changed` |
| JSON 重复键 | `duplicate_key` |
| NaN、Infinity 等非有限数 | `non_finite` |
| 布尔值放在整数位置 | `bool_as_int` |
| stdout 不是完整 JSON | `truncated` |
| 退出码 2 | `unreadable_not_counted` |
| 退出码 1 的输入错误对象 | `input_error_not_counted` |
| `ok` 为 false 但不是可识别的输入错误 | `anonymous_error` |
| 长于 65536 字节 | `receipt_too_long` |
| stdout schema 不是 split-1 | `unsupported_schema` |

没有新的依赖，只用已经在用的标准库。
