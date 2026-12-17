# 成对总滚阻力差的选型临界

RD72-G106。标签：`assumed` / `analytical` / `unvalidated`。

这是产品接入前的固定解析参照。输入只有公开 pilot `tools/qa/rd72/pilot.json`（SHA-256 `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`，`study_identity` `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`）。牛顿和瓦特由该文件里的十进制字面值按有理数直接算出。案例 ID 来自同一次 `plan` 的身份输出，不参加力的比较。本文不新增运行入口，不改冻结输入，也不把生产比较模块的输出当作期望值。

## 1. 符号、车体 +X 和判据

车体 +X 向前。滚阻力作用在车辆上，沿 +X 的分量 `rolling_x_N` 为负，与前进方向相反。`R_roll` 是这个分量的大小，单位 N：

```text
R_roll = -rolling_x_N
```

气动阻力大小为 `R_aero = (1/2) * rho * CdA * v^2`，单位 N。阻力功率为 `P = (R_roll + R_aero) * v`，单位 W。这与 `P = -(rolling_x_N + aero_x_N) * v` 是同一个数。

固定条件取 pilot 的正向初速、无风、平路、初始时刻、油门为零、制动为零。初速用工况里的 `initial-speed` 十进制本身。`v60` 用 `16.666666666666668`，`v100` 用 `27.77777777777778`。`50/3` 和 `250/9` 是另一组有理数，不代入。两方案的 CdA 用 pilot 的方案差：减重方案沿用基准 `0.65 m²`，降风阻方案为 `0.62 m²`，差 `0.03 m²`。空气密度用基准 `1.225 kg/m³`。

```text
S = R_roll,lower_drag - R_roll,lighter          单位 N
D = P_lighter - P_lower_drag                     单位 W
```

`S > 0` 表示减重方案的滚阻力大小更小。`D > 0` 表示降风阻方案的阻力功率更小。用有符号的 +X 分量时，与 S 相等的顺序是 `rolling_x_lighter - rolling_x_lower_drag`。把两个 `rolling_x` 按降风阻减减重来减，得到的是 `-S`。

在上述条件下：

```text
D = -S * v + (1/2) * rho * (CdA_lighter - CdA_lower_drag) * v^3
S* = (1/2) * rho * (CdA_lighter - CdA_lower_drag) * v^2
D = (S* - S) * v
```

比较只使用 S、该初速、空气密度和两方案 CdA 差：

| 比较 | D | 选型 |
|---|---|---|
| `S > S*` | 负 | `lighter` |
| `S < S*` | 正 | `lower_drag` |
| `S = S*` | 零 | `tie` |

Crr 和 50 kg 不进入这张比较。重力 `9.80665 m/s²` 只在下面的名义回代里出现；它是与既有解析对照相同的标准重力，pilot JSON 里没有这个字段。

## 2. 名义标签、重复计力和 #270 的额外阻力

`v60_rr10` 与 `v60_rr12` 共用同一个初速十进制，差别只是假设滚阻标签 `0.01` 和 `0.012`。`v100` 同样。一个已经交给工程师的 `(v, S)` 是一次观测，该速度只有一个 `S*`。两个标签各自由质量差合成一个名义力：

```text
S_label = Crr_label * (1600 - 1550) * 9.80665
```

这是假设的回代，不是对同一个 S 的第二次测量。同一个 S 不按两个标签各判一次。

观测 S 已经是两次整车滚阻力大小之差，载荷效应在这个差里面。`Crr * 50 kg * 9.80665` 是同一差值在某个假设 Crr 下的模型。把它再加到 S 上，载荷就计了两次。`|S|` 丢掉 `lower_drag` 减 `lighter` 的顺序，也不能代替 S。

在 `v60`、标签 `0.01` 上，名义 S 是 `4.903325 N`，小于 `S*`，选型 `lower_drag`。再加一次同一名义项得到 `9.80665 N`，大于 `S*`，若拿去比较会变成 `lighter`。`9.80665 N` 不是选型输入。另外三个名义点加倍后选型碰巧不变，加倍值仍然不作为输入。

#270 的额外阻力是另一件事。它的定义是 `tie_extra_lighter_N = -(P_lighter - P_lower_drag) / v`，也就是 `-D / v`。正号表示再给减重方案加阻力，减重方案更吃亏；负号表示要减少它的阻力。这个数是沿阻力方向的大小，不是车体 +X 的力分量。在本节假设下它等于 `S - S*`：这是在滚阻力差已经等于 S、气动差已经等于 pilot 的 CdA 差时，还要加在减重方案上才能让功率持平的阻力。S 是两车滚阻力大小之差。二者只在 `S* = 0` 时相等，而这里的 `S*` 为正。名义回代点上，`S_label - S*` 与用名义功率算出的 #270 量重合，说明两种记账在名义点会合；这个重合不表示可以把额外阻力加进 S。

## 3. 两个临界和四个名义回代

`S*` 由 JSON 初速直接算出，是有尽十进制。下面的十进制是精确值，比较用这个值的有理数，不用二进制浮点。

| 速度标签 | JSON 初速 m/s | `S*` N |
|---|---|---|
| v60 | `16.666666666666668` | `5.104166666666667483333333333333366` |
| v100 | `27.77777777777778` | `14.17824074074074300925925925925935` |

相邻十进制是最后一位加减 1。小于 `S*` 的一端选型 `lower_drag`，大于 `S*` 的一端选型 `lighter`。这些端点和 `S*` 在 binary64 里是同一个值；浮点相等不产生 `tie`。

| 速度 | 下端 N | 上端 N |
|---|---|---|
| v60 | `5.104166666666667483333333333333365` | `5.104166666666667483333333333333367` |
| v100 | `14.17824074074074300925925925925934` | `14.17824074074074300925925925925936` |

四个名义值用两条路径核算，结果相同。路径 A 是 `Crr * 50 * 9.80665`。路径 B 先分别算整车滚阻力大小再相减。名义 S 不含速度，所以两个速度的牛顿数相同；选型和功率差随各自的 `S*` 改变。

| 标签 | 减重方案 `R_roll` N | 降风阻方案 `R_roll` N | 路径 B 的差 N | 路径 A N |
|---|---:|---:|---:|---:|
| 0.01 | 152.003075 | 156.9064 | 4.903325 | 4.903325 |
| 0.012 | 182.40369 | 188.28768 | 5.88399 | 5.88399 |

对应的 +X 分量是上面两个大小的相反数。例如标签 0.01：`rolling_x_lighter = -152.003075 N`，`rolling_x_lower_drag = -156.9064 N`，`(-152.003075) - (-156.9064) = 4.903325 N`。

