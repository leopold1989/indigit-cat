# 风洞实验文献调研记录（WINDTUNNEL-LIT v0.1 草案，未冻结）

| 字段 | 内容 |
|---|---|
| 编号 | WINDTUNNEL-LIT v0.1（调研记录，**不是证据卡，未冻结**） |
| 目的 | 用 SciSpace 检索风洞实验论文，提取气动测试方法与量值，补充本项目资料库（气动 Cd/CdA、升力、侧风、滑行阻力 A/B/C 的文献侧背景）。不产生车辆对比，不升级来源等级 |
| 撰写 | reference-researcher 检索 + 落盘（2026-10-15，deepseek-v4-pro） |
| 检索方式 | SciSpace 语义检索（4 个自然语言问题），提取 conclusions / methods_used / findings / results 四列 |
| 状态 | **草案 v0.1 / 未冻结**。复核人、复核日期、冻结批准均待定 |
| 结论 | **未验证**。本文不产生整车对比，不授权对外使用任何数字 |
| 红线 | 不改变既有 Cd×A 的 `assumed` 来源等级；本文列出的任何论文量值都**不得**填作基线车辆的 `official_spec`/`measured`；不收窄任何冻结区间；不新造外部数值拟合 |

## 0. 版本史与检索方法

| 项 | 内容 |
|---|---|
| v0.1 | 2026-10-15。通过 SciSpace 插件 `search_papers` 以 4 个自然语言问题检索，并用 `add_column` 提取四列摘要。**未回读任何论文原文全文**，未核对 DOI 指向的出版页 |
| 检索日期 | 2026-10-15（Asia/Shanghai） |
| 检索问题 | ① Tesla Model 3 风洞 Cd/迎风面积；② 全尺寸汽车风洞如何测 Cd、现代轿车典型 Cd；③ 全尺寸风洞 vs 滑行试验（coastdown）测阻力与道路载荷；④ 风洞测乘用车升力/侧力系数 |
| 提取说明 | SciSpace 返回的四列（结论/方法/发现/结果）是**平台生成的摘要**，不是论文逐字引文。本节保留为"提取记录"，未经人工回读原文核对，不得当作已核实引文 |

## 1. 检索到的核心文献（12 篇）

编号沿用 SciSpace `unique_id`；被引数为检索日 SciSpace 显示值。

### 1.1 3o1j5uvt2g — 风洞与道路气动阻力对比（coastdown）

| 字段 | 内容 |
|---|---|
| 题名 | Automobile Aerodynamic Drag on the Road Compared With Wind Tunnel Tests |
| 作者 | A. Morelli, Patrizio Nuccio, A. Visconti（都灵理工大学） |
| 年份/来源 | 1981；SAE Technical Paper 810186 |
| DOI | 10.4271/810186 |
| 被引 | 16 |

提取（SciSpace 摘要，未回读原文）：

- 结论：全尺寸风洞与道路测得的阻力系数只有很小差异；coastdown 法测总阻力可靠。
- 方法：对 3 辆中型欧洲车（1 辆 notch-back、2 辆 hatch-back）做全尺寸风洞 + 道路 coastdown；风洞在稳定车速下测同一批整车，另做道路减速效应补充测试。
- 发现/结果：风洞与道路阻力系数仅小幅差异；额外室内外测试用于隔离气动阻力。

### 1.2 5dyu58qgw0 — 道路滑行 vs Pininfarina 与 MIRA 风洞

| 字段 | 内容 |
|---|---|
| 题名 | A Comparison of On-Road Aerodynamic Drag Measurements with Wind Tunnel Data from Pininfarina and MIRA |
| 作者 | G. M. Le Good, Jeff Howell, Martin A. Passmore, Antonello Cogotti |
| 年份/来源 | 1998；SAE Transactions 980394 |
| DOI | 10.4271/980394 |
| 被引 | 34 |

提取（SciSpace 摘要，未回读原文）：

