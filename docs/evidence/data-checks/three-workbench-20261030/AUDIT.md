# 旧 C++ 数据与新低阶物理方案审计

日期：2026-10-30 UTC。角色：生产链只读分析/物理设计支持；不是 AGENTS 的独立把关 1/2。父任务调用配置为 `gpt-6-astra / ultra`；本角色没有独立运行时模型/effort 遥测。未调用外部模型服务，GLM 未使用。

本次只读 `D:\数字汽车` 与上一隔离工作树/证据；新增文件均在本 `audit-evidence` 内。未修改 C++、原工作树、冻结验收门槛，未提交或推送。读取了 AGENTS、copilot-instructions、MODEL_ROUTING、ENVIRONMENT、003 的 spec/plan/tasks、CdA 手册与实际执行记录。用户本阶段 Three.js / 不推 main 的更新优先于旧 003 中 Qt / 推 main 的历史任务文字。新界面不能因此继承旧 003 的 G1/G2/G3 已通过状态。

## 结论

1. 旧 5 秒实验的 6 个包、12 份 CSV、60,012 行，独立解析的时间/哈希/受力/功率/能量关系没有发现失败。GUI 修复前后 CSV 字节一致。当前证据不支持“速度曲线因时间单位或数据绑定错误而整体失真”的判断；这不证明所有 GUI 工况正确。
2. 曲线形状确实包含模型自身的强假设：初始 boost=0、低转速扭矩包络、轮胎热抓地、固定 35/65 扭矩分配、轮胎滑移与换挡断扭矩。2.290 秒进入 2 挡断扭矩，2.469 秒恢复；2.327—2.469 秒速度出现 143 个负增量。后轴滑移率峰值 1.207338，不能把该模型曲线解释成通用实车加速。
3. 30 秒、1 ms 的同二进制独立 A/B 单车运行完成，分别 30,001 点。5 秒数据前缀与旧记录逐行相同。30 秒速度差 4.500344219 m/s（16.201239189 km/h），距离差 42.159135187 m；高速 CdA 效应明显。没有证据需要为美化曲线修改旧 C++ 方程。
4. 新浏览器物理可以采用一个身份独立的原创通用、固定单挡电驱、无滑移低阶模型；不要把它叫作 extended C++ 的移植或等价重算。翼面尺寸/姿态须真实进入公开的系数假设、阻力、下压力、抓地与滚阻链；画面本身不提供 Cd/Cl/CFD 证据。

## 数据、代码与执行身份

历史源码目录：`C:\Users\94720\Documents\Codex\2026-10-29\task-2\cda-teaching-20261030`。

历史证据目录：`C:\Users\94720\Documents\Codex\2026-10-29\task-2\cda-evidence-20261030`。

历史运行记录声称基线 `eed2418d8a396fa729db9eabeb44042a884dc582`；曲线绘制最小修复为父任务提供的未推送 `44861ca`。本角色未调用 git，未独立核实 commit 图；不把这两个声明混写成同一次构建。

实际只读复用的可执行文件为 `task-2\cda-build-20261030\vehicle_cli.exe`，SHA-256：

`43affb5b4c70b053873aedc29a3c28eeec213154b89a203b07e9c05df0969101`

该 hash 与旧执行记录完全一致。此次没有重新构建 C++。`source-file-identities.json` 保存旧工作树与 D 盘当前文件逐文件 SHA-256；下列文件字节相同：extended.cpp、extended.hpp、paired_experiment.cpp、experiment_report.cpp、contact_load.hpp、model_identity.hpp；paired_window.cpp 不同，与仅旧隔离分支修复画刷的已知情况一致。这是相关文件身份核对，不是整个仓库或二进制的重新构建证明。

旧 CSV 模型身份为 `assumed-fixed-split-slip-thermal-v0.8`，schema `longitudinal-slip-thermal-8`。输入质量 1600 kg、油门 0.65、轮半径 0.32 m、每轴组转动惯量 2.4 kg m²；两侧仅 CdA=0.4/0.9 m² 不同。全部为 assumed/uncalibrated，真实车型身份未冻结。两车都是 Coupe 外壳；外壳没有推导 CdA。

实际密度 `1.2041183163746156 kg/m³` 来自干空气标准压强/温度关系。manifest 里的 `--air-density-kg-m3=1.225` 是未参与 extended 计算的兼容字段，CSV 已写 `legacy_density_unused`。UI 若只显示这项配置会误导，须显示实际物理密度及所用策略。

