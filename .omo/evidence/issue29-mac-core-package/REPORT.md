# #29 · Mac Intel 无 Qt 核心 ZIP

本次为本地构建和分发软件证据。测试源为 main `189e17a6f39823ba6fc1e43630f39f1e9bd07b57`，树 `8170fad0b8f42890ae327746bb6c787fa0132c67`，配置前检出干净。证据提交只包含本回执。Mac Codex 实际模型 `gpt-6.2-sol`、强度 `xhigh`，会话 `01a1e805-7288-7951-91a0-d9a5a63ee384`。 [人工认领](https://github.com/leopold1989/indigit-cat/issues/29#issuecomment-7232881584)

## 实跑结果

| 步骤 | 结果 |
|---|---|
| Release 无 Qt 配置 | 退出 0，neutral-only，测试开启 |
| `vehicle_cli` 和 `vehicle_workbench_worker` | Ninja 59/59 构建步骤完成，退出 0 |
| 全仓 `format-check` | clang-format 18.1.3，退出 0 |
| `package.install_layout` | 先枚举 1 项，实跑 1/1，退出 0 |
| CPack ZIP、`unzip -t` | 各退出 0，15/15 文件与源码或构建产物字节一致 |
| 新目录解包 CLI | 在清空继承环境的进程里生成 CSV 和 manifest，退出 0 |
| 新目录解包 CLI 重放 | 11 行，hash/structure 均匹配，最大归一化差为 0，`REPRODUCED`，退出 0 |
| 新目录解包 worker | 旧协议协商、准备、持久化 ACK 和正常关闭，退出 0 |

实际包为 `DigitalVehicle-0.1.0-Darwin.zip`，1,748,417 字节，SHA-256 `b7b40b9857731765561e1373f86d42832b11361dae524be4d0ef0765edc5c28d`。`VERSION.txt` 写入 `189e17a`。两程序均为可执行的 x86_64 Mach-O，CLI SHA-256 为 `6bbdea06f19ebdd7f4f6b69baba50987367a8d41009eb78252f73a5a3fb72666`，worker 为 `e01bd778513e65d747896937b5a60186c51e74ddfba6894879e6783ce95c93b8`。包内含两份基线、两份样例 AeroMap、示例循环、许可占位和 beta 白名单文档。

## 重跑命令

本机 macOS 26.7.3 / Darwin 25.6.0 x86_64，Intel Core i9-9980HK、32 GiB RAM。CMake/CTest/CPack 3.31.6，Apple clang 21.0.0，使用本机已核实的 Ninja 和 macOS SDK。formatter 绝对路径为 `/private/tmp/issue14-format-20261113/tool/clang_format/data/bin/clang-format`，SHA-256 `9a86b62fabad710562090621f7e75f6663b3455b3dc10b9625f78abdba85d9ac`。

```sh
# 在固定提交的独占工作树执行
tools=/Users/wuray/Downloads/digit-cat/project/tools/.venv/bin
fmt=/private/tmp/issue14-format-20261113/tool/clang_format/data/bin/clang-format
build=$(mktemp -d /private/tmp/indigit-mac-core.XXXXXX)
"$tools/cmake" -S . -B "$build" -G Ninja -DVEHICLE_DESKTOP=OFF \
  -DVEHICLE_INTERNAL_ORIGINAL_BODY=OFF -DBUILD_TESTING=ON -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_COMPILER=/usr/bin/clang++ -DCMAKE_OSX_SYSROOT="$(xcrun --sdk macosx --show-sdk-path)" \
  -DCMAKE_MAKE_PROGRAM="$tools/ninja" -DCLANG_FORMAT_EXE="$fmt"
"$tools/cmake" --build "$build" --target vehicle_cli vehicle_workbench_worker --parallel 4
"$tools/cmake" --build "$build" --target format-check
"$tools/ctest" --test-dir "$build" -N -R '^package\.install_layout$'
"$tools/ctest" --test-dir "$build" -R '^package\.install_layout$' --no-tests=error --output-on-failure
mkdir "$build/packages"
"$tools/cpack" --config "$build/CPackConfig.cmake" -G ZIP -C Release -B "$build/packages"
```

另用系统 `unzip` 提取到空目录。在归档根目录用 `env -i` 提供独占 HOME/TMPDIR、`PATH=/usr/bin:/bin` 及 C locale，执行包内 `./bin/vehicle_cli --duration 0.01 --output <新目录>/run.csv` 和 `./bin/vehicle_cli --replay <新目录>/run.csv.manifest.json`。worker 用 `tests/workbench_worker_test.py` 的现有 Peer 握手到 `prepare → ACK → close`，指向解包目录的二进制，证据输出在独占目录。初次探针漏做 ACK，worker 按协议返回 `AckRequired`、退出 2。补上真实持久化 ACK 后正常关闭。

## 证据边界

`otool -L` 显示两程序仅依赖 macOS `/usr/lib/libc++.1.dylib` 和 `/usr/lib/libSystem.B.dylib`。该 ZIP 无必要的包内私有动态库可移走，包内依赖移除负例不适用。本轮运行于同一台 Mac 的全新解包目录和受控进程环境，独立干净目标机待验。

Linux 的构建、全量 CTest、600 s 性能门、目标机分发负例和桌面验证未运行。Windows 打包继续延期。该批次未重跑历史长测，未执行独立复核，科学验收保持 `EXCLUDED`。#29 继续开放。
