# 科学依据与数据补齐路线

本轮完成资料检索与静态设计，未下载数据、运行求解或验证科学精度。来源阅读深度和许可见[台账](sources.md)。下一阶段应回答“哪一种模型在什么输入域内，可支持哪一种决策”，而不是先生成更多看似完整的数据。

## 按依赖顺序补齐

| 顺序 | 数据 → 来源与单位 | 缺失/状态 | 下一步及可用范围 |
|---|---|---|---|
| 0 | 原创几何、总质量、各组件质量/质心/惯量；m、kg、kg·m²；环境ρ、温度、坡度 | 当前原型是否有相匹配的实测惯量/质心，本轮未核实 | 固定原创几何hash、坐标/原点/质量预算；称重、轴荷和惯量测量或可追溯估算分别标measured/estimated。没有这些，姿态差异无法归因。 |
| 1 | 自由滚行/滑行速度时间、坡度、风、轮压/温度；s、m/s、rad、Pa、K | 同一实体原型的独立道路负载测量缺失或未核实 | 先分离仪器偏差、坡度、滚阻与气动拟合；只有总阻力的曲线不能唯一识别各物理参数。ANL D3可作第三方对照，不能代替自有原型。 |
| 2 | 轮胎Fx/Fy/Mz，Fz、滑移率、侧偏角、外倾、轮压、温度；N、N·m、无量纲、rad、Pa、K | 对当前轮胎/路面组合的独立测试缺失或未核实 | 获取有边界条件的台架数据。FSAE TTC不是可任意下载商用的开放库；研究成员授权与商业授权分开。[S05](sources.md#s05) |
| 3 | 源扭矩/效率/燃料流量图、齿比、双向损失；rad/s、N·m、kg/s、W | 公开图可补代表性动力总成，不能当厂家同款真值 | 优先EPA engine/eMotor；逐项区分台架测量、拼接与补外推段。[S01](sources.md#s01)、[S02](sources.md#s02) |
| 4 | OCV(SOC,T)、内阻/动态阻抗、容量、热容、散热与限额；V、Ω、C、J/K、W/K | 当前电池包匹配数据缺失或未核实 | CALCE/NASA可用于电芯级方法对照；不能直接缩放成任意电池包温度/寿命。明确串并联和热边界。[S10](sources.md#s10)、[S11](sources.md#s11) |
| 5 | 悬架硬点、弹簧/阻尼、衬套/行程、路面输入及姿态测量；m、N/m、N·s/m、rad | 同一机构动态验证数据缺失或未核实 | 原创机构测量或独立台架；公开几何只能支撑相应示例。用静挠度、固有频率、阶跃衰减等分层检验，后续再耦合动力。 |
| 6 | 气动六分量、压力/壁面剪应力、流速、参考面积/长度/点；N、N·m、Pa、m/s、m²、m | Windsor等参考体与当前车体身份不等同 | 先用公开参考体检验导入/坐标/积分方法；当前原创车体另做CFD与独立实测。DrivAer数据属于数值参考。[S06](sources.md#s06)–[S08](sources.md#s08) |
| 7 | 完整留出实验：动力、速度、姿态、轮速、能量/温度的同步时序与仪器不确定度 | 尚无本轮可核实的同配置独立闭环证据 | 冻结校准版本后再解封留出集；执行既有验收门槛，保留不通过和域外样本。 |

顺序允许并行收集，不能跳过身份、单位和边界。整车型号名字的重要性可以降低；**组件和试验对象的身份不能取消**。不同车胎、几何、地板、轮转条件的数据不能拼成一辆“实测车”。

## 论文与方法支撑

| 来源 | 支撑的下一步 | 不能证明 |
|---|---|---|
| Shao等，2022，Credibility Consideration for Digital Twins in Manufacturing，Manufacturing Letters；[NIST](https://www.nist.gov/publications/credibility-consideration-digital-twins-manufacturing) | 按用途组织验证、确认、不确定度与生命周期证据 | 已建立数字孪生认证或当前项目已可信 |
| NASA CFD验证教程；[NASA](https://www.grc.nasa.gov/www/wind/valid/tutorial/tutorial.html) | 分开代码/数值验证与物理模型验证，记录网格与迭代误差 | 两网格接近就等于实验正确 |
| FASTSim Validation Report，2021；[机构记录](https://research-hub.nlr.gov/en/publications/future-automotive-systems-technology-simulator-fastsim-validation/) | 借鉴动力/能耗分层对照和案例报告结构 | 与另一个程序相同即与真实汽车相同 |
| The Formula SAE Tire Test Consortium—Tire Testing and Data，SAE 2006-01-3606；[原文](https://www.millikenresearch.com/TTC_SAE_paper.pdf) | 设计轮胎数据清单、工况覆盖与试验元数据 | 某一轮胎拟合可跨轮胎/温度/路面使用 |
| DrivAerNet++，2024；[论文](https://arxiv.org/abs/2406.09624) | 大规模几何/流场代理任务和形状留出基准 | CFD标签是风洞实测，或研究许可等于商业许可 |
| Ashton等，DrivAerML，v2 2025；[论文](https://arxiv.org/abs/2408.11969) | 比较尺度解析CFD参考；论文描述500个变形参考体 | 当前车体、当前雷诺数的真实精度 |
| Kamenev等，DoMINO，2025；[论文](https://arxiv.org/abs/2501.13350)、[NVIDIA示例](https://docs.nvidia.com/physicsnemo/latest/physicsnemo/examples/cfd/external_aerodynamics/domino/README.html) | 研究外气动代理、几何到场的离线计算和保真度/速度权衡 | 神经网络自己产生独立验证真值；未见几何也准确 |

本轮主要阅读页面、摘要和官方说明，未对所有论文全文、补充材料与原始试验逐页复核。论文表是具体研究入口，不是系统综述或新颖性检索完成声明。

## 可执行的数据获取步骤（后续工作，尚未执行）

### EPA动力图

1. 打开[完整发动机图页面](https://www.epa.gov/vehicle-and-fuel-emissions-testing/combining-data-complete-engine-alpha-maps)，选一个具体机型、排放版本和发布日期包；电驱从[eMotor页面](https://www.epa.gov/vehicle-and-fuel-emissions-testing/combining-data-complete-emotor-alpha-maps)进入。记录最终下载URL、文件名、发布日期和sha256，不依赖“最新”别名。
2. 原始ZIP只读存储，读取说明及表头；为每张表记录轴、单位、缺失值、实测/补全区域、附件/逆变器边界。不要把完整图全部标measured。
3. 原文件不覆盖；生成规范副本：rpm→rad/s乘2π/60，kW→W乘1000，g/kWh→kg/J除3.6×10⁹。若原列已是kg/J不可二次换算。来源标签只用项目允许的五种，混合数据以分区/点附加来源。
4. 保留禁用/域外掩码；不对峰值功率、怠速、负扭矩空白任意填常数。先检查τ·ω、燃料正流和效率定义，再进入指定配置。
5. 同一图内插值点不是独立验证；安排未用于标定的台架/整车工况。

### Windsor / 本地 Mean Results

1. 从[NWTF数据登记页](https://www.nwtf.ac.uk/dataset/1709/)核对参考体、带轮/无轮版本、关联论文、下载说明和权利；本轮未拿到可复核的包内清单。
2. 对用户已有Mean Results目录建立只读清单与逐文件hash，再核对README、原始ZIP、作者/试验编号。**目录名相同不是数据身份相同。**
3. 明确二维坐标平面、量纲/无量纲化基准、U∞、地板/车轮边界、测点位置及有效区遮罩。缺少第三速度分量或脉动统计须明确缺失。
4. 在3D场景中把二维切片定位到正确参考几何，可显示平均示踪线。不能凭切片补成3D瞬态湍流，更不能为当前车体回写气动力。
5. 渲染烟雾与物理求解分开：受支持速度场的粒子推进可以由场查询驱动；解析装饰流/随机扰动标“示意”。风机转速只是视觉/控制量，只有标定关系才能代表来流速度。

### DrivAerNet++ / DrivAerML / DoMINO

1. 分别读取数据集和权重的实际版本许可。[DrivAerNet仓库](https://github.com/Mohamedelrefaie/DrivAerNet)列CC BY-NC 4.0；DrivAerML论文描述CC-BY-SA，须再核实下载包条款，不能混用许可结论。
2. 本项目禁止下载厂家CAD。本轮仅给论文/登记入口；获取几何前先核实原创/参考体来源及项目契约，未满足时只做元数据研究，不下载几何。
3. 从最小样本核查面片法向、坐标、压力基准、壁面剪应力定义、ρ/U∞/A/L/力矩参考点。压力是否为Pa、归一化量或运动学压力须按文件说明转换。
4. 按几何家族、设计变体及工况划分train/calibration/test；同一形状的近重复网格不能跨集合。检查预训练模型是否见过测试几何；不确定就标污染风险。
5. 首次实验比较简单基线与代理：面积加权压力误差、积分力/力矩、域外拒绝及推理资源。最后另用未参与训练的实验体验证。GPU加速仅缩短计算，不增加证据独立性。
6. DoMINO先离线批量生成带模型hash/数据hash的候选场；经准入后才让UI消费。不要让实时语言模型输出力值绕过单位/有效域/预算保护。

### 电池与整车

[CALCE](https://calce.umd.edu/data)按电芯与测试协议选择OCV、动态和阻抗资料；[NASA aging](https://data.nasa.gov/dataset/li-ion-battery-aging-datasets)适合电芯循环/退化方法对照。先核对电流正负、温度°C→K、Ah→C、时间间隔和截止条件，再按不同电芯/试验留出。单次端电压曲线不能独立辨识全部热参数。

ANL D3的存在由[ANL官方资料](https://publications.anl.gov/anlpubs/2021/08/167512.pdf)支持；本轮两个站点入口访问失败，暂列“需人工确认”，不编造直接ZIP。找到入口后按Test ID/配置/传感器说明取原始时序，保留不可观测量，避免从图像读数假称原始测量。

## 数据契约与检查报告

建议原始包放在仓库外的受控存储；Git仅放允许再分发的少量fixture、来源清单、转换脚本和报告。这是建议路径布局，未创建目录：

```text
<controlled-data-root>/
  raw/<provider>/<dataset>/<version>/        # 不改写
  normalized/<conversion-version>/          # 单位/坐标规范副本
  splits/<frozen-split-id>/                 # 文件hash到用途映射
  evidence/<experiment-id>/                # 配置、结果、误差、失败记录
```

每个数据项记录：source URL及版本、sha256、许可文件、对象/试验ID、五类provenance、原单位→SI转换、坐标/参考点、有效域、测量不确定度、缺失字段、训练/标定/验证用途、派生链、执行版本。公共下载不等于允许再分发。

检查报告保留用户要求的列：

| 数据项 | 来源与单位 | 自动检查结果 | 异常原因 | 可用范围 | 验证状态 |
|---|---|---|---|---|---|
| 未来导入项（模板，非真实执行结果） | URL+hash；原单位→SI | 未执行 | 元数据待获取 | 待确认 | 尚未验证 |

四类状态独立记录并保留日期/证据：**格式通过、物理一致性通过、与参考数据一致、尚未验证**。“参考数据”还要标measured或CFD等类型；与CFD一致不升级为与实验一致。格式失败不得自动补成assumed成功。

## 公式核对时的最小口径

- 动力端口P=τω；齿轮按流向处理效率，内损只计一次。
- 能量变化等于边界净输入减损失；若损失已入热库存，总能量式不能再减同一项。
- 气动q=ρ|v_rel|²/2，F=qAC；力矩还需参考长度L，转移点需r×F；表面压力/剪应力积分必须固定法向和参考点。
- 电池以放电电流为正时Pdc=(Voc−IR)I，SOC导数为−I/Q。选根、功率域、温度/SOC域和R→0极限必须显式处理。
- 一阶热模型C·dT/dt=Q−H(T−Tb)可以解析求解；解析式也可能有浮点消减，不能只验总账。
- 参数辨识、数值收敛、独立实验误差是不同任务。新增采样方案不能偷偷替换[冻结条件](../../ACCEPTANCE_CONDITIONS.md)。

后续验收设计：先解析/守恒/不变性检查，再时间/网格收敛，再分组件独立实验，最后组合场景及不确定度。具体科学阈值沿用项目冻结文件；缺失阈值先提修订草案。本轮没有执行这些检查。