## 已执行审计

标准库脚本 `audit_historical.py` 从原 CSV/manifest 独立计算，不导入生产函数，不调用 C++ 生成期望值。它检查：

- 列重复、缺字段、非有限数、严格递增时间、预期端点/样本数、A/B 时间相等。
- CSV/manifest/comparison/report 的成员摘要，共同冻结选项仅 CdA 不同。
- `F_air=-0.5*rho*CdA*u*abs(u)`、`u=v-wind`。
- `m*a=F_front+F_rear+F_air+F_domain_reaction`（仅本次平路零侧向适用）。
- 前后轮荷总和 `mg`、旧模型自身的准静态接触载荷转移恒等式。
- `K_body=0.5*m*v²`、`K_wheels=0.5*J_axle*(omega_f²+omega_r²)`。
- `P_wheel=sum(T_drive_axle*omega_axle)=T_shaft*omega_shaft`，并使用固定扭矩分配的同一加权轴速。
- 滑移耗散 `F_tire*(R*omega-v)>=0`、轮胎力不超过各轴 `mu*N`、左右轮荷加和。
- 从独立分项重算能量残差；源功、气动功、滑移、滚阻、制动与轮组动能均保留其正确身份。

代数检查使用 `abs(error)<=1e-9*max(1,abs(expected))`，时间检查 `1e-12 s`；这是文本输出/恒等式审计尺度，不修改工程冻结门槛，也不属于实车精度承诺。额外的后处理梯形积分只做诊断，没有将采样后梯形结果等同求解器 DP54 内部能量积分。

| 项 | 5 秒 A | 5 秒 B |
|---|---:|---:|
| 末速 m/s | 16.11878495381942 | 16.052092687483963 |
| 末位置 m | 34.482361429724705 | 34.40478578443053 |
| 最大牛顿方程绝对残差 N | 9.095e-13 | 9.095e-13 |
| 最大机械能账本残差 J | 4.231e-9 | 5.108e-9 |
| 独立梯形积分位置误差 m | 3.125e-7 | 3.089e-7 |

5 秒速度差 0.0666922663354583 m/s，即 0.2400921588 km/h；距离差 0.0775756452941749 m。两条线在正常全量纵轴下应近乎重合。若 UI 展示差值，必须单独标为 A−B，不能暗中拉伸两车物理位置或伪造明显性能差。

历史 repeat 与 baseline 逐侧 CSV hash 一致；swap 的 A 等于 baseline B，B 等于 baseline A；desktop-run1、desktop-run2、desktop-fixed 分别与 baseline A/B 字节一致。详见 `historical-data-audit.json`、最新可复跑脚本输出与 `curve-explanation.json`。

### 时间轴、绑定、采样与绘图

旧 paired_window 的 `PairPlot` 用 `Snapshot.timeS` 作横坐标、`speedMps*3.6` 作 km/h 纵坐标；未发现使用样本序号代替时间。每条线读取对应 `PairFrame.a/b`。显示历史有 2000 点上限并按步数降采样，科学 journal 独立保留；降采样可能遗漏很短的变化，不能用屏幕线条证明所有原始样本被显示。

每次绘线前的 `Qt::NoBrush` 修复处理错误填色，不修改模拟数值。此次没有启动原生 Qt 或重新执行像素回归；旧红/绿日志属于历史版本。新 Three.js 的正确合同应为：图表、HUD、轮转、轨迹只读取同一 `runId/generation/sample.time_s`；单位只在显示边界转换；回放插值不写回原始记录；筛选只隐藏不改写数据；暂停停接受时间，墙钟/风洞教学动画时间另列。

## 30 秒旧 C++ 有界补充实验

原命令使用 `--compare-dir ... --duration 30 --step-s 0.001` 被正式程序拒绝，exit 2：

`paired duration/step exceeds complete journal/report capacity; shorten duration or increase step explicitly`

源码 paired_experiment.cpp 以 64 MiB、extended 每行保守 3072 字节计算完整包容量，30,001 行超出该入口预算。错误输出与回执保存在 `extended-30s.stderr.log`、`extended-30s-execution.json`。目标配对目录没有创建。

随后使用程序已支持的两个独立单车 `--output` 运行，保持 30 秒、1 ms、全部共同条件及各侧 CdA 不变，均 exit 0，约 3.7 秒墙钟。输出在 `extended-30s-single/`，有两侧 CSV、manifest、stdout/stderr 与 execution 回执。它们不是 PairedExperiment 事务，也没有 comparison.json 的完整配对保证；本脚本额外核对时间/共同配置。

