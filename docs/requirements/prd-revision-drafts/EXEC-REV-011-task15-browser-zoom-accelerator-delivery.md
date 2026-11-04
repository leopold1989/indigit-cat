# EXEC-REV-011 Task15 真实浏览器缩放：Ctrl+0/Ctrl+= 改为 Chrome 可处理的原始 Windows 按键事件

- 状态：2026-11-04 依据用户委派实施（“由你判断task15是否需要完成，如果完成则继续下一个任务”）。
- 前序：[EXEC-REV-010](EXEC-REV-010-task15-chart-row-contract.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 11 次运行事实

phase `current-candidate-task15-acceptance-20261104T125430Z`，HEAD `cdb1e40f`，复核记录 R13，只运行 1 次、未重试；lease 已消费。harness 命令约 28 min（20:54:51–21:23:13，UTC+8），`timedOut=false`，结果 **FAIL**（exit 5，harness `exitCode 1`）。非时限、非存储、非内存（最后采样 `heapUsed` 约 205 MB、`rss` 约 367 MB）。

- EXEC-REV-010 生效：图表行（QTP-0161/0165/0166/0770）及之前的断言全部通过。
- 首个失败断言（`error.json`）：`verifyGenuineZoom` 的 `genuine zoom must change devicePixelRatio`，位于 `shippingMatrix` 1366×900 light 的 200% 场景。此前 1366 light 100% 场景的 4 张截图已保存（`images.json` 记录 base/actual 均为 `dpr 1`、1366×900）。
- 这是缩放矩阵首次被执行到；harness 停在首个失败，后续矩阵与断言未执行。

## 2. 判断

- 事实：harness 以 `--headless=new` 启动 Chrome 156.0.8078.80，并用 omowright `page.locator('body').press('Control+=')` 连按 5 次；失败时 `devicePixelRatio` 仍为 1，即浏览器缩放未改变。
- 事实（隔离实验，同一 `chrome.exe`、临时 profile、`--headless=new`，非 Task15 运行）：经 CDP `Input.dispatchKeyEvent` 发送 `rawKeyDown`/`keyUp`、`modifiers:2`（Ctrl）、`key '='`、`code 'Equal'`、`windowsVirtualKeyCode/nativeVirtualKeyCode 187`（VK_OEM_PLUS）各 5 次后，同一物理窗口内 `innerWidth/innerHeight` 1350×805→675×402、`devicePixelRatio` 1→2、`visualViewport.scale` 保持 1；再发送 Ctrl+`0`（VK 48）恢复为 1350×805、`dpr 1`。即 Chrome 浏览器级缩放加速键确实处理了该事件。
- 推断：omowright 的 `press` 生成的按键事件未被 Chrome 当作浏览器缩放加速键处理（未逐字段核实其生成内容）。缩放本身可用，问题在 harness 的按键投递方式。
- 结论：harness 投递错误，不是产品缺陷；冻结的“真实浏览器 100%/200% 缩放、非 DPR/页面缩放替代”要求不变。

## 3. 修订（仅 harness 缩放矩阵，加一个可单测的纯函数）

- 新增导出纯函数 `browserZoomAcceleratorEvents(accelerator)`：只登记 `Control+0`（`key '0'`、`Digit0`、VK 48）与 `Control+=`（`key '='`、`Equal`、VK 187），返回 `rawKeyDown`、`keyUp` 两个 Ctrl 修饰事件；未登记键抛错。
- `shippingMatrix` 中 4 处 `page.locator('body').press('Control+0'|'Control+=')` 改为对同一页面会话依次 `Input.dispatchKeyEvent` 上述事件；200% 仍为 5 次 Ctrl+=。
- 每个场景在 Ctrl+0 后新增断言 `base.dpr === 1`（`Ctrl+0 restores 100% browser zoom …`），防止上一 200% 场景残留缩放而让 100% 截图冒充。
- `verifyGenuineZoom` 全部条件不变（DPR 比值、CSS 视口比值、页面缩放=1、物理视口固定）；截图元数据 `mechanism` 改为如实描述投递方式。
- 新增单测 `browser zoom accelerators are raw Windows Ctrl key events …`（`workbench/tests/task15-tool-binding.test.mjs`）。

未改变：时限（用例 10800 s、solver 3600 s 等，第 11 次运行约 28 min，余量充足）、资源/存储上限、cadence、导出、其他行断言、产品代码、核验与科学状态判定。不重试任何阶段或整次运行。

## 4. 验证与边界

- Node harness 绑定测试 35/35（新增 1）；Python `tests/test_task15_*.py` 71/71。上述隔离实验验证了同一事件序列在该 Chrome 版本中触发真实缩放；在完整 Task15 页面上的效果待第 12 次单次运行。
- 该投递经 CDP 进入浏览器，不是物理键盘或操作系统输入；它证明的是 Chrome 浏览器级缩放（DPR 与 CSS 视口随缩放变化、页面缩放不变）下的界面表现，不覆盖操作系统辅助功能或物理按键路径。
