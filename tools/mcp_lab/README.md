# REQ-029 / DES-022 可选无模型实验室

本目录是可选 Python 工具，不接入默认 C++/Qt 构建。当前实现严格 contracts、SQLite v1、
离线 doctor、真实 C++ runner/native replay、模式 oracle/有界归约、共享 HTTP MCP 服务、
本地来源核准和 CLI。model_adapter、scheduler、report、host、LangGPT prompts 与
heartbeat 属后续 G004/G005，未实现或 not_run。软件测试不构成科学验收。
REV-035 复核的是固定 parent snapshot；本轮 CLI/回执增量仍需父线程 delta 复核。

## 现行模型路由（2026-10-24）

Agent 派发路由：生产链 `gpt-6.1-sol`，生产链难题 `gpt-6-astra` high，复核与证据链
`deepseek/deepseek-v4-flash`；`deepseek-v4-pro` 与 GLM 已停用，禁止派发、路由或静默回退。
Codex TOML、Copilot profiles 与路由文档均镜像 `tools/mcp_lab/current_routes.py` 的
`ROLE_PROFILES`。

可选实验室活动链路与 agent 派发分开，仍固定为网关已核实的 A/B 两条：

| 角色 | 模型 | provider | adapter | effort | effort 合同 |
|---|---|---|---|---|---|
| A | `opencode-go/glm-5.3-flash` | `opencode-go` | `openai-chat` | high | requested-and-effective |
| B | `deepseek/deepseek-v4-flash` | `deepseek` | `openai-responses` | high | requested-only |

- 活动链路的 provider/adapter/effort 合同绑定本机网关回执；改用 GPT 需先重新核实网关路由，不能只改 slug。
- 第三审计模型保持 `disabled / reserved`，不参与现行 A/B 链路。
- 首跳兼容接口的 `openai` provider 与最终模型 provider 是两件事：回执里分别记 `firstHopProviderId` 与
  `roleProvider`，不得用首跳 `openai` 冒充模型真实 provider。
- fixture 与 live 证据严格分列：fixture 不生成 live `RouteReceipt`，不写 `tokens=0`，不预留供应商费用。
- 科学状态保持 `unvalidated`；模型一致、CTest 与 fixture/live 成功都不等于科学验收。

## 环境与运行

目标为 Windows x64 / 项目 Python 3.12.6。第一次解析在 ENVIRONMENT 登记候选之后执行：

```powershell
.\tools\.venv\Scripts\python.exe -m venv experiments/mcp-lab-runtime/.venv
$LabPython = Join-Path (Get-Location) 'experiments/mcp-lab-runtime/.venv/Scripts/python.exe'
& $LabPython -m pip --isolated install --dry-run --ignore-installed --only-binary=:all: --index-url https://pypi.org/simple --no-cache-dir --report <QA>/pip-resolution.json -r tools/mcp_lab/requirements.in
& $LabPython tools/mcp_lab/runtime_lock.py <QA>/pip-resolution.json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/mcp_lab/install.ps1
& $LabPython tools/mcp_lab/runtime_lock.py <QA>/pip-resolution.json --installed
& $LabPython -m tools.mcp_lab doctor --offline --json
& $LabPython -m unittest discover -s tests/mcp_lab -v
& $LabPython -m tools.mcp_lab.qa --output experiments/mcp-lab-qa/integration/<unique-UTC>/final
```

普通复现使用当前固定锁和 install.ps1；只有有意更新候选时才重新解析。
锁为本机 cp312 / win_amd64 的完整二进制依赖解析；不承诺其他平台。
`runtime-packages.json` 保留发行 URL、SHA256、许可声明与许可文件哈希；
`pip` 是 Python venv 自带 bootstrap 工具（本轮 24.2），不从 agent 运行时借包。

