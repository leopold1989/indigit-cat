# CFD 工具链与旧接口审计

审计时间：2026-10-30 UTC。范围：只读 `D:\数字汽车` 与 `C:\Users\94720\Documents\Codex\2026-10-29\task-2\cda-teaching-20261030`；仅在本 `cfd-evidence` 目录记录证据。未实现应用、未运行 case 求解、未安装软件、未修改 WSL/系统配置、未调用外部模型服务。本报告是 GPT 家族的工程审计，**未经跨家族独立复核，不是最终科学门**。

## 结论

1. **真实 OpenFOAM 程序存在，而且当前可装载执行帮助命令。** 本机为 WSL2 Ubuntu-24.04、OpenCFD v2606，准确 Debian 包身份为 `2606.0~rc2-1`，不是从目录名推断的正式最终版。`blockMesh/checkMesh/icoFoam/simpleFoam/postProcess -help` 本轮均退出 0。
2. **现有受控 CFD 任务服务当前不能启动计算。** 现有只读 runtime probe 实测 `blocked / exitCode=3`：UID 1000 的 `/sys/fs/cgroup/non-systemd` 不具备可写 CPU/内存委派。读到 CPU/内存/磁盘数值不等于每任务硬限制、受控清理与持久化已成立。未绕过护栏运行求解器；现存配置提案仍写明 `RuntimeEnabled=false / NOT EXECUTION READY / NOT APPLY READY`。
3. **可立即复用的是已存在的离线数据消费合同。** DrivAer 四份原件当前 SHA256 均匹配冻结值；现成 `mean-flow-2d-1` 包通过现有 JS 的解析、采样和有界示踪实跑。它是二维实测平均尾流参考，不是通用车身 CFD，也不能施加整车气动力。
4. **不存在已证明的“通用车体 → 三维 CFD → 科学验证 → 自动筛选”闭环。** 旧 `aeromap-1` 只有 assumed 示例；旧 REQ-033 三维结果摘要来自另一台 Ubuntu-22.04/v1912 机器，网格检查失败；新六分量导入器又是受限三维稳态格式。不能把三维烟雾、解析阻力、历史 cavity 或软件测试改称真实车辆 CFD。

## 本轮实测与证据

| 项目 | 本轮观察 | 原件 |
|---|---|---|
| WSL | 3.0.1.0；Windows 10.0.26200.9550；仅注册 Ubuntu-24.04，WSL2；探测前 stopped，探测会启动该发行版 | `runtime-current.json`、其 `.raw/wsl-*.stdout.bin` |
| Linux | `6.18.40.1-microsoft-standard-WSL2`，UID 1000，Python 3.12.3，隔离标准库 helper | `runtime-current.json.raw/linux-probe.stdout.bin` |
| OpenFOAM | `/usr/lib/openfoam/openfoam2606`；分支 v2606；api=2606、patch=0；build=`_481094f-20260618`；五个已安装包均 `2606.0~rc2-1`；tutorials 包未安装 | `runtime-current.json` 的 packageProbe/apiInfo/buildInfo |
| 原生装载 | 五个程序 `-help` 都 exit 0；使用固定绝对程序路径、显式库路径，未 source 用户 shell；这是帮助命令执行，不是 PDE 计算 | `openfoam-help-current.json`、`help-probe.stdin.py` |
| 运行护栏 | `/sys/fs/cgroup/non-systemd` 的 cpu/memory 控件不可写；cpu.max=`max 100000`、memory.max=`max`；委派未成立 | `runtime-current.json` 的 cgroup/blockers |
| 当前资源快照 | Linux 16 逻辑 CPU；MemTotal 33,615,851,520 B；MemAvailable 32,558,608,384 B；`/var/tmp` 文件系统报告 free=1,021,914,783,744 B | 同上 resources；不是任务预留，也未核 NTFS 实际物理可分配容量 |
| 数据完整性 | 四份 DrivAer 原件大小/SHA256 与固定清单一致 | `drivaer-current-hashes.json` |
| 真实包消费 | Node v24.20.0 + 原有 `smoke_flow.js`；validatePackage/sample/advance exit 0 | `mean-flow-current-validation.json` |
| 源码身份 | 两个只读源树的关键文件 SHA256 已记录；相关 CFD 导入器/JS 相同；Git HEAD 未取得 | `source-identity.json` |

运行探测实际为现有 `tools/cfd/probe-runtime.ps1`，本次宿主 PowerShell 7.6.5；没有据此证明 Windows PowerShell 5.1 wrapper 全量兼容。原脚本回执记录 exitCode=3，外层执行工具报告进程 exit 1；判断采用脚本回执及原始进程记录，不将其写成运行就绪。

