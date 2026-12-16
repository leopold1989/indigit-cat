# RD72-G6 滚阻可行区间与选型稳定性

标签：`assumed` / `analytical` / `unvalidated`

本题把 G4 的临界滚阻推导做成离线命令行工具。输入是 #111 `pilot.json` 与用户假设的闭区间 \([C_{rr}^{\min}, C_{rr}^{\max}]\)。输出只描述**初始平路阻力功率**对照下，选型结论是否会随区间内滚阻变化；不获取测量值，不预测能耗，不改科学状态。

## 1. 命令

```text
python -B -m tools.qa.rd72_interval --input <pilot.json> --crr-min 0.010 --crr-max 0.012
```

- 默认向 stdout 打印稳定有限 JSON（`allow_nan=false`，键排序）；显式 `--format json` 相同。
- 通过 `tools.design_study.definition.load_definition` 与 `planning.make_plan` 绑定研究身份
  `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。
- 核对空气密度、质量差、CdA 差与正初速来自同一对照；平路、无风。
- 不得执行外部命令或原生求解器。
- 上下限都省略时：只输出条件判断（`unknown`）。
- 只给一端、非有限、逆序、或越出 baseline `rolling-coefficient.range`：`command_status=failed`，关系 `illegal`。
- `--input`、`--crr-min`、`--crr-max`、`--format` 各只能出现一次。同值重复或混用 `=` 与分开参数也在读文件前拒绝，返回原 JSON 错误流与退出码 2；不采用最后一次覆盖。

### 可选中文离线报告

```text
python -B -m tools.qa.rd72_interval --input tools/qa/rd72/pilot.json --crr-min 0.010 --crr-max 0.012 --format html > cross.html
```

仅允许 `--format json|html`。HTML 仅在分析成功时写入 stdout，编码固定为 UTF-8 无 BOM，复用同一次 `analyze` 结果，不重新读输入。Windows 下保存原始 stdout 字节（例如 CMD 重定向，或 Python `subprocess.run(..., capture_output=True)` 后 `Path.write_bytes`）；Windows PowerShell 5.1 的 `>` 可能转码，不能用其默认文本重定向验证 UTF-8 制品。失败仍输出 JSON 与退出码 2，不生成错误 HTML；HTML 输出写入失败返回 1。

报告首先列补测决策，然后在同一声明域横轴上对照两种速度，列完整原十进制假设端点、功率节省和有符号差值（W）。速度标题与补测提示列名义车速 60/100 km/h、v60/v100 标签，标题同时保留原始 SI 车速；名义值只用于阅读，不参与计算。域外交点仅作文字说明，不绘入或夹到轴端；零宽与图上小于声明域 0.5% 的区间用位置线与文字说明，不放大端点距离。该阈值只控制绘图可辨性，不改变精确数学分类。临界值与功率是近似显示，显示值不参与选型或补测排序。未知区间不制造测量值或补测优先级。

单页自含样式、无脚本或网络资源，外来文本转义，支持窄屏和打印。原有 `analyze` 接口、JSON schema、研究身份和精确有理数判定保持不变。

## 2. 符号与临界值

| 符号 | 含义 | 取值 |
|---|---|---|
| \(g\) | 重力加速度 | \(9.80665\,\mathrm{m/s^2}\)（标准重力，与 G1/G4 一致） |
| \(\rho\) | 空气密度 | pilot `baseline.air-density-kg-m3`（#111 为 \(1.225\)） |
| \(\Delta m\) | 减重 | \(50\,\mathrm{kg}\)（\(1600\to1550\)） |
| \(\Delta(C_dA)\) | 降风阻面积 | \(0.03\,\mathrm{m^2}\)（\(0.65\to0.62\)） |
| \(v\) | 正初速 | pilot 工况字面量（m/s） |

\[
\Delta P_m = C_{rr}\, \Delta m\, g\, v,\qquad
\Delta P_A = \tfrac12\, \rho\, \Delta(C_dA)\, v^3
\]

\[
C_{rr}^{\star}(v) = \frac{\tfrac12\, \rho\, \Delta(C_dA)\, v^{2}}{\Delta m\, g}
\]

差值约定：`drag_minus_mass_W` \(= \Delta P_A - \Delta P_m\)。正值表示未舍入下 `lower_drag` 更优；负值 `lighter`；零为真并列（不用候选名打破）。实现用有理数比较，禁止显示舍入或私设容差。

适用边界与 G4/`DERIVATION` 相同：平路、无风、正初速、常滚阻、固定质量差与 CdA 差。

## 3. 区间关系（闭区间）

| `interval_relation` | 含义 |
|---|---|
| `strictly one side` | 整个区间严格在临界一侧；该速度下选择不因区间内滚阻变化 |
| `touches boundary` | 恰好一端等于临界，其余在同一侧；端点对并列敏感 |
| `only tie` | 区间退化为单点且恰为临界 |
| `crosses` | 临界落在开区间内部；区间内存在排序翻转 |
| `unknown` | 未提供上下限；仅保留条件判断 |
| `illegal` | 非法输入（单端、非有限、逆序、越界等） |

域外数学交点：若 \(C_{rr}^{\star}\) 落在声明参数范围之外，设 `out_of_domain_math=true` 并写入 diagnostics；不得把该临界写入可运行研究配置。用户假设区间本身仍按上表分类。

用户区间是假设，不是分布、测量误差、认证或已标定值。仅当某速度的判别为 `crosses` 时，工具将该速度列入 `remeasure_priority_speeds`，建议优先在该速度补测一次滚阻。

## 4. 试点读数（核对用）

对 #111 速度字面量与 \(\rho=1.225\)：

| 标签 | \(v\) / m/s | \(C_{rr}^{\star}\) | 区间 \([0.01,0.012]\) | 声明 \([0,0.02]\) |
|---|---:|---:|---|---|
| v60 | 16.666666666666668 | ≈ 0.010409603007483019 | `crosses` | 在范围内 |
| v100 | 27.77777777777778 | ≈ 0.028915563909675052 | `strictly one side`（皆 `lower_drag`） | **域外数学交点** |

## 5. 范围声明

结果仅适用于本题初始阻力功率对照；`scientific_validation` 保持 `unvalidated`。不得把推导当作额外原生点或直接预测能耗。

## G15 精度

`--crr-min`/`--crr-max` 按十进制字面值解析为精确有理数后再比较与显示；禁止先转 float 合并端点。越界、逆序、非法字面值返回结构化 JSON 与退出码 2；`input` 仅回显文件名。

## C30：两种载荷各自偏移的另一种假设

```text
python -B -m tools.qa.rd72_interval --input tools/qa/rd72/pilot.json --candidate-crr-bound 0.00001
python -B -m tools.qa.rd72_interval --input tools/qa/rd72/pilot.json --candidate-crr-bound 0.00001 --format html
```

`--candidate-crr-bound B` 表示两方案**各自独立**在名义 Crr 上偏移 ±B，允许反向。
这是与原 `--crr-min/--crr-max` 的共同 Crr 假设不同的入口；与任一原上下限互斥。
新选项只允许出现一次，禁止缩写。沿用原边界的纯十进制文字规则与 64 字符上限，
不接受指数、十六进制、分数字符串、布尔或非有限值；B 无量纲（1）、非负，0 合法。
每个工况两侧的完整闭区间必须都落在 pilot 声明域 `[0,0.02]` 内，越界失败，不截断。
冻结 pilot 的最大合法共同 B 为 `0.008`，因为 rr12 的上侧已到 `0.02`。

新入口只调用一次 `load_definition`、一次 `make_plan`，再把两对象与精确 `Fraction(B)`
传给已交付的 `rd72_candidate_crr.candidate_sensitivity`。不读原生记录或外部提案，
不启动原生程序或重放，不复制解析数学、不用报告显示值重新判胜负。
成功 JSON 与该内核返回值逐值一致，schema 为 `rd72-candidate-crr-sensitivity-1`，
不添加 `command_status`、输入别名或显示字段；`source=assumed`、
`scientific_validation=unvalidated`、`results=unknown`、`invocations_started=0`。
原参数与默认路径保留原 JSON、诊断与退出码；新模式失败仍为原式结构化 JSON 与退出码 2。

中文 HTML 直接呈现同次快照：

- 四工况共用以零为中心的 W 轴，色带为最小至最大 `D=P_lighter−P_lower_drag`，实线为名义值。
  D 正号表示降风阻方案阻力功率更小，负号表示减重更省；三项有符号数值均独立标注。
- `strictly one side` 表示界内保持名义领先；`touches boundary` 表示最坏端点持平，尚不反转；
  `crosses` 表示可能反转；`only tie` 才是真并列。窄带不放大，显示近零不代替内核分类。
- 首先比较约 60 km/h、1550/1600 kg 两种实际载荷的滚阻，再补约 100 km/h 的载荷对。
  固定轮胎、胎压与温度，记录轴/轮胎载荷分配；rr10/rr12 是假设标签，不是两次实测。
  各工况按最先可持平的每侧界 B* 列脆弱性，不把 B* 当实测精度要求。
- 可展开每工况的单侧、共用、独立持平交点及声明域内性、额外阻力 N 的符号与原 caseID，
  并查研究身份及内核公式。100 km/h 共用交点域外，不代表独立偏移永远不会反转。
- HTML 保留命令行 B 的完整原十进制文字，内核数值以 12 位有效数字近似显示；
  临界上下邻点即使映射到相同 float，也按内核的精确分类显示。打印样式保留展开细节。

静风平路、初始正车速、无驱动制动，固定质量、CdA、rho；没有真实车辆参考数据授权，
未经验证。独立最坏界是用户假设，不是概率、已标定误差、轮胎载荷曲线或制造可行性。
不能据此推断燃油、电量、累计能量、续航或实车精度。

HTML 固定 UTF-8 无 BOM；纯文本借出流也可接收 HTML 字符串，有二进制 buffer 时直接写原 UTF-8 字节。
新模式检测短写并补全，0/None 写入、关闭/只读流、写入或 flush 失败均返回 1。
文档先完整生成再输出；若设备在写出前缀后失败，已写字节不可撤回，**必须丢弃非零退出的全部输出**，
不会在半份报告后追加另一份 JSON 或成功标记。直接调用 `main()` 不关闭、替换或 detach 借出流；
仅模块进程入口在输出失败后将 stdout 描述符改接空设备，防止 Python 退出 flush 把 1 覆盖为 120。
Windows 保存 HTML 应使用 `subprocess.run(..., capture_output=True)` 与 `Path.write_bytes`，
不要用 PowerShell 5.1 默认文本重定向验证 UTF-8 字节。

针对性验证入口（标准库，不运行 solver）：

```text
python -B -m unittest discover -s tests/design_study -p test_rd72_interval*.py -v
python -B -m unittest discover -s tests/design_study -p test_rd72_candidate_crr*.py -v
```

C30 新测试内嵌 #248 `worst-case-boxes.csv` 的 pilot-formula 精确分数摘要，
不依赖树外证据文件，也不读取旧原生档案。包括四组 60 位十进制近界邻点、
真实进程的编码/无缓冲/关闭管道、借出流的短写/flush/只读失败，以及原参数回归。
测试和浏览器读图只证明工程行为，不构成科学验收。
