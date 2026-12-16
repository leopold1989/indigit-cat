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
