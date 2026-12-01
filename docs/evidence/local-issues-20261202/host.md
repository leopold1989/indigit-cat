# 本机工程环境 · 2026-12-02

状态：**PASS（本轮 headless 所选工具能启动）**。原始版本、路径与退出码见 [host.json](host.json)。主机 alpha，Windows 原生；WSL Ubuntu-24.04 running/version2 仅枚举，本工程批未在 WSL 运行。Qt/显示会话未选用、未测，不沿用历史桌面结果。项目检出 `codex/dec02-engineering`；核对时 HEAD 为 c01fef90，后续只有本批文档/示例改动。

选用既有 MinGW GCC 13.1.0、CMake/CTest 3.31.6、Ninja 1.11.1.git.kitware.jobserver-1、项目 CPython 3.12.6（encodings/json 导入0）。不存在的解释器真实预检得到 FileNotFoundError/WinError2，无静默替代。没有下载或安装依赖。

GCC Unicode 路径和不完整私有副本的配置失败均保留本机。恢复时只将现有 MinGW 的 x86_64-w64-mingw32 目录复制到本批 ASCII 私有副本；该副本不改变共享 SDK。子进程设置 GCC_EXEC_PREFIX 到私有 lib/gcc/，PATH 含私有 bin。候选和固定 main 随后均配置/构建0。V: 未改。相邻 CTest 裸 python3 入口在原环境失败；私有原生入口使用现有 CPython base exe 的硬链接及本进程 PYTHONHOME，未改系统 PATH 或安装版；其具体身份和结果见 [102.md](102.md)。

固定工具获取入口（供重建，本轮未下载）：

| 工具 | 固定版本与入口 | 工程用法 |
|---|---|---|
| CPython | 3.12.6；https://www.python.org/ftp/python/3.12.6/python-3.12.6-amd64.exe | 按 ENVIRONMENT 建项目 venv，后续 tools/.venv/Scripts/python.exe |
| CMake/CTest | cmake==3.31.6；https://pypi.org/project/cmake/3.31.6/#files | tools/.venv/Scripts/{cmake,ctest}.exe；许可 BSD-3-Clause |
| Ninja | ninja==1.11.1.3；https://pypi.org/project/ninja/1.11.1.3/#files | tools/.venv/Scripts/ninja.exe；许可 Apache-2.0 |
| aqtinstall | 3.3.0；https://pypi.org/project/aqtinstall/3.3.0/#files | tools/requirements.txt 固定；许可 MIT |
| MinGW | GCC 13.1.0，Qt 包 tools_mingw1310/qt.tools.win64_mingw1310；https://download.qt.io/online/qtsdkrepository/windows_x86/desktop/tools_mingw1310/Updates.xml | setup.ps1 的 aqt install-tool 固定包；现存 tools/qt/Tools/mingw1310_64 只读复制；本轮未重新取得原始归档 URL/哈希，许可沿原包 licenses |

本轮要求的 clang-format 18.1.3 未取得可用入口；候选构建树无 format-check，真实执行该目标退出1（unknown target）。未用历史 LLVM23 替代固定18门。
