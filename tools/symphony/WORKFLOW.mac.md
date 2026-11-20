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
  after_create: |
    GIT_TERMINAL_PROMPT=0 git clone https://github.com/leopold1989/indigit-cat.git .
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

1. 通过 `github_api` 重新读取 `/repos/leopold1989/indigit-cat/issues/{{ issue.id }}`。仅在 Issue 仍开放、含 `symphony:pilot` 和 `dispatch:ready`、唯一 `run:` 标签为 `run:mac` 时继续。
2. 在当前克隆中读取 `AGENTS.md`，用 `git rev-parse HEAD` 和 `uname -srm` 记录实际环境。将 Issue 指定的完整输入 SHA 与 HEAD 比较。匹配则回报 PASS，缺少 SHA 或不匹配则回报 BLOCKED。试运行的工作范围仅限上述只读检查。
3. 查看 Issue 已有评论。回执第一行固定为 `[symphony-pilot mac {{ issue.identifier }}]`。如已存在同配置回执，复用链接。否则以 `github_api` 向 Issue 写入一条评论，记录机器、实际操作系统、输入 SHA、实际 HEAD、命令、PASS 或 BLOCKED，以及能够确认的模型信息。模型无法确认时写未知。
4. 回执已存在或写入成功后，再读取 Issue 确认路由仍唯一且为 `run:mac`，随后通过 `github_api` 删除该 Issue 的 `dispatch:ready` 标签。Issue 保持开放供总设计师验收。评论或撤标失败时，在本轮摘要中给出错误及已有回执链接。