普通沙箱中的 WSL 列表此前被父线程遇到 `Wsl/E_ACCESSDENIED`；本轮通过正常 `require_escalated` 执行只读列表、现有 probe 与帮助命令，均获准。未发生自动审批拒绝。`git -C <两源树> rev-parse HEAD` 在普通沙箱中均返回 `Permission denied`；没有为此绕权限或改仓库，源文件哈希足以绑定本次读审，提交身份保留未知。

## 旧接口可复用程度

### A. 已验证可读：二维实测平均流

源文件：`D:/数字汽车/external-cfd/drivaer/review/flow/flow.json`，2,305,784 B，SHA256 `03cae550724dc71b5e49c25043e0a1dc5dc10e68858d1dda01f4e66f71679de0`。

- schema=`mean-flow-2d-1`；frame=`source_xz`，源 X 向下游、Z 向上；`y_m=0`；位置 m、速度 m/s；索引 `iz*nx+ix`，x-fast。
- 精确顶层字段：`schema,source,scientificState,map_eligible,frame,units,y_m,x,z,u,w,valid`。原 JS 只接收登记来源/固定字段，不能当作任意 CFD JSON 解析器。
- 435×265=115,275 点，69,093 有效点，46,182 无效点；无效 u/w 为 null，必须保留 mask，不补零、不填洞。范围 X=[0.24447,0.94641] m、Z=[0.00327,0.43026] m。
- `tools/cfd/smoke_flow.js` 现成函数：`validatePackage(value)` → 不可变 field；`sample(field,x,z)` → `{u,w}` 或 null；`advance(field,{x,z},dt)` → `{point,elapsed,reason,path}`。四角有效才插值，遇遮罩或域外终止；RK2 示踪不是瞬时实测录像。
- 最小 Three.js 接口：用户选择本地 JSON → 同一 validator → 单独的源坐标二维切面/参考窗口。保留来源、单位、遮罩、示踪时间和 `unvalidated/map_eligible=false`；不能补第三速度分量、复制到多个横截面冒充三维、按通用车体缩放后称几何匹配，或由此推算 Cd/Cl/下压力。
- 来源为 Varney/Passmore/Wittmeier/Kuthada，DOI `10.17028/rd.lboro.12881213.v1;file=24605960`；原研究为 25% DrivAer、固定地面、40 m/s 的相应工况。许可 CC-BY-NC-4.0；只读本地消费可复用，真实原始及派生包不要自动提交、上传或纳入商业发布。
- 已检查的新工作树还有 `adapters/flow/mean_flow_import.hpp/.cpp`，附加 `sourceBytesVerified/bodyIdentity/packageHash` 和逐点 `timesS` 等身份。JSON 中声明 source hash 不等于当前原 DAT 验真；本轮原 DAT 已另算哈希，但完整发布 ZIP 仍未验真。

### B. 可移植旧合同，但没有真实通用车图：aeromap-1

位置：`adapters/aero/README.md`、`aero_import.cpp`、`include/vehicle/aero.hpp`。文本格式为 key=value 头加 `[table]` CSV；不是上面二维流场格式，也不是新六轴 JSON 图。

最低必须保留：schema、严格 SI 单位、坐标系、CG/力矩参考点、参考面积 A、参考长度 L、三轴 speed/beta/ride-height、有效域、pitch/roll 有效域、六个有符号系数 `Cx,Cy,Cz,CMx,CMy,CMz`、来源类别/引用/质量证据引用和原字节哈希。

车体系为 X前/Y左/Z上；`v_rel` 为车相对空气，`U=|v_rel|`、`beta=atan2(v_rel.y,v_rel.x)`；`q=0.5*rho*U²`，`F=q*A*C`，`M_ref=q*A*L*CM`，`M_CG=M_ref+r_ref×F`。此有符号 Cx 不能未经方向转换直接当 OpenFOAM 正阻力 Cd；SAE 坐标须显式变换。每个查表轴至少两个严格递增节点，完整无重复矩形网格，三线性插值。科研模式越界拒绝；探索模式夹紧并显示逐轴警告。来源身份与科学状态分开。

旧平面消费者只支持 Fx/Fy/CG Mz：整个图 `Cz/CMx/CMy` 必须精确 0，姿态域为 [0,0]，且参考点移动不得引入不支持的 roll/pitch 力矩。不能删掉真实非零六分量来凑兼容；不能将图载荷与已有解析阻力重复相加。`assumed-planar.aeromap` 是手写软件夹具，不是任何车辆数据。本轮没有执行 C++ 导入器，只有读审，不能标为新 Three.js 导入已验证。

### C. 现有真实三维输出导入器：仅候选复用，尚无端到端证明

`tools/cfd/result_import.py` 的 CLI 是：

```text
<固定Python> -B -m tools.cfd.result_import --job <绝对cfd-job-2.json> --output <全新绝对目录>
```