- 结论：基础车 coastdown 阻力系数比 MIRA 风洞高约 0.009，比 Pininfarina 移动地面风洞高约 0.002。
- 方法：1990 款 Rover 820Si；coastdown 对比 Pininfarina 全尺寸移动地面风洞与 MIRA 常规固定地面风洞（六分量地板天平，标称 27 m/s）。
- 发现：轮子转动时整车阻力更低（轮子运动影响显著）；Pininfarina 移动地面在平滑底板下与道路趋势一致；MIRA 与 Pininfarina 静止皮带低估前扰流板/后扩散器效果。

### 1.3 49xucy0i7t — 紧凑型 SUV 道路 vs 风洞阻力

| 字段 | 内容 |
|---|---|
| 题名 | Aerodynamic Drag of a Compact SUV as Measured On-Road and in the Wind Tunnel |
| 作者 | Jeff Howell, Chris Sherwin, Martin A. Passmore, Geoff Le Good |
| 年份/来源 | 2002；SAE Technical Paper 2002-01-0529 |
| DOI | 10.4271/2002-01-0529 |
| 被引 | 43 |

提取（SciSpace 摘要，未回读原文）：

- 结论：零偏航下风洞与道路阻力相关性良好；不同风洞修正方法造成的差异大于道路数据散布。
- 方法：MIRA 风洞 + MIRA 试车场 coastdown，车载风速计连续测环境条件，拟合速度曲线分离阻力分量。
- 结果：基础 3 门硬顶配置 coastdown 阻力系数约 0.407–0.416；两组操作者间平均差 −0.006；道路数据对不同操作者/时间/条件稳健。

### 1.4 2hzu3yk6jg — 影响乘用车升力的外形因素（风洞）

| 字段 | 内容 |
|---|---|
| 题名 | Some Observations on Shape Factors Influencing Aerodynamic Lift on Passenger Cars |
| 作者 | Jeff Howell, Steve Windsor, Martin A. Passmore |
| 年份/来源 | 2021；Fluids 6(1):44（MDPI，开放获取） |
| DOI | 10.3390/fluids6010044 |
| 被引 | 4 |

提取（SciSpace 摘要，未回读原文）：

- 结论：车头外形对总升力影响很小（但影响升力分布）；车尾外形对升力影响高度显著。
- 方法：对多种小比例乘用车形体做风洞测试，由轴荷确定升力与升力分布，并考虑偏航影响。
- 发现：偏航时升力增量几乎与外形无关（简单体上成立，实车上较弱），且随车长增大而增大。

### 1.5 3wixa860er — DrivAer 模型风洞 + CFD（拖曳与升力）

| 字段 | 内容 |
|---|---|
| 题名 | Experimental and Numerical Investigation of Automotive Aerodynamics Using DrivAer Model |
| 作者 | Lu Miao, Steffen Mack, Thomas Indinger（慕尼黑工业大学） |
| 年份/来源 | 2015；ASME DETC2015-47805 |
| DOI | 10.1115/DETC2015-47805 |
| 被引 | 7 |

提取（SciSpace 摘要，未回读原文）：

- 结论：新的"车轮着地"（wheels-on）悬架装置在移动地面上测拖曳与升力更准确；车轮支撑杆（strut）显著影响拖曳与升力。
- 方法：DrivAer 模型风洞 + OpenFOAM RANS 数值仿真（41.2 m/s，湍流设置与风洞一致）。
- 结果：fastback/sedan 数值阻力比实验低约 1 count；station wagon 明显低估；升力系数在新装置下测得，风洞轮秤限制量测。

### 1.6 smnk75qs95 — 风洞测道路载荷 vs WLTP 风洞法

| 字段 | 内容 |
|---|---|
| 题名 | Road load determination in a wind tunnel compared to the WLTP wind tunnel method |
| 作者 | Isabell Vogeler, Rainer Untermaierhofer, Ralf Petz, T. Schütz |
| 年份/来源 | 2018（会议章节） |
| DOI | 10.1007/978-3-658-21194-3_108 |
| 被引 | 2 |

提取（SciSpace 摘要，未回读原文）：

- 结论：风洞法可测气动阻力，并经车辆固定装置推得滚动阻力与传动系损失等内力。
- 方法：BMW AEROLAB 风洞，单带滚动路面系统；水平测力 + 前轮毂固定，加装载荷单元推断内力；与 coastdown 对比。
- 意义：为风洞直接确定道路载荷（含滚动阻力分量）提供方法学参考。

