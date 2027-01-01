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

## Studio G11 / G12 证据目录

这些测试默认将报告写入本次进程独有的系统临时目录，不再假定 `/data1` 已挂载。需要保留报告或把离线与浏览器报告放在同一批时，运行前把 `WORKBENCH_STUDIO_EVIDENCE_ROOT` 设置为**本次独占的、可写的绝对目录**（建议树外空目录）。G11 与 G12 分别写入该目录下的 `G11-evidence` 与 `G12-evidence`；浏览器未执行项仍标为 `NOT_RUN`，不得从旧目录继承认可结果。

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

## Windows 原生客户端

[客户端测试](native-client.test.ts)中的浏览器索引检查在所有平台运行。另七项直接启动本地 Node、Python 服务和原生进程。非 Windows 平台或完全未配置时会打印跳过原因。Windows 下只提供部分配置、路径错误或启动失败都会报错。

使用已按[环境清单](../../docs/ENVIRONMENT.md)和[锁文件](../../tools/mcp_lab/requirements-win-cp312.lock)核实的 Python 3.12.6 环境。把 `WORKBENCH_RUNTIME_SITE` 设为该环境的 `Lib/site-packages` 绝对路径。如果没有使用项目默认的 MinGW 目录，另设 `WORKBENCH_MINGW_BIN` 指向与构建匹配的 DLL 目录。从仓库根目录完成上面的展示证据绑定和 npm 依赖安装后运行下列命令。

```powershell
cmake --build build --target vehicle_workbench_worker
$env:VEHICLE_WORKER_BINARY = (Resolve-Path './build/vehicle_workbench_worker.exe').Path
Set-Location workbench
npm run check
# 构建过工作台后，也可单独运行客户端检查
node --test tests/native-client.test.ts
```

每次运行使用新的系统临时目录。若显式设置 `TASK13_EVIDENCE`，请为每次调用指定不同的仓库外空目录。故障测试会核对本次服务的进程树、创建时间和可执行文件身份，只终止它自己启动的目标进程。详细回执留在本机。

Qt 对照合同中的候选 SHA-256 基于 CRLF 规范化的文本，以兼容最初审阅的 Windows 检出及当前 LF 检出。原始历史哈希保持不变；定位到当前 Qt 源码中的声明、动作和守卫，仍验证真实行、锚点、动作归属和源码哈希。此检查不运行 Qt 或物理求解器。

<a id="studio-focus"></a>

## 工作室专注布局检查

[studio-focus.html](studio-focus.html) 在同源 iframe 中使用实际工作室和原生展示数据。按[工作室启动说明](../../docs/THREE_WORKBENCH.md#studio)构建 `vehicle_studio_display_export` 和前端。以下命令在仓库根目录执行，使用项目锁定的 Node.js 和 npm。测试页只复制到忽略的构建目录，无需改服务路由。

```powershell
Set-Location workbench
npm run build
Copy-Item -LiteralPath tests/studio-focus.html -Destination dist/studio-focus.html
npm run studio
```

在 Vessel 打开 <http://127.0.0.1:4173/dist/studio-focus.html>。使用自定义端口时以启动回执为准。等待标题出现 PASS 或 FAIL，按页内逐项结果排查。检查覆盖七种窗口的工具组、主要控件可见性、默认尾唇组、退出文案、模型说明、工程轮廓、手动锁切换、32 mm 草稿、模式导航、比较和检查挂载、返回焦点、应用尺寸、撤销、重做、更多菜单、Esc 退出和画布身份。另覆盖取消预览后输入框回显、展开「更多」后首项可见、更多菜单的快捷键事件处理，以及普通布局首屏画布。重点窗口为 1280 × 720、1037 × 921 和 390 × 844。页面不会主动保存设计。测试依赖原生车身和 WebGL2，未加载数据时会报错。该页独立于 `npm run check`，不能作为科学验收。

页面检查会逐一验证高度、跨度和角度通过 Esc 或「取消尺寸」恢复，记录失焦后的草稿状态。切换工具组或转到比较、检查时，隐藏菜单应关闭，有草稿时首次 Esc 取消草稿，无草稿时首次 Esc 退出专注布局。

页面合成的按键事件只能检查监听器。验证原生 `summary` 默认行为时，在 Linux 上使用上文的原生导出器和已构建前端，从 `workbench/` 另行运行以下测试。脚本启动独立服务和临时浏览器配置，通过 Chrome DevTools 发送按键，检查空格和回车开关菜单、播放状态、Esc 焦点恢复及切换到比较后的首次 Esc。默认使用 `/usr/bin/google-chrome`，可指定本机 Chromium 路径。

```sh
WORKBENCH_CHROME=/usr/bin/chromium node --test tests/studio-browser.integration.mjs
```
