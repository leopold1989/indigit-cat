# Copilot 接手记录：Task15 / Task20

- 建立时间：2026-11-03T16:46:34Z（Asia/Shanghai：2026-11-04 00:46:34）。
- 会话：`d75b466f-301e-4b33-b389-13144271f264`；执行者 Copilot Auto，实际模型家族和 effort 未验证。
- ROOT：`C:\Users\94720\.copilot\repos\copilot-worktrees\数字汽车\leopold1989-special-disco`。
- 分支：`leopold1989-three-qt-handoff`；基线 HEAD：`f759e494a4aff9856c9a0411c3ecc03137216fba`。
- 用户启动授权：根据本分支交接 README 推进原计划；不自动安装、不运行 WSL/CFD/管理员操作，不合并 main，不复用旧 grant/lease，不触碰共享盘符映射。
- 初始 Git 状态：tracked、staged、untracked 均无差异。
- 交接包基线：Python 3.12.6 执行 `python -B codex\tasks\copilot-three-qt-20261103\verify_handoff.py`；2094/2094，errors=0。仅证明 manifest 所列文件完整，不证明当前环境或验收就绪。
- 基线状态：原任务 1–7、9–13 为历史确认完成；8 为 `closed_unmet`，14–36 未整体验收；F1–F4 待完成。历史结果只适用于其原候选。

## Task15 批次

- 目标：在不启动 worker、服务或浏览器的范围内，核对并改善 Task15 新机器执行身份绑定。
- 唯一写者：本会话；初步范围为 Task15 QA 适配源码及其针对性测试，另更新本交还记录。不会改历史证据、旧 proposal、冻结门槛或科学状态。
- 已确认环境缺口：本工作树无固定 Qt/MinGW、CMake/CTest、native worker、`workbench\node_modules` 或登记的隔离服务运行时；本机可发现 Python 3.12.6、Node 24.20.0、npm 10.9.2 和 Chrome。未安装任何工具。
- 历史 `.omo` 中 `tasks14-15-source-scope.json` 和 `original-row-scope.json` 未随包解析；不得生成文件冒称原件。随包纯测试 fixture 包含 157 行、376 个拒绝领域，其行的全部共同字段与当前 `qt-parity-v1.json` 的 Task15 行一致，但这不是原始文件字节或真实 UI 运行证据。
- 缺失原件的历史相对路径为 `.omo\evidence\three-qt-full\core-20261102T065702Z\task-15\original-row-scope.json` 和 `.omo\ulw-execute\three-qt-complete-physics-platform-20261031\assignments\tasks14-15-source-scope.json`。
- 旧 Task15 适配器仍固定原机器的构建路径、worker 哈希、phase 和截止时间；旧 browser 插件也不是项目依赖。新上下文、source gate、受控外层启动器、独占目录和真实 grant/lease 均尚未建立。
- 本次 Task15 happy/failure：**NOT_RUN**；科学状态 `unvalidated`。未启动服务、浏览器、worker 或后台作业。
- 跨家族复核：**未进行**；当前 task 工具的显式模型列表未列出仓库要求的 DeepSeek V4 Flash，profile 实际路由未验证，不静默换模型。

## 已登记的有限源码批次

- 写入范围：`workbench\tests\native-ui-integration.browser.test.mjs` 的 Task15 Python 身份绑定，新增对应 Node 单元测试；新增只读 Task15 矩阵语义对照工具及 Python 单元测试。不改变 Task14 路径、不运行 UI 或改写原始证据。
- 依据：当前 QA 使用的 Python 在 Task15 浏览器脚本中固定为历史个人路径，而新的运行上下文已有 `tools.python` 的绝对路径、字节数和 SHA-256；原始矩阵路径未随包交付。
- 验证命令（均从 ROOT、仅使用当前已发现的解释器）：`node --test workbench\tests\task15-tool-binding.test.mjs`；`python -s -B -m unittest tests.test_task15_scope`。预期各自有限退出，不启动 native worker、服务或浏览器；无额外依赖、安装或网络操作。
- 本批授权来自用户启动交接后的源码推进，不是 Task15 运行 grant；不创建或消费 native 运行租约。输出为单元测试结果及供复核的派生矩阵，绝不替代原始矩阵或真实验收。

## Task15 批次实际结果

- 本节结果及其哈希为 Task15 首批的中间快照；入口后续变化见下方“Task15 Python 入口批次实际结果”，不能把本节文件哈希当作当前候选。
- `workbench\tests\native-ui-integration.browser.test.mjs`：仅在 Task15 shipping 模式下，Python 从当前 context 的 `tools.python` 解析，并校验绝对 `.exe` 路径、字节数和 SHA-256；Task14 保留原选择。其他已登记工具复用相同解析逻辑。**首批时** `tools\three_qa.py` 的 preflight 和 `tools\three-qa.ps1` 仍使用旧 Python 路径；后续入口批次处理了这两处，但旧 phase、worker、浏览器加载器及其余原机绑定仍未解决。
- `tools\task15_scope.py`：校验随包纯测试 fixture 和生成脚本的固定哈希，并与当前 parity contract 比较 157 行的全部九个共同字段及 376 个拒绝领域；不读取到的原件继续标 `not_delivered`。派生副本只能写在 checkout 外、不得覆盖已有文件，明确标记 `derived_review_only`、`acceptanceAuthority=false`、`runtimeEvidence=false`。
- 新增 `workbench\tests\task15-tool-binding.test.mjs` 和 `tests\test_task15_scope.py`。本批全部源码仍未提交；没有改写旧 manifest、原始证据或验收状态。

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `workbench\tests\native-ui-integration.browser.test.mjs` | 158134 | `d953f8171687634a9a1cb0d537f087baa75c3a726c334e9fa43e0c375df3afd6` |
| `workbench\tests\task15-tool-binding.test.mjs` | 2669 | `2b55946a05b413f8f20fce8a58abf03223a5f1b0dc6b6efa261b66b9fd381a5a` |
| `tools\task15_scope.py` | 8733 | `548736ef513cf87288e765ea36eda9a99f028806ca9ecec891a228576fd59cbb` |
| `tests\test_task15_scope.py` | 5320 | `c32b96926de7dbb1ab8b193d998d70dc9092da98c22cc598991fde0f5e9daa4d` |

实际执行（均从 ROOT）：

| 命令 | 结果及范围 |
|---|---|
| `node --test workbench\tests\task15-tool-binding.test.mjs` | exit 0，4/4；仅模块级工具绑定，无浏览器或 worker |
| `python -s -B -m unittest -v tests.test_task15_scope` | exit 0，6/6；仅复制范围与拒绝条件 |
| `python -s -B tools\task15_scope.py --output <会话目录新文件>` | exit 0；157 行、376 个拒绝领域、533 槽，仅供复核 |
| `git diff --check` | exit 0 |
| `python -B codex\tasks\copilot-three-qt-20261103\verify_handoff.py` | Task15 批次中间结果：exit 1；2093/2094，index 2013 的 size 和 SHA 不符，均源于本批有意修改的 UI 适配文件；最终状态见下方 Task20 结果 |

最终派生文件为会话目录 `files\task15-derived-scope-final.json`，409427 字节，SHA-256 `af2b4fbef5cade2d26548e35a80e7171d98b331ce97fcdce519970af128aeffd`。其 fixture SHA 为 `27f0b3d8aad6593d8392f973a89a3d0d31133c557c5605dc259987dc9e6aa181`；被比较的 parity contract 原始字节 SHA 为 `1aff370282e6f54ec1af4284df0af70fee3d4189d75abf8b1065213ad8103eed`。日志在同一会话目录的 `files\task15-tool-binding-final.log` 与 `files\task15-scope-tests-final.log`。这些输出不是原矩阵、source gate 或实际 UI 证据。

未运行 Task15 happy/failure、真实 UI、构建、WSL、CFD、管理员操作、安装或网络操作；没有创建或消费运行租约。**未经独立复核**：task 工具的显式模型列表未列出仓库要求的 DeepSeek V4 Flash，profile 实际路由和 Auto 实际家族均未验证；没有派发或拒绝回执，不能声称发生模型调用错误。科学状态仍为 `unvalidated`。

## Task20 有限源码批次登记

- 唯一写者：本会话。范围限于 `tools\cfd` 中私有 owner、登记、seal、日志和 continue 的 generation 身份比较，以及直接相关的软件测试；不执行环境变更、原生运行、WSL、CFD 或管理员操作。
- 原因：Python 将 `False == 0`、`True == 1` 和 `0.0 == 0` 判为真，现有部分 decoded JSON 身份比较可能因此把非整数 generation 当成原始整数 generation。Task20 要求保留精确的同一 run/generation 身份；任何修复都不能让 JSON 自身成为 authority 或放宽原有运行 guard。
- 本批只修复和测试该明确的软件边界；不宣称两个 Task20 契约、完整资源闭包或任何 Task25 运行前置条件已闭合。

## Task20 批次实际结果

