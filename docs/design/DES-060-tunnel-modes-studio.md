# DES-060：风洞场景与实测切片设计 / 实施计划

> 执行方式：按用户“按照建议进行修改”授权自主实施；使用 writing-plans 的任务分解与 verification-before-completion 核验。无需再次询问执行方式。

**Goal:** 实现可区分数据来源/试验边界的风洞显示，并替换裸露锐边场景几何。

**Architecture:** 标准库流场导入与二维示踪、标准库圆角网格、Qt 展示消费三者分离。车辆求解器与物理参数不改。Qt 只读接受快照、只读实测切片；风洞模式不是新的动力学后端。

**Tech Stack:** 已有 C++20/MinGW、Qt6.8.3/OpenGL；本轮仅编译无 Qt 目标；不添加依赖。

**Spec:** [REQ-058](../requirements/REQ-058.md)。外露实体圆角最小 0.0005 m。

**执行记录：** 源码已完成并推送 main `99abe85`；下方勾选表示规定范围内的实施/无 Qt 检查完成，不表示 Qt 编译、视觉或独立科学验收。实际结果与剩余验证见[交付记录](TUNNEL-STUDIO-2026-10-30.md)。

## 任务登记与单写者

| 任务 | 工作树 / 分支 | 独占写入 | 依赖 |
|---|---|---|---|
| T1 圆角场景 | `C:/Users/leiwu/.codex/worktrees/4686/indigit-cat` / `codex/tunnel-rounded-geometry-20261030` | `include/vehicle/tunnel_geometry.hpp`、`tests/tunnel_geometry_tests.cpp` | 无 |
| T2 实测数据 | `C:/Users/leiwu/.codex/worktrees/4dea/indigit-cat` / `codex/tunnel-mean-flow-20261030` | `adapters/flow/mean_flow_import.hpp/.cpp`、`tests/mean_flow_tests.cpp`、`tools/cfd/mean-flow.md` | 现有 common I/O、SHA256、strict_json |
| T3 场景与控制 | `C:/Users/leiwu/.codex/worktrees/e8aa/indigit-cat` / `codex/tunnel-modes-studio-20261030` | `src/vehicle_scene.cpp/.hpp`、`src/desktop.cpp`、`src/desktop_workbench.hpp`、`src/card_panel_bridge.hpp/.cpp`、`qml/CardPanel.qml`、新增 `include/vehicle/tunnel_presentation.hpp`、`tests/tunnel_presentation_tests.cpp` | T1/T2 公共接口 |
| T4 集成与记录 | 同 T3，root 串行拥有 | `CMakeLists.txt`、本设计、REQ-058、`docs/README.md`、交付记录 | T1→T2→T3 集成 |

各实例先读本文件及项目契约；不得写他人范围、重置或撤销他人更改。T1/T2 完成后各自提交推送；root 按依赖集成。构建输出在主仓库 ignored 的 `build/tunnel-studio-20261030/<task>/`，每实例独占。避免 managed 工作树和系统 TEMP 权限问题，使用自己的 TEMP/TMP。

T3 定位后登记补充：默认卡片通过 `card_panel_bridge` 动作打开可复用风洞设置对话框，经典入口调用同一对话框；新增上述两个 bridge 文件与 QML 给 T3 独占，不产生第二套控制状态。

## T1：原创风洞圆角网格

- [x] 在无 Qt 几何测试中建立圆角下限、有限坐标/单位法线、闭合边界、非退化面和风机叶片间隙检查，保留 RED。
- [x] `vehicle::display::tunnel` 中提供 `Vertex {Point position, normal;}`、`Mesh {vector<Vertex> vertices; vector<uint32_t> indices;}`、`Material {Floor,Shell,Metal,Accent,Dark}`、`Part {Mesh mesh; Material material; bool rotor; double minimumRadiusM;}`。
- [x] 提供 `std::vector<Part> chamberGeometry()` 与 `turbineGeometry()`：前者世界场景坐标；后者局部 +X 为气流方向、中心为原点，渲染器放到上游约 6.15m / 高1.70m。转子几何单独标 rotor，渲染时绕局部X旋转。
- [x] 圆角平台、简洁弧形支撑、连续进气口沿、圆角环件、厚后掠叶片与平滑端部；所有 exposed edges >=0.0005m。不使用旧 sharp box、平面无厚度刀片或平直端盖硬接缝作为新实体。
- [x] 运行几何测试与格式检查；记录网格面数、最小设计圆角、接口并提交推送。

## T2：实测切片导入与示踪