| 工况 | 名义 S N | 选型 | 被排除的加倍值 N | 加倍后若误用 |
|---|---:|---|---:|---|
| `v60_rr10` | 4.903325 | `lower_drag` | 9.80665 | 会变成 `lighter` |
| `v60_rr12` | 5.88399 | `lighter` | 11.76798 | 仍是 `lighter` |
| `v100_rr10` | 4.903325 | `lower_drag` | 9.80665 | 仍是 `lower_drag` |
| `v100_rr12` | 5.88399 | `lower_drag` | 11.76798 | 仍是 `lower_drag` |

无量纲回代是 `k = S / (50 * 9.80665)`。四个名义 S 回代得到标签本身，`0.01` 与 `0.012`。临界系数是 `k* = S* / (50 * 9.80665)`，分母含 `9.80665`，不是有尽短十进制，以 JSON 里的分数为准。`k` 是系数。把 `k * 50 * 9.80665` 再加回 S，就是上一节排除的第二次滚阻力。

功率也走两条路径：两车分别算 `P` 再相减，以及 `D = (S* - S) * v`。两条路径的有理数相同，分数在下面的 JSON 里。

四个工况的案例身份：

| 工况 | lighter case | lower_drag case |
|---|---|---|
| `v60_rr10` | `006ae6951e83bd0f0942fb4506d784cb521103981d96074dec03a94344959d6a` | `842fe648e460b13b5fcadc0b3623f87c9c4be2c01678e9cbc53d2062badfbd60` |
| `v60_rr12` | `7700d7393cdf6395a1265ff12486b54536ec35b72cc36c56961198670e7eb3a3` | `d6d5fe1378ff08d3f9d5f46a4ec3cdf87488a90b68e6f7592f8432037a979ce4` |
| `v100_rr10` | `4a0db642c4beedb07bb5c5bf65eafea50f54d198a78e2bc705e7f2e5a64f8233` | `26359d732a41e4946ad82923b2c9b3d9cb7fd601c41662ea185699ccd823d384` |
| `v100_rr12` | `28a46aeda46071c1e3cf005689d2c86e13855d752a76e62f75412dfefa2fedba` | `70550784174e55cc7abdd68836eab0aacddbe344fb8ca01480afbe517ae2cb28` |

## 4. 每个速度上的例子

闭区间相对 `S*` 使用这些关系。缺两端是 `unknown`。高端小于低端是 `illegal`。区间缩成 `S*` 这一点是 `only tie`。整个区间严格在 `S*` 一侧是 `strictly one side`。一端等于 `S*`、其余在同一侧是 `touches boundary`。`S*` 落在开区间内部是 `crosses`。只有 `strictly one side` 和 `only tie` 有单一稳定选型。

| 例子 | 输入 | 关系 | 稳定选型 |
|---|---|---|---|
| 无量纲系数回代 | 名义 S 与 `S*` 各自除以 `50 * 9.80665` | 名义 `k` 等于标签；`k*` 见分数 | 不把回代力再加到 S 上 |
| 有理数临界点 | `S = S*` | `only tie` | `tie` |
| 相邻十进制下端 | 上一节的下端，零宽 | `strictly one side` | `lower_drag` |
| 相邻十进制上端 | 上一节的上端，零宽 | `strictly one side` | `lighter` |
| 负 S | `S = -(S* + 1 N)` | `strictly one side` | `lower_drag`；`\|S\|` 会选 `lighter`，绝对值排除 |
| 未知 | 两端都缺 | `unknown` | 无 |
| 恰好端点 | `[S*, S* + 1 N]` | `touches boundary` | 无；端点为 `tie`，更大的值选 `lighter` |
| 严格跨界 | `[S*/2, 3S*/2]` | `crosses` | 无 |
| 零宽 | 名义点 `4.903325 N` | `strictly one side` | `lower_drag`；这不是 `S*` 那个点 |
| 反向 | 区间写成 `[5.88399 N, 4.903325 N]` | `illegal` | 无；不先排序再选型 |
| 极窄 | `[S* - 10^-60 N, S* + 10^-60 N]` | `crosses` | 无；宽度 `2 * 10^-60 N`，两端与 `S*` 的 binary64 相同 |
| 跨两种名义 | `[4.903325 N, 5.88399 N]` | v60 为 `crosses`；v100 为 `strictly one side` | v60 覆盖 `lower_drag` 与 `lighter`；v100 稳定为 `lower_drag` |

反向还有一种力的顺序。把标签 `0.012` 的两个大小减反，得到 `-5.88399 N`。这个数不是 S。在 v60 上，真 S 选 `lighter`，减反后若拿去比较会变成 `lower_drag`。在 v100 上两种算法都得到 `lower_drag`；选型碰巧相同，不说明减反的顺序可以用。

v60 的两个名义标签本来就选不同方案，所以盖住两个名义 S 的区间跨过 `S*`。v100 的两个标签都选 `lower_drag`，盖住两个名义 S 仍然整段在 `S*` 下方。盖住两个标签，本身不等于出现两种选型。

## 5. 哪些量不能当作 S

代入 S 的数是两次整车滚阻力大小之差，单位 N，顺序是降风阻方案减减重方案。下面这些量要先由人核对，不能直接代入：

| 交来的量 | 处理 |
|---|---|
| 转鼓主轴力 | 轴上的台架力，不是两套整车滚阻力大小之差 |
| 单轮力 | 一个车轮的力，不是整车合计 |
| 滑行总路阻 | 滚阻、气动和其他路阻混在一起 |
| 力差的绝对值 | 丢掉规定的相减顺序 |
| 载荷差的千克数 | 质量，单位不是 N；50 kg 也不是 S |
| 未知单位 | 先核对单位 |
| 两侧温压、轮位、速度或接触方法不同 | 先核对条件 |
| #270 的额外阻力 | 把已有功率差补到持平的力，不是这对滚阻力差 |

可以代入的配对观测要同时具备：两个数都是整车滚阻力大小并且单位是 N；速度相同，而且就是该临界使用的那条 JSON 初速；轮胎、胎压、温度、轮位和接触方法相同；平路、无风、初始、无驱动、无制动；相减顺序是降风阻方案减减重方案；所判断的 CdA 差是 pilot 的 `0.03 m²`。

下面这些推断不成立：同一速度的两个 rr 标签是对同一个 S 的两次测量；观测 S 还要再加 `Crr * 50 kg * g`；绝对值、主轴力、单轮力、滑行总路阻或千克差可以代入；额外阻力就是 S 或可以加到 S 上；`60/3.6` 与 `100/3.6` 可以替换 JSON 初速；binary64 把相邻十进制收成同一个数就是持平；写反的区间可以先排序再选型；符号用反后选型碰巧相同就说明符号可用。