- 本节文件哈希和 2085/2094 是该批的中间快照；入口及后续 S3 批次会改变当前候选，最终清单对照见后文。
- owner generation 使用与现有 job schema 一致的 `0..9007199254740991` 整数边界，布尔值、浮点别名和越界值不再作为原身份；共享常量置于私有协议模块，不修改 schema。对 owner frame、注册表、seal、journal、外部 receipt、observer、claim 和 continue 的相关比较，按原字段类型或规范 JSON 字节拒绝数值类型别名；日志预算分区、continue 的零 pending 与既有 child intent 亦按类型匹配。
- S3 软件边界同时拒绝原线程仍存活、回执报告未 join，或 actor / resource 身份与原对象记录不一致的情形。**线程不存活本身不证明调用过 join**；本段所述批次尚未补充实际 join，后续源码修正和原生运行限制见下方 S3 批次。
- 新增 `tools\cfd\tests\test_task20_owner_identity.py`，含真实临时 journal/receipt 字节、模拟的 continue/S3 边界及 Windows 临时独占 claim 句柄。claim 用例在重命名前拒绝类型别名，目录 flush 被模拟；这些都不是 native runtime 证明。`docs\design\cfd-runtime-binding-proposal.md` 增加了边界与未完成事项，不改变历史处置。
- 修复前最初 8 个新测试出现 22 个失败子例（RED）；进一步核对预算和 continue 时，3 个测试出现 7 个失败子例，随后修复。完整新增测试为 16 个。最终 48/48 软件回归通过，其中包含这 16 个测试；此前的 45/45 和 46/46 均为中间结果。所有结果仅适用于本次未提交候选。

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\cfd\job.py` | 78551 | `c6fbfb52a3497e955c722ecb3e0fcbc58ef79ce5d63bf04e1f7160b7bc348e8c` |
| `tools\cfd\task20_authority.py` | 8565 | `b0629546f9d48c985e9705915d105dc15e3c002dd922a3f37cfc9adf5acf0ca4` |
| `tools\cfd\task20_continue.py` | 7598 | `e26edbd6075f7d5cf50b3fce6f68c115376f4dd2fbbd10790a9b5eea2e263124` |
| `tools\cfd\task20_ledger.py` | 10510 | `d54660a1252037003262e729273cf18d649ab5ae04274def7ef258d770c47156` |
| `tools\cfd\task20_observer.py` | 27238 | `a94fdd4ed0c7b7cdc580c50c0c2ae43b3845f4e6ddd1719be2068360f3bead0a` |
| `tools\cfd\task20_protocol.py` | 12377 | `0bbc3d1e0cb721d64985ac7317a89dd86a62cb8c8667cc79740eeb4e54721949` |
| `tools\cfd\task20_transactions.py` | 24485 | `e70d2b0eac8b28a6f736290c98adbd14e5a5748a04aadb345e98f8ad041677c2` |
| `tools\cfd\task20_writer.py` | 13375 | `5a21345d348aaecd415e41253b1a01aaaee34468ce7e5ccc69e291cbeb84c068` |
| `tools\cfd\tests\test_task20_owner_identity.py` | 29099 | `3195b07f05b99f05744128534d052b1f4dd4a5015cf9e70899efb86c59157683` |
| `docs\design\cfd-runtime-binding-proposal.md` | 43445 | `7ab49a63dc40b7e9dfc6074225f2dd14f8c08fcf6f0506df990058eda2d98149` |

最终验证（均从 ROOT；`-s` 不加载用户 site-packages，`-B` 不写 pyc）：

| 检查 | 结果及范围 |
|---|---|
| Task20 目标软件回归 | exit 0，48/48；选择 `test_task20_owner_identity`、`test_task20_authority_seal`、`test_task20_continue`、`test_task20_transactions`、`test_job.LogicalWriterTests`、`test_job.SealBytesTests`，仅排除无关的 96 MiB 多流压力测试；`CFD_TEST_EVIDENCE` 指向独占会话目录 |
| Task20 补充软件回归 | exit 0，41/41；`python -s -B -m unittest -q tools.cfd.tests.test_task20_runtime tools.cfd.tests.test_task20_corrections tools.cfd.tests.test_task20_final_accounting tools.cfd.tests.test_task20_completion tools.cfd.tests.test_task20_preparation`，使用另一独占会话目录；无实际 CFD 或运行时授权 |
| `node --test workbench\tests\task15-tool-binding.test.mjs` | exit 0，4/4；再次确认纯模块检查 |
| `python -s -B -m unittest -v tests.test_task15_scope` | exit 0，6/6；再次确认派生范围检查 |
| `git diff --check` | exit 0；只覆盖 Git 跟踪的差异 |
| 当前候选原始字节 | 上方 14 个 Task15/Task20 文件的字节数和 SHA-256 已逐项核对 |
| `python -B codex\tasks\copilot-three-qt-20261103\verify_handoff.py` | 该批结束时 exit 1；2085/2094、18 errors，均为以下 9 个有意修改的历史清单条目的 size 与 SHA 不符；历史 manifest 未改写 |

复现相同的 Task20 测试选择时，为 `CFD_TEST_EVIDENCE` 指定新的独占绝对路径，不覆盖已有证据：

```powershell
$env:CFD_TEST_EVIDENCE = '<新建的独占证据目录>'
@'
import sys, unittest
names = [
    'tools.cfd.tests.test_task20_owner_identity',
    'tools.cfd.tests.test_task20_authority_seal',
    'tools.cfd.tests.test_task20_continue',
    'tools.cfd.tests.test_task20_transactions',
    'tools.cfd.tests.test_job.LogicalWriterTests',
    'tools.cfd.tests.test_job.SealBytesTests',
]
def flatten(suite):
    for item in suite:
        yield from flatten(item) if isinstance(item, unittest.TestSuite) else (item,)
suite = unittest.defaultTestLoader.loadTestsFromNames(names)
tests = [test for test in flatten(suite)
         if not test.id().endswith('.test_96mib_multi_stream_request_cannot_exceed_cap')]
result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
sys.exit(not result.wasSuccessful())
'@ | python -s -B -
```

9 个历史条目为 `task20_continue.py`、`task20_ledger.py`、`task20_observer.py`、`docs\design\cfd-runtime-binding-proposal.md`、`job.py`、`task20_protocol.py`、`task20_transactions.py`、`task20_writer.py` 和 `native-ui-integration.browser.test.mjs`。`task20_authority.py` 及新增文件未由旧清单覆盖；旧清单既不是当前候选 inventory，也不是运行 source gate。

本次实际测试日志及独占测试文件保存在会话目录 `files\task20-owner-identity-red.log`、`files\task20-owner-identity-green.log`、`files\task20-accounting-red.log`、`files\task20-accounting-green.log`、`files\task20-regression-r3.log`、`files\task20-regression-evidence-r3\`、`files\task20-supplement.log`、`files\task20-supplement-evidence\`；最终清单输出为 `files\handoff-verification-r3.log`。未启动 CFD、WSL、受控服务或 native worker；没有安装、管理员操作、执行/消费真实租约或更改科学状态。当前更改仍**未经独立复核**。

## Task15 Python 入口批次登记

- 唯一写者：本会话。范围是 `tools\three_qa.py` 的直接脚本导入及 Task15 当前 Python/Node 工具校验、`tools\three-qa.ps1` 的 Task15 显式解释器绑定，以及直接相关测试；Task14 和其他任务继续使用原有固定入口。该批次只验证软件拒绝路径，不提供或消费执行 grant。
- 依据：当前未设置 `PYTHONPATH` 时，`python -s -B tools\three_qa.py` 在解析参数前因 `tools` 包不可导入而失败；此前记录的 Task15 preflight 和 PowerShell 入口仍固定原机器解释器路径。
- 计划中的新 Task15 内层调用须明确传入解释器绝对路径与期望 SHA-256，并与 context 的工具绑定及实际文件字节一致。外层仍必须独立绑定/审批调用、当前 context 和工具；这些参数、哈希或软件测试均不自行授予运行权限。测试可启动已存在的 PowerShell/Python 来拒绝不存在的 scenario，不启动 Task15 happy/failure、native worker、浏览器、服务、WSL 或 CFD。
- 关联扩展：既有 postflight 回归发现 `Path` 对象写入断言后使 QA 回执无法 JSON 序列化，修复同一入口的两处路径断言；浏览器行证据中的旧 PowerShell 调用字符串也缺少新绑定参数且不能证明实际外层调用，因此由 `tools\three_qa_native_ui.py` 向浏览器传递 Python 进程的原始参数，仅记录该内层事实，并更新既有浏览器适配源码与其纯单元测试。外层 OwnedJob/审批仍须另行证明，不能由此参数自证。

## Task15 Python 入口批次实际结果

- `tools\three_qa.py` 在直接执行时先接入当前仓库路径并拒绝被外部 `tools` 包遮蔽；仅 Task15 的 preflight/postflight 将实际 Python 和 Node 与 context 的绝对 `.exe`、整数长度及小写 SHA-256 比较。其他任务保留原固定路径。
- Task15 的 `tools\three-qa.ps1` 必须显式接收 `-PythonExecutable`、`-PythonSha256`，核对 context 和文件原字节，并在 Python 子进程退出前保留 context 与解释器的只读共享句柄。该 PowerShell、Python 和浏览器适配器现在一致接受有或无**单个** UTF-8 BOM 的 context；不支持的内容仍明确失败。Task14 和普通 `-List` 入口未切换。旧 packet 未包含新参数，不能复用。
- 既有 postflight 负例曾因 `Path` 写入 JSON 导致 14 个子例报错；两处原生来源断言改为可序列化布尔比较后回归通过。浏览器记录的 `Python process argv` 来自内层实际 `sys.orig_argv`，**不是**外层 PowerShell/OwnedJob 的实证或授权。Node 原生 `JSON.parse` 拒绝 BOM；补充单元用例先因缺少新解析入口失败，再接入带 BOM 解析后通过。
- 最终软件检查：`python -s -B -m unittest -v tests.test_task15_python_entrypoint tests.test_task15_scope tests.test_three_qa.PostflightTests tests.test_three_qa.VerdictTests tests.test_three_qa.Task20AdapterTests` exit 0，34/34；`node --test workbench\tests\task15-tool-binding.test.mjs` exit 0，7/7。日志中的若干 `status=FAIL` 是测试主动注入的拒绝情形，不是 Task15 真实运行结果。
- 这仍不是端到端移植：旧 phase、截止时间、原 worker 位置和哈希、private browser loader、原矩阵以及外层受控启动器仍未解决；Task15 真实 happy/failure、浏览器和 native worker 均为 **NOT_RUN**。

## Task20 S3 / 取消身份补充批次登记

- 唯一写者：本会话。范围限于 `tools\cfd\task20_context.py`、`task20_transactions.py`、`task20_protocol.py`、`task20_cancel.py` 及直接相关测试，必要时补充本交还记录和 `docs\design\cfd-runtime-binding-proposal.md`；不启动 WSL、CFD、原生 worker、服务或受控租约。
- 源码事实：`drain_payload()` 目前以线程已不存活生成 `joined=true`，并不在该处执行 join；创建 `RunContext` 时复制 caller 的线程列表，之后登记到 caller 的线程不会进入此快照。当前已核实的 `parent_observation` 在上下文创建前调用，不能据此声称现有运行已实际漏记；补充检查应覆盖未来登记、S3 前真实 join 和封存前集合未变化。线程 ID 可由系统复用，不用 ID 集合替代原线程对象。
- 同一调用链的 cancel 帧现用 Python 宽松相等比较 generation，`false` 或浮点别名可能被当作对应整数；沿用 owner 的精确类型规则拒绝并返回明确的否定 ACK。测试仅使用进程内真实 Python 线程和模拟端点，不证明原生线程、句柄、完整 actor/FD 或最终资源闭包。

## Task20 S3 / 取消身份补充批次实际结果

- context 与 caller 保留同一线程登记列表；S3 对唯一、已启动且已停止的实际 Python 线程在原截止时间内调用非阻塞 `threading.Thread.join(..., timeout=0)`，再冻结对象顺序及 name/Python ident/native ID。封存中的原 context 检查和 payload receipt 对照拒绝新增、替换、重排、身份变化、未启动、仍存活、重复对象及未完成的 join；不要求不同线程拥有互不复用的 native ID。这里证明的是源码会对其**已登记的 Python 对象**调用 join，不证明已部署运行已枚举所有实际线程或已完成内核闭包。
- `Owner.matches` 与既有 `Owner.require` 共用严格类型和值比较；取消请求 generation 为 `false`、`true` 或相等浮点数时返回否定 ACK，不触发取消。原 AF_PIPE 正例使用真实本地命名管道及 Python 子进程，端点和子进程由测试结束时关闭；它不是 Task20 的受控服务、WSL 或 native CFD 运行。
- 修复前的 S3 RED 日志记录了注册表复制、未调用 join、重复对象和线程回执顺序等失败；其中四个取消测试最初因夹具缺 `log_path` 报错，修正夹具后独立重跑，四个数值别名均实证错误触发取消。新增 S3 与取消测试再通过；该批定向组合 exit 0，**103/103**，按选择显式排除 1 个无关 96 MiB 多流压力测试，未将其计作通过。下一批新增两项后，当前候选的最新结果见下文。
- 该组合覆盖 `test_task20_s3_threads`、`test_task20_cancel`、`test_task20_owner_identity`、`test_task20_authority_seal`、`test_task20_continue`、`test_task20_transactions`、`test_task20_observer`、`test_task20_runtime`、`test_task20_corrections`、`test_task20_final_accounting`、`test_task20_completion`、`test_task20_preparation` 及 `test_job` 的 `LogicalWriterTests` / `SealBytesTests`。实际选择脚本与原始输出保留在下列日志和会话记录；测试数据写入独占 `files\task20-s3-final-evidence-r2\`。
- 无 native transport/完整 actor、FD、namespace、全资源、发布持久性或 G2 实跑证明，continue/reconciliation 和 Task25 未验收；科学状态仍 `unvalidated`。这些软件检查不创建 runtime grant。

复现该组合须使用新的独占证据目录，不覆盖已有输出；当前候选包含后来新增的两项，会选出 105 项：

```powershell
$env:CFD_TEST_EVIDENCE = '<新建的独占证据目录>'
@'
import sys, unittest
names = [
    'tools.cfd.tests.test_task20_s3_threads',
    'tools.cfd.tests.test_task20_cancel',
    'tools.cfd.tests.test_task20_owner_identity',
    'tools.cfd.tests.test_task20_authority_seal',
    'tools.cfd.tests.test_task20_continue',
    'tools.cfd.tests.test_task20_transactions',
    'tools.cfd.tests.test_task20_observer',
    'tools.cfd.tests.test_task20_runtime',
    'tools.cfd.tests.test_task20_corrections',
    'tools.cfd.tests.test_task20_final_accounting',
    'tools.cfd.tests.test_task20_completion',
    'tools.cfd.tests.test_task20_preparation',
    'tools.cfd.tests.test_job.LogicalWriterTests',
    'tools.cfd.tests.test_job.SealBytesTests',
]
def flatten(suite):
    for item in suite:
        yield from flatten(item) if isinstance(item, unittest.TestSuite) else (item,)
