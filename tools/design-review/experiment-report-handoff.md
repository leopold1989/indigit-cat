# REQ-022 实验报告源码交接

基线 `ed7cec4`；分支 `feat/experiment-comparison-report`；2026-10-16。这是源码交接，未构建、未运行 C++/Qt、未打开浏览器、未下载或安装依赖。测试先写，但没有观察红绿运行；所有新增 CTest 均 **NOT-RUN**。本改动 **未经跨家族独立复核**，报告生成或摘要一致不构成重算通过、车辆科学验证或验收状态变更。

## 共享接口与入口

`include/vehicle/experiment_report.hpp` 提供 C++20 标准库接口：

```cpp
vehicle::app::writeExperimentReport({manifestA, optionalManifestB, newHtmlPath});
```

成功返回 `void`；输入、格式、资源或输出错误抛异常。`src/experiment_report.cpp` 只读取记录并生成显示，不调用 solver、`runToCsv`、`replay`、配置重建或 AeroMap 导入。使用现有 SHA-256 与 strict_json 标准库适配器；不改现有 manifest reader/replay、CSV writer 或数值代码。严格解析同一份有限字节快照并对该快照计算摘要，避免分别读文件造成身份错配；不会使用 `Manifest` 结构的默认值补齐缺失元数据。

CLI 独立模式（参数不可重复或混用）：

```powershell
.\build\vehicle_cli.exe --report-a A.csv.manifest.json --report-html single.html
.\build\vehicle_cli.exe --report-a A.csv.manifest.json --report-b B.csv.manifest.json --report-html comparison.html
```

输出必须是新文件；报告参数与求解、dynamic、replay、cycle、性能、help 或未知选项混用均拒绝。Windows 路径继续走原生宽字符入口。现有正常求解、重算、动态运行的分支保留。

REV-016 修正：所有报告参数的值位置拒绝以 `--` 开头的裸 token，避免 `--report-html --help` 等调用把选项吞成输出名。确需此类文件名时写作 `./--help`；CLI 回归检查 A/B/输出各缺值位置、伪输出不存在及显式相对路径可用。

Qt 按钮“已导出实验 → 单实验 / A/B 报告…”选择 A、可选 B、新 HTML。取消 A 或保存即返回；取消 B 生成单实验。成功/错误以中文弹窗反馈。回调没有访问 session、导入配置、运行/暂停/重置命令，不覆盖运行中的状态提示。大记录读取和生成在 UI 线程同步执行，期间 UI 响应性尚未实测；后台求解会话没有被报告流程修改。

## 读取、显示和写入约束

