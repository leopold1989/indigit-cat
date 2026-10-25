# CFD 集成任务6：来源登记与标准外流基准选择

| 字段 | 内容 |
|---|---|
| 编号 | CFD-SOURCES-001（任务6来源登记） |
| 对应任务 | cfd-engineering-integration-20261024 task6；批准计划与高精度复核已读 |
| 作者 | twin-validation-pm（DeepSeek 家族；按 2026-10-24 路由声明 deepseek/deepseek-v4-flash，effort high） |
| 日期 | 2026-10-24（Asia/Shanghai） |
| 结论 | 选定 NASA/TMBWG NACA 0012 2DN00 作为唯一标准外流验证基准：几何、参考力数据、边界条件与 Re=6e6 可追溯；正式实验不确定度、匹配 Cp、六分量参考与质量 profile 仍缺失，故只登记来源与预登记关系，科学准入 blocked |
| 状态 | 未验证 / 科学 blocked / 未经独立复核（两关同族；第三审计 disabled/reserved） |

本文件只登记来源、身份、许可、哈希与适用域，不改模型、参数、代码或任何验收状态。所有数值保留原文单位与定义；缺失写“缺失”，不插值、不补零、不用另一车型或另一雷诺数代替。

## 1. 只读输入与哈希

| 输入 | 字节 | SHA-256 | 用途 |
|---|---:|---|---|
| D:/数字汽车/docs/evidence/EVD-032.md | 8,260 | 1cc6d89998aabccd7841faec0c27f309efa31be9133e1eab8f5aa54d27c16adc | DrivAer 身份、许可、适用域 |
| D:/数字汽车/docs/evidence/CFD-BENCHMARK-CANDIDATES-001.md | 4,884 | a47bab22d6bce9dad2e76d3a2d113f8668b6ce3a809d0395f8f1461e64cefb99 | AhmedML / WindsorML / DrivAerStar 候选边界 |
| docs/design/DES-036.md | 39,202 | 3014634f62dc7a0097a7bbdb33583b110e7ea2cb1b8d029e436425393b609ea4 | 质量 profile 提案、六分量合同、C 包只读事实 |
| docs/design/DES-026-sources.md | 15,321 | def2cd1afe2326d45cc3159023e9e118d6bdf605c93f5243a533bdf6a4ac411d | 公开资料、Loughborough 原件与 CSV/DAT 关系 |
| docs/PRD.md | 21,721 | 035089608110079920ddfbaed03876cf7a4507fc22d3dca3a26bf828162c07bc | PRD §5.5 / §7.1 气动与验收文本 |
| docs/ACCEPTANCE_CONDITIONS.md | 9,888 | e2835794c8982ea6a2057f208249f52bbc615a510301d96887f05f893f284eaf | ACC §4 冻结门槛 |
| docs/requirements/REQ-017.md | 17,644 | af72083115c0bb450b6f3610e8a0ad91ebdd6bd37699fd8940ca996b9bf77db8 | 任务1已接受授权澄清 |
| tools/simulation_data/results/C-aerodynamics/validation.json | 46,779 | 62895449ce9b1a0202a7a30b104477ee4f62c12bd46dfa91a4c3523c970903fa | C 包执行/科学状态与三网格差 |
| tools/simulation_data/results/C-aerodynamics/sources.json | 296 | 8929819fcad94e17fbfe79852c394f6f3b0f8af340f5cedefb84065725d9e9ea | C 包来源与标定/holdout 缺口 |
| tools/simulation_data/results/C-aerodynamics/iteration-log.json | 1,309 | 3b934f36667db61d5274f8154cf2e2a25b49eaa6bd6cbcefc32d64a61075be50 | C 包三级网格系数与差值 |
| tools/simulation_data/results/C-aerodynamics/configuration.json | 1,052 | 9b8e2a548add942d7b5bb3a05eca1257d21a1eb06f424f0302e904f037f1c0bb | C 包 18 工况与假定平台 |
| tools/simulation_data/results/C-aerodynamics/full-package-manifest.json | 118,750 | d74d48b084bbac091fc86bae7232945608a18f7c478937cadbb2cdae6b3535d7 | C 包清单 |
| E/task-1/independent-review/verification.json | 17,818 | 054f36f5ff3289e58c4cc5d31d48ee6c7744b05e57eb7aaffebdd41253e3083c | 任务1独立确认 |
| C/dispatch-packets/task6-evidence.json | 2,684 | 08a6c107391a3d502d7b3416da1c8d5bc8d7a06d6ab6e7d3ec98c5985d551e7c | 本次任务边界 |
| C/routing-authority-current.md | 11,710 | 09d9b029b8ec2af8b0e9498866563f88833926d6db1da6179ce2f4e3d5ed3794 | 生产/复核模型路由 |
| C/notepad.md（可变工作便笺） | 3,326 | a5ad95ab4318d4b0419c42cee7b2e8ea81515f75cc433c5dada5e5df486682ab | 仅历史捕获元数据；非当前值，也不构成不可变批准证明 |
| C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/cfd-engineering-integration-20261024-execution/approved-plan.md | 77,263 | ba0accb3156b34c6d735a0da2a503020a9af0c55207ee8e953f381e89459a42b | 不可变批准计划快照；任务6验收依据（完整绝对路径） |
| .omo/drafts/cfd-engineering-integration-20261024.high-accuracy-review.md | 6,129 | 5c40012211258f9352bef2c5741640d722db9e8b807acae32eacd05eb6367f9f | 高精度计划复核 |

