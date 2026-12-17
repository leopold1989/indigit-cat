# RD72 两种载荷的滚阻记录卡

首组目标为约 60 km/h 下的 lighter 1550 kg 与 lower_drag 1600 kg 配对，约 100 km/h 另建一组独立复测。这些数值只是试点假设目标，实测质量、速度和轮载须另记。rr10/rr12 是名义 Crr 工况，不能当两轮实测。

复制下面整段到本机实验记录，每个独立轮次一张。未知写“缺失”，无试验不填数、不勾合格。原件留在有权限的本机位置。

```markdown
## 载荷配对原始记录

| 项目 | lighter | lower_drag |
|---|---|---|
| 轮次 ID、日期时段、重复编号 | 缺失 | 缺失 |
| 原始记录 ID、原件定位、字节数、SHA-256 | 缺失 | 缺失 |
| 原始观测值、原始单位、采样段和统计方式 | 缺失 | 缺失 |
| 观测对象为整车总量或具体轮位 | 缺失 | 缺失 |
| 坐标系、行驶方向、力作用点、传感器正方向 | 缺失 | 缺失 |
| 实测速度、单位、速度控制及变化范围 | 缺失 | 缺失 |
| 实测整车质量 kg、称量方法及载荷配置 | 缺失 | 缺失 |
| 各轮实测垂向力、单位、分配及测量时态 | 缺失 | 缺失 |
| 轮位、轮胎身份和规格、配置及更换记录 | 缺失 | 缺失 |
| 试验方法、接触面、仪器及校核记录 | 缺失 | 缺失 |
| 环境温度、路面或转鼓条件及其它环境控制 | 缺失 | 缺失 |
| 测量滚阻时空气密度 kg/m³、来源、取值时段 | 缺失 | 缺失 |
| 密度有效上下界及含义；换算时的原始量、单位与方法引用 | 缺失 | 缺失 |
| 胎温、热稳态证据、胎压原值与单位 | 缺失 | 缺失 |
| 胎压基准、控制方式及其它受控条件 | 缺失 | 缺失 |
| 未修正或已修正、修正量、单位、方法与依据 | 缺失 | 缺失 |
| 不确定度、单位、上下界含义及适用条件 | 缺失 | 缺失 |
| 参数来源标记、测量来源类别、引用及唯一用途 | 缺失 | 缺失 |

| 人工配对核对 | 记录 |
|---|---|
| 同轮次两种载荷的原始 ID、轮位与重复对应关系 | 缺失 |
| 速度、方法、配置和修正口径可比的依据及差异 | 缺失 |
| 两侧测量环境差异及可比依据（含空气密度） | 缺失 |
| 整车总量的滚阻分离依据，或完整逐轮 ID 与汇总式 | 缺失 |
| 原值到 SI 的换算、方向转换与复核人 | 缺失 |
| R_roll,lighter 与 R_roll,lower_drag，单位 N | 缺失 |
| S 及可用区间，单位 N，或停止计算的原因 | 缺失 |
| 设计对照共同目标空气密度 kg/m³、来源、适用时段与有效上下界 | 缺失 |
| D 的闭区间 W、人工判定及停止/补证原因 | 缺失 |
| 标定/留出隔离证据、原件许可及允许转交范围 | 缺失 |
| intake/split 命令、退出码、输出摘要与人工处置 | 缺失 |
| 人工核对人、日期及待补证据 | 缺失 |
```

## 何时才能写 S