all_tests = list(flatten(unittest.defaultTestLoader.loadTestsFromNames(names)))
tests = [test for test in all_tests
         if not test.id().endswith('.test_96mib_multi_stream_request_cannot_exceed_cap')]
print(f'Selected {len(tests)} tests; excluded {len(all_tests) - len(tests)} unrelated 96 MiB stress test(s)',
      flush=True)
result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
sys.exit(not result.wasSuccessful())
'@ | python -s -B -
```

## Task20 原件回包身份补充批次

- 软件批次 `PASS`、真实 runtime `NOT_RUN`；登记时间 2026-11-03T17:56:32Z。唯一写者本会话，范围限于 `tools\cfd\task20_caller.py`、`tools\cfd\task20_context.py`、`tools\cfd\tests\test_task20_owner_identity.py` 与直接相关说明；不启动 WSL、CFD、原生 worker、服务或受控租约。
- 批次前核对发现：同一身份链的父运行观察响应曾以 Python 普通相等比较 generation/requestId 和 observer 身份，封存 native originals 曾以普通相等比较 generation/sequence，封存采样的原时钟 namespace 也未保持整数类型；`False`、`True` 或等值浮点可能别名原整数。修正采用既有 `Owner.require` 和类型精确字段/规范 JSON 对照，拒绝身份变化，保留原本有效请求路径。
- 批次基线（raw bytes / SHA-256）：`task20_caller.py` 16032 / `8adacefea959a2de29e2d9110267b258f0aecdcbfc7145e0b539933664ac922e`；`task20_context.py` 26174 / `6cf0f212beb2de1b7265b06cb372791ef5023dc455804db0182a4914785b9226`；`test_task20_owner_identity.py` 30715 / `ee2b83249316b138fb375e956a8fc45f2ba9da356a9f560d3f39a2ba380a04c3`。
- 先以 `python -s -B -m unittest -v` 执行新增的模拟端点正反例，记录修复前失败；修复后复跑该针对性检查和前述 Task20 有限软件组合。使用本机 `C:\Users\94720\AppData\Local\Programs\Python\Python312\python.exe` 3.12.6、ROOT 为本工作树，证据保存在会话目录的新文件；首个非预期执行错误停止。模拟回包不是原生 observer、native authority 或 runtime grant。
- 首次 RED 有 7 个父运行身份别名失败，另有 5 个封存子例因新测试夹具漏掉 binding 的 `id` 而出错，不能把夹具错误当成产品缺陷证据；该次已停止，原日志保留为 `files\task20-parent-originals-red.log`。之后仅修正测试夹具，并另行登记一次相同范围的 RED；未运行真实 runtime 或重复旧资源作业。
- 夹具修正后的 `files\task20-parent-originals-red-r2.log` 为 11 个预期失败子例、无夹具错误。紧邻的同一封存时钟身份比较还存在整数/浮点别名，新增两例测试后单独检查，避免仅修复回包而遗漏该链的输入。
- `files\task20-seal-clock-red.log` 记录了两种时钟 namespace 浮点别名以及此前四个封存 operation 别名在修复前被错误接受。源码修正后，`files\task20-parent-originals-green.log` 中两个针对性测试均通过；父回包使用既有 `Owner.require` 和规范 JSON 对照 observer 身份，封存回包和时钟身份做精确类型比较。
- 登记的同一选择器对当前源码最终执行 **105/105**，exit 0，仍排除 1 个无关 96 MiB 压力测试；日志 `files\task20-parent-originals-regression.log`，独占测试数据 `files\task20-parent-originals-regression-evidence\`。测试中的父观察与封存回包是模拟数据，不证明原生路径、真实运行权威或最终资源闭包。

## 当前候选与检查点（2026-11-03T18:01Z）

- 基线 HEAD 未变，17 个 tracked 文件修改、8 个 untracked 文件，index 无已暂存修改；其中下表列出 23 个源码/测试/相关文档，另有本 `HANDOFF.md` 与 `LATEST.md`。所有修改均由本会话写入，尚未提交。下表是原始磁盘字节，不是运行 source gate；handoff 自身不列自哈希。

| 当前文件 | 状态 | 字节 | SHA-256 |
|---|---|---:|---|
| `docs\design\cfd-runtime-binding-proposal.md` | 修改 | 44436 | `a3017dfab601f7ebf32d4c585362c6310b6320ba27c975a368a05ad453f408d9` |
| `tools\cfd\job.py` | 修改 | 78551 | `c6fbfb52a3497e955c722ecb3e0fcbc58ef79ce5d63bf04e1f7160b7bc348e8c` |
| `tools\cfd\task20_authority.py` | 修改 | 8565 | `b0629546f9d48c985e9705915d105dc15e3c002dd922a3f37cfc9adf5acf0ca4` |
| `tools\cfd\task20_caller.py` | 修改 | 16104 | `5ee49085049e9994d6fbe8dc01b86d78d55e0f038ed15de10bbf49e206ddb773` |
| `tools\cfd\task20_cancel.py` | 修改 | 6927 | `c631535cacc552e6c9a7fe9a7ba27510c841a9d3b830e845c8634091366a57a6` |
| `tools\cfd\task20_context.py` | 修改 | 26421 | `102690b801a769766083b28c0ded3c03277329352a8119b6bad556e710bcc24c` |
| `tools\cfd\task20_continue.py` | 修改 | 7598 | `e26edbd6075f7d5cf50b3fce6f68c115376f4dd2fbbd10790a9b5eea2e263124` |
| `tools\cfd\task20_ledger.py` | 修改 | 10510 | `d54660a1252037003262e729273cf18d649ab5ae04274def7ef258d770c47156` |
| `tools\cfd\task20_observer.py` | 修改 | 27238 | `a94fdd4ed0c7b7cdc580c50c0c2ae43b3845f4e6ddd1719be2068360f3bead0a` |
| `tools\cfd\task20_protocol.py` | 修改 | 12463 | `39bb9fe32fac499d07a21135ec1ea6d3c74e549e2ad0df5ef117df3ed13aca2b` |
| `tools\cfd\task20_transactions.py` | 修改 | 24412 | `f7152f0ce22d884b28d168f5d822f6f659e0a52492ba75d2c2866d902e9f58b9` |
| `tools\cfd\task20_writer.py` | 修改 | 13375 | `5a21345d348aaecd415e41253b1a01aaaee34468ce7e5ccc69e291cbeb84c068` |
| `tools\cfd\tests\test_task20_cancel.py` | 修改 | 4994 | `3f579437a11b64b9cc9f80f9b3b183471237d779f4970c306d481898870d561f` |
| `tools\three-qa.ps1` | 修改 | 4992 | `cb41434911c702ec255cdf172335ef1cef92797fa5e7c60be4e290f06be4acae` |
| `tools\three_qa.py` | 修改 | 79000 | `ad90772b7f7533f91dca166806ff57ed4575e05868bfce1ca67255c3f170f72b` |
| `tools\three_qa_native_ui.py` | 修改 | 47726 | `d496779a86b9958c332acef4c6bb945ea52690e31fb22a46fd64f4fc44384e2c` |
| `workbench\tests\native-ui-integration.browser.test.mjs` | 修改 | 158730 | `37a22ccb90f24c9626d6970ce3cab1758ff99bc5fbd23e081c6726b96230bd34` |
| `tests\test_task15_python_entrypoint.py` | 新增 | 17546 | `7631b5d1c109aae0b53dea194f14d75397424dfdc8c6cef76653a42a69542b69` |
| `tests\test_task15_scope.py` | 新增 | 5320 | `c32b96926de7dbb1ab8b193d998d70dc9092da98c22cc598991fde0f5e9daa4d` |
| `tools\cfd\tests\test_task20_owner_identity.py` | 新增 | 38219 | `41ffa7779ec5da519b28a1d4ac3bca0f238322f119f34edfdd0850e85e0cba89` |
| `tools\cfd\tests\test_task20_s3_threads.py` | 新增 | 10321 | `8ded75f84001f5dc9c93ab2233da039ebaa080b61a1494a8533d7dbdce1f733c` |
| `tools\task15_scope.py` | 新增 | 8733 | `548736ef513cf87288e765ea36eda9a99f028806ca9ecec891a228576fd59cbb` |
| `workbench\tests\task15-tool-binding.test.mjs` | 新增 | 3676 | `79d4cdea9fc2d8227bde6837785e20ae1b8c2e8be8dbe30435db038b00fc4e18` |

`python -s -B codex\tasks\copilot-three-qt-20261103\verify_handoff.py` 对当前源码 exit 1，2079/2094，30 errors；逐项比对确认 15 个不符项全部是本会话有意修改的历史清单文件，分别为 `task20_caller.py`、`task20_cancel.py`、`task20_context.py`、`task20_continue.py`、`task20_ledger.py`、`task20_observer.py`、`test_task20_cancel.py`、`cfd-runtime-binding-proposal.md`、`job.py`、`task20_protocol.py`、`task20_transactions.py`、`task20_writer.py`、`three_qa.py`、`three_qa_native_ui.py` 和 `native-ui-integration.browser.test.mjs`。其余修改与新增文件不均在旧清单覆盖范围；历史 manifest 未改写，也不能当新 source gate。

`git diff --check` 覆盖 tracked 差异；另对 8 个 untracked 文件逐一使用 `git -c core.whitespace=cr-at-eol diff --no-index --check -- NUL <文件>` 检查，并要求没有诊断输出。`--no-index` 的 exit 1 表示文件与空文件有差异；有空白诊断或其他退出码则算失败。最初未设置 `cr-at-eol` 的检查将 Windows CRLF 的 CR 误判为行尾空白并返回 exit 3；按 Git 的 CRLF 规则重查，不忽略真实尾空格。

以下日志均位于本会话目录 `files\`；哈希为日志原字节，原生运行产物未生成：

| 日志 | 字节 | SHA-256 |
|---|---:|---|
| `task15-entry-candidate-final-python.log` | 10266 | `088ca3b58ca6e557acac2d87c61c89d4c9f3afa1c5df85dd8a7ca71718d64616` |
| `task15-entry-candidate-final-node.log` | 739 | `2fdd8ac80d905fd18a646ad248c21e7289eb7c2b2d5d1974229f73065e0d094c` |
| `task15-browser-context-bom-red.log` | 883 | `f5648c8f1ec9966201e0e28374a002c73fd20f45edf462e7e2b31aaef504a988` |
| `task20-s3-final-regression-r2.log` | 272 | `2ea534b1a70c49c6070cdcb4d04a5fd1950c2c615efcb9f1fd64ad6c775196fc` |
| `task20-s3-thread-and-cancel-red.log` | 15113 | `60109486bd4214c34b5979ebcd288c197ff0cca67a923e1b2ef913828c4faf7e` |
| `task20-cancel-identity-red-r2.log` | 4744 | `11951c69ab6487302ce497d0faf89b4dbf3a541d4876becf0516b51f1c120771` |
| `handoff-verification-final-source.log` | 859 | `a3c8409f2768820ef9da1e3eecbfa8fdd9737da7edddcd15c99fd2272161c1d5` |
| `candidate-file-hashes-final.log` | 3030 | `3b97a820100163570a868a67f2cc0777e15ac6bf2e551727f93f9794777c22bc` |
| `task20-parent-originals-red.log` | 14725 | `f31d6dce087eee61e56a2b6df50b96484576ebca369022f6a3d6d6b353ae1f33` |
| `task20-parent-originals-red-r2.log` | 11240 | `61024f612d49975451d46916323e7e04cf6bb68ac9161047741444d92a7d48fc` |
| `task20-seal-clock-red.log` | 6067 | `b9433b1f1d1329e5458b2bffad13f6284f3b18379d52ddf1eaae4b000978409d` |
| `task20-parent-originals-green.log` | 469 | `15295ab05d086712d65922aef9502fa5acfbbe54c5a362b8b8c857d68ba50294` |
| `task20-parent-originals-regression.log` | 274 | `6469e66b399b22011328ef597512d9d4b664d0c5d8fa2291cf7cb6f36c29479e` |
| `handoff-verification-parent-originals.log` | 859 | `25f542c010d185cc0be5216fdf38398db52a2c4a51edd6f836d8572324564610` |
| `candidate-file-hashes-parent-originals.log` | 3134 | `c95a84636e1c4523648c9ec14c0d6667b7656337550fe5bbfd7f99fe32364b88` |

本轮仍**未经独立复核**：仓库指定的 DeepSeek V4 Flash 不在当前 task 工具的显式模型列表，profile 的实际路由和 Auto 家族未核实；没有派发或模型拒绝回执。必须将实际 `git diff`、`git status --short --untracked-files=all` 和全部新增文件内容交给满足家族要求的 `simulation-reviewer`，不能用当前软件测试代替。没有启动真实 UI/native worker、服务、WSL 或 CFD，没有安装、管理员操作、变更共享盘符或消费执行租约；局部测试所用子进程和命名管道已按测试结束路径关闭。

## 下一动作

本轮停止原因：`environment_blocked`；原始矩阵、固定构建工具链和受控运行环境缺失，跨家族复核模型在当前显式目录不可用。无本会话运行中的 PowerShell 命令；未知的共享系统资源未探测或修改。

1. 首先取得两份原始 Task15 矩阵及身份，或取得适用的跨家族独立复核对替代来源的明确处置；不得把派生副本写回原始路径或单方面授予验收权威。
2. 在已核实环境与授权边界内解决固定工具链、worker、隔离运行时及剩余 phase/worker/浏览器路径绑定；为当前候选重新建立 source gate、有限检查点、grant/lease 与受控 OwnedJob 外层启动器。旧 grant、旧截止时间及 producer receipt 不得复用。
3. 仅在全部前置和资源身份核对通过后，依次执行一次真实 happy、核对并清理，再单独登记一次 failure；独立复核与科学证据另行完成。
4. Task20 的历史 authority/sealer 设计并不等于代码或运行验收。继续完成 native transport/accounting、真实 actor/FD/join 和最终资源证明、continue/reconciliation、G2 与 Task25 前置；历史 173 通过/5 跳过不是本次重跑结果。
5. 找具备仓库要求且与实现不同模型家族的环境，携带实际 `git diff`、`git status --short --untracked-files=all` 和新增文件内容执行独立复核；不可用时继续标记 **未经独立复核**。

## Task15 过期检查点拒绝批次登记

- 唯一写者：本会话。范围限于 `tools\three_qa.py`、`workbench\tests\native-ui-integration.browser.test.mjs` 和对应的 `tests\test_task15_python_entrypoint.py`、`workbench\tests\task15-tool-binding.test.mjs`，以及本记录。基线原始字节 SHA-256 依次为 `ad90772b7f7533f91dca166806ff57ed4575e05868bfce1ca67255c3f170f72b`、`37a22ccb90f24c9626d6970ce3cab1758ff99bc5fbd23e081c6726b96230bd34`、`7631b5d1c109aae0b53dea194f14d75397424dfdc8c6cef76653a42a69542b69`、`79d4cdea9fc2d8227bde6837785e20ae1b8c2e8be8dbe30435db038b00fc4e18`。
- 原因：两层 Task15 入口虽要求历史 `firstClock` 和 `deadline` 字符串，但没有检查实际当前时间，因此不能仅靠字符串相等排除过期检查点。记录的 context 为 `executionAllowed=false`、parent grant/lease 均为空；该字段与外层后续授予的关系不得改写成“设 true 即授权”。本批只增加实际时间窗内的必要检查，不移除旧 phase、旧 worker、source gate 或原始矩阵限制，不建立、替代或消费任何 grant/lease。
- 有限检查：仅用注入的测试时钟验证起点之前、起点、截止前、截止时及之后；同时验证旧固定字符串不匹配仍拒绝。只执行对应 Python 和 Node 单元测试与受影响的现有入口回归，不启动 worker、服务、浏览器、WSL、CFD，不创建运行包或受控租约。遇到需要改变既定授权语义或放宽既有边界时停止。

## Task15 过期检查点拒绝批次结果

- Python `current_shipping` 和 Node shipping 入口现在均要求保留原固定时间字符串，且当前 UTC 时间处于 `[firstClock, deadline)`；Node 在读取执行绑定之前也执行该检查。检查只排除明显无效窗口，**不是**运行授权、可信时钟证明或外层 Job/资源闭包。旧 deadline 已过期，现有适配器仍固定旧时间、phase、worker 和路径；不能通过制造新字段或复用旧 context 运行。
- 人工时钟夹具验证起点前拒绝、起点允许、截止前允许、截止时及之后拒绝；完整的非执行 Python fixture 验证在窗口内原 source gate、实际候选哈希和 2 GiB 资源门仍生效，变更源码及超额资源均拒绝。Node 的完整注册表 fixture 也验证窗口内选择仍可通过，不启动程序。最初 Python RED 中新 helper 尚不存在且集成夹具缺 `registry`；补齐夹具后独立 RED 确认过期时旧代码仍进入文件绑定。Node RED 的直接选择测试确认旧代码未拒绝过期窗口。
- 当前对应四文件原始字节如下（只适用于本次未提交候选）：

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `tools\three_qa.py` | 79526 | `8abcc59bf121466afaf50103bb574706738852c10d08aacee01c497621ec5432` |
| `tests\test_task15_python_entrypoint.py` | 23419 | `7844e044f0368595693ff23f9256a78526cf96672089fd6158dbc6ce25560fbf` |
| `workbench\tests\native-ui-integration.browser.test.mjs` | 159199 | `0582654366d2bbb96d4e38a00c4893507ffb71d94ba3bffe5d034368930958aa` |
| `workbench\tests\task15-tool-binding.test.mjs` | 5986 | `2c6adcb1e029484cd27af95b9ee22b946daa2cda97f9cc8306e226edf6185466` |

- 不依赖隔离运行时的 Python 入口、派生范围、postflight、verdict、Task20 适配和单个本地计时测试：`python -s -B -m unittest -v tests.test_task15_python_entrypoint tests.test_task15_scope tests.test_three_qa.PostflightTests tests.test_three_qa.VerdictTests tests.test_three_qa.Task20AdapterTests tests.test_three_qa.Task15TimingTests.test_local_clock_bound_and_explicit_post_scenario_flush`，exit 0，39/39。Node `node --test workbench\tests\task15-tool-binding.test.mjs`，exit 0，9/9。日志中的注入 FAIL 是测试自己的拒绝案例，并非 Task15 实跑。
- 扩大选择时包含整个 `Task15TimingTests`，实际 exit 1、44 个测试中 5 个报错：导入已有 `native_client_qa_fixture.py` 时 `WORKBENCH_RUNTIME_SITE` 未设置；不是本批计时逻辑的通过结果，也没有安装或伪造运行时。复跑只选择不需要该环境的一个计时用例，不能据此声称原 5 项通过。两次日志分别为 `task15-clock-final-python.log` 和 `task15-clock-final-python-r2.log`。
- 其他软件日志位于会话目录 `files\`：`task15-clock-red-python.log`、`task15-clock-red-python-r2.log`、`task15-clock-red-node.log`、`task15-clock-green-python.log`、`task15-clock-green-node.log`、`task15-clock-final-node.log`。`git diff --check` exit 0。历史 manifest 再次核对 exit 1，2079/2094、30 errors；仍是上文列出的 15 个有意修改的历史清单文件，旧 manifest 未覆盖新候选。
- Task8 的后续提案仍需独立候选、已核实构建环境、相应新资源 grant 和复核；旧的两次 60 s 失败没有重跑。尚无适用的 UI 受控外层启动器，也无可独立核实的当前 parent lease/worker/原矩阵。Task15 happy/failure 与 Task20 原生验收仍 **NOT_RUN / 未完成**；全部候选继续标 **未经独立复核**，科学状态不变。

## Task20 管理器结束握手批次登记

- 唯一写者：本会话。范围限于 `tools\cfd\task20_dispatch.py`、`tools\cfd\task20_execution.py`、直接相关测试、`docs\design\cfd-runtime-binding-proposal.md` 和本交还记录。无需原生环境、安装、WSL、CFD、管理员操作或真实租约。
- 已确认的源码矛盾：管理器转发 native `finished` 后仍先发送最终 `manager_log_precharge`，再持久化 native payload 原件；主机收到 `finished` 即停止消费并调用 `OwnedExchange.finish()`，后者拒绝未消费的原始帧。这会使有该尾帧的传输无法正常闭合，也不能遗漏预记账。
- 本批拟以明确的管理器结束帧区分 native payload 结束与管理器尾部完成，保留原截止时间、同一日志 grant、实际子进程等待和原件持久化；测试确认尾帧按顺序消费、拒绝缺失/错误身份/重复或提前完成及额外数据。合成协议测试不构成 native 运行证据，也不改变真实权限或科学状态。
- 修改前字节 SHA-256：`task20_dispatch.py` `83032034b837069c893391ab67d90e87e9d47ede427ff3df8ebcc4f2fe2bb721`；`task20_execution.py` `9f0b18fb3d42fc28e80672ebec2b80715aba2c4f2abccaed86594475197f9c5a`；`test_task20_corrections.py` `fbadf93ac0a883d4b776c3ef4a544a20d0d50db9bd96278b5e0e72e2c57934bb`；设计文档 `a3017dfab601f7ebf32d4c585362c6310b6320ba27c975a368a05ad453f408d9`。
- 同一批补充范围：`tools\cfd\task20_protocol.py` 与其现有直接测试 `test_task20_runtime.py`，唯一写者仍为本会话。原因是管理器现在在 payload 结束前核对 native owner 的精确字段类型，而进入同一 native owner 会话的 HELLO 原始 PID/birth/UID/GID 比较仍使用 Python 宽松数值相等；不改变实际内核身份来源。修改前 `task20_protocol.py` 为 12463 字节、SHA-256 `39bb9fe32fac499d07a21135ec1ea6d3c74e549e2ad0df5ef117df3ed13aca2b`。

## Task20 管理器结束握手批次结果

- 管理器先转发 native `finished`、等待其原生子进程、按同一 grant 预记账并持久化 payload 原件，再发送绑定 owner、退出值和原件字节数的 `manager_finished`。主机先消费并核对最终预记账、确认同一原生完成与退出值，再发送 `manager_finish_ack`；管理器在原截止时间内处理已排队的 lease、ACK 或取消。原始受控进程等待、线程 join 和额外帧拒绝依然由 `OwnedExchange.finish()` 执行。native 完成后不再续发 lease，仍检查 caller Job 和原截止时间。帧与本地模拟均不证明被部署的 native 原件或全资源闭包。
- native owner 必须先于 stage/finished；manager、host 与 HELLO 分别按实际观测核对数值类型。保留了原有 authority、budget 和非成功即拒绝路径；不会从结束帧创建授权或把 manager 的自报视为最终退出证明。
- RED：`task20-manager-tail-red.log` 中真实本地 Python 管道因 `Unconsumed private reply bytes/frames` 拒绝，管理器模拟也缺少最终结束帧；`task20-native-hello-red.log` 中 4 个 PID/birth/UID/GID 浮点别名子例被旧检查接受。首个 GREEN 尝试 `task20-manager-tail-green.log` 的缺失终帧负例出现对已关闭管道写 lease 的 `OSError`；随后增加受限 ACK 等待与明确传输拒绝，没有隐藏该失败。
- 最终选择的 111 个 Task20 软件测试全部通过，96 MiB 多流压力测试明确排除；`task20-manager-tail-final-regression.log` 为最终日志。`task20-manager-tail-target-r4.log` 的 21 个定向测试包含真实本地 Python 子进程/私有管道、15 个缺失/重复/越额/错身份/错类型等尾帧子例，以及模拟管理器的 ACK、取消、原 owner 缺失和持久化失败；均非 WSL/native CFD 证据。
- 历史 manifest `handoff-verification-manager-tail.log` 退出 1：2076/2094，36 个 size/SHA 差异对应 18 个有意修改的旧清单文件。较此前的 15 项新增 `task20_dispatch.py`、`task20_execution.py`、`test_task20_corrections.py`；未重写历史清单。首次未跟踪文件空白检查包装错误地把 `git diff --no-index` 的普通差异退出码 1 当失败；隔离正反例确认干净文件退出 1、尾随空格退出 3，修正判定后 tracked diff 和 9 个 untracked 文件均通过。

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\cfd\task20_dispatch.py` | 15747 | `8e9cc60865c95d49eebc1529093785a0d82e16057d7544d1084c0e112a95f349` |
| `tools\cfd\task20_execution.py` | 18966 | `e65835d3729b5f93742185c53036058e2d90e9f27df78e08cc94b0e58def7fb7` |
| `tools\cfd\task20_protocol.py` | 12530 | `b4680eab912c1e6aedcba0818563e6a8abc0cfebd11a343e5f74dce09d2f47ee` |
| `tools\cfd\tests\test_task20_corrections.py` | 15215 | `55f004e77e0d0a88d1f5fc9a4ea299bb849f6ada9bd676946f3bcfe96abfe4fd` |
| `tools\cfd\tests\test_task20_runtime.py` | 10300 | `30b010d0d9bb9b6c86b36820a972a551f95e451f78dbc01f61a5c75d4d52a69c` |
| `tools\cfd\tests\test_task20_transport_tail.py` | 8438 | `b85f742b8790ad30ae7ba3f699b53579912a5634395bd7954c2997bbee2b2a27` |
| `docs\design\cfd-runtime-binding-proposal.md` | 45174 | `1bb7bf8649581ddba23fcd349dba9dfa2ad8fc15bf7c265f2fb75b254b23e7e9` |

