# REQ-039.3 实现交接

已提交 `0de9de85637679a74f50f8959c6023d80fbe9bd4`，消息为
`feat(study): execute bounded native solver studies`，未推送。仅提交以下七个分配文件：

- `tools/design_study/build_receipt.py`
- `tools/design_study/execution.py`
- `tools/design_study/process.py`
- `tools/design_study/result_types.py`
- `tools/design_study/cli.py`
- `tools/design_study/README.md`
- `tests/design_study/test_execution.py`

最后 status 仅剩 root 的 `.omo/notepads/prototype-product-ten-rounds-20261023.md`
修改及用户 `docs/evidence/EVD-030.md` 未跟踪文件；均未纳入提交或修改。
本报告及 R3 原件位于忽略目录，留给 root 审阅/选择落盘；没有委派、安装依赖或修改 C++/CMake。

## 实现行为

`run --input FILE --solver EXE --output NEW_DIR --build-receipt FILE`
先严格准入定义、计划和构建收据，再在新独占目录顺序运行单个可信原生 vehicle_cli。
构建收据固定为 `vehicle-cli-build-receipt-1`，记录命令只作为数据，绝不执行。
实际 Git commit/tree/native diff、原始调用/结果 hash、CMakeCache/build.ninja、原构建 exe
和当前工具文件 hash 相互核对；工具 hash 明确标为 current_measurement，来源为
operator_record_not_attestation，不声称签名供应链证明。

显式 source_root 与 wrapper 安装目录独立；实际 solver 可以是其他目录中的同 hash 副本，
原构建 exe 仍单独核对。真实副本测试观察到 argv[0] 确实指向复制后的 exe。
只把 PATH/SystemRoot/WINDIR/TEMP/TMP/GCC_EXEC_PREFIX/LANG/LC_ALL 传给 solver 并写入收据。

提前冻结 run/replay 次数与墙钟份额，每例有效秒数为
min(case_timeout_s,total_timeout_s/(2*case_count))；本轮不消耗 replay 份额。
输入有界；日志每次总上限1 MiB；CSV/研究目录字节数采用10 ms轮询及退出后实测。
单独预留元数据/失败诊断空间，慢 intent 写入后再次检查墙钟和取消，防止逾期启动。
argv 直接 Popen(shell=False)，超时/取消只 kill/wait 本次 Popen 句柄，不按名称清理其他进程。

发布定义、计划、构建收据、执行起始收据、逐例 intent/CSV/manifest/日志/收据与总收据，
不覆盖已有文件；CSV/manifest/log 引用均在研究树内且为相对路径。
frozen dataclass/tuple 提供 R4 可消费的执行接口。失败、取消、超时、部分记录及 not_started
保留诊断；存储失败不返回成功。completed 只表示 exit0 且原生输出非空，尚不证明记录正确。

## 源码与二进制身份

原生编译源码仍为 `64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，tree 为
`a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`；实际 exe 为
`build/ten-rounds-baseline/vehicle_cli.exe`，SHA256 为
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`。
没有把 Python-only HEAD 标成重新编译源码。构建原始调用由 root 恢复在
`.omo/evidence/prototype-product-ten-rounds-20261023/baseline-invocations.json`；本轮不提交该 root 原件。

最终验证对应上述产品提交的文件内容；逐文件 SHA256、运行前 parent HEAD、运行后内容未变
检查均在 `r3/final-verification.json`。最后变更仅涉及 wrapper、测试和 README；C++ 身份不变。

## 实际验证

所有 R3 相对证据路径的共同根为
`.omo/evidence/prototype-product-ten-rounds-20261023/r3/`。