这里只给出上述假设下的代数选型。它不是标定，不是验证，不是整段能耗，不是设备精度要求，也不是原型车性能承诺。`scientific_validation` 保持 `unvalidated`，`results` 保持 `unknown`。

## 6. 机器可读小表

下面这份 JSON 是受审的小表。分数是已约分的 `分子/分母`。案例 ID、两条力路径、两条功率路径、临界与标签换算速度之差、60 位相邻十进制和每个例子的区间都在里面。60 位相邻端是 `S*` 加减 `10^-60 N`；因为 `S*` 在 33 位或 32 位已经终止，60 位表示只是在末尾补零后再进退一位。

```json
{
  "schema": "rd72-paired-force-reference-1",
  "source": "assumed",
  "scientific_validation": "unvalidated",
  "results": "unknown",
  "study_id": "planning_comparison_1216",
  "study_identity": "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933",
  "pilot_sha256": "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38",
  "body_axis": "+X forward",
  "rolling_x_sign": "negative; the force on the vehicle opposes forward motion",
  "R_roll": "positive magnitude, -rolling_x_N, unit N",
  "S": "R_roll_lower_drag - R_roll_lighter",
  "S_positive": "the lighter scheme has the smaller rolling magnitude",
  "D": "P_lighter - P_lower_drag",
  "D_positive": "lower_drag has the smaller resistance power",
  "S_critical": "(1/2) * rho * (CdA_lighter - CdA_lower_drag) * v^2",
  "decision": "S > S* => lighter; S < S* => lower_drag; S = S* => tie",
  "constants": {
    "gravity_m_s2": "196133/20000",
    "gravity_decimal": "9.80665",
    "gravity_source": "fixed standard gravity; not a pilot.json field",
    "rho_kg_m3": "49/40",
    "rho_decimal": "1.225",
    "mass_lighter_kg": "1550",
    "mass_lower_drag_kg": "1600",
    "cda_lighter_m2": "0.65",
    "cda_lower_drag_m2": "0.62",
    "delta_cda_m2": "0.03"
  },
  "criticals": [
    {
      "speed_label": "v60",
      "speed_decimal": "16.666666666666668",
      "speed_fraction": "4166666666666667/250000000000000",
      "label_conversion_m_s_not_used": "50/3",
      "S_critical_N": "2552083333333333741666666666666683/500000000000000000000000000000000",
      "S_critical_decimal_N": "5.104166666666667483333333333333366",
      "S_critical_decimal_places": 33,
      "equivalent_crr": "364583333333333391666666666666669/35023750000000000000000000000000000",
      "adjacent_lower_decimal_N": "5.104166666666667483333333333333365",
      "adjacent_upper_decimal_N": "5.104166666666667483333333333333367",
      "adjacent_lower_60_N": "5.104166666666667483333333333333365999999999999999999999999999",
      "adjacent_upper_60_N": "5.104166666666667483333333333333366000000000000000000000000001",
      "adjacent_decimals_same_binary64": true,
      "S_critical_minus_label_conversion_N": "1225000000000000049/1500000000000000000000000000000000"
    },
    {
      "speed_label": "v100",
      "speed_decimal": "27.77777777777778",
      "speed_fraction": "1388888888888889/50000000000000",
      "label_conversion_m_s_not_used": "250/9",
      "S_critical_N": "283564814814814860185185185185187/20000000000000000000000000000000",
      "S_critical_decimal_N": "14.17824074074074300925925925925935",
      "S_critical_decimal_places": 32,
      "equivalent_crr": "40509259259259265740740740740741/1400950000000000000000000000000000",
      "adjacent_lower_decimal_N": "14.17824074074074300925925925925934",
      "adjacent_upper_decimal_N": "14.17824074074074300925925925925936",
      "adjacent_lower_60_N": "14.178240740740743009259259259259349999999999999999999999999999",
      "adjacent_upper_60_N": "14.178240740740743009259259259259350000000000000000000000000001",
      "adjacent_decimals_same_binary64": true,
      "S_critical_minus_label_conversion_N": "1225000000000000049/540000000000000000000000000000000"
    }
  ],
  "nominal_back_substitution": [
    {
      "scenario_id": "v60_rr10",
      "speed_label": "v60",
      "speed_decimal": "16.666666666666668",
      "crr_label": "0.01",
      "lighter_case_id": "006ae6951e83bd0f0942fb4506d784cb521103981d96074dec03a94344959d6a",
      "lower_drag_case_id": "842fe648e460b13b5fcadc0b3623f87c9c4be2c01678e9cbc53d2062badfbd60",
      "R_roll_lighter_N": "6080123/40000",
      "R_roll_lower_drag_N": "196133/1250",
      "R_roll_lighter_decimal_N": "152.003075",
      "R_roll_lower_drag_decimal_N": "156.9064",
      "rolling_x_lighter_N": "-6080123/40000",
      "rolling_x_lower_drag_N": "-196133/1250",
      "S_from_vehicle_forces_N": "196133/40000",
      "S_from_mass_split_N": "196133/40000",
      "S_decimal_N": "4.903325",
      "paths_equal": true,
      "D_from_vehicle_powers_W": "418420138888890623751388888889093055555555555561/125000000000000000000000000000000000000000000000",
      "D_from_S_W": "418420138888890623751388888889093055555555555561/125000000000000000000000000000000000000000000000",
      "power_paths_equal": true,
      "choice": "lower_drag",
      "k_recovered": "1/100",
      "k_decimal": "0.01",
      "S_double_counted_rejected_N": "196133/20000",
      "S_double_counted_decimal_N": "9.80665",
      "double_counted_choice_if_misused": "lighter",
      "double_count_changes_choice": true,
      "tie_extra_lighter_resistance_N": "-100420833333333741666666666666683/500000000000000000000000000000000"
    },
    {
      "scenario_id": "v60_rr12",
      "speed_label": "v60",
      "speed_decimal": "16.666666666666668",
      "crr_label": "0.012",
      "lighter_case_id": "7700d7393cdf6395a1265ff12486b54536ec35b72cc36c56961198670e7eb3a3",
      "lower_drag_case_id": "d6d5fe1378ff08d3f9d5f46a4ec3cdf87488a90b68e6f7592f8432037a979ce4",
      "R_roll_lighter_N": "18240369/100000",
      "R_roll_lower_drag_N": "588399/3125",
      "R_roll_lighter_decimal_N": "182.40369",
      "R_roll_lower_drag_decimal_N": "188.28768",
      "rolling_x_lighter_N": "-18240369/100000",
      "rolling_x_lower_drag_N": "-588399/3125",
      "S_from_vehicle_forces_N": "588399/100000",
      "S_from_mass_split_N": "588399/100000",
      "S_decimal_N": "5.88399",
      "paths_equal": true,
      "D_from_vehicle_powers_W": "-1624631944444442873026111111110906944444444444439/125000000000000000000000000000000000000000000000",
      "D_from_S_W": "-1624631944444442873026111111110906944444444444439/125000000000000000000000000000000000000000000000",
      "power_paths_equal": true,
      "choice": "lighter",
      "k_recovered": "3/250",
      "k_decimal": "0.012",
      "S_double_counted_rejected_N": "588399/50000",
      "S_double_counted_decimal_N": "11.76798",
      "double_counted_choice_if_misused": "lighter",
      "double_count_changes_choice": false,
      "tie_extra_lighter_resistance_N": "389911666666666258333333333333317/500000000000000000000000000000000"
    },
    {
      "scenario_id": "v100_rr10",
      "speed_label": "v100",
      "speed_decimal": "27.77777777777778",
      "crr_label": "0.01",
      "lighter_case_id": "4a0db642c4beedb07bb5c5bf65eafea50f54d198a78e2bc705e7f2e5a64f8233",
      "lower_drag_case_id": "26359d732a41e4946ad82923b2c9b3d9cb7fd601c41662ea185699ccd823d384",
      "R_roll_lighter_N": "6080123/40000",
      "R_roll_lower_drag_N": "196133/1250",
      "R_roll_lighter_decimal_N": "152.003075",
      "R_roll_lower_drag_decimal_N": "156.9064",
      "rolling_x_lighter_N": "-6080123/40000",
      "rolling_x_lower_drag_N": "-196133/1250",
      "S_from_vehicle_forces_N": "196133/40000",
      "S_from_mass_split_N": "196133/40000",
      "S_decimal_N": "4.903325",
      "paths_equal": true,
      "D_from_vehicle_powers_W": "257636548353909548645903292181077520576131687243/1000000000000000000000000000000000000000000000",
      "D_from_S_W": "257636548353909548645903292181077520576131687243/1000000000000000000000000000000000000000000000",
      "power_paths_equal": true,
      "choice": "lower_drag",
      "k_recovered": "1/100",
      "k_decimal": "0.01",
      "S_double_counted_rejected_N": "196133/20000",
      "S_double_counted_decimal_N": "9.80665",
      "double_counted_choice_if_misused": "lower_drag",
      "double_count_changes_choice": false,
      "tie_extra_lighter_resistance_N": "-185498314814814860185185185185187/20000000000000000000000000000000"
    },
    {
      "scenario_id": "v100_rr12",
      "speed_label": "v100",
      "speed_decimal": "27.77777777777778",
      "crr_label": "0.012",
      "lighter_case_id": "28a46aeda46071c1e3cf005689d2c86e13855d752a76e62f75412dfefa2fedba",
      "lower_drag_case_id": "70550784174e55cc7abdd68836eab0aacddbe344fb8ca01480afbe517ae2cb28",
      "R_roll_lighter_N": "18240369/100000",
      "R_roll_lower_drag_N": "588399/3125",
      "R_roll_lighter_decimal_N": "182.40369",
      "R_roll_lower_drag_decimal_N": "188.28768",
      "rolling_x_lighter_N": "-18240369/100000",
      "rolling_x_lower_drag_N": "-588399/3125",
      "S_from_vehicle_forces_N": "588399/100000",
      "S_from_mass_split_N": "588399/100000",
      "S_decimal_N": "5.88399",
      "paths_equal": true,
      "D_from_vehicle_powers_W": "230395853909465102022203292181077520576131687243/1000000000000000000000000000000000000000000000",
      "D_from_S_W": "230395853909465102022203292181077520576131687243/1000000000000000000000000000000000000000000000",
      "power_paths_equal": true,
      "choice": "lower_drag",
      "k_recovered": "3/250",
      "k_decimal": "0.012",
      "S_double_counted_rejected_N": "588399/50000",
      "S_double_counted_decimal_N": "11.76798",
      "double_counted_choice_if_misused": "lower_drag",
      "double_count_changes_choice": false,
      "tie_extra_lighter_resistance_N": "-165885014814814860185185185185187/20000000000000000000000000000000"
    }
  ],
  "per_speed_examples": [
    {
      "speed_label": "v60",
      "spans_two_nominal_decisions": true,
      "nominal_choices": [
        "lighter",
        "lower_drag"
      ],
      "coefficients": [
        {
          "role": "nominal_label",
          "scenario_id": "v60_rr10",
          "k": "1/100",
          "k_decimal": "0.01",
          "matches_crr_label": true
        },
        {
          "role": "nominal_label",
          "scenario_id": "v60_rr12",
          "k": "3/250",
          "k_decimal": "0.012",
          "matches_crr_label": true
        },
        {
          "role": "critical_equivalent_crr",
          "scenario_id": null,
          "k": "364583333333333391666666666666669/35023750000000000000000000000000000",
          "k_decimal": null,
          "matches_crr_label": false
        }
      ],
      "reversed_force_order": {
        "rejected_definition": "R_roll_lighter - R_roll_lower_drag at the 0.012 nominal magnitudes",
        "rejected_value_N": "-588399/100000",
        "accepted_as_S": false,
        "choice_if_misused": "lower_drag",
        "choice_of_true_S": "lighter",
        "misuse_changes_choice": true
      },
      "negative_S": {
        "S_N": "-3052083333333333741666666666666683/500000000000000000000000000000000",
        "abs_rejected_N": "3052083333333333741666666666666683/500000000000000000000000000000000",
        "choice_from_signed_S": "lower_drag",
        "choice_from_abs_S": "lighter"
      },
      "examples": [
        {
          "id": "dimensionless_back_substitution",
          "recovered_k": "S / ((mass_lower_drag - mass_lighter) * g)",
          "nominal_k_decimals": [
            "0.01",
            "0.012"
          ],
          "critical_k": "364583333333333391666666666666669/35023750000000000000000000000000000",
          "critical_k_decimal": null,
          "add_recovered_force_back_onto_S": false
        },
        {
          "id": "rational_critical",
          "S_low_N": "2552083333333333741666666666666683/500000000000000000000000000000000",
          "S_high_N": "2552083333333333741666666666666683/500000000000000000000000000000000",
          "relation": "only tie",
          "stable_choice": "tie"
        },
        {
          "id": "adjacent_decimal_lower",
          "S_low_N": "1020833333333333496666666666666673/200000000000000000000000000000000",
          "S_high_N": "1020833333333333496666666666666673/200000000000000000000000000000000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        },
        {
          "id": "adjacent_decimal_upper",
          "S_low_N": "5104166666666667483333333333333367/1000000000000000000000000000000000",
          "S_high_N": "5104166666666667483333333333333367/1000000000000000000000000000000000",
          "relation": "strictly one side",
          "stable_choice": "lighter"
        },
        {
          "id": "negative_S",
          "S_low_N": "-3052083333333333741666666666666683/500000000000000000000000000000000",
          "S_high_N": "-3052083333333333741666666666666683/500000000000000000000000000000000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        },
        {
          "id": "unknown",
          "S_low_N": null,
          "S_high_N": null,
          "relation": "unknown",
          "stable_choice": null
        },
        {
          "id": "exact_endpoint",
          "S_low_N": "2552083333333333741666666666666683/500000000000000000000000000000000",
          "S_high_N": "3052083333333333741666666666666683/500000000000000000000000000000000",
          "relation": "touches boundary",
          "stable_choice": null
        },
        {
          "id": "strict_cross",
          "S_low_N": "2552083333333333741666666666666683/1000000000000000000000000000000000",
          "S_high_N": "7656250000000001225000000000000049/1000000000000000000000000000000000",
          "relation": "crosses",
          "stable_choice": null
        },
        {
          "id": "zero_width",
          "S_low_N": "196133/40000",
          "S_high_N": "196133/40000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        },
        {
          "id": "reversed",
          "S_low_N": "588399/100000",
          "S_high_N": "196133/40000",
          "relation": "illegal",
          "stable_choice": null
        },
        {
          "id": "extremely_narrow",
          "S_low_N": "5104166666666667483333333333333365999999999999999999999999999/1000000000000000000000000000000000000000000000000000000000000",
          "S_high_N": "5104166666666667483333333333333366000000000000000000000000001/1000000000000000000000000000000000000000000000000000000000000",
          "relation": "crosses",
          "stable_choice": null
        },
        {
          "id": "spans_nominal_pair",
          "S_low_N": "196133/40000",
          "S_high_N": "588399/100000",
          "relation": "crosses",
          "stable_choice": null
        }
      ]
    },
    {
      "speed_label": "v100",
      "spans_two_nominal_decisions": false,
      "nominal_choices": [
        "lower_drag"
      ],
      "coefficients": [
        {
          "role": "nominal_label",
          "scenario_id": "v100_rr10",
          "k": "1/100",
          "k_decimal": "0.01",
          "matches_crr_label": true
        },
        {
          "role": "nominal_label",
          "scenario_id": "v100_rr12",
          "k": "3/250",
          "k_decimal": "0.012",
          "matches_crr_label": true
        },
        {
          "role": "critical_equivalent_crr",
          "scenario_id": null,
          "k": "40509259259259265740740740740741/1400950000000000000000000000000000",
          "k_decimal": null,
          "matches_crr_label": false
        }
      ],
      "reversed_force_order": {
        "rejected_definition": "R_roll_lighter - R_roll_lower_drag at the 0.012 nominal magnitudes",
        "rejected_value_N": "-588399/100000",
        "accepted_as_S": false,
        "choice_if_misused": "lower_drag",
        "choice_of_true_S": "lower_drag",
        "misuse_changes_choice": false
      },
      "negative_S": {
        "S_N": "-303564814814814860185185185185187/20000000000000000000000000000000",
        "abs_rejected_N": "303564814814814860185185185185187/20000000000000000000000000000000",
        "choice_from_signed_S": "lower_drag",
        "choice_from_abs_S": "lighter"
      },
      "examples": [
        {
          "id": "dimensionless_back_substitution",
          "recovered_k": "S / ((mass_lower_drag - mass_lighter) * g)",
          "nominal_k_decimals": [
            "0.01",
            "0.012"
          ],
          "critical_k": "40509259259259265740740740740741/1400950000000000000000000000000000",
          "critical_k_decimal": null,
          "add_recovered_force_back_onto_S": false
        },
        {
          "id": "rational_critical",
          "S_low_N": "283564814814814860185185185185187/20000000000000000000000000000000",
          "S_high_N": "283564814814814860185185185185187/20000000000000000000000000000000",
          "relation": "only tie",
          "stable_choice": "tie"
        },
        {
          "id": "adjacent_decimal_lower",
          "S_low_N": "708912037037037150462962962962967/50000000000000000000000000000000",
          "S_high_N": "708912037037037150462962962962967/50000000000000000000000000000000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        },
        {
          "id": "adjacent_decimal_upper",
          "S_low_N": "88614004629629643807870370370371/6250000000000000000000000000000",
          "S_high_N": "88614004629629643807870370370371/6250000000000000000000000000000",
          "relation": "strictly one side",
          "stable_choice": "lighter"
        },
        {
          "id": "negative_S",
          "S_low_N": "-303564814814814860185185185185187/20000000000000000000000000000000",
          "S_high_N": "-303564814814814860185185185185187/20000000000000000000000000000000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        },
        {
          "id": "unknown",
          "S_low_N": null,
          "S_high_N": null,
          "relation": "unknown",
          "stable_choice": null
        },
        {
          "id": "exact_endpoint",
          "S_low_N": "283564814814814860185185185185187/20000000000000000000000000000000",
          "S_high_N": "303564814814814860185185185185187/20000000000000000000000000000000",
          "relation": "touches boundary",
          "stable_choice": null
        },
        {
          "id": "strict_cross",
          "S_low_N": "283564814814814860185185185185187/40000000000000000000000000000000",
          "S_high_N": "850694444444444580555555555555561/40000000000000000000000000000000",
          "relation": "crosses",
          "stable_choice": null
        },
        {
          "id": "zero_width",
          "S_low_N": "196133/40000",
          "S_high_N": "196133/40000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        },
        {
          "id": "reversed",
          "S_low_N": "588399/100000",
          "S_high_N": "196133/40000",
          "relation": "illegal",
          "stable_choice": null
        },
        {
          "id": "extremely_narrow",
          "S_low_N": "14178240740740743009259259259259349999999999999999999999999999/1000000000000000000000000000000000000000000000000000000000000",
          "S_high_N": "14178240740740743009259259259259350000000000000000000000000001/1000000000000000000000000000000000000000000000000000000000000",
          "relation": "crosses",
          "stable_choice": null
        },
        {
          "id": "spans_nominal_pair",
          "S_low_N": "196133/40000",
          "S_high_N": "588399/100000",
          "relation": "strictly one side",
          "stable_choice": "lower_drag"
        }
      ]
    }
  ]
}
```
## 7. 滚阻差与密度同时离开名义点时的牛顿开界