### 1.7 2ad5pglaqd — 乘用车多种配置气动滑行分析

| 字段 | 内容 |
|---|---|
| 题名 | Aerodynamic coastdown analysis of a passenger car for various configurations |
| 作者 | A. Altinisik |
| 年份/来源 | 2017；International Journal of Automotive Technology |
| DOI | 10.1007/S12239-017-0024-6 |
| 被引 | 11 |

提取（SciSpace 摘要，未回读原文）：

- 结论：FIAT Linea 三种配置的 coastdown 阻力系数与 FIAT 风洞及 CFD 相差 5%–8%。
- 结果：官方阻力系数配置 1/2/3 为 0.268 / 0.320 / 0.357；发动机冷却气流贡献约 9.6%–10.4% 阻力，详细底板贡献约 14.6%–16.7%。
- 方法：全尺寸 coastdown（SAE J1263 / ECE R83）+ STAR-CCM+ 稳态 RANS（realizable k-ε）。

### 1.8 39a7znquby — 真实世界阻力系数是否应为风速加权阻力

| 字段 | 内容 |
|---|---|
| 题名 | Real world drag coefficient – is it wind averaged drag? |
| 作者 | S. Windsor |
| 年份/来源 | 2014（专著章节） |
| DOI | 10.1533/9780081002452.1.3 |
| 被引 | 41 |

提取（SciSpace 摘要，未回读原文）：

- 结论：真实世界阻力系数与理想风洞不同；偏航角显著影响气动与油耗。
- 方法：比较 MIRA / SAE J1252 / TRRL Report 392 三种风速加权阻力系数（C_DW）算法。
- 发现：许多低阻力轿车在 0° 偏航有阻力极小值，0–5° 偏航内 C_D 增大 5%–11%；SUV 极小值较不明显（某些车型 5° 偏航最多 +6–7%）。

### 1.9 2hknthcbft — 用于 WLTP 循环的阻力系数

| 字段 | 内容 |
|---|---|
| 题名 | A drag coefficient for application to the WLTP driving cycle |
| 作者 | Jeff Howell, David C. Forbes, Martin A. Passmore |
| 年份/来源 | 2017 |
| DOI | 10.1177/0954407017704784 |
| 被引 | 13 |

提取（SciSpace 摘要，未回读原文）：

- 结论：仅用 0° 偏航单一阻力系数已不足以刻画乘用车气动阻力，尤其对 WLTP 循环；需考虑偏航角变化。
- 方法：评估单参数（0° 偏航阻力系数）方法在 WLTP 下的适用性。

### 1.10 3l8sh51pvf — 全尺寸道路 vs 小比例风洞（外形影响）

| 字段 | 内容 |
|---|---|
| 题名 | Full-Scale, On-Road Study of the Effect of Automobile Shape on its Aerodynamic Characteristics, and Comparison with Small-Scale Wind Tunnel Results |
| 作者 | Shimon Fanger-Vexler, Joseph Katz, Ammon Foux |
| 年份/来源 | 1985；SAE Technical Paper 850287 |
| DOI | 10.4271/850287 |
| 被引 | 6 |

提取（SciSpace 摘要，未回读原文）：

- 结论：改变乘用车外形显著影响气动特性；多种配置相对原车最大降阻 51%，110 km/h 油耗降 13%；升力最大降 47%。
- 方法：全尺寸道路遥测（传动轴应变测阻力、前后悬架相对位移测升力）+ 小比例风洞对比。
- 结果：降阻最有效为平滑底板 + fastback 外形；降升力最有效为平滑底板 + 前扰流板；全尺寸道路与小比例风洞相关性合理。

### 1.11 1ylt0urcf3 — 汽车气动阻力：现状、未决问题与展望

| 字段 | 内容 |
|---|---|
| 题名 | The Aerodynamic Drag of Cars: Current Understanding, Unresolved Problems, and Future Prospects |
| 作者 | W. H. Hucho |
| 年份/来源 | 1978（专著章节） |
| DOI | 10.1007/978-1-4684-8434-2_2 |
| 被引 | 21 |

