# 滚阻实测记录填写说明

本页只说明怎样填写**一条**观测记录，以及怎样做离线预检。预检不写入仿真参数，也不批准进入 #111 试点。科学状态保持 `unvalidated`。空白表除模式名外全部是 `null`，其中没有实测数据。

## 三条记录不要混

- `tire_bench`：轮胎台架。试验类型是 `steady` 或台架分步滑行 `stepwise_coastdown`，表面只能是 `tire_drum`。
- `tire_road`：轮胎的道路测量。试验类型是 `road_measurement`，表面是 `flat_road`。
- `vehicle_coastdown`：整车滑行多项式。试验类型同名，表面是 `flat_road`，原始量必须是 A/B/C。

台架分步滑行仍是轮胎试验，不是整车道路负荷。不能从多项式的常数项得到轮胎滚阻。转鼓结果不能当作路面目标。本工具不做转鼓、温度、速度或载荷修正，也不声称符合 UN R117 或其他法规。

已核对 UN R117 附件 6：第 6.1 节用滚阻力（牛顿）和试验载荷（千牛）定义滚阻系数，脚注仍称该系数为无量纲，第 6.4 节则要求最终结果写成 `N/kN`。这与本项目 `rolling-coefficient` 的单位 `1` 不是同一个字段。第 6.2 节的温度修正和第 6.3 节的转鼓直径修正本工具都不执行，也不据此声称法规符合性。

## 怎么填

未知一律填 `null`。不要填 0，不要用“未知”两个字代替 `null`，也不要把试点里的假设值写成实测。

`record.id` 用短的公开编号。`record.locator` 只写人能读的定位，例如台账号或报告页。不要写姓名、邮箱、电话、车架号、证件号、本机路径、口令或命令。预检不会打开、下载或执行这段文字。

轮胎填写品牌、型号、规格标记和 DOT 代号。每胎垂向力只接受 `N` 或 `kN`，不要填 kg、kgf 或 lbf。胎压可用 `kPa`、`Pa`、`bar`、`psi`，控制方式是 `capped` 或 `regulated`。温度保留 `C`、`K` 或 `F`，热状态是 `steady`、`warming` 或 `not_steady`。

速度保留 `km/h`、`m/s` 或 `mph`。本题对照速度是 60 km/h。单位不是 `km/h`，或数值不是 60，都只报告差异，不换算。

表面是 `flat_road` 或 `tire_drum`。转鼓直径用米；道路记录里这一项必须是 `null`。不要先把英寸换算后再填入。坡度填 `level` 或 `not_level`，风填 `calm` 或 `not_calm`。本题是平路、无风。

| family | 单位 | 含义 |
| --- | --- | --- |
| `crr_dimensionless` | `1` | 无量纲滚阻系数 |
| `rrc_n_per_kn` | `N/kN` | 报告型滚阻系数 |
| `force_n` | `N` | 滚阻力，不是系数 |
| `vehicle_abc` | 见下 | 整车 A+Bv+Cv² |

多项式不要填标量 `value`。A 用 `N` 或 `lbf`；B 用 `N/(m/s)`、`lbf/mph` 或 `N/(km/h)`；C 用 `N/(m/s)^2`、`lbf/mph^2` 或 `N/(km/h)^2`。

`correction.applied` 为 false 时，方法必须是 `null`。为 true 时只写方法名称，工具不重算。`purpose.calibration` 和 `purpose.holdout` 只能有一个为 true，同一条记录不能既标定又留出。不确定度可以只写 `note`，也可以写与原始量相同单位的数值。三项都是 `null` 表示不确定度未知。

## 预检

```text
python -B -m tools.qa.rd72_measurement_check --input <记录.json>
```

空白表：`tools/qa/rd72/measurement.blank.json`。

| 退出码 | 含义 |
| --- | --- |
| 0 | 字段齐全，且没有矛盾和条件差异。这仍只是待工程师复核，不是批准 |
| 1 | 有缺项、矛盾或条件差异 |
| 2 | 读不了文件、超限、重复键、结构不对、单位或枚举非法、非有限数、布尔冒充数值、隐私或命令文本 |

输出是一行 JSON。`pilot_write_allowed` 恒为 false，`derived_crr` 恒为 null，`approval` 恒为 `not_approved`，`regulatory_compliance` 恒为 null。不要把输出贴回试点定义。
