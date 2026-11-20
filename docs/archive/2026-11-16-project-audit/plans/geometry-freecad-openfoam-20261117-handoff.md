# GEOM-01｜当前车身几何的 FreeCAD / OpenFOAM 独立检查

日期：2026-11-17（America/Los_Angeles）。总设计师定义任务和验收，工程师-coder 执行。用户已明确授权将任务发给该会话。本轮目标是判断项目实际车身的身份、几何缺陷和有限网格可行性；不以工具安装或图形可见代替验收。

## 认领与版本前置

- 接收会话：工程师-coder，`01a1e805-7288-7951-91a0-d9a5a63ee384`，host `local`。派工前状态 idle，当前 cwd 是旧 PR49 Hy4 审查工作树，**不能直接在该审查树新增本任务产物**。
- 项目 `project`。先读上级/项目 AGENTS.md、docs/OMO_ROUTING.md、docs/ENVIRONMENT.md、docs/EXTERIOR_DESIGN_IP.md，保护现有 dirty 和其他活动任务。按现有源码与最新 main 查明实际应用/几何使用版本；dirty 几何必须绑定源文件 hash 与 diff，不伪报为纯提交版本。优先复用合适工作树，必要时使用 Codex 的 create_worktree。
- 本任务是 GEOM-01，可与 #39→#40 主链并行：仅读产品几何、独占新证据目录。它不解除 #39 合并/#40 启动条件，也不追查已由用户延期的 Windows CI。
- 复杂 QA 首派 `ccs-xai/grok-4.7 / xhigh`；按用户路由处理真实失败与一次升级，保留实际模型/effort/会话。无 Kimi、无耗时推测回退；作者自测不算独立终审。

## 已知事实（必须重新绑定，不能复制为新通过）

1. 总设计师看到本机 FreeCAD 1.1.4 正常显示起始页，尚未导入或验证车身。已有文档/用户界面不可覆盖或关闭。
2. 本机 Docker 镜像清单存在 `microfluidica/openfoam:14`，短 image ID `8908b25bc425`，约 3.58GB。当前 shell 未找到 surfaceCheck/checkMesh/snappyHexMesh；这不表示未安装。此处只确认镜像存在，实际发行方、版本、架构和命令仍由你核实。不要把 Foundation 14 与历史 OpenCFD 2606 或1912混用。
3. `tools/body_geometry/README.md` 说明 neutral master 与 sculpted studio 不是同一几何；旧 candidate-1 曾被工具检出自交，candidate-2 在历史 OpenCFD2606 检查中未检出自交，但薄壁质量、包含/接触及科学门仍未闭合。详见 BODY-GEOMETRY-003/004/005-REPAIR、006-STATIC，及 docs/archive/body-tools-uncommitted-20261025/README.md。历史数字不代表当前主模型结果。
4. 当前本地 `src/geometry_export.cpp` 已有 `--studio-export`、`--studio-identity`、`--studio-audit` 分支，导出 surface.obj、surface-candidate.stl、geometry.float64.json、assembly/patch manifest。DES-056 部分早期文字仍说只有 neutral 导出；按当前源码/真实运行核对并登记文档漂移，不能照抄历史“没有 studio 导出”的结论。

## 工作范围与顺序

### A. 环境和真正被使用的几何

先回报认领：会话/实际模型、source/main HEAD、dirty、工作树/写入范围、FreeCAD/OpenFOAM入口、CPU/RAM/磁盘预算。检查 Qt/Three/导出消费链：`src/studio_geometry.cpp`、`include/vehicle/studio_geometry.hpp`、`studio_model.hpp`、`studio_assembly`、`src/geometry_export.cpp` 与实际产品入口。参考 DES-056.md、DES-056-model-studio.md 及后继增量。

建立表：当前实际显示车身、可导出的 studio 工程车身、neutral/sealed 历史候选各自来源、使用方、版本、装配状态和 hash。优先验证实际使用的原创 studio 车身；不能拿 neutral Fastback 同名外壳的通过代替。默认采用合同中的闭盖、非爆炸、中性转向、具名静态装配；若当前产品不同，分别绑定，不静默替换。无需遍历所有历史变体。

使用已登记工具构建/调用现有几何 exporter；不运行全仓长测。登记源码/导出器/二进制/输入/配置/表面及装配身份。OBJ、STL 无可靠单位时显式声明项目 SI 米、FreeCAD 导入显示单位及转换因子，以包围盒实测验证，不能误缩放1000倍。记录车体 X前/Y左/Z上与工具坐标映射。导出变换、组件名称/面号映射需保留。

### B. FreeCAD 几何检查

在独立文档导入本轮源绑定的 OBJ/STL 或既有可信 BRep。保存三视图/等轴图和缺陷局部定位。检查有限坐标、尺寸/组件数、重复与退化面、开放/非流形边、法向一致性、自交、组件穿透/包含和静态轮地/轮罩关系，逐项声明工具实际覆盖范围。

Mesh 用 Mesh 检查工具；只有真实 BRep 或经过明确转换的派生 BRep 才适用 Part Check geometry/BOP 检查。转换须先冻结公差、保留原输入、记录前后尺寸/面积/体积/拓扑差异，不能把任意网格转实体成功当成原始 CAD 正确。原源是网格时不得强称取得了精确曲面实体。没有完整谓词的项目记 UNKNOWN。正体积/水密/无报错均不能单独证明整体正确。