| 时间 s | A 速度 m/s | B 速度 m/s | A−B km/h |
|---|---:|---:|---:|
| 5 | 16.118785 | 16.052093 | 0.240092 |
| 10 | 27.666408 | 27.251355 | 1.494188 |
| 15 | 35.771052 | 34.697743 | 3.863913 |
| 20 | 42.336317 | 40.496132 | 6.624666 |
| 25 | 47.021571 | 44.019785 | 10.806431 |
| 30 | 51.385640 | 46.885296 | 16.201239 |

30 秒 A/B 位置为 971.994337345 / 929.835202157 m，差 42.159135187 m。各 30,001 点的代数/时间/哈希审计通过；最大机械能账本残差分别 5.454e-8 / 6.624e-8 J。`prefix-and-analytic-references.json` 另确认新 30 秒数据前 5001 行及表头与旧 5 秒记录逐字符相同（注释里的 duration 不同，不比较整文件摘要）。

解释：同速时 drag 随速度平方增长，所需克服阻力的功率随速度立方增长。长时运行因此更能看出 CdA 变化；但两车即时速度、RPM、热态与换挡时点也随轨迹变化。同一时刻不能用阻力比直接验证 0.9/0.4=2.25，不能断言所有时点 A 的加速度都更大。比如 20 秒 A 已在 6 挡、B 仍在 5 挡，A 即时加速度反而更低；这并不是时间/单位错误。

## 新工作台可实现的最低物理合同

已与主实现者沟通采用独立的固定单挡电驱、直线、理想全轮抓地、无轮胎滑移模型；旧 extended 作为另一个历史数据身份。这个范围可以覆盖质量/轮惯量/动力功率转矩/传动比效率/抓地/滚阻/相对风/空气密度/坡度/翼面耦合，同时避免假装有变速箱换挡、离合器、热轮胎或六自由度。

### 1. 质量、惯量、驱动与抓地

设总质量 `m`（含已明确计入的翼面附件质量），等效轮组惯量 `J`、轮半径 `r`；`j=J/r²`，`M=m+j`。只对无滑移同速轮转成立；若显式积分轮速状态，不能再次把 j 加进平动质量。偏航/俯仰惯量没有状态时应显示“不参与本模型”，不能展示会改变结果的假滑块。

固定传动比 `i` 与机械效率 `eta`，电机转速 `omega=i*v/r`；转矩/功率包络明确由 assumed 参数生成。零速按转矩分支，恒功率分支仅在 `v>0` 使用，不能通过任意 epsilon 创造巨大或有限虚假起步功率。所需轮端广义驱动力 `Fcmd=min(eta*i*Tmax/r, eta*Pmax/v)`，油门作用位置必须在合同中固定，且转矩/功率同时满足约束。

实现者选择将滚阻 `Rroll=Crr*N` 作为作用于车身的等效纵向外阻力；这一近似应写明，不能再从轴上扣一份滚阻矩。令 `R=drag+Rroll+m*g*sin(theta)`（drag 对顺风可为负），正常自由加速度 `a_free=(Fcmd-R)/M`，实际轮胎接地驱动力需求 `Fx_free=Fcmd-j*a_free`。抓地上限限制 `Fx`，不能先 `min(Fcmd,mu*N)` 再除 M。

当 `Fx_free>mu*N`，理想牵引控制支路取 `a=(mu*N-R)/m`、实际轮端广义驱动力 `Fdrive=mu*N+j*a`。由此 `M*a=Fdrive-R` 与接地力预算同时满足。未交付的请求动力不是已发生的滑移耗散。若出现负驱动力、反向接地需求超界、轮荷非正等与所声明模型不兼容的情况，应明确域失败/求兼容状态，不能钳零后保留矛盾的加速度。

每个接受样本至少输出 m、J、r、gear ratio、eta、T/P 上限、Fcmd、Fdrive、实际 Fx、mu*N、是否牵引受限、drag、roll、grade、a、v、x。轮端功率为 `Fdrive*v`，车身平动牵引功率为 `Fx*v`，两者差是轮转动能变化率；不能混标为电池功率。未建模电池/逆变器时保留缺失，不从机械效率虚构 SOC。

### 2. 相对风、密度、坡度与翼面