- 白名单为 manifest1/2 与需求列明的五种 legacy/extended CSV。逐一核对模型、版本、积分器、完整字段/单位顺序、schema/frame/provenance 注释、公共步长和映射身份；dynamic manifest3 明确拒绝。CSV 列契约集中在本模块，未来 writer 变化时须同时更新并跑真实 writer 夹具。
- REV-016 修正：AeroMap schema 只接受现有导入器支持的 `aeromap-1`；清单中 schema、来源、policy、ride height 必须与唯一的原始 CSV 映射声明整行一致，不读取外部图谱。四项清单单独篡改回归保持 CSV 不变；policy/height 同时更新清单冻结选项，使测试确实到达 CSV 交叉检查。
- 每份 manifest ≤1 MiB，CSV ≤64 MiB，CSV 行 ≤64 KiB、记录 ≤200000。读取前和读取过程中分别执行大小检查；不截断记录。当前五种 writer 的注释为 ASCII，本模块拒绝超出该注释导出契约的控制字符或非 ASCII 字节；清单字段和文件名支持 UTF-8。
- CSV 必须是清单同目录的裸文件名；拒绝绝对路径、`/`、`\`、`:`、父目录与 NUL，canonical 后必须仍在清单目录。摘要/实际字节数不匹配、未知列/单位、错误列数、坏数值/NaN/Inf、空数据、重复或不递增时间均拒绝。
- 只允许 extended 电动车导出契约中的七个引擎/档位字段为空；其余数值为空拒绝。报告明确注明这些空字段是“缺失/不适用”，不填零。
- A/B 图使用各自原始 time_s；每个样本保留为一个 SVG 点位，仅连接同一记录的相邻点。A 实线、B 虚线及文本图例；单点和常值有圆点和扩展显示范围。先缩放再求差，避免有限极值范围运算溢出。不做共同时间重采样、验证误差、百分比精度或排名。
- 原始选项用键并集显示相同/不同/仅 A 有/仅 B 有；不从 UI 或当前默认值回填。输入 `execution_status`、`scientific_validation`、replay 声明分开展示，不签发新结论。每份输入显示实测摘要、字节数、身份、来源、时间和样本数。
- HTML 内嵌 CSS/SVG，UTF-8，无脚本或外链资源；SVG 的 W3C XML namespace URI 是命名空间声明，不是网络资源请求。统一 `display` 边界转义输入文本和路径类值。AeroMap 选项/元数据只展示文件名并显式说明，完整原始路径继续保留在输入清单中。打印样式已写，真实浏览器打印尚未检查。
- 输出先观察 `symlink_status` 拒绝所有现有目录项（含悬空符号链接）。完成所有输入校核后，用同目录 `create_directory` 原子保留暂存区，完整写入并关闭，再 `create_hard_link` 原子发布新文件；竞争中出现已有输出仍拒绝。输出文件系统须支持同文件系统硬链接；不支持时明确失败，不回退到覆盖写入。RAII 在异常和成功后删除本次暂存文件/目录，不递归删除用户目录。存储故障也可能阻止系统清理，需保留错误诊断并由操作者检查暂存目录。

## 新增回归源码与待执行检查

CTest 源码注册 **14 项**（数量是静态注册条目，不是执行结果）：

`report.single`、`report.schemas`、`report.comparison`、`report.statuses`、`report.degenerate`、`report.extremes`、`report.missing_metadata`、`report.escaping`、`report.identity`、`report.malformed`、`report.paths`、`report.limits`、`report.output`、`report.cli`。

真实 CSV/manifest 由既有 writer 产生；覆盖五种 schema、EV 不适用单元格、原始状态/缺失元数据、独立时间端点、配置键并集、HTML 转义、有限极值/常值/单点、坏摘要/数值/结构/路径、资源限额、输出冲突与 CLI 严格互斥。`report.comparison` 直接解析 SVG 点位，核对真实 0..0.004 s 范围的四分之一/四分之三/中点位置，不能仅凭 duration 文本满足。大小上限夹具保留合法 JSON/CSV 并检查 limit 诊断；不能因其他格式错误碰巧被拒绝。符号链接分支在 Windows 缺少创建权限时跳过，裸路径和硬链接分支仍必须执行。

参考机构建及既有全量 CTest（本轮未执行）：

```powershell
Set-Location V:\
.\tools\build.ps1
.\tools\.venv\Scripts\cmake.exe --build --preset windows-mingw-debug --target format-check
# 仅需定位新回归时：
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^report\.' --output-on-failure
```

原生 Qt 待检：运行/暂停/Ready/Failed/dynamic 会话下打开报告入口；A 取消、B 取消、保存取消；损坏/超限/dynamic 输入；同输入/已有输出/悬空链接拒绝；中文路径；报告成功后原会话配置及控制状态无人为改变。浏览器待检：离线打开、A/B 线型及文字、单点/常值/极值、不同字段含义、无外部请求、缩放/打印和键盘可读性。

本轮实际静态检查：`git diff --check` 退出 0；新增报告头/源、测试及 CLI 文件的 `clang-format 21.1.8 --dry-run --Werror` 辅助检查退出 0，Qt 仅整理新增区段。该工具不是参考机 LLVM23.1.3，不能据此声称参考机格式门通过；已有 Qt 历史格式问题仍待参考机复验。没有编译、CTest、原生 Qt、性能、跨家族把关或科学验收结论。
