# REQ-057 发动机视觉与运动增量交付

五轮 UI 复核已先以 `cf51dc0` 推送 main，记录见 [REV-078](../reviews/REV-078.md)。本文件记录用户随后追加的发动机增强，不把前五轮复查冒充对本增量的五次复查。

需求 [REQ-057](../requirements/REQ-057.md)，实施 [DES-059](DES-059-engine-visual.md)。代码提交 `5bb777e56dae79e8aa5b22ce331ecc67deb8d184`；主会话协调，cpp-implementer / GPT-6.1 Sol 实现三个登记文件。所有新增参数均为 assumed 展示参数，科学状态仍为 unvalidated；**未经独立复核**。

## 已交付行为

- 外部传动轮辐、旋转标记和飞轮与既有曲轴相位同步，凸轮轮以半速旋转；装配态也能播放可见的外部机构。
- 剖切/爆炸态增加蓝色进气、橙色排气路径标记及黄色点火提示，可整体关闭。提示读取既有气门事件/冲程；点火提示的前 30° 窗口是 assumed 教学参数。它们不是粒子输运、燃烧温度、流量或功率结果。
- 教学速度 5/15/30 RPM，默认 15；切换速度不跳相位。90° 单步先暂停；相位滑块定位也暂停；切换结构或车身暂停教学计时器。全部新运动共用相位，没有另起随机或墙钟动画。
- 元数据记录 v2 展示身份、teachingRpm、teachingEffectsEnabled 和过程示意的边界。正文 11 pt / 教学 16 pt、920×650 最小窗口和完整科学说明保留。

`cylinderPose` 函数原文的 SHA-256 在基线与实现后均为 `9c549bc601d9d2b3b8382e99edddc168f14878f3e82e5ffd81ce56cf91b101d2`。未修改原有机构公式、车辆求解器、数据、CFD 或冻结门槛；代码路径比较见 [source-integrity.json](engine-visual-20261029/source-integrity.json)。涡轮仍是静态结构，不新增虚构的涡轮/曲轴转速比例。

## 实际验证

| 检查 | 结果 |
|---|---|
| 固定 Qt/MinGW 桌面及模型测试目标构建 | 退出 0；无新增依赖 |
| 全工程 format-check | 退出 0 |
| scene.studio_model | PASS，0.02 s；保留原连杆/曲柄/配气检查，增加教学时钟、步进、循环、事件及非法输入检查 |
| desktop.model_studio | PASS，12.94 s；47 组截图/状态，所有实际 QPainter 文字边界合格 |
| desktop.inspection_qa | PASS，20.03 s；工作台打开/关闭/重开，原实验及来源账本保持不变 |
| 以上定向 CTest | **3/3 PASS，33.00 s**；[原始日志](engine-visual-20261029/focused-ctest.log) |
| SDK 隔离的 150% 工作台 | 安装包启动退出 0，无超时；47 组 capture 的 DPR=1.5，字体均为 Source Han Sans SC VF，所有文字边界合格 |

原生 QA 实际比较：装配态 30°/120° 的像素变化；剖切/爆炸态在 10°/270°/450° 时流程提示开关的像素变化；同相位重新定位后的逐像素一致；播放推进、暂停像素不变、三个速度、90° 循环单步和对象切换停止计时。不是只检查控件属性。

已人工查看 [装配态](engine-visual-20261029/assembled-native.png)、[剖切与点火提示](engine-visual-20261029/cutaway-cues-native.png)、[爆炸态](engine-visual-20261029/exploded-native.png)、[最小窗口教学大字](engine-visual-20261029/minimum-teaching-native.png) 及 [150% 教学控件](engine-visual-20261029/minimum-controls-150-native.png)。这些为真实 QScreen 原生窗口截图，未编辑图像。

## 身份、安装与复现

测试及安装包可执行文件 SHA-256 相同：`f3fa7c4959a4b88ad4468c9bf295c43032929ca9f66b7f94ab9b08135f54aad5`。安装包 VERSION 指向代码提交 `5bb777e`。本次是 **BUILD_TESTING=ON 的开发验收包**，不能冒充不含测试模块的发布包；上一轮 BUILD_TESTING=OFF 证据只属于 REV-078 对应版本。

安装包检验将 PATH 限为 Windows 系统目录，清除 Qt/QML 搜索路径；加载的插件均来自包内。原始进程回执、QA 和摘要见 [package-validation.json](engine-visual-20261029/package-validation.json) 及 [manifest](engine-visual-20261029/manifest.json)。该检查只覆盖造型工作台，不能关闭 REV-078 的主界面 150% 全尺寸缺口。

本机程序：`build/engine-visual-20261029/package/bin/vehicle_desktop.exe`，直接启动后从顶栏进入「造型与发动机」，或传入 `--model-studio`。完整构建、截图与运行输出在 `build/engine-visual-20261029/`；仓库只归档选定原件及散列，不提交二进制。通用构建/操作步骤见 [MODEL_STUDIO](../MODEL_STUDIO.md)。

## RED 证据与限制

实现子代理在添加功能前记录过两次失败：v2 身份断言的运行失败，以及缺少 advanceTeaching/teachingCue API 的编译失败；它只保留了会话工具回执，没有落盘原始日志。本仓库的 [实现交接记录](engine-visual-20261029/worker-handoff.md) 明确是该回执的文字转录，不当作原始运行文件。主会话新构建与上述通过结果有原始日志可审计。

本次主会话做了实际 diff、数据边界和原生画面复查；当前账号对现行 DeepSeek V4 Flash 的拒绝已在 REV-078 实测，因此本增量没有跨家族独立 APPROVE。未做燃烧、CFD、实机配气接触、端到端帧率或跨 GPU 科学验证。教学时钟沿用每次事件最大 0.1 s 的推进上限，重负载下不承诺与墙钟严格同速。PNG/JSON 仍不是跨文件原子保存；原有限制未改写为已解决。