当前 Task15 / Task20 真实验收、Task8 和后续任务仍未完成；五项 Task15 计时测试仍因缺少已登记的隔离运行时而报错，没有伪造依赖或降低测试。没有安装、改权限、启动 WSL/CFD、复用旧租约或更改科学状态。当前候选继续**未经独立复核**；可选代理的模型目录仍未提供仓库规定的 DeepSeek V4 Flash，角色文件声明不是实际派发证明。

## Task20 原生 actor 原件关联批次登记

- 唯一写者：本会话。范围为 `tools\cfd\task20_dispatch.py`、`task20_execution.py`、`task20_native_seal.py`、`task20_context.py`、`task20_sealing.py`，直接相关测试、设计说明和本记录；不启动 WSL、CFD、受控服务或 native worker。
- 待验证问题：主机登记的 `stage_started`、管理器持久化的 `nativeActors` 和 inspector 的 `actorExits` 分别存在，但现有封存将主机自己的 actor 集写入 cleanup 后只与同一集合比较；需要证明 inspector 实际检查的 actor 原件与主机观察到的是同一批。当前 `final_native_usage` 已因全 native scope 缺失而拒绝，不能声称现有候选可完整封存。
- 仅拟在现有受控通道和原截止时间内关联管理器结束握手、受保护原件字节及 actor 身份；保留失败和未完成原生覆盖范围。测试以本地受控管道及模拟 inspector/内核数据构造正反例，不产生授权或原生运行证据。
- 修改前 `task20_context.py` 26421 字节、SHA-256 `102690b801a769766083b28c0ded3c03277329352a8119b6bad556e710bcc24c`；`task20_native_seal.py` 14388 字节、SHA-256 `cf0699bb0629eb90f3db06fc02df0887bb2d36c48acc55294674a3f0183965a0`；`test_task20_owner_identity.py` 38219 字节、SHA-256 `41ffa7779ec5da519b28a1d4ac3bca0f238322f119f34edfdd0850e85e0cba89`。其余前序候选哈希见上一节。

