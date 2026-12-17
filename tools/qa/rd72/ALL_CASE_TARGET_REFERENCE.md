# 四工况单参数绝对目标的解析参照

这是冻结 pilot 上的离线解析参照，标签为 assumed、analytical、unvalidated。它只回答：若只能改一个绝对目标，并且要在四个已给工况上严格低于另一个已批准的单参数对手的初始阻力功率，教学网格上最少要改到哪一格。它不是厂家指标、可制造性结论或整车优化结果，也不改变科学状态。

质量栏只改质量，CdA 保持基准，对手是未改的 lower_drag。CdA 栏只改 CdA，质量保持基准，对手是未改的 lighter。同一行的两车共用该行的车速、滚阻和密度。不允许同时改两个设计量，也不把两车各自的滚阻换成一个共同替代值。

## 不修改源文件时重算

在包含 `tools` 的源码根执行。下列命令只读 `tools/qa/rd72/pilot.json`，不写回该文件，不启动 Qt、原生求解、重放或外部模型。

```text
python3 -B -m unittest tests.design_study.test_rd72_all_case_target_reference -v
python3 -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
python3 -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
python3 -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1455
python3 -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --drag-area-m2 0.615
```

测试从文件里的原始十进制构造有理数，对每个合法教学格计算两车的完整初始阻力功率再相减，并与下面的开边界闭式结果核对。文档中的记录必须与这次重算逐字一致。不要把单工况等效页上的现成目标抄进来当期望。

名义提案只核对上面两个目标能否被现有解析器接受。不要把压力测试的 1446 kg、0.607 m² 写进试点，也不要改 `air-density-kg-m3`。压力测试不是新的原生案例。

本机交付使用 Linux 上的 LF 字节。文档记载的 Windows 解释器是 Python 3.12.6；那次实机换行复核在本环境记为 NOT_RUN。算术使用 `Fraction`，不依赖补丁号。

## 功率与开边界

g = 9.80665 m/s² = 196133/20000。正车速、平路、无风、油门和制动都为 0。速度只用文件中的 `16.666666666666668` 与 `27.77777777777778`，不换成 50/3 或 250/9，也不沿轨迹外推。

```text
P = (m · g · Crr + ρ · CdA · v² / 2) · v
```

质量目标 m 要满足 P(m, CdA_基准) < P(m_基准, CdA_lower_drag)，所以 m 严格小于

```text
m* = m_基准 + ρ · (CdA_lower_drag − CdA_基准) · v² / (2 · g · Crr)
```

CdA 目标 A 要满足 P(m_基准, A) < P(m_lighter, CdA_基准)，所以 A 严格小于

```text
A* = CdA_基准 + (m_lighter − m_基准) · g · Crr / (ρ · v² / 2)
```

相等不算严格领先。临界若恰落在教学格上，该格余量为 0，要再往减少方向走一格。本冻结文件的四个开边界都没有落在格上。

教学格从 0 对齐，质量 1 kg，CdA 0.001 m²，没有测量精度含义。合法格必须落在原声明闭区间内，严格低于基准（降量为正），并且不等于该参数现有覆盖。覆盖相等是解析器的 no-op，和功率不够不是同一种失败。在所有仍然严格领先的合法格里，取离基准最近的一格。

名义栏的密度是基准值 1.225 kg/m³ = 49/40。压力栏把 `baseline.air-density-kg-m3.range` 的两端 1 与 1.3 当作假设端点，四个工况都要在两端严格领先。载入器允许的密度范围没有现场概率、置信区间或采样含义。

## 四栏

显示值只保留 12 位小数，供阅读。判定以文末记录中的有理数为准。

| 栏 | 控制行 | 开边界（显示） | 最少改动的绝对目标 | 该目标的最小余量（显示） | 少改一格 |
|---|---|---:|---:|---:|---|
| 质量，名义密度 | v100_rr10，ρ=1.225 | 1455.422180451625 kg | 1455 kg | 1.150048868313 W | 1456 kg，−1.574020576132 W |
| CdA，名义密度 | v60_rr12，ρ=1.225 | 0.615416548571 m² | 0.615 m² | 1.181185185185 W | 0.616 m²，−1.654462962963 W |
| 质量，密度两端 | v100_rr10，ρ=1.3 | 1446.570477213969 kg | 1446 kg | 1.554019547325 W | 1447 kg，−1.170049897119 W |
| CdA，密度两端 | v60_rr12，ρ=1 | 0.607635272000 m² | 0.607 m² | 1.470537037037 W | 0.608 m²，−0.844277777778 W |

质量的控制行是高速、低滚阻；密度更高时对手的气动优势更大，所以压力栏卡在 ρ=1.3。CdA 的控制行是低速、高滚阻；密度更低时气动杠杆更弱，所以压力栏卡在 ρ=1。这四栏里，余量最小的比较和开边界的控制行是同一行。余量是对手整车功率减去候选整车功率，闭式残差为 0。

名义质量在 599 个合法格中有 456 格四行都严格领先，最近的是 1455 kg，降量 145 kg。名义 CdA 在 649 个合法格中有 616 格严格领先，最近的是 0.615 m²，降量 7/200 m²。现有覆盖 1550 kg 和 0.62 m² 都比这两个目标更靠近基准，因此盖不住四个工况；再把它们提交给解析器还会因为 no-op 被拒绝。

## 少改一格的反例

