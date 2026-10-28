# 车体封闭候选阶段二执行记录

2026-10-25；REQ-043 / DES-044。GPT家族单执行者完成需求、设计、实现和自检，**未经独立复核**；不是科学验收或对外精度证据卡。阶段一产物和显示基线保留；未触碰动力、路由、DES-042、冻结门或既有未跟踪工作。

## 实际修复与边界分类

原1416条未匹配边在1nm重复节点身份处理后分类：底部464条；屋顶/前后玻璃边360条；车身上部开口224条；四个独立侧窗各92条（合计368）。不是1416个物理孔洞。未用更大焊接半径来掩盖缺面。原端盖底边共线折返，单纯封底会重叠，故候选采用原车身端轮廓重参数化端盖，向外鼓出仍35mm；原显示端盖不改。

新 `sealed-candidate-1` 由同一母曲面派生：玻璃上沿匹配原屋顶实际折线，下沿按相同Y坐标匹配原车身折线，沿UV分配修正；侧窗下沿12.5mm修正用于明确12mm门槛净高。最终最大玻璃修正 **30mm**，没有把等参数位置误当等物理位置而产生约116mm的多余横移。候选端点细分共节点，不改变原显示资产。

新增明确门框/A-B-C柱/门槛连接面、中央Z=.25m底板、Y=±.64m轮罩内壁及外侧罩顶/底板连接、端部内侧封边。这些是原创assumed固定设计约束，不是实车底盘、悬架硬点或运动间隙。冷却设sealed；不把不存在的冷却通道/镜子/trim/轮毂加入覆盖。车身与四个轮胎独立闭合，未强制融合为一个实体。

## 最终输出（此前trial/delivery/final目录均非本次最终交付）

`experiments/body-refinement-req043/release/{coupe,fastback,track}/`：surface.obj、surface-candidate.stl、保留的display.obj、原生输入/身份、原显示基线配置/质量/manifest、新configuration.json、quality.json、manifest.json和inspection.svg。

| profile | 三角面 | 开放边 前→后 | 闭合组件 | 车身带符号体积 m³ | 包围盒长×宽×高 m |
|---|---:|---:|---:|---:|---|
| coupe | 41500 | 1416→0 | 5 | +6.757134836 | 4.770×2.086367×1.461994 |
| fastback | 41178 | 1416→0 | 5 | +6.744476766 | 4.770×2.061871×1.418994 |
| track | 41118 | 1416→0 | 5 | +6.756203773 | 4.770×2.195150×1.403994 |

三配置均：0非流形边、0同向共边、0重复三角、0退化三角。各轮胎独立闭合，体积约+0.057125783m³；仅为候选面所围几何体积，不是实车排水体积、惯量或质量。通过每组件邻接定向及带符号体积朝外；不从正体积推断没有自交。

最大重复节点合并距离coupe约2.72e-16m、fastback9.50e-16m、track2.54e-16m；固定重复节点半径仍1e-9m。合并检查覆盖相邻量化格，避免格边两侧的同一节点被错当两个点。XZ条带使用原坐标事件，避免把X量化后沿陡边放大成额外缝隙。原生轨道事件以小于2pm的参数舍入去重，阻止代数同一站位生成零宽三角。没有删掉有意义的细节来通过检查。

## 自交与组件检查的实际范围

标准库实现有界AABB/BVH候选对及浮点三角相交，距离容差1e-10m。最终完成全部候选对：coupe72145、fastback63291、track67535个不共享顶点的同组件三角对；均未检出交叉。不同物理组件没有三角AABB交叠候选，故未检出车身/轮胎的边界交叉。

**完整自交及组件碰撞仍 `not_checked_complete`**：共享顶点/边的面片内部重叠、无边界交叉的闭合组件包含关系、精确/自适应谓词、悬架/转向运动及轮地接触没有完整证明。XZ面构造局部单值及全边两邻接并不能替代这些检查。报告保留检查范围和排除数量，未声称可靠CAD实体或求解准入。

原轮胎最低Z=0，显式静止轮地接触，未造任意微小间隙、滚动地面/转轮边界。未来流体体网格必须单独制定接触拓扑/地面策略。S/G/Q、Aref/Lref、rho/nu、实际求解工况仍缺失；solverReady=false、mapEligible=false、CFD=not_run、scientificState=unvalidated。

