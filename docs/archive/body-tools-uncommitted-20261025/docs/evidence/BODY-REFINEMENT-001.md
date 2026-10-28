# 车体精细化阶段一执行记录（非科学验收）

2026-10-25，alpha `D:/数字汽车`，开始 HEAD `1160f05`。REQ-042 / DES-043。单执行者的设计、实现及自检均属 GPT 家族；**未经独立复核**，没有关闭两关、科学验收或任何状态列。本报告不是 twin-validation-pm 对外精度证据卡。

## 核实的现状

- 初始 tracked 文件无修改；`.codex/config.toml`、三个未跟踪构建目录、DES-042、ulw_status.json 原样保留，未读取私有配置/秘密。未恢复动力任务或运行模型探针，没有提交/推送/安装。
- 现有中性车体是 C++ 可编辑参数曲面，三 profile 为 original-coupe/fastback/track；Qt 6.8.3 自定义 OpenGL。另有 internal 原创显示壳体；本次保持该分支，未把它转换成品牌CAD。
- `display_geometry.hpp` 的 SI 假设显示曲面、轮胎截面和 profilePoint 已存在。Qt 的 neutralShellGeometry 原有清单及采样现在提取到 `neutral_body.hpp`；Qt与原生导出器共用它。轮心X/Z也共用，Qt仍用原float渲染缓冲/法向，导出为double采样。不是新增独立造型模型。
- 当前图形车体不是 `tools/simulation_data/cfd_mesh.py` 的无轮方盒。历史 C 包不适用于本车体；DES-036所述原件/迭代/网格准入缺口不因本次而消失。外部风洞/PIV保留自己的几何及观测身份。
- 现有 CFD `contracts.py` 已有 geometry/config 字节绑定；新离线 precheck 对共用车体产物补齐身份，继续调用旧完整contract，不改旧 importer/动力消费者语义。

## 本次改动

`include/vehicle/neutral_body.hpp`：共用主曲面清单和轮心X/Z；`src/vehicle_scene.cpp`：原清单改为调用共用入口，保持采样/顺序/反向；`src/geometry_export.cpp`：std-only OBJ原生导出及编译源码指纹；`CMakeLists.txt`：新目标/测试和指纹依赖。

`tools/body_geometry/`：配置/组件/拓扑/面积/尺度检查、STL候选面及SVG预览、manifest和身份拒绝；`tests/body_geometry_tests.cpp`：原Qt采样清单独立计数及尺度不变量；`tools/export_scene_preview.py`：从新共用来源提取并支持显式输出路径，同时补齐原入口遗漏的sedanArchRadius常量；`tools/check_scene_preview.cjs`：支持检查指定预览。REQ-042 / DES-043 / 本报告及工具README记录范围和复现。

## 实际几何结果

交付目录：`experiments/body-refinement-req042/delivery/{coupe,fastback,track}/`。每份有 display.obj、surface.obj、surface-candidate.stl、configuration.json、quality.json、manifest.json、native-identity.json、inspection.svg。display/surface本阶段覆盖相同；STL是未封闭候选，不是合格CFD资产。

| profile | 三角面 | 长×宽×高 m | 表面积 m² |
|---|---:|---|---:|
| coupe | 31680 | 4.770000 × 2.086367 × 1.461994 | 23.099708 |
| fastback | 31680 | 4.770000 × 2.061871 × 1.418994 | 23.070780 |
| track | 31680 | 4.770000 × 2.195150 × 1.403994 | 23.115145 |

三份均为14个命名组件；整面拓扑在1e-9m诊断焊点下：1416条边界边、10个连通分量；0退化、0重复、0非流形边、0同向共边。开放边是未匹配网格边，不等于1416个独立物理孔洞。四个轮胎组件各自边界边为0；没有轮毂/轮罩内衬/底盘等完整工程边界。

中性轮拱径向余隙 .058m 来自现有 .408m拱半径减.350m轮胎外径半径，仅2D静止显示量；不是三维无交叉、转向/悬架运动间隙。自交/实体布尔、体积/投影参考面积、体网格均未验证。镜子、trim、轮毂和内部结构没有纳入导出覆盖，配置明确列出。

## 身份、失败和复现

geometryId=surface.obj实际SHA256，configId=configuration.json实际SHA256，displayId独立保存；manifest另绑定产物与实际exe。CMake把三个原生源文件hash合成指纹编入导出器；导出先比较当前源，旧exe拒绝。配置还保存包装器和主曲面源hash；重新编辑源码后旧包标stale。哈希证明字节一致，不证明真实来源或科学质量。

