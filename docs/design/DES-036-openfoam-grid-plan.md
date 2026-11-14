# DES-036 附录：OpenFOAM 离线三网格收敛计划

Issue #28；**计划，完整 CFD `NOT_RUN`，科学验收 `EXCLUDED`**。本计划按 [DES-036](DES-036.md) 的工程接口封装结果。Linux 环境、最终几何和真实适用质量 profile 未就绪；以下命令是未来审核后的离线入口，不是产品 job 服务的执行证据。

## 1. 工况、网格与运行前冻结

1. **首批只选一个 anchor。** 优先选择经许可、逐部件与风洞同一配置的 Loughborough Fastback，用 [来源清单](DES-036-drivaer-sources.md) 的 v1 名义零偏航、25% 缩比、40 m/s、固定地面/轮、发动机舱与多孔散热器。实验截面、支撑、入口边界层、参考量、实际偏航、物性及天平矩点须核对。当前无可用匹配几何/矩点证据，track 为 **BLOCKED**；不下载 TUM 或厂家 CAD，不用 DrivAerNet++ 的移动地面或原创方盒冒充实验。若另批原创几何为数值 pilot，需另登记几何/工况及 hash，来源参数按实标注，且没有同几何实验就只报告数值／工程诊断。
2. **锁住非网格变量。** 冻结几何/表面补片与支撑覆盖、固定 Q/坐标/参考面积长度、来流均匀性与湍流入口、地板/轮/冷却和孔隙模型、域/阻塞处理、rho/nu/Re、姿态、稳态 RANS k-omega SST 与壁面处理、初始场、离散格式、线性求解器、松弛、SIMPLE 残差诊断及统计窗。保存共同工况 manifest、各网格字典/几何/字段 SHA-256；只允许预登记的网格相关字典差异，不能把不同物理设置的三例称为同工况。
3. **三级同族。** 规划 background 与近车、底部、尾迹等主要区域按长度比约 1.5 缩小：`h_c : h_m : h_f = 1 : 2/3 : 4/9`，同物理体域的目标单元数比 `1 : 3.375 : 11.390625`。预算示例为 80,000 / 270,000 / 911,250 单元（**规划占位**，不是实测或门槛）；在求解前用实际网格、局部尺寸和资源估算冻结最终目标，不能用占位数冒充已达细化。优先保持同一背景拓扑/分区和棱柱层策略；相同曲面/特征与细化盒边界，递减壁面切向间距和首层厚度，保持同一物理壁层覆盖与壁面处理适用区。记录层数、首层/总厚度、增长率、实际层覆盖、局部尺寸和 y+ 分布；若细化跨越壁面模型有效区，整组三网格判为不可比。报告实测 `N_c/N_m/N_f`、流体域体积、`h_i=(V_i/N_i)^(1/3)`、实际相邻 r、局部细化表、拓扑/网格质量及域边界形状一致性；N 或有效 h 不足以证明同族。
4. **审批边界。** 执行前取得适用审批并固定 profile/hash、预算、数据用途、对照与独立 holdout 划分。未审批时留在 `QualityProfileUnapproved`，规模、门槛和统计幅度均不能事后调参。稳态尾流若表现为明显非定常，停止该稳态验证；未来非定常/时间步研究另立方法和审批，不换求解器救本批。

## 2. 固定 Linux 环境和命令顺序

