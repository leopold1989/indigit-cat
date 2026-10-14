# LICENSE-LEDGER-001：第三方许可账本与干净 Windows 验收

2026-10-15；twin-validation-pm 文档草案；codex/evidence-delivery-20261014。库存来自 BETA-PKG-001 §5。本账本记录许可来源、条件及缺口，不作法律结论、发布批准或科学验收。未经独立复核，不给出把关 1/2 最终结论。

## 第三方许可账本

### 核对范围与来源

本次直接只读打开候选包 C:/Users/94720/.codex/worktrees/president-cycle-20261014/数字汽车/build/next-cycle-20261014/package/DigitalVehicle-0.1.0-Windows.zip，核对 19 个 DLL（六 Qt 模块、九插件、三 MinGW、一个 D3D）。直接计算 SHA-256：145F8C4EA6DBC27D4B4579F269221D59EC2BF7B3EB7387BB7F3FC01AFE6B71A2；不代表当前分支的新构建。

状态定义：**已核**＝该行来源和所述再分发材料已核齐；**待核**＝有许可来源但来源绑定、嵌入组件或履行材料不完整；**阻塞**＝指定用途需用户裁决或授权材料。找到许可页不等于履行完成；当前全部运行库行均为待核。

以下来源均在 2026-10-15 读取。检索 URL、日期、结果、本地来源哈希和自检合并保存于 build/evidence-delivery-next-20261014/task-8/task-8-check.txt，遵守只写两个文件。