## Task20 原生 actor 原件关联批次结果

- 管理器结束帧和 ACK 现在共同绑定已预记账并持久化的 payload 原件长度与 SHA-256；受保护 reader 报告其同一文件句柄读到的实际长度与摘要。主机在实际 manager 子进程等待/管道 join 后保存结束身份，封存前同时匹配该身份、规范化原件、owner、host 实际接收的有序 stage、manager 原件与 inspector 的逐项退出观察。缺项、篡改、错序、仍存活和数值别名均拒绝；原始 supervisor 的 `storage`/`confinement` 在 ready 前后可不同，因此只对照同一 kernel identity，不错误要求整条 owner 记录相同。
- 成功路径还要求 native owner 先于 stage，三个 stage 依次为 `blockMesh`、`checkMesh`、`simpleFoam`，进程身份字段为正整数，solver 启动前已预留 slot，`finished.nativeStageCount` 与实际三个登记相符。真实 producer 现有本地 Python 子进程 fixture 另核了这三项事件顺序、slot 和计数；其内核/管理器仍为模拟，不能当作 CFD 运行。
- `task20-native-originals-red.log` 对原封存路径注入缺 actor、错 actor/exit、同长度原件替换等情况，并**模拟越过**下一道资源门；6 个测试中有 23 个错误子例，正例通过。该 RED 只证明先前缺少数据关联，不证明真实 full seal 已绕过。`task20-native-stage-stream-red.log` 的真实本地 Python 管道中，缺失/错序 stage、数值别名及未预留 solver 等 9 个子例被旧 host 接受；修复后的 `task20-originals-target-r3.log` 21/21。现有 `allNativeTransportAndUnitActors=false` 仍令真实 `final_native_usage` 拒绝，新增正例也明确验证该拒绝不被绕过。
- 本次跨模块 Task20 软件回归为 `task20-native-originals-final-regression.log`：exit 0，113/113，明确排除无关 96 MiB 多流压力测试；另有 `task20-native-producer-order.log` 的 1 个本地进程 fixture 正例。Task15 不依赖隔离运行时的既有 Python 选择 `task15-after-originals-python.log` 为 39/39，Node 绑定 `task15-after-originals-node.log` 为 9/9；注入的 `status=FAIL` 为拒绝夹具，五个缺 `WORKBENCH_RUNTIME_SITE` 的计时测试仍未重跑或通过。
- 非零 native 退出当前不能仅凭 manager 结束帧降级为普通 stage failure：host 对非零 native wait 保持 `OwnershipOrRecoveryUnknown`，原 `finished` 事件已被记录。最终退出分类仍需原生实际 wait、独立清理/资源证据及既定退出优先级，不能把自报成功清理当作核空。
- 历史 manifest `handoff-verification-native-originals.log` 退出 1，2074/2094、40 个 size/SHA 差异对应 20 个有意修改的旧清单文件；旧 manifest 未改写，亦非当前 source gate。下表为本批软件测试后的快照：

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\cfd\task20_dispatch.py` | 16986 | `5d9a8b007dac79e139c7098f4f2f75d4587b4b52af45bf560256d298b96172a0` |
| `tools\cfd\task20_execution.py` | 19166 | `260b4fbcfd2cfbdcdbe8bdb181765cc3fa59af3e11889dc2fc2c395caa65c16f` |
| `tools\cfd\task20_native_seal.py` | 14557 | `33bc4970b7b452c27fe580ba5d3162bc9c5eed389ddfe7583e7bd6c3c8e4eef1` |
| `tools\cfd\task20_context.py` | 26481 | `34baaf81e400862a8c449c70d8c515037e87a1855c02236b3bbf62a493b4d513` |
| `tools\cfd\task20_sealing.py` | 14179 | `a72b54e404d4ae1fe75de012be9ca78233614640da968af53bf6ae80eefe8432` |
| `tools\cfd\tests\test_task20_payload_originals.py` | 12020 | `bb79e8380f6bce54c84c60297e12995efc0d7ab832b09ed38d816cddcf71c968` |
| `tools\cfd\tests\test_task20_transport_tail.py` | 10644 | `5e6f3c780ed5e1f618d3a7ba39b8bfb0f2ff9eef630dc0aac55e2419fce75d9c` |
| `tools\cfd\tests\test_task20_corrections.py` | 16524 | `517ab381a34bd944d2ceac748da55d719845bcf0a15a37e8cff14be0050c28a5` |
| `docs\design\cfd-runtime-binding-proposal.md` | 45899 | `f6efe84bc13434172f4bd3c7234dd02dedd4c91500dfd6b842359aefb2fcd93a` |

真实 Task15 happy/failure、浏览器、worker、服务、WSL、CFD 和真实租约均未运行；没有安装或更改科学状态。当前候选仍 **未经独立复核**；须在具备规定跨家族模型的环境携带完整 diff、状态及新增内容执行复核。Task15 原始矩阵和已登记环境/授权、Task20 全 native 资源闭包以及 Task8 等后续门仍阻塞原计划。

补充只读检索：GitHub 仓库当前可访问的未过期 Actions artifact 共 166 个，名称均为 `ctest-log`，未下载；GitHub 默认索引对 `original-row-scope.json` 和 `tasks14-15-source-scope.json` 的文件名查询均为 0。该检索不能证明未索引数据不存在，也没有找到或授权替代原始矩阵。

本轮候选 Git 状态：23 个 tracked 修改、10 个 untracked 文件，暂存区为空。`git diff --check` 与 10 个未跟踪文件的单独空白检查通过；不将旧 manifest 的差异覆盖成通过。

## Task15 矩阵字节绑定与未授权上下文拒绝

- 唯一写者仍为本会话。本批在 `tools\task15_scope.py` 增加两个原始矩阵的否定性筛查：缺失、明确标为 `derived_review_only`、重复行、跨矩阵不一致，以及与固定纯测试 fixture 和当前 parity contract 不一致时拒绝。筛查固定 157 行、376 个拒绝领域，不证明原件来源、审查批准或运行授权。两份原始路径仍缺失，不以派生文件填充。
- `tools\three_qa.py` 在 Task15 启动前拒绝历史 context 所明确声明的未授权、已消费、允许重试或允许旧授权复用状态；测试直接检查随包历史 context。`reject_inactive_task15_context` **仅可否定性拒绝**，不读取或验证 grant/lease 的真实性、所有者、时效或原子消费，不能用真值字段构成运行授权，也不能代替外层 OwnedJob 启动器。
- Python 入口将两份矩阵的路径、字节数和 SHA-256 传给 Node；Node 在启动服务等子进程前读取原始字节并核对 Python 筛查结果，运行前后输入清单与后续覆盖计算使用同一份快照。验收输入卡必须逐一绑定两个精确路径和哈希；发现缺项或漂移则拒绝。旧 Task14 路径和既有资源、原始日志检查未放宽。
- Task15 来源卡的 HEAD/branch 查询此前调用 PATH 中的 `git`；现复用已有工具字节校验选择 context 绑定的实际 `git.exe`，缺失或字节漂移就拒绝，Task14 仍保留原有选择。相关测试使用不会执行的伪程序字节，不构成真实 UI 验收。
- `tests\test_three_qa.py` 中旧 NativeUiAdapter 夹具原先只有单行，无法构成当前完整验收器要求的 157 行和 533 个槽位；本批改为完整**纯合成**夹具，并测试矩阵卡缺失和变更。它只验证软件拒绝/解析，不是来源证明、真实 UI、下载事件或科学证据。先前 2 个旧夹具错误经本批更新后在下列命令内通过；更早因缺少 `WORKBENCH_RUNTIME_SITE` 而出错的 5 个计时测试仍未重跑，不记为通过。
- `python -s -B -m unittest -v tests.test_task15_scope tests.test_task15_python_entrypoint tests.test_three_qa.NativeUiAdapterTests tests.test_three_qa.PostflightTests tests.test_three_qa.VerdictTests tests.test_three_qa.Task20AdapterTests`：exit 0，52/52；日志为会话目录 `files\task15-matrix-bound-git-python-final.log`。日志中的 `status=FAIL` 来自故意注入的拒绝夹具。
- `node --test workbench\tests\task15-tool-binding.test.mjs workbench\tests\task15-matrix-binding.test.mjs`：exit 0，14/14；日志为 `files\task15-matrix-bound-git-node-final.log`。
- `git diff --check` 通过；11 个 untracked 文件按 CRLF-aware `git diff --no-index --check` 通过。第一次未跟踪检查把 CRLF 当尾随空白并误判普通 diff 的退出码 1，未改变文件；修正 `cr-at-eol` 和退出码判定后复查通过。
- 历史 `verify_handoff.py` 为 exit 1、2073/2094、42 个 size/SHA 差异；逐项比对确认 21 个不符文件均为本会话有意修改的 tracked 候选，没有发现额外不符文件。历史 manifest 保留原样，不冒称当前候选 source gate。当前为 24 个 tracked 修改、11 个 untracked 文件；未暂存、未提交。

| 当前 Task15 候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\task15_scope.py` | 11062 | `f64d4200648e541445c8790b4ca78e7638f7f5feef294bba864d8221256cefc1` |
| `tools\three_qa.py` | 80897 | `bf54dbc749945669f6cebaf525a32aae19b370bde51da437955a24f0b1e10b15` |
| `tools\three_qa_native_ui.py` | 48819 | `db311eff561387357133deb763991d6167ae596543868aeeb8d92cf6bfb44f3f` |
| `workbench\tests\native-ui-integration.browser.test.mjs` | 163313 | `fb16591364b12a8caf2f26bc393878b9faa2d948030bcbf4f7a610a7060ed8f5` |
| `tests\test_task15_scope.py` | 9216 | `cd230f65560e9367752a65dd90cf88f9098794ab3516dff9decbf94b3cf60558` |
| `tests\test_task15_python_entrypoint.py` | 29882 | `9ae6b57774d9abaa05cb2d73ba8c3c95723c4530c9952563d946d131f676c92b` |
| `tests\test_three_qa.py` | 81033 | `82a043136d5d4b00eb129758c7948284aad181cb2d2e0593a40265b3c3bba0e5` |
| `workbench\tests\task15-tool-binding.test.mjs` | 6810 | `3613df23d23a4eea3466f4f3077dc56e845fa2b231e5d43e889baea84bf8e33b` |
| `workbench\tests\task15-matrix-binding.test.mjs` | 3749 | `badd627cc7275a1c3633273fe7c20221b9e1935965e4ffdc17f8656b7e6ed287` |

