# EXEC-REV-012 Task15 动态用例切换：先退出动态模式再设置零坡度

- 状态：2026-11-04 依据用户持续委派实施。
- 前序：[EXEC-REV-011](EXEC-REV-011-task15-browser-zoom-accelerator-delivery.md)。
- 科学状态：`unvalidated`；**未经独立复核**（本轮只能使用 GPT 家族复核）。

## 1. 第 12 次运行事实

phase `current-candidate-task15-acceptance-20261104T133226Z`，HEAD `a88443c9`，复核记录 R14；只运行 1 次，未重试，lease 已消费。外层时间 21:32:34–22:05:06（UTC+8），结果 **FAIL**（returnCode 5，子进程 exitCode 1），`timedOut=false`、`cleanupConfirmed=true`、`ownedJobActiveAfterCleanup=0`。不是时间、磁盘或内存上限错误。

- 真实缩放矩阵已执行：`images.json` 保存 32 张带 zoom 元数据的截图（100%/200% 各 16 张），覆盖两个尺寸、两个主题、四个页面位置；缩放断言未失败。这里只声明测量与截图产出，不代替人工视觉验收。
- 已保存 extended-ice、extended-ev、legacy-ice、legacy-ev、dynamic-bsfc 五份 `task15-*.rows.json`。下一 specimen 为 dynamic-rate。
- 首个失败为 `Element is disabled`；栈定位 harness 动态用例配置分支的 `act('fill',field('roadGrade'),'0')`。`actions.json` 记录新实验按钮点击后 runId/generation 清空，坡度输入仍为 `0`、`disabled:true`；未进行 dynamic-rate admission。

## 2. 根因与修订

产品 `config-panel.ts` 的 `fieldUnavailable` 明确规定：dynamic 从完整文件读取，演示数值字段全部禁用。新实验保留配置；从 dynamic-bsfc 开始 dynamic-rate 时，模型仍为 dynamic。原 harness 在选择模型前就填写坡度，违反了合法 UI 操作顺序。产品 `ConfigurationState.draft` 也明确要求非零坡度时先切回扩展/旧版、设零，再选择 dynamic。

仅在动态 specimen 分支第一步增加 `act('select',field('model'),'extended')`，之后沿用零坡度、single、dynamic、combustion、导入当前 specimen 文件、等待已导入和原生 admission/readback。该步骤通过正常用户控件执行并保留操作日志；不修改禁用属性、产品代码、原生参数或接受判据，不跳过任何用例。

时限、资源上限、单次启动约束及 Task20 HOLD 不变。完整 happy 未通过，failure 尚未执行。

## 3. 验证与边界

针对性 Node harness 绑定测试及 Python `test_task15_*.py` 结果以本轮执行日志为准；本次修复不改变物理模型。完整动态切换及后续义务仍需新签发的单次 happy 实际执行，不能沿用第 12 次失败作为通过证据。
