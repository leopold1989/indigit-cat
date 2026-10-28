# 上游阶段重放与单变量对照：REQ-051

2026-10-25；DES-052/053。GPT家族实现与自检，未经独立复核。固定地面、固定车轮及独立接地裙几何沿用 mesh-2，原件不改；无流场、无力系数，solverReady/mapEligible=false。

## 已核实的恢复与执行

第一版本因本轮90s调度预算超时，原生castellation未完成。纯网格累计91.284625665s；617归档文件/1883224721字节和27冻结输入全部重新核对，原PID/进程组已停止。日志20次显式debug写出合计45.22s。该90s不是项目科学/质量验收门。

第二版本保留mesh debug、去除intersection/featureSeeds/attraction辅助写出，所有分支策略一致；阶段上限castellation180s、snap420s，累计纯网格仍1800s。复用已完成共同背景，不复用中断网格。castellation退出0，墙钟150.059318503s；原生最终写到numeric46，515276cells/1664729faces/633875points。检查器曾只查constant而停下，未运行baseline；这是写出位置假设错误，不是原生缺少重启数据。旧原件与错误均保留。

第三版本直接复用该完成结果，不重算上游。逐字节将46/polyMesh完整payload置入独立重启case的constant，核对owner/neighbour、cells/faces/points及cellLevel/pointLevel数量；原numeric历史保留在第二版本。运行用重启case不携带旧numeric目录，避免新snap中间输出与旧面文件混用。headers的location字符串保持，实际复现仍由baseline门证明。来源、文件hash与迁移范围见castellate-on-restart-receipt.json。

## 已完成的pre-snap检查

完整原生checkMesh退出0但正文Failed2：单区域、515276cells；bafflePairs/duplicateAnchors/nonconsecutiveAnchors/conflictPoints/skewFaces均0，body无shared-edge警告；lowDet352、concave25144。原质量门未降低。检查使用字节相同裸副本的最终constant网格，中间时刻没有混为最终字段。

## 进行中的后续项

第三版本baseline snap因重复debug写出达到8GiB，在346.836655063s停止；尚无最终检查和复现结论。第四版本统一三个snap分支为debug0，保留各阶段前后网格，原第三版本中间证据不删。必须保持原mesh-2完整面连接、坐标≤1e-11m、patch及坏集合/原生统计一致，才执行A/B。B只改nFaceSplitInterval，A另建merge-off上游。未完成项仍为not_run，不能用pre-snap缺陷未出现替代最终修复结论。

当前主目录：car-data/body-refinement/diagnostics/fastback-upstream-stage-compare-4。前三版本原件保留；累计计时带入588.180599231s。最终结果、差异、完整日志、各阶段局部连接证据、制品hash和交付回执在完成后补充。

## 中间写出定位（第三版本）

只读扫描保留的64个snap状态，检查完整保存的body face/patch，得到2种body拓扑。最早在numeric29、原生日志“Writing split-faces mesh to time”输出出现9对同顶点集、反向环序的body边界面；此前完整状态未发现。报告保留每对faceID、pointID、米制坐标及所有状态覆盖标记。它们是中间状态检测项，不等同最终旧mesh2的4对缺陷；二者具体对应关系仍须最终/对照证据。部分写出的状态保持not_checked。原始证据在第三版本saved-snapshot-onset.json，交付时附其副本。

## 最终收拢（2026-10-25T16:35:40.453011+00:00）

baseline未通过冻结复现门，A/B按门停止，不能将本轮差异归因给merge或face-split开关。

| 阶段 | cells | baffle对 | containment anchors | 非连续 anchors | 冲突点 | skew faces | lowDet cells | concave cells | Failed checks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|C-on/pre-snap|515276|0|0|0|0|0|352|25144|2|
|baseline|515276|4|79|79|8|14|192|1047|3|
|B/no-face-split|not_run|—|—|—|—|—|—|—|—|
|C-off/pre-snap|not_run|—|—|—|—|—|—|—|—|
|A/no-merge|not_run|—|—|—|—|—|—|—|—|

累计纯网格 767.940818469s（含原超时、已完成上游及8GiB受限snap）；本段完整checkMesh 22.773461539000003s；归档 36.525224313000024s，检查/准备/归档另计。执行状态 stopped_with_evidence；原因 staged baseline did not reproduce frozen mesh2; A/B not run。A=not_run，B=not_run。

baseline门：{"status": "NOT_REPRODUCED_STOP_AB", "passed": false, "checkMesh": {"old": {"cells": 515276, "regions": 1, "bafflePairs": 4, "duplicateAnchors": 79, "nonconsecutiveAnchors": 79, "conflictPoints": 8, "skewFaces": 14, "lowDetCells": 192, "concaveCells": 1045, "failedChecks": 3, "meshOK": false, "bodySharedEdge": true}, "staged": {"cells": 515276, "regions": 1, "bafflePairs": 4, "duplicateAnchors": 79, "nonconsecutiveAnchors": 79, "conflictPoints": 8, "skewFaces": 14, "lowDetCells": 192, "concaveCells": 1047, "failedChecks": 3, "meshOK": false, "bodySharedEdge": true}}, "semanticEquality": {"faces": false, "owner": false, "neighbour": true, "patches": false, "pointCount": true, "pointCoordinatesWithin1e-11m": false}, "maxCorrespondingPointDifference_m": 0.006253246838574215, "sets": {"cellDeterminant": {"old": 192, "staged": 192, "sameIds": true}, "skewFaces": {"old": 14, "staged": 14, "sameIds": false}, "edgeFaces": {"old": 245, "staged": 245, "sameIds": false}, "nonManifoldPoints": {"old": 8, "staged": 8, "sameIds": true}, "concaveCells": {"old": 1045, "staged": 1047, "sameIds": false}, "twoInternalFacesCells": {"old": 40, "staged": 40, "sameIds": true}}, "coordinateEqualityTolerance_m": 1e-11, "scope": "numbering-preserving entire connectivity, coordinates, patches and native diagnostics; no scientific validation"}

下一步先只读定位baseline差异到阶段重启/序列化/缓存，不能放宽复现或checkMesh门。若必须改成单进程monolithic三例，需另行冻结计划；旧167.9s/整例仅作粗估，预计9–15分钟纯网格且有环境/写出不确定性，当前未执行。

软件测试35/35，非科学验收。原mesh-2核心文件前后hash一致；原几何、旧证据未覆盖。完整日志、退出码、单元/面局部证据、全部中间case及SHA清单在主目录；精简交付包按清单另存。未运行流场、未产出Cd/六分量地图，solverReady/mapEligible=false，scientificState=unvalidated，未经独立复核。