区分显示层允许开口与作为外流场边界的封闭要求。输出两份用途结论，不因装饰面开放就篡改显示几何，不因显示可用就判 CFD 可用。原样检查，不使用自动修复/自动封孔/增大焊接公差/删组件掩盖缺陷。已声明的轮地接触不是任意抬车或删轮的许可。

### C. OpenFOAM 表面交叉检查

先核实实际安装的版本、工具帮助、镜像完整 ID/digest、架构以及可用启动方式；优先使用已安装本地镜像，不拉取/升级或改全局环境。独立任务容器、源只读挂载、输出写本任务目录，不改/停止别人的容器或任务，不给容器不必要权限。

对同一输入 hash 的原始表面运行实际支持的 surfaceCheck 自交检查，保存完整 stdout/stderr/exit、坏面/边/坐标定位。解析日志内容，不用 exit 0 判断通过（历史 Track 就是 exit0但检出自交）。与 FreeCAD 的对象/面号结果对应；不一致时保留双方原文、版本/公差/算法覆盖和待解问题，不能多数表决。

为检查器增加少量独立控制样本：已知闭合简单体、明确开口体和明确自交表面。只在临时样本运行，不改主车身；验证工具/结果解析能区分实际缺陷。工具不支持某项就明确未检，不编造成功。

### D. 条件满足后的有限试网格

仅在目标 CFD 表面身份清楚、必要封闭/自交/接触问题已解决或已有明确适用合同、流体域/ground/wheel/region/feature及质量配置能引用现成批准定义时，才做一份有界粗网格试验和 checkMesh 的实际支持项。先将质量阈值和网格预算写入 evidence 的 preflight，再运行；不得根据结果临时放宽。

先检查硬件与其他任务占用；本任务计算默认上限2 CPU、4GiB子进程/容器内存，总新增计算墙钟20分钟；试网格最多100万单元、10分钟。只能终止本任务超限子进程，不能强杀用户 FreeCAD 或其他任务。超限、缺边界合同或无法安全运行就交部分证据及 BLOCKED/NOT_RUN，不无界重试，不要求用户先批准整套 CFD 才能做前面检查。

此步骤可证明该配置下的网格可行性；不运行稳态/瞬态流场求解，不计算或发布 Cd/Cl/Cm/压力真值，不开启 solverReady/mapEligible。网格需求不足时，提出下一阶段明确决策，不猜工程尺寸、车轮转速、地面模型或物理边界。

## 写入范围和交付

允许：独占构建/导出目录；新建 `.omo/evidence/geometry-freecad-openfoam-20261117/attempt-1/` 下的检查脚本、JSON、报告、命令、图片、小型控制样本；大型原件可按项目惯例放入新的 car-data 任务目录并在 manifest 引用。目录已存在时选 attempt-2，不覆盖。

产品源、共享 CMake、现有几何/参数、历史试验、状态门、中央环境清单与总台账只读。确需修复几何或导出器，则交 finding 与最小补丁方案，不在验证任务顺手实施。环境新增发现提交文档差异建议，由总设计师对齐。不新开/评论 GitHub issue、推送、合并或发布，除非用户另行明确授权。

必交：README.md、identity.json、toolchain.json、geometry-lineage.csv、checks.json、findings.md、原始工具日志、FreeCAD 检查截图、artifact-index（路径/大小/SHA256）及可复验入口。完整工具日志和产品输入 hash 必须相互绑定。

## 验收与回报格式

| 项目 | 通过条件 |
|---|---|
| G1 来源 | 实际应用几何→导出→导入同源链可追踪；studio/neutral/旧候选明确分开 |
| G2 环境 | FreeCAD、实际 OpenFOAM 发行版/版本/入口及权限可复核，非只看镜像 tag |
| G3 单位装配 | SI与坐标转换、L/W/H、组件及装配状态有原始测量与对照，未静默封孔/缩放 |
| G4 几何 | 每项 PASS/FAIL/UNKNOWN/NOT_RUN，坏面可定位，覆盖限制明确；发现缺陷也属于有效验证交付，不强求全绿 |
| G5 交叉检查 | 同hash被两个工具检查，控制样本验证缺陷可检出，冲突有解释或保留未决 |
| G6 网格 | 满足D才执行；否则给出准确前置缺口。执行时按预登记质量合同解释日志，不只看Mesh OK |
| G7 保护 | 原始产品/历史包 hash不变，无未授权几何修复、安装、GitHub写入、全流场运行 |
| G8 结论 | 分别给出“显示几何可用性”“静态工程几何有效性”“CFD表面/网格就绪性”，不跨级；科学状态未验证 |

回报：任务与会话、阶段、实际模型/effort、完整版本/路径/hash、几何身份表、G1–G8结果及证据、缺陷位置/影响/最小修复建议、运行时间与资源、文档漂移、仍需拍板的边界/修复/计算预算、是否适合另立有限流场试验。先在工程师-coder 会话回复；总设计师可只读核对，不自动回发其他会话。

## 参考资料

- [FreeCAD Mesh Evaluation](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Mesh_Evaluation.md)
- [FreeCAD Part CheckGeometry](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Part_CheckGeometry.md)
- [OpenFOAM surfaceCheck 源码文档](https://cpp.openfoam.org/v13/surfaceCheck_8C_source.html)
- [OpenCFD snappyHexMesh 文档](https://doc.openfoam.com/2606/tools/pre-processing/mesh/generation/snappyhexmesh/)

以上支持方法选择，不能替代本机 Foundation/OpenCFD 实际版本帮助；尤其不能照搬2606选项到未核实的14镜像。
