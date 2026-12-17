# TASK-003：LEIWU 隔离环境验证

执行者：Codex（GPT），2026-10-22 UTC。结论：**验证已执行，当前机器未通过工程门；科学 unvalidated**。未修改产品、测试、锁文件或冻结验收条件；用户已明确授权报告完成后集成 main。

## 基线与环境

- 工作目录：`C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat`，执行时 HEAD `9c1ce8487503cfd5120a9175edbfaa44c2b058f6`（origin/main）。执行前后 `git status --short` 均为空，报告随后新增。
- OS：Windows NT 10.0.22631.0；Git 2.45.2.windows.1。
- 系统默认 Python 3.14.3 不适用（TASK-001 已记录入口失败）；实际使用已安装的 `C:/Python312/python.exe`，版本 **3.12.6**。
- 新建 `experiments/mcp-lab-runtime/.venv`，Python 3.12.6、初始 pip 24.2；未升级 pip。此目录 Git 忽略，不引入项目新依赖。
- 后续 Python 命令设 `PYTHONDONTWRITEBYTECODE=1`。未设置替代 CLI 路径、放宽程序哈希或使用宿主私有运行时。

## 实际命令与退出码

下文 `$LabPython` 指 `experiments/mcp-lab-runtime/.venv/Scripts/python.exe`。

| 命令 | 退出码 | 实测结果 |
|---|---:|---|
| `C:/Python312/python.exe -m venv experiments/mcp-lab-runtime/.venv` | 0 | 隔离运行时建立 |
| `$LabPython -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes --no-cache-dir -r tools/mcp_lab/requirements-win-cp312.lock` | 0 | 29 个固定包安装成功，含 mcp 2.3.0 / pywin32 312 / jsonschema 4.26.0 |
| `$LabPython -m pip check` | 0 | `No broken requirements found.` |
| `$LabPython -m tools.mcp_lab doctor --offline --json` | 4 | `ok=false`，`offline=true`，`scientificStatus=unvalidated` |
| `$LabPython -m unittest discover -s tests/mcp_lab` | 1 | `Ran 324 tests in 65.849s`；`FAILED (failures=37, errors=102)` |
| CTest | NOT-RUN | 缺少项目规定版本的 C++ 工具链、Qt SDK 与当前候选构建产物 |
| format-check | NOT-RUN | 缺少规定 LLVM 23.1.3 及项目构建目录；未拿全局其他版本替代冻结门 |

安装任务卡明确要求建立隔离运行时，故按已登记的固定包/哈希安装；未运行会下载整套 Qt 的 setup，也未引入新的工具版本。

## doctor 关键输出

| check | 状态 | 实际证据 |
|---|---|---|
| python | pass | 3.12.6，解释器来自上述隔离目录 |
| packages | pass | lock SHA256 `6feea4633bec30ba2f377824e17d9ea2c5a608d1e33433e6a8eb701c05e9725c` |
| protocol | pass | 2026-07-28，SDK httpx2 ASGI diagnostic；Host 拒绝 421、Origin 拒绝 403 |
| sqlite | pass | SQLite 3.45.3；WAL / foreign_keys=1 / busy_timeout=5000 / synchronous=2 / integrity_check=ok；临时目录已清理 |
| jobObject | failed | `job_object_unavailable: unexpected owned image identity`；System32/conhost.exe 实际 SHA256 `f801e65f937827635eb462caf8cacbd473b9fc5ca428a9216a60c686f45802c1`，冻结文件为 `c86146188b78e484f32cc29e2331689659943b47689a85570342044f499938ac` |
| vehicleCli | failed | 缺少本 worktree 的 `build/vehicle_cli.exe` |
| codexCli | failed | 缺少 `%LOCALAPPDATA%/OpenAI/Codex/bin/896a0166b774037a/codex.exe`（固定 0.163.0-alpha.10.2） |
| applicationHttpServer / hostCodexLegacy / identity / isolation / heartbeat / live | not_run | offline doctor 不调用模型；不能将 SDK 诊断当作宿主/live 验收 |

## 单测结果与解释

324 为 unittest 的测试方法数。根据失败详情去掉子测试参数后去重，**120 个测试方法至少失败一次，204 个测试方法通过**；37 failures + 102 errors = 139 条失败记录，其中含同一方法的多个子测试，不能用 324−37−102 算通过方法数。无 skipped 报告。进度符号亦为 204 个 `.`、37 个 `F`、102 个 `E`，与上述口径一致。

失败记录按最终异常分类：

| 类别 | 记录数 | 说明 |
|---|---:|---|
| `FileNotFoundError`：缺车辆 CLI | 85 | Candidate.capture 在执行求解器前失败 |
| campaign create 的 `AssertionError` | 36 | CLI 返回 exit=7，错误原文是缺车辆 CLI |
| `FileNotFoundError`：缺固定 Codex CLI | 9 | 未替换成其他版本 |
| `FileNotFoundError`：缺 `.codex/models.json` | 5 | 未读取或复制用户凭据配置补齐 |
| `FileNotFoundError`：缺 experiments 原件 | 2 | catalog.previous.json 与 provider-rejected-event-00003.sse 不随 Git 提供 |
| `job_object_unavailable` | 1 | conhost 固定身份与本机不同 |
| `AssertionError: LabError not raised` | 1 | `test_guard_wire.GuardWireTests.test_unknown_delta_role_nested_content_and_type_changes_fail`；需产品复核，不能归入环境缺失 |

最后一项见 REV-043 的响应扩展复核。这里只记录失败，不改测试预期或实现。测试中的 native 集成入口依赖的车辆 CLI 与固定 Codex CLI 均不存在；未为它们安装替代产物，未调用实际求解器或真实 provider。Python 本地进程、SQLite、loopback 夹具仍按现有测试运行。

## C++ 环境差异

实际 PATH 输出：CMake 3.31.10、Ninja 1.13.2.git.kitware.jobserver-pipe-1、MinGW GCC 15.2.0、clang-format 21.1.8。项目规定分别为 3.31.6、1.11.1.git.kitware.jobserver-1、13.1.0、LLVM 23.1.3。主工作目录与隔离工作树均未具备规定的 `tools/.venv` / `tools/qt` / `tools/llvm` 对应产物。本轮不安装大型 C++ SDK、不用其他版本充当正式验证，不声称 CTest 或 format 通过。

## 原始日志定位与限制

日志保留在本 worktree 的 Git 忽略目录：

| 文件 | SHA256 |
|---|---|
| `experiments/TASK-003-doctor.log` | `c788cd3ee8046440a876909c472263662feb3b210e996d404d240565a543cf23` |
| `experiments/TASK-003-unittest.log` | `bb644711380791b2d13245eed9ed049858f76a69ce25f35c84b26246b70c7252` |

这些是 Windows PowerShell 5.1 捕获的文本日志（含 stderr 的 NativeCommandError 展示与折行），非程序 stdout 原始字节。日志未随 Git 推送，本报告保留命令、退出码、计数、错误分类和关键原文；其他机器复验应重新运行，不能把本机日志路径当可获取证据包。未借本轮结果更新 ACCEPTANCE/PHYSICS 状态；不构成独立跨家族科学验收。