候选为已登记的 **Ubuntu 22.04 amd64，OpenCFD v1912 patch 200626，Ubuntu jammy/universe 的 `openfoam` / `libopenfoam=1912.200626-1`**，依赖身份按 [runtime.json](../../tools/simulation_data/runtime.json) 和 [ENVIRONMENT §8](../ENVIRONMENT.md)。那里记录的是历史 WSL 原创方盒烟测；本次在 Mac PATH 与已知路径未找到此 runtime，不安装、不切换发行版。GPL 授权适用于软件；参考 [OpenCFD v1912 发布说明](https://www.openfoam.com/news/main-news/openfoam-v1912)、[Ubuntu 固定包](https://packages.ubuntu.com/jammy/openfoam)、[同版源树](https://sources.debian.org/src/openfoam/1912.200626-1/)。新版本官方 [snappyHexMesh](https://doc.openfoam.com/2606/tools/pre-processing/mesh/generation/snappyhexmesh/)、[forces](https://doc.openfoam.com/2312/tools/post-processing/function-objects/forces/forces/)、[residuals](https://doc.openfoam.com/2306/tools/processing/numerics/solvers/residuals/) 与 [surfaceFieldValue](https://api.openfoam.com/2406/classFoam_1_1functionObjects_1_1fieldValues_1_1surfaceFieldValue.html) 说明方法；不以其参数、输出列或插件名证明 1912 兼容。精确包的 `-help`、列头和小夹具实测是启动前置。

以下为未来 **受控 Linux 离线工作区** Bash 预检；环境未就绪即停止，不隐式安装或调用其他运行时。先将确切 apt 来源、依赖闭包及两个 .deb 哈希与 runtime.json 核对；允许的安装入口仅见 ENVIRONMENT，本文不运行它。

```bash
set -eu
. /etc/os-release
test "$ID:$VERSION_ID:$(dpkg --print-architecture)" = ubuntu:22.04:amd64
for pkg in openfoam libopenfoam; do
  test "$(dpkg-query -W -f='${Version}' "$pkg")" = 1912.200626-1
done
export WM_PROJECT_DIR=/usr/share/openfoam FOAM_ETC=/usr/share/openfoam/etc
export WM_PROJECT_VERSION=v1912 OMP_NUM_THREADS=1 LC_ALL=C
for tool in blockMesh snappyHexMesh surfaceFeatureExtract checkMesh simpleFoam; do
  test -x "/usr/bin/$tool"
  sha256sum "/usr/bin/$tool"
  "/usr/bin/$tool" -help
done
```

按预登记的 `$case_dir`，每例使用一个独占绝对路径；目录是新建的字典/初始场输入目录，无旧结果。下面列待审批 runner 的 **argv 序列**，不作为提权脚本或手工绕过资源约束的运行指引。每步分别捕获 argv、cwd、版本、时间、stdout/stderr 和退出码。只有上一阶段通过并保存质量报告才进下一步；不同网格不复用求解结果作初始化。

```bash
/usr/bin/blockMesh -case "$case_dir"
/usr/bin/surfaceFeatureExtract -case "$case_dir"    # 仅预登记了曲面特征提取时
/usr/bin/snappyHexMesh -case "$case_dir" -overwrite # 仅经许可曲面路径；解析方盒只走 blockMesh
/usr/bin/checkMesh -case "$case_dir" -allTopology -allGeometry
/usr/bin/simpleFoam -case "$case_dir"
```

在 1912 前置烟测中核对上述选项、库、补片和文件输出，任一不符停止，不猜替代命令。冻结的 `controlDict` 用 `forces`（源坐标、唯一表面集合、`CofR=Q_source`、不可压 `rho rhoInf`/显式 rho、p 维度和 pRef），每外迭代记录压力/黏性/多孔各项与总 N、N·m。用每个开放补片的 `surfaceFieldValue` 对 `phi` 做方向明确的 sum；若存在同一补片局部回流，需要按面对同一外法向的正负通量分开求和，验证总入流质量分母，不能拿 patch 净值冒充总入流。先用可控样本验证量纲、总分项与符号；写出逐外迭代原始求解日志，能归组 p/Ux/Uy/Uz/k/omega 的所有 initial residual，不能将 solverInfo 的单个摘要当作完整历史。冻结时关闭提前结束逻辑和运行时改字典；留最终场 p/U、壁面剪应力、网格和原始历史，验证本版导出路径和格式后才按身份与哈希封存。正式准入仍须闭合 [DES-026 §12](DES-026.md) 的原件字段。

`tools/simulation_data` 的现有 1000 次生成/采集与末 100 窗无法取得拟议的 2000 次/固定 200 窗证据，且已有方盒参数不代表参考几何。现有 `tools.cfd.job` live 能力和资源守卫仍阻塞（[工具现状](../../tools/cfd/README.md)）；正式服务不可用，本计划不更改它。上述 argv 只用于未来独立、经审核的有守卫离线运行；资源限制、所有权清理和确定失败未验证前，实际执行 **NOT_RUN**。

## 3. 质量顺序、2% 判定与诊断

| 顺序 | 要记录 / 决定 |
|---|---|
| 输入与网格 | 源权属、匹配工况、几何/字典/网格身份齐全；checkMesh 成功且正体积、拓扑、表面/补片完整；记录最差及分布的 nonorthogonality、skewness、aspect ratio、层质量与 y+，并按适用已批范围检查。仅 `Mesh OK` 或 exit 0 不够。 |
| 每网格外迭代及力窗 | 采用经批准时的 [DES-036 §4](DES-036.md)。现有提案：完整 1..2000 外迭代，首 50 中位基线与末 200 内每场 initial residual 最大值；外迭代内同一场多报取最大。末 200 逐步记录质量通量闭合；将所有分项和总力矩转换至共同 Q/单位，再用 801..1000 / 1601..1800 / 1801..2000 三窗，记录六项均值、末窗 population std 与斜率、检查点漂移、相邻窗漂移、N/N·m 原差。小 final residual 或小均值不替代。历史缺失/截断/非有限、质量失衡或载荷仍漂移 → `IterationNotEstablished`，不得报 grid PASS。 |
| 网格门 | [ACC §4](../ACCEPTANCE_CONDITIONS.md) 原文冻结“三级网格、关键系数末两级差 ≤ 2%”。六项逐项 AND、`max(abs(C_f),S_C)` 的比较规则及近零尺度仍为与 DES-036 §4/5 一起待批的实施定义。无适用定义或任一分量缺失 → 不得判通过；按已批准定义，关键项有一项超过 2% → FAIL，恰为 2% 满足该数值界。每项列 C_c/C_m/C_f、两对差、末两档误差和最大项，在一致 Q/A/L/rho/U 下同时列末差的 N/N·m。DES-036 原 C 摘要最大约 7.07%，历史失败不借本计划重判。 |
| 阶数 | 对合格且同族的三档，仅当有数值可分辨的同号相邻差、近等比已经事前定界且 p 可解为正，才按 DES-036 §5 求 observed p、Richardson 外推、GCI 两个相邻对及渐近一致性诊断（用共同归一化，检查 `GCI_cm/(r^p*GCI_mf)` 与 1 的偏离；分母不可用就不做该诊断）。比值不等且无已验证的广义算法时，或振荡/等值/舍入主导、p≤0/不有限、迭代误差未排除时，报 `order_unavailable` 和具体原因；壁面处理或工况失配先拒绝三档资格。不得取绝对值隐藏异号，强套 log(2)，或凭很小的差称已到渐近区。参考 [NASA 网格收敛方法](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)。外推、GCI 和阶数均为诊断，不能替代 2% 门、覆盖、实验验证。 |

## 4. 参考误差、预算和交接

未来与匹配实测对照时，先将参考与数值都转换到同名 Q、SI、同方向/参考量；按预登记的同一对照汇总口径分别列 `F_sim − F_ref` (N)、`M_sim − M_ref` (N·m)、`C_sim − C_ref` 与绝对差，并按已批准非零分母报告百分比或记 `relative_unavailable`。保留测量不确定度与数值离散/迭代/模型限制，不用 PIV 截面之间的力行或 CFD 推断测量置信区间。压力在匹配测点报告 Cp bias/RMSE；PIV 只在匹配截面、相同实测分量/共同有效掩码报告速度偏差及 RMSE (m/s) 和有效 N/覆盖率，不用无效值或未测分量补零。CFD 对 CFD 仅工程对照，统计窗/采样位置匹配后单列差异。独立参照缺失或状态不匹配时报告 `reference_unavailable`；科学比较绝对/相对容差、独立样本和不确定度方法均待审批，**本次不批准与参考误差门**。

原设计上限为至多 3 批×3 网格，串行 1 核、最多 9 次各网格执行；每例总 wall ≤1800 s（含前后处理，故 solver-seconds 合计≤16,200）、累计日志≤64 MiB/例（令其不超过每日志上限），失败、超时或取消均计，不能自动重试、扩窗、延长或并行。首批 3 例后暂停核对；预算不足、工具不匹配、资源守卫未完成、证据缺失或失败均保留日志和恢复条件，新尝试另批次身份。规划裁剪不能消掉一张网格或降低冻结门。按 DES-026 已有 job2 资源边界登记内存/磁盘/取消与清理，再按计划更严的串行/时间/日志上限执行；这是后续离线审核事项。

合格三级只对应一个工况节点；3 轴完整插值 cell 至少 8 节点/24 次，预算不能填满。将失败网格 ID、适用域、执行/封存状态、六分量窗和比较表、`order_unavailable`、参考差和许可分别归档；小摘要进证据，所有原件、场、网格和日志留获准外部存储，只登记身份/hash。当前记录：CFD/网格/实验比较 **NOT_RUN**，`map_eligible=false`，科学验收 **EXCLUDED**；Task 17 保持部分完成。
