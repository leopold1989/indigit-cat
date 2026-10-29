# REQ-056 实施与文件交接

## 设计

在 REQ-055 的共享主题上增加统一的工作台导航。概览采用现有 QML 卡片，配置、视图、结果和证据/CFD 复用现有 Widgets 页面；它们共享同一侧栏和主题，不再向用户暴露“经典模式”。保留真实功能与现有业务对象，避免同时维护两份完整配置表单。快捷键继续选择对应功能页。

字体候选为思源黑体/Source Han Sans 的中文简体开放字体；字体实例和许可证由负责实例核实后固定，Qt 使用应用资源离线加载。所有面板继承同一字体；正文维持 11 pt，重点靠字重、字号层级和留白区分。造型工作台的私有颜色也并入共享主题，保留教学大字模式。

涡轮是已有风洞展示场景中的原创几何物体，沿已有气流主轴置于上游，转子动画只使用展示时钟/气流状态。不得向动力学增加力或修改风洞数据；仅烟雾模式和无流动状态维持真实显示边界。

## 写入登记

基线：远程 main `4ff2740` 加 root 的 REQ-055 工作检查点。每个实例从最新 main 创建分支，再应用同一检查点；root 按文件范围集成各实例的后续提交。所有实例共享只读 SDK，拥有独立构建输出。QML 上一实例已交付并停止写入。

| 实例 | worktree / 分支 | 独占写入范围 | 依赖与交接 |
|---|---|---|---|
| 面板实例 | `C:/Users/leiwu/indigit-cat-worktrees/unified-panel-20261029` / `codex/unified-panel-20261029` | `src/desktop.cpp`、现有 `qml/*.qml`；必要的 `src/card_panel_bridge.*`、`include/vehicle/card_panel_bridge.hpp`（实际存在路径为准） | 保留共享 `uiTheme`；禁止修改主题、CMake、字体或场景；交付功能映射和真实测试结果 |
| 字体实例 | `C:/Users/leiwu/indigit-cat-worktrees/open-font-20261029` / `codex/open-font-20261029` | `src/desktop_theme.hpp`、`src/desktop_font.hpp`、`src/model_studio.cpp`、`assets/fonts/`、`docs/design/DES-058-fonts.md` | 导出 root 可调用的初始化接口与需要的资源列表；禁止修改 desktop.cpp/CMake；固定来源/许可/散列 |
| 涡轮实例 | `C:/Users/leiwu/indigit-cat-worktrees/tunnel-turbine-20261029` / `codex/tunnel-turbine-20261029` | `src/vehicle_scene.cpp`、`src/vehicle_scene.hpp`、`docs/design/DES-058-turbine.md` | 不改求解器、科学色标、CMake、字体或面板；交付场景集成和检查入口 |
| root 集成 | `C:/Users/leiwu/.codex/worktrees/ui-refresh-20261029` / `codex/ui-refresh-20261029` | 需求/总方案、CMake、直接相关测试与交付文档；各实例停止写入后才集成它的文件 | 共享头、资源注册、Qt 初始化串行修改；集成后执行实际原生 QA，最后推送 main |

## 验证与未决边界

各实例已交付并停止写入，root 已集成字体、面板及涡轮提交。root 集成范围增加 `src/paired_window.cpp` 的小窗口布局修复：新字体下 760×640 窗口的视口高度为 241 px，低于原定 40%；减少空白，不改变字号、功能和门槛。同时补充统一导航初次打开完整功能页的横向溢出断言，并检查热区说明沿用应用字体。最终软件结果与剩余环境限制见交付记录。

- 复用 REQ-040 和 REQ-052 的尺寸、DPI、键盘、参数/运行/错误/回退/保存检查。用户追加的统一导航会调整产品入口预期，需记录旧入口到新入口的映射；不得降低裁切或科学断言。
- REQ-055 发现旧版原生 QA 的延迟焦点回调会覆盖下一项滚动；已修复测试事件时序并保留故障记录。100%/125% 原生卡片交互通过；150% 全尺寸限制独立记录。
- 已实测离线字体加载、正常/教学字号、中文字形与实际字重；已查看真实截图。涡轮正反气流、横风、零流、暂停、旋转、仅烟雾及风洞开关通过十帧检查。完整报告见 [交付记录](UI-REFRESH-2026-10-29.md)。
- 跨家族复核入口已有账号不支持 DeepSeek 的真实记录；同家族开发核对不替代独立验收。
