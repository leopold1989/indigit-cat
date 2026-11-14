# Issue #28 本地交接与验收

2026-11-14，Mac 本地工作树 `issue28-drivaer-plan/project`，分支 `codex/issue-28-drivaer-plan`。作者自检；独立 Hy4 **PENDING**，总体 review/status **PENDING**。父线程负责提交、独立复核及 PR 开启（未合并）验收；本轮未提交、暂存、推送、委派或操作 PR。

| # | Issue 验收 | 本地结果 |
|---|---|---|
| 1 | 来源/版本/许可/实测或模拟/单位/帧/参考点/hash | 来源清单与 `source-access.tsv`、`commands.txt`；TUM 的登记使用权本轮未取得且条款禁止转给第三方，不能用作输入。Loughborough 条件性非商业许可/项目不提交原件分列；四份原件存在并匹配。MIT ++ 六份小表匹配，完整资产不可用作六分量准入。 |
| 2 | DES-036 接口冻结，待审批参数独立 | 工程接口 FROZEN，DES-026 精确字段/错误合同复用；§4.3 列未批准项，六项 AND 和 S_C 分母仍待批；`des-036.diff` / `sha256.txt`。 |
| 3 | 三网格判据、预算、Linux 命令及 order_unavailable | 计划附录给同工况目标与细化实测清单、每级残差/通量/力窗、比较与失败规则、参考误差、GCI/Richardson 诊断。Mac 无可确认 runtime，匹配几何/适用 profile/受控 runner 待闭合；完整 CFD **NOT_RUN**。 |
| 4 | 与 Task 17、EVD-032 一致 | Task 17 仍 `[~]`，只改一行；EVD-032 未改，测量只属匹配 DrivAer，CSV/DAT 同源，PIV 不补六分量；`map_eligible=false`，科学验收 **EXCLUDED**。 |
| 5 | PR 开启且未合并 | **PENDING（父线程）**，本轮停止在未暂存文档与证据；由父线程基于提交后的精确 HEAD 处理。 |

访问回执：本机 curl 默认沙箱下 Figshare DNS 失败（exit 6/HTTP 000），随后经批准的本地只读 curl 取得 v1 元数据（HTTP 200）。表保留每个受控 GET 的实际最终 HTTP 和响应字节 SHA-256，非 2xx 的错误模板以及 202 空响应不算来源成功。web 检索另读到 MIT 作者页和 NeurIPS 论文、Loughborough 论文、OpenCFD 官方方法文档；GitHub TLS / 部分文档端点不可用、Dataverse 挑战或空响应、HF 固定 raw 401 均未绕过。TUM 表实际本机 GET 200，检查条款可见，未注册或下载几何。仅在临时目录读取许可和网页元数据，不将响应原件加入交付。

`commands.txt` 记录范围、命令和实际输出；`sha256.txt` 区分基线、交付及未改限制文件。未执行构建、CTest、求解、网格生成、原件下载、科学或独立验收。历史 Windows/WSL/其他工作树回执不记为本次通过。Hy4 回执留待父线程在仓外保存并引用至 PR，避免变更被审 HEAD。