它要求冻结的 `cfd-job-2`、一个 `result_import_declaration` 六分量证据记录、原始 mesh points/faces/owner/neighbour/boundary、p/U/wallShearStress、force.dat/moment.dat、controlDict 与引用/归一化元数据。只支持 OpenCFD-v2606 未压缩 ASCII、三维稳态末快照、平面凸面、显式 patch、laminar 或 kOmegaSST。64 MiB/文件、256 MiB 总量、200000 labels/elements 为当前解析上限；forces 要求 writePrecision>=17。明确拒绝二维 empty/wedge、瞬态、p_rgh/Cp 重建、缺切应力、缺表面覆盖；不求解、不自动补值。

`quality.py` 要求已批准的质量 profile；`PROPOSED_UNFROZEN` 不能准入真实数据。`build_aeromap.py` 构建的是六轴 `U,beta,h,theta,phi,alpha` 完整格点 JSON（上限4096节点），不是旧 aeromap-1 的三轴文本；每节点绑定 result/quality/profile SHA256，不能填缺点、事后选择门槛或自动科学放行。即使工程 eligible，科学状态仍 unvalidated。新 Three.js 本轮不应把这些文件的存在称为已接入服务。

## 最小真实求解路线与成本

**当前允许并已完成的执行级别是 read-only/help-only。** 下面为后续受控运行建立后的候选，不是现在绕过 job 阻塞的替代执行方式。

1. **PDE 通路冒烟：** 仓库自带官方 tag 的 `tools/cfd/cases/icoFoam-cavity`。字典实读为 20×20×1=400 单元、empty 前后面、endTime=0.5 s、deltaT=0.005 s（100步）、每20步写盘。可复用的原生命令选项已在当前 `-help` 核实：`blockMesh -case <owned-case>` → `checkMesh -case <owned-case>` → `icoFoam -case <owned-case>`。应先在全新私有输出路径复制 case，绑定全部输入哈希、实际资源限制/取消/清理/日志，再显式运行；本轮不创建或执行该 case。
2. cavity 是二维瞬态不可压真实 CFD，只能验证求解及字段输出通路，不能验证汽车气动或双车尾流。**它不能进入现有仅三维稳态的 result_import。** 如果后续展示 cavity，需要独立明确命名的诊断查看合同；不能伪装六分量汽车图。`foamToVTK` 未在本轮探测，不能列为已验证必需工具。
3. **汽车外流最小候选：** 受控 runtime、当前 v2606 版本适配证据及可批准质量 profile 完成后，先一个原创三维静止几何/单工况，保留原始流场、压力/切应力、每车 patch 与六分量载荷；再做网格/迭代检查。双车和轨迹需要更大工况空间及尾流历史，不能从两份独立单车阻力图相加获得。
4. **旧三维生成器不能直接启动：** `tools/simulation_data/runtime.json` 固定 Ubuntu-22.04 与 OpenFOAM1912，本机没有该已注册发行版。历史 `C-aerodynamics` 来自 `C:/Users/leiwu/...`，18例、合计966780单元记录/18000载荷行、约530MB只是历史参考；末两级网格差最大7.07%，未过原2%门，部分残差不支持稳态收敛。当前 D: 仅见摘要/清单，没有其完整原始包；不能拿这些摘要冒充已验证车图。
5. **成本仅给有依据边界：** 本轮 help 每个约0.05–2.65 s，非求解耗时。历史 cavity 日志记 blockMesh1.54 s/icoFoam2.9 s/checkMesh2.18 s，属于2026-10-11旧WSL，不承诺本轮耗时；旧 v1912 单例30.87 s/峰值118436 KiB亦属另一机器。400单元/100步是低成本通路测试候选；真实三维成本必须由新 case 的单核计时、峰值内存和写盘字节实测，不能据低阶模型推断。旧服务预算上限为并发1、workers<=6、默认单rank/单线程、内存32GiB、输出50GiB、执行块7200s、solver1800s、日志64MiB；这是上限，不是最低空闲量或自动启动授权。

当前可复用的帮助命令环境已完整保存在 `openfoam-help-current.json`：固定平台目录 `platforms/linux64GccDPInt32Opt`，`WM_PROJECT_DIR`、`FOAM_ETC`、`LD_LIBRARY_PATH=<platform>/lib:<platform>/lib/dummy`，无需执行用户 bashrc。该环境只证明这五个帮助命令可用，不代替真实 case 环境测试或资源守卫。

## 真实世界因素：优先级与数据来源

以下排序针对“原创通用车体、双车/轨迹/风洞、生成→验证→筛选”，是工程建议；每个未实测输入必须标 estimated 或 assumed，缺失保持缺失。不能把纯气动覆盖写成整车精度。

