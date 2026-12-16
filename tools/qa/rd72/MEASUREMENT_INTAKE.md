# RD72 滚阻实测材料填写说明（一页）

面向试验人员。本表只整理**单一观测记录**，供离线预检；**不会**写入仿真参数，也**不会**自动批准进入 #111 试点。

## 做什么 / 不做什么

- 保留来源单位；区分轮胎台架、道路测量、整车滑行多项式（A/B/C）。
- 不能从道路负荷常数项直接得到轮胎滚阻系数；转鼓结果不能自动当作路面目标值。
- 本工具不实现工况修正公式，不声称法规符合性（含 UN R117）。
- 未知填 `null`，禁止静默编造；同一份记录不能同时作校验与标定两种用途。

## 字段要点

| 字段 | 填写要点 |
| --- | --- |
| `record_id` / `source_locator` | 原始记录标识与可追溯定位（文件名、报告页、台账号等；勿贴隐私） |
| `source_category` | `tire_bench` / `road_measurement` / `vehicle_coastdown_poly` / `other_documented` |
| `test_type` | 力/力矩/减速度/功率/整车 A/B/C 等；与类别一致 |
| `tire_identity` / `tire_specification` | 轮胎身份与规格；试点缺身份时任何记录都不能自动写入 |
| `vertical_force_*` | 每胎垂向力及单位（N/kN/kgf） |
| `inflation_*` | 胎压、单位、控制方式（capped/regulated/…） |
| `ambient_temperature_C` / `thermal_steady_state` | 温度与热稳态 |
| `test_speed` / `test_speed_unit` | 速度；与试点 60 km/h 不同时预检会标条件差异，不自动换算 |
| `surface_or_drum` | `drum` / `flat_road` / …；鼓面≠路面目标 |
| `observed_quantity` / `observed_unit` | 原始量与单位。报告型滚阻常用 `N/kN`；无量纲项目量用 `1`；整车用 `ABC_tuple` 与三元数组 |
| `correction_applied` / `correction_method` | 是否已修正及方法名；`true` 必须写方法 |
| `uncertainty_note` | 不确定度说明；未知也要写明“未知” |
| `intended_use` | `engineering_review` / `calibration_holdout` / `archive_only`（互斥） |

空白模板：`tools/qa/rd72/measurement.blank.json`。

## 预检命令

```text
python -B -m tools.qa.rd72_measurement_check --input <记录.json>
```

退出码：`0` 结构完整仅待工程师复核；`3` 有缺项/条件差异；`1` 结构/矛盾拒绝；`2` 读入失败。`pilot_write_approved` 恒为 `false`。
