# Workbench 检查

使用[项目锁定的工具链](../../docs/ENVIRONMENT.md)。`WORKBENCH_PYTHON` 可选择 Python 3.12.6 的路径，默认在 PATH 上查找（Windows `python`，Linux/macOS `python3`）。

<a id="native-evidence"></a>

## 为完整检查准备原生展示证据

[车窗检查](window-closeout.test.ts)与[灯腔检查](lamp-display.test.ts)会读取本次 `studio.display` 生成的原件。请从仓库根目录开始，用同一份检出和独立构建目录完成下列步骤。任一步失败就停止，避免读取上次遗留的文件。内部原创车身仅用于本地检查，生成的包不要提交或分发。

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON -DVEHICLE_INTERNAL_ORIGINAL_BODY=ON
cmake --build build --target vehicle_studio_display_tests vehicle_studio_assembly_tests vehicle_studio_display_export
ctest --test-dir build --no-tests=error -R '^studio\.(assembly|display)$' --output-on-failure
```

在同一个终端选择对应的命令。切换到 `workbench` 之前先绑定绝对路径。若使用其他构建目录，请同步调整路径。

```powershell
$qa = (Resolve-Path './build/studio-display-qa').Path
$env:GT405_S05_EVIDENCE = "$qa/window-closeout.json"
$env:GT405_S06_EVIDENCE = "$qa/lamp-tail.json"
$env:GT405_S06_PACKAGE = "$qa/design-A"
$env:WORKBENCH_STUDIO_EXPORT = (Resolve-Path './build/vehicle_studio_display_export.exe').Path
```

```sh
qa="$PWD/build/studio-display-qa"
export GT405_S05_EVIDENCE="$qa/window-closeout.json"
export GT405_S06_EVIDENCE="$qa/lamp-tail.json"
export GT405_S06_PACKAGE="$qa/design-A"
export WORKBENCH_STUDIO_EXPORT="$PWD/build/vehicle_studio_display_export"
```

## 运行检查

```sh
cd workbench
npm ci --ignore-scripts --no-audit --no-fund
npm run check
# 另行验证原生导出、取消与重新加载
node --test tests/studio-export.integration.ts
```

`npm run check` 依次执行 TypeScript 编译、Node 测试和 Python 参考测试。[测试入口](run-tests.mjs)从本目录发现 `*.test.ts` 与 `*.test.mjs`。需要专门环境或授权的文件列在 `separateQa` 中，逐一输出 `SKIP QA file` 及原因，不计入 Node 断言数。具体名单以当前提交和运行日志为准。

[造型会话单测](studio-session.test.ts)属于默认发现范围。[导出集成测试](studio-export.integration.ts)和[浏览器集成测试](studio-browser.integration.mjs)有独立入口，默认命令不执行。检查展示功能前先确认[工作室的导出器和服务](../../docs/THREE_WORKBENCH.md#studio)可用。

`native-client.test.ts` 的浏览器索引测试在所有平台运行；其余七项需要 Windows 的 pywin32、MinGW、`taskkill` 和 `rtk`，缺平台或 `rtk` 会打印跳过原因。Windows 实际运行前设置 `WORKBENCH_RUNTIME_SITE` 和 `VEHICLE_WORKER_BINARY`；如 MinGW 不在项目的 `tools/qt/Tools/mingw1310_64/bin`，设置 `WORKBENCH_MINGW_BIN`。有匹配环境时可直接调用原始 QA 入口，默认检查不会替它签发权限或复用旧回执。

Qt 对照合同中的候选 SHA-256 基于 CRLF 规范化的文本，以兼容最初审阅的 Windows 检出及当前 LF 检出。原始历史哈希保持不变；定位到当前 Qt 源码中的声明、动作和守卫，仍验证真实行、锚点、动作归属和源码哈希。此检查不运行 Qt 或物理求解器。
