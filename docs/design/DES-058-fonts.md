# REQ-056：离线开源字体与造型工作台主题

## 实现与交接

选择官方 Adobe Source Han Sans SC 2.005R 完整简体中文可变 TTF；固定提交、原始下载链接、36,035,552 字节大小、SHA-256 与 OFL 1.1 见 [字体来源清单](../../assets/fonts/README.md)。字体和许可均从固定提交下载并核对散列，无子集处理和额外生成器。字体目录的 `.gitattributes` 禁止对字体和许可证进行换行转换，保证 Windows 检出后的原始字节与散列稳定。正常正文、控件与状态保持 11 pt；重点依靠正常 400 / 强调 700 与原有标题层级。实际 Qt 6.8.3 渲染探针发现该字体缺少 600 命名实例，600 匹配结果比 400 更细；700 与 400 的中文/拉丁图像已实际对照，700 正常加粗。因此共享 QSS 与 Studio 标题显式使用已验证的 700，QML 由 root 同步 Font.Bold。无医学“护眼”声明。

`src/desktop_font.hpp` 提供 `vehicle::desktop::loadApplicationFont(path)`，默认资源 `:/fonts/SourceHanSansSC-VF.ttf`；必须在 QApplication 构造后、窗口创建前调用一次。返回 `ApplicationFontResult`，包含 `font` 和 `error`，显式布尔转换表示成功。调用者成功后 `app.setFont(result.font)`；失败须展示/记录包含资源路径和修复建议的错误，不得静默报告成功。Qt 解析实际字体族而非依赖系统安装字体。API 使用 [Qt 6.8 QFontDatabase](https://doc.qt.io/qt-6.8/qfontdatabase.html#addApplicationFont)。

root 独占 CMake/qrc、主入口与测试，需注册 `assets/fonts/SourceHanSansSC-VF.ttf` 的资源别名 `fonts/SourceHanSansSC-VF.ttf`（前缀 `/`），并把 `assets/fonts/LICENSE.txt` 与 README 安装到包内可读的 `share/licenses/indigit-cat/SourceHanSans/`。字体作为原始资产提交，不引入构建或运行时下载。

`src/model_studio.cpp` 移除 Microsoft YaHei UI/Segoe UI 的局部覆盖，使字体继承 QApplication。控件、焦点、滚动条、禁用态和面板使用 `desktop_theme.hpp`。画布暗色背景、文字及警告也使用共享 token；工作灯浅色背景保留专用展示 token，车体/发动机材质和几何不变。共享 `theme(bodyPointSize, captionPointSize)` 保留默认 11 pt；教学模式显式传入 16 pt、标题 22 pt，恢复正常模式回到 11 pt/16 pt 标题，不再替换 QSS 字符串。

## 验证记录

- 固定 CMake 3.31.6、Ninja、GCC 13.1.0、Qt 6.8.3 独立 probe 构建退出 0，目录 `C:/Users/leiwu/indigit-cat/build/ui-refresh-20261029/open-font/`。探针直接编译实际 `src/model_studio.cpp` 与新字体头；环境显式指定共享只读 SDK、GCC_EXEC_PREFIX 和独立 TEMP/TMP，构建并行度 2，不改 V:。
- 无窗口字体探针执行退出 0：实际加载原始 TTF，检查 QFontInfo 匹配返回族、11 pt、中文/拉丁/数字与 SI/希腊字符样本的 QRawFont 字形，并检查错误路径返回明确失败。此项为磁盘原件路径测试，最终 qrc 加载测试由 root 集成执行。
- 固定 clang-format 23.1.3 对三个修改 C++ 文件 `--dry-run --Werror` 退出 0。首次 `-i` 覆盖 model_studio.cpp 遭权限拒绝；通过 formatter 标准输出写回同一自有文件后复检通过，未修改 ACL。
- 首轮原生 ModelStudio QA 退出 0，报告 `open-font/qa/studio-qa.json`：实际字体族 `Source Han Sans SC VF`，normal 11 pt、projection 16 pt、所有记录的 glError 为空。已人工查看 body-front-ui、engine-projection-ui、engine-compact-ui 和 engine-compact-bottom-ui：中文/数字/单位可读，教学模式和 1000×700 紧凑窗口底部按钮可滚动到达。普通字体实际 QFontInfo/QRawFont 字重均为 400，131 字符字形样本通过。最终补测 `open-font/qa-final/studio-qa.json` 退出 0、passed=true、28 组 captures：新增 `920×650` normal、projection 顶部/底部截图已实际查看，700 标题正常加粗、中文可读、保存/关闭按钮滚动可达；字号分别为 11/16 pt，glError 均为空。集成构建、部署/许可与主界面字体测试由 root 记录。
- 本轮仅展示工程，未执行科学验证；未经跨家族独立复核，不改变科学状态或冻结门槛。

实际定向命令（`$sdk=C:/Users/leiwu/indigit-cat/tools`，`$probe=C:/Users/leiwu/indigit-cat/build/ui-refresh-20261029/open-font`；SDK PATH、GCC_EXEC_PREFIX、TEMP/TMP 按上述隔离约定设置）：

```powershell
& "$sdk/.venv/Scripts/cmake.exe" --build "$probe/bin" --parallel 2
& "$probe/bin/font_studio_probe.exe"
& "$probe/bin/font_studio_probe.exe" "$probe/qa-final"
& "$sdk/llvm/python/clang_format/data/bin/clang-format.exe" --dry-run --Werror src/desktop_font.hpp src/desktop_theme.hpp src/model_studio.cpp
Get-FileHash assets/fonts/SourceHanSansSC-VF.ttf,assets/fonts/LICENSE.txt -Algorithm SHA256
git diff --check
```

`font_studio_probe` 为本机构建输出内的定向验证程序：调用真实新字体 API，检查坏路径、实际字体族、正文 11 pt 和 131 字符字形，使用 QPainter 实际绘制中文/拉丁 400/600/700 对照，再调用工程既有 `runModelStudioQa`。它不取代 root 在工程 CMake 中登记的最终 qrc/字体回归测试或部署验收。