本节回答试验准备里的一个问题：某一方案的名义阻力功率只低几瓦时，S 的有效半宽和两车共同目标密度的有效半宽一起算，S 还要分到多细，信号才仍然严格留在名义的那一侧。输入只有冻结 pilot `tools/qa/rd72/pilot.json` 的十进制，加上与第 6 节相同的标准重力 `9.80665 m/s²`。重力不是 pilot 的字段。这里不指定仪器，不新设门槛，也不把这些牛顿数换成设备精度、独立验证、车队能耗或实车不确定度。`scientific_validation` 保持 `unvalidated`。

条件与第 1 节相同。初速用工况 JSON 里的 `initial-speed` 十进制，不用 `50/3` 或 `250/9`。无风、平路、初始、油门为零、制动为零。CdA 仍是减重 `0.65 m²`、降风阻 `0.62 m²`。

| 符号 | SI 单位 | 含义 |
|---|---|---|
| S0 | N | 这一行假设两车名义 Crr 相同得到的中心。它等于降风阻滚阻力大小减减重滚阻力大小。这是假设中心，不能当实测。 |
| eS | N | S 的有效半宽。闭区间是 `[S0-eS, S0+eS]`，并且 `eS ≥ 0`。 |
| rho0 | kg/m³ | 原名义密度 `1.225`。 |
| eRho | kg/m³ | 共同目标密度的有效半宽。闭区间是 `[rho0-eRho, rho0+eRho]`，并且 `eRho ≥ 0`。两车用同一个区间。 |
| D | W | `P_lighter - P_lower_drag`。符号与第 1 节相同。正值表示降风阻的阻力功率更小。 |

