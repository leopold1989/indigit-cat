# 项目数据检查报告 — 2026-10-29

本报告逐项区分格式、物理一致性、参考数据比对和科学验证。**完成数据检查不等于完成仿真科学验收；本次所有条目的科学状态均为“尚未验证”。** 正常项、检查失败、缺失和本轮未执行的检查均保留，不用一个总分掩盖缺口。

- 源码基线：`9a31c231b4589b01295e92d6e1efd7b419859b91`（本地 main）；没有拉取、修改数据、训练或改变验收门槛。
- 采集：2026-10-29，时间戳见证据 JSON（UTC；北京时间 +8）。库存覆盖 `car-data` 158 文件（含 README），另查 A/B/C 完整包及远程 DoMINO 既有回执。不是整个仓库所有测试夹具/历史 build 目录的科学审计。
- 机器入口：[report.json](data-checks/2026-10-29/report.json)。每项都有稳定 ID、路径、来源、单位、检查、异常原因、可用范围、分轴状态、证据和下一步；缺失量不补默认值。
- 原始证据：[本地检查](data-checks/2026-10-29/local-checks.json)、[补充诊断](data-checks/2026-10-29/supplement.json)、[最终限定检查](data-checks/2026-10-29/final-checks.json)、[远程回执快照](data-checks/2026-10-29/remote-checks.json)。含实际命令/退出码、文件散列、采集脚本原文；不包含完整外部测量数组、模型权重或密钥。
- 记录性质：Codex 编制的工程检查快照，**未经独立复核**，不是 EVD 科学验收卡。仅文档/证据写入；不改代码、物理公式、参数或冻结状态列。本次未执行 C++ 构建、Qt、CTest、LLVM 格式门和正式跨家族科学把关。

## 状态含义

| 状态 | 可以说明什么 | 不能说明什么 |
|---|---|---|
| 格式通过 | 明示的解析、列宽、有限值或包契约检查通过；文件头检查另注明 | 不代表所有语义/单位/科学有效性通过 |
| 物理一致性通过 | 仅列明的单位、符号、容量、域界限等不变量通过 | 不等于守恒、数值收敛、实车精度全部通过 |
| 与参考数据一致 | 指明参考类型、身份和比较范围；本报告通过项仅为固定同源转录 | 原件 CSV 与 DAT、同源转换或训练样本都不是独立验证集 |
| 尚未验证 | 没有足够适用证据，或本轮未运行；不能假定成功 | 不表示已证实错误 |
| 未通过 / 阻塞 | 分别表示检查实际失败 / 前置输入缺失；独立记录原因 | 不能自动降门槛、补零或删除失败记录 |

五个轴独立保存为 `format / physical_consistency / reference_agreement / scientific / integrity`。同一项可以“格式通过 + 物理尚未验证 + 科学尚未验证”。`measured / official_spec / estimated / assumed / calibrated` 表示参数来源，不是验证等级；无可归类参数来源时数组为空，不冒充实测。状态字典为 `pass / fail / blocked / not_verified`，科学状态保持 `unvalidated`。

本次生成的证据 JSON 统一保存为 UTF-8 / LF，并在 `.gitattributes` 对 `docs/evidence/data-checks/**/*.json` 设置 `-text`，避免 checkout 改写换行。已核对暂存的 5 个 JSON 与工作区字节一致、4 个被引用证据散列一致；这只约束新报告容器，不改任何原始数据。

## 逐项结果