提取（SciSpace 摘要，未回读原文）：

- 结论：降低阻力系数对油耗收益显著，C_D 从 0.50 降到 0.30 可省油约 15%；但受当时设计与成本限制 0.30 仍难。
- 方法/发现：综述风洞可视化（羊毛簇、烟线、中性浮力气泡）与流场分区；散热气流平均增阻约 ΔC_D≈0.03，合理设计可降到 ≈0.01。
- 意义：气动阻力分区与量化框架的经典参考，属背景文献。

### 1.12 4klwk8ok23 — 车辆滚动阻力与气动阻力确定

| 字段 | 内容 |
|---|---|
| 题名 | Determination of vehicle rolling resistance and aerodynamic drag |
| 作者 | D. K. Lynn, J. B. McCormick, R. E. Bobbett, C. R. Derouin, J. Nachamkin, W. J. Kerwin |
| 年份/来源 | 1979；IEEE VTC 会议 |
| DOI | 10.1109/VTC.1979.1622705 |
| 被引 | 3 |

提取（SciSpace 摘要，未回读原文）：

- 结论：滚动阻力 k_r 与气动阻力 C_d·A 是车辆（尤其电动车）功率需求的关键输入。
- 方法：coastdown 测试 + 现场即时数据分析；对侧风/路面坡度/轮跳做近似修正，由滑行数据反算风并比对实测风。
- 意义：滚动阻力与气动阻力分离测定的早期方法学参考。

## 2. 跨文献共性发现（提取记录，非已核实引文）

以下为对 12 篇提取摘要的归纳，**不构成对基线车辆任何参数值的核实**：

1. **风洞 vs coastdown 差异量级**：多个研究（§1.1、§1.2、§1.3、§1.7）显示全尺寸风洞与道路滑行阻力系数在零偏航下相关性良好，差异多为 0.002–0.009 C_D 或 5%–8% 量级；coastdown 对操作者/时间/条件稳健。
2. **移动地面与车轮转动**：轮子转动与移动地面显著影响阻力与升力量测（§1.2、§1.5）；固定地面/静止皮带会低估扰流板与扩散器效果。
3. **偏航与风速加权阻力**：单一 0° 偏航阻力系数不足以表征真实道路/WLTP（§1.8、§1.9）；低阻力轿车在 0–5° 偏航内 C_D 增大 5%–11%。
4. **升力**：车尾外形主导升力、车头影响小；偏航升力增量近似与外形无关并随车长增大（§1.4）。本项目当前无升力/力矩模型，此为扩展 AeroMap 六分量时的文献背景。
5. **典型量值（记录，不用于基线）**：FIAT Linea 0.268/0.320/0.357（§1.7）；某紧凑 SUV 0.407–0.416（§1.3）。这些是其他车型的文献量值，**不得**当作本项目 2024 US Model 3 RWD / 330i Sedan 的 CdA。

## 3. 对本项目的意义与边界

- 气动阻力/升力/侧风的**测量方法学**（coastdown vs 风洞、移动地面、偏航加权阻力、升力外形敏感点）对 `docs/PHYSICS_AERO_STATUS.md` 第 3、6 节的扩展方向有背景价值。
- 本记录**不提供**基线车辆（2024 US Tesla Model 3 RWD、2024 US BMW 330i Sedan RWD）的 CdA / Cd / 升力 / 滑行阻力实测值；对应字段在 `docs/BASELINE_PARAMETERS.md` 中仍为缺失或 `assumed`。
- 任何论文量值在进入参数文件或收紧区间前，必须经 `reference-researcher` 回读原文、`twin-validation-pm` 出具证据卡并冻结；同一数据不能既标定又验证。

## 4. 结论

1. 本文是**文献调研记录**，不产生整车对比，结论维持**未验证**。
2. 不改变任何既有参数来源等级、冻结区间或验收门槛；不在动力学模型中写入任何论文量值。
3. 后续若要采用某篇论文的方法或量值，须先回读原文核对书目与数值、确认许可与适用车型/市场/年款，再按 `docs/evidence/TEMPLATE.md` 走证据卡流程。