doctor 实际验证锁、已安装版本/许可证据、SQLite WAL/FK/FULL/完整性、磁盘可写、
现有 `build/vehicle_cli.exe --help`/SHA256、Windows Job Object 内存/嵌套树/终止。
它通过官方 MCPServer/Client/httpx2 ASGI 诊断实际记录 `server/discover`。
此诊断本身不是 TCP 或宿主接入验收。另有 `test_mcp*.py` 的真实 TCP 双官方客户端
和 `test_cli.py` 的独立 CLI 服务链；现代 2026-07-28 与官方 SDK legacy 2025-11-25
分列记录，legacy 只允许已核验的 mcp/0.1.0 clientInfo，不能推断 Codex host 兼容。
host/live/身份/隔离/heartbeat 均 `not_run`；不调用任何模型，不启动求解案例。
Windows venv redirector 可能让两个逻辑 Python 命令形成四个 OS 进程；
清理判据是 Job Object 的实际全部活动进程数归零。

## 数据与事务边界

`schemas/*.json` 从 `python -m tools.mcp_lab.schema_build` 生成并入库；examples 同理：
`python -m tools.mcp_lab.examples_build`。合法示例有五路径（dynamic 含 d1/d2），
非法示例为伪 measured。示例 UUID/candidateId 是模板标记，不能作为执行证据。
`campaign create --from tools/mcp_lab/examples/fixture-campaign.json --name NAME --json`
排他生成实例 UUID；不启动进程或定时任务。policy 必须显式 unlimited，第三模型 disabled。

解析拒绝重复键、非 UTF-8/BOM、非有限/溢出数字、bool 数值、未知字段、非法来源、
任意路径字段、非 SI、越域及跨模式字段。每份运行参数完整展开；null+missingReason
可以保存为缺失，提交执行必须拒绝。默认生成入口只接受 assumed；管理员本地
`source-approve` 可安装不可变 catalog，绑定版本、原件 SHA256、sourceId、字段/单位/
范围/方法、身份、EVD/审批及许可核准原件哈希。estimated 只能在已核准范围内使用；
official_spec/measured/calibrated 只接受预先登记的完整原输入哈希。模型不能上传 catalog、
写入核准或靠 verified=true 升级来源。测试 catalog 仅是隔离人工 fixture，不是真实来源或 baseline。
assessment body 无 jobId；工具信封及 assessments.jobId 关联，角色和引用原件实际校验后入库。
accessoryPowerW 上限固定 10000 W，不沿 C++ 的更宽域扩大。

Store 每次操作独立连接，BEGIN IMMEDIATE，WAL/FK/busy_timeout=5000/synchronous=FULL。
同键同 canonical hash 返回原 jobId；异内容冲突；caseId 的新意图必须新 UUID。
单 solver 槽和递增 fence 保护领取、发布、模型账本；时钟回退/boot 变化拒绝续租。
过期不自动接管。`recover_unspawned` 只允许未登记外部进程的基础层恢复；
runner 恢复核对 PID、创建 FILETIME、exe SHA、nonce 与命名 Job，禁止裸 PID 清理。
恢复保留旧 attempt，显式 resume 才追加新 attempt。

`publish` 是内部调用接口：调用者先完成 runner/native replay；基础层独立检查
固定 attempt 目录的 sealed record、制品 hash/大小/完整标志和所有权，之后在事务内
验证 fence/cancel。取消先提交则不得成功发布；发布先提交则取消保留终态。
基础 publication 测试制品为 foundation-test-bytes；runner/TCP/CLI 集成测试另产真实 CSV、
manifest 与 native replay。服务已使用用户/SYSTEM ACL、全局 mutex 和单 solver lease。

