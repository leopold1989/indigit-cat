# Fastback 工作室与实验工作台 · 十套交互提案

基线为 [main 的 cc88636e](https://github.com/leopold1989/indigit-cat/commit/cc88636e10c6f28773bb3351a221b7a34d5b8e93)。先看[交互稿](index.html)，再根据问题选方向。切换方案保留各自演示状态，点击“重置”只还原当前方案，刷新还原全部。十套提案不接入工作室数据、用户文件或服务。无需安装新依赖。

## 建议先做什么

在 1037 × 921 的窗口，原布局先展示回放、机盖和曲轴等操作。要输入高度，必须在右栏继续向下找。第一步让选中的任务决定工具栏内容，保留视图、版本、手动锁、错误和未应用的尺寸。第二步把 A/B 对照移到车尾附近。实验复盘与设计证据分开处理，避免把通用车体的实验读数当作尾唇证据。

建议以 **01** 为编辑入口，用 **04** 评审造型，在实验工作台用 **09** 复盘，再用 **10** 确认版本和证据。全屏审阅与新手引导按需打开。改动量按现有代码做相对估计，操作耗时和误操作率仍需通过用户试用测量。

| 编号 | 可试的操作 | 取舍与检查点 | 改动量 |
| --- | --- | --- | --- |
| [01 专注工作室](index.html#01) | 将高度设为 32 mm，应用，再撤销 | 切组多一次点击。保留版本、手动锁和草稿 | 低 |
| [02 全屏评车](index.html#02) | 切换三种镜头与明暗背景 | 给车身更多空间，尺寸编辑另开。保留版本 | 中 |
| [03 工程图板](index.html#03) | 选择高度、跨度或仰角，输入数字并看标注 | 适合精调。示意图不按比例，尺寸看记录 | 中 |
| [04 同镜头对照](index.html#04) | 拖动或点选分割线，切换并排再返回 | 放大局部差异。保留分割位置并列出 B 减 A | 中 |
| [05 版本合成台](index.html#05) | 分别选择高度和跨度的来源，确认或撤销 C | 信息密度高。修改选择后，旧确认应失效 | 高 |
| [06 三步引导](index.html#06) | 选 B、核对限制，再退回上一步 | 新用户可逐步理解任务，熟练用户可直接回到设计 | 低 |
| [07 机构讲台](index.html#07) | 选择气缸，切换分解，按 90° 前进 | 突出同相活塞。简图不能给出发动机性能 | 中 |
| [08 风洞扫描台](index.html#08) | 固定风速切换后翼，再设为零来流 | 用同一速度看载荷差。烟线是插图，不含压力场 | 中 |
| [09 联动回放台](index.html#09) | 点击曲线，逐帧核对两车速度和位移差 | 两条曲线与时间条用同一采样点。图册只展示下采样结果 | 中 |
| [10 证据检查单](index.html#10) | 查看缺项，模拟改尺寸并还原 | 需要维护依据与版本的关系。未知保持未知，旧算例标为需重算 | 低 |

## 已接入工作室的范围

真实入口在 [工作室说明](../../../docs/THREE_WORKBENCH.md#studio)。仅 01 的可切换布局、工具分组、编辑指引、未应用提示和键盘操作接入了 `/studio`。默认布局保持可用。比较、检查、原生展示、编辑、撤销和重做仍由既有模块处理。专注布局收起的说明可从顶栏展开；进入时默认打开尾唇组，可用退出按钮或 Esc 离开。宽度不超过 860 CSS 像素时，版本与控件移到画布下方，选工具后将其滚入视口。

概念车身、悬浮标注、图内调节器及版本缩略图只在此图册显示。其余九个方向展示拟议的交互和视觉组织，项目中已有的类似功能继续沿用现有实现。图册跨页导航不会合并不同方案的样本。切换到 10 时显示固定的 C 示例，和在 05 选择的演示值彼此独立。

## 数据与视觉依据

- 图中车身由内置工具参照项目原创 Fastback 展示视图生成。见[三幅素材的完整提示词](ART-DIRECTION.md)。[展示锚点](../../../workbench/src/studio-motion.ts)给出展示用轴距 2.8 m。它不构成厂家规格。
- 01、03 的演示范围为高度 5–80 mm、跨度 200–1600 mm、角度 0–30°。为便于演示使用较粗的步长。产品界限、单位转换和校验仍由原编辑器负责。[集成示例](../../../workbench/src/studio-design/integration.ts)提供对照尺寸。示例 A 高 25 mm、跨度 1100 mm，B 高 40 mm、跨度 1200 mm。手动候选与集成示例来源不同。
- 07 是自绘机构示意。08、09 使用[工作台通用模型](../../../workbench/src/model.ts)生成的离线结果。08 比较无翼与仅后翼，来流每 1 m/s 取一点，共 81 点。09 将 A 的配置复制给 B，只将质量由 1450 kg 改成 1400 kg。30 s 内的 601 个输出点每五点取一个，保留首尾共 121 帧。均未与尾唇几何联算。
- 10 中示例 C 的组件质量为 0.001 m³ × 2700 kg/m³ + 0.30 kg = 3.00 kg。输入为 `assumed`，演示计算为 `estimated`。缺少尾门间隙和阻力证据。科学状态保持 `unvalidated`。

按任务组织工具参考 [Blender Workspaces](https://docs.blender.org/manual/en/latest/interface/window_system/workspaces.html)，就近操作参考 [Autodesk Alias](https://help.autodesk.com/cloudhelp/2026/ENU/Alias-Interface-and-General-Tasks/files/GUID-56AB3624-1EE1-4814-8B8F-2538781D5AEA.html)。同镜头与差值表参考 [Onshape 版本比较](https://cad.onshape.com/help/Content/Document/compare.htm)，同步回放参考 [MathWorks Simulation Data Inspector](https://www.mathworks.com/help/simulink/ug/replay-data-in-the-simulation-data-inspector.html)。拖动之外提供可点击、数值或步进方式，参照 [W3C 拖动操作说明](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html)。这些是设计依据，尚未完成正式无障碍合规评估。

## 验证和打包

以下命令在本目录使用项目锁定的 Node.js 24.20.0。核对数据前先按[工作台说明](../../../docs/THREE_WORKBENCH.md)构建前端。显式移除 `--check` 才会重新生成 `samples.js`。

```powershell
node --test gallery.test.mjs
node build-samples.mjs --check
node bundle.mjs "$env:TEMP/fastback-ui.html"
python -m http.server 45912 --bind 127.0.0.1
```

用 Vessel 打开 [图册](http://127.0.0.1:45912/) 和[浏览器检查](http://127.0.0.1:45912/checks.html)。检查页通过同源 iframe 操作图稿，标题显示结果。真实工作室另跑[专注布局检查](../../../workbench/tests/README.md#studio-focus)。使用其他端口时以服务回执为准。退出预览可在服务终端按 Ctrl+C。
