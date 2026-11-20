# GEOM-01 轮地、流体域与质量合同草案 v0.1

**待批准。用途仅为一次静态外流场粗体网格的几何可行性试验。没有求解器、物性、来流速度或气动力系数。** 本文的批准不自动启动执行；执行前还须冻结并核准最终轮地派生表面和字典哈希，满足 [preflight](preflight.md)。

| 绑定项 | 适用身份 |
|---|---|
| 冻结母件 | 原始 STL `27e328a9e3ae731f6c202bbeb1144ea16d02fc924722603681bde49e133beda2`；工程 `original-sculpted-fastback-engineering-v2`；`scientificGeometryHash=e3c500674e8a439cd71957a6e2bcc0e1c03c6f364a4d96c9fbad23d03bcf2c27` |
| 草案提名表面 | [GEOM-01-WELL-DIAGONAL-01](candidate/identity.json)，STL `9c6a626388bfada5d9d39101627291df9598536cc6495bd049d09826ae75ad69`；派生表示 `5b17ef2c3e979d685a385683069e9b35a73c43c6215098e5067cf4225f234202`。仅三处对角线替换 |
| 装配 | 外件装配 `c4452e8739231134a113858aaa76523e740ca5be3c06e3f99123a47e19d783e2`；机械装配 `17e589b3960834bd95467778c0c9a725816e5bc1ab9f9b008382346b76e34a8a` 仅追溯，内部机械不入域。闭盖、静止、非爆炸、零转向、轮相位 0、名义车高。SI m，X 向前、Y 向左、Z 向上 |
| 最终入网格身份 | 尚缺：独立审核后的胎底变换与地面组合、4 条接触周界、每个几何文件、字典及监督器的 SHA256。轮罩候选身份不包含接地变换 |

历史 neutral/mesh2 合同未转用：不同母件、地面方案与 OpenCFD 2606 二进制；旧原生结果含质量失败，不能作为本车通过证据。来源类别：尺寸/脚印/质量诊断为对离散几何的 `measured`；生产工具参数的官方机器内文件为 `official_spec`（工具语义）；轮胎形状、域、策略与工程验收值为 `assumed`；没有厂家接触印迹/载荷或已验证物理变形数据，标为缺失。

| 对象 | 草案选择和依据 |
|---|---|
| 接地几何 | `assumed` 有限接触，固定地面 z=0 和轮心 `(±1.40,±0.86,.35)` m。只在四条胎的 `z<h=0.075` m 带内作单调变换 `z'=z−0.008(1−z/h)` m；上方恒等，x/y 恒等。对穿过 h 的三角面作精确切分并复用同一边上的分割点，保持分段线性像；保留可供判内外的闭胎实体延伸到地面以下约 8 mm。原件不动，车身、轮心、悬架基准和原始轮胎上部不变；最多约 8 mm 的胎底位移，改变局部排除体积，属于数值近似 |
| 接触周界 | 原胎截面 `z*=0.008×0.075/(0.008+0.075)=3/415 m`，映到 z'=0。用冻结 Float64 原胎精确截面得到每胎一个 26 顶点环，X×Y 跨度约 140.59×61.95 mm，面积 0.00612919 m²/胎（[坐标与脚印日志](logs/contact-section.stdout)）。与地面作正则并集并只取域内外流体边界；内部重合封盖不导入场域。导入后须逐环核对连通、无交叉、正面积、无意外附着和尖隙；以四个断面匹配取得的实际尺寸再次验收。轴向跨度至少 3×12.5 mm；边界采样段可短于该值，不能据此保证网格解析所有局部变化。任何环失败即停，不改压入量凑通过 |
| 运动/边界 | 网格本身仅定义 patch 类型：`body,tyre_FL,tyre_FR,tyre_RL,tyre_RR,ground` 为 wall；远端 `inlet,outlet,side_left,side_right,top` 为 patch。未来如另开静止验算，可拟固定壁速度；移动地面和滚轮须另订来流、接地速度和轴/角速度，不能从本静态几何自动设定。不设当前 U/p 或任何场 |
| 冷却/部件 | 密封机盖、玻璃、底板、轮罩，冷却格栅封闭，保留现有开放轮罩外部流道。只纳入闭合外壳加四条原胎；镜、格栅饰件、尾管、轮圈、制动、动力舱/内饰排除。Paint/glass/hood/end/side/floor/wheelwell 的源面标签留在映射表，网格合为单个 body wall。四胎每胎独立 wall；无内部冷却区、旋转域、faceZone、cellZone、baffle 或材料分区 |
| 风洞盒、域选取 | `X∈[-26.4,12.8], Y∈[-8,8], Z∈[0,8]` m。+X 的 x=12.8 是 inlet，x=-26.4 是 outlet；未来迎车头来流方向 -X。Y=±8 side_left/side_right，Z=8 top，Z=0 ground。估算车头上游 2.22L，车尾下游 5.12L，横/顶部距约 1.49L/1.40L；`W×H/(16×8)≈2.26%` 为包围盒阻塞上界，非流场收敛性依据。单外部连通区，以 `insidePoint (8.13 4.17 2.19)`（非栅格面实际检查；若落格面或孤立区，停并先提交定点更正）；排除五实体、地面下方及内部孤立流体 |
| 粗网格、特征 | 基底均匀 .40 m，98×40×20=78,400；body level 2 (.10 m)，四胎 level 3 (.05 m)。间体盒 X±2.8,Y±1.6,Z[0,1.8] level 2；尾迹 X[-8.8,-2.8],Y±1.6,Z[0,1.6] level 1。每胎接地盒 `xc±.15,yc±.10,z[0,.075]` level 5 (.0125 m)，`nCellsBetweenLevels 2`。4 条精确接缝作为显式 feature，级别 5；不提取涂装缝或启用自动尖角细化，关闭 gap 额外细化（不设置 gapLevelIncrement），其他 feature 默认空。先确认 Foundation 14 对定制 eMesh 和地面 patch 吸附的实际语义 |
| 吸附/层 | 一次 castellation + snap，层关闭（`addLayers false`），不设 y+。拟 `nSmoothPatch 3; tolerance 2.0; nSolveIter 30; nRelaxIter 5; nFeatureSnapIter 10;`，显式接地环特征启用、隐式/跨区域特征关闭。morphing 失败或环未保留即停。暂定 `mergeTolerance 1e-7`（相对于域尺度，约 4.3 μm），仅网格器点合并参数；不能用于修复表面或原始裁决。不得放宽这些值后重跑 |

