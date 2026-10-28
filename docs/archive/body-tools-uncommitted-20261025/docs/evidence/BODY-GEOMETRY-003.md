# OpenFOAM已有环境实测与候选表面追加检查

2026-10-25；承接BODY-REFINEMENT-002、BODY-ENVIRONMENT-001。用户授权直接操作现有WSL及本车体范围内有限检查；所有WSL命令均通过exec_command的正式require_escalated逐次审查，未设置prefix_rule。没有管理员/UAC、账户/服务/安全/网络变更、安装/卸载/重置、无关进程终止或CFD新重任务。

## 环境事实

已实际运行Ubuntu-24.04（24.04.5 LTS），内核6.18.40.1-microsoft-standard-WSL2。OpenFOAM现有路径 `/usr/lib/openfoam/openfoam2606`，包元数据 `2606.0~rc2-1`，实际二进制帮助为OpenFOAM-2606 / Build `_481094f-20260618`，linux64GccDPInt32Opt，scalar64/label32。

simpleFoam、pimpleFoam、blockMesh、snappyHexMesh、checkMesh、surfaceCheck六项-help和动态库依赖检查通过；source安装环境退出0。foamVersion、foamRun未在该非交互环境提供，不是本分支工具自检的硬门，未为此安装或造假。只在当前子进程用FOAM_CONFIG_MODE=o加载安装自带配置，不读取用户.profile/.bashrc，不持久改PATH。

WSL可见16逻辑CPU、约31.3GiB内存；available32553467904 bytes。根文件系统可用1021942652928 bytes，D盘挂载675844841472 bytes。环境恢复仅指**经审批的逐命令路径和工具基本执行能力**，不是默认沙箱权限改变、完整任务服务配置完成或CFD科学通过。

## 输入、预算与实际检查

仅使用阶段二release的未修改surface-candidate.stl，核对manifest SHA256后复制到自有临时目录；没有覆盖原件。实际命令为 `surfaceCheck -checkSelfIntersection`，每份60s墙钟、60s CPU、4GiB虚拟内存，OMP_NUM_THREADS=1；GNU coreutils9.4-3ubuntu6.3 / time1.9-0.2build1。原日志/退出码/资源回执在：

`experiments/body-refinement-req043/environment-recovery-20261025/surface-check-2606/`

| profile | 三角面 | 闭合/每边两面 | 不连通组件 / 法向连贯区 | 工具检出自交 | 最低三角质量（面号） | 墙钟 | 峰值RSS KiB |
|---|---:|---|---|---:|---|---:|---:|
| coupe | 41500 | 是 | 5 / 5 | 0 | 6.38057e-13（36955） | 1.27s | 40812 |
| fastback | 41178 | 是 | 5 / 5 | 0 | 2.80606e-11（36764） | .32s | 40844 |
| track | 41118 | 是 | 5 / 5 | **5** | 2.00310e-11（36800） | .31s | 40932 |

工具原文：三份均“Surface has no illegal triangles”“Surface is closed. All edges connected to two faces.”；Coupe/Fastback“Surface is not self-intersecting”，Track“Surface is self-intersecting at 5 locations”。三份**退出码均0**；所以退出0绝不代替自交/质量判定。

质量指标equilateral=1/collapsed=0；极低值和Coupe的badFaces导出说明有严重瘦长面需定位。本报告不追认新的冻结阈值，不把未批准profile当科学门。5个连贯法向区与5个物理组件相对应，不能只凭“More than one normal orientation”文本断言同一车身内部方向错，也不能据此证明每组件绝对朝外或没有包含关系。

## 对阶段二结论的影响

阶段二Python检查只覆盖不共享顶点的有限精度边界对，并明确标为not_checked_complete；本次不同工具给出Track新增自交证据。旧Library包仍保留为当时有限检查记录，**不得再将其中“有限检查未检出交叉”扩大为Track几何有效或可求解**。本报告不静默重写旧报告、配置、manifest或已上传版本。

当前停止在几何检查边界：不生成体网格，不运行simpleFoam/pimpleFoam短算例，不制作气动系数、残差、收敛或六分量。solverReady=false、mapEligible=false、scientificState=unvalidated，完整实体/共享顶点重叠/包含/运动和轮地接触方案仍未独立关闭。

## 定位资料与下一步

初次检查在 `/tmp/vehicle-body-surface-20261025-ygmFwN` 生成分区及自交定位文件；后续归档时该临时目录不可用。原日志、质量面号和资源回执已持久保存，不声称临时.obj已经归档，也未广搜其他目录。随后只对同一Track输入补一次60s/4GiB定位检查，要求在**同一调用内**将定位文件保存项目目录；其独立回执在track-localization-2606，不覆盖首轮结果。不重新检查Coupe/Fastback，不改变输入以追求通过。

下一阶段先定位Track工具报告的自交及三配置的瘦长面，按母曲面约束重新离散/连接并建立新候选身份，保持显示基线和旧版本；再以相同检查复核，不能删细节或放宽容差“消警”。随后才讨论体网格接触处理、参考量/边界条件和有界短算例。独立模型家族两关及实车/风洞实验均未关闭。

结构化表面摘要：`environment-recovery-20261025/openfoam-surface-summary.json`；原生工具自检：`approved-openfoam-file-probe.json`；完整正式请求和程序失败历史均保留于同一证据根。没有提交、推送或更换安装版本。

后续记录：用户授权的局部修复已另立sealed-candidate-2，见BODY-GEOMETRY-004-DIAGNOSIS与BODY-GEOMETRY-005-REPAIR；本页的candidate-1失败数据保持原样，不追写为新版本通过。
