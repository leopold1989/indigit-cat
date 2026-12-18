# 依赖许可清单

基准为 `ffa0a9b8d90de727bf90dc134297270b23fef7f0`。这是供发行负责人复查的源码清单。实际打包内容、构建工具和运行中加载的文件需分别取证。[随包告知](../THIRD_PARTY_NOTICES.md)只披露当前审查范围。

## 按交付方式核查

| 交付方式 | 组件与来源 | 已知情况与待办 |
|---|---|---|
| Windows 命令行和 worker | [CMake 安装规则](../CMakeLists.txt) | 无 Qt 路径仍安装 `libgcc_s_seh-1.dll`、`libstdc++-6.dll`、`libwinpthread-1.dll`。记录实际编译器、来源、版本、DLL 哈希、构建方式、版权及许可原文。核实 [GCC 运行库例外](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html)适用条件，单独核对 [winpthreads 版权](https://github.com/mingw-w64/mingw-w64/blob/master/mingw-w64-libraries/winpthreads/COPYING)。待核。 |
| 桌面端 | Qt 6.8.3、QML、插件、平台运行库 | 按最终部署目录和静态嵌入内容匹配 SBOM。确认商业合同或逐模块开源许可选项。含仅 GPL 可选的模块时必须另行确认路径。外发待核。 |
| 桌面字体 | [Source Han Sans SC 2.005R](../assets/fonts/README.md)，[SIL OFL 1.1](../assets/fonts/LICENSE.txt) | 仓库字体 SHA-256 已匹配。保留原始版权、保留名称和许可文本。核实 Qt 资源和安装包中的字体与 `share/licenses/indigit-cat/SourceHanSans/` 两份文件。当前未构建桌面包。 |
| 工作台浏览器端 | [Three.js 0.180.0](../workbench/package-lock.json)，MIT | 已核对锁定 npm 包和[许可原文](licenses/three-0.180.0-LICENSE.txt)。部署时让接收脚本的用户能取得告知，核对实际 JS、addons、内嵌代码和字体。本次未发布站点。 |
| 工作台开发与服务端 | [运行清单](../workbench/package.json)中的 Node.js 24.20.0、npm 10.9.2、TypeScript 5.9.3 和类型定义 | 核对构建阶段与交付阶段。开发依赖不能自动视为已交付，也不能仅凭 dev 标记排除被打入产物的内容。若提供 [Node.js 二进制](https://github.com/nodejs/node/blob/v24.20.0/LICENSE)，按对应发行物附完整告知。 |
| 可选研究工具 | [Python 3.12.6 与标准库](../tools/design_study/README.md#install) | 当前 CMake 可选组件复制所列工具、文档与六份样例，不附解释器。若改为捆绑，按 [Python 许可](https://docs.python.org/3.12/license.html)逐项审查实际版本及嵌入组件。 |
| 可选科学工具 | [环境记录](../docs/ENVIRONMENT.md)，[CFD 工作流](../tools/cfd/README.md) | OpenFOAM、Chrono、VTK 等未被列作默认桌面依赖。须按所用分支、版本、进程接口、链接、修改和分发方式逐项核对。不能把某个上游分支的条款直接套到其他发行版。 |

## Qt 与运行库复核

1. 从最终目录取文件表，再结合链接、插件扫描、部署日志和 SDK 的 SBOM 查实际模块。历史 [19 个 DLL 的草案](../docs/evidence/status-change-drafts/LICENSE-LEDGER-001.md)只适用于当时的 ZIP。单独核对 D3D、软件渲染库及系统组件的再分发范围。
2. 商业路径核对签约主体、开发阶段、席位、版本、模块与分发范围。开源路径逐模块检查 [Qt 6.8 的可选许可](https://doc.qt.io/qt-6.8/licensing.html)及[嵌入的第三方代码](https://doc.qt.io/qt-6.8/licenses-used-in-qt.html)。
3. 采用 LGPLv3 时，核对版权与使用告知、GPLv3/LGPLv3 文本、实际库对应源码及更改、合法取得方式、替换或重新链接、调试修改所需的反向工程及适用的安装信息。验证升级和签名机制未阻止适用权利。参见 [Qt 说明](https://www.qt.io/development/open-source-lgpl-obligations)。不能只凭动态链接作出通过判断。

## 可复核的材料

| 项目 | 对照 |
|---|---|
| [字体文件](../assets/fonts/SourceHanSansSC-VF.ttf) | SHA-256 `68f866374d8ff04d2103c5b2907f1cab2dbec91ac0fb6ad0b801c6db0c1faa80` |
| [Three.js 发行包](https://registry.npmjs.org/three/-/three-0.180.0.tgz) | 下载字节的 SHA-512 与锁文件 `packages["node_modules/three"].integrity` 一致 |
| 包内 `package/LICENSE` | 原样提取，SHA-256 `bfe119ea4fd413f5f7ca3fcd63adb0c4a073ed39daa2fe7d3e6b769e21272601`。不包含额外字体或附加模块的独立许可 |

发行负责人应留存每一项的实际包摘要、版本、来源及日期、链接或调用方式、修改、许可选择、告知位置、源码交付凭证、限制与复核人。未明确的内容暂不进入商业发行。