| 数据项 | 来源与单位 | 自动检查结果 | 异常原因 / 证据缺口 | 可用范围 | 验证状态 |
|---|---|---|---|---|---|
| **DCHK-001 EPA vehicles.csv 原始归档**<br>[vehicles.csv](../../car-data/epa/vehicles.csv) | EPA / fueleconomy.gov 归档，固定 SHA 见 verify-baseline-epa.py<br>单位：原始 mph、mile、kWh/100mi、L 等；非全表 SI | 转录检查 exit 1：仅原始 SHA 不符；13 个引用字段未报数值不匹配。HEAD blob 与冻结 SHA 相同。工作区 50,408 个 CRLF 在内存转 LF 后哈希相同。 | 工作区换行字节漂移；git status 未提示该差异，不能只依赖工作树干净标记。未改源文件，也未放宽校验。 | 故障定位、已归档字段转录研究；当前工作区原件完整性门未通过。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致阻塞<br>**完整性失败**<br>科学：尚未验证 |
| **DCHK-002 Tesla US 2024 RWD 基线**<br>[tesla-model3-rwd-2024-us.params](../../data/baseline/tesla-model3-rwd-2024-us.params)<br>[BASELINE_PARAMETERS.md](../../docs/BASELINE_PARAMETERS.md) | 已引用 EPA 行与来源标签；未从其他年款移植<br>单位：kg、m、m²、W、J、J/m、N、N·m 等；字符串 text | TSV 可解析；仍有 16 项 missing；现有 EPA 字段算术转录未报错，原件哈希门失败。 | 质量、几何、轮胎、传动与载荷等缺项；标签功率/能耗不能定义完整动力系统。 | 身份/标签展示和参数缺口追踪；不能当作完成标定的整车模型。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致阻塞<br>科学：尚未验证 |
| **DCHK-003 BMW US 2024 330i RWD 基线**<br>[bmw-330i-sedan-rwd-2024-us.params](../../data/baseline/bmw-330i-sedan-rwd-2024-us.params)<br>[BASELINE_PARAMETERS.md](../../docs/BASELINE_PARAMETERS.md) | 已引用 EPA 行与来源标签；未从其他年款移植<br>单位：kg、m、m²、W、J、J/m、N、N·m 等；字符串 text | TSV 可解析；仍有 18 项 missing；现有 EPA 字段算术转录未报错，原件哈希门失败。 | 质量、几何、轮胎、传动与载荷等缺项；标签功率/能耗不能定义完整动力系统。 | 身份/标签展示和参数缺口追踪；不能当作完成标定的整车模型。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致阻塞<br>科学：尚未验证 |
| **DCHK-004 EPA 2024 测试车表**<br>[24-testcar-2025-05.xlsx](../../car-data/epa/test-car-list/24-testcar-2025-05.xlsx)<br>[EPA-INPUT-001.md](../../docs/evidence/status-change-drafts/EPA-INPUT-001.md) | EPA 测试车原件；归档 SHA e3a5378f…<br>单位：ETW 原始 lbs；道路负载列的定义/转换须按对应字段字典核对 | SHA 与文档一致；XLSX ZIP CRC 检查无坏成员；本轮未重新选择或连接候选行。 | 已有证据记录 Model 3 驱动字段冲突、330i 多套 Target/Set；model index 身份连接未完成。 | 候选试验条件研究；不可直接填充试验质量和 A/B/C。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-005 EPA 四条目标速度循环**<br>[ftpcol.txt](../../car-data/epa/cycles/ftpcol.txt)<br>[hwycol.txt](../../car-data/epa/cycles/hwycol.txt) | EPA 归档目标速度表<br>单位：s、mph；固定乘 0.44704 转 m/s；梯形积分 m | FTP/HWFET/UDDS/US06 分别 1875/766/1370/601 行；数值有限、时间严格递增、目标速度非负。 | 限定检查未发现异常；未与独立官方距离/跟踪实测比对；另两份 5spd 文件和 GIF 仅做库存散列。 | 驾驶循环输入；物理一致性通过仅指时间、速度符号与单位换算，不证明跟踪控制/能耗精度。 | 格式通过<br>物理一致性通过<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-006 Argonne D3 2020 Tesla 原始试验子集**<br>[raw](../../car-data/argonne-d3/raw)<br>[README.md](../../car-data/argonne-d3/README.md) | Argonne AMTL D3；现有 4 TXT + 1 XLSX，按 README 署名<br>单位：s、mph、N、mi、kW、A、V、°C 等原始混合单位 | 5/5 归档 SHA 一致；4 TXT 均 307 列，8881/7163/13249/19881 行；列宽和第一时间列检查通过。 | 仅查第一时间列；其余测量通道的空缺、符号、标定与同步未逐列认证。2020 双电机身份不能映射到 2024 RWD。 | 专属 2020 双电机研究及解析器输入；未成为当前基线独立验证集。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-007 DrivAerNet++ Cd 标签**<br>[DrivAerNetPlusPlus_Cd_8k_Updated.csv](../../car-data/drivaernet/DrivAerNetPlusPlus_Cd_8k_Updated.csv) | 已归档 DrivAerNet++ CFD 标签；非风洞实测<br>单位：Cd 无量纲 | 8121 行/8121 唯一 ID；数值有限；SHA 匹配本地来源清单。 | 与面积和参数表不是等长全集；无本地逐几何 CFD 场/收敛日志与独立风洞对应关系。 | 按 ID 做标签分析；不可拿 Cd 单值训练完整压力或速度场。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-008 DrivAerNet++ 迎风面积**<br>[DrivAerNetPlusPlus_CarDesign_Areas.csv](../../car-data/drivaernet/DrivAerNetPlusPlus_CarDesign_Areas.csv) | 已归档几何派生面积<br>单位：m² | 8007 行/8007 唯一 ID；数值有限，SHA 通过；相对 8121 个划分 ID 缺 114 个。 | 跨表覆盖不齐；不能把缺失面积填零或按行号拼接。 | 仅对精确 ID 匹配的案例使用；需核对几何尺度和投影定义。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-009 DrivAerNet 几何参数及系数摘要**<br>[DrivAerNet_ParametricData.csv](../../car-data/drivaernet/DrivAerNet_ParametricData.csv) | 已归档参数化设计表<br>单位：Cd/Cl 无量纲；几何偏移/角度的单位字典本轮未确认 | 4165 行/唯一 ID；数值有限、SHA 通过；划分 ID 缺 3956 个参数行；三 CSV 精确交集仅 4051。 | 列名不等于 SI 定义；不能将偏移量当绝对尺寸，也不能将不同命名体系自动归一为同一个案例。 | 字段研究及经身份/单位核对后的子集分析。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-010 DrivAerNet 本地数据划分**<br>[train_design_ids.txt](../../car-data/drivaernet/train_design_ids.txt)<br>[val_design_ids.txt](../../car-data/drivaernet/val_design_ids.txt) | 归档 train/val/test ID 文件<br>单位：ID 文本，无物理单位 | 5819/1148/1154；各集合无重复，三组两两交集 0；三文件 SHA 通过。 | ID 不重叠只检查泄漏的一部分；近似几何泄漏、标签生成关系未知。此划分不是 DoMINO/DrivAerML 权重的训练履历。 | 本地 DrivAerNet 划分元数据；不能据此声明预训练 DoMINO 留出独立。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-011 Mean Results 三种尾部的平均力**<br>[Force_Mean](../../car-data/Mean%20Results/Force_Mean)<br>[dataset_registry.json](../../tools/cfd/dataset_registry.json) | Varney 等，Loughborough，DOI 10.17028/rd.lboro.12881213.v1；CC-BY-NC-4.0<br>单位：m/s、K、Pa、kg/m³、N、N·m、m²、m；系数 1；源 x 下游 | 3 CSV × 8 行，数值有限；3 SHA 与固定 registry 一致；既有提取器及复合报告 exit 0。按 CSV 的 qA 重算 Cd，最大绝对差 0.00115717。 | CSV A=0.136 与 DAT 0.13560 等发布精度不同；本轮未冻结误差容差，未改用 DAT 数字消除差异。源力矩参考点未认证为项目 CG。 | 25% DrivAer、约 40 m/s、固定地面/零偏航实验参考。与参考数据一致仅指固定来源转录/身份；不等于模型预测一致。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致（同源转录）<br>科学：尚未验证 |
| **DCHK-012 Mean Results 平均压力测点**<br>[Pressure_Mean](../../car-data/Mean%20Results/Pressure_Mean)<br>[EVD-032.md](../../docs/evidence/EVD-032.md) | 同一 Loughborough 数据集，独立压力观测；非完整三角压力面<br>单位：MeanCp、RMSCp 无量纲；tapping 坐标 m | 6 CSV 可解析、数值有限、无 -9999；三车尾部各 62/62/60 测点，总计 184。本轮未重验 24 份压力 DAT 的全部语义。 | 缺面元拓扑、法向和面积；没有认证的 Cp→Pa→整车载荷转换链。 | 同几何离散 Cp 对照；不可积分全车下压力，不可当作原创车壳完整压力场。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-013 Mean Results 二维平均流场**<br>[FlowField_Mean](../../car-data/Mean%20Results/FlowField_Mean)<br>[mean-flow.md](../../tools/cfd/mean-flow.md) | 同一 Loughborough 实测平均流场；CC-BY-NC-4.0<br>单位：坐标 m，u/w/RMS m/s；源 XZ；不是项目 body frame | 24 DAT 共 2,501,625 行；尺寸声明与行数一致；1,012,911 行全字段 -9999（40.4901%），无部分哨兵、NaN/Inf、错列或有效负 RMS。固定 FASTBACK Y=0 提取 exit 0。 | 缺 v 分量与时间序列；哨兵是无效观测，不能转零/任意补洞；105 文件集合重新清点，完整 ZIP 的发布者 MD5 未验。 | 保留掩码的局部二维平均尾流/烟流演示；非瞬态三维 CFD、非全车气动力。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-014 A 包：电驱地图与纵向时序**<br>[A-powertrain](../../tools/simulation_data/results/A-powertrain)<br>`C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat/external-cfd/req033/A-powertrain-final`（外部） | EPA generic IPM 150 kW EDU 图 + assumed 通用车辆；DES-028<br>单位：rad/s、N·m、W、J、m/s、m；DC-link 至道路能量边界 | 完整外部包 27/27 哈希通过；2562 地图点、10818 时序行无非有限数；按 ΔKE 复核最大闭合残差 1.27016e-5 J。 | 无独立参考、SOC/温度与电池化学模型；Git 目录是摘要而非完整包。首个审计公式漏初始 20 kJ，已在补充记录纠正，不能当成数据缺陷。 | 固定质量/RWD/无滑移通用电驱研究；能量算术核对不等于冻结封闭系统 10 s 试验通过。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-015 B 包：假设轮胎力表**<br>[tire-map.csv](../../tools/simulation_data/results/B-tires-ride/data/tire-map.csv)<br>[DES-028.md](../../docs/design/DES-028.md) | 原创解析式；无厂家轮胎辨识<br>单位：Fz/Fx/Fy N；Mz N·m；滑移率 1；侧偏/外倾 rad | 1848 点数值有限；hypot(Fx,Fy)/(mu0*(Fz/4000)^(-0.1)*Fz) 最大 0.999926934，未超声明容量。所属 B 包 32/32 哈希通过。 | 只有指定 Fz、滑移率/侧偏扫描；外倾=0，无胎温、胎压、磨耗、真实试验散点。 | 物理一致性通过仅指已声明组合力容量约束；可作假设模型软件回归，不能作实测标定/独立验证。 | 格式通过<br>物理一致性通过<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-016 B 包：七自由度姿态/悬架时序**<br>[data](../../tools/simulation_data/results/B-tires-ride/data)<br>[DES-028.md](../../docs/design/DES-028.md) | 对称通用平台的小角度静平衡增量模型<br>单位：m、rad、m/s、rad/s、N、J；车体 X前/Y左/Z上 | 14424 行有限且每条时间递增；最小轮载 3421.495 N；最大行程 0.016655 m、roll 0.023944 rad、pitch 0.009111 rad；阻尼累计耗散非负；能量残差 1.84171e-5 J。 | 缺真实硬点、非线性减振器和闭环轮胎/平面耦合；增量能量不等于全车能量。 | 物理一致性通过仅指正轮载、行程≤0.12 m、角度≤0.15 rad 和非负耗散；研究小扰动姿态。 | 格式通过<br>物理一致性通过<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-017 C 包：原创钝体 CFD/六分量表**<br>[C-aerodynamics](../../tools/simulation_data/results/C-aerodynamics)<br>`C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat/external-cfd/req033/C-aerodynamics-final`（外部） | OpenFOAM 1912 simpleFoam kOmegaSST，原创无轮矩形钝体<br>单位：N、N·m、Pa、m/s；系数 1；力矩关于 CG=(0,0,0.55 m) | 完整包 728/728 哈希通过；历史 16 工况+2 网格层记录可读；末两级最大归一化差 7.07454%，冻结要求≤2%。本轮未重跑 CFD。 | 网格检查失败；固定迭代预算不代表稳态收敛；缺同身份标准基准/独立参考。 | 网格与收敛问题研究；不准作已验证 AeroMap，不删除非零六分量以适配消费端。 | 格式通过<br>物理一致性未通过<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-018 DoMINO 权重及 DrivAerML run_1 输入**<br>`/nfs/indigit-cat-leiwu/bootstrap-20261029/manifest.json`（外部） | NVIDIA DoMINO 权重 rev 35b1bf1edafdaa2600d16182825890cd51c07427；DrivAerML rev 5d448b209bf654503c64ce7261c34fa125f46392<br>单位：权重无单一物理单位；参考面积 m²、系数 1；几何尺度/场单位按冻结案例配置 | 读取既有 21/21 文件镜像元数据核对回执，总 925963731 B；3 CSV registry 记录为 true。当前未重新散列全部远程文件。 | 镜像散列一致不等于发布者独立认证；精确权重的实际训练成员未知；体场权重虽已取得，尚无体场推理验收。 | 已知参考案例的模型接入实验；不能证明对原创车壳泛化。 | 格式尚未验证<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-019 DoMINO run_1 表面预测结果**<br>`/data/indigit-cat-leiwu/scratch/domino-run1-cu129-20261029/preliminary-comparison.json`（外部） | 预训练 DoMINO 表面推理；比较对象是 DrivAerML CFD 标签<br>单位：u=38.889 m/s；rho=1 kg/m³；A=2.223 m²；Fx N；Cd 1 | 既有回执：753234 面元、finite=true；Fx=515.801036 N，Cd=0.306845099，标签=0.3035117，偏差=+1.098277%。本轮仅读取回执。 | 训练成员未确认；法向/剪切积分与力符号尚待独立复核；没有事前冻结的同身份模型误差判据。 | 单例推理连通性及误差诊断；不能将 1.10% 外推为模型精度，也不套用整车≤5% 门槛。 | 格式尚未验证<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-020 DoMINO run_4 候选验证输入**<br>`/data/indigit-cat-leiwu/evidence/domino-run4-20261029/stage.json`（外部） | 固定 DrivAerML run_4 下载作业；尚无推理输出<br>单位：STL 几何单位须绑定案例；目前为不完整字节流 | stage=FAILED；curl(28)，595 s 后仅收到 57403549/142424711 B；没有 preliminary-comparison.json。 | 下载超时；不能拿 .part 充当完整几何；此权重对 run_4 的训练成员关系仍未确认。 | 下载失败排查；不可输入推理/训练或计入有效验证样本。 | 格式阻塞<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-021 EPA L15B7 燃油地图原件**<br>[README.md](../../tools/powertrain_rolling/README.md)<br>[POWERTRAIN-ROLLING-001.md](../../docs/evidence/POWERTRAIN-ROLLING-001.md) | EPA 2016 Honda L15B7 Tier 2；历史来源证据存在<br>单位：原图 g/s→kg/s ×0.001；角速度 rad/s、转矩 N·m | 当前 checkout 的文档约定 source/map.zip 不存在；本轮没有复验地图与 XLSX 转录。 | 其他工作树可能有历史产物，不能据此把当前缺失改为通过；该引擎不是 BMW 基线。 | 使用已有方法文档规划恢复；当前只读报告保留缺失。 | 格式阻塞<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-022 Chrono 示例轮胎/车辆文件**<br>[chrono](../../car-data/chrono) | Project Chrono 样例；来源角色是示例而非目标轮胎实测<br>单位：JSONC / TIR 单位定义待逐字段映射；不能只凭扩展名认为 SI | 9 文件（7 JSON、2 TIR）均登记当前 SHA；本轮未调用 Chrono 注释模式解析器或复验轮胎语义。 | JSON 含注释，不可用标准 JSON 失败判为损坏；实测轮胎身份、温压/载荷域与参数估计过程缺证。 | 接口和方程结构参考，完成专属验证前不替换实测轮胎。 | 格式尚未验证<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-023 TORCS / VDrift 游戏参数样例**<br>[torcs](../../car-data/torcs)<br>[vdrift](../../car-data/vdrift) | 归档 TORCS XML 与 VDrift .car/Pacejka 说明；历史许可见 car-data/README<br>单位：混合参数格式；单位/坐标逐字段映射未执行 | TORCS 5、VDrift 6 文件已登记散列；未执行游戏或仿真语义校验。 | 游戏调校值无目标车辆标定履历，不等于 measured。 | 参数组织、交互/方法参考；不得用于真实精度声明。 | 格式尚未验证<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-024 Open-Meteo 气象样例**<br>[open-meteo-beijing.json](../../car-data/weather/open-meteo-beijing.json) | 2026-10-09～15 已归档 API 样例；不是当前天气<br>单位：wind km/h、降水 mm、湿度 %；温度/风向单位标签出现编码乱码 | JSON 可解析；6 列均 168 项、无 null；原始温度单位解码为 U+63B3+C，风向为 U+63B3，非正确度符号。 | 源文本单位编码损坏，尚未修复；即使时间戳相近，也不是风洞来流测量。 | 旧场景展示参考；在权威单位定义核对前不得自动进入 SI 环境边界。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-025 SRTM 高程瓦片**<br>[N39E116.hgt.gz](../../car-data/terrain/N39E116.hgt.gz) | 归档 SRTM 派生北京瓦片；来源说明见 car-data/README<br>单位：int16 大端；高程 m，空值 -32768；地理经纬度不是局部 m | gzip 可完整解压；25934402 B=3601×3601×2；空值计数 0。 | 垂直基准、地理投影、坡度/路面细节与测量精度未复验。 | 粗粒度地形参考；不作悬架路谱或实时轮胎接触实测。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-026 OpenStreetMap 道路样例**<br>[beijing-sample.osm](../../car-data/maps/beijing-sample.osm) | OSM 归档 bbox；ODbL/署名参见 car-data/README<br>单位：经纬度 degree；道路属性混合文本，局部 SI 尚未转换 | XML 可解析；2948 node、464 way、107 relation。 | 未查悬空引用、路网连通性、车道尺度及坐标投影。 | 场景路网原料；不可当作已验证的道路几何/车辆接触面。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-027 NHTSA vPIC 样例与字段字典**<br>[nhtsa](../../car-data/nhtsa) | NHTSA 官方 API 归档<br>单位：字段字典/字符串；数值字段各自单位待选择 | 2 JSON 可解析，含 Count/Message/SearchCriteria/Results。 | 样例 VIN 身份不是完整基线参数；未对全部 Results 建单位/缺失模型。 | VIN/字段检索接口参考；不可据此填入质量、质心等缺项。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-028 ToyCar glTF 渲染资产**<br>[ToyCar.glb](../../car-data/models/ToyCar.glb) | Khronos glTF sample，项目登记 CC0<br>单位：模型尺度、坐标变换与三角质量本轮未验 | GLB magic=glTF、version=2，header length=实际 5422412 B。仅文件头检查。 | 渲染资产缺仿真几何认证；未验证网格闭合、法向、真实尺寸、惯量或 CFD 适用性。 | 渲染链路样例；不得直接成为原型车体 CFD 几何或质量分布。 | 格式通过<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-029 缺口：目标轮胎的独立试验数据**<br>[DATA-REQUEST-001.md](../../docs/evidence/status-change-drafts/DATA-REQUEST-001.md) | 缺失；现有 B/Chrono/游戏样例不能代替<br>单位：需要 N、N·m、rad、滑移率、Pa、K 和试验时间/载荷记录 | 本次覆盖范围没有可核准为目标轮胎 measured 且独立留出的完整力/力矩曲线。 | 胎压/胎温/载荷/速度/外倾域、设备标定与试验不确定度缺失。 | 保留缺口；不能用多模型意见一致关闭。 | 格式阻塞<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-030 缺口：原创车体的独立气动对应证据**<br>[EVD-032.md](../../docs/evidence/EVD-032.md)<br>[DES-028.md](../../docs/design/DES-028.md) | 缺失；Loughborough/DrivAerML 与原创钝体身份和边界不同<br>单位：几何 m、压力 Pa、速度 m/s、六分量 N/N·m | 未找到已冻结的原创几何→网格→边界条件→六分量载荷→独立参照对应链。 | 缩比/地面/车轮/冷却/雷诺数不同；部分数据有力但无完整压力面。 | 保留缺口；不能把不同车体/工况数据拼为同一验证样本。 | 格式阻塞<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-031 缺口：动力系统状态域与传动损失**<br>[BASELINE_PARAMETERS.md](../../docs/BASELINE_PARAMETERS.md)<br>[sources.json](../../tools/simulation_data/results/A-powertrain/sources.json) | 目标平台电池 SOC/温度/电压域、电机扭矩-效率、传动损失独立标定缺失<br>单位：V、A、W、J、N·m、rad/s、K、SOC 1 | A 包明确 battery SOC/temperature 与 independent measurements 缺失；基线大量 missing 保持可见。 | 通用 EDU 或单个最大功率标签不足以建立目标动力链全域响应。 | 假设平台灵敏度分析；非目标车型全域动力预测。 | 格式阻塞<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |
| **DCHK-032 缺口：原型悬架/质量分布及动态参考**<br>[DES-028.md](../../docs/design/DES-028.md)<br>[sources.json](../../tools/simulation_data/results/B-tires-ride/sources.json) | 同一原型车硬点、惯量张量、减振器曲线与测量时序未取得<br>单位：m、kg、kg·m²、N、m/s、rad | 现有 B 为对称 assumed 平台，sources.independent_holdout=null。 | 不能由外壳扫描直接推出簧下质量、惯量张量、悬架运动学和阻尼滞回。 | 教学/小扰动组件趋势；不宣称原型车姿态定量精度。 | 格式阻塞<br>物理一致性尚未验证<br>与参考数据一致尚未验证<br>科学：尚未验证 |

