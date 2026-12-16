# RD72 滚阻实测材料填写说明（一页）

面向试验人员。本表只整理**单一观测记录**，供离线预检；**不会**写入仿真参数，也**不会**自动批准进入 #111 试点，更不表示已标定或独立验证。

## 做什么 / 不做什么

- 保留来源单位；区分轮胎台架、道路测量、整车滑行多项式（A/B/C）。
- 不能从道路负荷常数项直接得到轮胎滚阻系数；转鼓结果不能自动当作路面目标值。
- 本工具不实现工况修正公式，不声称法规符合性（含 UN R117）。
- 未知填 `null`；空白字符串视为未填。禁止静默编造。
- `intended_use` 为唯一用途字段，互斥取值：`engineering_review` / `calibration` / `holdout` / `archive_only`。旧值 `calibration_holdout` 无效，绝不默映射。备注不能覆盖。单条预检**不能**发现跨批重复使用。

## 字段要点

| 字段 | 填写要点 |
| --- | --- |
| `record_id` / `source_locator` / `tire_identity` | 非空可追溯文本；纯空白不算已填；勿填本机绝对路径（CLI 会脱敏） |
| `source_category` / `test_type` | 台架 / 道路 / 整车 A/B/C 等，须一致 |
| `vertical_force_*` | 每胎垂向力 ≥ 0 |
| `inflation_*` | 胎压 ≥ 0；`inflation_control=unknown` 会标不确定性 |
| `thermal_steady_state` | `unknown` 会标不确定性 |
| `test_speed` | 必须 > 0；保留 JSON 原始数字字面量；与试点 60 km/h 任何差异都会报告，无容差、不修正 |
| `observed_quantity` / `observed_unit` | 标量单位接标量；仅 `ABC_tuple` 接三元数组 |
| `observed_detail` | `ABC_tuple` 必填：`A:<单位> B:<单位> C:<单位>; speed unit <km/h\|m/s\|mph>` |
| `intended_use` | 标定与留出分开声明；勿用备注伪装双用途 |

空白模板：`tools/qa/rd72/measurement.blank.json`。

## 预检命令与退出码

```text
python -B -m tools.qa.rd72_measurement_check --input <记录.json>
```

| Exit | 含义 |
| --- | --- |
| 0 | 结构完整且无条件差异 → 仅待工程师复核（仍非批准写入） |
| 3 | 结构可解析但有缺项 **或** 条件差异/可见不确定性 |
| 1 | 结构、单位或语义矛盾拒绝，或非法 JSON / 越界数值 |
| 2 | 读入失败 |

`pilot_write_approved` 恒为 `false`。输出含 `bytes_read`；私人路径型 `record_id` 不回显。
