# 桌面工作台统一交付记录 · 2026-10-29

对应 [REQ-055](../requirements/REQ-055.md)、[REQ-056](../requirements/REQ-056.md)。这是界面与展示工程交付；科学状态仍为 `unvalidated`，未经跨家族独立复核。150% 缩放的完整逻辑尺寸验收仍需更大可用桌面的构建机补测。

## 交付内容

| 用户需求 | 实现与使用入口 |
|---|---|
| 经典面板全部并入新风格 | 统一侧栏的「概览、配置、视图、结果、证据」；原完整表单、动态配置、CFD、报告和导出对象复用。Ctrl+1..4、Ctrl+F、草稿、焦点、滚动、冻结与保存保护保留。[功能映射](DES-058-panel.md) |
| 开源字体、清晰层级 | 离线嵌入 Adobe 思源黑体简体中文 2.005R，正文 11 pt，强调字重 700，统一 Widgets、QML、造型工作台与视口说明。使用对比度、留白和字重改善可读性，不作医学护眼声明。[字体来源与许可证](../../assets/fonts/README.md) |
| 风洞入口巨型涡轮 | 原创直径 3.30 m 展示几何、环形机壳、轮毂、七叶转子、护网与底座。点击视口上方「风洞总览」查看完整入口；沿当前气流上游放置，支持反向和横风。暂停/零流动静止，仅烟雾或关闭风洞时隐藏。[展示边界](DES-058-turbine.md) |
| 整体 UI 优化 | 石墨蓝背景、薄荷青动作、琥珀色诊断，C++ 主题 token 统一供给 QSS/QML；品牌、状态、遥测、参数及科学证据分层。未验证/缺失/错误文字保留 |

涡轮频率仅为展示节奏，不代表实际转速；不产生推力、压升或功耗。公式、坐标、单位、标定、数据和冻结验收门槛未改。

## 数据与仓库范围

本轮开始前远程 main `4ff2740e9436227d8dda5b196916265496d94adc` 已包含 [SPEC002 初步计算](../../specs/002-rebuild-simulation-data/preliminary/) 及三张 GPU 的比较报告、日志和回执。此次 UI 工作没有重新生成或改变这些数据。本地 `car-data/Mean Results/` 仍是未跟踪原始数据，不属于此次提交。

面板、字体和涡轮的独立开发提交已推送各自分支，并集成至 `codex/ui-refresh-20261029`。最终集成以 main 的 Git 历史为准；无强制推送。构建工具、临时日志、第三方参考图片和可执行包不入库。

## 设计参考