runner 只构造固定 argv，使用已核验 vehicle_cli SHA256
`d6c10daf971fbf299936e7c6b9b6b24de34c7fddb3ee99e22f7964957e2ac745`。
Windows CreateProcessW 的 JOB_LIST 原子入 Job 后再恢复挂起线程；KILL_ON_CLOSE 控制自有树。
退出码 0、root 和所有已观察身份退出、Job active=0 且无错误才标 process receipt complete。
资源上限保持 DES 的生产值；测试另用较小 Job 证明内存/文件/日志/时间上限生效，部分轨迹只失败。
Job 成员若拒绝读取映像，保留句柄和精确创建时间、明确映像未知并在活动期间重查，
不能伪填哈希；原生根进程在启动绑定前仍严格验证映像/哈希，清理仍要求全部自有树实际退出。
oracle 先完整性/native replay，再按模式检查；收敛绑定实际三轨迹的 manifest step/完整输入，
合法平台记 unvalidated，错配拒绝。方法哈希绑定实际源码；归约最多 10 次且计入案例配额。

模型 dispatch 只记录发送意图，不启动模型。先持久 dispatched+reservation；
dispatched/unknown 不重发，prompt 改写也不能绕 intentId；unknown 暂停。
账本 settlement 唯一，重复同回执返回 already applied，异回执拒绝；金额缺失保持 null。
这些是本地事务保证，不是供应商计费 exactly-once。

## CLI 与交接

`validate --kind scenario-1 --input FILE --json`；`submit-case --campaign C --input FILE --idempotency-key KEY --json`；
`cancel-job --campaign C --job-id UUID --json`；`status --campaign C --json`；
`campaign migrate --campaign C --to 1 --json`。
`status --campaign C --job-id UUID --json` 返回与 HTTP get_job 一致的完整分列结果。
本地管理员执行链（C 使用 campaign create 输出的 campaignFile）：

```powershell
& $LabPython -m tools.mcp_lab campaign create --from tools/mcp_lab/examples/fixture-campaign.json --name local-lab --json
& $LabPython -m tools.mcp_lab issue-token --campaign $C --role operator --json
& $LabPython -m tools.mcp_lab serve --campaign $C --host 127.0.0.1 --port 8765 --token-file $CredentialFile
# 在独立终端经官方 SDK 提交/查询/replay；凭据只从受 ACL 保护文件注入客户端，勿打印。
# 无服务运行时，本地链使用下列入口：
& $LabPython -m tools.mcp_lab source-approve --campaign $C --catalog $LocalApprovedCatalog --sha256 $CatalogSha256 --json
& $LabPython -m tools.mcp_lab submit-case --campaign $C --input $Scenario --idempotency-key local-case-1 --json
& $LabPython -m tools.mcp_lab run-pending --campaign $C --json
& $LabPython -m tools.mcp_lab status --campaign $C --job-id $JobId --json
& $LabPython -m tools.mcp_lab replay --campaign $C --job-id $JobId --idempotency-key replay-1 --json
```

`source-approve` 必须在任何作业提交之前；不需要额外来源时可省略。
`serve --host` 仅接受 127.0.0.1，精确 Host/Origin/路径与 bearer 校验不关闭。
本地 replay 默认有界等待终态（300 秒），复用键返回同一新 replay job，原求解制品不覆盖；
辅助 replay-case 只提交。G004-B canonical replay 在核验同 campaign 的进程身份、candidate、
端口与 service nonce 后，经既有 HTTP replay_case 复用单一 worker；异 campaign 仍拒绝。
G003 历史 CLI 服务 QA 使用受控 Job 终止并由 run-pending 对账；其原件不改写为优雅停止证明。
路径入口仅本地管理员使用；没有模型可调用路径入口。
退出码沿 DES：配置 2、权限/路径 3、依赖/版本 4、冲突 5、暂停/未知账务 6、记录故障 7、取消 8、超时/清理未确认 9。
未实现命令由 argparse 拒绝，不输出伪成功。

runner 使用已实证新构建身份；同源码/二进制的 C++ 203/203、format 0 原件
`experiments/mcp-lab-qa/integration/cpp-regression/20261020T062434Z` 可复用，不把旧计数当新执行。live 再闭合 REV-033：
显式 `features.unbounded_connection_retries=false`；Codex 当前默认
`mcp_2026_07_28=false`，现代 SDK 与宿主实际 legacy 链分列实测，
不启用全局实验功能；不把基础 doctor 当 live/零工具隔离证明。
heartbeat 后续采用每30分钟一有限批次，当前不注册。

