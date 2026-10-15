# DOWNLOAD-MANIFEST-001：原创车体、风洞与坡道资源交接

- 核验日期：2026-10-15；角色：twin-validation-pm 的资料整理职责（GPT 家族）。
- **仅来源与下载元数据核验；未经独立复核，科学状态为未验证。** 本文件不是 EVD 验收卡，不变更门槛或状态列。
- 本轮只读取网页、目录与元数据 API，未下载数据载荷、软件或 CAD，未运行 CFD。另一台主机按需选择获取，本清单不触发自动下载。
- 配套 [CSV](DOWNLOAD-MANIFEST-001.csv) 每个实际候选文件一行，共 16 行。当前不提供未经本地计算的 SHA256。
- 文档链接相对于本文件；建议落盘路径相对于项目根目录，不表示目录已存在或程序已支持这些格式。

## 选择顺序与任务对应

| 目标 | 所需资源 | 建议 |
|---|---|---|
| Qt 中更精细的原创车体 | 原创程序化几何与现有 Qt/OpenGL | **无需外部车体下载**；遵守 [外观约束](../EXTERIOR_DESIGN_IP.md)，不下载厂家 CAD 或受限第三方车模 |
| 风洞场景与气流示意 | 原创场景、显式 assumed 流场 | **无需下载**；示意粒子、流线动画不能标成 CFD |
| 真实计算结果回放候选 | AhmedML 表面、力系数与 ParaView | P0，先小表面与 CSV；这些是计算数据，不是实测，也不是原创车体的 CFD |
| 三维平均场 | AhmedML 体场 | P1 按需，约 5.62 GB；先评估存储和解析内存 |
| 风洞实测研究 | NWTF 的压力、力与平面 PIV | P2-NC，限制用途，不默认打包 VC 展示或商业产品 |
| 原创车体离线 CFD | 外部 OpenFOAM、另行批准的网格和数值设计 | P1，下载软件不等于已有车辆求解与验证能力 |
| 恒坡道路 | 自行生成几何与 assumed 坡度参数 | **无需外部道路下载**，不冒充实测道路 |

P0 为首批人工选择，P1 为按需，P2 为后续替代，P2-NC 为受非商业许可限制的研究候选。即使 P0 也不要求当前主机下载。

## AhmedML：首选小规模场回放候选