S 已经包含质量和载荷。半宽只加在 S 上，不能把 `Crr * 50 * 9.80665` 再加一次。

写两车完整初始阻力功率时，减重方案的滚阻力大小保持中心值 `Crr * 1550 * 9.80665`，降风阻方案写成该值加 S。适用的是这一侧：S 只进入一次。把半宽改加在减重方案上、降风阻方案保持中心，D 不变。D 不依赖半宽落在哪一侧。

```text
P = (R_roll + (1/2) * rho * CdA * v^2) * v
D = P_lighter - P_lower_drag = (S*(rho) - S) * v
S*(rho) = (1/2) * rho * 0.03 * v^2
```

适用的一侧是该行名义 D 的符号。要严格留在这一侧，名义 `D>0` 时矩形上每一点都要 `D>0`，名义 `D<0` 时每一点都要 `D<0`。`D=0` 不是一侧。界值相等仍然停止。

相关性未知时，只能取这个闭矩形作为保守包络。角点是包络边界，不表示真实可达，也不是概率。D 随 S 严格减小，随密度严格增大，所以不利角是：

- 名义较低功率的方案是 `lower_drag`：`S = S0+eS`，`rho = rho0-eRho`
- 名义较低功率的方案是 `lighter`：`S = S0-eS`，`rho = rho0+eRho`