1. 先确认同速度、同试验方法和同修正口径。整车总滚阻须有分离其它阻力的依据。逐轮路线须覆盖两种载荷各自全部轮位并对应同一轮次，才可分别求和为整车总量。不能用总重的 1/4 补轮载，也不能把一轮乘四或把等载试胎外推到不同实际轮载。
2. 阻力大小 R≥0。车体 X 向前、Y 向左、Z 向上，沿 +X 行驶时接地滚阻分量 Fx=−R。先按原方向和作用点核对，再转换成 N，不对原始有符号力直接取绝对值。反向行驶须另核方向。这里只做分析记录，不向车辆施力。
3. 用两份可比整车总量计算 S=R_roll,lower_drag−R_roll,lighter，单位 N。S 可为负，S>0 表示 lighter 少滚阻。配对结果已含载荷效应，不再加同一份名义 Crr 的贡献。
4. 缺轮、错轮次、混合速度或方法、未证明的等载外推、转鼓主轴力、A/B/C 总路阻或未知校正量，都停在人工核对，不直接形成 S。整车总量不填入 intake 的 vertical_force_per_tire，工具缺项保留 null。
5. 只有已说明含义的边界才能传播。逐轮 R 的有效边界可分别求和为整车 [L,U]，再用 S∈[L_lower_drag−U_lighter,U_lower_drag−L_lighter]。不从“±”猜置信度，不假定误差随机独立、不用平方和开根号，也不自定仪器合格阈值。没有实际独立证据，仍停在人工核对，科学状态保持 unvalidated。

## 共同目标密度下的人工判据

测量两个滚阻时的环境条件，与设计对照共同采用的目标空气密度 ρ 不是同一概念。环境不同须有可比依据。密度换算须留原始量、单位与方法引用。不补默认环境，不自动换算。风阻或总路阻差不能替代配对总滚阻 S。

本判据仅用于冻结试点的初始瞬间。条件为平路、静风、同一正速度 v（m/s）。两个方案共用同一目标 ρ，且 CdA_lighter−CdA_lower_drag=+0.03 m²。定义 D=P_lighter−P_lower_drag=v×(0.5×ρ×0.03×v²−S)，单位 W。D>0 为 lower_drag 领先，D<0 为 lighter 领先。括号内为两方案总阻力大小的 lighter−lower_drag 差（N）。沿 +X 的有符号阻力 Fx 差则相反。S 仍为 R_roll,lower_drag−R_roll,lighter，正表示减重少滚阻。S 已含载荷贡献，不再叠加 50 kg 的名义 Crr，不外推油耗。

若只知道有效包络 ρ∈[ρ_L,ρ_U]、S∈[S_L,S_U]，逐速度算保守闭区间：D_L=v×(0.5×ρ_L×0.03×v²−S_U)，D_U=v×(0.5×ρ_U×0.03×v²−S_L)。固定共同密度时取 ρ_L=ρ_U=该值。声明取值范围不是已测不确定度。用原始十进制保留精确端点，不凭显示舍入或自设容差判相等。无需概率独立，也不承诺两端的密度与 S 联合可达。

| 精确端点关系 | 人工判定与处置 |
|---|---|
| D_L>0 | 包络内 lower_drag 严格领先 |
| D_U<0 | 包络内 lighter 严格领先 |
| D_L=0<D_U 或 D_L<D_U=0 | 分别为下侧/上侧触及 0。不能判严格领先，停止定选并补证 |
| D_L=D_U=0 | 仅相等。不据此定选 |
| D_L<0<D_U | 密度与滚阻差的组合范围严格跨界。停止定选并缩小包络或补联合证据，不能直接断言真实世界一定反转 |
| 缺证据或不满足适用条件 | 停止计算，不把未知填零 |

缺密度来源、时段或有效边界时停止。缺 S 或环境可比依据时停止。方向未核清、边界非有限或逆序、目标密度非正、速度非正时停止。精度不足以确认符号或相等也停止补证。此处由工程师手算，区间计算不会自动执行。intake 不读取这张卡，也不会把结果写入 pilot。卡片不作导入配置。科学状态保持 unvalidated。

### 假设例：交叉端点，不要同向相减

本段是 `assumed` 算术例，不是实测，也不能开成仪器规格。不能声称已经测到这些牛顿值，不能把共同误差当成已经抵消。两侧测量滚阻时的空气密度不是这里的共同目标，不要分别乘到两侧的 CdA 上。缺任一侧原件、有效区间的含义，或速度、方法与修正口径不可比时停止，禁止把未知写成 0。上面的空表仍全部保持“缺失”。这些数不要写回空表，也不要交给外部模型。