表面与体网格分开判定。来源优先级：本次任务禁令和项目 DES-056 索引表面门槛；其次为固定镜像内的 [Foundation 14 meshQualityDict](logs/foam14-default-meshQualityDict)（也见 [Foundation 14 字典说明](https://github.com/OpenFOAM/OpenFOAM-14/blob/master/etc/caseDicts/annotated/snappyHexMeshDict)和 [官方质量源码](https://github.com/OpenFOAM/OpenFOAM-14/blob/master/etc/caseDicts/mesh/generation/meshQualityDict)）。新增选择须批准，未知不默认为通过。

| 阶段／项 | 执行阈值、来源、检查和失败处理 |
|---|---|
| 表面原件/轮地输入 | 固定哈希和 SI 坐标；所有面有限；开边、非流形边/顶点、重复、零面积、错向、未登记接触、自交均 **0**；闭胎正向有界、外壳正向、组件集合/名称一致。轮地最终组合仅允许四个共享索引的接触周界，流体边界含域盒后必须闭合定向且单外界。逐顶点索引检查、精确 AABB 谓词，辅以固定镜像 `surfaceCheck -checkSelfIntersection <surface>`；检测器分歧须复查，不凭退出码放行 |
| 表面形状、轮廓 | 正面积是硬门；Foundation (A/A_{eq,R})、最短高、长边、位置及按组分布均记录。无适用的表面 Q 最小值、曲率采样误差门或物理接触窗口（缺失），不拿体网格门或此次观测最小值倒造阈值。轮罩零几何偏差；胎底变换限于指定 75 mm 带，偏差上界 8 mm（保留片内精确几何和报告面积/体积/包围盒变化）。对四环检查实际闭合、无交叉、正面积、X、Y 轴向跨度均 ≥37.5 mm；与原精确环指定坐标逐点绑定。缺证据停止 |
| 体网格拓扑与体积 | `checkMesh -case <dir> -constant -allTopology -allGeometry -meshQuality -nonOrthThreshold 65 -skewThreshold 20 -writeSets -writeSurfaces -noFunctionObjects`；三维、一个外域、边界闭合，重复/非法单元或面、漏体、负/零单元体积、退化/非正体积的反向面金字塔、失败 checks/sets 均 0。记录 min/total volume 和边界 patch 计数，四胎每胎恰一地面接触环、地面不穿进四胎、其余接触为 0。边界和单元检查失败即停止 |
| 体网格角度、偏斜 | `maxNonOrtho 65°`，`maxBoundarySkewness 20`，`maxInternalSkewness 4`，`maxConcave 80°`，原生阈值逐项都不得出现超限集合；记录 max 和计数。统一几何 skew 报告阈 20，质量字典按内部和边界分别执行 |
| 体网格形状 | `minTetQuality 1e-15; minTwist .02; minDeterminant .001; minFaceWeight .05; minVolRatio .01;`，固定镜像默认，无 relaxed 组。原生相对 `minVol -1e30` 保留为禁用项；须另检查实际最小单元体积 >0、原生反向/零金字塔计数 0。报告最小值或等价阈值违规计数和坏集合，不存在的量标缺失并停。拟 `nSmoothScale 4; errorReduction .75;`，属于网格质量控制不是验收阈值 |
| 局部加密和补丁 | 用 cellLevel/face 及地面 seam 的几何范围核对每个有效接地盒保留了 5 级局部 cells、每条接触环不被穿过且名/类型一致；实测环与参考环双向距离 ≤6.25 mm（assumed，为局部网格步长的一半），报告面积差和剩余地面连通性；不允许过粗跨越接地、孤立流体薄层、丢失任何 tyre 或 body patch。网格阶段的表面偏差可量化但无已批准的 CFD 物理误差门；非法归属和接触严格拒绝 |
| 资源和终止 | 最多一次；串行 OpenFOAM，容器上限 2 CPU/4 GiB（swap 不增加）。100 万是全过程 C 上限；`maxGlobalCells 125000; maxLocalCells 125000;` 仅作保守的原生细化控制，并非已证硬上限；必须在运行前完成硬上限可证明性或中止机制，见 preflight。单次网格阶段总墙钟 600 s 含 blockMesh、snappy 和检查；桌面本轮新增计算预算 1200 s，本轮实际用量与下一次预检启动前剩余额登记为准。单独容器名和 cidfile，内层 deadline，外层 kill/reap，保留输入及失败日志。本合同不授权增量重试 |

工程标志保持 `scientificValidation=unvalidated`、`solverReady=false`、`mapEligible=false`。本草案批准仅表示同意几何处理、域和指定阈值作为后续一次性试验合同；版本、最终输入和执行门槛须共同绑定。
