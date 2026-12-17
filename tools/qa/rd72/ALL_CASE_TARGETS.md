# 覆盖全部四工况的单变量绝对目标

对应 REQ-039.4 / REQ-039.7 的同单位集合比较。只给操作者本机一个 Python 函数，从冻结 pilot 反求两个单变量绝对目标。每个目标都要在所属口径的全部行上，严格低于未改对手的初始阻力功率，并带出最差一行的功率余量。

不新增命令行、优化器、网络、文件保存、模型字段或求解。科学状态保持 `unvalidated`，结果保持 `unknown`。不读取 #117，不启动原生运行或重放。

从含 `tools` 的源码根、用本机 Python 3.12 调用。Windows 已核实解释器是 Python 3.12.6；那次实机复核不在本主机上，记为未执行。

```python
from pathlib import Path
from tools.qa.rd72_all_case_targets import all_case_targets

result = all_case_targets(Path("tools/qa/rd72/pilot.json"))
```

输入只有这一条本地路径。函数把该文件有界读入一次，再 `make_plan` 与 `bind_study`，并复用 `equivalent_reductions`、`saving_mass`、`saving_drag`。返回值里的物理量是 `Fraction`。`target_token` 才是给既有提案命令的十进制文本。

## 两个方向

两个方向分开求，不能拼成联合改造。

| 方向 | 改哪一台 | 对手 | 对手保持 |
| --- | --- | --- | --- |
| `mass-kg` | `lighter` 的绝对质量 | 未改的 `lower_drag` | 质量为基准，CdA 为原 override |
| `drag-area-m2` | `lower_drag` 的绝对 CdA | 未改的 `lighter` | CdA 为基准，质量为原 override |

每一行两车共用该行车速、滚阻和该口径的密度。初始工况仍是 legacy、平路、静风、正车速、油门和制动为零。功率只描述这一瞬间：

```text
P = saving_mass(Crr, v, m) + saving_drag(v, ρ, CdA)
  = (Crr × m × g + ρ × CdA × v² / 2) × v
```

`g` 是既有固定标准重力 9.80665 m/s²，来源为假设。余量是对手功率减候选功率，正值表示候选严格更低。比较用记录到的 SI 十进制所对应的有理数。显示舍入和 binary64 相减都不参与判定。0.65 m² 减 0.615 m² 的精确差是 7/200 m²；`0.65 - 0.615` 的二进制浮点不是这个值。

## 两个口径

1. `nominal_density`：固定 `baseline.air-density-kg-m3.value`（1.225 kg/m³）。名义提案用这一栏。
2. `declared_density_stress`：把 `baseline.air-density-kg-m3.range` 的两端（1 与 1.3 kg/m³）当作教学压力测试。质量临界随密度升高而变紧，CdA 临界随密度降低而变紧，所以只核两端，不把区间内部再抽样。这一栏不是实测不确定度，不是概率，也不是另一次执行；它不改冻结文件，也不生成新的计划案例。

四行不等式的交是开的：绝对目标必须严格小于每一行的临界。临界落在教学格点上时，格点本身是相等，相等也算失败，再取下一格。教学格从 0 对齐，质量 1 kg，CdA 0.001 m²，步长不能当参数传入。返回的是仍落在声明闭区间内、严格低于基准、不同于当前 override、且改变量最小的那一格。没有这样的格时 `representable_target` 为 `None`，不回填基准、原 override 或 0。

少改一格的点一并返回。它若是越界、不低于基准、等于原 override 或不能作为 JSON 十进制写回，排除原因是语法；它若仍是合法数字但某一行余量小于或等于零，排除原因是性能。两类同时成立时语法原因和性能标志都保留。

## 怎样放进名义提案

函数不调用提案命令，也不改 pilot。操作者自己把名义口径的 `target_token` 交给已经存在的命令：

```text
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --mass-kg 1455
python -B -m tools.qa.rd72_proposal --input tools/qa/rd72/pilot.json --drag-area-m2 0.615
```

若名义目标还要经受声明密度两端的教学检查，再手工换用 `1446` 与 `0.607`。这仍然只是同一条既有命令的输入，不表示预算已经批准，也不表示目标可以制造。提案输出里的 `scientific_validation` 仍是 `unvalidated`。

冻结 pilot 上，开临界落在相邻两格之间，所以结果没有因为“恰好落在格点”再多退一格：

| 口径 | 方向 | 控制行 | 控制密度 | 格点目标 | 少改一格 |
| --- | --- | --- | --- | --- | --- |
| 名义密度 | 质量对未改 `lower_drag` | `v100_rr10` | 1.225 kg/m³ | 1455 kg | 1456 kg，性能不达 |
| 名义密度 | CdA 对未改 `lighter` | `v60_rr12` | 1.225 kg/m³ | 0.615 m² | 0.616 m²，性能不达 |
| 密度两端 | 质量 | `v100_rr10` | 1.3 kg/m³ | 1446 kg | 1447 kg，性能不达 |
| 密度两端 | CdA | `v60_rr12` | 1 kg/m³ | 0.607 m² | 0.608 m²，性能不达 |

最差余量是该口径全部行里的最小正余量，行身份是 `scenario_id` 加上该行使用的密度。精确余量以返回的 `Fraction` 为准；上面不把显示瓦数当作判定。

## 身份与纯函数范围

`original_identity.source_sha256` 是这一次读到的原始字节，换行属于身份的一部分。`canonical_identity.study_identity` 是规范定义内容身份 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`，两者不是同一个摘要。

`place_teaching_grid` 只把一个已经算好的开临界放到固定格上。它不接收步长，不读文件，不搜索密度或车辆。冻结 pilot 不会出现“临界正好在格点上”“六位显示相同但有理数不同”或“范围内没有可表示目标”，这些只通过该函数测试。声明区间宽度超过教学格点上限时它直接拒绝，而不是继续搜索。

Linux 上冻结 pilot 是 LF、无 CR。把 LF 换成 CRLF，或换成单独的 CR，字节归一化后可以变回原文件，函数仍然按 SHA-256 拒绝。判断时不去掉空白，也不把两种换行当成同一份输入。StringIO 文本写出来的是 LF；显式二进制里的 CRLF 是另一串字节。Windows 上的宿主换行需在 Python 3.12.6 实机上另核。