纵向车身阻力使用 `u=v-wind`、`F_body=-0.5*rho*CdA_body*u*abs(u)`。rho 必须是已冻结的实际使用值/明确策略，不能把兼容字段当计算值。grade 是 rise/run，`theta=atan(grade)`；`mg*sin(theta)` 与 `mg*cos(theta)` 分别处理切向重力和法向载荷，不能把百分比直接当弧度。

尾翼、左右侧翼的共享几何记录给出 span、chord、面积 `S`、角度 alpha 与部件身份；渲染和物理均从该记录读取。有限翼低攻角示例可取 `AR=span²/S`、`CL=2*pi*alpha/(1+2/(e*AR))`、`CD=CD0+CL²/(pi*e*AR)`，然后 `D=q*S*CD`、`Ldown=q*S*CL`，`q=0.5*rho*u²`。左右两片需明确乘 2 或各自列项，不重复计数。

该公式是薄翼/有限展弦比的低阶假设，汽车尾流、地面效应、干扰、流动分离与失速均未解决；`e`、`CD0`、alpha 范围以及侧翼适用性应明确 assumed。0—12°若作为输入范围，只能称教学模型域限制，不是实测失速边界。NASA 的基本关系支持 qSC 和诱导拖曳形式，但不会验证本车几何或给出实际车载翼系数：[Lift Equation](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/lift-equation-2/)、[Induced Drag Coefficient](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/induced-drag-coefficient/)。

总法向载荷 `N=m*g*cos(theta)+sum(Ldown)`，须再进入 `mu*N` 与滚阻；总翼阻力进入 R。由此翼面既可能在抓地受限时提高可用力，也会增加阻力、滚阻和附件质量；不能保证装翼一定加速更快。没有抓地受限时，下压力不应凭空提供前向推力。

当前 MVP 不模拟前后轴分配或俯仰，安装点只用于显示时必须明写“位置未进入俯仰轮荷”。如果今后要对尾翼前后位置产生真实动力学响应，至少计算各部件 `M_y=z*F_x-x*F_z` 并解前后轮荷与载荷转移；仅修改总 N 无法提供该能力。不要把这一扩展默认为已实现。

激活翼面时，逆向来流 `u<0` 不属于该正向低攻角模型。不能静默令下压力为零却保留其他公式并声称支持完整逆风/顺风；可拒绝该工况或明确另立已论证的反向模型。纯车身带符号阻力本身可以支持超车速顺风。零相对风时 q、各气动力为零。

两辆并排显示仍是独立实验，无尾流/跟车气动相互作用。风洞烟线若只是示意，不能以动画读取气动系数或称 CFD 结果。

### 3. 原创默认值与身份

允许用明确 assumed 的教学默认参数开展模型演示；不允许把任意默认值换标签成为 official_spec、measured 或 CFD。几何由原创参数生成不等于气动系数已测量。每个默认值应给出单位、来源类别、说明和适用域；从旧 1600 kg 等示例复用也仍然是 assumed。

每次生成冻结 `runId`、model/modelVersion、solver/step/sample interval、seed（无随机也显式 none）、所有输入/来源、几何与气动模型版本、校验状态与摘要。科学状态始终 unvalidated；“验证通过”必须具体指向哪些解析/软件检查。

### 4. 公式/参数依据清单

| 因素 | 关系的依据 | 参数来源和局限 |
|---|---|---|
| 平动与有效轮惯量 | 牛顿第二定律与 `K=0.5*m*v²+0.5*J*(v/r)²` 自行推导 | m/J/r 为 assumed；无滑移才可消去轮速 |
| 转矩、功率、传动比 | 刚性传动运动学与 `P=T*omega` | 包络为通用电机教学假设；eta 为固定机械效率，不是电池效率 |
| 抓地与轮荷 | 库仑型力预算 `abs(Fx)<=mu*N` | mu 为 assumed 常数，无载荷敏感性、温度、磨损或轮胎标定 |
| 滚动阻力 | `Rroll=Crr*N` 的低阶等效阻力假设 | Crr 为 assumed；本新模型按车身外阻力处理，旧 extended 按轮端阻力矩处理，两者不可混账 |
| 密度/相对风 | 气动相对速度定义；旧 C++ 使用理想气体与标准压强策略 | 新模型固定 rho 属 assumed；旧密度策略不含湿度和实际天气 |
| 坡度 | `theta=atan(rise/run)` 后对重力作正交分解 | 坡度是无量纲，不是角度或百分号数值 |
| 车身阻力、翼面升阻力 | NASA 基本 `q*S*C` 形式，引用见上节 | Cd/Cl 均未由渲染几何或 CFD 测得 |
| 翼面 CL 与诱导阻力 | 薄翼小攻角/有限翼修正 + NASA 诱导阻力形式 | e、CD0、适用角度为 assumed；公式不是本车翼面验证 |
| 翼面重量 | 面密度×面积+支撑质量的教学参数化 | 面密度及支撑质量均 assumed，不是结构强度计算 |
| 作用点力矩扩展 | 刚体力矩 `M=r cross F` | MVP 未施加俯仰/前后轮荷；不能宣称安装位置已反馈 |

