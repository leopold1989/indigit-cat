# #29 / Task 34：替代参考环境定义与前置核对

2026-11-14（America/Los_Angeles）；认领 main `4c38647c05bea0599fcf2f4d652aea68a111d839`，独立分支 `codex/issue-29-reference-environment`。本增量只做环境定义、只读本机工具盘点与文档。用户授权继续 Linux/Mac 替代参考环境，并把 Windows 打包延后。Task 34 保持 `[~]`；科学验收 **EXCLUDED**。运行门不是 PASS。

## 前置状态

| 前置 | 当前事实与证据 | 对 #29 的影响 |
|---|---|---|
| [#14](https://github.com/leopold1989/indigit-cat/issues/14) / [PR #32](https://github.com/leopold1989/indigit-cat/pull/32) | Safari 刷新后仍 Draft，head `d2b0f6756b6d33acea1811a467dd479b95e6be0a`；该 head 不是本次 main 祖先。 | **BLOCKED**：format 验收与 #29 完成等待用户批准并合入；本任务不代为合并或 cherry-pick。#14 历史回执只证明八个范围内文件通过，全仓尚有 36 个范围外文件失败；合入也不能直接宣称全仓 format 通过。 |
| [PR #30](https://github.com/leopold1989/indigit-cat/pull/30) | 本机新 fetch 的 main=`4c38647`，实际 merge 的 parents=`0f823a2`/`515863e`；#29/#23 页交叉引用为 Merged。直接 PR30 页此次 TLS 失败，不声称读到了直接页面。 | **SATISFIED**：已合入，不能继续沿用旧正文的“尚未合入”。 |
| [#23](https://github.com/leopold1989/indigit-cat/issues/23) | issue 仍 Open；[2026-11-13 评论](https://github.com/leopold1989/indigit-cat/issues/23#issuecomment-6852159213) 明确记录 `a7e4f38` 通过该任务验收。`7486397` fast/long 实现是 main 祖先，当前 CMake 保留 7 个 long。 | **SATISFIED_FOR_DEPENDENCY**：不再是“未合入”阻断；历史 372+7 不能当作本轮测试。未关闭 issue 不等于代码未合入。 |

命令与退出码见 [git-prerequisite-commands.json](git-prerequisite-commands.json)，机器可读状态见 [prerequisites.json](prerequisites.json)。GitHub 页面用于确认协作状态，不能作为构建/测试性能证据；历史测试的原始来源仍见仓库 [CURRENT_STATUS](../../../../docs/CURRENT_STATUS.md)。

## 交付与未执行项

- [REFERENCE_ENVIRONMENT](../../../../docs/REFERENCE_ENVIRONMENT.md)：Linux/Mac 候选版本、边界、显式工具入口和后续检查方法；ENVIRONMENT、LOCAL_BUILD_GUIDE、文档索引与源计划 Task 34 同步入口。
- [environment-inventory.json](environment-inventory.json) 与 [environment-commands.txt](environment-commands.txt)：本轮版本/路径/机器探测及每条命令输出。已安装不等于全套项目验证通过；本次不安装、升级、改系统配置。
- configure/build、fast/long CTest、format、600 s/1 ms 性能、Qt 帧预算、安装包正负例均 **NOT_RUN**。format/#29 完成另有 #14 前置阻断；Linux 执行环境尚未在本机建立。Mac 库存不能替代 Linux 实测，不能凭 #23 历史通过关闭 Task 34。
- Windows 打包 **DEFERRED**。恢复须用户重新启用，具备固定 Windows/Qt/编译与部署链、独立输出目录和干净安装环境，重新记录同一候选的全部日志；不恢复旧盘符假设。
- 不改产品 Qt/C++、测试、Actions、参数或容差；不引入新依赖、不提交原始轨迹/第三方原件。前置满足后重新 fetch main 并记录候选；本任务不自动合并。

## 本增量验收对照（交接快照）

| #29 验收项 | 本增量状态 |
|---|---|
| 1. 计划/文档记录替代决定和 Windows 延后 | 文档自检通过；待独立复核 |
| 2. 固定 Linux 参考定义与一条命令复跑入口 | 定义交付；Linux 实际执行 NOT_RUN，不称已复现 |
| 3. 全量 CTest/7 long 最终结果 | NOT_RUN；#23 历史不可转记 |
| 4. format 退出 0 | BLOCKED_BY_14 / NOT_RUN |
| 5. 至少三次 600 s / 1 ms 实时比及环境 | NOT_RUN |
| 6. 干净安装和必要依赖缺失负例 | NOT_RUN；无包文件或包 hash |
| 7. PR 已开未合并 | 父会话发布后在 PR/issue 回执确认，当前 PENDING |

独立复核按用户最新授权另开 Grok/high 会话；实际模型配置、会话、精确提交/hash 和结论写入外部 sidecar 与 PR，避免改动被审提交。文档自检见 [documentation-qa.json](documentation-qa.json)，结果以该回执为准；覆盖链接/UTF-8/LF、五段 Bash 语法、嵌入 Python 语法、JSON 与冻结文件身份。未执行这些运行命令；独立复核在作者交接时为 PENDING。科学验收始终 EXCLUDED。
