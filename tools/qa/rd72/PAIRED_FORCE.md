# 一个速度下的整车滚阻差选型

标签：`assumed` / `analytical` / `unvalidated`

操作者在本机 Python 里调用 `tools.qa.rd72_paired_force.paired_force`。没有命令行。函数只读一次冻结试点，用已有工况 ID 绑定该工况的 SI 初速，再套用调用者给出的整车滚阻差闭区间。不读记录卡或目录，不调模型，不向车辆施力。接收到数字只说明调用者交来了区间，不能当成测量已经属实、完整或独立。

S 的记录口径见 [#290](https://github.com/leopold1989/indigit-cat/issues/290) 的历史记录卡：[1ab884a8 的 PAIRED_MEASUREMENT.md](https://github.com/leopold1989/indigit-cat/blob/1ab884a8eb2e77e6e6f3a5d235e6ecb7cab9749c/tools/qa/rd72/PAIRED_MEASUREMENT.md)。本检出没有这份相对路径。#288 的临界对照表是另一张单，本函数的测试不读取它，也不把它的数字当作期望值。

## 调用

```python
from fractions import Fraction
from tools.qa.rd72_paired_force import paired_force

# 两端都省略：只有条件与临界 S，没有确定推荐
paired_force("tools/qa/rd72/pilot.json", "v60_rr10")

# 假设的闭区间，单位 N。这不是实测读数。
paired_force("tools/qa/rd72/pilot.json", "v60_rr10", Fraction(1), Fraction(2))
```

工况 ID 必须是试点里现存的场景 ID，例如 `v60_rr10`。它只绑定该场景 JSON 里的正初速（m/s）。计划 case 哈希和候选名不能代替它。同一速度上的另一个名义 Crr 只随结果作情境返回，`used_in_S` 恒为 false，不会变成第二次测量。

S 的两端是有边界的精确 `Fraction`、十进制字符串或整数。布尔、浮点、缺一端、倒序、超长字面量和超长整数都拒绝。拒绝文本只有分类名，不回显路径、工况 ID 或输入数字，也不打开测量记录。

## 判据

车体 +X 向前。滚动阻力大小 \(R\ge 0\)，沿 +X 行驶时接地点的滚阻分量是 \(-R\)。S 用大小，不用带符号的力，也不取绝对值后再减。

\[
S = R_{\mathrm{roll,lower\_drag}} - R_{\mathrm{roll,lighter}}\quad (\mathrm{N})
\]

\[
D = P_{\mathrm{lighter}} - P_{\mathrm{lower\_drag}}\quad (\mathrm{W})
\]

\[
D = \mathrm{saving\_drag}(v,\rho) - v S
\]

\(v\) 与 \(\rho\) 来自同一次 `load_pilot` 和 `bind_study`。\(v\) 是工况初速的 SI 值，不从 `v60` / `v100` 标签换算。\(\rho\) 永远是冻结试点的名义空气密度。现场密度只要不同，就不能用这个结果直接下结论。

\(D>0\) 时 `lower_drag` 更省阻力功率，\(D<0\) 时 `lighter` 更省，\(D=0\) 为并列。S 已经包含载荷效应，名义质量差的滚阻项不能再加一次。

两端都给出时，结果保留精确临界 S、S 的闭区间，以及按 S 反序后的 D 闭区间（下界是较大的 S，上界是较小的 S）。关系直接用已有的 `classify_interval`：`strictly one side`、`touches boundary`、`crosses`、`only tie`。只有整个区间严格在临界一侧时才给出单一选择；恰好等于临界时选择为 `tie`。触及和严格跨界只给出两端选择，没有单一推荐。

两端都省略时关系是 `unknown`。结果里有临界 S 和“低于 / 等于 / 高于”三条条件，`selection` 为空。

返回值是普通 dict，力与功率用 `Fraction`。`measurement_verified` 与 `authenticity_confirmed` 恒为 false，`nominal_mass_term_added` 恒为 false，`scientific_validation` 为 `unvalidated`。

## 假设的短例

下面的区间都是假设，不是记录卡上的数，也不能用来声称已经测过。

- 假设 \(S\in[1,2]\,\mathrm{N}\)。函数给出该速度的临界 S、反序后的 D 闭区间、区间关系和两端选择。
- 假设 \(S=-1\,\mathrm{N}\)。负值表示 lower_drag 的滚阻大小更小，允许比较，不改成绝对值。
- 不给上下界。函数停在条件和临界 S，不推荐方案。

## 应当停下

- 只给一端、布尔、浮点、倒序、空字符串、指数或十六进制、超过 64 个字符的十进制、超过 256 位十进制数字的整数或分数。
- 工况 ID 不在冻结试点里，或不是唯一的正初速。
- 试点字节和冻结摘要不一致，或路径不是本机文件。
- 现场空气密度与冻结名义值不同。
- 油门、制动、风速或坡度不是这条初始滑行假设，或两套设计不是冻结的 lighter 与 lower_drag。
- 手里的量是转鼓主轴力、单轮力、滑行 A/B/C 总阻力、力差的绝对值，或千克载荷。这些都不是 S。
- 把名义质量差的滚阻再加到已经包含载荷的 S 上。
- 缺轮、错轮次、混用速度或方法、未经核对的区间。没有工程师核对过的 S 时不要填数。
