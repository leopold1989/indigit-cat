# Fastback 固定地面/固定车轮：一次粗试网格失败诊断

2026-10-25；REQ-046 / DES-047；GPT 家族设计、实现、自检，**未经独立复核**。固定地面/固定轮仅为用户选定的诊断工况，不是道路工况或真实风洞验证。solverReady/mapEligible 均 false；科学未验证。

## 结果与停止决定

已实际运行一次 blockMesh → snappyHexMesh → checkMesh；最终 71459 单元、一个流体区域、11 个非空边界 patch。三个工具退出码均 0，但 `checkMesh -allGeometry -allTopology -meshQuality` 正文报告 **Failed 3 mesh checks**，因此总体失败，未启动流场或第二次网格。原件中 `snappyHexMesh` 的“Finished meshing without any errors”不能覆盖后续完整检查。

| 指标 | 实际结果 |
|---|---:|
| 最小单元体积 | 1.08087728176e-5 m³，正 |
| 最大非正交角 / 平均 | 62.6200358° / 9.62882464589° |
| 最大 skewness | 8.69549676024；1 个高偏斜面，失败 |
| 最小 cell determinant | 0；24 个小于0.001的单元，失败 |
| 凹单元 | 3109，失败 |
| 其他几何警告 | 205 个凹面；40 个 warped faces，最小平整度0.6418199641 |
| 单元总数 / 瞬时观察最高 | 71459 / 87218 |
| 完整运行及同次归档墙钟 | 24.57224147 s |
| snappy 最大 RSS | 163708 KiB，约160 MiB |

完整 allGeometry 与安装版字典检查覆盖不同项目：末尾按字典列出的若干“faces in error: 0”不等于整个 checkMesh 通过。没有放宽门槛或选择性删除失败。失败面 0-based ID 229898，属于 wheel_FL patch，顶点均值约 (1.7497372,0.9311637,0.3192598)m；24 个低行列式单元的编号、坐标界及所有坏集合均保留。

预设 maxGlobalCells=62500 为保守细化目标，工具在68000、87155等数量后打印 reached limit 62500 并停止部分细化；没有触发50万观察停止线。最终各级单元为 level0=11213、level1=3072、level2=13208、level3=43966，**没有达到轮部目标 level4**。因此本次结果不能描述为已达到25mm轮部解析度。

离线读取归档边界还确认 body 与 FL/FR/RL/RR patch 分别共享90/93/92/96条网格边，而输入组件有约55mm正间隙；这个粗策略没有保住轮罩间隙。地面与每个轮 patch 各共享20条地面网格边，符合该版接地封接意图，但足迹离散形状有明显误差。此诊断失败不等于证明全部网格策略或源几何不可网格化。当前**不允许进入短算例**：先解决间隙保持、表面贴合和三项质量失败，再另立预算复测；不自动启动下一轮。

## 接地处理、几何版本和前置检查

candidate-2 Fastback 原件保持不变：geometryId=`c3be4ec5e1a50b44064f933e5f720a7361e4360c45bff232589b4cb1a3e4afdc`。局部诊断封接取 z=12.5mm 截面、沿同一XY轮廓延伸至域外 z=-25mm，四轮各34个截面节点、足迹面积约0.03949352036772m²。尺度 provenance=assumed，是目标25mm网格的1/2和1倍；不是实测接触斑，不移动轮心/整胎/车身、不覆盖真实基线。

第一次封接 `geometry/` 为33066面，拓扑闭合但实际 surfaceCheck 记录四条自交检测，打印点分别 (1.49241,0.94,0.0125)、(1.49241,-0.78,0.0125)、(-1.30759,0.94,0.0125)、(-1.30759,-0.78,0.0125)。这些是工具检测项/有限打印精度位置，不宣称四个独立物理缺陷，也未把它们判为误报。原件、旧脚本和日志全部保留。

一次局部重剖分：裁切后四边形选较好的最小三角质量对角线；原有平面封接裙矩形用面内中心扇形剖分。封接轮廓、尺寸、车身、上胎原三角不变。新版本 `geometry-seam-v2/`：33338面，16671使用顶点，5闭合/正体积组件，开放/非流形/同向共边/重复/退化均0；OBJ/STL逐三角坐标精确读回一致；实际 OpenFOAM surfaceCheck 无非法三角、闭合、未检出自交。质量最低仍1.33733e-5，最短表面边约36.66µm，原轮罩瘦三角限制保留。