- [x] 在 std-only 测试中建立真实数学 oracle：匀速/零速/逆流、非均匀网格双线性值、遮罩与越界拒绝、步长预算、错误输入和来源单位，保留 RED。
- [x] 在 `vehicle::flow_io` 提供 `Point2 {double x,z;}`、`Velocity2 {double u,w;}`、`MeanFlow`（x/z/u/w/valid/yM、sourceMember/sourceHash/sourceId、body identity、minSpacing/maxSpeed、packageHash），`loadMeanFlow(filesystem::path)`，`sample(const MeanFlow&,Point2)->optional<Velocity2>`，`trace(const MeanFlow&,Point2,double durationS,size_t maxSteps=2048)->TraceResult`。
- [x] `TraceResult {vector<Point2> points; double elapsedS; TraceStatus status; vector<double> timesS;}`，状态 `Complete/OutsideDomain/Masked/BudgetExceeded`。仅二维中点 RK2，子步不超过最小格距/(4*maxSpeed)，经过遮罩必须停步。预算耗尽不能标完成；允许零速与逆流。
- [x] 接受现有 `mean-flow-2d-1` flow.json；来源声明/字节身份/科学验证分开。为支持已有多个原始切面，可直接导入登记 SHA256 的本地 DAT（24份本地文件，原ZIP匹配历史见 DES-026-sources），无需放宽现有 Python/JS 中心切面合同。DAT 来源允许列表冻结原字节哈希，不凭文件名信任。数据/派生流场留 ignored 输出，不提交。
- [x] 有限字节/点数/坐标、固定字段/单位、严格矩形网格、遮罩保留。复用 common 与 strict_json；不自行造通用解析框架，不修改旧提取器/JS。
- [x] 运行合成回归，读取真实中心及非零Y切片验证数据链；不得宣称科学验收。提交推送并交接接口。

## T3：两种风洞展示工况

- [x] 标准库 `tunnel_presentation.hpp` 测试风机速度映射和累积相位：零风、同时间重复、暂停、时间回退、变速连续、横风模长；保留 RED。风机转速仅是有界 assumed 动画比例，不标称真实设备RPM。
- [x] 保留原道路视图。风洞新增明确的道路模拟/实测切片选择、流场文件导入/清除及来源/单位/范围提示。全部新功能在当前卡片风格入口可达，不把功能藏在经典面板。
- [x] 道路模式：来流取原冻结环境/快照；轮转取快照；地面带取道路位移；三类速度分别显示。不得修改物理配置以满足画面。
- [x] 实测模式：源坐标切片独立显示，保留 yM 与1:4来源说明；可选择多个已登记原始切面但不跨切面插值出 v。示踪有独立播放/暂停/重置时钟，不依赖车辆实验正在运行。默认固定地面，隐藏无关车辆/原程序烟雾，明确“参考几何未加载 / 非当前车身流场”，避免将原测量强贴到原创车壳。屏幕展示放大仅在渲染变换，不能改存储单位。
- [x] 文件导入先校验并准备候选，再替换当前数据；失败保留旧数据并显式显示原因。源流场不得写入车辆载荷/科学记录；测量模式不调用程序化烟雾回退。
- [x] 用 T1 网格替换旧风机和场景实体，正确消费每顶点法线和转子标识。测量线为非实体覆盖；完整实体保持平滑圆角，保留深度/资源生命周期保护。
- [x] 只做标准库显示逻辑回归、源码检查和格式检查；不构建 Qt、不运行 Qt、不伪造视觉通过。

## Review Focus

1. 切换实测模式、暂停/拖动窗口：示踪时间和已加载字段身份不依赖重绘次数，退出模式不能留下定时器工作。
2. 错误/超大/缺测/单位错误数据：明确诊断，原场不丢失；进入实测且无数据时不显示假烟雾。
3. 变风速/零风/时间回退：动画无 `v*t` 相位跳跃；轮速不是风机转速，车辆静止时有风仍可动画。
4. 几何边缘和转子：法线有限且单位长度、实体闭合、叶片端部有厚度和圆角，设计半径下限可检查；渲染效果仍待 Qt 验收。
5. 实测 x下游坐标与车体X向前不同：源坐标显式标注，视图变换不变单位/几何身份；RMS不变成随机三维湍流。

## T4：集成验收与交付

- [x] 统一 CMake 注册无 Qt 的流场、几何、显示逻辑测试，桌面只增加链接声明。
- [x] `VEHICLE_DESKTOP=OFF` 配置并只构建相关目标；运行新增及现有烟雾/场景/数据相关回归；运行全工程 format-check。
- [x] 保存具体命令、退出码、数据身份、已做/未做结果；旧三项悬架超时不混作本次测试结果。
- [x] 同家族生产链审读可以发现集成问题，但不替代 DeepSeek 独立把关；已知当前账号不支持，保留未经独立复核。
- [x] 更新文档入口，提交推送分支，检查 main 最新状态后集成推送，保留用户未跟踪数据。
