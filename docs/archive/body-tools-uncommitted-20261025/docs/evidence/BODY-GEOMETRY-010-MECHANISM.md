# 局部原生机制试验：Z向连接获支持，body开关依赖尚未消除

2026-10-25，REQ-049/DES-050，GPT家族；未经独立复核。不是整车修复/风洞或科学验收。solverReady/mapEligible=false，scientificState=unvalidated。

## M1：已实测支持的机制

冻结SHA=`672fea353884eadf162637d14f679047dc2c2918c48a8657fe2b71a1b967c1e0`。这是独立analytic_fixture：80×80×12.5mm矩形流体盒，XY4×4，上下静态wall、四侧非耦合patch；不是实际轮胎曲面或192真实坏单元。唯一差异为Z1层→2层，中面z=6.25mm，16格→32格；输入unified diff已保存。

| 原生/归档核对项 | 单层 | Z向两层 |
|---|---:|---:|
| 单元数 | 16 | 32 |
| 原生internal-only determinant | 全0 | 0.047197330576–0.574242072497 |
| 连接秩 | 全2 | 全3 |
| 原生单元体积 | 每格5e-6m³ | 每格2.5e-6m³ |
| 总体积 | 8e-5m³ | 8e-5m³ |
| 完整checkMesh正文 | Failed 1 mesh checks（行列式） | Mesh OK |

实际使用安装OpenFOAM2606 `_481094f-20260618` 的blockMesh及checkMesh -allGeometry -allTopology -meshQuality -writeFields '(cellVolume cellDeterminant)'。四条原生命令均退出0；单层质量失败是预期对照结果，不能称其网格合格。两层case在同一逐字节不变的mesh2质量字典下通过完整软件检查。

已独立读取原生points/faces/owner/neighbour/boundary/体积/行列式，核验：全部体积为正、一个流体区、所有内部面恰一owner/neighbor且法向指向neighbor；不存在几何重复面；新增16张共形内部水平面，总面积0.0064m²；每个原格对应两个子格且体积和相等。外包围盒、所有外壁/侧面几何平面、patch类型及各patch总面积均保持。按同一原生internal-only定义重算的行列式与字段一致；结果在native-invariant-audit.json。

这支持**单层上下壁间流体带缺乏垂向内部连接时，可通过形状不变的Z向共形分层改善该原生指标**。它不证明曲面下192个真实单元已被安全切分，也不消除14偏斜面、body重面或非流形连接。不能把新内部层当新轮胎变形/物理间隙；本试验没有移动外壁或改变接地假设。

## M2：body单开关依赖，未执行

实际4对baffle面来自整车mesher阶段。mesh2只保留最终网格和背景网格，没有同一castellated/pre-snap状态及逐面映射。在最终polyMesh旁改mergePatchFaces/nFaceSplitInterval后再checkMesh不会执行这两个算子；从最终网格重新snap也引入新的初始状态，不能作为单变量归因。

本轮没有制造一个未重现真实故障的任意小几何来声称A/B成功，没有删4对面、合并点或写回原网格。两项状态明确为`not_run_pending_decision`，原因是**相同前置阶段输入缺失，需要重放完整管线**；不是平台权限拒绝或工具不可用。具体创建阶段和两个开关是否解决实际4对面仍是假设。

已准备body-switch-plan-NOT-RUN，含三个完整snappy字典、相对instrumented baseline的A/B单变量diff、原mesh2整套冻结输入引用/SHA及预算：

- baseline：原设置，增加中间mesh/intersections/featureSeeds/attraction记录；先重现已有4对/79项/8点/14偏斜面，否则停止。
- A：仅mergePatchFaces=false，其余同baseline。
- B：仅nFaceSplitInterval=-1，其余同baseline；不与A合并后归因。

待决定计划为三例串行，按mesh2的167.91s/约834MiB估计各3–5min含输出，共10–15min；硬预算每例600s/6GiB/150万观察格，累计1800s、日志64MiB/例、阶段数据8GiB/例、执行前总可用磁盘至少30GiB。中间输出成本未知，超限停且保留原件，不追加。未记录显式seed，需先核实默认/可固定入口，不能编造。现有权限边界仍禁止直接开始第三次整车网格，所有这些字典**未运行**。

## 本轮范围、资源与复现

M1只生成最大32格的两个微型case，运行3.6915s，最高RSS37324KiB（约36.5MiB）；没有snappyHexMesh、流场或力系数调用。事前上限OMP1/1GiB/总120s、原生命令30s/CPU30s、单文件32MiB、日志4MiB，未超限。每个case保留after-blockMesh-polyMesh、中间/最终hash、原生命令/资源/退出码/完整质量正文及完整原生标量字段；不是只有摘要或截图。

实际入口：tools/body_geometry/mechanism_prepare.py（冻结）；WSL子进程加载现有安装后执行mechanism_run.py；项目Python执行mechanism_audit.py。所有脚本和实际argv随包保存。准备/执行拒绝已存在输出目录，避免覆盖历史；审计只读取归档case，没有再次生成网格。

候选可移植的是“保持外形、沿缺失连接方向做共形局部剖分”的策略和验收约束，**目前没有可直接安全应用到整车的已验证修复补丁**。下一步应先在复制/隔离的真实192单元一环验证切面闭合、邻面共形、正体积、两种行列式、边界完全保持；之后才决定整车回验。完整回验仍需保住四轮原见证线的5/5/4/4级别覆盖、body-wheel无共享边、所有checkMesh项、4对/79项/8点/14面及几何/身份读回；独立复核和科学/CFD门保持不变。

本轮数据自动保存到`D:\数字汽车\car-data\body-refinement\diagnostics\fastback-local-mechanism-tests-1\`。Python回归/空白检查及历史hash复核另见validation-receipt；无C++改动、无CTest。candidate2/mesh1/mesh2/上轮局部包未改写，未提交/推送或改变安装/系统设置。
