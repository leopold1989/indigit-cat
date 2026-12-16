# RD72 滚阻实测材料填写说明（一页）

面向试验人员。本表只整理**单一观测记录**，供离线预检；**不会**写入仿真参数，也**不会**自动批准进入 #111 试点，更不表示已标定或独立验证。

## 做什么 / 不做什么

- 保留来源单位；区分轮胎台架、道路测量、整车滑行多项式（A/B/C）。
- 不能从道路负荷常数项直接得到轮胎滚阻系数；转鼓结果不能自动当作路面目标值。
- `flat_belt` 是平带台架：试胎接触带面，不是转鼓，也不是 `flat_road`。必须留下方法差异供工程师复核，不能把平带写成路面。
- `lbf` 是磅力，不是磅质量。`lb` / `lbm` 不接受、不映射。垂向力与观测力都可原样保留 `lbf`。不换算成 N，不把力除以载荷得到滚阻系数。
- 名义载荷不是实测垂向力。没有实测载荷时 `vertical_force_per_tire` 保持 `null`，禁止用名义值补录。
- `surface_or_drum` 为 `unknown`，或 `other` 尚未澄清接触条件时，不能无提示通过。
- 本工具不实现工况修正公式，不声称法规符合性（含 UN R117）。
- 未知填 `null`；空白字符串视为未填。禁止静默编造或静默映射。
- `intended_use` 为唯一用途字段，互斥取值：`engineering_review` / `calibration` / `holdout` / `archive_only`。旧值 `calibration_holdout` 无效，绝不默映射。备注不能覆盖。单条预检**不能**发现跨批重复使用。
- **适用范围**：这里只处理单条记录的单位、测量方法和接触面。数值解析、数值物理界限、跨记录匹配不在本预检内改变。不写入试点；科学状态保持 `unvalidated`。

## 字段要点

| 字段 | 填写要点 |
| --- | --- |
| `record_id` / `source_locator` / `tire_identity` | 非空可追溯文本；纯空白不算已填；勿填本机绝对路径（CLI 会脱敏） |
| `source_category` / `test_type` | 台架 / 道路 / 整车 A/B/C 等，须与观测量角色一致 |
| `surface_or_drum` | `drum` / `flat_road` / `flat_belt` / `other` / `unknown`。平带 ≠ 转鼓 ≠ 路面。`unknown` 与未澄清的 `other` 会提示 |
| `vertical_force_*` | 每胎**实测**垂向力 ≥ 0。单位 `N` / `kN` / `kgf` / `lbf`（磅力，不是质量）。名义载荷不要填入；未知保持 null |
| `inflation_*` | 胎压 ≥ 0；`inflation_control=unknown` 会标不确定性。`regulated` 与 `capped` 是已声明的控制方式，不是实测载荷 |
| `thermal_steady_state` | `unknown` 会标不确定性 |
| `test_speed` | 必须 > 0；保留 JSON 原始数字字面量（含 mph）；与试点 60 km/h 用精确有理关系比较（m/s×18/5、mph×1.609344），**无**默认 Decimal 舍入容差、无速度补偿；两侧邻近值与未整除的长小数均会标出差异 |
| `observed_quantity` / `observed_unit` | 力可保留 `N` 或 `lbf`，原值原单位，不换算。报告型 `N/kN` 与无量纲 `1` 有换算依据时不因此结构拒绝。稳态力对应力或上述系数；转矩对 `Nm`；功率对 `W`；减速度对 `m/s^2`。普通方法配非直接量，或单独 A/B/C 分量（`N_const`、`N_per_(m/s)`、`N_per_(m/s)^2`），只提示人工核实。标量单位接标量；仅方法一致的 `ABC_tuple` 接三元数组 |
| `observed_detail` | `ABC_tuple` 必填且自洽：`F=A+Bv+Cv²` 中 A 为力、B 为力/速度、C 为力/速度²。有限组合：`A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s` 或 `A:N B:N/(km/h) C:N/(km/h)^2; speed unit km/h`（`mph` 同理）。**A/B/C 与 speed unit 须各恰好一次**；重复（含先 m/s 后 km/h）、未知量纲、大小写改变量纲、冲突、单位前缀混淆（如 `m/suffix`）、或 B/C 与自变量速度单位家族不一致 → 结构拒绝。自变量单位可与 `test_speed_unit` 不同；本工具不做换算、不推导轮胎 Crr。整套 `ABC_tuple` 还须 `test_type=coastdown_poly_ABC`；普通方法（如 `steady_force`）即使量纲写全也不视为一致 |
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

### 管道约定

成功与结构化失败的 stdout **一律**为 ASCII 安全 JSON（非 ASCII 以 `\uXXXX` 转义）。这样经 PowerShell 5.1 等默认窄编码管道传递时，原始字节仍可被 ASCII 解码，下游 `json.loads` 还原的标识与符号与源值一致。不猜测或改写宿主终端编码；错误路径同样不回显本机路径或原始自由文本。