同一正速度取冻结试点 `v60_rr10` 的 SI 初速，不从 `v60` 标签换算。`v60_rr12` 只是同速度的另一个名义 Crr 标签，不是第二份独立实测。共同目标取闭区间 [1.1, 1.2] kg/m³。它在冻结声明范围之内，但不是把声明范围 [1, 1.3] 填进来。

两侧整车滚阻大小都是正向闭区间，单位 N：lower_drag 为 [12, 14]，lighter 为 [8, 11]。按既有 S = R_lower_drag − R_lighter，必须用交叉端点。

| 算法 | 下端 N | 上端 N | 交给函数的闭区间 |
|---|---|---|---|
| 交叉端点 | 12−11 = 1 | 14−8 = 6 | [1, 6] |
| 同向端相减 | 12−8 = 4 | 14−11 = 3 | 4>3，倒序，先拒绝 |

同向差如果改排成 [3, 4]，会漏掉交叉端 1 N 和 6 N，并给出确定推荐。交叉端 [1, 6] 的保守包络跨过 0，应当停止，不能把停止说成现场已经翻转。只把 lower_drag 上界从 14 N 收到 12 N（其余三端不动）得到 S∈[1, 4]，可以确定方向。只把 lighter 上界从 11 N 收到 9 N（其余三端不动）得到 S∈[3, 6]，仍然跨过 0，仍然停止。lighter 整段缺失时若写成 0，会变成 S∈[12, 14]，那不是本例允许的算法。

下面复用 `paired_density(pilot, scenario_id, s_lower=None, s_upper=None, *, rho_lower=None, rho_upper=None)` 和冻结试点。输入是完整精确数。不在这里把浮点手算后再转成 `Fraction`。判定用返回的 `Fraction` 与 0 比较。另有一个点：S=5 N 且共同目标固定为 1.2 kg/m³。精确 D 大于 0，不是触零；六位小数显示却是 0.000000。那个显示不参与判定，也不再转回 `Fraction`。

```python
from fractions import Fraction

from tools.qa.rd72_paired_force import PairedDensityRejected, paired_density

# assumed 例。S 已按上表手算，这里不再把浮点转成分数。
pilot = "tools/qa/rd72/pilot.json"
scenario = "v60_rr10"
rho_lower = Fraction("1.1")
rho_upper = Fraction("1.2")


def call(s_lower, s_upper):
    result = paired_density(
        pilot,
        scenario,
        s_lower,
        s_upper,
        rho_lower=rho_lower,
        rho_upper=rho_upper,
    )
    low = result["d_interval_W"]["lower"]
    high = result["d_interval_W"]["upper"]
    if type(low) is not Fraction or type(high) is not Fraction:
        raise SystemExit("D is not an exact Fraction")
    return result


wrong = call(Fraction(3), Fraction(4))
right = call(Fraction(1), Fraction(6))
tight = call(Fraction(1), Fraction(4))
still = call(Fraction(3), Fraction(6))
filled = call(Fraction(12), Fraction(14))
assert wrong["recommendation"] == "lower_drag"
assert wrong["interval_relation"] == "strictly one side"
assert right["recommendation"] is None
assert right["interval_relation"] == "crosses"
assert right["selection"] is None
assert right["field_reversal_asserted"] is False
assert tight["recommendation"] == "lower_drag"
assert tight["interval_relation"] == "strictly one side"
assert still["recommendation"] is None
assert still["interval_relation"] == "crosses"
assert filled["recommendation"] == "lighter"
missing = paired_density(pilot, scenario, rho_lower=rho_lower, rho_upper=rho_upper)
assert missing["d_interval_W"] is None
assert missing["s_interval_N"] is None
assert missing["recommendation"] is None
assert missing["interval_relation"] == "unknown"
assert missing["supplements"] == ("rolling_difference_S",)
labels = right["nominal_crr_context"]["same_speed_labels"]
assert {item["scenario_id"] for item in labels} == {"v60_rr10", "v60_rr12"}
assert all(item["used_in_S"] is False for item in labels)
assert right["measurement_verified"] is False
assert right["authenticity_confirmed"] is False
assert right["per_vehicle_density"] is False
assert right["nominal_mass_term_added"] is False
assert right["force_applied"] is False
assert right["scientific_validation"] == "unvalidated"
point = paired_density(
    pilot,
    scenario,
    Fraction(5),
    Fraction(5),
    rho_lower=Fraction("1.2"),
    rho_upper=Fraction("1.2"),
)
assert type(point["d_interval_W"]["lower"]) is Fraction
assert point["d_interval_W"]["lower"] > 0
assert point["d_interval_W"]["lower"] != 0
assert point["interval_relation"] == "strictly one side"
assert point["recommendation"] == "lower_drag"
assert point["touch_side"] is None
shown = format(float(point["d_interval_W"]["lower"]), ".6f")
assert shown == "0.000000"
assert point["d_interval_W"]["lower"] != Fraction(shown)
try:
    paired_density(
        pilot,
        scenario,
        Fraction(4),
        Fraction(3),
        rho_lower=rho_lower,
        rho_upper=rho_upper,
    )
except PairedDensityRejected as rejected:
    assert str(rejected) == "invalid_bound"
else:
    raise SystemExit("reversed interval was accepted")
print("wrong", wrong["interval_relation"], wrong["recommendation"])
print("right", right["interval_relation"], "stop")
print("tight_one", tight["interval_relation"], tight["recommendation"])
print("other_one", still["interval_relation"], "stop")
print("filled_zero", filled["recommendation"])
print("missing", missing["interval_relation"], missing["supplements"][0])
```

