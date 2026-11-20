---
tracker:
  kind: github
  provider:
    repo: leopold1989/indigit-cat
    token: $INDIGIT_TRACKER_TOKEN
  active_states: ["open"]
  terminal_states: ["closed"]
  required_labels: ["symphony:pilot", "dispatch:ready", "run:mac"]
polling:
  interval_ms: 30000
workspace:
  root: $INDIGIT_SYMPHONY_ROOT
hooks:
  timeout_ms: 120000
  # Hook keys must stay indented under hooks: (2 spaces). Losing indent on
  # after_create caused workflow_parse_error / Invalid block scalar indentation.
  after_create: |
    GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" git clone git@github.com:leopold1989/indigit-cat.git .
  before_run: |
    set -euo pipefail
    # Atomic claim: non-holders fail here so Codex never starts.
    # Claims token is read from Keychain inside the client (not from env).
    python3 tools/symphony/claims/mac/claim_client.py before-run
  after_run: |
    set -euo pipefail
    # Remove dispatch:ready only when the claim file is terminal.
    # RETRY_WAIT keeps the label so polling can resume after backoff; attempt
    # budget is owned by the claim file, not Symphony in-memory retries.
    python3 tools/symphony/claims/mac/claim_client.py after-run
agent:
  max_concurrent_agents: 1
  max_turns: 1
codex:
  command: '"$INDIGIT_CODEX_BIN" app-server'
  approval_policy: never
  thread_sandbox: read-only
  turn_sandbox_policy:
    type: readOnly
    networkAccess: false
---

# mac Codex 队列试运行

你在 macOS 的独立 Issue 工作区执行 run:mac 试运行单。

Issue {{ issue.identifier }}（编号 {{ issue.id }}）
标题 {{ issue.title }}

{{ issue.description }}

1. 通过 `github_api` 重新读取 `/repos/leopold1989/indigit-cat/issues/{{ issue.id }}`。仅在 Issue 仍开放、含 `symphony:pilot` 和 `dispatch:ready`、唯一 `run:` 标签为 `run:mac` 时继续。正文须含一行 `dispatch_id: <ID>`；`before_run` 已对该 ID 取锁，非持有者不会进入本回合。
2. 在当前克隆中读取 `AGENTS.md`，用 `git rev-parse HEAD` 和 `uname -srm` 记录实际环境。将 Issue 指定的完整输入 SHA 与 HEAD 比较。匹配则回报 PASS，缺少 SHA 或不匹配则回报 BLOCKED。试运行的工作范围仅限上述只读检查。
3. 查看 Issue 已有评论。回执第一行使用领单文件中的 `receipt_marker`（若缺失则 `[symphony-pilot mac {{ issue.identifier }}]`）。如已存在同 marker 回执，复用并更新，不要另开第二份执行回执。否则以 `github_api` 向 Issue 写入一条评论，记录机器、实际操作系统、输入 SHA、实际 HEAD、命令、PASS 或 BLOCKED，以及能够确认的模型信息。模型无法确认时写未知。
4. 回执写入后，将领单状态推进到终态（DONE / BLOCKED 等）。`after_run` 会在终态且 agent 已退出后撤下 `dispatch:ready`。运行期间保留 `dispatch:ready`。不要依赖 Symphony 内存重试；总次数以 `symphony-claims` 分支领单文件为准。
