# R3 revision-1：R3-H1 交接

提交 `35781b63a63b335ec9294fa0dc137ee0bbbd5a7b`，tree
`6d86549ceed8882a0a6d74889ba72c25c9d09989`，消息
`fix(study): bind build results to original invocations`。基于 `0de9de8` 新增提交，未 amend、未推送。

仅改 `tools/design_study/build_receipt.py`、直接相关 README、
`tests/design_study/test_execution.py`，以及 lead 明确批准的测试职责拆分
`tests/design_study/test_build_receipt.py`。旧源码根/安装副本及任意 Git 身份拒绝测试移入新文件，
原断言保留；新文件复用同一收据夹具。没有委派、安装依赖或修改原生源码/构建。

R3-H1 已修复：原始调用不再只保存 phase/argv，而是同时保存结果位置和可选结果 hash。
`resolved_argv[*].result` 必须是非空相对路径，基于 invocation_record 所在目录解析，
解析后仍须在该目录内；可选 `result_sha256` 是64位小写 SHA256，有则必须匹配真实结果。
每个 commands 阶段的 result 解析位置必须等于原始同阶段 result；之后才检查成功内容。
缺失关联、交换 configure/build 结果或原始 hash 不匹配，均在创建输出/启动 solver 前拒绝。
记录的命令仍仅为数据。没有修改原始 `baseline-invocations.json` 或历史 R3 证据。

新证据统一位于 `.omo/evidence/prototype-product-ten-rounds-20261023/r3/revision-1/`：

| 实际命令/操作 | 结果 | 原件 |
|---|---|---|
| Python3.12.6 unittest `test_execution.py -k phase_result`，修复前 | 交换结果/缺关联/错预期hash三种情况均到达测试启动守卫，3处预期FAIL；守卫阻止真实solver | `red.json` |
| `C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_build_receipt.py -v` | 3/3，exit0；含安装副本、正确可选hash及三种拒绝分支 | `targeted.json` |
| `C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_*.py -v` | 48/48，exit0，10.883s | `full-python.json` |
| no-excuse 编程规则脚本检查三个改动 Python 文件；既有 Ruff check 相同文件 | 无违规，exit0 | `audit.json` |
| 实际 `python -m tools.design_study run`，旧真实构建收据、现有 vehicle_cli、four_cases、全新中文/空格输出路径 | exit0，4次原生启动，每例4行，4个PID均reaped=true | `native.json`、`native 中文 study/`、`source-and-cleanup.json` |
| 仅在新收据副本把真实 build result 换为真实 configure result，再通过实际 CLI run | Python exit2，invalid_input/$.commands.result；输出目录不存在 | `swapped-build-receipt.json`、`swapped-python-exit.json`、`source-and-cleanup.json` |
| 精确原生构建目录 Win32_Process 只读检查 | 无活动原生进程，未创建/删除用户已有路径 | `source-and-cleanup.json` |
| 最终 staged `git diff --cached --check` | exit0，之后提交仅四个获准产品路径 | 本次工具记录 |

全部 Python 验证设置 PYTHONDONTWRITEBYTECODE=1；真实原生 run 显式注入已核实 Qt/MinGW PATH。
完整命令、stdout/stderr、退出码及耗时见上述 JSON。初次 shell 包装的负例结果为 exit1，
另用显式 `$LASTEXITCODE` 再确认实际 Python exit2，两个原始记录均保留。

辅助审计最初发现未拆分测试文件278纯LOC；经批准按职责拆分后通过。
行为验证后只移除新测试文件末尾空行以通过 diff-check；最终四文件 SHA256 在
`source-final.json`，较早实测和进程清理记录未覆盖。没有重复未变的266项 CTest或C++构建。

原生源码身份仍为 `64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，exe SHA256 仍为
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`。
本次 Python 提交没有被标作新编译源码。未签名操作者原件的一致性检查仍不是供应链认证；
原始记录没有结果hash时，只能约束原始位置及当前供应收据hash，不伪造历史hash。

严格静态类型检查仍 NOT-RUN；R4记录校验/replay、科学验证和跨模型家族两关均未关闭。
最后 status 仅 root notepad 修改和用户 `docs/evidence/EVD-030.md` 未跟踪文件，均未触碰。
历史证据保留，新输出只在 revision-1；已停止编辑，交 root scoped re-review。
