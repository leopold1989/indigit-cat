# 设计依据与已知缺口

本页是任务生成依据，不是新的测试/视觉/科学验收记录。源码基线见 [plan.md](plan.md)。

## 输入身份

- 用户提供本地DOCX：`C:/Users/leiwu/Downloads/Qt_QML_%E6%B1%BD%E8%BD%A6%E6%95%B0%E5%AD%97%E5%AD%AA%E7%94%9F%E7%95%8C%E9%9D%A2%E8%AE%BE%E8%AE%A1%E8%A7%84%E8%8C%83%E4%B8%8E%E6%8F%90%E7%A4%BA%E8%AF%8D.docx`。
- SHA256：`e0101445809d6739a8f50f5d2a4fe5312aee1c50cfbbe0a9073af791828ac78a`；44,609字节。已读10节、3张表、页眉页脚；无内嵌图片/外部链接。未将DOCX入库；远端执行任务无需该文件，本功能已保存必要需求与修订结论。
- 文档可用部分：中央视口、清晰单位/来源、模块化面板、数据与动画一致、生成图不作工程证据。
- 必须修订：同实验共享时间不等于强行合并教学/实测时间；Quick3D、光追/GI/8K是候选目标；缺失指标不能为了效果图补数；窗口验收必须有可测条件。

## 已查证现状

| 范围 | 源码/记录 | 结论及任务含义 |
|---|---|---|
| 混合Qt | [CMakeLists](../../CMakeLists.txt)、[desktop](../../src/desktop.cpp)、[scene](../../src/vehicle_scene.cpp) | Qt6.8.3 Widgets+QQuickWidget+QOpenGLWidget；Quick使用OpenGL；默认未链接Quick3D/QtCharts/VTK，不能默认为可迁移 |
| 主题与字体 | [主题](../../src/desktop_theme.hpp)、[字体](../../src/desktop_font.hpp) | 已有共用token及离线思源黑体，复用而非重复建设；motionEnabled未等于已接系统减少动态效果 |
| 主动力PiP | [scene](../../src/vehicle_scene.cpp) | 已有结构观察窗，未见真实曲轴相位输入；不能称机械孪生已同步 |
| 教学I4 | [studio_model](../../include/vehicle/studio_model.hpp)、[Model Studio](../../src/model_studio.cpp) | 原创assumed四缸几何、1-3-4-2、720°、半速凸轮；独立5/15/30RPM，已存在，不重复列为新增成果 |
| 遥测 | [Snapshot](../../include/vehicle/simulation.hpp)、[ExtendedSnapshot](../../include/vehicle/extended.hpp) | 有速度/轴转速/转矩/功率/制动力；无独立制动液压、水温、油温；聚合温度不能改名 |
| 曲线 | [桥](../../src/card_panel_bridge.cpp)、[QML图](../../qml/TelemetryChart.qml) | 120点数值数组，按序号绘图；Widgets有600点显示历史，不能冒称科研记录 |
| 实测风洞 | [REQ-058交付](../../docs/design/TUNNEL-STUDIO-2026-10-30.md)、[适配器](../../adapters/flow/mean_flow_import.cpp) | 已有24DAT准入、单worker候选导入、两分量RK2、timesS和独立0.05×示踪；历史11/11无Qt通过，当前Qt构建/运行未验证 |
| 局部压力 | [pressure_surface](../../include/vehicle/pressure_surface.hpp)、[导入](../../src/pressure_surface_import.cpp) | partial_surface静态局部积分，与当前运行工况独立；不推出完整车辆Cd/Cl、Cp及前后下压力 |
| 物理核对 | [公式审计](../../docs/design/PHYSICS_AUDIT_2026-10-30.md)、[求解总览](../../docs/design/SOLVER_CORE_OVERVIEW.md) | 侧向NaN/奇点和三轴地图姿态准入已修复，不重做；历史283/286，三项悬架超时未完成 |

## 优先级依据

P1：三项悬架长测的完整结论与成本归因；受力/功率共轭、拒步原子性及时间/数据合同。P2：新导入链真实Qt验证、队列/GL/回调/保存可靠性与冻结性能。P3：真实时间图、明确模式的机械内容、已有流程可达和圆润视觉；不增加无证据的物理字段。

9000RPM=150转/秒，常规四冲程凸轮75转/秒、每缸75个工作循环/秒；60FPS时每帧跨2.5圈，这是显示混叠问题，不能靠插值保证机械运动可辨。慢放必须显示倍率、来源及是否同步，不改变求解器物理时间。

## 技术对照

- [Qt6.8 QQuickWidget](https://doc.qt.io/qt-6.8/qquickwidget.html)：离屏渲染开销、threaded render loop限制、同窗口API一致性。将这些作为性能测试条件，不预先宣称卡顿原因。
- [Qt6.8光照烘焙](https://doc.qt.io/qt-6.8/quick3d-lightmap.html)：静态模型适用限制，不能把离线烘焙称运动机械实时光追。
- [W3C对比度说明](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)：文字与实际背景对比度检查参考；不修改本项目冻结科学门槛。

这些官方资料在上一轮文档分析读取，适用的是6.8文档范围；项目实际版本仍固定6.8.3，不据页面补丁版本升级SDK。

## 未解决项

真实曲轴相位及匹配发动机几何/配气数据缺失；可做明确标注的展示估算，不能声称完整同步孪生。悬架成本原因、三项长测最终结果、新风洞Qt效果、当前候选端到端性能及跨家族独立复核仍缺证据。无确认缺陷的公式保留，不为“完成改造”强行改数值。
