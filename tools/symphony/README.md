# indigit-cat 的两机 Symphony 试运行

GitHub 仓库为 `leopold1989/indigit-cat`。Mac 用 Symphony，Windows 用原生 PowerShell 领单脚本。两端通过 HTTPS 访问 GitHub，分别使用本机 Codex 和独立工作区。

| 路由 | 执行器 | 首轮任务 |
|---|---|---|
| `run:mac` | Mac 本地 Symphony 调 Codex | macOS 只读回执，试运行后适合开发、文档和 Mac 验证 |
| `run:mac-cursor` | Mac 的 Cursor CLI 人工领单 | 固定 PR head 的补充只读复核；或协议类整改（如 #57） |
| `run:win-native` | Windows PowerShell 调原生 Codex | Windows 原生只读回执，正式任务适合 MSVC、打包与原生运行验证 |

## 标签 vs 领单锁

- 标签只表达**授权、路由和人可见状态**（例如 `dispatch:ready`、`run:*`、`symphony:pilot`）。
- **互斥锁与执行次数**以同一仓库 orphan 分支 `symphony-claims` 上的 `claims/GH-<issue>-<dispatch_id>.json` 为准（见 [claims/PROTOCOL.md](claims/PROTOCOL.md)）。
- 不得把 claims 文件写入 `main`，不得将 `symphony-claims` 合入 `main`。
- Mac Symphony **自动领取**只限 `symphony:pilot + dispatch:ready + run:mac`。
- Mac Cursor CLI 的 `run:mac-cursor` 由**人工会话先取锁再开工**；旧 Mac Symphony 不会自动领取该路由。
- `codex.command` 继续指向 Codex app-server；不得改成 Cursor。

## Mac 启动