下一任先恢复两份原始矩阵或完成项目规定的独立替代处置，再建立可追溯的原件/source-gate 绑定；随后准备当前 native 构建与登记工具链、受控单次外层 OwnedJob 启动器及其 grant/lease 原子检查、新 context/packet/有限检查点。现有 Python/Node 仍绑定历史 phase、时钟、worker 和部分旧路径；本批没有实现可运行的新外层启动器，也没有产生新授权。完成所需独立复核并满足前置条件后，才可登记一次 happy、核查清理和原件，再单独登记 failure。当前 Task15 / Task20 原生验收、Task8 和后续任务仍未完成，科学状态 `unvalidated`；没有运行真实浏览器、worker、服务、WSL、CFD 或真实租约，也没有安装、改权限或复用旧授权。

本批已按仓库要求尝试派发 `simulation-reviewer`，显式 `reasoning_effort=high`，提供实际 tracked diff、全部 untracked 内容及 `git status --short --untracked-files=all`；工具实际返回 `Model 'deepseek-v4-flash' is not available.`，没有产生复核结论。未换用其他模型或重试，候选仍 **未经独立复核**。送审输入及状态快照分别为会话目录 `files\task15-task20-review-actual.diff`（SHA-256 `8100623a1b72663e2087f84add2872ef2e7b8dca3ef1b27f215147dbd379b16f`）和 `files\task15-task20-review-status.log`；该输入捕获早于本条派发失败记录和后续 Git 身份补丁，后续重新派发必须重新捕获最终 diff、状态及新增文件内容。

