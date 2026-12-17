# 一个速度下的整车滚阻差选型

标签：`assumed` / `analytical` / `unvalidated`

操作者在本机 Python 里调用 `tools.qa.rd72_paired_force.paired_force`。没有命令行。函数只读一次冻结试点，用已有工况 ID 绑定该工况的 SI 初速，再套用调用者给出的整车滚阻差闭区间。不读记录卡或目录，不调模型，不向车辆施力。接收到数字只说明调用者交来了区间，不能当成测量已经属实、完整或独立。试点的名义密度、名义 Crr 和声明范围是公共假设：不是实测，也不是同一台架的第二组证据。

本次检出的人工记录卡是同目录 [PAIRED_MEASUREMENT.md](PAIRED_MEASUREMENT.md)。临界对照是另一张单，同目录 [PAIRED_FORCE_REFERENCE.md](PAIRED_FORCE_REFERENCE.md)。两条都是本检出里的相对路径，用同名本地文件，不改用旧卡。本函数的测试不读取临界对照表，也不把它的数字当作期望值。两份文件都不由函数导入。这里不自动读取研究，不联网取卡，也不提交结果。

历史版本只作标注。#290 的提交 `1ab884a8` 是更早的空白卡；#305 那棵单独检出当时没有 `PAIRED_MEASUREMENT.md`。#340 合并 #310、#322 和 #288 之后，本检出已有记录卡。#310 的提交 `566d5058` 是修订卡的历史提交，本检出的 `PAIRED_MEASUREMENT.md` 就是这份修订卡。#288 的临界对照表就是本检出的 `PAIRED_FORCE_REFERENCE.md`。

`paired_force` 只取冻结试点的名义空气密度，没有密度参数。记录卡上“测量滚阻时空气密度”是测量条件，两侧可以不同，但那不是共同目标。一个共同目标密度区间只交给 `paired_density`。不要把两次测量各自的空气密度写成这个共同目标，也不要分别乘到两侧的 CdA 上。

## 调用

实际签名是 `paired_force(pilot, scenario_id, s_lower=None, s_upper=None)`。没有密度参数。下面两次调用就是这组签名。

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

\(v\) 与 \(\rho\) 来自同一次 `load_pilot` 和 `bind_study`。\(v\) 是工况初速的 SI 值，不从 `v60` / `v100` 标签换算。\(\rho\) 永远是冻结试点的名义空气密度。现场密度只要不同，就不能用这个结果直接下结论。本函数没有密度参数，也不会在缺测时把名义值或声明范围填成测量。共同目标密度区间用下面的 `paired_density`。

\(S>0\) 表示 lighter 的滚阻大小更小。\(D>0\) 时 `lower_drag` 更省阻力功率，\(D<0\) 时 `lighter` 更省，\(D=0\) 为并列。D 的单位是 W。S 已经包含载荷效应，名义质量差的滚阻项不能再加一次。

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
- 把共同目标密度传给本函数。密度区间不是这条名义入口的参数。

## 共同目标密度

标签仍是 `assumed` / `analytical` / `unvalidated`。

操作者调用 `tools.qa.rd72_paired_force.paired_density`。密度两端是仅关键字参数。没有命令行。函数不读取、不导入同目录的 [PAIRED_MEASUREMENT.md](PAIRED_MEASUREMENT.md)，不改试点，不调模型，不施力。卡片上的手算由这条本地函数承接；卡片本身仍不导入。不要把这张卡自动读成研究、拿去联网或提交结果。

两个方案比较同一工况、同一正初速。车体 +X 向前，静风，平路，油门和制动都是 0。S 的定义与上一节相同，\(S>0\) 仍表示 lighter 的滚阻大小更小，已经包含载荷，不再加名义 Crr。D 仍是 \(P_{\mathrm{lighter}}-P_{\mathrm{lower\_drag}}\)，单位 W。两侧共用一个目标密度区间，不用两份实测密度分别乘各自的 CdA。测量滚阻时的空气密度与这个共同目标区间不是同一项。未知相关性时，下面的矩形是保守包络，角点不是已经测到的第二组证据。触零、证据缺口或信息不足时停止，不把未知填成 0。

\[
D_L = \mathrm{saving\_drag}(v,\rho_L) - v S_U
\]

\[
D_U = \mathrm{saving\_drag}(v,\rho_U) - v S_L
\]

下界取最小密度和最大 S，上界相反。可行相关性未知时，这是矩形的保守包络。四个角点能否同时出现并不知道。角点反号只说明包络跨过 0，不能断言现场已经发生翻转。`field_reversal_asserted` 恒为 false。

\(\rho_L=\rho_U\) 时公式退回上一节的 \(D=\mathrm{saving\_drag}(v,\rho)-vS\)。该密度再等于冻结名义值时，D 的闭区间、区间关系和 `selection` 与 `paired_force` 相同。`recommendation` 只有在严格单侧时才是 `lower_drag` 或 `lighter`。仅相等的 `selection` 为 `tie`，推荐为空。触零、严格跨界和信息不足都没有推荐，并彼此分开：触零另记 `touch_side` 为 `lower` 或 `upper`。

密度必须为正，并且落在冻结文件声明的闭区间里。声明范围只是接受限度。调用时不给密度，函数不会把声明范围或名义值填进目标。缺一整组 S 或一整组密度时，关系是 `unknown`，`supplements` 只列出 `rolling_difference_S` 或 `shared_target_density`，不算 D。缺单端、零或负密度、越出声明范围、浮点、布尔、换行或空白、超长、倒序、非法工况都拒绝。拒绝文本只有分类名。

实际签名是 `paired_density(pilot, scenario_id, s_lower=None, s_upper=None, *, rho_lower=None, rho_upper=None)`。密度两端只能用关键字。下面两次调用就是这组签名。

```python
from fractions import Fraction
from tools.qa.rd72_paired_force import paired_density

# 缺整组：未知，并指出要补的项。声明范围不会被填成现场范围。
paired_density("tools/qa/rd72/pilot.json", "v60_rr10", Fraction(1), Fraction(2))

# 假设的共同目标，不是实测。低密度可以推翻名义密度下的选择。
paired_density(
    "tools/qa/rd72/pilot.json",
    "v60_rr10",
    Fraction(1),
    Fraction(2),
    rho_lower=Fraction(1),
    rho_upper=Fraction(1),
)
```

假设短例，都不是记录卡上的数：

- 用试点字面量算出的名义滚阻差，只在名义密度下比较，`v60_rr10` 会落到 `lower_drag`。把共同目标改到声明范围的低端后，同一 S 的整车功率差变号，变成 `lighter`。名义入口不能代替这个低密度结果。
- 同一 S 若把共同目标取成整个声明区间，矩形包络严格跨过 0。函数不给推荐，也不把两端反号说成现场已经翻转。
- 不给密度的两端。函数停在未知，并要求补充 `shared_target_density`。声明区间仍然只是限度。
- 密度或 S 只给一端、写成浮点、带 LF 或 CRLF、倒序、小于等于 0，或落到声明范围外面。函数拒绝，不回显数字或路径。