E = .omo/evidence/cfd-integration-20261024/a001；C = .omo/cfd-engineering-integration-20261024-execution。表中保留简写，完整路径见任务6 receipt/manifest。

原登记曾把 cfd-a 的 `.omo/plans/cfd-engineering-integration-20261024.md` 活进度副本记作批准计划（77,265 bytes / `4a33e5a6adfe039862a6b921a96de3debbe944981e1c747bc9ba37adc3381759`）；该快照未被保留，不能复核，已由上方 canonical `C/approved-plan.md` 的 77,263 bytes / `ba0acc...a42b` 取代。C/notepad 与任何 progress copy 的字节/哈希只作捕获时历史元数据，不证明当前内容，也不得作为当前不可变批准依据；新 repair manifest 不把这些可变条目列为权威输入。

C 包五个受引文件的哈希与 DES-036 §10 已登记的 C sources / validation / manifest 值逐项一致（configuration、iteration-log 另作只读事实引用）；这是只读一致性核对，不是重新执行 CFD。EVD-032 与 CFD-BENCHMARK-CANDIDATES-001 位于原 D 工作树的未跟踪文件；本次只读并记录字节哈希，没有把它们复制进交付分支。

## 2. 基准筛选（一次收敛，不做广泛 ML 数据重扫）

| 候选 | 类型/权利 | 是否有原始几何、参考、BC、Re、不确定度 | 决定 |
|---|---|---|---|
| NASA/TMBWG NACA 0012 2DN00 | 标准二维外流验证；TMR 仓库 CC0-1.0（仓库范围；具体再分发见 rights-matrix） | 几何公式与 12,299 点表面、Ladson CL/CD、远场约 500 弦长、Re=6e6；正式 u 缺失 | **选中** |
| TMR 2D 零压力梯度平板 | 验证/理论对照，不是实验验证 | 几何与 BC 有；参考是 Karman-Schoenherr/Coles 理论，非独立测量 | 不选为实验基准 |
| ERCOFTAC Classic Case 30（后向台阶） | 标准分离流；wiki CC BY-NC-SA 4.0 | Cp ±0.009（95%）、Cf ±8%（分离区 ±15%）；但页面归类 confined_flow | 不选：不是自由外流；仅留作对照候选 |
| Loughborough DrivAer | 实测风洞；CC BY-NC 4.0 | 25% 缩比、A_ref 0.136 m²（DAT 0.13560）、40 m/s、Re_L 2.94e6；无力不确定度 | 仅限其自身几何的本地基准；不作基线整车 |
| AhmedML / DrivAerML / WindsorML / DrivAerStar | CFD/ML 派生；CC BY-SA 或 CC BY-NC | 无独立风洞测量；DrivAerStar 的 <1.04% 为作者声明、未独立复核 | 不进入 measured 参考；不下载 TB 级数据 |
| C-aerodynamics 原包 | 项目原创矩形钝体、assumed | 无轮体、无独立参考、无 holdout；末两级最大差约 7.07% | 不作标准基准或 holdout；失败保留 |

本任务不再扩大候选调查。标准外流基准取 NACA 0012，是因为它是同一主来源内同时给出几何、实验力参考、BC 与 Re 的经典外流验证案例；它不能替代整车六分量验证。

## 3. 选中案例的事实

### 3.1 几何

