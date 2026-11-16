# 汽车外流气动公开验证数据包核查

检索日期：2026-11-16。状态：文件与配置证据核查完成；**未经独立复核，未进行 CFD 计算或科学验收**。

## 1. 结论与准入条件

按本次要求，本轮确认能够直接准入的完整数据包为 **0 套**。这是本轮检索范围内的结论，不是“此类数据不存在”的证明。

准入必须同时满足：

1. 同一配置的 CAD 或 STL 原件；参数表、另一配置的外形和未证明一致的重建模型不算。
2. 同一配置可下载的计算体网格；表面网格、网格生成脚本、README 声明、CFD 结果文件不算。优先粗、中、细三套，但不以数量代替同配置证明。
3. 同一配置、同一边界条件的实测力、力矩或表面压力数值原件，具有发布机构、DOI 或原始下载页；论文曲线截图或曲线数字化不算。

车身、车轮、地面、冷却开口、姿态、缩比、雷诺数、参考面积、参考长度和力矩点逐项核查。不同 DrivAer 配置分开登记。缺少文件或定义时保留“未知”，不从摘要推断，也不把名称相同视为几何一致。

这里的“不可用”只表示**不满足上述严格验证包准入条件**，不否认数据本身可用于其他研究。公开基准体资料不能用于宣称另一个原创车身已经通过气动验证。

## 2. 核查材料及检查边界

| 材料 | 内容 |
|---|---|
| [configuration-matrix.csv](configuration-matrix.csv) | 22 条逐配置／目录核查记录，包含全部配置字段、许可、文件和缺项；UTF-8 BOM，便于表格软件读取 |
| [configuration-matrix.json](configuration-matrix.json) | 与 CSV 相同的结构化记录；`UNKNOWN` 表示未确认，不是允许默认填写 |
| [download-manifest.json](download-manifest.json) | 从原始发布页收集的下载链接目录；包含补充报告，不代表所有链接均已完整下载 |
| [inspection-evidence.json](inspection-evidence.json) | HTTP 文件可得性、部分网格包内容、实际 ZIP 文件目录、工作簿检查、原件 SHA-256 摘要 |

本轮实际检查了 ZIP 中央目录、选定实验 CSV/DAT 数值和 Excel 内部 XML；未执行 Excel 宏。对部分大网格采用 HTTP Range 读取压缩包片段，确认存在 `constant/polyMesh` 内容，不只依赖网页声明。没有完整下载、读入或检查数十 GB 网格的拓扑，网格单元数采用发布者文档。

公开链接、HTTP 200/206 和压缩包内的文件名，都不独立证明几何一致、网格质量或科学有效性。文档原件中的单元数差异保留，不用一个版本覆盖另一个版本。发布者提供的测量均值／系数表属于数值原件，但不因此称为仪器原始时序。

附件仅记录本次检索观察、链接、文件目录和少量识别数值，不包含第三方 CAD、体网格、Excel 或实验数据归档。原始数据和几何的许可仍归各发布者；本仓库的许可不扩大它们的使用权限。

## 3. 候选概览