## 优先排查顺序

1. **数据完整性与身份（DCHK-001、007～010）**：EPA 工作区换行与冻结原件不一致；DrivAerNet 只能按精确 ID 连接，面积缺 114、参数缺 3,956，三表交集 4,051。先保留缺项表，再决定可用训练子集。
2. **气动收敛与留出独立性（017～020、030）**：C 包历史网格差 7.07454% 高于冻结 2%，不能准入；run_4 下载失败；run_1 的 1.098277% 只是单例 CFD 标签差异，尚无模型留出独立性和载荷积分独立复核。
3. **格式到物理量的边界（011～013、024）**：保留流场 -9999 掩码；不把 Cp 测点积分为完整载荷；不混用 CSV/DAT 参考精度；气象单位编码问题须在 SI 适配前处理。
4. **真正缺失的模型证据（029～032）**：同轮胎试验、原创车体气动对应链、动力系统状态域及损失、悬架硬点/惯量/阻尼与独立动态记录。模型生成样本可供软件测试，不能自动填补这些实测缺口。

## 本轮执行、失败与纠正

| 检查 | 实际结果 | 解释 |
|---|---|---|
| `tools/verify-baseline-epa.py` | exit **1** | 当前原件 SHA 为 `b1ff0e3071c46cdc1c99e0015878b98a01851462d7e447237ce2fc1294ccf303`；冻结/HEAD SHA 为 `33e3caeb63f7161b4d46036b6d3cb48f50d4497e23cdb3d0b2f7ec15b7ac770a`。内存 CRLF→LF 等于后者；未改输入/期望值。 |
| `tools.cfd.mean_flow` 固定 FASTBACK Y=0 | exit **0** | 真正解析当前原件并生成新目录；`scientificState=unvalidated`、`map_eligible=false`。 |
| `tools.cfd.drivaer_review` | 最终 exit **0** | 首次脚本路径调用缺包路径；改模块调用后输入目录布局不符。最终把 3 Force CSV + 1 固定流场 DAT 等字节复制到独占扁平暂存目录，再按既有工具契约执行；3 次退出码均保留，不把调用错误归因于数据损坏。 |
| A/B/C `verify_package` | **27 / 32 / 728** 文件通过 | 实际完整包检查；A/C 使用现存外部工作树完整包，Git 摘要不是完整包。未重算旧仿真。 |
| Python 定向测试 | 51 通过；12 通过；27 个中 **26 通过、1 跳过** | 共 90 个发现、89 执行通过；跳过原因见原日志。只证明这些工具测试，不能推出本报告各项科学有效。 |
| A 能量诊断 | 初式错误已纠正 | 初式使用总 KE，遗漏起速 5 m/s 的初始 20,000 J；正确 `E_DC − E_loss − E_road − ½m(v²−v0²)` 残差最大 `1.270161e−5 J`。旧观察在 local-checks 中保留，由 supplement 明确取代；不把审计脚本错误记成数据异常。 |
| 远程环境和预测 | 读取已有回执 | 新 cu129 环境既有 pip-check 无冲突、run_1 已执行；本次不重新运行依赖检查/推理/完整远程散列。只读 SSH MCP 拒绝 Python 执行，sha256sum 也被分类器拒绝；改为允许的文件读取，无替代执行或绕过。 |

