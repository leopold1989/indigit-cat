# 真实192单元：连接改善，现有原生切分未保住几何度量

2026-10-25，REQ-050/DES-051；GPT家族实现/自检，未经独立复核。**结论为失败诊断，不是192单元或整车已修复。** 未运行第三次整车网格、body整车A/B或流场。

## 决定性结果

只提取mesh2真实192格及两圈面邻域（216、304），共712格。712个完整循环面坐标签名一一对应原全局单元；核心原生体积与此前全车字段相比最大相对差0。提取没有改192格几何或错配ID。

一次安装版refineMesh的Z向geometricCut后局部904格，192母格各有2个子格，共384个核心后代。母子原生cellMap及原全局映射完整保留。结果：

| 检查 | 实际结果 |
|---|---|
| 核心后代内部连接行列式 | 0.100869307879–0.351202595254，全部过现有0.001门 |
| 核心后代连接秩 | 384个均3 |
| 核心后代低行列式/凹单元集合 | 均0 |
| 全部后代原生体积 | 均正 |
| 局部面连接复算 | 前后全等面/点集包含/非连续共享点对均0 |
| 旧边界顶点位置 | 全保持，最大位移0 |
| ground面积/人工截断面积 | 保持 |
| 四轮局部wall标量面积 | 均增加约0.01098%–0.01164%，**超出事前等同性容差** |
| 核心逐母子原生体积和 | 192个均超差，最大相对差2.08755% |
| 未切分halo母格原生体积 | 另有288个超差（面分段/新点可改变非平面面离散几何计算） |
| 局部总体积 | .001428675377228056→.001428600299706451m³，相对差0.00525504% |
| 连通局部区域数 | 前后均4（四轮截断区域，不是完整外流体域） |

这在真实单元上支持“增加Z向内部连接可消除核心弱/缺秩”机制，但**旧顶点不动不等于几何度量不变**。四轮patch面积向量和几乎保持（差约1e-19m²），标量面积却增加；原生母子体积也变化。非平面多边形重分段会改变离散插值/面积与体积定义，是有证据支持的解释，不应将其包装为严格保形修复。此任务冻结的面积/体积等同性条件未满足，不能因总体差值较小或核心行列式改善而放宽。

refineMesh退出0，但原日志有86条unexpected bad cut警告，涉及68个不同核心母格；与源全局ID对应的完整列表已保存。每个母格最终仍2后代，警告不能当成68个已证明拓扑失败，也不能因为退出0而忽略。新增192张同母内部面法向与Z轴余弦约0.996316–1，并非全部精确水平；实际输出而非算法名称决定解释。

## 人工边界设置与完整原生质量

subsetMesh默认将oldInternalFaces建为empty；这个默认不适合本次3D截断流体诊断。初次原始case/日志/字段全部保留，未删除或改写。另建before/after检查副本，仅把**人工**patch的type从empty改patch；所有points/faces/owner/neighbour字节保持，原物理patch名称/类型/位置不变。这个明确的设置修正不包含第二次切分。

在这两份3D检查副本上补读相同原生checkMesh -allGeometry -allTopology -meshQuality -writeFields '(cellVolume cellDeterminant)'。前后均Failed 2 mesh checks；切分后288个低行列式与185个凹单元均在halo，不在384个核心后代。外围截断/原有几何对局部完整质量有影响，但完整失败没有被删掉或豁免。面积/体积失败在纠正人工类型后完全不变，足以停止该方法，不继续调参数或扩大邻域。

原refineMesh启用writeMesh，保存1/2/3中间时刻；首轮after-check也逐时刻检查。审计对比有效points/faces/owner/neighbour/boundary，证明所用原生字段确实对应最终constant网格，原始审计保留native-empty-boundary版本；最终采用3D检查副本constant字段。没有把中间旧字段混作最终结果。

## 方法、资源与身份

输入最终SHA=`c8255216a291a132f2a9fa41718ee77c2c659ba435b1a199d11404ece8ef6a65`；原geometryId仍ca718bae3dbc819089fd24e5e857b4d1367d735e54c0137b50b0acd2c44e262a。原mesh2点/面/owner/neighbour/boundary hash检查前后相同。

正式逐次WSL审批执行现有subsetMesh/refineMesh/checkMesh，无安装/系统变更。切分字典：global tan2=(0,0,1)、directions(tan2)、useHexTopology=false、geometricCut=true、writeMesh=true，只选192映射核心格。原生subset/check/refine/check四命令均0，总运行及同次归档约10.09s；判定依据正文与不变量，不是原生0。事前3GiB/总300s/单阶段90s/局部最多10000格，未触限。3D元数据检查控制另限每例30s/1GiB，没有再细分。

映射链为源全局712格→逐格完整几何循环签名验证的子域标签→安装版new-to-old cellMap→192个母格的子标签。原工具默认未导出subset全局cellMap，因此没有猜索引。额外签名单测验证循环/反向不变、相同顶点不同走向可区分、坐标变化会拒绝。

## 下一步与body分叉计划

当前没有可移植到整车的保形切分补丁。需要能处理非平面多边形的保守共形切分及明确的离散边界插值定义；若改为三角化/回投固定源STL等边界规范化，须另立派生边界/网格版本并报告面积/体积改变，不能当成原mesh2无变化的连接修补。不能把本次2.09%差异解释为项目CFD2%收敛门的通过/失败，两者定义完全不同。

body计划已核实：当前2606允许castellatedMesh/snap独立阶段，且阶段writeMesh被实际调用。baseline与B可从同一merge-on pre-snap检查点分叉；**完整A不能共用已合并的检查点**，因为mergePatchFaces的mergeType同时进入doRefine与doSnap。待决结构为公共背景/特征一次，分别生成merge-on/off两份castellation，再接baseline/B与A，共2次castellation+3次snap。具体支持设置、阶段保存与精确命令、输入hash及重复性前置条件保存于body-stage-plan-NOT-RUN；未执行任何整车阶段。

旧mesh2实测CPU段为castellation46.86s、snap102.32s；复用计划理想主计算约400.68s，包含I/O/重启预计7–12min，仍用明确硬限。分段baseline能否重现旧4对/79项/8点/14面尚未实测；必须先过该检查，否则停A/B并解释差异。源代码可读不等于重复性已经验证。

## 交付范围

目录`D:\数字汽车\car-data\body-refinement\diagnostics\fastback-real-cell-split-1\`：冻结选择/签名/字典、712→904局部原生case及全部中间时刻、384后代映射、原生完整质量/字段/资源/退出、初始empty原件与独立3D检查控制、逐母子体积和patch面积审计、body计划及实际脚本。新增墙点相对原非平面面唯一插值表面的位置没有被认证；仅旧顶点保持已有严格核对，不能冒称位置全证书。

核心连接指标改善是已确认结果；严格保形失败同样已确认。原candidate2/mesh1/mesh2和历次包保留；不再扩大本轮计算。solverReady/mapEligible=false，scientificState=unvalidated，未经独立复核。实际回归/完整性数量随validation-receipt与交付清单记录。