## 5. 缺口与下一步

| 项 | 现状 | 下一步 |
|---|---|---|
| 原文核对 | 未回读任何论文全文/出版页 | 对拟采用的 1–2 篇（建议 §1.1、§1.2、§1.4、§1.5）由 reference-researcher 核对原文 |
| 车型匹配 | 无一篇为本项目 2024 US RWD 基线车型 | 若需实测 CdA，另检索 Model 3 / 330i 官方或授权风洞/滑行数据 |
| 许可 | SciSpace 摘要可用性 ≠ 原文复制许可 | 引用时核实 DOI 出版方许可，不复制受限图表/网格/全文 |

## 6. 流场可视化补充调研（2026-10-16，供风洞粒子烟流显示参考）

本小节仅服务于 vehicle_scene.cpp 的显示层粒子烟流（非 CFD、非测量）。检索方式为联网检索，书目由 librarian 角色汇总，未经人工回读原文核对，状态维持草案/未冻结。

| 编号 | 文献 | 年份/来源 | DOI/URL | 与粒子烟流显示的关系 |
|---|---|---|---|---|
| V1 | Oda & Hoshino, Three-Dimensional Airflow Visualization by Smoke Tunnel | 1974, SAE 741029 | 10.4271/741029 | 汽车风洞烟雾可视化基础：上游注入、三维绕流展示 |
| V2 | Trinder & Jabbal, Development of a Smoke Visualisation System for Wind Tunnel Laboratory Experiments | 2013, IJMEE 41(1) | 10.7227/IJMEE.41.1.5 | 烟雾发生器与烟耙做法：分层多丝线注入，是本实现烟耙列化喷注的依据 |
| V3 | Experimental Characterization of the Flow Topology Around a Vehicle A-Pillar Using PIV and Fluctuating Wall Pressure | 会议论文 | researchgate.net/publication/27335125（书目不完整，未核实） | A 柱涡：烟线绕 A 柱分离的依据 |
| V4 | Wake Studies of a Model Passenger Car Using PIV | 2002, SAE 2002-01-3335 | saemobilus.sae.org（作者信息未核实） | 尾迹横截面结构与后剪切层：尾迹扰动带的依据 |
| V5 | Avadiar, Thompson, Sheridan, Burton, Characterisation of the Wake of the DrivAer Estate Vehicle | 2018, JWEIA | 10.1016/j.jweia.2018.04.013 | 车顶/侧缘分离剪切层与回流区形状：尾迹振幅包络的依据 |
| V6 | Kounenis et al., Investigations of the Rear-End Flow Structures on a Sedan Car | 2016, SAE 2016-01-1606 | 10.4271/2016-01-1606 | 三厢车尾部流场 PIV：尾部烟线抬升与扩散的依据 |
| V7 | Park et al., Dense Geometric Flow Visualization | 2005, EuroVis | 10.2312/VisSym/EuroVis05/021-028 | 粒子平流与流线渲染方法：显示层粒子运动组织方式 |
| V8 | Krüger et al., A Particle System for Interactive Visualization of 3D Flows | 2005, IEEE TVCG | pubmed.ncbi.nlm.nih.gov/16270866 | 交互式粒子积分与渲染：确定性粒子池设计的背景 |
| V9 | Real-Time Line-Based Flow Visualization | 年份/书目未核实 | i.cs.hku.hk/GraphicsGroup/publications/pdf/... | 平流线段与混合淡出形成尾迹：烟流拖尾淡出的背景 |

设计要点（定性，注入高度等依具体设施而定，未验证为通用数值）：上游烟耙横跨车宽与高度、贴近地面/机盖/车顶分层注入；未扰动区丝线保持连贯，绕机盖与前风挡上翻，部分绕 A 柱分离；车后为回流区，上下剪切层分离，丝线逐渐紊乱扩散，不做完全对称的紧涡。本实现的确定性烟流管、贴地三排注入与尾迹正弦扰动带即按此组织，且全部为显示效果，不写回任何动力学量。