| 候选配置 | 几何原件 | 计算体网格 | 风洞数值原件 | 严格结论 |
|---|---|---|---|---|
| Windsor 无轮、偏航 2.5°，AutoCFD3–5 | 有 | 有，粗中细 | 有 | 不可用：计算域边界经过简化 |
| Windsor 有轮、偏航 0°，AutoCFD2 | 有 | 有，两种 RANS 网格 | 有 | 不可用：地面、离地间隙及参考面积不一致 |
| AutoCFD2 封闭发动机舱 DrivAer Notchback | 有 STL | 有 | 有，旧模板中的实测力系数 | 不可用：边界与完整参考定义尚未闭合 |
| AutoCFD5 DrivAer 2a baseline | 有 STL | 有，粗中细 | 未确认可用实测数值 | 不可用 |
| AutoCFD5 DrivAer 2b 前轮导流片 | 基础车身与附加部件 | 有，粗中细 | 未确认可用实测数值 | 不可用；不能借用 2a 数据 |
| Loughborough 25% Notchback | 包内缺车身 CAD | 缺 | 有 | 不可用 |
| Loughborough 25% Fastback | 包内缺车身 CAD | 缺 | 有 | 不可用 |
| Loughborough 25% Estateback | 包内缺车身 CAD | 缺 | 有 | 不可用 |
| Ford OCDA 开格栅 | ANSA 库可下载，配置未打开核验 | 未找到 | 有发布者数值报告 | 不可用 |
| Ford OCDA 闭格栅 | ANSA 库可下载，配置未打开核验 | 未找到 | 有发布者数值报告 | 不可用 |
| Ahmed／Lienhart 25° | 未找到对应 CAD/STL | 未找到 | 有 Cp 原件 | 不可用 |
| Ahmed／Lienhart 35° | 未找到对应 CAD/STL | 未找到 | 有 Cp 原件 | 不可用 |
| TUM DrivAer 官方目录 | 注册后提供几何 | 未确认配套文件 | 未确认配套文件 | 不是一个已经核验的具体配置 |
| AutoCFD1 DrivAer Fastback | 有 | 有，粗中细 | 未确认同配置数值文件 | 不可用；CFD 与参考实验缩比／速度亦不同 |
| AutoCFD1 DrivAer Estate | 有 | 有，粗中细 | 未确认同配置数值文件 | 不可用；CFD 与参考实验缩比／速度亦不同 |
| SAE 20° Notchback，AutoCFD1 | 有 | 有 | 有 | 不可用：几何修改、边界简化和力矩点冲突 |

Windsor 其余无轮 0°／5°／10°、有轮 2.5°／5°／10° 共六条记录在配置表中单列：各自缺本轮确认的对应体网格，没有把无轮 2.5° 的网格移用到这些配置。

## 4. Windsor：三类文件齐全，边界仍不相同