- 名称：altered NACA 0012，尖后缘；页面在 x=1 处闭合，并按 1.008930411365 缩放。
- 定义：y = ±0.594689181×[0.298222773√x − 0.127125232x − 0.357907906x² + 0.291984971x³ − 0.105174606x⁴]。
- 弦长归一化为 1；物理弦长、绝对尺寸与风洞模型尺寸：缺失。最大厚度约 11.894%（相对延伸弦），来源为 TMR 页面。
- 表面点文件 12,299 个数据点（文件共 12,303 行，含 4 行头），SHA-256 74e147db4fa052be7ab79465a756c55b39b1786bfd7141a86257e89586728ae1。

### 3.2 流场与边界条件

| 项 | 来源事实 | 状态 |
|---|---|---|
| Re | 每弦 6,000,000 | 已登记 |
| Mach | 0.15（可压缩代码的“essentially incompressible”建议） | 已登记 |
| 转捩 | 大部分翼面全湍流；参考力数据为 tripped | 已登记 |
| 远场 | 供给网格的远场距翼型约 500 弦长 | 已登记 |
| 壁面 | no-slip；最细网格最小法向间距 4×10⁻⁷，平均 y+ 约 0.1–0.2 | 仅最细层 |
| 入口湍流 | 页面要求报告 inflow turbulence variables，但未给数值 | **缺失** |
| 物性 | 温度、压力、rho、mu 未给 | **缺失** |
| 其它网格层 y+ | 449×129、897×257 未给 | **缺失** |

### 3.3 参考数据

| 量 | 文件/来源 | 条件 | 是否匹配 | 用途 |
|---|---|---|---|---|
| CL、CD | CLCD_Ladson_expdata.dat；Ladson NASA TM 4074, 1988 | Re=6e6，M=0.15，tripped；80/120/180 grit 三族，分别 17/18/18 行，共 53 行 | 力：匹配 | 主参考；80 grit 为主，另两族同实验族 |
| Cp | CP_Ladson.dat；Ladson/Hill/Johnson NASA TM 100526, 1987 | 文件头 M=0.3、free transition、模型展弦比 1.333 | **不匹配** | 不作同工况 Cp 验证 |
| Cp 备选 | Gregory & O'Reilly | Re=3e6 | **不匹配** | 仅作历史对照 |
| CL 最佳拟合 | 0012.mccroskeydata.cl.dat；McCroskey AGARD CP-429, 1988 | 拟合线 | 派生 | 只作量级诊断，不作 holdout |
| Cf | 页面明确“没有已知表面摩擦数据” | — | **缺失** | 只能数值诊断 |
| 六分量 / CM | 参考只有 CL、CD | — | **缺失** | 不能验证 AeroMap 六分量 |

### 3.4 不确定度

- CL/CD 的正式实验不确定度、覆盖因子和重复测量统计：**缺失**。页面只给“不同实验之间有差异”“近失速二维性很差”“数字化数据只是近似”等定性说明。
- Cp 的正式 u：**缺失**；且现有 Cp 文件条件不匹配。
- Cf 的 u：**缺失**；无参考数据。
- 数值侧：ACC §4 的三级网格、关键系数末两级差 ≤2% 是冻结门；近零物理尺度没有批准值，因此不能计算科学 PASS。
- 结论：即使 2% 网格门通过，也只说明该网格序列的数值敏感性，不能声称“与实验误差 ≤2%”。

### 3.5 三层网格

| 层 | 网格 | 翼面点 | 下载入口 | 已下载 | SHA-256 |
|---|---|---|---:|---|---|
| 1 | 449×129 | 257 | github.com/TMBWG/turbmodels/blob/main/NACA0012_grids/n0012_449-129.p2dfmt.gz | 否 | 缺失 |
| 2 | 897×257 | 513 | github.com/TMBWG/turbmodels/blob/main/NACA0012_grids/n0012_897-257.p2dfmt.gz | 否 | 缺失 |
| 3 | 1793×513 | 1,025 | github.com/TMBWG/turbmodels/blob/main/NACA0012_grids/n0012_1793-513.p2dfmt.gz | 否 | 缺失 |

页面说明：每个粗网格是下一层细网格的隔点副本；本预登记只冻结索引比 2。物理 h 比因网格拉伸不假定为 2；未计算阶数，标 order_unavailable，直到物理间距、单调性和壁面分辨率获批准。