QA 脚本保存逐命令 argv/cwd/时刻/退出码/stdout/stderr/hash、真实 CLI DB backup、
测试各 SQLite 原库、CSV/manifest、并发 PID/创建身份及退出回执。全集测试进程超时显式为
600 秒（普通 QA 子命令仍 180 秒），不改变生产 120/300/1800 秒限制；超时保存回执并抛错。
只清理自有凭据/缓存，保留全部实验，包括初始失败。
本轮收尾原件：`experiments/mcp-lab-qa/integration/20261020T065524Z/`，
修复前、定向失败、修复后和 final 分开保存；当前结论以该目录 manifest/cleanup 为准。

## G004-B 有界离线入口

```powershell
& $LabPython -m tools.mcp_lab run-batch --campaign $C --backend fixture --max-cases 20 --max-batches 1 --trigger manual --idempotency-key batch-1 --json
& $LabPython -m tools.mcp_lab status --campaign $C --json
& $LabPython -m tools.mcp_lab resume --campaign $C --checkpoint $CheckpointId --backend fixture --max-cases 20 --max-batches 1 --idempotency-key resume-1 --json
& $LabPython -m tools.mcp_lab report --campaign $C --rebuild --json
& $LabPython -m tools.mcp_lab replay --campaign $C --job-id $JobId --idempotency-key replay-1 --json
& $LabPython -m tools.mcp_lab stop --campaign $C --scope job --job-id $RunningJobId --wait-s 10 --json
& $LabPython -m tools.mcp_lab stop --campaign $C --scope campaign --wait-s 10 --json
& $LabPython -m tools.mcp_lab stop --campaign $C --scope service --wait-s 10 --json
```

无活动服务时批次与 canonical replay 在同一全局 mutex 下建立有界 HTTP 后端并关闭；
已有服务时先核验再连接，不另开 solver。serve 未给 token-file 时生成私有角色凭据，正常退出清理；
崩溃后的本 campaign 凭据须先确认旧身份退出才清理。复用连接在读取 token 前严格校验 loopback URL
及 campaign 凭据目录，无 redirect / 隐式 HTTP 重试。生成 fixture 不接触这些凭据。

沿用 V1 batches/checkpoints/model_calls，未增加 schema 版本。A/B 先按公共冻结域独立生成并分别
封存，再组成 computed bundle；双方 assessment 引用同一 bundle/hash 与真实制品。N=1 冻结 A=1、
B=0 执行分配，B challenge 原件及未执行原因保留在 bundle/report。record 首次封存前绑定生成调用，
计算后的 assessment 通过独立表关联。fixture 是逻辑调用，不生成 live RouteReceipt，不预留供应商
费用，不写 tokens=0；外部派发未知与供应商未提供 usage/金额分开记录。

配额跟随持久工作意图：每 batch 最多 N≤20 attempts（含派生归约与显式 replay），原始墙钟1800秒；
每个 solve attempt 内的验证 native replay 单列计数。服务重启与换 runId 不能补回配额。
普通 manual 意图在 campaign 内持久限制20 attempts/1800秒；新的 batch 有独立且冻结的授权额度。
失败归约最多10次且共用本批剩余额度。硬崩溃后先确认旧树退出/对账，dispatched/unknown 不重发；
已完成 checkpoint/作业不重发，重复相同 resume 返回同 runId。stopped/cancelled 不复活，暂停原因
只允许显式恢复其可恢复类别；资源耗尽与未知计费保持阻塞。连续3批无新签名或3次求解故障暂停。

