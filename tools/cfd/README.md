# 外部 CFD 离线任务入口（Windows PowerShell 5.1）

**状态：工程未完成（engineering incomplete），科学未验证（scientificState=unvalidated）。**
冻结的 2% 精度门槛不变；入口测试、原生退出码或历史 cavity 冒烟均不能证明满足该门槛。
当前不宣称完整服务就绪（full service ready）。环境与工具先读
[ENVIRONMENT](../../docs/ENVIRONMENT.md)，任务契约见
[cfd-job-2 schema](schemas/cfd-job-2.schema.json)。

## 显式调用同一任务服务

`run-case.ps1` 只有三个必填参数：`-Action`、`-Job`、`-Python`。
`-Job` 是已有任务 JSON 的绝对路径；`-Python` 是经核实的固定解释器绝对路径。
不自动创建任务、选择 solver、补齐缺失配置或启动计算。下面的 JobPath 是路径示例，
执行前须替换成已准备、已审核的实际任务；从当前 checkout 根目录逐条选用命令。

```powershell
$JobPath = 'C:\cfd-jobs\reviewed-run\job.json'
$FixedPython = 'D:\数字汽车\tools\.venv\Scripts\python.exe'

.\tools\cfd\run-case.ps1 -Action preflight -Job $JobPath -Python $FixedPython
```

`preflight` 检查契约、输入与配置对应的运行能力，返回 JSON 与退出码，不自动开始计算。
以下是各自独立的显式操作，均使用上述同一 `$JobPath` 和 `$FixedPython`；
`start` 仅在已授权运行且全部前置条件满足时由调用者执行。

```powershell
.\tools\cfd\run-case.ps1 -Action start -Job $JobPath -Python $FixedPython
.\tools\cfd\run-case.ps1 -Action status -Job $JobPath -Python $FixedPython
.\tools\cfd\run-case.ps1 -Action cancel -Job $JobPath -Python $FixedPython
.\tools\cfd\run-case.ps1 -Action continue -Job $JobPath -Python $FixedPython
```

| Action | 语义与边界 |
|---|---|
| `preflight` | 显式核查当前任务与配置；缺少必需能力时报 blocked，不安装或配置环境。 |
| `start` | 请求执行同一服务任务；前置条件不足时拒绝，不能凭成功样式日志绕过。 |
| `status` | 查询既有任务/回执；缺少可验证所有权或完整封存证据时保留 unknown，不自动恢复。 |
| `cancel` | 请求原有拥有者取消；无匹配拥有者时不向未知 PID 发信号，不伪称已清理。 |
| `continue` | 请求显式续跑；必须保留原历史和累计预算，缺少清理/事务证明时拒绝，不重置预算或自动新建 run。 |

wrapper 在 checkout 根目录调用 `Python -B -m tools.cfd.job <action> --job <absolute-path>`，
各参数独立传递，不插值成 shell 命令；`-B` 禁止本次 Python 进程写入字节码缓存。
退出后恢复调用者目录，并原样返回 Python 退出码；调用者应立即检查 `$LASTEXITCODE`
及 JSON 诊断。`0` 仅表示该操作成功，不表示 CFD 科学验收。

| 服务退出码 | 含义 |
|---|---|
| `2` | 输入、契约或操作不合法 |
| `3` | blocked，所需运行能力/证据未满足 |
| `4` / `5` / `6` | 取消 / 存储失败 / 原生阶段失败 |
| `8` | 所有权、恢复或结果不确定 |
| `124` | 有界预算耗尽 |

PowerShell 参数绑定或路径校验失败也返回非零，可能仅有 stderr；不要将其当成服务 JSON。
旧 schema1 清单只允许只读 `status` / `preflight` 检查，不自动升级；
`start` / `cancel` / `continue` 拒绝 schema1，保留原始字节与历史日志引用。

## 可选 CFD 的阻塞与验证边界

WSL2/OpenFOAM 是可选运行环境。安装过 SDK、历史成功或存在任务入口均不保证当前任务可执行。
未配置 runtime 的任务会报告缺少原生资源限额、受控清理、存储/持久化、所选版本解析器等能力，
返回 blocked；显式 runtime 还须核实其固定程序、所有权、预配置存储与授权。
wrapper 不安装工具，不提权，不创建挂载，不启动 systemd 配置步骤，也不隐式选择 runtime。
本次 wrapper 测试覆盖任务自有 stub、schema1/无效 JSON 和未配置 runtime 的任务阻塞路径，
不执行真实 solver 或 systemd；
不能据此声称已完成原生 CFD、完整服务、CFD → AeroMap 接入或精度验证。
应用已有的通用文本导入与受限平面消费见 [adapters/aero](../../adapters/aero/README.md)。

## 案例来源与历史证据

`cases/icoFoam-cavity/` 取自 OpenFOAM 官方源码镜像
`gitlab.com/openfoam/core/openfoam`（tag `OpenFOAM-v2606`）的
`tutorials/incompressible/icoFoam/cavity`，沿用 **GPL-3.0** 来源说明，仅用于通路自检。
历史 2026-10-11 cavity 记录及其环境属于当时通路，见
[历史清单样例](evidence/cavity-manifest-example.json)；本次未重跑，不能作为当前服务验收。
`Mesh OK`、单元数和退出 0 均不等于载荷统计、网格收敛或冻结 2% 门槛通过。

## 有界 wrapper 回归

只使用固定 Python 标准库与实际 `powershell.exe`（Windows PowerShell 5.1），不依赖 PowerShell 7。
先将 `CFD_TEST_EVIDENCE` 设置为本任务独占的绝对证据目录，再从 checkout 根目录运行：

```powershell
& $FixedPython -B -m unittest tools.cfd.tests.test_wrapper_contract -v
```

测试保留每次入口调用的 argv、cwd、PID、起止时间、stdout/stderr、退出码；
所有临时模块、缓存与回执写入指定证据目录。stub 结果仅证明 wrapper 参数契约。

## Registered QA scenarios (verify_integration.py, task23)

python -B -m tools.cfd.verify_integration --context ABS_JSON --scenario NAME --evidence NEW_ABS_DIR

- Every approved-plan scenario is registered. Scenarios whose complete interface is not implemented return **nonzero blocked with executedSamples=0** and are never reported as PASS.
- Registered real-execution handlers run the actual CTest target from an absolute BuildDir in the context (Ctest optional; defaults to ctest on PATH): qt-job-* → ^cfd\.qt_job$, viewer-* → ^cfd\.qt_fields$, qt-map-* are blocked until the complete consumer exists. A passing handler is recorded as passed_software with zero live solver samples.
- application-freeze-replay, bundle-replay-and-rights, bundle-no-false-completion and the live/physics/quality scenarios stay blocked until G-PORTS/DES-038, an approved profile and real solver/reference inputs exist.
- Dispatch tests: python -m unittest tools.cfd.tests.test_integration_dispatch (registration completeness, blocked/0-sample semantics, missing BuildDir not passed, relative paths rejected).

- Trust boundary: BuildDir/Ctest identity is only the context-declared CTestTestfile path and ctest executable; it is not bound to source/build hashes. A stale or forged context remains a residual trust limitation and is not a scientific pass.