### 3.6 已保存的最小来源件

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| tmbwg-naca0012.html | 21,326 | 1aefab52ef9b079ecc9f0dbf3426cec68f32458216ea7fb25d14d2d3701ff400 |
| tmbwg-naca0012-grids.html | 17,664 | eba62f08e79241542d33f3ce5fa34a4f91b91c90d2b0b01caf8cfb8e58d24941 |
| n0012points_superbig_clust_fix.dat | 824,246 | 74e147db4fa052be7ab79465a756c55b39b1786bfd7141a86257e89586728ae1 |
| CLCD_Ladson_expdata.dat | 1,343 | 78cd2f6aa4968e80f44cbf6c96f699bd9c6e45681d958ec528a10cf72ed23357 |
| CP_Ladson.dat | 6,331 | 547e022634a360cd7697813543348cd447ee0038cdbc8f00a5296c7822ec7af8 |
| 0012.mccroskeydata.cl.dat | 250 | bf5848c235cedffef4e307f5cb52be1e7146bd5e480c202824a59d6d9754924e |
| TMBWG-LICENSE.txt | 7,048 | a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499 |
| tmbwg-license-api.json | 10,733 | 93c4c3a66a1400e88adf3b1514c6e3074226efbd7ce9b5ca59339f2d0eb164f8 |

完整检索记录、URL、HTTP 状态、字节与时间戳见 E/task-6/sources/retrieval-log.json；短摘录与哈希绑定见 E/task-6/sources/excerpts.md。未使用的搜索/404 探针也保留为审计痕迹，并明确标“not evidence”。

## 4. 本地实际事实

### 4.1 C-aerodynamics 原包

- 18 个工况、16 个中网格工况；一个 anchor 有三级网格：15,132 / 51,912 / 121,056 cells。
- 六项末两级归一化差：0.07074545、0.02735172、0.03849358、0.00103164、0.00701988、0.03275428；最大 7.0745%，超过冻结 2%。
- sources.json：calibration_set=null、independent_holdout=null、parameters=assumed；几何为原创矩形钝体、无轮体；求解器 Ubuntu openfoam=1912.200626-1、simpleFoam、kOmegaSST。
- validation.json：execution=complete，science=unvalidated，formal_CFD_gate=not_admitted，independent_reference=missing。
- 结论：执行完成不等于科学验证；C 包保持 map_eligible=false。不得用新的近零尺度重判该历史包，也不得把它当本任务的基准或 holdout。

### 4.2 Loughborough DrivAer（EVD-032）

- 105 文件、306,013,281 bytes；25% 缩比三尾部；A_ref 0.136 m²（DAT 0.13560）、轴距 0.697 m（DAT 0.69675）；40 m/s、Re_L=2.94e6；固定地面、开冷却通道、未做堵塞修正。
- 零偏航约 ±0.1°（README）或 ±0.2°（论文），差异未决，不挑较小值。
- 压力为 184 个离散测点；流场为二维统计 PIV，2,501,625 行中 1,012,911 行为 -9999 哨兵（约 40.49%）；CSV 与 DAT 是同一实验的不同格式。
- 许可 CC BY-NC 4.0；只能本地非商业研究，不得再分发或商用；教育用途不自动等于商业许可。
- 适用域：只适用于 DrivAer 25% 几何与其自身条件；不能作 BMW 330i / Model 3 基线，不能验证原创车壳，也不能把离散 Cp 当完整压力面。

### 4.3 车辆身份与质量定义（本任务不用于任何整车比较）

| 对象 | 年款/市场/配置 | 驱动 | 轮胎 | 质量定义 | 本任务结论 |
|---|---|---|---|---|---|
| NACA 0012 | 不适用（翼型，不是车辆） | 不适用 | 不适用 | 不适用 | 只作外部流基准；不产生车辆参数 |
| DrivAer | 通用研究几何，无厂家年款/市场/配置 | 不适用 | 未给 | 未给 | 只限其 25% 几何；不能填 baseline |
| C-aerodynamics | 原创矩形钝体，无年款/市场/配置 | 不适用 | 无轮体 | platform mass 1,600 kg、sprung 1,440 kg、unsprung 40 kg/轮、CG 0.55 m 等均为 assumed | 工程执行；不是基线整车 |
| BMW 330i 2024 US RWD / Tesla Model 3 2024 US RWD | 项目基线身份（本任务未复核年款/配置细节），且没有匹配的 CFD 数据 | 后驱（项目基线声明） | 未核对 | 未核对 | 不做气动比较；列为缺失/未验证 |

任何后续整车比较都必须先核对年款、市场、配置、驱动、轮胎与试验质量定义；本任务没有取得同身份 CFD 测量，故不建立任何车型精度声明。

## 5. 来源类别与数据性质

只使用五类来源：official_spec、measured、calibrated、estimated、assumed。