1456 kg 仍在 [1000, 2000] kg 内，低于 1600 kg，也不是 1550 kg。名义提案解析器会接受它，但这不是四工况目标。同一名义密度下，v60 的两行和 v100_rr12 仍严格领先，v100_rr10 的整车功率差为负，记录中的 `one_step_less_margin_W` 就是这个差。它不是 0。

0.616 m² 同样会被名义解析器接受，并只在 v60_rr12 上落到对手后面。压力栏的 1447 kg 与 0.608 m² 也各有一行余量为负；这两格不提交为提案，避免把密度端点写成原生案例。

## 滚阻两点与密度区间

每个速度上，质量目标的余量随 Crr 线性增加，CdA 目标的余量随 Crr 线性减少。因此只要两个已给滚阻点 0.01 和 0.012 都严格领先，这两点之间的滚阻也严格领先。这只对该速度和该密度成立。0.009 会使名义 1455 kg 在 v100 上落后，0.013 会使名义 0.615 m² 在 v60 上落后。基准滚阻声明范围 [0, 0.02] 不是这两个工况点，不能拿来扩大结论。

压力栏里，质量余量随密度线性下降，CdA 余量随密度线性上升。两端都严格领先时，1 到 1.3 之间也严格领先。ρ=1.4 已使 1446 kg 在 v100、Crr=0.01 上落后，所以不能延伸到声明范围之外。

## 精确记录

```text
RD72-G118-RECORD
study_identity=d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933
pilot_sha256=8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38
gravity=196133/20000
speed_tokens=16.666666666666668,27.77777777777778
crr_pair=1/100,3/250
nominal_density=49/40
pressure_densities=1,13/10
mass_baseline=1600
mass_override=1550
cda_baseline=13/20
cda_override=31/50
scientific_validation=unvalidated
provenance=assumed
method=analytical
column=mass/nominal
parameter=mass-kg
unit=kg
opponent=lower_drag
comparisons=4
control_scenario=v100_rr10
control_density=49/40
open_relation=strictly_below
open_bound=407794740740740734259259259259259/280190000000000000000000000000
bound_on_teaching_grid=false
grid_target=1455
grid_token=1455
reduction=145
minimum_margin_scenario=v100_rr10
minimum_margin_density=49/40
minimum_margin_W=1150048868312694279246707818922479423868312757/1000000000000000000000000000000000000000000000
one_step_less=1456
one_step_less_scenario=v100_rr10
one_step_less_density=49/40
one_step_less_margin_W=-1574020576131750383123292181077520576131687243/1000000000000000000000000000000000000000000000
one_step_less_relation=strictly_behind
one_step_less_input_rejection=none
one_step_less_failing_comparisons=1
legal_grids=599
strict_winners=456
closed_form_residual_W=0
column=cda/nominal
parameter=drag-area-m2
unit=m^2
opponent=lighter
comparisons=4
control_scenario=v60_rr12
control_density=49/40
open_relation=strictly_below
open_bound=498601370370370454629629629629633/810185185185185314814814814814820
bound_on_teaching_grid=false
grid_target=123/200
grid_token=0.615
reduction=7/200
minimum_margin_scenario=v60_rr12
minimum_margin_density=49/40
minimum_margin_W=295296296296300289827407407407883796296296296309/250000000000000000000000000000000000000000000000
one_step_less=77/125
one_step_less_scenario=v60_rr12
one_step_less_density=49/40
one_step_less_margin_W=-1034039351851842293371296296295139351851851851821/625000000000000000000000000000000000000000000000
one_step_less_relation=strictly_behind
one_step_less_input_rejection=none
one_step_less_failing_comparisons=1
legal_grids=649
strict_winners=616
closed_form_residual_W=0
column=mass/pressure
parameter=mass-kg
unit=kg
opponent=lower_drag
comparisons=8
control_scenario=v100_rr10
control_density=13/10
open_relation=strictly_below
open_bound=709300518518518506481481481481481/490332500000000000000000000000
bound_on_teaching_grid=false
grid_target=1446
grid_token=1446
reduction=154
minimum_margin_scenario=v100_rr10
minimum_margin_density=13/10
minimum_margin_W=388504886831259033138004115224331275720164609/250000000000000000000000000000000000000000000
one_step_less=1447
one_step_less_scenario=v100_rr10
one_step_less_density=13/10
one_step_less_margin_W=-292512474279852132454495884775668724279835391/250000000000000000000000000000000000000000000
one_step_less_relation=strictly_behind
one_step_less_input_rejection=none
one_step_less_failing_comparisons=1
legal_grids=599
strict_winners=447
closed_form_residual_W=0
column=cda/pressure
parameter=drag-area-m2
unit=m^2
opponent=lighter
comparisons=8
control_scenario=v60_rr12
control_density=1
open_relation=strictly_below
open_bound=70328156481481493518518518518519/115740740740740759259259259259260
bound_on_teaching_grid=false
grid_target=607/1000
grid_token=0.607
reduction=43/1000
minimum_margin_scenario=v60_rr12
minimum_margin_density=1
minimum_margin_W=45954282407407908768935185185244907407407407409/31250000000000000000000000000000000000000000000
one_step_less=76/125
one_step_less_scenario=v60_rr12
one_step_less_density=1
one_step_less_margin_W=-13191840277777535777569444444415277777777777777/15625000000000000000000000000000000000000000000
one_step_less_relation=strictly_behind
one_step_less_input_rejection=none
one_step_less_failing_comparisons=1
legal_grids=649
strict_winners=608
closed_form_residual_W=0
RD72-G118-END
```
