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