复制运行后，标准输出六行依次是 `wrong strictly one side lower_drag`、`right crosses stop`、`tight_one strictly one side lower_drag`、`other_one crosses stop`、`filled_zero lighter`、`missing unknown rolling_difference_S`。标准错误为空。两车功率要在每个滚阻端点和每个密度端点上分别计算再相减。八个角的最小、最大功率差等于交叉包络。只取同向端的角会全部为正，从而漏掉变号的角。本段不新写解析器，不填实测卡片，不改入口。

## 本机预检与交接

回到[单条 intake](MEASUREMENT_INTAKE.md)、[标定/留出 split](MEASUREMENT_SPLIT.md)和[分批说明](MEASUREMENT_BATCHES.md)。每条 JSON 沿用[空白模板](measurement.blank.json)，未知用 null。卡片中的参数来源仅用 official_spec、measured、calibrated、estimated、assumed，用途在 engineering_review、calibration、holdout、archive_only 中选一。卡片不增 schema，不由工具读取或自动写回。

| 现有入口能核对 | 仍须在卡片人工核对 |
|---|---|
| intake 核字段、允许单位、方法角色、条件缺口和与 60 km/h 的差异 | 原始 ID 与摘要、轮次/轮位、整车或单轮、实测质量与载荷分配、力方向、换算、修正量和不确定度含义 |
| split 核跨用途 ID/原字节复用及有限数值等价疑点 | 两种载荷是否可比、原件是否独立、全部轮位是否齐全及 S。不同 ID 或退出 0 均不能证明独立 |
| 分批只排最多 8 条的索引清单 | 按全局索引、批内位置、原字节 SHA 三者核对，实际逐批运行 split，保留未完成批次 |

从源码根目录执行，路径变量指向本机已授权 JSON。100 km/h 会被现有入口标为不同于 60 km/h，不改数凑通过。

```powershell
$py = 'C:/Python312/python.exe'
& $py -B -m tools.qa.rd72_measurement_check --input $a
& $py -B -m tools.qa.rd72_measurement_check --input $b
& $py -B -m tools.qa.rd72_measurement_split --record $a --record $b
& $py -B -m tools.qa.rd72_measurement_batches --count 8
```

逐条记录退出码。intake 的 0 只待工程复核，3 是缺口，1 是拒绝，2 是不可读。split 的 0 只表示未发现确定或高置信复用，1 是复用/冲突或错误，3 是待查，2 是不可读。分批的 0 只表示排好清单，未执行筛查。均不批准写入试点。

标定与留出不能复用同一观测。未经授权的原件、填好卡片、私人路径、自由文本来源/备注、受限轮胎身份与试验数据绝不能转发给模型。工具输出也先人工检查权限，只交接获准的脱敏摘要、退出码与待查项，原件及摘要对应关系留在本机。