同时取高 S 和高密度，或同时取低 S 和低密度，是另一条对角线。未知相关性时不能用这条对角线代替不利角。名义优势只有几瓦时，对角线两端仍可能同号，而不利角已经离开这一侧。

这与整车卡 `INTERVAL.md` 的一般不对称矩形不是同一关系。那张卡的矩形是声明域上的 `rho ∈ [1, 1.3]` 和共同 Crr `∈ [0.01, 0.012]`，不以某一行的 `(S0, rho0)` 为中心，两边也不是相等半宽。那张卡的角点是声明域的单调极值。本节的角点只用于未知相关性的包络。那张卡的六位 D 显示不能当作这里的等号。

声明密度 `[1, 1.3] kg/m³` 只是接纳界限。整个密度区间都落在这个闭区间内才评估，不把伸出的一端裁回 1 或 1.3。

`margin = |S*(rho0)-S0|`，`shift = (1/2)*0.03*v^2*eRho`，`room = margin-shift`。联合条件是密度区间仍在声明范围内，并且 `room > 0` 且 `0 ≤ eS < room`。开界在 `room` 的外侧：`eS = room` 时不利角上两车功率相等，D 为 0，停止。比精确十进制最后一位小 1 的相邻半宽仍严格在名义一侧；大 1 的相邻半宽离开这一侧。

只固定名义密度时 `eRho = 0`，开临界是 `eS < margin`。`eRho = 0.02 kg/m³` 的区间是 `[1.205, 1.245]`，`eRho = 0.05 kg/m³` 的区间是 `[1.175, 1.275]`。两段都在声明范围内，下表按原区间评估，没有裁剪。`room ≤ 0` 时没有可填半宽，不写成「允许 0」，也不写成负的误差限。这时不能只靠缩小滚阻界留在名义一侧。

`v60_rr10` 的名义 D 只有几瓦。固定密度的开临界是 `0.200841666666667483333333333333366 N`。六位半入的 `0.200842 N` 已经大于这个开临界；把它当成允许半宽，会把本来必须停止的等号点算成通过。`v60_rr12` 在 `0.05 kg/m³` 的剩余半宽若六位半入写成 `0.571490 N`，同样大于精确剩余，不能当作通过。`v60_rr10` 在 `0.05 kg/m³` 的 `margin-shift` 是 `-0.007491666666665883333333333333302 N`。这是减法结果，不是误差限；可填半宽写「无」。把这个负数舍入成 0 也不是「允许 0」。

`v60_rr10` 在 `eS = 0` 时，密度半宽碰到名义间隙的精确值是分数 `100420833333333741666666666666683/2083333333333333666666666666666680` kg/m³。这个密度区间仍在声明范围内，所以要评估：半宽等于该分数时不利密度端的 D 为 0，必须停止。六位显示 `0.048202` 代回公式不是 0，不能当成这个根。另外三行的同一密度根会使密度区间伸出声明范围。那三行不在本节评估，也不裁到 `[1, 1.3]` 再当作该根。

下表的十进制是精确有尽小数。单位已写在表头。两车功率相减与第 6 节已有的 `D_from_vehicle_powers_W` 是同一个有理数。固定密度下，开临界和它的两个相邻十进制在 binary64 里是同一个数；浮点相等不产生通过。

