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

## C18：公开 pilot 的离线等效设计比较页

对应 #196、REQ-039.7/.8；只在上述源码 QA 入口增加展示选项，不改变计算器、
安装组件、原生求解或重放流程。原命令默认输出 JSON，`--format json` 与默认输出字节相同；
`--format html` 只将**一次已经成功校验的 `analyze` 结果**在内存转为中文单文件 HTML：

```powershell
C:/Python312/python.exe -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format json
C:/Python312/python.exe -B -m tools.qa.rd72_equivalence --input tools/qa/rd72/pilot.json --format html
C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_equivalence_report.py -v
```

HTML 直接向 stdout 的二进制缓冲区写 UTF-8，无 BOM，不依赖宿主文本编码。
`--format html` 的输入拒绝仍是退出 2 的受控 JSON 诊断，绝不生成正常报告；
展示快照结构异常也返回受控 JSON，不回显异常文本或本机路径。stdout 写入失败仍退出 1。
`--help` 仍是帮助文本。正常 JSON 的 schema、数值、精确有理数和标签不变。

### 无二次转码、拒绝覆盖的保存方法

Windows PowerShell 5.1 的 `>` 会把原生命令 stdout 解码后再按默认文本编码写文件，
不能用它保存此 UTF-8 HTML 原始字节。以下只用已核实 Python 3.12.6 标准库，
在同一个进程调用原 `main`，先在内存接收完整输出，成功后以 `xb` 新建文件。
失败诊断保留为 stdout JSON，非零返回；不会将诊断保存为 HTML。已存在的文件保持原样。
从包含 `tools` 的源码根运行，先选择自己独占的树外目录：

```powershell
$saveEquivalence = @'
import contextlib, io, sys
from tools.qa.rd72_equivalence import main
buffer = io.BytesIO()
with io.TextIOWrapper(buffer, encoding='utf-8', newline='', write_through=True) as stdout:
    with contextlib.redirect_stdout(stdout):
        code = main(sys.argv[2:])
    data = buffer.getvalue()
if code:
    sys.stdout.buffer.write(data)
    raise SystemExit(code)
try:
    with open(sys.argv[1], 'xb') as target:
        target.write(data)
except FileExistsError:
    raise SystemExit('Output already exists; preserved unchanged')
except OSError:
    raise SystemExit('Output write failed; any partial file is retained')
'@
& C:/Python312/python.exe -B -c $saveEquivalence '../C18-evidence/native-pilot.html' --input tools/qa/rd72/pilot.json --format html
if ($LASTEXITCODE -ne 0) { throw "Equivalence export failed: $LASTEXITCODE" }
& C:/Python312/python.exe -B -c $saveEquivalence '../C18-evidence/pilot-equivalence.json' --input tools/qa/rd72/pilot.json --format json
if ($LASTEXITCODE -ne 0) { throw "Equivalence export failed: $LASTEXITCODE" }
```

父目录须已存在；保存器不创建目录，不删文件，不调用子进程。文件名 `native-pilot.html`
仅沿本任务约定表示本机导出，**不是原生求解、原生重放或 #117 的运行报告**。
JSON 的跨系统换行沿原 CLI/宿主规则；字节摘要必须注明宿主，不能把 LF 与 CRLF 混为同一字节证据。

### 阅读顺序与数值表达

1. 原提案对照按实际速度从 60 到 100 km/h、同速度 Crr 从 0.010 到 0.012 排列。
   共同功率尺度只比较 W；实条与虚框分别标出单独减重 50 kg、单独降 CdA 0.03 m²，
   标签和文字方向不依赖颜色。条长只作阅读辅助；取舍文字沿计算器的精确 `extra_direction`。
2. 每工况逐条列出“减重匹配降 CdA”和“降 CdA 匹配减重”。各条明确相同节省功率、固定的另一项、
   总降幅、相对当前对应提案的追加量、绝对目标。正追加写“还需多减”，负追加写“可以少减”，
   精确平局写“无需追加”；显示追加量绝对大小，展开区保留有符号原值。
   不将两条路径叠为联合方案，不把 kg 和 m² 放在同一数轴。
3. 正文功率与质量保留 3 位小数，CdA 保留 6 位。非零但显示舍入将为零时，用“小于最小显示单位”
   表达其大小，方向仍由精确字段决定；不把舍入平局当计算平局。正文是显示精度，不是精度保证。
4. 每工况可展开核对三个完整计划 case ID、研究内容身份、实际输入文件字节身份、模型/CSV 计划身份，
   以及各总降幅、有符号追加量、绝对目标的 JSON 原值和精确有理数；逐项保留声明范围、范围来源、
   精确范围关系和 `analytical_not_solved`。声明范围内不等于车辆可制造或实车可行。

排版沿现有设计研究报告契约的系统字体、高对比正文、表格数字和留白；静态文档不依赖网络、
字体下载、CDN、JS、图片、第三方包或私有研究数据。窄屏将换算三列改为逐行；长身份可断行，
核对表拥有可键盘聚焦的横向滚动区。打印样式展开核对区并保留来源与限制。
这些是实现约定，实际 320px、大屏、键盘与打印效果须另行在浏览器验证，不能由 HTML 解析测试代替。

报告只读取传入的成功结果，不再次加载定义、不启动进程、不读写研究、不计算新的物理量。
全部标签仍为 `assumed / analytical / unvalidated`；四工况八个等效设计点均未运行。
既有公式与精确残差只证明解析一致性，不构成独立物理证据或科学验收。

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