| 命令/实际操作 | 结果 | 原件 |
|---|---|---|
| Python3.12.6 `-m unittest discover -s tests/design_study -p test_execution.py -v` 初始 RED | 8项/9处预期断言失败，缺执行接口与 CLI | `red.txt` |
| 显式 source root/安装副本及慢写盘 RED | 分别复现旧位置绑定拒绝、逾期仍启动1次；修复后通过 | `red-source-installed.txt`、`red-slow-storage.txt` |
| `C:/Python312/python.exe .omo/evidence/prototype-product-ten-rounds-20261023/r3/verify.py final`（PYTHONDONTWRITEBYTECODE=1，显式 Qt/MinGW PATH） | exit0；真实 native 四例及安装副本四例，共8次；每例4行，中文/空格路径正确 | `final-native-happy.json`、`final-native-observations.json`、`final-installed-copy.json` |
| 同脚本：既有输出哨兵、错 hash 副本、超短 run deadline | 既有输出exit1且hash相同；错hash exit2且无新目录；deadline exit1/timeout/0次启动 | `final-existing-output.json`、`final-mismatched-copy.json`、`final-cli-timeout.json` |
| 同脚本：Python进程 fault fixtures | timeout/cancel/nonzero7/log-limit 全部显式失败并 wait；旁边独立fixture始终存活；临时目录已移除 | `final-process-faults.json`、`final-cleanup.json` |
| `C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_*.py -v`（最终脚本实际调用） | 47/47，exit0，10.685s；含日志存储失败、缺manifest、取消、CSV/disk限额与源码身份拒绝 | `final-verification.json` |
| wrapper `--help`、`run --help` | 均exit0 | `final-verification.json` |
| 既有 SDK `ctest.exe --test-dir build/ten-rounds-baseline --output-on-failure --parallel 4`，显式 Qt/MinGW PATH | 266/266，exit0，69.87s；编译原生源码仍是上述 baseline | `ctest.json` |
| 同 SDK `cmake.exe --build build/ten-rounds-baseline --target format-check` | exit0 | `format.json` |
| no-excuse Python规则脚本、既有 `C:/Python314/Scripts/ruff.exe check` 分配的6个Python文件 | 无违规/exit0；辅助工具不成为产品运行依赖 | `audit-final.json`；最终相同命令结果见本次工具记录 |
| `git diff --cached --check`、核对仅七个产品路径后 commit | exit0 | 本次工具记录 |
| Win32_Process 精确构建目录只读查询 | exit0，无匹配进程 | `process-final.json` |

完整 argv、stdout/stderr、退出码及耗时引用上述 JSON，不在报告复制整份日志。
辅助审计脚本最初两个推测路径不存在；用 rg 定位实际 `scripts/python/` 后运行通过。
没有安装缺失的 basedpyright/JSON LSP；严格静态类型检查 NOT-RUN，不把 Ruff 当类型检查器。

早期 `native 中文 study/` 为首次开发探针，当时的 build_receipt_sha256 还引用输入原始编码，
后续已修正为绑定实际保存的规范 JSON；旧探针保留历史，不作为最终收据消费者输入。
`verified native 中文 study/` 与无 final 前缀文件是中间验证；以 `final-*` 及
`final verified native 中文 study/` 为本次最终源码证据。

## 剩余边界与交接

当前无阻碍 R3 工程交接的已知依赖。R4 的完整性检查、原生 replay、指标尚未实现，
必须在后续不可变新收据中扣减已预留次数/墙钟；不应修改 R3 历史收据。
纯 bundle verify 将来不应读取收据中的旧绝对构建路径，本轮未实现该功能。

仅支持可信且不派生子进程的本地 vehicle_cli；不提供恶意二进制沙箱、内存/CPU配额、
硬磁盘配额或父进程硬崩溃恢复保证。CSV/disk可能在检测前超量，日志越界仅保留有界失败前缀。
如果磁盘完全不能写入，最终收据可能无法发布，CLI明确输出 I/O失败，已有部分产物保留。

工程完成不等于科学验收；科学状态 UNVALIDATED，未经独立复核。独立模型家族的两关由 root
后续安排。没有新增物理、真实标定/实测验证或精度声明。按要求未推送，停止编辑等待 root 接手。