在 [Symphony 发布页](https://github.com/openai/symphony/releases) 选择适合 Mac 架构的版本，并确认该版本包含 [GitHub Issues adapter](https://github.com/openai/symphony/blob/main/elixir/README.md#github-issues-adapter)。将 Symphony 放到 PATH，从 [Mac 配置文件](WORKFLOW.mac.md) 所在目录运行。

登录本机 Codex，配置 GitHub HTTPS 凭据以读取仓库。若用 GitHub CLI 管理 Git 凭据，登录后执行 `gh auth setup-git`。

凭据隔离（[run.sh](run.sh)）：

1. `indigit-cat-symphony-github` → 导出为 `INDIGIT_TRACKER_TOKEN`（Issue 评论/标签；Symphony 会从 Codex 子进程剥离 tracker token）。
2. `indigit-cat-symphony-claims` → **只留在 Keychain**；`before_run` / `after_run` 客户端自行读取。`run.sh` 会 `unset INDIGIT_CLAIM_TOKEN`，避免 claims token 进入 Symphony/Codex 环境。

Mac 终端运行以下命令。首行兼容本机装在用户目录下的 Cursor CLI。

```bash
export PATH="$HOME/.local/bin:$PATH"
export INDIGIT_CODEX_BIN="$(command -v codex)"
export INDIGIT_SYMPHONY_ROOT="$HOME/symphony-workspaces/indigit-cat-mac"
# 推荐：用仓库内 run.sh（含凭据隔离）
./tools/symphony/run.sh
# 或直接：
symphony "$PWD/tools/symphony/WORKFLOW.mac.md"
```

`WORKFLOW.mac.md` 设置 `max_turns: 1`。`before_run` 取锁失败则本轮不进入 Codex；`after_run` 仅在领单终态后撤下 `dispatch:ready`。瞬时失败的退避与总次数由领单文件控制。

## Mac Cursor CLI 补充复核 / 协议实施

给 Issue 贴 `run:mac-cursor`（通常另加 `dispatch:ready`）。人工会话先用 claims 客户端无 `sha` 创建领单，再开工：

```bash
python3 tools/symphony/claims/mac/claim_client.py claim \
  --issue <N> --dispatch-id <ID> --route run:mac-cursor
```

只读复核示例（替换 SHA）：

```bash
"$HOME/.local/bin/agent" -p --mode=ask --output-format text \
  "只读复核从 BASE_SHA 到 HEAD_SHA 的变更。逐条报告文件、行号、证据和影响。列出验证缺口。"
```

把退出状态、base/head、实际模型和报告回填 Issue。Cursor CLI 的模型身份和正式复核资格按 [项目模型分工](../../AGENTS.md) 判断。Symphony 的 `codex.command` 需要 Codex app-server 协议，自动派发给 Cursor 要另接执行器。[Cursor CLI 模式](https://prod.cursor.com/docs/cli/overview) · [Symphony runner 协议](https://github.com/openai/symphony/blob/main/SPEC.md#10-agent-runner-protocol-coding-agent-integration)

## Windows 原生启动

在同一个 Windows 用户下登录 Codex 和 GitHub CLI。原生 PowerShell 需要能找到 `git.exe`、`gh.exe` 和原生 `codex.exe`。脚本也能从 npm 安装中找到 Codex，或由 `-CodexPath` 指定可执行文件。宿主使用当前 `gh` 登录写同仓库 `symphony-claims` 分支和 Issue 回执，Codex 子进程使用自己的登录。

保留 [原生领单脚本](Invoke-WindowsPilot.ps1) 和 [Windows claims 客户端](claims/WindowsClaims.ps1) 的相对路径。在原生 PowerShell 进入脚本所在目录，然后执行一轮。

```powershell
.\Invoke-WindowsPilot.ps1
```

连续运行使用 `.\Invoke-WindowsPilot.ps1 -Watch`，每轮结束后等 60 秒。自动轮询只领取带 `symphony:pilot`、`dispatch:ready` 和唯一 `run:win-native` 的开放任务。赢得原子认领后，同一轮进入 `RUNNING`，检出固定 SHA 并启动原生 Codex。主机互斥锁限制同机只有一个执行器发起领单，跨机互斥由 claims 分支的 CAS 保证。

正式任务须由操作员指定 Issue 和派发代号手动启动。冒烟使用只读沙箱，正式任务使用工作区可写沙箱。任务进程运行期间每五分钟续租并保留 `dispatch:ready`。进程退出后才提交终态和撤标。回执补写复用同一标记，不重新执行任务。

```powershell
.\Invoke-WindowsPilot.ps1 -IssueNumber <N> -DispatchId <ID>
```

Windows 单正文须分别提供 `dispatch_id: <ID>`、`main_sha: <完整SHA>` 和 `candidate_sha: <完整SHA>`。每代最多执行三次。只有确认没有副作用的瞬时失败才按 60 秒、300 秒退避重试。漏心跳且副作用未知时留给所有者检查。#56 的重开仍须单独授权。

若希望登录后自动启动，用 Windows 任务计划程序建立“用户登录时”触发的任务，以同一个 Windows 用户运行。程序填 `powershell.exe`，参数填 `-NoProfile -File "C:\实际目录\Invoke-WindowsPilot.ps1" -Watch`。并发选项选“不开启新实例”。先用前台命令验收一次，再启用计划任务。

## 用两张试运行单验收

1. 两张 Issue 都写 `dispatch_id: <唯一ID>`。Mac 单用 `Input SHA` 固定提交，Windows 单用 `main_sha` 和 `candidate_sha`，两者均为当前默认分支的完整 40 位 SHA。任务范围为读取 HEAD 和 OS。
2. Mac 单加 `symphony:pilot`、`dispatch:ready`、`run:mac`。Windows 单加 `symphony:pilot`、`dispatch:ready`、`run:win-native`。
3. 各自应只生成一份对应系统的回执，HEAD 与输入 SHA 一致，Issue 保持开放且派发标签在终态后撤下。
4. 每张 Issue 同时只分配一个 `run:` 标签。换机先撤下派发标签并确认原执行已停止，再换路由。跨机器自动转派使用独立的正式部署方案。

## Claims scratch 验收

```bash
python3 tools/symphony/claims/mac/accept_scratch.py --evidence-dir /tmp/symphony-claim-scratch
```

Windows 生命周期离线测试和 GitHub scratch 冒烟测试分别执行以下命令。第二条命令会创建并关闭一个专用 scratch Issue，claims 分支保留其审计记录。

```powershell
.\tools\symphony\claims\Test-WindowsClaims.ps1
.\tools\symphony\claims\Test-WindowsClaimsLive.ps1 -EvidenceDirectory "$env:LOCALAPPDATA\IndigitCat\SymphonyPilot\scratch"
```
