# 让"另一个模型"自动复核（AGENT_AUTOREVIEW）

> 文档类型：可复制的审查提示与自动化落地建议。仓库当前没有 `.github/prompts/review.prompt.md`；下文 `/review` 是配置该模板后的用法，不是已安装命令。本轮未新建自动化，角色和独立性以 [AGENTS](../AGENTS.md) 为准。

目标：任务执行结束后，**自动/半自动**地用**不同模型家族**的 reviewer 复核改动，而不是让实现者自检。
本仓库已具备跨模型角色（见 `docs/MODEL_ROUTING.md`）；缺的是"如何触发"。

## 1. 现状（已经有的部分）

- `.github/agents/simulation-reviewer.agent.md`：`model: kimi-k3`，只读、`reasoningEffort: high`。
  实现角色 `cpp-implementer` 用 `gpt-6.1-sol`。**跨模型家族复核已配置好**。
- `.github/copilot-instructions.md`：项目契约 + 原生角色路由。
- 角色不会"自己启动"：原生 Copilot CLI **没有任务结束钩子**，复核必须被**显式派发**。

因此"自动"分为三档，按可靠性从低到高：

| 档位 | 机制 | 自动化程度 | 可靠性 |
|---|---|---|---|
| 1 | 指令规则：在 instructions 里规定"完成定义必须包含 reviewer" | 靠模型遵守 | 中 |
| 2 | 命令/提示文件：`/review` 一键派发 | 半自动（人工点一下） | 高 |
| 3 | 外部包装脚本 / CI：跑完实现自动再跑 reviewer | 全自动 | 最高，但要维护脚本 |

## 2. 方案一：指令级（最小改动，推荐先做）

在 `.github/copilot-instructions.md` 增加"完成定义（Definition of Done）"段落（本仓库已加入，见该文件末段），
要求：**任何改动物理/数值/测试/渲染的提交，在宣告完成前必须派发 `simulation-reviewer`（不同模型）复核 diff，
并在回复中给出复核结论与处理方式**。

要点：
- reviewer 必须拿到 **`git diff`** 或明确文件清单（不要只说"我改完了"）。
- 明确"模型之间一致 ≠ 科学验证"（已有约定）。
- 让 `vehicle-lead` 负责在实现后自动派发，形成一个 maker–checker 闭环。

## 3. 方案二：命令/提示文件（半自动）

GitHub Copilot CLI 支持自定义提示（prompt）文件。加 `.github/prompts/review.prompt.md`：

```markdown
---
mode: agent
description: 对当前改动做独立跨模型复核
---
对当前工作区的改动做独立复核：
1. 运行 `git --no-pager diff` 取全部改动（含未跟踪文件用 `git status`）。
2. 用 simulation-reviewer 角色（不同模型）审查：坐标/符号/参考点、重复受力、能量方向、
   试验步副作用、域/查找表越界、跨线程可变状态、丢样本、虚假验证结论。
3. 每条给出：位置、触发场景、后果、证据、最小修正建议。
只报告高置信问题；不修代码、不扩大范围。
```

然后在会话里 `/review` 触发。等价于显式请 `simulation-reviewer` 出场。

## 4. 方案三：全自动包装脚本（CI / 批处理）

原生工具没有"任务结束"事件，全自动需要外部脚本按顺序调用两次 CLI（先实现、后复核），例如伪代码：

```powershell
# run-task.ps1 —— 全自动 maker-checker
copilot --agent cpp-implementer --model gpt-6.1-sol --reasoning-effort high -p $Task
$diff = git --no-pager diff
copilot --agent simulation-reviewer --model kimi-k3 --reasoning-effort high -p "复核以下改动：`n$diff" > review.md
# 若 review.md 含高置信问题，则阻断合并 / 重新进入实现
```

或在 GitHub Actions 里：构建+测试通过后，用一次 reviewer 调用生成审阅评论。
注意成本：每次任务都会多一次（通常更贵的）模型调用。

## 5. 方案四：opencode 的等价配置（若改用 opencode）

opencode 支持子代理 + 命令 + `AGENTS.md`：

- `.opencode/agent/reviewer.md`：

```markdown
---
description: 独立跨模型复核（只读）
mode: subagent
model: <provider>/<different-model>
permission:
  edit: deny
  bash: ask
---
审阅给定 diff：坐标/符号/参考点、重复受力、能量方向、试验步副作用、域越界、跨线程状态、丢样本、虚假验证。
每条给出位置、场景、后果、证据、最小修正。只报告高置信问题。
```

- `.opencode/command/review.md`：正文写"取 `git diff` 并交给 @reviewer 复核"。
- 根 `AGENTS.md` 写"完成定义：改动须经 @reviewer 复核"。
- **注意**：opencode 配置在启动时加载一次，改完需**退出重启**才生效；原生也没有"任务完成"钩子，
  全自动同样需要插件 `event` 钩子或外部脚本。插件里可监听事件，但**不能**直接调用 task 工具，
  所以"自动跑第二个模型"最稳的仍是方案一/二/三。

## 6. 推荐落地顺序

1. 今天就加"完成定义"规则（方案一）——零成本、立刻生效（`copilot-instructions.md` 已加）。
2. 加 `review.prompt.md`（方案二）便于一键复核。
3. 需要强保证时再加 CI 包装（方案三）。
4. 关键结论仍以解析测试/收敛/实测数据为准；跨模型一致**不**等于科学验证。