本报告未新增或放宽数值容差。B 的容量/域约束来自 [DES-028](../design/DES-028.md)。能量残差仅作为诊断数字，不套用“封闭系统 10 s 漂移≤0.1%”；run_1 也不套用“整车≤5%”。冻结规则仍见 [ACCEPTANCE_CONDITIONS](../ACCEPTANCE_CONDITIONS.md)。

## 复查入口与 AI 使用规则

以下从仓库根目录运行，使用本机已核实 `C:/Python312/python.exe` 3.12.6；新机器遵循 [ENVIRONMENT](../ENVIRONMENT.md)，不要把当前缺失的 `tools/.venv` 当已安装。输出目录须全新，防止覆盖旧证据。

```powershell
C:/Python312/python.exe -B tools/verify-baseline-epa.py
C:/Python312/python.exe -B -m tools.simulation_data verify tools/simulation_data/results/B-tires-ride
C:/Python312/python.exe -B tools/cfd/mean_flow.py --input 'car-data/Mean Results/FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat' --output-dir 'build/data-recheck-NEW/flow'
C:/Python312/python.exe -B -m unittest discover -s tools/cfd/tests -p test_dataset_extract.py -q
C:/Python312/python.exe -B -m unittest discover -s tools/cfd/tests -p test_mean_flow.py -q
C:/Python312/python.exe -B -m unittest discover -s tools/simulation_data/tests -p 'test_*.py' -q
```