| 数据 | 来源类别 | 说明 |
|---|---|---|
| NACA 0012 Ladson CL/CD | measured | 外部风洞实验的数字化参考；有实验条件，但正式 u 缺失 |
| TMR 网格/页面/表面点 | 资料（不适用五类参数来源） | 仓库 CC0-1.0；不是车辆参数 |
| C 包 CFD 结果 | estimated | CFD 派生；data nature=derived CFD，不新增来源枚举 |
| C 包平台/工况参数 | assumed | 原始配置明确 assumed |
| DrivAer 风洞数据 | measured | 仅其几何与条件；无正式力不确定度 |
| AhmedML / DrivAerML / WindsorML / DrivAerStar | estimated | CFD/ML 派生，不是独立风洞测量 |
| 任何 OEM CAD | 缺失 | 未取得；不得进入科学或分发清单 |

## 6. 缺失与恢复输入

| 编号 | 缺失 | 恢复所需输入 | 负责角色 |
|---|---|---|---|
| B1 | 已批准的质量/迭代 profile 与近零物理尺度 | physics-architect 设计 + 用户明确批准（DES-036 当前 PROPOSED/UNFROZEN） | physics-architect + user |
| B2 | NACA0012 的物性与入口湍流量 | T、p、rho、mu、k/omega 或 intensity/length scale 的批准定义 | physics-architect |
| B3 | CL/CD 正式实验不确定度 | Ladson TM 4074 或独立复现的 u、覆盖因子 | reference-researcher + evidence |
| B4 | 匹配的 Cp | Re=6e6、M=0.15、tripped、二维数据；或明确批准不使用 Cp | reference-researcher |
| B5 | 六分量与力矩参考点 | 匹配几何/条件的六分量测量与 CofR | reference-researcher + physics-architect |
| B6 | 独立 holdout | 独立实验/几何，未参与任何标定，运行前冻结 | physics-architect + evidence |
| B7 | 匹配整车几何/BC/参考 | 有权完整几何、轮/地面/冷却条件、六分量实测 | vehicle-lead + reference-researcher |
| B8 | 第三方具体制品权利 | 论文、CAD、原始数据的单独权利审查 | vehicle-lead + user |
| B9 | 已核实求解器运行时 | 任务2回执、OpenFOAM 版本/哈希与执行机 | build-runner + cpp-implementer |
| B10 | 完整物理消费端口 | 任务13/16 联合生产端口与六分量消费者 | cpp-implementer |

## 7. 不能宣称

- 不能宣称 NACA 0012 已验证本项目的 CFD 求解器、AeroMap 或整车；它只是外部标准基准的来源与预登记对象。
- 不能宣称与实验误差 ≤2%；2% 是网格末两级差门，不是实验精度。
- 不能宣称六分量气动图已验证、C 包已合格、BMW 330i / Tesla Model 3 基线气动已通过。
- 不能把 DrivAer 数据再分发或商用；不能把 DrivAer 当作基线整车或原创车壳证据。
- 不能宣称 DES-036 质量 profile 已批准，或把工程执行完成写成科学完成。

## 8. 独立性与 QA

- 实际派发声明：deepseek/deepseek-v4-flash / high；本次会话自识别为 deepseek-v4-flash。未取得独立 provider 运行回执，不把它写成跨家族证明。
- 把关1（simulation-reviewer）与把关2（本卡）均为 DeepSeek 家族；最终两关同族，标“未经独立复核”。第三审计保持 disabled/reserved。
- 任务1独立门已确认（verification.json）；本任务只依赖该确认，不继承其 1,443 个证据文件的哈希。
- QA：固定解释器 D:/数字汽车/tools/.venv/Scripts/python.exe；JSON 正例 exit 0；格式坏例 exit 1；合同检查 98 项；8 个负例全部 exit 2。逐项 argv/cwd/stdout/stderr/exit 见 E/task-6/qa/qa-summary.json 与各 receipt。
- 未运行 OpenFOAM、WSL、构建、CTest、GUI 或任何求解器；未修改冻结门、验收状态、代码或模型。
- 检索阶段的 curl 命令（含重定向、404 与搜索探针）曾以 D:/数字汽车 为 cwd；它们只读取 D 工作树并写入 E/task-6，未写 D。发现后所有 QA、格式检查与写入命令均使用 C:/Users/94720/.codex/worktrees/cfd-evidence/数字汽车。D:/数字汽车 未被本任务写入。

## 任务22追加（2026-10-25）

- 本任务未做新的文献广搜；仅引用既有 REQ-040、DES-036/037/038、PRD/ACC §4、EVD-032、已复核的 cfd 契约/实现与旧 C 证据。
- 无 G-REF/G-PROFILE/G-SOLVER/G-PORTS/G-RIGHTS 时不执行科学 run，0 samples。