| 工况 | 最低功率方案 | S0 N | P_lighter W | P_lower_drag W | D W | 密度固定时 eS 开临界 N | eRho=0.02 时 eS 剩余 N | eRho=0.05 能否只缩小滚阻界 | eRho=0.05 可填半宽 N |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| v60_rr10 | lower_drag | 4.903325 | 4376.55587962963027466150740740744279629629629629724 | 4373.208518518519149671496296296330051851851851852752 | 3.347361111111124990011111111112744444444444444488 | 0.200841666666667483333333333333366 | 0.1175083333333341366666666666666988 | 不能 | 无 |
| v60_rr12 | lighter | 5.88399 | 4883.23279629629698186232740740744279629629629629724 | 4896.229851851852524846536296296330051851851851852752 | -12.997055555555542984208888888887255555555555555512 | 0.779823333333332516666666666666634 | 0.6964899999999991699999999999999668 | 仅当严格小于右栏 | 0.571489999999999149999999999999966 |
| v100_rr10 | lower_drag | 4.903325 | 12755.508084705077831568904663923346279149519890265 | 12497.871536351168282923001371742268758573388203022 | 257.636548353909548645903292181077520576131687243 | 9.27491574074074300925925925925935 | 9.04343425925926149074074074074083 | 仅当严格小于右栏 | 8.69621203703703921296296296296305 |
| v100_rr12 | lower_drag | 5.88399 | 13599.969612482855676903604663923346279149519890265 | 13369.573758573390574881401371742268758573388203022 | 230.395853909465102022203292181077520576131687243 | 8.29425074074074300925925925925935 | 8.06276925925926149074074074074083 | 仅当严格小于右栏 | 7.71554703703703921296296296296305 |

