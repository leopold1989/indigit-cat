# EXEC-REV-010 Task15 图表行（QTP-0161/0165/0166/0770）断言改为实际 GUI 观察历史契约

- 状态：2026-11-04 依据用户委派实施（“由你判断task15是否需要完成，如果完成则继续下一个任务”）。
- 前序：[EXEC-REV-009](EXEC-REV-009-task15-node-heap-and-fatal-report.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 10 次运行事实

phase `current-candidate-task15-acceptance-20261104T121344Z`，HEAD `7175413d`，复核记录 R12，只运行 1 次、未重试；lease 已消费。结果 **FAIL**（exit 5，harness `exitCode 1`，`timedOut=false`）。

- EXEC-REV-009 生效：harness 命令记录 `jobMemoryBytes` 34359738368；未再出现堆耗尽，extended-ice 终态导出完成。`memory-samples.ndjson` 共 311 条，已观测 harness `heapUsed` 最大约 212 MiB、`rss` 最大约 388 MiB（观测值，非峰值保证）。
- 首个失败断言（`error.json`）：`QTP-0161: extended-ice A native-only graph contract`，`false !== true`。harness 规则为 `cell.text.includes('native')&&cell.text.includes('600')`，适用于 QTP-0161/0165/0166/0770。
- 实际渲染（`domain-display-only.json`）：QTP-0161/0165/0166 为 `SpeedPlot 2 / 600 速度观察 · 2 / 600 温度观察 · km/h / °C · 5/10/20 s 显示窗`；QTP-0770 为 `Card 2 / 120 GUI 观察 · km/h · 等间距趋势`。
- 这是该行检查首次被执行到（前 9 次运行均在更早位置失败）。harness 停在首个失败，后续断言未执行。

## 2. 判断

- 事实：该规则与产品文本在同一 WIP 提交 `2d260f98` 中引入。产品 `workbench/src/ui/physics-panel.ts` `case 'chart'` 只输出 GUI 观察历史（SpeedPlot 600 点 / Card 120 点），无匹配历史时输出 `unavailable · …不从 journal 补造`；文本从不含 `native`。QTP-0770 为 120 点卡片历史，永远不含 `600`。
- 事实：产品单元测试 `workbench/tests/physics-panel.test.ts`（“history trace rows require matching real GUI state…”）规定的契约是“只有实际匹配的运行 / 代 / 侧 GUI 历史才 available，不伪造”。
- 结论：harness 规则对 QTP-0770 不可满足、对其余三行要求了产品契约之外的字样，属 harness 期望错误，不是产品缺陷。修正 harness，不改产品。

## 3. 修订（仅 harness 该分支，加一个可单测的纯函数）

期望值不取自被测单元格本身，而取自已接受样本与另一 GUI 表面：`collectRows` 额外读取实际渲染的界面历史面板（`telemetry.ts` 的 `[data-history-kind]`：`card120` / `speedplot600`，带 `runId`、`generation`、`retained`、`thermalRetained`）；纯函数 `expectedChartRow(number, runId, generation, side, panels)` 以当前接受样本 `view.job.runId`、`current.generation` 和该侧是否存在于 `current.sides` 计算期望。两处均由 `main.ts` 以同一 `histories.forGeneration(runId, sample.generation)` 渲染。

| 情形 | 新断言 |
|---|---|
| 该侧在已接受样本中存在 | 必须找到同 run/代/侧的两个历史面板，且计数在界内（Card 1…120；SpeedPlot 速度 1…600、温度 0…600；`side.extended===null`（legacy）时温度必须为 0）；单元格 `available` 必须为 `'true'`；文本必须与按面板计数拼出的全文完全相等：QTP-0161/0165/0166 `SpeedPlot n / 600 速度观察 · m / 600 温度观察 · km/h / °C · 5/10/20 s 显示窗`，QTP-0770 `Card n / 120 GUI 观察 · km/h · 等间距趋势` |
| 该侧不存在 | 单元格 `available` 必须为 `'false'`，文本须含 `不从 journal 补造`；即使有面板声称该侧也不接受 |

面板丢失、属于其他代或计数越界时，期望仍为 available 且断言失败，不会以“unavailable”通过。新增单测 `chart rows bind to actual GUI history panels…`（`workbench/tests/task15-tool-binding.test.mjs`）覆盖 legacy 零温度、extended 正温度、legacy 非零温度拒绝、面板丢失/错侧/错代、缺失侧不伪造。

离线回放：第 10 次运行记录中 A/B 两侧四行文本（SpeedPlot 2/2、Card 2）符合该格式；同一记录中其余可由文本判定的行规则（QTP-0019/0024/0037/0040/0158/0159/0160/0293/0294/0731/0732/0746 及占位文本检查）均通过。该记录未保存面板数据集，面板计数相等性与依赖实时视图的规则仍待第 11 次运行。

未改变：时限（用例 10800 s、solver 3600 s 等，第 10 次运行约 28 min，余量充足）、资源上限、cadence、导出、其他行断言、产品代码、核验与科学状态判定。不重试任何阶段或整次运行。

## 4. 验证与边界

- `node --check` 通过；Node harness 绑定测试 34/34（新增 1）；`physics-panel.test.ts` 5/5；Python `tests/test_task15_*.py` 71/71。实际 UI 验收待第 11 次单次运行。
- 本行断言只核对行文本与实际历史面板计数一致及容量界；面板点值与接受观察账本的逐点一致性由既有 `checkGuiHistory`（cadence131/611、reset 场景）覆盖，不在本行断言范围内。