## Task15 OwnedJob 异常清理有限批次

- 唯一写者仍为本会话。范围是 `tools\three_qa.py` 内层 `Runner.command` / `OwnedJob` 及新增 `tests\test_task15_owned_process.py`；测试仅使用本机 Python 临时进程和受控合成输入，不启动 Task15 真实 UI、native worker、服务或租约。
- 原入口在挂起子进程入 Job 前读取创建时间；该读取失败时，`Popen` 上下文退出可能无界等待尚未恢复的根进程。现在异常路径先终止本次拥有的 Job，再通过保留的根进程句柄终止尚存的根进程并有界等待；原失败及 Job/根进程清理错误分别写入命令回执。Job 或根进程清理无法确认时不将该命令记为清理成功，不按名称清理其他进程。
- 2 GiB Job 的内存读取值之外，现同时检查 Job 内存限制和 `KILL_ON_JOB_CLOSE` 两个标志的实际回读；任一缺失即关闭句柄并拒绝。正常退出与超时原有结果语义保持。**这只是内层 Job 边界，不是 Task15 所需的受控外层启动器，也不授予执行权限。**
- 新增 7 个 Windows 合成测试，覆盖入 Job 前取创建时间失败、入 Job 后失败、Job 清理本身失败、两个标志缺失、2 GiB 回读、正常/超时，以及未归属控制进程不被误杀。子进程树用实际 Python 父子进程、Job membership 和保留的进程句柄观察；测试自行有界回收其创建的控制进程。另运行既有真实 Job 树超时 fixture，均不代表真实 UI 运行。
- 最终选择的 Python 回归：`python -s -B -m unittest -v tests.test_task15_owned_process tests.test_task15_scope tests.test_task15_python_entrypoint tests.test_three_qa.AssertionAdapterTests.test_owned_job_terminates_real_descendant_tree_on_timeout tests.test_three_qa.NativeUiAdapterTests tests.test_three_qa.PostflightTests tests.test_three_qa.VerdictTests tests.test_three_qa.Task20AdapterTests`，exit 0、60/60，日志 `files\task15-owned-process-regression-r4.log`。Node 工具/矩阵绑定 `node --test workbench\tests\task15-tool-binding.test.mjs workbench\tests\task15-matrix-binding.test.mjs` 为 exit 0、14/14，日志 `files\task15-owned-process-node-final.log`。日志内 `status=FAIL` 的回执属于故意注入的拒绝 fixture。
- 保留失败过程：最初不带 `-s` 的 unittest 命令因用户 site 中的同名 `tests` 遮蔽仓库包而 `ModuleNotFoundError`；随后用 `-s -B`。一次目标命令误选不存在的 `CatalogTests`，日志 `files\task15-owned-process-target-final.log` 为 7 个 fixture 通过加 1 个 loader error；后续改用实际的 `AssertionAdapterTests`。另一次将后代句柄立即以零等待检查时返回 `WAIT_TIMEOUT`，因此 `files\task15-owned-process-regression-final.log` 为 59 通过、1 失败；后续先确认该句柄属于本 Job，再在 5 秒上限内等待退出，并保留测试自有句柄的兜底清理。最终回归通过；此次记录不能证明该瞬时未信号化的具体系统原因。
- 历史交接验证 `files\handoff-verification-owned-process.log` 仍为 exit 1、2073/2094、42 个 size/SHA 差异；逐项核对 21 个不符条目均是本会话有意修改的 tracked 文件，没有其他缺失或不符。旧 manifest 未改写。`git diff --check` 和 12 个 untracked 文件的 CRLF-aware 空白检查通过；当前 24 个 tracked 修改、12 个 untracked 文件，未暂存、未提交。

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\three_qa.py` | 82311 | `52a796c5f6be25c0e2a4eaffdec48cdd5a7b3b09b186d6f3367a342f50c59cd6` |
| `tests\test_task15_owned_process.py` | 12041 | `d36ac9d32a59e4386aef7dc441717fbd17a6e6c613a0b18f9b679cca0ade8dba` |

跨家族复核仍因前述实际模型不可用而未完成；此前送审快照不包含本批。当前原始矩阵、登记工具链与 native 构建、当前 source gate 和新的 grant/lease 仍缺失，外层单次启动器尚未实现；保留当前所有未提交改动。Task15 happy/failure 与 Task20 原生运行继续为 **NOT_RUN**，Task8 和后续任务未整体验收，科学状态仍为 `unvalidated`。按现行 `QUOTA-HANDOFF.md` 的模型不可用处置停止新批次，后续恢复需满足上述输入和可用的规定复核环境，不自动换模型或复用旧授权。

## 所有者授权模型复核与修复批次（2026-11-04）

- 授权：所有者明确“允许你自主选择模型复核”。据此以 `claude-opus-5.5`（Anthropic 家族，`simulation-reviewer`，`reasoning_effort=high`）复核，替代不可用的 DeepSeek V4 Flash 路由。第一轮复核者无 shell，只读文件内容；第二轮读取导出的实际 `git diff`（会话 `files\review-final.diff`）与 `git status --short --untracked-files=all`（`files\review-final-status.txt`）及全部 untracked 文件。两轮结论均为 APPROVE_WITH_FINDINGS；复核者未运行测试，也未通读 `native-ui-integration.browser.test.mjs` 1754 行之后的 diff。实现模型由 Auto 选择，其家族未记录，因此跨家族独立性**不能确证**。
- 已修复（中）：重建且不带派生标记的矩阵曾可通过 `tools\task15_scope.py` 筛查。现 `ORIGINAL_SHA256` 两项为 `None`，`screen_original_inputs` 在语义筛查后要求每份文件匹配独立记录的 64 位小写 SHA-256，缺失或不符即拒绝；生产调用不传 `expected`，因此当前任何矩阵都在 Node 启动前被拒绝。填入真实值属于 source-gate 变更，须单独复核。
- 已修复（中，推断）：native `contractExit≠0` 时 unit 退出码可能非零，旧检查会把真实阶段失败误判为 `OwnershipOrRecoveryUnknown` 并跳过失败原件记录。现仅在 `contractExit==0` 时要求 `nativeUnitWaitExit==0`；非零时保持整数类型检查，写出 `block_native_return` 与 `native-export-inventory.json`（含实际 `nativeUnitWaitExit`）后以 `StageFailure` 拒绝。unit 退出码的 systemd/launcher 传递语义未在原生环境核实。
- 已修复（低）：设计文档第 182 行改为结束握手只校验摘要格式，实际比对在封存前由 protected reader 完成。
- 未修改、保留：`task20_caller.py` 截止已过时读线程未取消、`task20_execution.py` native `finished` 后不再读 stderr（复核确认均为基线已有，均为拒绝方向）；`OwnedJob` 不误杀测试证明力弱；清理成功无正向回执字段；启动前拒绝仍写回执文件。
- 验证：`python -s -B -m unittest tests.test_task15_scope tests.test_task15_owned_process tests.test_task15_python_entrypoint` 43/43 OK。`tools.cfd.tests.test_task20_transport_tail` 3/3 OK（新增 native 失败保留用例）。全部 `tools\cfd\tests\test_task20_*.py` 131 项中 19 个错误，与临时 HEAD worktree 基线（91 项）同为 17 个缺维护者环境 `UnsafePath`、1 个 fixture 文件缺失、1 个 prepared publication 冲突，无新增。`tests.test_three_qa` 全模块含环境依赖错误：基线 3 失败/31 错误，候选（与上述 Task15 模块合跑 111 项）2 失败/15 错误，未见新增名称。临时基线 worktree 已移除。

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\task15_scope.py` | 11832 | `5d86e1250b8fd4c27c82ccb13b63eb82864f73b0f43839c89eafdab3ccbac3f7` |
| `tests\test_task15_scope.py` | 10452 | `b5fb0ab2032f768d3f14a41007fd6920b23193098e5dd418ecc6365fe41d035c` |
| `tools\cfd\task20_dispatch.py` | 17189 | `b88082a85483d1f29785dcb1422514410e6451c74d92878385e09071762848bf` |
| `tools\cfd\tests\test_task20_transport_tail.py` | 11590 | `2272d9805bca436881eec508c545717f2f3fd9ce717dd4160770f842a3451d64` |
| `docs\design\cfd-runtime-binding-proposal.md` | 46010 | `6f65f47416757fdfacd714d3790728ac33140a5ca5a83dd8febfc6c5e7c742de` |

分支 README 未记录两份原始矩阵缺失（仅历史证据引用其路径，README 称所需证据已入包）；环境缺口（Qt/MinGW/Chrome、旧授权不可复用）有记录。Task15 happy/failure 与 Task20 原生运行仍为 **NOT_RUN**，科学状态 `unvalidated`；外层单次启动器、原始矩阵身份、登记工具链与新 grant/lease 仍缺失。
## 失败分类更正（2026-11-04 复跑，当前工作树对照临时 HEAD f759e494 基线 worktree，后者已移除）

- 命令：`python -s -B -m unittest tests.test_three_qa`；Task20 为 `python -s -B -m unittest tools.cfd.tests.test_task20_*`（逐模块列出）。
- `test_three_qa` 当前：68 个，2 FAIL / 15 ERROR；基线：67 个，3 FAIL / 31 ERROR。
  - 两项断言失败，不是环境缺失：`AssertionAdapterTests.test_service_scenarios_partition_actual_http_methods`、`test_worker_scenarios_partition_real_subprocess_suite_without_omissions`；基线同样失败，原因未定位。
  - 15 个 ERROR 基线均有：`WORKBENCH_RUNTIME_SITE` KeyError、`qualifiedProducer` KeyError、Task15 根构建登记/计时夹具；`Task14ReleaseReuseTests(task=15)` 当前因新增未授权拒绝报错，基线因 `Current shipping settings required` 报错。
  - 基线额外的 `PostflightTests` TypeError、`NativeUiAdapterTests` 原始矩阵 FileNotFound 和 `BindingTests` 1 != 3 当前不出现。