完整采集命令与一次性脚本原文位于三个本地证据 JSON 的 `collector_source`；它们是本次观察回执，复跑应改用新输出目录并记录实际 HEAD、环境、数据位置和时间，不能照抄旧源码基线。远程证据保存的是既有回执摘录，`observed_at` 是读取时间，不是重新推理时间。镜像清单中的最初 `inference_run=false` 属于下载阶段，不能覆盖后来 run_1 的执行回执。

AI 应先按 DCHK ID 找证据，再按单位/坐标/来源/哈希/工况判断是否适用；新数据或代码改变后旧检查只作历史记录。不要以 hash 相等推断物理正确，不把未执行写成失败/通过，不用同源格式转换或预训练见过的案例充当独立验证，不为让报告变绿修改原件或验收阈值。建议每次新检查追加新日期快照并链接；本次未安装任何定时任务。

## 范围外与交付边界

未对所有 `.params` 语义、Chrono/TORCS/VDrift 参数、每个 D3 通道、压力/力 DAT、全部 CFD 体场和历史工作树做全量物理认证；这些缺口在对应行和 JSON 中明确保留。外部来源归档的许可/身份说明沿用 [car-data/README](../../car-data/README.md)、[EVD-032](EVD-032.md)、[POWERTRAIN-ROLLING-001](POWERTRAIN-ROLLING-001.md)，本报告不授予新许可或把历史记录改成新科学验收。

本次文件由同一生产会话汇编，正式跨家族把关及对外精度声明仍未完成。报告用于缩短排查路径，并保留尚缺证据的数据；正式状态更新仍须遵循 AGENTS 的 EVD/独立复核流程。

????????????? `twin-validation-pm` / `deepseek/deepseek-v4-flash` / high????????????? Codex ChatGPT ????????????????????????????????? `report.json.independent_review_attempt`??????????????????????????