O=(0,0,0)仅作者几何原点；S/G/Q、Aref/Lref、流体和求解轮/地面运动条件均null，不能借显示尺寸补归约点或六分量。`check-binding`对旧schema/缺身份/异geometry或config/篡改/旧源拒绝，文档有界读取一次后传同一字节到既有完整CFD解析。匹配合成夹具也只返回identity=match且mapEligible=false。此为显式离线预检，没有声称所有旧Qt/CLI入口已自动调用它。

Fastback两次独立导出的geometryId、configId与全部产物hash一致，实际回执 `experiments/body-refinement-req042/repeat-comparison.json`。实际拿 `adapters/aero/examples/assumed-stage.aeromap.json` 绑定新Fastback：退出2，`aero identity mismatch: geometryId`；stdout/stderr/退出码保存在同输出根。旧图未重写/改名/移用。

复现命令见 `tools/body_geometry/README.md`；项目工具 `Python3.12.6 / CMake3.31.6 / MinGW13.1.0 / Qt6.8.3 / clang-format23.1.3`。专有构建为 `build/body-refinement-req042`。普通权限subst和临时junction拒绝；中文SDK路径CMake编译检查链接失败；获准执行项目既有 `subst V: D:/数字汽车` 后ASCII构建成功。没有换工具版本或安装软件。V:映射保留供本项目正常复现。

## 实际检查

- 原生导出器、车体检查、现有scene/smoke检查及vehicle_desktop目标实际编译成功；最终日志 `build/body-refinement-req042/build-final.log`。
- 最终受影响CTest **6/6**：scene.body_master_patches、scene.airflow_envelope_determinism、scene.smoke_phase、scene.smoke_bounds、scene.smoke_qt_shader、scene.smoke_qt_presentation。29.34s；`final-ctest.log` / `final-junit.xml`。不是全库CTest通过声明。
- Python独立四面体面积/封闭性、缺面/倒面/多面/退化反例、非法OBJ、stale exe、旧/错身份/篡改/旧源、有界/对象形状、完整合成证据身份正例及缺证拒绝：**4/4** unittest，`python-tests-final.log`。
- `format-check`最终退出0，`format-check-final.log`；首次新增Qt片段格式失败已就地修正，未改无关代码。`git diff --check`退出0。
- 指定新HTML离线检查退出0：13536有限壳体四边面，道路/风洞和-30/0/+30%展示模式；`preview-check.log`。这只检查预览脚本，不是物理验证。
- 真实Qt截图及进程/二进制回执在 `build/body-refinement-req042/tunnel-qt/` 的最终presentation/shader进程目录，精选截图复制到 `experiments/body-refinement-req042/qt-final/`。Qt记录NVIDIA GeForce RTX3060Ti/OpenGL4.6；已目视核对前斜视与侧面，标识保持assumed/未验证/非CFD；截图不证明科学精度。

## 未执行与下一阶段

第一阶段工程提取/检查完成；所有输出 `solverReady=false / mapEligible=false / scientificState=unvalidated`。没有六分量新数据、Cd预测、流场、残差、收敛或实车误差结果。

下一阶段由当前主曲面按14个组件边界处理不共节点/接缝、底盘、轮罩内衬、冷却通道与trim/镜子覆盖，另立原创工程配置版本、保持当前显示基线；先通过封闭性/自交/尺度/组件及运动间隙检查，再冻结O/Q、参考量、轮/地面和工况。随后才做有限体网格/短算例资源试验，依DES-036/042排除迭代误差与三级网格门；最后匹配授权独立实验，禁止迁移方盒Cd/PIV或用同一数据标定并验证。

本次只读 `wsl --list --verbose` 返回 **Wsl/E_ACCESSDENIED（denied）**，没有重试/启动WSL；`Get-CimInstance Win32_OperatingSystem / Win32_Processor` 的资源查询也被当前沙盒拒绝，CPU/RAM现状没有核实。D盘可用空间快照677521412096 bytes。体网格/短算例因未封闭工程边界及上述求解环境未核实保持 **not_run**，不是失败后调松门。后续真CFD需在获准环境核实发行版/固定求解器并实际测资源；当前无其他实现/额度阻塞。跨家族把关1/2均not_run，不启动无关外部模型来代签。