- Task20 当前：131 个，19 ERROR；基线：91 个，19 ERROR，失败名集合相同：
  - 10 个维护/4 个准备：`UnsafePath: Explicit maintainer role and absolute source/Windows roots required`（缺维护者角色/根路径配置）；
  - 4 个启动：缺 `.omo\evidence\cfd-tests\...\blockMesh.fixture-process.json` 运行产物；
  - 1 个 `TransactionTests.test_child_publish_is_same_op_idempotent`：`OwnershipOrRecoveryUnknown: Conflicting/uncertain prepared publication`，属实现/测试语义失败，非环境缺失，原因未定位。
- 结论：未发现本分支新增失败；上述失败仍未修复，不能记为通过。

## CP-PREREQ-001 Task15 准入修复批次（2026-11-04，基于 c48bc726）

- 同步：fast-forward 至 `c48bc726`；`runtime-prerequisites-20261104\` 的 4 份矩阵原件复制到 `.omo\`，字节与 SHA-256 与登记一致（`.omo` 不提交）。`task15.grant-request.json`、`task15.lease-request.json` 仍为 HOLD，未改动。
- 实现（Python `tools\three_qa.py` 与 JS `native-ui-integration.browser.test.mjs` 对称）：删除写死的旧 phase/时钟；phase 由 `firstClock` 确定性派生，拒绝两个历史 phase 及其毫秒变体、非 ASCII 数字、溢出日期、非 UTF-8 文档；checkpoint 绑定 grant/lease 的绝对路径、字节、SHA-256，窗口 ≤4 h；grant 须为 issued happy、冻结预算（等于 request 的 `runtimeProposal`）、`requestId`、实际入口 argv、解析后 cwd、`outputRoot==evidenceRoot`、packet（context 去 checkpoint/authorization 的规范 JSON）SHA-256；lease 须 ACQUIRED、未消费、绑定该 grant。`three_qa_native_ui.acceptance` 由 `firstClock` 派生 phase。
- 单次使用：Node 启动前（`execute`）才消费 lease，要求距 deadline ≥630 s，`open('x')` 创建 `evidenceRoot\task15-consumed-leases\<lease>.json`（含 runDirectory）；Node 须见该标记并以 `wx` 创建 `<lease>.node.json` 后才继续；postflight 校验两标记字节与 runDirectory，并写入 report。
- 复核：`simulation-reviewer`，`claude-opus-5.5`，`reasoning_effort=high`，三轮，只读实际 diff/status（会话 `files\cp-prereq-001*.diff`）。R1 APPROVE_WITH_FINDINGS（M1 grant 未绑请求、M2 lease 未消费、L1–L4）→ 已修；R2 APPROVE_WITH_FINDINGS（F1 Node 可绕过消费、F3 消费过早）→ 已修；R3 APPROVE_WITH_FINDINGS，确认 F1/F3 关闭，L2（Node 标记未入回执）、L4（postflight 负例）已修。复核者未运行测试。实现模型由 Auto 选择、家族未记录，跨家族独立性**不能确证**。
- 已知限制（均为拒绝方向，未修）：
  1. 630 s 只覆盖 Node 600 s + 30 s 清理；audit（≤120 s）与 postflight 也须在 deadline 前完成，否则合格运行判 FAIL 且 lease 已耗尽。grant 应留足余量。
  2. 标记位于执行者可写目录，删除两标记即可重放；消费后、Popen 前失败时，手动设环境变量可直接跑一次 Node（无 Job 限制、无回执）。防篡改台账与单次启动由外层 supervisor 负责（未实现）。
  3. Python/JS 规范 JSON 对浮点、非 BMP 键排序不同；JS 路径比较不解析 realpath（`V:` 映射）。grant 中 cwd/outputRoot 须写解析后真实路径，packet 不应含非整数。
  4. lease 文件中的 `consumed` 恒为 false，消费状态以标记为准。
- 验证：`python -s -B -m unittest tests.test_task15_python_entrypoint` 37 OK；`NativeUiAdapterTests` 6 OK；`node --test workbench\tests\task15-tool-binding.test.mjs workbench\tests\task15-matrix-binding.test.mjs` 24/24；扩大套件（含 `tests.test_three_qa`、`test_task15_scope`、`test_task15_owned_process`）122 项 2 FAIL / 15 ERROR，名称与上节基线相同；`git diff --check` exit 0。未运行 native、浏览器、CFD。

| 当前候选文件 | 字节 | 原始字节 SHA-256 |
|---|---:|---|
| `tools\three_qa.py` | 92045 | `edf553e18123952e2b435452e94da8e48fc6f59cbda4b8bc0b265c2bf0a25658` |
| `tools\three_qa_native_ui.py` | 49088 | `793d1e04aa591170cd575dde37f53544b4a5114f2a6071eb134f7f8175d1436d` |
| `workbench\tests\native-ui-integration.browser.test.mjs` | 170140 | `6e9707afd830ef3e299fc3a703d506e13400495d201f5c976da6afcdc7e058b0` |
| `tests\test_task15_python_entrypoint.py` | 45631 | `7685be76cf6e1691053fa207f39f35c3f236b2d544e7d079b6b062f03cfbbc61` |
| `tests\test_three_qa.py` | 81612 | `8956a2981ed2fb31f83ca6fd0e6dcf77eb02cb6c3f330a2797ecb167987b8250` |
| `workbench\tests\task15-tool-binding.test.mjs` | 18567 | `cd2bb1bb21725acfbb7a8425a5b7d19f3db2c99a1120526bfaf7d18afff9d47f` |

运行前仍缺：执行根的新 source inventory 与 source gate；绑定当前 Chrome（46461acc…）、登记工具链与 native 构建的 context/packet；所有者签发的 grant（含 requestId、argv、cwd、outputRoot、packet SHA-256、唯一 owner、deadline）与 ACQUIRED lease；外层 OwnedJob 单次启动器。Task15 happy/failure 与 Task20 原生运行仍为 **NOT_RUN**（Task20 HOLD：SOURCE_NOT_READY），科学状态 `unvalidated`。改动未暂存、未提交。

## CP-PREREQ-001 Task15 单次 happy 实际运行（2026-11-04，f6486aa8）

用户授权原文：“在执行根生成新的 source gate、context 和 packet；实现外层单次启动器；你签发 grant 并让 lease 处于 ACQUIRED。条件齐了只跑 1 次 happy，不自动重试”。

- 源码：`6ac0cbd4`（`tools\task15_scope.py` 绑定 `ORIGINAL_SHA256`；新增外层单次启动器 `tools\task15_launch.py` 与 `tests\test_task15_launch.py`）；`f6486aa8`（ExitStack 监督、返回码 0 成功 / 3 supervisor 失败 / 4 REFUSED / 5 子进程非 0；结果输出复用准入时的 context 身份）。68 项 Python 测试在工作树与执行根均 OK。
- 复核：`simulation-reviewer`，`claude-opus-5.5`，high，四轮（r1、r2、r3 APPROVE_WITH_FINDINGS → 全部修复；r3 确认 APPROVE，残余 L1 已修，L2“`write_json` 自身失败则无回执”为固有限制）。复核者只读、未跑测试；家族独立性无法核实，记为**未经独立复核**。
- 执行根 `C:\Users\94720\Documents\Codex\2026-10-31\task\vehicle-three-workbench`：分支 `copilot/task15-run-20261104` ff 至 `f6486aa8`。fetch 时 git 自动维护（repack）挂起，已停止相关进程并删除 `.tmp-*-pack-*` 与陈旧 `maintenance.lock`；**执行根本地 config 设置了 `maintenance.auto false`、`gc.auto 0`**，需要时可恢复。
- 签发（`.omo\evidence\three-qt-full\task15-issuance\issue_task15_run.py`，不提交）：phase `current-candidate-task15-acceptance-20261104T023436Z`，firstClock `2026-11-04T02:34:36Z`，deadline +3 h；inventory 1800 项（native 207）；source gate 绑定执行根 CRLF 字节并核对复核内容的 LF 归一化哈希；context `ad0bd9ed…272b`（226861 B）；packet `348e86e6…3720`（Python 与 Node 规范 JSON 一致）；grant `0d7d3350…b9fa`（maxLaunches 1，outerLaunchSeconds 1500，automaticRetry false）；lease `bd12d2b7…364a` ACQUIRED。新 UI 构建根与 evidenceRoot 签发时均不存在。
- 只读预检：load_admission、native 源、recipe 绑定、current_shipping（模拟授权 argv）、全源码、drive 映射全部通过；进程扫描 384 行，无未知 owned 进程。
- 运行（仅 1 次，未重试）：02:35:52–02:46:06Z。外层回执 `execution\task15-outer-launches\bd12d2b7…receipt.json`：launches 1，exitCode 1，returnCode 5，verdict `CHILD_FAILED`，cleanupConfirmed true，残留进程 0。内层 `happy\task-15-d1ef8782…\receipt.json` status FAIL：command-01..03（git）通过，10 项绑定断言通过，lease 已消费；command-04（rtk → node `native-ui-integration.browser.test.mjs`）在冻结的 600 s 后超时（exit 124），stdout 只有 `TAP version 13`。
- 失败诊断（事实）：代理记录 1051 个请求均为 HTTP 200；第 1 个 run（`run_294a…`）10:36:17–10:36:59 本地时间完成；第 2 个 run（`run_6a3b…`）10:37:06 起持续拉取 artifacts 至 batch 280（约 2 s/批），超时时仍在进行。推断：第 2 个 run 的产出/观察速率无法在 600 s 预算内完成，并非崩溃；具体是 worker 计算速度、批次数量还是观察节拍导致，尚未定位。
- 状态：Task15 happy **FAIL（超时）**，本 grant/lease 已耗尽，不可复用；再跑需新 grant、新 lease 和用户新授权。门槛未放宽。Task20 仍 HOLD。科学状态 `unvalidated`。
- 下一步建议：先离线定位第 2 个 run 的批次总数与每批耗时（worker 单独计时，不消耗 grant），判断是性能缺陷还是用例规模超出冻结的 600 s；如需改预算，须先提交修订草案供用户审核。
