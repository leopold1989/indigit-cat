# Workbench 检查

使用项目锁定的 Node、npm 与 Python 3.12.6。`WORKBENCH_PYTHON` 可选，用于选择 Python 可执行文件；不设置时在 PATH 上查找（Windows `python`，Linux/macOS `python3`）。

```sh
cd workbench
npm ci --ignore-scripts --no-audit --no-fund
npm run check
```

`npm run check` 依次执行 TypeScript 编译、Node 测试和 Python 参考测试。[测试入口](run-tests.mjs)从本目录发现 `*.test.ts` 与 `*.test.mjs`。需要专门环境或授权的文件列在 `separateQa` 中，逐一输出 `SKIP QA file` 及原因，不计入 Node 断言数。具体名单以当前提交和运行日志为准。

[造型会话单测](studio-session.test.ts)属于默认发现范围。[导出集成测试](studio-export.integration.ts)和[浏览器集成测试](studio-browser.integration.mjs)有独立入口，默认命令不执行。检查展示功能前先确认[工作室的导出器和服务](../../docs/THREE_WORKBENCH.md#studio)可用。

`native-client.test.ts` 的浏览器索引测试在所有平台运行；其余七项需要 Windows 的 pywin32、MinGW、`taskkill` 和 `rtk`，缺平台或 `rtk` 会打印跳过原因。Windows 实际运行前设置 `WORKBENCH_RUNTIME_SITE` 和 `VEHICLE_WORKER_BINARY`；如 MinGW 不在项目的 `tools/qt/Tools/mingw1310_64/bin`，设置 `WORKBENCH_MINGW_BIN`。有匹配环境时可直接调用原始 QA 入口，默认检查不会替它签发权限或复用旧回执。

Qt 对照合同中的候选 SHA-256 基于 CRLF 规范化的文本，以兼容最初审阅的 Windows 检出及当前 LF 检出。原始历史哈希保持不变；定位到当前 Qt 源码中的声明、动作和守卫，仍验证真实行、锚点、动作归属和源码哈希。此检查不运行 Qt 或物理求解器。
