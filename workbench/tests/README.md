# Workbench 检查

使用项目锁定的 Node、npm 与 Python 3.12.6。`WORKBENCH_PYTHON` 可选，用于选择 Python 可执行文件；不设置时在 PATH 上查找（Windows `python`，Linux/macOS `python3`）。

```sh
cd workbench
npm ci
npm run check
```

检查包含 TypeScript 编译、Node 测试和 Python 参考测试。19 个旧 `.test.mjs` 中，默认运行 observer capture、Task 15 tool/matrix binding、proxy export deadline 四个文件。其余 15 个原生/浏览器 QA 文件通过 [测试入口](run-tests.mjs) 逐一报告原因，保留原启动入口和断言。其中一些绑定 Windows 工具或原生二进制，另一些要求独立的受控发布件、浏览器或一次性运行授权，不能靠一个空环境假装跑过。Node 断言和未运行的独立 QA 文件分开计数。

`native-client.test.ts` 的浏览器索引测试在所有平台运行；其余七项需要 Windows 的 pywin32、MinGW、`taskkill` 和 `rtk`，缺平台或 `rtk` 会打印跳过原因。Windows 实际运行前设置 `WORKBENCH_RUNTIME_SITE` 和 `VEHICLE_WORKER_BINARY`；如 MinGW 不在项目的 `tools/qt/Tools/mingw1310_64/bin`，设置 `WORKBENCH_MINGW_BIN`。有匹配环境时可直接调用原始 QA 入口，默认检查不会替它签发权限或复用旧回执。

Qt 对照合同中的候选 SHA-256 基于 CRLF 规范化的文本，以兼容最初审阅的 Windows 检出及当前 LF 检出。原始历史哈希保持不变；定位到当前 Qt 源码中的声明、动作和守卫，仍验证真实行、锚点、动作归属和源码哈希。此检查不运行 Qt 或物理求解器。
