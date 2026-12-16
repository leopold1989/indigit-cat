# RD72-C14：单变量初始阻力功率等效设计量

对应 #167、REQ-039.4/.7。源码入口只读本地定义，不启动原生求解、重放、网络或外部模型：

```powershell
C:/Python312/python.exe -B -m tools.design_study validate --input tools/qa/rd72/pilot.json
C:/Python312/python.exe -B -m tools.design_study plan --input tools/qa/rd72/pilot.json
C:/Python312/python.exe -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_equivalence.py -v
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_interval.py -v
```

使用已核实 Python 3.12.6 标准库，无新增依赖。必须在包含 `tools` 的源码根运行。
只接受冻结 pilot 内容身份
`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。
输入文件可移动，空白和对象键顺序可变化；内容身份规则沿设计研究工具，另输出本次实际输入字节 SHA-256。
不读取 #117 私有原始资料、运行目录或其输出。

## 计算与适用条件

复用 `study_plan_input.load_side_snapshot` 的单次有界读取、严格定义加载和 `make_plan`。
输入先执行现有 SI/来源/范围、预算与控制变量约束，再核对冻结内容身份。
复用 #148 `rd72_interval_math.bind_study`、`G`、`saving_mass`、`saving_drag`：

```text
P_m = Δm × g × Crr × v                  [W]
P_A = ρ × ΔCdA × v³ / 2                 [W]
Δm_eq = P_A / (g × Crr × v)             [kg]
ΔCdA_eq = P_m / (ρ × v³ / 2)            [m²]
```

两项等效点分别只改质量、只改 CdA。减重等效点固定 CdA=0.65 m²；CdA 等效点固定质量=1600 kg。
不能把二者拼成联合改造。仅计算初始、平路、正车速、无风、throttle=brake=0 的阻力功率；
不表达整个轨迹、累计能量、发动机效率、燃油、电池或 SOC。除数 v、Crr、ρ 及提案降幅必须为正。
计划案例仍逐例核对单变量不变量、legacy 密度控制、零坡度/风/驱动/制动和定义/计划身份。

g=9.80665 m/s²，来源是 #148 与 G1/G4 共用的固定标准重力假设；
ρ=1.225 kg/m³，取 `baseline.air-density-kg-m3.value`，来源 `assumed`。
速度和无量纲 Crr 从各工况展开后的实际 options 读取；质量与 CdA 降幅从各自受控提案相减得到，
分别为 50 kg 与 0.03 m²。没有硬编码四个反解结果。
所有 pilot 物理参数均为 assumed/unvalidated，不能称为实测或厂家参数。

算术沿 #148 的 `Fraction(str(已核验 binary64))` 约定，**不是**未经转换的任意十进制原始 token。
使用 pilot 中 16.666666666666668、27.77777777777778 m/s，不先截成六位显示数或替换为理想 50/3、250/9。
精确有理数完成反解、差额、目标和闭区间判定，再转换有限 JSON 数值。
`exact_rationals` 保留约分后的精确值（整数或 `分子/分母`），可直接用 `Fraction(text)` 回代；
`exact_power_residuals_W` 两项均应为字符串 `"0"`。这是公式一致性，不是求解残差或车辆验证。

## 四工况可核对表

下表仅为固定 pilot 的解析显示值，保留 9 位小数；JSON 保留未截断输出及精确有理数。
“追加”始终等于“等效总降幅 − 原提案降幅”。正号要求更多降幅，负号表示所需总降幅更小；
负号不表示需要在当前提案上继续减去其绝对值。

| 工况 | Crr [1] | Δm 总量 [kg] | 相对 50 kg 追加 [kg] | 目标质量 [kg] | ΔCdA 总量 [m²] | 相对 0.03 m² 追加 [m²] | 目标 CdA [m²] |
|---|---:|---:|---:|---:|---:|---:|---:|
| v60_rr10 | 0.010 | 52.048015037 | +2.048015037 | 1547.951984963 | 0.028819543 | −0.001180457 | 0.621180457 |
| v60_rr12 | 0.012 | 43.373345865 | −6.626654135 | 1556.626654135 | 0.034583451 | +0.004583451 | 0.615416549 |
| v100_rr10 | 0.010 | 144.577819548 | +94.577819548 | 1455.422180452 | 0.010375035 | −0.019624965 | 0.639624965 |
| v100_rr12 | 0.012 | 120.481516290 | +70.481516290 | 1479.518483710 | 0.012450043 | −0.017549957 | 0.637549957 |

这八个目标均在 pilot 声明的质量 [1000,2000] kg、CdA [0,1] m² 闭区间内部。
JSON 按每个等效点输出 `declared_target_range`、`range_source`、`target_in_declared_range`、
`target_range_relation`（below/above/inside/on boundary）。此范围仅为原输入声明，不能证明制造或实车可行。
越界解析值不会被夹到边界或写回输入；底层计算的范围测试覆盖负目标、边界及显示值相同但实际跨界的反例。
CLI 只接受原冻结输入，不能借底层数学函数把其他研究点升级为本任务已计算案例。

## JSON 与失败合同

正常 stdout 为一份有限、ASCII 转义、排序键 JSON，schema=`rd72-equivalence-1`，
`command_status=ok`、`scenario_count=4`、`planned_case_count=12`、`native_invocations=0`。
每行含 scenario_id、三个完整 caseID、model_version、csv_schema、实际 SI 工况、原提案功率、
`mass_to_match_original_cda` 与 `cda_to_match_original_mass`。
两个对象分别用 `total_reduction_mass_kg` / `total_reduction_cda_m2`、
`signed_extra_reduction_mass_kg` / `signed_extra_reduction_cda_m2`、`target_mass_kg` / `target_cda_m2`。
`extra_direction` 为 additional_reduction / less_reduction / tie，判定在舍入前完成。
`point_status=analytical_not_solved`；`labels` 始终 analytical/assumed/unvalidated，科学状态始终 unvalidated。
输出不给原生运行或重放认证；原有记录是否完整、重现或实车准确须由相应证据另行判断。

| 退出码 | 含义 |
|---|---|
| 0 | 命令完成；`--help` 为 argparse 帮助文本。均不表示科学验收 |
| 2 | 参数/输入/路径/身份/支持条件拒绝；stdout 返回 failed JSON，含 error.code/path/reason |
| 1 | stdout 写入/编码失败，不能保证错误 JSON 送达；不会伪造成功 |

输入错误沿既有 `invalid_input`、`invalid_json`、`duplicate_key`、`unsupported_schema`、
`out_of_domain`、`missing_input`、`resource_budget`；文件错误 code=`io`，内容身份不符=`identity_mismatch`。
错误只给受控字段路径和稳定原因；未知键/任意枚举、JSON 解析文本、本机路径不回显。
不支持缩写、额外选项或任意命令。输入为最大 256 KiB、深度 16 的本地普通文件；
拒绝 UNC/device/ADS、链接、Windows reparse/junction 及包含这些跳转的祖先。
路径检查针对受信任本地存储，不声称抵御有权限者在检查与读取间替换文件。
不创建输出文件或改写输入；仅 stdout 输出。`-B` 避免字节码缓存。

## 验证解释

专项回归覆盖四工况身份、精确同功率回代、追加符号与目标、v²/Crr/ρ 比例、
精确平局两侧邻点、零/负/布尔/非有限输入、闭区间舍入反例、单变量破坏、
严格 JSON/身份/路径保护、只读性，以及真实 CLI 正反例和 Windows 默认管道输出。
用独立 70 位 Decimal 算术排列核对反解；同时对照原 G1/G4 固定 `reference.csv`、`savings.csv`、
`boundaries.csv`。后者与本工具同源公式，只算工程一致性，不能冒充独立实验验证。
原 #148 `test_rd72_interval.py` 保留并单独执行；没有放宽原断言或改变 CSV、研究输入。
执行证据由任务树外 `rd72/C14-evidence/` 保存，最终回执记录实际测试数、退出码、提交与原始字节摘要。

本任务未运行求解、重放、封存、Qt、产品构建、CTest、CI、安装、外部模型或定时任务；
等效点未求解、未校准、未经跨家族独立复核，科学状态保持 **unvalidated**。
