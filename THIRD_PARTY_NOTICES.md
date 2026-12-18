# 第三方组件与许可告知

本清单用于识别数字汽车各交付形态可能涉及的第三方材料。当前包仍受 `LICENSES-PENDING.txt` 所列内测限制。以下清单尚未覆盖每个发行物的全部依赖和随附文件，不能据此批准商用。第三方条款及法定权利始终保留。

## 原生命令行与桌面包

- **Qt 6.8.3**。桌面端使用 Qt。开源和商业许可路径依模块和合同而异。须按实际 DLL、QML 导入、插件、嵌入代码及相应版本逐项确认，见 [Qt 6.8 许可](https://doc.qt.io/qt-6.8/licensing.html)与[第三方组件](https://doc.qt.io/qt-6.8/licenses-used-in-qt.html)。采用 LGPL 路径时还须核对许可原文、库对应源码交付、替换或重新链接及相关调试权利，参见 [Qt 履约说明](https://www.qt.io/development/open-source-lgpl-obligations)。
- **MinGW-w64 运行库**。Windows 包可能提供 libgcc、libstdc++ 和 libwinpthread。前两项须按实际编译器与构建过程核对 [GCC 运行库例外](https://www.gnu.org/licenses/gcc-exception-3.1.html)的适用性。单独核对线程库及其所含代码的版权和许可。尚未完成逐二进制告知。
- **Source Han Sans SC 2.005R**。Copyright 2014–2025 Adobe，保留字体名 Source，许可为 [SIL OFL 1.1](https://openfontlicense.org/open-font-license-official-text/)。桌面包的版权和许可原文位于 `share/licenses/indigit-cat/SourceHanSans/LICENSE.txt`。无桌面包不随附此字体。
- **其他运行库**。按实际交付清点图形、系统和编译器相关文件。不同平台的包分别审查。

## 浏览器工作台和独立工具

- **Three.js 0.180.0**。Copyright © 2010–2025 three.js authors，采用 [MIT 许可](https://raw.githubusercontent.com/mrdoob/three.js/r180/LICENSE)。已在源码仓库 `compliance/licenses/three-0.180.0-LICENSE.txt` 保存锁定包的原文。发布浏览器脚本时须随附原文并核对实际使用的附加模块。此说明不表示原生包内含 Three.js。
- **Node.js 和 Python**。本地使用者自行配置运行环境。若将解释器、运行库或工具随产品提供，须按实际版本另行清点并提供对应告知。参见 [Node.js 24.20.0](https://github.com/nodejs/node/blob/v24.20.0/LICENSE) 与 [Python 3.12](https://docs.python.org/3.12/license.html) 的许可。
- **工程数据和示例**。各数据源、引用、车型标识、示例文件与研究结果的适用范围独立核对。数据可下载或随包存在不表示已获商业授权、可再分发或得到相关机构认可。