## 身份与读回

三个新geometryId：

- coupe `8433aa12d6715ce94d30a87649d5c662901a78278b473ccc43c6210ad437f321`
- fastback `fc52c099f0d6551879fbfc28e3423c3325bfeac4ee5bfcf33f7d78fe484db2ab`
- track `618b2382207d5c6991bb6d4e91091ceaecd92acdbe5a14ce69f91a0c36233fb2`

configId分别保存在manifest及release-summary.json；源码、生成器、原生二进制及产物字节均绑定。三份display.obj与原阶段一逐字节相同，baselineDisplayPreserved=true。候选配置版本2与原显示配置版本1分离。旧数据绑定检查仍走完整CFD合同；对现有assumed-stage图，三份均实际退出2且明确geometryId不匹配，未挪用旧Cd或流场。

OBJ/STL每个三角顶点读回**双精度坐标完全一致**；STL读回也0开放/非流形/重复/退化。Fastback独立重导出在 `repeat-release-fastback/`，geometryId/configId/displayId均完全一致。质量报告含实际墙钟，故不要求含时间字段的整个报告字节相同。

## 实际执行与测试

- 本机已登记Qt/MinGW/CMake/Python工具；无新增依赖、安装或WSL调用。原生导出器及新 `vehicle_body_preview` 实际编译成功，日志 `native-release-build.log`、`build/body-refinement-req042/body-preview-build.log`。
- `python -B -m unittest tools.body_geometry.test_package tools.body_geometry.test_engineering -v`：8/8。独立四面体正体积/错定向、开放拒绝、两孔平面面积10m²、窗口越界拒绝、相邻量化格节点、交叉/分离/共面/反序嵌套相交、身份/stale/hash/旧数据拒绝。
- `ctest --test-dir V:/build/body-refinement-req042 -R '^scene\.(body_master_patches|airflow_envelope_determinism|smoke_phase|smoke_bounds)$' --output-on-failure`：4/4，15.02s；ctest.log / ctest-junit.xml。阶段一已有Qt shader/展示测试6/6另按原记录，不迁移为本阶段新测试结果。
- format-check退出0；工具Qt源码另用同一clang-format23.1.3检查退出0；git diff --check退出0。reproduce.ps1语法解析通过，等价实际构建/生成/捕获命令已执行；未额外完整运行包装脚本。
- 三配置实际生成分别约20.30/19.43/19.59s，仅本次进程墙钟，不作CFD性能预测。所需原始输入/日志/质量/读回均保留；中间失败未冒充成功。

## 可查看成果与复现

新专用Qt截图入口 `tools/body_geometry/qt_preview.cpp` 仅捕获自己的Qt窗口，无桌面/账号像素。九张实际1400×950截图在 `experiments/body-refinement-req043/qt-clean/`，关闭烟雾/热色/压力；前斜、后斜、侧面三配置，代表图fastback-view0.png已经目视检查。图上明确为原显示主模型、assumed、CFD not_run；封闭求解候选的差异以各自OBJ/SVG/配置查看，未伪装成Qt已经自动显示新求解面。

复现入口 `tools/body_geometry/reproduce.ps1` 及README；使用已获准的V:项目映射，不安装、不自动建映射、不删除旧输出。成果ZIP仅包含三配置、相关冻结基线、白名单源码/测试/脚本/报告/截图与逐文件hash，排除整仓、.git、配置/凭据、无关动力工作、宿主工具或私人内容。Library交付结果另存receipt，不把本机D路径当移动端附件链接。

## 余项与权限

本阶段完成可审查的封闭候选及有限检查，不宣称整个精细化计划科学完成。下一步先完成精确实体/共享顶点重叠/包含与运动间隙检查，冻结轮地/冷却及参考量，再决定真实体网格和短算例。此前 `wsl --list --verbose` 的Wsl/E_ACCESSDENIED限制保持：本阶段**没有重试、换身份、换路径或替代工具绕过**。体网格/CFD/实验均not_run；独立把关1/2均not_run。没有提交、推送、发布、付费、分享权限或第三方联系。
