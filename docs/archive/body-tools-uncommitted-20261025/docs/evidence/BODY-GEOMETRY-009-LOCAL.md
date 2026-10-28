# mesh-2 局部诊断：已确认连接机制，修复尚未执行

2026-10-25；REQ-048/DES-049。GPT家族设计/实现/自检，未经独立复核；科学未验证，solverReady/mapEligible=false。**本轮没有第三次整车网格或流场。**

## 可以决定下一步的结论

1. **192个轮地告警是内部面连接弱/缺秩，而非零体积。** 安装2606的完整checkMesh只用内部/耦合面的面积向量，snappy质量保护则用全部单元面，公式也不同。原生cellVolume为8.24229633898e-7–2.3153770355e-6m³，均正；原生internal-only determinant为0–0.00067319087713，全部低于现有0.001门。局部公式与原生字段最大绝对差4.88e-16。
2. **四轮结构性复现该问题。** 每轮48个，其中10个内部面张量秩2、38个弱秩3；40个单元只有两个内部连接面，其余152个有三个。全部面几何行列式为0.674575–0.956653，不能用它代替内部连接门。单元直接同时接ground与wheel，集中z=0–17.56mm，符合轮地间上下为壁面的单层流体带缺少足够垂向内部连接的构造机制。后一句是依据邻接/面法向的机制推断，内部面数量/秩/原生数值本身已确认。
3. **4对body网格三角面确实完全反向重合。** 点号、环顺序及坐标一一相同、方向相反，属于两个不同owner单元的body边界面。4条body边各有4个入射body面，8个端点与原生nonManifoldPoints完全一致。这是生成网格的零厚度baffle/非流形连接，不能称为8处原CAD自交。
4. **日志79项不是79张全等几何面。** 依源码复算得到79个不同大小多边形的点集包含对和79个共享点非连续对；这次pair数与按较小面号计的anchor数刚好都79。原生计数按anchor face累加，通常不保证等于pair数。4个baffle对、79包含对、79顺序对、245 edgeFaces、4坏边和8点是可重叠的不同集合，不相加为总缺陷数。源几何精确同顶点三角面重复数为0；未由此关闭部分共面交叠/完整实体检查。
5. **14偏斜面的成因尚不能唯一归到某次操作。** 全部在body，13三角面/1四边面；0个属于原生warpedFaces集合，只有2个参与上述点集包含对。边界skewness检查的是面中心相对owner中心法向投影的切向偏置与面沿该方向宽度之比，不是体积或面翘曲。原生owner最大面skewness、体积和每张面的点环/面积/最长边已保存，不能把owner最大值冒充逐面独立字段。

四轮以轮心局部坐标做镜像配对，48个单元均可一一匹配；最大顶点均值位置差约0.133mm（FR/RL），RR约6.5nm。它们是构造上的对称复现，**不是字节完全对称**或误差验证。

## 实际取证与覆盖边界

只读抽取406个相关单元、2082个面、1953个点，保留全局ID、点环、owner/neighbour、patch、各面的面积向量及单元外向符号；local-mesh.json和local-preview.obj可独立检查。cell-mechanism.json覆盖全部192个告警，selection.json还包括14偏斜面及面连接/8点的一环。

为获得实际体积/行列式，只在独占scratch中复制mesh-2，运行一次已有checkMesh -allGeometry -allTopology -meshQuality -writeFields '(cellVolume cellDeterminant skewness)'，180秒/3GiB/OMP1。退出0，正文仍Failed 3；提取406个指定单元原生值，保存原字段字节/SHA与完整日志。复制的points/faces/owner/neighbour检查前后SHA相同；没有重网格化、改原件、调用流场或安装工具。完整515276单元字段未打包，仅交付已选择值及原字段身份；全原网格仍在mesh-2，命令可重算。

体积采用**原生cellVolume**。局部简单扇形四面体分解的体积代理与原生定义最大相差10.67%，说明非平面多边形的分解定义不能混用；没有把该代理当原生实测或把差异压成舍入误差。面积向量/内部连接行列式的复算则与原生字段一致。

源码定义已保存：primitiveMeshTools::cellDeterminant（internal/coupled）、primitiveMeshGeometry::checkCellDeterminant（全部面）、checkDuplicateFaces/checkCommonOrder以及boundaryFaceSkewness。源版本为现有OpenFOAM2606 `_481094f-20260618`；没有切版本。

## snap、显式特征、patch合并：确认与未知

已确认body.eMesh有2175条显式特征边；冲突点到具体特征边的距离/ID见findings.json，只能说明位置关系，不能证明吸附因果。所有4对重面在同一body patch，未把两个不同物理组件误称为重面；body-wheel仍无共享边。

mesh-2日志确实记录：castellation结束前145个非流形点的复制处理；边界合并204组；snap内两次分割1340/72面并恢复5/4面；snap末合并24266组。实际配置启用nFaceSplitInterval=5、安装默认mergePatchFaces=true，strictRegionSnap=true。

**没有保存castellated、pre-snap、每次split/restore/merge后的中间网格或逐面映射。** 因而不能证明4对baffle、79项或14偏斜面分别首次出现在哪一步；只有最终网格与背景网格，日志事件不能替代逐面前后证据。这一缺项明确保留，未为补证而重跑第三次整车网格。

## 精确下一步候选：只审查，未应用

`proposed-not-executed/`含三种互相分开的候选：

- directional-local-cut.json：给出192个实际cell ID与各自Z范围中面、法向(0,0,1)。建议在隔离局部case做共形Z向连接/剖分，保持外壁/轮胎/地面形状不变，不增加全车refinement level。解析单层槽体测试证明，水平分层可为上下子单元加入内部Z向面，恢复rank3且行列式过原门；这**不是192个真实多面体已完成切分**。非凸片段、相邻面共形、正体积和两种行列式仍需实际局部验证。
- A-no-face-merge.diff：安装版支持的顶层mergePatchFaces false，保留原面分割，另开启中间证据debugFlags。预期检验合并是否产生包含/不连续连接；风险是更多、更小的边界面。
- B-no-feature-face-split.diff：只把nFaceSplitInterval 5改-1，保留默认合并，另开启中间证据；用于独立辨别分割/恢复贡献。风险是特征贴合变差。A/B为有效unified diff，按单开关隔离试验，不应合并后宣称因果。

这三个候选均**未执行、未改质量门、未改接地物理假设**，也不保证解决全部缺陷。当前证据支持先做隔离局部共形切分和单开关验证，不支持马上改主造型或扩大物理间隙。若后续必须调整封接几何，须另立几何版本、声明新的接地含义，不能当作数值设置覆盖。

## 交付与验证

目录 `D:\数字汽车\car-data\body-refinement\diagnostics\fastback-mesh2-local-diagnosis\`。含完整小局部网格JSON/OBJ、192单元机制、4/79面连接、14面及8点、原生选定字段/日志/资源/退出、源码定义、最小候选diff与局部切分计划，以及可重算脚本。确认/推断/未知分别在findings.json和本报告列出。

Python26/26，包括4个新解析机制测试；日志/退出0已保存，git diff --check退出0。本轮无C++改动、未跑CTest；未把单家族自检当独立验收。mesh-1、mesh-2、candidate-2保持原件，最终SHA清单另保存核验数量。下一阶段需要明确授权隔离局部连接/剖分测试；第三次整车网格及流场不在本轮范围。