| 优先级 | 因素 | 首选数据来源/处理 |
|---|---|---|
| P0 | 几何尺度、车高/宽/长、离地间隙、底盘/车轮/镜面、两车几何与位置身份 | 自有原创参数模型及实测尺寸；保存 geometry hash。公开 DrivAer 仅用于匹配其配置的基准；不下载厂家 CAD |
| P0 | 相对来流速度/方向、侧偏角、rho/nu、参考面积、力矩中心、坐标与符号 | 工况测量/环境数据、模型显式输入；按 OpenFOAM forceCoeffs 归一化保存，不从渲染外观猜参数 |
| P0 | 移动地面、轮胎转动、无滑移壁面、近壁分辨率与湍流模型 | 测试台边界记录、车速/轮半径与实际 case 字典；转动轮胎/移动地面和固定地面基准必须分开 |
| P0 | 网格质量/细化、迭代及目标载荷稳定性、质量守恒、远场/阻塞比、压力单位 | checkMesh、残差、质量通量、六载荷历史和三层网格；p 为 kinematic 时不能直接标 Pa；原2%网格门不改 |
| P0（双车任务） | 车距、横向错位、相对速度、遮挡/尾流相互作用 | 两车时序姿态/位置、独立 patch 分组及匹配双车实验。不得把两份孤立单车结果叠加称双车 CFD |
| P1 | 转弯/变道/横风阵风、升沉/俯仰/侧倾、非定常尾流和统计窗口 | 轨迹/IMU/风测数据，瞬态边界与时间步/统计收敛；当前仅稳态导入器不覆盖 |
| P1 | 轮胎法向载荷、附着/滑移、路面起伏、质量/惯量及悬架 | 称重/惯量试验、独立轮胎与悬架试验；现有旧平面 AeroMap 无垂向气动力到轮荷反馈，不能假称闭环 |
| P1/P2 | 冷却通风、细小外形、轮胎花纹/形变、粗糙度 | 匹配实验/制造或材料规格；重要性由目标工况决定，缺参不要自动精细化 |
| P2 | 热浮力、雨水/污染物、多相、强可压缩等扩展 | 专项环境与材料试验、适用多物理模型；没有需求/数据时明确未建模 |

原始参考：

- [OpenCFD v2606 icoFoam](https://doc.openfoam.com/2606/tools/processing/solvers/rtm/incompressible/icoFoam)：瞬态不可压、PISO、U[m/s]、运动压力p[m²/s²]。
- [OpenCFD v2606 forceCoeffs](https://doc.openfoam.com/2606/tools/post-processing/function-objects/forces/forceCoeffs) 与 [原始源码](https://api.openfoam.com/2606/forceCoeffs_8C_source.html)：q、Aref/Lref、dragDir/liftDir及力矩中心。资料代理经官方搜索索引核对，部分直开403；精确本机兼容性仍须由本地版本和原始输出证明。
- [TUM DrivAer](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/)、[几何配置](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/geometry/)、[下载条件](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/download/)：不同顶部/底盘/轮胎等配置；公开基准不能直接迁移到任意车，官方CAD下载需注册，本轮未下载。
- [NASA 迭代收敛](https://www.grc.nasa.gov/www/wind/valid/tutorial/iterconv.html)、[网格收敛](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)、[验证边界](https://www.grc.nasa.gov/www/wind/valid/tutorial/valassess.html)：软件执行、数值验证、与独立实验的一致性应分开；校准集不能兼作验证集。
- [本地实测原件的出版来源](https://ndownloader.figshare.com/files/24605960)：以当前原件哈希和许可约束引用，不自动下载/上传。

## 给实现者的最小状态与筛选约束

建议界面显式区分 `assumed_analytic`（原创低阶/教学模型）、`measured_mean_2d`（上述独立二维参考）、`cfd_result_import`（未来通过格式完整性检查的求解结果）与 `cfd_job_blocked`（当前真实运行状态）。这是实现建议，不是已落盘的新中央 schema。

每次生成/导入保存 runId、模型类型/版本、geometry/config/input hashes、时间/坐标/单位、source/provenance、所用工况域与验证结论。流程“生成→验证→筛选”中的 validation 必须分成输入/格式、软件执行、数值收敛、独立参考比较四项。筛选可在同一模型/匹配工况内比较明确目标；未知或失败不得被填0或当最佳结果，模型种类不同不得混排名为现实性能。参考数据与校准数据必须分离。

当前 blocker 是受控 runtime 的 CPU/内存委派、存储/终止/持久化及真实版本输出适配证明尚缺；并非本轮工具审批拒绝。配置提案自己列有未实现依赖，不能简化成“只待用户点击批准”。本轮已完成安装身份核对、帮助执行、旧接口审计和离线数据完整性/JS消费核验；真实求解、三维车体接入、科学精度及独立把关均未执行。
