# REQ-056 统一工作台面板交接

## 功能与对象映射

主窗口侧栏固定提供概览、配置、视图、结果、证据五个功能页。概览沿用 QML 实验卡片；其余四页复用原有 `sidePanel_` 的完整 Widgets 对象，隐藏其重复页签，不复制表单、校验或业务命令。

| 入口 | 功能与原对象 |
|---|---|
| 概览；顶部“实验概览” | 原 QML 运行、参数草稿、风洞与烟雾、遥测、部件卡片 |
| 配置；Ctrl+1；概览“完整配置” | 原配置页：模型、动力、场景、搜索与全部参数 |
| 视图；Ctrl+2 | 原视图页：相机、展示、测量、剖切与部件控制 |
| 结果；Ctrl+3 | 原结果页：曲线、导出、报告与对比入口 |
| 证据；Ctrl+4 | 原证据页：来源、冻结配置、动态配置与 CFD 工作流 |
| Ctrl+F | 打开配置页并聚焦参数搜索，沿用冻结时的诊断 |

没有面向用户的经典/卡片模式选择。旧 `objectName` 和 bridge 的 `showClassic` 接口保留为内部兼容标识；该命令现在明确打开配置页。QML 加载或图形初始化失败时，导航和四个完整功能页仍可操作，并显示原始错误。

页面对象在切换时不销毁；滚动位置、参数草稿和已有错误随对象保留。各 Widgets 功能页分别记忆焦点，概览保留 Quick 编辑器焦点。展开、折叠侧栏保留原宽度保护。命令、冻结、异步求解、科学记录与保存保护使用原实现。

## 原生验证调整

原卡片 QA 中的模式切换操作改为真实工作台页签点击。保留 Ctrl+1..4 的实际按键检查，并额外验证每个可见导航入口；顶部按钮验证为固定打开概览。快捷键检查前确认原生窗口激活，按键发送到实际焦点控件，避免向无焦点的顶层对象合成输入。

旧布局把 QML 内容视为侧栏的全部高度；新增导航后，QA 改为检查导航与内容的包围矩形等于侧栏、二者高度和等于侧栏高度、二者互不重叠且均不覆盖视口。原窗口尺寸、像素、字体、科学状态及生命周期断言保持。

## 实测记录

固定工具链：Qt 6.8.3、MinGW GCC 13.1.0、CMake 3.31.6、Ninja 1.11.1.3、clang-format 23.1.3。共享只读 SDK 位于主检出 `tools`；独占构建目录为 `C:/Users/leiwu/indigit-cat/build/ui-refresh-20261029/unified-panel`，构建并行度 2。

- 首次目标名写错为 `vehicle_card_bridge_tests`，Ninja 明确拒绝；改用工程实际目标 `vehicle_card_panel_bridge_tests`。
- 桌面、工作台单测、bridge 单测、CLI QA 测试目标实际构建退出 0。
- 首批定向 CTest：`desktop.workbench`、`desktop.card_bridge`、`desktop.card_ui_cli`、`desktop.card_ui_fallback` 通过；`desktop.card_ui` 在旧的内容高度等于侧栏断言失败。原始报告保留于 `card-cards-58be65ef38f8/artifacts/card-ui.json`；该轮不算通过。
- 修正后 `desktop.card_ui` CTest 通过（106.44 秒），原生报告 `card-cards-e11b11569437/artifacts/card-ui.json` 的 `passed`、`functionalityPassed`、`layoutsPassed` 均为 true。真实 Ctrl+1..4、可见页签点击、概览入口、焦点/滚动保留及原有动态记录与保存检查全部通过。
- 125% `desktop.card_ui_dpi125` CTest 通过（110.96 秒），`card-cards-1c17bd48f02a/artifacts/card-ui.json` 同样三项均为 true，四快捷键及滚动/草稿断言通过。该批 CTest 为 2/2 通过，退出 0。
- 已查看实际 `layout-1200.native.png` 和 `workbench-0.native.png`，五个导航页签、配置表单、错误/未验证提示均可见；未用浏览器预览替代产品截图。
- `cmake --build <build> --target format-check --parallel 2` 实际退出 0；`git diff --check` 退出 0。

实际定向测试命令（`<build>` 为上述独占目录；PATH 含固定 Qt/MinGW bin）：

```powershell
ctest --test-dir <build> -R '^desktop\.(workbench|card_bridge|card_ui_cli|card_ui|card_ui_fallback)$' --output-on-failure -j 1
ctest --test-dir <build> -R '^desktop\.(card_ui|card_ui_dpi125)$' --output-on-failure -j 1
```

本轮保留 150% 屏幕容量限制：主协调者已测量本机可用逻辑屏幕不足 1920×1080，不放宽窗口尺寸断言。字体与涡轮不在本实例写入范围，合并后由协调者执行集成验证。

本变更为展示层工程交付，科学状态仍为未验证；未经跨家族独立复核。