- Q-S：本地 D:/数字汽车/tools/qt/6.8.3/mingw_64/sbom/qtbase-6.8.3.spdx.json。下述六模块与九插件均列 LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only。这是选项，具体采用的途径须打包负责人记录；SBOM 不代替条款原文。
- Q-L：[Qt 6.8.3 LGPL v3 原文](https://raw.githubusercontent.com/qt/qtbase/v6.8.3/LICENSES/LGPL-3.0-only.txt)、[GPL v3 原文](https://www.gnu.org/licenses/gpl-3.0.html)；[Qt 官方许可说明](https://doc.qt.io/qt-6.8/licensing.html)、[第三方代码说明](https://doc.qt.io/qt-6.8/licenses-used-in-qt.html)。后两页随补丁更新，不能替代 6.8.3 SBOM。
- **Q 条件**（逐行引用）：采用 LGPL v3 时归档版权/使用告知及 LGPL/GPL 文本，核对库对应源码或适用 GPL §6 交付方式；保证兼容修改库的替换/重新链接及调试修改所需的反向工程权限，必要时提供安装信息；核对 beta 协议冲突。商业途径另核合同与分发范围。实际嵌入组件各自的许可和 notices 均须另核。
- G-L：本地 D:/数字汽车/tools/qt/Tools/mingw1310_64/licenses/gcc/COPYING3 与 COPYING.RUNTIME；[GCC 13.1.0 运行库例外原文](https://raw.githubusercontent.com/gcc-mirror/gcc/releases/gcc-13.1.0/COPYING.RUNTIME)。例外只适用于带对应声明的文件。
- W-L：本地 D:/数字汽车/tools/qt/Tools/mingw1310_64/licenses/winpthreads/COPYING；[上游原文](https://raw.githubusercontent.com/mingw-w64/mingw-w64/master/mingw-w64-libraries/winpthreads/COPYING)。本地同时含 MIT 与 Lockless BSD-3-Clause，不是 GCC 运行库例外。
- M-L：本地 C:/Program Files (x86)/Windows Kits/10/Licenses/10.0.26100.0/sdk_license.rtf 的 §2 Distributable Code；[Microsoft D3DCompiler SDK 说明](https://learn.microsoft.com/en-us/windows/win32/directx-sdk--august-2009-)。技术说明不是许可原文；DLL 来源及对应 REDIST 清单待核。

### 随包运行库（路径相对 ZIP 根；Q 四选项见 Q-S）

| 文件名 | 许可名 | 条款原文链接或本地文件 | 再分发条件 / 缺口 | 状态 |
|---|---|---|---|---|
| bin/Qt6Core.dll | Qt 商业 / LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only；嵌入组件另计 | Q-L；Q-S Core | Q 条件；核对 PCRE2、zlib、Unicode 等实际组件的 notices 与源码 | 待核 |
| bin/Qt6Gui.dll | Q 四选项；嵌入组件另计 | Q-L；Q-S Gui | Q 条件；核对字体、PNG、JPEG 等实际组件的版权/免责 | 待核 |
| bin/Qt6Network.dll | Q 四选项；嵌入组件另计 | Q-L；Q-S Network | Q 条件；公共后缀表/库等另核条款、源码与 notices | 待核 |
| bin/Qt6OpenGL.dll | Q 四选项 | Q-L；Q-S OpenGL | Q 条件；对应源码与完整通知待归档 | 待核 |
| bin/Qt6OpenGLWidgets.dll | Q 四选项 | Q-L；Q-S OpenGLWidgets | Q 条件；对应源码与完整通知待归档 | 待核 |
| bin/Qt6Widgets.dll | Q 四选项 | Q-L；Q-S Widgets | Q 条件；对应源码与完整通知待归档 | 待核 |
| bin/generic/qtuiotouchplugin.dll | Q 四选项 | Q-L；Q-S QTuioTouchPlugin | Q 条件；触摸插件源码与第三方通知待核 | 待核 |
| bin/imageformats/qgif.dll | Q 四选项 | Q-L；Q-S QGifPlugin | Q 条件；GIF 实现源码与通知待核 | 待核 |
| bin/imageformats/qico.dll | Q 四选项 | Q-L；Q-S QICOPlugin | Q 条件；ICO 实现源码与通知待核 | 待核 |
| bin/imageformats/qjpeg.dll | Q 四选项；libjpeg-turbo 为 IJG AND BSD-3-Clause（SDK SBOM） | Q-L；Q-S QJpegPlugin/BundledLibjpeg；[6.8.3 JPEG 归属](https://raw.githubusercontent.com/qt/qtbase/v6.8.3/src/3rdparty/libjpeg/qt_attribution.json) | Q 条件；IJG/BSD 原文、版权/免责及必要署名待归档；确认实际嵌入范围 | 待核 |
| bin/networkinformation/qnetworklistmanager.dll | Q 四选项 | Q-L；Q-S QNLMNIPlugin | Q 条件；Windows 网络信息后端通知待核 | 待核 |
| bin/platforms/qwindows.dll | Q 四选项；wintab 为 LicenseRef-Lcs-Telegraphics（SDK SBOM） | Q-L；Q-S QWindowsIntegrationPlugin/Attribution_wintab | Q 条件；Telegraphics 原文、适用代码与告知另待核 | 待核 |
| bin/styles/qmodernwindowsstyle.dll | Q 四选项 | Q-L；Q-S QModernWindowsStylePlugin | Q 条件；样式插件对应源码/通知待核 | 待核 |
| bin/tls/qcertonlybackend.dll | Q 四选项 | Q-L；Q-S QTlsBackendCertOnlyPlugin | Q 条件；证书后端通知待核，不推定已随包 OpenSSL | 待核 |
| bin/tls/qschannelbackend.dll | Q 四选项 | Q-L；Q-S QSchannelBackendPlugin | Q 条件；区分随包插件与 Windows 系统 Schannel，后者分发权不作推定 | 待核 |
| bin/libgcc_s_seh-1.dll | GPL v3 + GCC Runtime Library Exception 3.1（适用声明待核） | G-L | 归档版权与 GPL/例外文本；核实对应来源、编译过程及例外声明；单独库二进制的对应源码交付按实际条款核对 | 待核 |
| bin/libstdc++-6.dll | GPL v3 + GCC Runtime Library Exception 3.1（适用声明待核） | G-L | 同 libgcc 条件；对照 GCC 13.1.0 来源与构建，不把例外写成库本身 MIT | 待核 |
| bin/libwinpthread-1.dll | MIT AND BSD-3-Clause（Lockless 部分） | W-L | 保留两套版权、许可条件与免责；不得用 Lockless/贡献者名背书；包内 notices 待归档 | 待核 |
| bin/D3Dcompiler_47.dll | Microsoft Windows SDK 软件许可条款（此 DLL 适用版本待核） | M-L | 先绑定 10.0.26100.9549 来源与 REDIST 项；核对 §2 附加主要功能、终端/下游保护条款、版权、赔偿等要求及 Windows 平台、商标、Excluded License 限制；不能以系统存在 DLL 替代授权 | 待核 |

本次只读 ZIP 库存仅见 LICENSES-PENDING.txt，没有完整 license/notice 集。账本不修改 ZIP；后续打包负责人补材料，用户安排许可审查，不能写“免费内测即可分发”。Qt 内嵌组件清单须按真实二进制/SBOM闭合，以上例项不作穷尽声明。

### 数据许可

| 文件名 / 数据对象 | 许可名 | 条款原文链接或本地文件 | 再分发条件 / 用途裁决 | 状态 |
|---|---|---|---|---|
| car-data/drivaernet/ 的 DrivAerNet++ CSV、划分文件及派生结果 | CC BY-NC 4.0（数据；不可混用代码 MIT） | [CC BY-NC 4.0 原文](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en)；[作者 README](https://raw.githubusercontent.com/Mohamedelrefaie/DrivAerNet/main/README.md)；docs/DATA_DOWNLOADS.md:147、REQ-008 §5.2 | 保留作者、版权、数据/许可链接、免责与修改说明；仅 NonCommercial 用途。**派生结果进入免费内测包或未来付费版＝用户裁决**，免费价格不能代替用途判断；商用授权材料缺失，不判定派生结果法律属性 | 阻塞 |
| car-data/argonne-d3/ 的 D3 摘要、原始数据及派生结果 | D3 署名要求；商用限制条款原文缺失 | car-data/argonne-d3/README.md:44–54；[Argonne 官方入口](https://www.anl.gov/taps/downloadable-dynamometer-database)（本次 403） | 保留完整 AMTL/Argonne/DOE VTO 署名、车型 URL 与获取日期。本地 README 只有署名，没有商用限制句；**商用限制及再分发授权待核**，不能据此宣称允许或禁止商用。需归档官方数据条款/下载协议并交用户裁决，本次不联系人 | 待核 |

本次 ZIP 未见上述数据目录。将来原数据/派生结果用途须独立审查；本账本不改变参数五类来源，不编造缺失数据，不解除标定/验证分离，不下载厂家 CAD。

## 干净 Windows 验收

**NOT-RUN：无可用无 SDK Win10/11 环境。** BETA-PKG-001:105 记载 Windows 11 家庭版 build 26200，无可用 Sandbox/Hyper-V 管理环境。本次 OS 读取一致；WindowsSandbox.exe 不存在，Get-VM、VBoxManage、vmrun 与 vmms 服务未发现。HypervisorPresent=true 不提供干净客体，开发机运行或 PATH 裁剪不填 O-007 通过。

### O-007 具体交接（尚未执行）

执行人是用户提供的无 Qt/MinGW/Python/其他开发 SDK 的 Windows 10/11 x64 物理机持有人，或用户同意后准备的干净虚拟机执行人。**安装虚拟机软件需用户同意或提供物理机。** 本次不安装软件、启用功能或发送消息。

1. 主协调器提供上述精确 ZIP，验 SHA-256，解压到新的中文路径并记录 VERSION.txt。QUICKSTART §1 的 win64 名是示例，本包实际名为 DigitalVehicle-0.1.0-Windows.zip。确认未安装 SDK、未借用开发机 DLL；记录 OS/build/x64、显卡/驱动及无 SDK 人工确认。若扩展检查动态模型，由主协调器另附 BETA-PKG-001 §6 的 D1/D2 夹具；它们不在 ZIP，不作为 QUICKSTART 1–4 的隐含前提。
2. 按包内 docs/beta/QUICKSTART.md **1–4 节**：GUI 启动，电动/加速/运行，观察“未验证”、打开数据来源账本，暂停确认时间冻结，单步仅前进 1 ms；导出新的 evidence/gui-中文.csv 与 manifest。保留每步 GUI 截图，缺 DLL、Qt platform 或渲染错误原文；不以开发机结果补填。
3. 在 ZIP 根执行下列交接命令，保存 CLI 标准输出、错误与退出码；CSV/manifest 必须非空。篡改只动副本，良好原件保留。命令**本次未运行**。

```powershell
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
Start-Transcript -Path .\evidence\clean-machine.txt
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber
Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion
Get-Command qmake,windeployqt,g++,python -ErrorAction SilentlyContinue
Get-Content .\VERSION.txt
.\bin\vehicle_cli.exe --model extended --powertrain electric --duration 10 --output .\evidence\中文电动.csv 2>&1 | Tee-Object .\evidence\cli-export.txt
"export exit=$LASTEXITCODE" | Add-Content .\evidence\cli-export.txt
.\bin\vehicle_cli.exe --replay .\evidence\中文电动.csv.manifest.json 2>&1 | Tee-Object .\evidence\cli-replay.txt
"replay exit=$LASTEXITCODE" | Add-Content .\evidence\cli-replay.txt
# GUI 已导出到 evidence/gui-中文.csv 后继续：
.\bin\vehicle_cli.exe --replay .\evidence\gui-中文.csv.manifest.json 2>&1 | Tee-Object .\evidence\gui-replay.txt
"GUI replay exit=$LASTEXITCODE" | Add-Content .\evidence\gui-replay.txt
New-Item -ItemType Directory -Path .\evidence\tamper -ErrorAction Stop | Out-Null
Copy-Item .\evidence\中文电动.csv,.\evidence\中文电动.csv.manifest.json .\evidence\tamper
Add-Content -LiteralPath .\evidence\tamper\中文电动.csv -Value '1,2,3'
.\bin\vehicle_cli.exe --replay .\evidence\tamper\中文电动.csv.manifest.json 2>&1 | Tee-Object .\evidence\tamper-replay.txt
"tamper exit=$LASTEXITCODE" | Add-Content .\evidence\tamper-replay.txt
Stop-Transcript
```

4. 回传主协调器：整份 evidence/（GUI 截图、CLI/GUI replay 输出与退出码、CSV/manifest、篡改失败记录）、VERSION、ZIP 哈希、OS/显卡/驱动及无 SDK 确认、所有缺依赖/失败事实。二值预期：GUI 启动/暂停/单步/导出可用；CLI export/replay 与 GUI replay EXIT 0，良好 replay 为 hash_matches=1、max_normalized_difference <= 1e-6、REPRODUCED；CLI 保留 UNVALIDATED；篡改 replay EXIT 1、hash_matches=0、MISMATCH。任一步失败保留失败并交接修复。主协调器取得真实材料后才记录 O-007 执行结论；运行成功不证明整车精度或许可获批。

### 本次交付自检

场景/调用：task-8 PowerShell 只读核对真实 ZIP DLL 库存、表格五字段/状态、数据两行、NOT-RUN 与 O-007 1–4 交接。二值结果及调用记录在 build/evidence-delivery-next-20261014/task-8/task-8-check.txt；只证明文档完整性，不证明许可履行或干净机通过。

文档小任务跳过需求/物理设计、代码实现、构建与独立科学复核；未经独立复核，不给出把关最终结论。只写本文件及 task-8-check.txt，不 git add/commit/push，不改冻结门槛或其他状态列。