该清单区分“方程有基础关系”与“参数有实测证据”；前者不使后者自动成为 measured。

## 独立基线与反例

先用闭式数学问题而非另一份同写法程序验证新积分器。记 M 为有效质量、k=0.5*rho*CdA，均为测试夹具，不是车辆测量参数。

| 适用条件 | 解析速度 | 解析位置增量 |
|---|---|---|
| 恒力 F、无阻力 | `v0+F*t/M` | `v0*t+F*t²/(2M)` |
| 仅二次阻力、v0>0 | `v0/(1+k*v0*t/M)` | `M/k*ln(1+k*v0*t/M)` |
| 恒 F>0 + 二次阻力、v0=0 | `sqrt(F/k)*tanh(sqrt(F*k)*t/M)` | `M/k*ln(cosh(sqrt(F*k)*t/M))` |
| 恒功率 P>0、v0>0、无阻力 | `sqrt(v0²+2P*t/M)` | `M*(v³-v0³)/(3P)` |

`prefix-and-analytic-references.json` 给出独立 Python math 计算的固定数值期望。另需功率/能量/接地抓地不变量；同速翻倍风阻四倍、同速 CdA 比；无翼零面积恢复基线、对称双翼恰好双份、无相对风零气动力；质量/惯量/效率变化敏感性；相同配置 A=B、交换 A/B、离散步长细化；修改筛选/相机/播放倍率不改变底层记录摘要。对分段限幅/域边界不能强求经典 RK4 四阶，不把观察到的收敛阶硬标成全域保证。

跨实现比较只能在同一冻结方程与合同上进行。新单挡无滑移 JS 与旧八挡滑移 C++ 无理由在同一输入数值下产生相同曲线，差异不是某方自动错误。可将旧数据作为导入/时间轴/哈希/绘制回归，独立闭式解作为新生成器的数学基线。

## 复跑入口与剩余边界

```powershell
python -B audit_historical.py 'C:\Users\94720\Documents\Codex\2026-10-29\task-2\cda-evidence-20261030' --output '<全新结果文件>.json'
python -B audit_historical.py 'C:\Users\94720\Documents\Codex\2026-10-31\task\audit-evidence' --run extended-30s-single --output '<全新长测结果文件>.json'
```

脚本拒绝覆盖已有输出。最终脚本 SHA-256 为 `1c96897e5fbc5fdde2b928bbb371e0cf2930a0e3b478be4c4ce6755fad44a69f`，已实跑 `historical-rerunnable-audit-v2.json` 与 `extended-30s-audit-v2.json`，均 exit 0。大 CSV 留本地证据目录，不建议作为前端默认资源或仓库提交。原 C++ 30 秒完整参数/退出码/二进制身份在 `extended-30s-method.json`，每侧执行时间及日志在单车输出目录；本报告不冒称新建 C++、实时 CFD、实车标定、holdout 或跨家族独立门完成。没有影响本审计完成的待批准操作；原配对容量失败有已完成的受支持单车替代路径，并保留能力差别。

### 新源码阶段性只读自检（非最终门）

已读取开发中的 `vehicle-three-workbench/workbench/src/model.ts` 与 `records.ts`。轮惯量/实际接地抓地修正已进入 model.ts。当前 headwind 只允许非负，因而范围是静风/逆风；尚未提供有符号顺风支持。`sourcePower=wheelPower/efficiency` 应称传动前机械功率，不是电耗。

records.ts 的局部 `evaluate(config,sample)` 检查会原样复制 x 与累计能量，不能单独证明时序正确。已向根与实现者报告：重新签名的中间位置跳变可能通过局部恒等式；父任务确认最终 accepted 必须经 Node 局部检查与独立 Python 全轨迹重算联合，Python 不可用时隔离。独立实现正在另一工作树完成，本报告没有提前声称该漏洞已关闭或测试通过。最终应保留“重算 hash 后错误轨迹仍被拒绝”的反例。