- [Dribbble · AutoPulse](https://dribbble.com/shots/27613046-AutoPulse-Automotive-Dashboard)：已读取公开主图，采用车辆视图优先、突出指标和辅助信息分组。
- [Behance · AEROX-F1](https://www.behance.net/gallery/250841441/AEROX-F1-AI-Race-Strategist-Telemetry-Suite)：已读取页面及设计说明，采用深色仪表、对齐及遥测分区；未把未成功获取的图片记为已审图。

Vessel 页面读取可用；其截图/DevTools 需要 Premium，本轮没有绕过该限制。设计网站资产未入库；下方截图来自实际 Qt 应用。

## 软件验证

固定环境：Windows、Python 3.12.6、CMake 3.31.6、Ninja 包 1.11.1.3、MinGW GCC 13.1.0、Qt 6.8.3、clang-format 23.1.3；实际图形设备 GTX 745 / OpenGL 4.6 / NVIDIA 456.71。SDK 使用国内镜像恢复并核对原始散列；独立构建输出、可写 TEMP/TMP，不改权限或 V: 映射。

完整集成第一轮为 **21 项：18 通过、2 失败、1 跳过**，保留原始失败。失败之一是新字体下双方案 760×640 窗口视口仅 241 px，低于原定 40%；减少页签及布局空白后，实际高度 261 px，原断言通过。其余环境限制见下文。

最终定向结果、安装包验证、二进制身份和证据索引在本文件末尾记录。不是全工程科学回归，也不沿用旧二进制截图冒充新结果。

已实施的检查：

- 固定格式检查退出 0，实际桌面/相关测试目标构建成功；正文、状态、表单、按钮保持冻结的 11 pt。
- 字体资源 SHA-256、真实字体族、中文/拉丁/数字/单位字形、缺失字体的失败诊断，以及 400/700 实际绘制墨量检查。700 必须实际更粗，不能只检查属性；字体和许可原始字节固定。
- QML 参数编辑、应用、运行、暂停、恢复、动态配置、异步边界、保存保护、键盘导航、完整功能页、加载失败回退；新增功能页横向滚动范围为零的断言。
- 100%/125% 布局、窗口适配、造型教学模式、部件检查；涡轮正向/反向/横风/零流动/暂停/旋转/仅烟雾/关闭风洞共十帧，接受快照不变。
- Qt 抓图与原生屏幕抓图之间给合成器一次正常事件循环，避免把尚未呈现的新布局与上一帧比较；不重试断言、不修改像素或裁剪门槛。

## 保留限制

1. `desktop.card_ui_dpi150` 完整逻辑尺寸检查失败：请求 1920×1080，而本机 150% 可用逻辑桌面为 1707×928；功能检查通过，尺寸检查失败。`desktop.ui_layout_dpi150` 由原有环境分类器跳过。三种 DPI 的可用屏幕窗口适配测试已通过，但不能替代上述全尺寸检查；须在更大可用桌面重跑两个原测试。
2. 当前 ChatGPT 账号不能执行 `deepseek/deepseek-v4-flash`，原始拒绝记录见 [数据检查报告](../evidence/data-checks/2026-10-29/report.json)。没有改用 GPT 家族冒充独立把关，最终状态为 **未经独立复核**。
3. 本轮没有执行 CFD、轮胎/动力学精度验证或全套物理测试；软件检查不建立任何新的科学精度声明。

## 复现入口

按 [ENVIRONMENT](../ENVIRONMENT.md) 配置固定 SDK。以下假设 SDK 的 Qt/MinGW bin、插件与 QML 路径已经正确配置，TEMP/TMP 为可写构建目录；`<build>` 是独立 Release 桌面构建，`<package>` 是新的安装目录。

```powershell
cmake --build <build> --parallel 2 --target vehicle_desktop vehicle_desktop_workbench_tests vehicle_card_panel_bridge_tests vehicle_card_ui_native_tests format-check
ctest --test-dir <build> -R '^desktop\.(model_studio|workbench|card_ui|card_ui_dpi125|card_ui_fallback|inspection_qa)$|^paired\.qt_native$|^scene\.smoke_qt_(turbine|hud|presentation)$' --output-on-failure -j1
cmake --install <build> --prefix <package>
# 在有足够可用逻辑屏幕的机器补测：
ctest --test-dir <build> -R '^desktop\.(card_ui_dpi150|ui_layout_dpi150)$' --output-on-failure -j1
```

本机原件保留于 `build/ui-refresh-20261029/`。归档截图、选定报告和散列清单见 [证据目录](ui-refresh-20261029/)。

## 最终实测结果

最终代码提交 `e84de518fd40973582f5126b8f685938fb836b0a`；实际测试二进制 SHA-256 为 `4cae205ee316bbc654a8f11e1977f40e978f6b6feaf02e043eaf09a8d45dd93a`。

| 检查 | 结果 |
|---|---|
| 固定工具链编译、全工程 format-check | 退出 0 |
| 最终定向 CTest | **10/10 通过**，259.46 秒：[原始日志](ui-refresh-20261029/final-focused-ctest.log) |
| 100% / 125% 卡片 | 两个新二进制报告 `passed` / `functionalityPassed` / `layoutsPassed` 均为 true；完整功能页横向滚动范围为 0 |
| 造型工作台、字体、双方案、检查工具、烟雾/HUD/涡轮 | 包含在上述十项；双方案 760×640 两视口均高 261 px；涡轮十帧通过 |
| 部件拆解、bridge、CLI 入口、三个 DPI 窗口适配、100% / 125% 完整布局 | 较早集成二进制的 21 项检查中通过，原始日志保留；未冒称在最终二进制上全量重跑 |
| 150% 全尺寸 | 一项失败、一项跳过，见保留限制；未改门槛 |
| 安装与离线资源 | `cmake --install` 退出 0；清理 PATH 中 SDK 路径，取消 Qt 插件/QML 路径变量后，包内应用原生卡片 QA 退出 0，三项 passed 均为 true，无超时/强杀 |
| 包内依赖和许可 | Qt/QML 加载轨迹没有 SDK 路径，插件均从包内加载；应用 SHA 与最终测试一致，Source Han 许可 SHA 与官方原件一致 |

完整卡片原件较大，仓库保存带原件 SHA 的摘要，不将摘要冒充完整原始报告。结构与字段见 [manifest.json](ui-refresh-20261029/manifest.json)。最终安装包位于本机 `build/ui-refresh-20261029/package/`，`VERSION.txt` 指向代码提交 `e84de51`；不是新增的外部分发或公开科学认证。

已人工查看并归档的 [概览](ui-refresh-20261029/overview-100.png)、[完整配置](ui-refresh-20261029/configuration-125.png)、[涡轮](ui-refresh-20261029/turbine-forward.png)、[双方案小窗口](ui-refresh-20261029/paired-760x640.png) 和 [教学大字](ui-refresh-20261029/studio-920x650-teaching.png) 均来自最终二进制。[首次集成的风洞总览](ui-refresh-20261029/wind-tunnel-overview-initial-integration.png) 明确单列较早二进制身份；不作为最终构建的重复验证。

## 后续五轮复核修正

用户追加的五轮工程复查见 [REV-078](../reviews/REV-078.md)。复查修复了浅色渲染错误提示对比度、大字模式固定文字区域截断，以及 CMake 重复解析完整 QA 报告导致的超时。旧教学 Widget 截图还存在本机 OpenGL 文字层合成缺失，因此该旧截图不再作为完整文字呈现的充分证据；新归档保留帧缓冲与实际原生窗口截图。上文历史测试结果和限制没有改写，最新代码、发布构建、RED/通过回执及未关闭项以 REV-078 为准；仍未经独立复核。