来源：[官方说明](https://caemldatasets.org/ahmedml/)、[run_1 目录](https://huggingface.co/datasets/neashton/ahmedml/tree/main/run_1)、
[目录元数据 API](https://huggingface.co/api/datasets/neashton/ahmedml/tree/main/run_1)。
本次修订为 02688c727cdb8dc8678e28abc6bbbb7e93c5fa15，CSV 的精确 resolve URL 已固定该修订。
许可 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)，保留署名、修改说明及适用的相同方式共享义务；不授予厂家外观权利。
源类型为**计算数据**，参数 provenance 无法准确映射五类时记“待核实”，禁止直接写 measured。
原求解环境为 **OpenCFD OpenFOAM v2212**，不能与下列 Foundation 14 混为同一版本。

| ID | 文件 / 用途 | 大小 bytes / 格式 | 优先级 | 获取后专项核验 |
|---|---|---:|---|---|
| A01 | boundary_1.vtp；平均表面量展示 | 82725933 / VTP | P0 | PointData/CellData、压力定义、法向 |
| A02 | force_mom_1.csv；积分系数对照 | 43 / CSV | P0 | 列名、归一化和力矩参考点，不能默认当 N/N·m |
| A03 | geo_parameters_1.csv；案例身份核对 | 283 / CSV | P0 | 几何参数及单位，不用作厂家参数 |
| A04 | volume_1.vtu；三维平均场 | 5621037590 / VTU | P1 | 峰值内存、有效域、速度和压力单位 |
| A05 | boundary_cell_area_1.npy；面积加权 | 4406424 / NPY | P1 | 同修订原始 VTP polygon/CellData 顺序；面积 m² |

上述文件均仅核验目录/API 发布信息，未请求下载载荷；替代方案是使用原创 assumed 示意场并明确标签，或仅回放表面。
全库约 3.1 TB，无需整库镜像。平均场上的粒子运动只是平均速度场积分，没有时间序列不能宣称瞬态涡演化。
VTP 自带基准网格仅供独立案例查看，不复制为原创车体资产。

## NWTF/Loughborough：受限用途实测候选

来源：[试验说明](https://www.nwtf.ac.uk/dataset/drivaer-experimental-aerodynamic-dataset/)、
[落地页](https://repository.lboro.ac.uk/articles/dataset/DrivAer_model/26096761)、
[Figshare 元数据 API](https://api.figshare.com/v2/articles/26096761)。
已核实 v5，2026-06-24 发布。source_type=实验测量，provenance=measured 仅描述来源，不表示本项目通过验证。
许可 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)，署名与非商业限制必须保留。
个人非商业研究范围不能自动扩展成 VC 素材包、商业研发或对外交付，改用途须另核授权。

| ID | 文件 / 用途 | 精确下载 URL | 大小 bytes / 格式 | 优先级 |
|---|---|---|---:|---|
| N01 | FASTBACK_Pressures_Averages.csv；平均压力 | https://ndownloader.figshare.com/files/47229505 | 8814 / CSV | P2-NC |
| N02 | FASTBACK_Pressure_Tapping_Map.csv；测压孔坐标 | https://ndownloader.figshare.com/files/47229511 | 1736 / CSV | P2-NC |
| N03 | FASTBACK_Force.csv；天平结果 | https://ndownloader.figshare.com/files/47229607 | 1417 / CSV | P2-NC |
| N04 | FASTBACK_Y=0FRONTEND_FlowField_Mean.dat；前部中面平均 PIV | https://ndownloader.figshare.com/files/47229694 | 2820384 / DAT | P2-NC |

四项均只验证 API 发布了 URL、字节和 MD5，未请求载荷；获取主机应核对 MD5 并另算 SHA256。
分别核对压力是 Cp/Pa/其他定义、孔坐标与尺度、力是否归一化、PIV 列头和无效点掩码。
试验为 25% 模型、静地固定轮，流速 40 m/s，阻力参考迎风面积 0.136 m²；源 x 沿流向、z 向上，原点为地面轴距/轮距中点。
不能换成全尺寸、移动地面或旋转轮仍声称同一对照；平面 PIV 不能声称完整三维实测体场。
替代为许可满足用途的 CFD 工程基准；原创车体精度仍需身份与工况一致的实测对照。

## DrivAerML：后续大型计算场替代

来源：[官方说明](https://caemldatasets.org/drivaerml/)、[run_1 目录](https://huggingface.co/datasets/neashton/drivaerml/tree/main/run_1)、
[元数据 API](https://huggingface.co/api/datasets/neashton/drivaerml/tree/main/run_1)。
修订 5d448b209bf654503c64ce7261c34fa125f46392 已固定到 CSV URL。
许可 CC BY-SA 4.0；计算数据，provenance 待核实。500 设计空间中公开 484 案例，总量约 31 TB。
这里只推荐场结果，不据源目录中的 STEP/STL 下载外部车模。

| ID | 文件 / 用途 | 大小 bytes / 格式 | 优先级 | 获取后专项核验 |
|---|---|---:|---|---|
| D01 | boundary_1.vtp；复杂基准表面量 | 659606189 / VTP | P2 | 坐标、压力、数组关联 |
| D02 | force_mom_1.csv；积分系数 | 83 / CSV | P2 | 固定/变化参考面积、长度、力矩参考点 |
| D03 | volume_1.vtu.00.part；体场第 0 部分 | 26843545600 / VTU 分片 | P2 | 与 D04 同修订，先核作者重组规则 |
| D04 | volume_1.vtu.01.part；体场第 1 部分 | 22208751243 / VTU 分片 | P2 | 顺序与重组后完整性 |

访问状态均为目录/API 元数据核验，未请求载荷；重组方法本轮未核实，不能凭后缀直接假设拼接。资源不足优先改用 AhmedML。

## 软件依赖：与数据分开

| ID | 软件 / 用途 | 版本 / 大小 / 格式 | 精确发布 URL | 许可和获取后核验 |
|---|---|---|---|---|
| S01 | ParaView，外部检视场文件 | 6.1.1 Windows x64 非 MPI / 540266496 bytes / MSI | https://www.paraview.org/files/v6.1/ParaView-6.1.1-Windows-Python3.12-msvc2017-AMD64.msi | BSD 3-Clause；通知与第三方许可、签名、SHA256 |
| S02 | OpenFOAM Foundation 源码，离线求解候选 | 14 / 大小缺失 / tar.gz | http://dl.openfoam.org/source/14 | GPLv3；记录最终 URL、版本、字节、SHA256 |
| S03 | Foundation 配套 ThirdParty | 14 / 大小缺失 / tar.gz | http://dl.openfoam.org/third-party/14 | 各第三方许可另核；记录最终 URL、字节、SHA256 |

S01 文件名和字节由 [官方 listing](https://www.paraview.org/files/listing.txt) 核实，安装包未请求；
[软件许可](https://www.paraview.org/license/) 与 [下载页](https://www.paraview.org/download/) 可读。
S02/S03 来自 [Foundation 14 源码页](https://openfoam.org/download/14-source/)，下载入口已发布，未请求端点、未验证重定向和载荷；
[GPLv3 说明](https://openfoam.org/licence/) 可读，商业使用不属于 NC 禁令，分发义务仍按许可核对。
Windows 部署另按官方 WSL 路线准备。本清单未安装软件，不要求重新下载已有 Qt SDK，见 [环境说明](../ENVIRONMENT.md)。
Foundation 14、AhmedML 的 OpenCFD v2212 和旧版 motorBike 教程不能混同。

## 只作来源参考、不列文件下载行

| 候选 | 状态和缺口 | 用途 / 替代 |
|---|---|---|
| TUM DrivAer 几何 | [官方入口](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/download/) 可读，提示注册与邮件登录；发布地址 https://dentaku.aer.mw.tum.de/restricted/DrivAER/STEP_complete.zip 在研究交接中访问超时；大小、具体许可、商业和再分发权未核实 | 不推荐下载，继续原创程序化车体；免费入口不等于许可 |
| DrivAerNet++ | [作者仓库](https://github.com/Mohamedelrefaie/DrivAerNet) 可读；[Dataverse](https://dataverse.harvard.edu/dataverse/DrivAerNet) 返回机器人检查，未核实 file ID/直链；约 39 TB 为整体量级 | 数据 CC BY-NC 4.0、代码 MIT；作者明确排除商业研发和商用训练，商业许可需另联系；不能默认打包 VC/商业产品；替代为合规用途的 AhmedML |
| 变化高程道路 | [ASAM OpenDRIVE 1.8.0 高程说明](https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/1.8.0/specification/10_roads/10_05_elevation.html) 可读；格式规范不是实测路面，规范再分发权未核实 | 将来格式参考；恒坡自行生成，不宣称已支持变化高程导入 |

## 获取后交接与风洞接入最小数据契约

以下为后续交接条件，**不是当前已实现的导入接口**。当前 Qt 没有通用 VTU/VTP importer；历史 cavity 400 cells 仅为小规模执行检查；
[REQ-017](../requirements/REQ-017.md) 的完整资源、取消、失败和质量契约尚未实现。ParaView 能打开文件不证明 Qt 已能打开。

1. **获取记录：** 按 CSV 人工选文件；逐项保存 landing/request/final URL、UTC 时间、修订/版本、原文件名、实际字节、本地 SHA256、发布校验值、许可快照与署名。建议目录见 CSV，不将大型载荷提交入库。
2. **身份类型：** 记录 geometry/case ID、几何版本、缩比、工况、求解器发行方/版本、平均窗口或时间戳。计算数据的 source_type 与参数 provenance 分开；“待核实”是清单缺项，不能当成第六类 provenance 写入正式参数；缺项须核实后再科学使用。
3. **坐标量纲：** 保存原点、轴向、手性、长度/速度单位和数组关联，给出源到项目的明确变换，输出右手 Z 上、车体 X 前 Y 左。NWTF 零偏航条件可核对 diag(-1,-1,1) 候选旋转，但必须结合车头、原点和偏航核定；不能仅反转 x 造成镜像。
4. **压力与 reference：** 区分绝对压、表压、运动学压力 m²/s²、Pa、Cp；记录 p_ref、rho_ref、U_ref、A_ref、L_ref、力矩参考点和坐标系。定义确认后才可用 p_Pa=rho*p_kinematic 或 Cp=(p-p_ref)/(0.5*rho*U_ref²)。未知写缺失，不能默认补上；每个力/力矩明确 N/N·m、坐标系和作用/参考点，单个 Cd 不补齐六分量。
5. **网格有效域：** 检查 XML/压缩、数组长度、单元/点关联、速度维数、NaN、包围盒、实体/无效点掩码。A05 仅用于同序原始 VTP；D03/D04 先核重组规则。记录入口/出口、壁面、地面/轮转、Re、湍流入口、收敛和网格研究证据，缺项保持未验证。
6. **显示与施力：** 回放显示源几何、平均/瞬态和单位，不能把 Ahmed/DrivAer 场套到原创车体并称其风洞结果。流线仅在有效流体域积分；可视化、原有阻力和未来 AeroMap 明确唯一施力所有者，不能重复施力。
7. **失败处理：** 版本不匹配、单位缺失、越界、解析失败和内存不足显式报告，不回落为似真的数值。读取成功、求解器退出 0、截图或 CTest 通过均不等于科学验证。

## 标定/验证分割与可宣称边界

- A01–A05 的 run_1 仅作导入/显示工程检查，不同时作标定与独立验证。以后先登记 case ID、修订、哈希、划分规则和留出集，再调参；标定案例不得进入验证集。
- 可采用源公布的 benchmark split，但必须核实际 case 归属并冻结本项目划分。不能拆同一体场相邻点来冒充独立车辆验证。
- NWTF 同次试验的切面、压力与力可能相关，按几何、工况和试验组整体留出，不将同源派生量分到两侧冒充独立证据。
- 指标、物理尺度和门槛在运行前按 [PRD](../PRD.md) 与 [验收条件](../ACCEPTANCE_CONDITIONS.md) 写定。几何身份不同，只能核该基准工作流，不能外推原创车体精度。
- 本轮仅资料清单，跳过物理/数值设计、实现、构建、求解及两道独立科学把关；不关闭任何科学门。GPT 整理不能替代不同于设计/实现家族的最终复核。