本次用于网格的新 geometryId=`ca718bae3dbc819089fd24e5e857b4d1367d735e54c0137b50b0acd2c44e262a`，configId=`4e45adbb73697239efa34794a9de6140dd1f5dd24ef0acc66aa22a6a09f47ba1`；冻结 run SHA=`217641c565b493ed51c19b85b4c572db82ad41db68988e9efb701b44f6a89963`。

静态组件检查利用 BODY-GEOMETRY-006 完整距离/包含原件及坐标不变性：裁切后保留部分为旧面的子集，新增裙/底盖都在z<=.0125，原车身z>=.25，新增部分距车身至少.2375m；原最小间隙见证点在未变的上部；四轮的实际全表面AABB互相严格分离（此时AABB分离本身为充分条件，未把重叠AABB当曲面相交）。因此接地封接没有引入组件碰撞。仍是有限精度/条件性实体推理，不是精确CAD或运动认证。

## 事前预算、环境、命令和失败原件

实际已有 OpenFOAM2606 `_481094f-20260618`，包版本2606.0~rc2-1未变，WSL Ubuntu-24.04现有环境。使用正式逐次受审的执行路径，未装工具/切版本、改服务/权限/安全/网络或杀其他进程。只读准备时第一个预期字典路径不存在、第二次 find 指定的 tutorials 目录不存在，均退出1且保留记录；实际字典从已安装 etc/caseDicts 找到并封存。没有把目录名当版本或把准备失败隐藏成成功。

网格前 MemAvailable=31806724KiB（原始快照），运行前另保存实时内存/磁盘。冻结预算单进程OMP1、6GiB虚拟内存、600s总墙钟、CPU600s/子进程、64MiB日志、单文件1GiB、50万观察单元停止线；仅可终止自建进程组。本次未触发任何资源停止。域[-12,8]×[-4,4]×[0,4.8]m；背景50×20×12；静止壁面意图明确，未写U/p/k/omega假场。没有Aref/rho/nu/Q则保持null。

在已加载安装环境的同一子进程中，实际运行归档脚本：

```text
/usr/bin/python3 /mnt/d/数字汽车/tools/body_geometry/run_fixed_ground_mesh.py /mnt/d/数字汽车/car-data/body-refinement/diagnostics/fastback-fixed-ground-mesh-1
blockMesh -case <本次独占scratch>/case
snappyHexMesh -case <本次独占scratch>/case -overwrite
checkMesh -case <本次独占scratch>/case -allGeometry -allTopology -meshQuality
```

完整argv、原生资源原件和退出码见native-run；三个原生工具0，语义runner退出6，native-launch-exit.txt=6，宿主工具会话退出1，均保留不同层语义。没有因原生0放行。runner原始lastValidState字符串`snapped_mesh_written_pending_checkMesh`仅指已写出的阶段产物，**不是合格网格**；最终质量失败以result.json和本报告为准。最后合格输入为geometry-seam-v2表面，最后生成体网格为失败网格；背景网格也没有被单独checkMesh认证。

Python针对性回归19/19（含新增4个解析裁切/共边/面积测试），git diff --check退出0。没有C++改动，本轮未跑CTest、不继承历史CTest作为本轮证据。流场、六分量、残差、收敛、实验匹配均not_run，完整实体/运动/跨家族复核仍未关闭。

## 归档与复现边界

精确目录 `D:\数字汽车\car-data\body-refinement\diagnostics\fastback-fixed-ground-mesh-1\`：两版几何/配置/manifest、第一次失败与第二次通过的实际表面原件、冻结case、原生完整失败case、背景polyMesh、全部日志/资源/退出码/坏集合、quality-summary及脚本源码。失败与成功的表面阶段分目录，整体状态为failed_mesh_quality，不入maps目录。

native-run封存49个文件/25758469字节，经SHA/字节全部读回核验；根目录最终清单另含全部前置/源件/报告。复现应在**新诊断目录**复制frozen-case及frozen-run.json，使用同一安装环境调用runner；runner拒绝已存在native-run，防止覆盖/无声重算。本轮没有执行复现或第二次网格。源件/脚本和详细复现说明随目录保存。