report 从 DB、模型封存、CSV/manifest 与 oracle 原件核验重建，限制对象数、120秒与16MiB JSON，
并计 campaign 存储上限。缺失/失败/not_applicable 保持原状态；来源/区间、实际 computed 样本、
未运行敏感性/不确定度、停止/unknown 分列。失败 scenario 与 replay argv 导出为制品，不写测试源码。
批次返回的 report 是终态提交前的不可变快照，asOf 标明事件位置和当时状态（in_progress）；
不表示 CLI 返回时的当前状态。返回 rebuildArgv 可另建终态报告，重复意图仍返回原快照。
resume 在释放旧 batch owner 前核验最初 batch_intent 的冻结 backend，fixture seal 不供 live 复用。
run-batch --backend live 在任何真实派发前返回 isolation_failed；G004-A 隔离与可信路由门仍未闭合。
host/heartbeat/科学参照研究不属于本单元；科学状态 unvalidated，独立复核另行交接。

## G004-C1 guarded native 离线单元

`guard_wire/guard_schema/guard_sse/guard_http/guard_server` 对固定 native 请求和完整 SSE
实施默认拒绝；完整终态、EOF、秘密反射校验通过前不释放 provider body。只接受 message
输入及空工具目录；必填 parallel_tool_calls 接受精确布尔值，模型/input/阶段 schema/high
仍绑定。生成 message.id 仅从语义 input hash 排除，完整原包与上游原包另记 SHA256，不改包。
重复键错误统一固定文本并保留错误 code，token 计数没有隐含16k预算。

`guard_slot` 在首字节发送前持久消费一次槽；slotConsumed、sendAttempted、首跳实际观察
分列，发送不确定保持 unknown，不能从 intent 填派发数或费用。guard 和 CLI 在同一总2GiB
受控 Job 内；连接绑定 PID、FILETIME、映像 hash 和 Job，取消/超时后核验树、线程和端口。
`guard_catalog` 每调用封存原13条目录、仅当前准确 slug 的四字段派生及完整 sidecar，启动前、
运行中和退出核完整 hash 与祖先 reparse。正式 utility/agents 关闭键与 NO_PROXY 仅影响子进程。

复现入口为项目隔离 Python 的 `tools.mcp_lab.qa_groups --output <新独占目录>
--pattern test_guard_native.py --filter <测试名>`；纯 parser、slot、catalog、HTTP 和 metadata
专项位于 `tests/mcp_lab/test_guard_*.py`。固定 C1 原件和可复核范围见
`experiments/mcp-lab-qa/g004-c1/20261020T105910Z/HANDOFF.md`。
这是本地 fixture 工程单元；现有 live backend 继续拒绝。原10100 health/login 非推理元数据
不能证明原认证 broker/workspace/云端计量兼容；完整真实 Response 协议形状留待 C2 定向核验。

## TASK-007 测试分层与干净机器封闭

依赖声明入口 `tests/mcp_lab/dependencies.py`：命名依赖 `vehicle_cli`（`build/vehicle_cli.exe`）、
`codex_cli`（LOCALAPPDATA 下固定 Codex CLI）与按路径的 `archive`（experiments 历史原件）。
缺依赖只在文件/可执行件/原件确实不存在时以 `unittest.SkipTest` 跳过并写 NOT-RUN 原因；存在但
非普通文件抛 AssertionError；存在但 hash/version 不符不跳过，由测试自身拒绝断言失败。测试库
import 不因缺历史文件报错。

两个入口（项目隔离 Python，LOCALAPPDATA 仅子进程指向不存在目录）：

- `python tests/mcp_lab/pure_suite.py`：显式纯逻辑清单 `PURE_MODULES`，不含 native/Codex/archive
  依赖；本轮 206/206、0 skip、exit 0。出现任何 skip 即非零并打印原因，不把缺依赖 skip 计作纯
  逻辑通过。
- `python -m unittest discover -s . -t .`：完整发现缺依赖 skip 分列，其余可跑测试不失败；
  本轮 366 项、155 skip、0 failure/error、exit 0。

缺依赖 skip 原因随测试输出（vehicle_cli absent / codex_cli missing / archived original absent /
LOCALAPPDATA not set）；存在但身份不符、协议回归、资源清理失败仍按原断言失败，不转成 skip。