```json
{
  "schema": "rd72-paired-force-resolution-1",
  "scientific_validation": "unvalidated",
  "study_identity": "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933",
  "pilot_sha256": "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38",
  "instrument_threshold": false,
  "rectangle": "centered_half_widths",
  "declared_density_range_kg_m3": [
    "1/1",
    "13/10"
  ],
  "rho0_kg_m3": "49/40",
  "joint_condition": "inside declared density range and room > 0 and 0 <= eS < room; eS = room stops",
  "rejected_rounded_displays": [
    {
      "scenario_id": "v60_rr10",
      "kind": "fixed_density_open_eS",
      "decimal": "0.200842",
      "rounding": "6dp_half_up"
    },
    {
      "scenario_id": "v60_rr12",
      "kind": "eRho_0_05_admissible_eS",
      "decimal": "0.571490",
      "rounding": "6dp_half_up"
    },
    {
      "scenario_id": "v60_rr10",
      "kind": "eRho_0_05_remainder_as_zero",
      "decimal": "0",
      "rounding": "not_an_allowance"
    },
    {
      "scenario_id": "v60_rr10",
      "kind": "density_touch_eRho",
      "decimal": "0.048202",
      "rounding": "6dp_half_up"
    }
  ],
  "rows": [
    {
      "scenario_id": "v60_rr10",
      "lowest_power_scheme": "lower_drag",
      "S0_N": "196133/40000",
      "S0_decimal_N": "4.903325",
      "P_lighter_W": "109413896990740756866537685185186069907407407407431/25000000000000000000000000000000000000000000000",
      "P_lighter_decimal_W": "4376.55587962963027466150740740744279629629629629724",
      "P_lower_drag_W": "273325532407407446854468518518520628240740740740797/62500000000000000000000000000000000000000000000",
      "P_lower_drag_decimal_W": "4373.208518518519149671496296296330051851851851852752",
      "D_W": "418420138888890623751388888889093055555555555561/125000000000000000000000000000000000000000000000",
      "D_decimal_W": "3.347361111111124990011111111112744444444444444488",
      "fixed_density_open_eS_N": "100420833333333741666666666666683/500000000000000000000000000000000",
      "fixed_density_open_eS_decimal_N": "0.200841666666667483333333333333366",
      "fixed_density_adjacent_lower_decimal_N": "0.200841666666667483333333333333365",
      "fixed_density_adjacent_upper_decimal_N": "0.200841666666667483333333333333367",
      "eRho_0_02_kg_m3": "1/50",
      "eRho_0_02_inside_declared_range": true,
      "eRho_0_02_open_eS_N": "293770833333335341666666666666747/2500000000000000000000000000000000",
      "eRho_0_02_open_eS_decimal_N": "0.1175083333333341366666666666666988",
      "eRho_0_02_adjacent_lower_decimal_N": "0.1175083333333341366666666666666987",
      "eRho_0_02_adjacent_upper_decimal_N": "0.1175083333333341366666666666666989",
      "eRho_0_05_kg_m3": "1/20",
      "eRho_0_05_inside_declared_range": true,
      "eRho_0_05_arithmetic_remainder_N": "-3745833333332941666666666666651/500000000000000000000000000000000",
      "eRho_0_05_arithmetic_remainder_decimal_N": "-0.007491666666665883333333333333302",
      "eRho_0_05_admissible_eS_N": null,
      "eRho_0_05_admissible_eS_decimal_N": null,
      "eRho_0_05_adjacent_lower_decimal_N": null,
      "eRho_0_05_adjacent_upper_decimal_N": null,
      "eRho_0_05_rolling_bound_alone": "not_sufficient",
      "density_touch_eRho_kg_m3": "100420833333333741666666666666683/2083333333333333666666666666666680",
      "density_touch_inside_declared_range": true,
      "density_touch_evaluated": true
    },
    {
      "scenario_id": "v60_rr12",
      "lowest_power_scheme": "lighter",
      "S0_N": "588399/100000",
      "S0_decimal_N": "5.88399",
      "P_lighter_W": "122080819907407424546558185185186069907407407407431/25000000000000000000000000000000000000000000000",
      "P_lighter_decimal_W": "4883.23279629629698186232740740744279629629629629724",
      "P_lower_drag_W": "306014365740740782802908518518520628240740740740797/62500000000000000000000000000000000000000000000",
      "P_lower_drag_decimal_W": "4896.229851851852524846536296296330051851851851852752",
      "D_W": "-1624631944444442873026111111110906944444444444439/125000000000000000000000000000000000000000000000",
      "D_decimal_W": "-12.997055555555542984208888888887255555555555555512",
      "fixed_density_open_eS_N": "389911666666666258333333333333317/500000000000000000000000000000000",
      "fixed_density_open_eS_decimal_N": "0.779823333333332516666666666666634",
      "fixed_density_adjacent_lower_decimal_N": "0.779823333333332516666666666666633",
      "fixed_density_adjacent_upper_decimal_N": "0.779823333333332516666666666666635",
      "eRho_0_02_kg_m3": "1/50",
      "eRho_0_02_inside_declared_range": true,
      "eRho_0_02_open_eS_N": "1741224999999997924999999999999917/2500000000000000000000000000000000",
      "eRho_0_02_open_eS_decimal_N": "0.6964899999999991699999999999999668",
      "eRho_0_02_adjacent_lower_decimal_N": "0.6964899999999991699999999999999667",
      "eRho_0_02_adjacent_upper_decimal_N": "0.6964899999999991699999999999999669",
      "eRho_0_05_kg_m3": "1/20",
      "eRho_0_05_inside_declared_range": true,
      "eRho_0_05_arithmetic_remainder_N": "285744999999999574999999999999983/500000000000000000000000000000000",
      "eRho_0_05_arithmetic_remainder_decimal_N": "0.571489999999999149999999999999966",
      "eRho_0_05_admissible_eS_N": "285744999999999574999999999999983/500000000000000000000000000000000",
      "eRho_0_05_admissible_eS_decimal_N": "0.571489999999999149999999999999966",
      "eRho_0_05_adjacent_lower_decimal_N": "0.571489999999999149999999999999965",
      "eRho_0_05_adjacent_upper_decimal_N": "0.571489999999999149999999999999967",
      "eRho_0_05_rolling_bound_alone": "open_below_admissible",
      "density_touch_eRho_kg_m3": "129970555555555419444444444444439/694444444444444555555555555555560",
      "density_touch_inside_declared_range": false,
      "density_touch_evaluated": false
    },
    {
      "scenario_id": "v100_rr10",
      "lowest_power_scheme": "lower_drag",
      "S0_N": "196133/40000",
      "S0_decimal_N": "4.903325",
      "P_lighter_W": "2551101616941015566313780932784669255829903978053/200000000000000000000000000000000000000000000",
      "P_lighter_decimal_W": "12755.508084705077831568904663923346279149519890265",
      "P_lower_drag_W": "6248935768175584141461500685871134379286694101511/500000000000000000000000000000000000000000000",
      "P_lower_drag_decimal_W": "12497.871536351168282923001371742268758573388203022",
      "D_W": "257636548353909548645903292181077520576131687243/1000000000000000000000000000000000000000000000",
      "D_decimal_W": "257.636548353909548645903292181077520576131687243",
      "fixed_density_open_eS_N": "185498314814814860185185185185187/20000000000000000000000000000000",
      "fixed_density_open_eS_decimal_N": "9.27491574074074300925925925925935",
      "fixed_density_adjacent_lower_decimal_N": "9.27491574074074300925925925925934",
      "fixed_density_adjacent_upper_decimal_N": "9.27491574074074300925925925925936",
      "eRho_0_02_kg_m3": "1/50",
      "eRho_0_02_inside_declared_range": true,
      "eRho_0_02_open_eS_N": "904343425925926149074074074074083/100000000000000000000000000000000",
      "eRho_0_02_open_eS_decimal_N": "9.04343425925926149074074074074083",
      "eRho_0_02_adjacent_lower_decimal_N": "9.04343425925926149074074074074082",
      "eRho_0_02_adjacent_upper_decimal_N": "9.04343425925926149074074074074084",
      "eRho_0_05_kg_m3": "1/20",
      "eRho_0_05_inside_declared_range": true,
      "eRho_0_05_arithmetic_remainder_N": "173924240740740784259259259259261/20000000000000000000000000000000",
      "eRho_0_05_arithmetic_remainder_decimal_N": "8.69621203703703921296296296296305",
      "eRho_0_05_admissible_eS_N": "173924240740740784259259259259261/20000000000000000000000000000000",
      "eRho_0_05_admissible_eS_decimal_N": "8.69621203703703921296296296296305",
      "eRho_0_05_adjacent_lower_decimal_N": "8.69621203703703921296296296296304",
      "eRho_0_05_adjacent_upper_decimal_N": "8.69621203703703921296296296296306",
      "eRho_0_05_rolling_bound_alone": "open_below_admissible",
      "density_touch_eRho_kg_m3": "185498314814814860185185185185187/231481481481481518518518518518520",
      "density_touch_inside_declared_range": false,
      "density_touch_evaluated": false
    },
    {
      "scenario_id": "v100_rr12",
      "lowest_power_scheme": "lower_drag",
      "S0_N": "588399/100000",
      "S0_decimal_N": "5.88399",
      "P_lighter_W": "2719993922496571135380720932784669255829903978053/200000000000000000000000000000000000000000000",
      "P_lighter_decimal_W": "13599.969612482855676903604663923346279149519890265",
      "P_lower_drag_W": "6684786879286695287440700685871134379286694101511/500000000000000000000000000000000000000000000",
      "P_lower_drag_decimal_W": "13369.573758573390574881401371742268758573388203022",
      "D_W": "230395853909465102022203292181077520576131687243/1000000000000000000000000000000000000000000000",
      "D_decimal_W": "230.395853909465102022203292181077520576131687243",
      "fixed_density_open_eS_N": "165885014814814860185185185185187/20000000000000000000000000000000",
      "fixed_density_open_eS_decimal_N": "8.29425074074074300925925925925935",
      "fixed_density_adjacent_lower_decimal_N": "8.29425074074074300925925925925934",
      "fixed_density_adjacent_upper_decimal_N": "8.29425074074074300925925925925936",
      "eRho_0_02_kg_m3": "1/50",
      "eRho_0_02_inside_declared_range": true,
      "eRho_0_02_open_eS_N": "806276925925926149074074074074083/100000000000000000000000000000000",
      "eRho_0_02_open_eS_decimal_N": "8.06276925925926149074074074074083",
      "eRho_0_02_adjacent_lower_decimal_N": "8.06276925925926149074074074074082",
      "eRho_0_02_adjacent_upper_decimal_N": "8.06276925925926149074074074074084",
      "eRho_0_05_kg_m3": "1/20",
      "eRho_0_05_inside_declared_range": true,
      "eRho_0_05_arithmetic_remainder_N": "154310940740740784259259259259261/20000000000000000000000000000000",
      "eRho_0_05_arithmetic_remainder_decimal_N": "7.71554703703703921296296296296305",
      "eRho_0_05_admissible_eS_N": "154310940740740784259259259259261/20000000000000000000000000000000",
      "eRho_0_05_admissible_eS_decimal_N": "7.71554703703703921296296296296305",
      "eRho_0_05_adjacent_lower_decimal_N": "7.71554703703703921296296296296304",
      "eRho_0_05_adjacent_upper_decimal_N": "7.71554703703703921296296296296306",
      "eRho_0_05_rolling_bound_alone": "open_below_admissible",
      "density_touch_eRho_kg_m3": "55295004938271620061728395061729/77160493827160506172839506172840",
      "density_touch_inside_declared_range": false,
      "density_touch_evaluated": false
    }
  ]
}
```
