# 2026-10-18 文档整理前完整存档

源版本：`87522611aa2335dc431785bebe182470f6555788`。这些文件是整理前的完整正文，包含过期说法、错误、失败记录、历史命令和待审核建议；**不能直接当作当前工程状态或执行授权**。现行阅读从 [文档导航](../../README.md) 开始；修正摘要也在那里。

## 技能链接迁移

[原技能目录](original/.github/skills/README.md)按清单保留原文。其中两条相对链接只在[迁移前的版本](https://github.com/leopold1989/indigit-cat/blob/42774b30b04552b7c1a1acb70680ccbb3957e37f/docs/archive/2026-10-18/original/.github/skills/README.md)指向旧位置。当前副本见 [nuwa](../2026-12-17/skills/nuwa/SKILL.md) 和 [bobby-axelrod-perspective](../2026-12-17/skills/bobby-axelrod-perspective/SKILL.md)。

## 保存方式

- `original/` 按原仓库相对路径镜像被编辑的文档；源文件没有从现行路径删除。
- 不删原段落、标题、表格、数字、代码块或空白。仅增加首段历史说明，重定位正文中可识别的 Markdown 相对链接。
- 相对链接优先指向同批原文；其余指向仓库既有文件。代码块里的命令、内联代码里的路径及历史绝对路径保持原样，不是从存档目录执行的指引。
- [manifest.json](manifest.json) 列出每个源路径、源 SHA-256、归档路径、归档 SHA-256、源字节数与行数。源与归档哈希均按 Git blob 的 LF 字节核对；不要直接用被 Git 自动转换为 CRLF 的工作树文件比较该哈希。编辑工具的换行转换不构成新的历史内容。
- PRD、ACCEPTANCE 及既有编号 REQ/DES/EVD/REV 本轮原位保留，不复制一套新的证据身份。归档不签批战略、不重算旧测试，也不把未验证结果改为通过。

## 主要旧入口

| 完整原文 | 保留的独有内容 |
|---|---|
| [项目 README](original/README.md) | 全部历史 CLI 示例、工具链记录、进度说明 |
| [NEXT_STEPS](original/docs/NEXT_STEPS.md) | 各轮队列、数据缺失八条预备路线、触发条件、投入/止损与完整交接 |
| [STRATEGY](original/docs/STRATEGY.md) | 各版变更说明、逐项决定、五轮 CEO 报告、竞品分析与 Axe 收益/风险情景 |
| [PROJECT_SUMMARY](original/docs/PROJECT_SUMMARY.md) | 2026-10-16 全报告、问题归因、方案与检查记录 |
| [AGENT_HANDOFF](original/docs/AGENT_HANDOFF.md) | 2026-10-11 交接、当时工作区/测试/工具观察与后续补记 |
| [MODEL_ROUTING](original/docs/MODEL_ROUTING.md) | 历史账号目录、派发失败/成功、个人 CLI 配置与恢复方法 |
| [项目指令](original/.github/copilot-instructions.md) / [ENVIRONMENT](original/docs/ENVIRONMENT.md) | 整理前契约与参考机清单，便于核对缩写是否改变边界 |

其他全部被改文档的原件见 manifest 或[逐文件文档清单](../2026-12-17/DOCUMENTATION_INVENTORY-2026-10-18.csv)。归档文件不继续追加当前进度；现行说明通过相对链接引用它。
