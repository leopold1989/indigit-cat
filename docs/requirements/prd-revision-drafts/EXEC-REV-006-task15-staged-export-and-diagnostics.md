# EXEC-REV-006 Task15 分阶段导出与渲染进程诊断

- 状态：2026-11-04 依据用户授权实施（“由你判断……”；“如果是因为存储限制失败，调高存储限制”；“我不希望再出现用例时间限制导致超时任务失败……请你看情况调整下”）。
- 前序：[EXEC-REV-005](EXEC-REV-005-task15-chunked-cdp-transfer.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 6 次运行事实

phase `current-candidate-task15-acceptance-20261104T084217Z`，HEAD `8473b3ca`，复核记录 R8，只运行 1 次、未重试；lease 已消费。结果 **FAIL**（exit 5），非用例超时。

- 错误：`deferred export failed at stage probe-timeout: CDP command timeout: Runtime.callFunctionOn`。阶段探针本身 10 s 无响应，说明页面主线程阻塞或渲染进程已丢失；EXEC-REV-005 的阶段标签未能取得。
- 代理与文件时间线：cadence 约 16:43–17:09；17:09:39 reset、17:09:44 cancel；17:09:45–17:10:49 独立读取 `batch_0..batch_614`（每条约 100 ms），之后无网络流量；`error.json` 17:24:55 写出。其间页面需完成终态克隆、traffic flush（约 2,500 条记录解析）及一次约 154 MB 的 `JSON.stringify`。
- 原始代理总量：batch artifacts 1407 次 / 55.4 MB；run GET 632 次 / 22.8 MB；command POST 623 次 / 22.7 MB。
- 离线复现（本会话 `files/cdpbench`，非仓库产物）：以第 6 次记录响应驱动真实 observer 与 native client，约 5 s、峰值约 613 MiB 完成；空闲产品在真实 GPU 上 105 fps、堆 12 MiB。离线不能复现阻塞。
- 渲染进程 JS 堆上限实测 3586 MiB；指针压缩笼限制下 `--max-old-space-size` 无效。因此“调高存储限制”在此不适用：不能通过参数提高该上限，观测器既有 1 GiB 文件上限等未触发。
- `downloads\` 中 0 字节 `.crdownload` 与 4,879 字节 `Cr24` 文件来自 Chrome 后台组件/CRX 下载（`Browser.setDownloadBehavior` 作用于整个浏览器），不是产品行为；本次未触发下载计数上限，不修改。

推断（未证实）：终态导出在单个渲染任务内同时持有已解析流量、视图与完整导出字符串，渲染进程接近堆上限后 GC 抖动或 OOM 崩溃；omowright 在标签崩溃后销毁会话，所有挂起命令超时。第 6 次没有堆或目标遥测，无法区分崩溃与长时间阻塞。

## 2. 修订（仅测试 harness `workbench/tests/native-ui-integration.browser.test.mjs`）

| 项 | 原行为 | 新行为 |
|---|---|---|
| 终态导出 | 一个 `page.evaluate` 完成独立读取、flush、整体序列化，再分块拉取一个大字符串 | 独立 CDP 命令依次执行 `independent-read`、`traffic-flush`、`serialize-meta`、`terminal`、每个 `capture`、每批 64 条 `shipping`、`release`；每部分单独序列化、≤4 Mi 字符分块拉取，拉取后释放页内引用 |
| 完整性 | 单对象解析 | 元数据声明 capture 数与 shipping 数，汇总后数量不符即失败；数据内容、断言和后续校验不变 |
| 诊断 | 仅阶段探针 | 每阶段前以 ≤10 s 有界 `Runtime.getHeapUsage` 采样；失败时以浏览器级 `Target.getTargets` 与 `SystemInfo.getProcessInfo`（≤10 s）记录页面目标与渲染进程，写入 `export-diagnostics.json` 并附摘要到错误信息 |

每个阶段各自受 CDP 300 s 上限约束，不再要求全部工作在一次命令内完成；用例 10800 s、监督 11100 s 与其他预算不变。导出失败仍立即判失败，不重试。

## 3. 验证与边界

- `node --check` 通过；Node `native-observer-capture`、`task15-tool-binding`、`task15-matrix-binding` 33/33；Python `tests/test_task15_*.py` 70/70。离线核实 `Runtime.getHeapUsage`（需页面 session）、`Target.getTargets`、`SystemInfo.getProcessInfo` 可用。实际 UI 验收待第 7 次单次运行。
- 若第 7 次仍失败，`export-diagnostics.json` 的堆轨迹与目标/进程状态仅辅助研判崩溃、堆耗尽或阻塞，可能仍无法确定根因；据此再定下一修订，不自动重试。
- 复核（gpt-6.1-sol/high，静态只读）：APPROVE_WITH_FINDINGS。P2 既存缺口（shipping 记录校验在失败标志范围外，可致清理阶段再次导出）已修正；P3 诊断判别能力表述已收窄。
