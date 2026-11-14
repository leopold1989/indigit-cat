# DES-036 附录：DrivAer 来源、权属与本机可用性

2026-11-14，issue #28。只记录元数据、核验摘要与哈希；科学验收 `EXCLUDED`。访问时刻、原 URL、最终 URL、HTTP、curl 退出码、响应字节数和 SHA-256 见本次本地证据 `.omo/evidence/remaining-prototype-tasks-20261111/issue28-drivaer-plan/source-access.tsv`。网页和 API 哈希只标识本次响应；没有原件就不填原件 SHA-256。发布者 MD5、历史实测 SHA-256、本次重算及网页响应分开记账。

## 1. 来源和适用范围

| 机构、来源 / 版本 | 类型、几何与条件 | 单位、坐标及参考点 | 权属与本任务决定 |
|---|---|---|---|
| TUM 空气动力学与流体力学教席 [项目](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/)、[Geometry](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/geometry/)、[Download](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/download/)；未公布资产版本 | TUM 通用模块化研究几何；F/N/E 尾型、D/S/EB 底部、镜/轮有无、换热器泄漏选项须逐件对应；几何本身无载荷观测。TUM 的 [40% 缩比实验](https://portal.fis.tum.de/en/publications/the-interior-design-of-a-40-scaled-drivaer-body-and-first-experim/) 为另一版本和设施，未选择为本任务数据源 | CAD 原件单位、轴、原点、物理尺寸测量及各配置绝对参照均未核；力和矩参考点不适用。未取得几何/实验原件，原件 SHA-256 缺失 | 下载页需注册；[实际注册条款](https://collab.dvb.bayern/spaces/TUMaerforms/pages/57507729/DrivAer+Form) 要求仅为声明用途使用、不得交第三方、须署名 TUM 教席。本项目未注册/取得该资产使用许可，**不可用作本轮网格输入，不可再分发**；仅采用分类元数据。无厂家 CAD 下载 |
| Loughborough University，Varney / Passmore / Wittmeier / Kuthada；[DOI v1](https://doi.org/10.17028/rd.lboro.12881213.v1)（2020-09-10），[机构发布 API v1](https://api.figshare.com/v2/articles/12881213/versions/1)、[实验论文](https://www.mdpi.com/2311-5521/5/4/236)、[NWTF 实验元数据](https://www.nwtf.ac.uk/dataset/drivaer-experimental-aerodynamic-dataset/) | `measured`：25% 缩比 F/N/E 三套；详细底部、5 辐轮、镜、开放格栅/发动机舱、等效多孔散热器、静止地板与固定车轮、名义来流 40 m/s / 零偏航附近 / Re_L 2.94e6；无堵塞修正。力天平、测点压力与 PIV 独立读出、不同步。与 40% 模型、移动地面、全尺寸道路及原创方盒均不同 | 源右手 X 下游/Z 上，地板上轮距/轴距中点为几何原点。载荷 N/N·m，系数无量纲，速度 m/s、坐标 m、源偏航 deg、表内密度 kg/m³；Aref/矩参考轴距 m²/m：CSV 0.136/0.697、DAT 0.13560/0.69675，保留各自精度。**天平力方向、实际矩归约点与源原点的关系仍需作者/仪器定义核实**；几何原点不能直接当 Q 或 CG。Cp 测点无量纲，PIV 只有所在面实测的速度分量和统计量，不凭坐标列补第三分量 | Figshare `license.value=10`、`CC BY-NC 4.0`；允许按条款作内部非商业参照。本项目仅引用和只读核验，交付不含原件；数值比较须先证明同几何/边界/参考点和独立性。原件身份见 §3 |
| MIT DeCoDE Lab，Elrefaie / Morar / Dai / Ahmed；[NeurIPS 2024 论文](https://proceedings.neurips.cc/paper_files/paper/2024/file/013cf29a9e68e4411d0593040a8a1eb3-Paper-Datasets_and_Benchmarks_Track.pdf)、[作者数据卡](https://huggingface.co/datasets/MoElrefaie/DrivAerNet)、[API 元数据](https://huggingface.co/api/datasets/MoElrefaie/DrivAerNet) 的 card revision `c7e9cb7e8fa30da1a2f45b59a75293eb5a7a1360`、[Harvard Dataverse](https://dataverse.harvard.edu/dataverse/DrivAerNet) | DrivAerNet++ `estimated`；论文约 8,000 个不同参数化 F/N/E 设计，含不同底部/轮设计，CFD 移动地面、旋转壁面模拟车轮；每 design ID 是几何身份，不能取不同 ID 当同车三网格或用旧版 DrivAerNet 代替 | 表 6：U=30 m/s、rho=1.184 kg/m³、nu=1.56e-5 m²/s、q=532.8 Pa；Aref 按设计变化，面积表 m²，Cd/Cl/Cl_f/Cl_r 无量纲。现有几张表不足以确定逐例三轴力、矩、矩参考点/长度、完整源帧、场量维度与归一化，也无同几何三级和完整时间历史。轴向升力不能充三个力矩。完整包 SHA-256 缺失；本机六份小表见 §3 | 作者数据卡/元数据为 CC BY-NC 4.0；代码 MIT 许可不是数据许可。仅作 CFD 元数据和小表工程参照，不作实测、项目分发或正式地图准入。Dataverse 落点未提供可读文件清单，本轮未核各子包 |
| Ashton 等，[DrivAerML 作者仓](https://huggingface.co/datasets/neashton/drivaerml)、[固定 LICENSE](https://huggingface.co/datasets/neashton/drivaerml/raw/5d448b209bf654503c64ce7261c34fa125f46392/LICENSE.txt)，DES-026 已登记 revision `5d448b209bf654503c64ce7261c34fa125f46392` | `estimated` CFD；参数化 Notchback 变体，零来流角、静止车轮等均依具体 run 核对；与 MIT ++ 或风洞不同 | Cd/Cl/Clf/Clr/Cs 无量纲，`geo_ref_1.csv` 区分长度 m、参考面积 m²、源 forcesCoR 坐标 m；源 CoR 不是车辆 CG，完整源帧和三个力矩未在所列系数表闭合。本机未定位 run_1 原件；历史成员 SHA-256 见 [DES-026 §5](DES-026-sources.md) | 数据 CC BY-SA 4.0，按 [法律正文](https://creativecommons.org/licenses/by-sa/4.0/legalcode.en) 使用；本任务工程对照、只记录元数据 |
| Ashton 等，[AhmedML 固定 LICENSE](https://huggingface.co/datasets/neashton/ahmedml/raw/02688c727cdb8dc8678e28abc6bbbb7e93c5fa15/LICENSE.txt)，revision `02688c727cdb8dc8678e28abc6bbbb7e93c5fa15`；[DES-026 来源记录](DES-026-sources.md) | `estimated` CFD，简化 Ahmed body，对照提取格式；非任何 DrivAer 形态 | run_1 的 Cd/Cl 无量纲，两套面积口径；几何参数 CSV 无单位列，源三轴/矩参考点未核、三个力矩缺失。本机未定位系数小表；历史成员 SHA-256 见 [DES-026 §5](DES-026-sources.md) | CC BY-SA 4.0；不入本轮 DrivAer 对照 |

论文/作者页叙述与资产条款分开：NWTF 的 CC BY-NC 声明覆盖其元数据，Loughborough 实验 v1 以 Figshare 的资产元数据为准，TUM 几何仍按 TUM 自己的条款。对 CC BY-NC 4.0，按[官方摘要](https://creativecommons.org/licenses/by-nc/4.0/)和[法律正文 §2(a)(1)、§3(a)](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en)，许可范围内允许符合条件的非商业分享和改编；分享须按要求署名、保留许可/相关声明、注明修改等。项目未获商业授权；用户/仓库政策限制本补丁与项目分发只交元数据、哈希和诊断摘要，无第三方原始字节或数据衍生件。该决定不把 CC 条款解释为全面禁止再分发，也不为已经跟踪的历史资产补发授权。未核许可的具体资产一律不可用于运行或分发，待取得书面/资产级来源。此处为来源登记与项目决定，不是法律结论。

## 2. 转录与证据适用性

- 风洞零偏航且车头确实朝上游时，源→B 的候选正规旋转为 `diag(-1,-1,1)`；名义偏航与安装误差须按试验定义核对（EVD-032 保留 README 与论文的差异）。还需确认每个命名载荷列的力方向、源矩点和向量分量映射。缺证标 `MissingWrenchMetadata`，不能把“Drag 为正”直接当 B 系 Cx 为正。
- 三个尾型是三种几何。每型八行载荷是同类名义工况下与不同 PIV 截面关联的平均记录，不能组成速度、偏航或离地高 cell。压力为离散 Cp，不可当整车可积分压力面；二维 PIV 的无效哨兵先掩码，平均面不恢复瞬态、体流或六分量。CSV/DAT 同源；本机两份相同派生 flow.json 也不是第二份测量。
- 一条有效对照须冻结部件、尺寸/缩比、支撑/地板/轮胎/冷却、来流/偏航、Aref/Lref、源轴与矩点、平均口径、测量或模型不确定度和身份。未证实兼容时只能说明格式或范围，不计算所谓基准精度；同一数据不得既用于校准又用于验证。

## 3. 本机字节身份（2026-11-14，只读）

复查 #31 记录指向的 Mac 路径和本任务 checkout。Loughborough 在本机共享资料目录 `external-cfd/drivaer/raw/` **部分可用**：重算三份力表和一份 Fastback 中心面 DAT，均匹配 [DES-026](DES-026-sources.md) / [本地接入记录](../../tools/cfd/drive-integration.md)。复算摘要和字节数：

| 文件 | bytes | 本次 SHA-256 |
|---|---:|---|
| ESTATEBACK_Force.csv | 1423 | `1b0fa036f1eaaa242873fbc68ae907654a99c82e0286017999f99da4cfbad8ec` |
| FASTBACK_Force.csv | 1417 | `0829a906e1dc3efe5b7b1b806f16d226113e17829954af90c6cc13167a4de87a` |
| NOTCHBACK_Force.csv | 1417 | `d01becd6ea95e52ff4195358384221e11846ddfcad206cd3d8628fdcee645ff1` |
| FASTBACK_Y=0_FlowField_Mean.dat | 8605768 | `25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc` |

本轮限定目录未定位完整 `Mean Results` 和 ZIP，完整压力/流场/载荷时间序列不可用。历史 Windows 查验是 105 文件、306,013,281 B、排序集合 SHA-256 `b9996663e0f28f2c6683c08d8e90948e7542bb4338aa13e86f0b7508e2109461`，不能算本机复核。Figshare v1 `24605960` 声明 ZIP 53,280,829 B、MD5 `9b8d0f866bc2baf7de2516aae35dca66`，未获取或验证 ZIP。两个 `flow.json` 检查为同 SHA-256，只属派生显示。AhmedML/DrivAerML run_1、REQ-033 A/C 原始案例及已封存标记在本轮限定目录未定位；不能由此推出全盘或远端不存在。C 入库摘要与可达原始 CFD 网格/场/日志分开。

DrivAerNet++ 六份小表在本任务的基线 checkout 已跟踪；本轮只读检验 [现有 SHA-256 清单](../../car-data/drivaernet/SHA256SUMS.txt)，6/6 匹配。来源/字节和版本差异见 [O-011 记录](../DATA_DOWNLOADS.md)；这些是归档的 Dropbox/GitHub 成员身份，不把当前 Hugging Face 数据卡 revision 当作它们的下载 revision。本文不改动、不重新分发这些既有文件；其发布适用性仍是历史记录的开放项。完整 CFD 场、原网格、几何许可链以及可直接用于 DES-036 的六分量均未闭合。

综合决定：与 [EVD-032](../evidence/EVD-032.md) 一致，仅同 Loughborough DrivAer 配置可作为风洞参照候选；保留未验证、未经独立复核及 `map_eligible=false`。本次没有资格变更、标定或独立测量验证。