原始入口：[Loughborough 实验数据集](https://repository.lboro.ac.uk/articles/dataset/Windsor_Body_Experimental_Aerodynamic_Dataset/13161284)，DOI `10.17028/rd.lboro.13161284`；[AutoCFD 当前网格页](https://autocfd.org/case1/)与[AutoCFD2 存档](https://autocfd.org/autocfd2/)。

实际文件：

- [Geometry.zip](https://ndownloader.figshare.com/files/28660752)：包含 `STEP Files/Windsor_Square_nW_Simplified_Assembly.stp`、有轮版装配、对应 STL、安装销、车轮和车轴。
- [Set A - Baseline Flow.zip](https://ndownloader.figshare.com/files/28639461)：无轮／有轮、0° 的力和压力文件分开提供。
- [Set B - Yawed Flow.zip](https://ndownloader.figshare.com/files/28639500)：无轮／有轮、2.5°／5°／10° 分开提供。
- 无轮 2.5° 网格：[c1g1](https://autocfdv3.s3.eu-west-1.amazonaws.com/test-cases/case1/meshes/c1g1.OpenFOAM.tar.gz)、[c1g2](https://autocfdv3.s3.eu-west-1.amazonaws.com/test-cases/case1/meshes/c1g2.OpenFOAM.tar.gz)、[c1g3](https://autocfdv3.s3.eu-west-1.amazonaws.com/test-cases/case1/meshes/c1g3.OpenFOAM.tar.gz)；另有 CGNS、Fluent、STAR-CCM+。约 631 万／3730 万／1.975 亿单元，由 STAR-CCM+ 切割体网格和棱柱层生成。
- 有轮 0° 已确认的下载为 `wW1A_WMRANS.OpenFOAM.tar.gz`、`wW1A_WRRANS.OpenFOAM.tar.gz`，约 387 万／746 万单元，为半车 RANS 的不同壁面处理，并非粗中细序列。官方说明还列其他网格，但本轮不把没有逐项确认下载的条目算作已取得。

已读取 `Set B - Yawed Flow/Force_Mean/FCAV0D_NW_2_5yaw_Force.csv`，其中有三向力、三向力矩、速度、密度、参考面积和轴距。压力均值和测点映射位于同包 `Pressure_Mean`。

| 核查项 | 无轮 2.5° | 有轮 0° |
|---|---|---|
| 车体与缩比 | Squareback，25% | Squareback，25% |
| 车轮、地面 | 无轮，四安装销；固定地面 | 静止车轮；实测地面有轮槽 |
| 冷却 | 封闭简化体，不设冷却流 | 同左 |
| 姿态 | 实测偏航 2.5°、零俯仰、离地 50 mm；CFD 几何 z 旋转 −2.5°须按坐标映射 | 零偏航、零俯仰；实测离地 50 mm，CFD 改为 53 mm |
| 雷诺数 | 名义 Re_L 约 2.9×10^6；不替各测量行推算 | 同左 |
| 已读力 CSV 速度 | 39.67 m/s | 39.56 m/s |
| 实测参考面积 | 0.112 m² | 0.118 m²；AutoCFD2 文档使用 0.112 m²，全车／半车归一化必须另行核对 |
| 力矩参考长度 | CSV 为 0.637 m，文档为 0.6375 m | 同左 |
| 力矩点 | 轮距中点、轴距中点、风洞地面 | 同左 |

实际风洞侧壁从 1.92 m 发散到 1.94 m，并存在壁面边界层；标准 CFD 改成平行壁面，只有地面无滑移，顶／侧壁采用滑移。对于有轮版，CFD 还为替代轮槽而将地面下移 3 mm。这些是官方明示的近似，不是严格相同的边界条件。Set A 有轮立体 PIV 的轮架还与发布 CAD 不同，不能将该子集混入同一几何验证。见[当前案例定义](https://autocfd5.s3.eu-west-1.amazonaws.com/test-cases/case1/Case1AutoCFD5Description.pdf)、[AutoCFD2 定义](https://autocfd2.s3.eu-west-1.amazonaws.com/test-cases/case1/WindsorDefinitionv0.5.pdf)和原始数据页。

许可：Loughborough 几何及实验包为 **CC BY-NC 4.0**。AutoCFD 体网格及单独导出几何的明确再利用许可未确认；不能将文档上的许可直接套用到所有下载文件。

## 5. AutoCFD2 DrivAer：旧模板存在实测力系数

[原始下载页](https://autocfd.org/autocfd2/)提供：

- `OC_DrivAer_CC_NB_210512_stla.zip`，实际成员为 `OC_DrivAer_CC_NB_210512_A.stl`。
- `OC_DrivAer_CC_NB_201208_WF_OF.tar`。
- `OC_DrivAer_CC_NB_201208_y1_OF.tar`。
- [AutoCFD2_DrivAer_Result_Template_v15.xlsm](https://autocfd2.s3.eu-west-1.amazonaws.com/test-cases/case2/AutoCFD2_DrivAer_Result_Template_v15.xlsm)。

两套网格由 ANSA Hextreme 生成，约 1.28 亿／2.45 亿单元，提供 OpenFOAM、CGNS、Fluent、CFD++。后者在定义文档写作约 2.44 亿，在网格报告写作约 2.45 亿，本轮没有通过全网格计数消除此差异。这是不同近壁处理，不是完整粗中细收敛序列。

Excel 的 `veryHidden` 工作表 `Aero Forces (Test)`，单元格 `C7:F7` 确实保存 `Ford_Pininfarina_200601` 数值：

| CD | CL | CLf | CLr |
|---|---|---|---|
| 0.254557334081023 | 0.087394283541739 | −0.0231379239355596 | 0.110532207477299 |

这是发布的实测系数数值，不是仪器原始时序。不能笼统说所有 AutoCFD 模板都是空的。

配置：1:1 Notchback、OCDA 详细底盘、静止轮和地面、GESS OFF；格栅及发动机舱至轮罩／排气隧道开口全部封闭；140 km/h、零偏航。参考面积 2.17 m²，轴距 2.7862 m。前／后 686／682 mm 是轮拱高度，不是离地间隙。发布说明采用 20 m 高的虚拟风洞，并在轮地接触增加 plinth；完整参考力矩点及与实测风洞边界同一性尚未确认。明确 Re 定义保留未知。见[官方配置说明](https://autocfd2.s3.eu-west-1.amazonaws.com/test-cases/case2/AutoCFD2_OCDA_Info_210706.pdf)。

因此三类文件虽可下载，仍不满足本次严格准入。许可：几何、网格与模板的明确再利用许可均为未知。

## 6. AutoCFD5 DrivAer：2a、2b 分开，空列不算实测数据

[原始下载页](https://autocfd.org/case2/)和[2026-03-18 网格说明](https://autocfd5.s3.eu-west-1.amazonaws.com/test-cases/case2/20260318_AutoCFD5_new_commitee_meshes.pdf)提供以下文件。生成工具为 ANSA 2025.2.0，另有 CGNS、Fluent 格式。

| 配置 | 几何 | OpenFOAM 粗／中／细 | 单元数 |
|---|---|---|---|
| 2a baseline | `DrivAer_Notchback_baseline_geometry.stl.gz` | `Case_2a_DrivAer_Notchback_baseline_COARSE_OF.tar.gz`；`Case_2a_DrivAer_Notchback_baseline.tar.gz`；`Case_2a_DrivAer_Notchback_baseline_FINE_OF.tar.gz` | 6600 万／1.23 亿／2.60 亿 |
| 2b 前轮导流片 | 上述基础几何加 `DrivAer_front_wheel_deflectors_geometry.stl.gz` | `Case_2b_DrivAer_Notchback_deflectors_COARSE_OF.tar.gz`；`Case_2b_DrivAet_Notchback_deflectors.tar.gz`；`Case_2b_DrivAer_Notchback_deflectors_FINE_OF.tar.gz` | 6700 万／1.26 亿／2.67 亿 |

`DrivAet` 是官方中网格文件名的拼写，不擅自改成一个无法下载的新名称。2b 的导流片 STL 仅含附加部件；`additionalgeo.zip` 也是补充 STEP，不是完整车身。

实际检查 `AutoCFD5_DrivAer_Result_Template_v8.xlsm`：`Surface Data (Test 2a)`、`Surface Data (Test 2b)` 虽保留 Ford 实验名称，但实测 G 列没有数值。列名不能充当实测原件；公式缓存的零或 CFD 参考值也不替代测量。

两配置都采用全尺寸 Notchback、静止轮／地面、封闭格栅与发动机舱内部出口、零偏航、140 km/h；参考面积 2.17 m²、轴距 2.7862 m，详细姿态与未知项见配置表和[案例说明](https://autocfd5.s3.eu-west-1.amazonaws.com/test-cases/case2/AutoCFD5_Case2_Intro_260223.pdf)。2b 另有前轮导流片，不能借用 2a 的实验；也不能将 AutoCFD2 的旧力系数与这些新版网格直接配套。

结论：两套分别缺本轮能够确认的匹配实测数值原件，虚拟风洞与轮地接触近似也须保留。许可均为未知。

## 7. Loughborough DrivAer：实测丰富，缺对应车身和体网格

[原始下载页](https://repository.lboro.ac.uk/articles/dataset/DrivAer_Experimental_Aerodynamic_Dataset/12881213)，DOI `10.17028/rd.lboro.12881213.v1`。

- [Mean Results.zip](https://ndownloader.figshare.com/files/24605960)：分别包含 `NOTCHBACK_Force.csv`、`FASTBACK_Force.csv`、`ESTATEBACK_Force.csv`，各自压力均值与测点映射。
- [Instantaneous Results.zip](https://ndownloader.figshare.com/files/24600575)：测量时序。
- [Tunnel_CAD.zip](https://ndownloader.figshare.com/files/24600737)：风洞和安装硬件。
- [README_V1.txt](https://ndownloader.figshare.com/files/24605207)：模型与测量定义。

README 明确没有在本包提供车身 CAD，而是转介 TUM。仅有这个转介不足以证明具体装配与实验实体一致。

三种车尾各自为 25% FKFS 模型、五辐轮、复杂底盘、后视镜、动力总成、开放格栅与多孔散热器；固定地面、几何零偏航 ±0.1°。轮转设置、完整俯仰／离地姿态和明确 Re 定义在本轮所核查原件中没有闭合，保留未知。

| 实验配置 | 已读 Y=0 行速度 | 参考面积 | 参考长度 | 力矩点 |
|---|---|---|---|---|
| Notchback | 39.93 m/s | 0.136 m² | 轴距 0.697 m | 轮距／轴距中点、风洞地面 |
| Fastback | 39.89 m/s | 0.136 m² | 轴距 0.697 m | 同上 |
| Estateback | 39.87 m/s | 0.136 m² | 轴距 0.697 m | 同上 |

各测量行条件不同，不能拼成一个精确工况。三种车尾各自都缺匹配车身 CAD/STL 和体网格，禁止借用 Ford 全尺寸封舱配置。库内文件许可为 CC BY-NC 4.0，TUM 车身许可另行核查。

## 8. Ford OCDA 与 TUM 官方目录

[Ford／ECARA 原始页](https://www.ecara.org/drivaer)提供 `OC_DrivAer_200106.zip`。实际 ZIP 仅有 `OC_DrivAer_200106.ansa`，本轮未打开 ANSA 数据库核验选定配置。

[Ford Pininfarina 原始报告](https://www.ecara.org/fileadmin/media/dateien/DrivAer/Ford/FORD_OCDA_Pininfarina_N_EB_wM_wW_woL_oG.pdf)包含 Open Cooling 和 Closed Cooling 的发布者实测数值列，属于原始报告数值，不是从论文图读取的数据。两种冷却状态在配置表分别登记。

报告列出的全尺寸 Notchback 使用刚性 215/55 R16 胎，140 km/h、零偏航，面积 2.17 m²，轴距 2.786 m、车长 4.613 m；轮拱前／后高度 686／682 mm。轮转和 T-belt 状态、明确 Re 与力矩点本轮未完整确认。闭格栅不能推定发动机舱至轮罩／隧道也按 AutoCFD 封闭。

本轮未找到可核验的对应体网格；网页 CFD 报告 PDF 不是网格。几何配置未核实，许可未知，故开／闭格栅均不准入。参见[OCDA 说明](https://www.ecara.org/fileadmin/media/dateien/DrivAer/OCDA_Info_201010.pdf)。

[TUM 官方下载页](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/download/)提供注册后取得 STEP／IGES／STL 的途径。本轮未登录其目录，具体文件名和许可未知，同配置体网格与实验数值原件也未确认。[TUM 几何目录](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/geometry/)中的车尾、底盘、车轮、后视镜和冷却模块必须先明确选择，不能把整个目录当作一个已验证配置。

## 9. Ahmed：25°、35° 压力原件可以下载

[ERCOFTAC 原始页](https://www.kbwiki.ercoftac.org/w/index.php?title=Test_Data_AC1-05)提供两个独立配置：

- [Ahmed_25_Cp.dat](https://kbwiki-images.s3.amazonaws.com/e/eb/Ahmed_25_Cp.dat)。
- [Ahmed_35_Cp.dat](https://kbwiki-images.s3.amazonaws.com/a/a3/Ahmed_35_Cp.dat)。

两份均已下载读取，原件标注 H. Lienhart／Th. Schenk、University Erlangen–Nuremberg，包含坐标 x/y/z（mm）和无量纲 Cp。文件头给出速度 40 m/s、运动黏度 15×10^-6 m²/s、车体高度 0.288 m、Re_H=768000。

[官方说明](https://www.kbwiki.ercoftac.org/w/index.php?title=Description_AC1-05)另列 Re_L=2.78×10^6，两个雷诺数的参考长度不同，不能混用，也不能借用 DLR EXP1 的速度／雷诺数。EXP2 为固定底板、开放试验段；完整安装姿态和支撑几何尚未逐项确认。

缺项：未找到这两个配置对应的原始 CAD/STL 和实际计算体网格。`Ahmed_Front_Geo.dat` 的部分坐标不满足 CAD/STL 要求；CFD 输出 `.dat` 和文档网格数量也不是体网格。第三方按尺寸重建的外形无法自动替代原件。参考面积与力矩定义保留未知；仅比较点位 Cp 时不需力矩点，但不能据此补出力矩验证能力。

许可：页面标示 ERCOFTAC 版权，明确开放再利用许可未知。两配置均不准入。

## 10. AutoCFD1 的补充候选

### SAE 20° Notchback

[原始页](https://autocfd.org/autocfd1/)有几何、体网格及[实验原件归档](https://autocfd1.s3.eu-west-1.amazonaws.com/case1/Exp_Data/all-expdata-compressed.tgz)。该约 29 MB 归档已完整下载并读取相关数值，包含：

- `CAD Models/SAENotchback.step`、`.stl`、`.igs`、`.prt`。
- `Balance Data/20deg_Notch.dat`。
- `Pressure Data/20deg - TA - *.dat`。
- `CC BY-NC 3.0.pdf`、README 与版本说明。

标准体网格 `SAE20loReGridOF.tar.gz`、`SAE20DESgridOF.tar.gz` 分别约 4,115,762 单元（半车 RANS）、29,145,776 单元（全车 DES），另有 CGNS／Fluent／CCM。它们不是同域的粗中细序列；生成方式为 Cartesian trimmer 与棱柱层，软件具体版本未知。

配置为 1:5、无轮四安装销、后窗 20°、固定地面、零偏航／俯仰、离地 40 mm，名义 40 m/s、Re_L=2.3×10^6，参考面积 0.076 m²、力矩参考长度 0.490 m。

[官方案例说明](https://autocfd1.s3.eu-west-1.amazonaws.com/Presentations/Case1-descriptionv0p6.pdf)明确计算几何修改了安装销间隙和长度，风洞壁面也经过简化；力矩点分别写作 `x=-10 mm` 和 `x=-0.1 m`。不能自行选择一个值填补矛盾。实验归档许可 CC BY-NC 3.0，修改版几何与体网格许可未确认。三类文件齐全，但不准入。

### DrivAer Fastback 与 Estate

两者分别为 `F_S_wM_wW`、`E_S_wM_wW`，光滑底盘、后视镜、转动轮和移动地面。几何与 HexaPoly 粗中细体网格确有公开链接；ANSA v19.1.2 生成，Fastback 表列约 9300 万／1.65 亿／2.58 亿单元，Estate 约 9200 万／1.62 亿／2.50 亿。Fastback 正文还出现 2.53 亿，未以全文件计数消除差异。

参考实验为 40% 模型、40 m/s，发布 CAD／网格为 1:1、16 m/s，以匹配 Re_L=4.89×10^6；全尺寸力系数面积 2.16 m²。相同 Re 不等于本次要求的缩比／速度逐项相同。本轮也未在存档页找到对应可下载的风洞数值原件。两套分别不准入，许可未知。见[案例定义](https://autocfd1.s3.eu-west-1.amazonaws.com/Presentations/Case2-descriptionv1p9.pdf)。

## 11. 使用边界与交付状态

[DrivAerML](https://caemldatasets.org/drivaerml/)和[AhmedML](https://caemldatasets.org/ahmedml/)等数值数据集不能替代风洞实测原件。README 声称存在 mesh、只有 CFD 表面输出、或无法证明与实验实体相同的 CAD，都不补齐本表缺项。

本次仅归档检索报告和核查元数据，不改变物理模型、冻结门槛、参数来源或任何科学验收状态。检查范围为 Markdown 相对链接、CSV／JSON 可解析与一致、提交差异和非便携本机路径；没有运行 Qt、构建、CTest 或科学计算。外部下载状态是 2026-11-16 检索快照，不保证未来链接持续有效。

作为文档归档任务，跳过新增需求／设计／实现、构建测量及两道独立科学复核；本报告明确保留**未经独立复核**。后续只有补齐同配置原件与参考定义的证据，才可重新评估准入，不能用本次提交本身提升验证状态。
