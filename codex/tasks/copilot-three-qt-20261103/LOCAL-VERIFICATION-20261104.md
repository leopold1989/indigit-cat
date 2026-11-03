> 历史本机记录：下文“不包含/未推送”等状态仅适用于原编制时点。当前GitHub交付以README.md、bundle-manifest.json及实际分支为准。

# 交接资料核对说明

本文件只记录本次文档编制检查，不是产品、运行时或科学验收。

## 范围与结果

- 本次仅新增 codex/tasks/copilot-three-qt-20261103/ 中的交接文件；未恢复工程、未启动浏览器/服务/原生/CFD、未安装依赖、未提交或推送。
- 原始批准计划逐字复制，副本为97,251字节，SHA256为 2803bdf12e816cc175adef41f41030ddd963a5cb6abffcb3dcf90ef87b776b20，与批准件一致。
- machine snapshot 中确认完成12项、未整体验收24项、F1–F4共4项；README保留全部24行剩余任务。
- 任务依赖从原始批准计划提取，并叠加Task14已发现的16/17依赖。Task26包含25，Task31包含14；旧core gap简写不能删减这些前置条件。
- 已核对12个现有本地文档链接、10个关键证据入口，均可在当前机器解析。
- 已重新读取9个关键/保护文件的SHA256，与交接快照匹配；本次没有更改这些文件。
- 当前head已只读核实为0b3cab9964d7afb35cd43d32b2f2fa466ce40136；分支feat/three-workbench-20261030，有既有未提交和未跟踪成果。
- git check-ignore确认原 .omo 计划/证据被忽略。因此本包明确标记 sourceCompletePackage=false、gitPublished=false，不能被当作完整异机交付包。
- Codex全局goal、core state及当前checkpoint的status均读回paused。没有授权或启动新执行批次。

## 一次只读交接核对

另一个原生复核代理读取状态与计划，确认12/24/4口径、Task8/15/20未结范围以及历史复选框不能当作当前验收。其职责限定为只读任务盘点，没有修改源码或运行测试。

该核对不是F门，不批准新运行租约，也不证明当前Copilot账号、实际模型路由、CLI参数或环境可用；接手时仍须核实实际身份。任务表最终使用批准计划的完整依赖，纠正仅从旧状态gap读取时可能漏掉的已知前置。

## 保留的限制

- 11项HTTP、90项纯检查及原生8条验证都是已保存的历史候选证据；本次文档工作没有重跑它们。
- Task15真正的浏览器/native完整happy与failure验收仍NOT_RUN。
- Task8、Task20及其他未完成项没有因文档整理升级状态。
- 科学状态unvalidated，原始冻结门槛和第三模型disabled不变。
- 源码差异、绝大多数原始日志/二进制/截图仍只在本机；引用可读不等于已上传GitHub。
- approved-plan.snapshot.md是不可变原始合同；其中旧工具/角色标签和当时上下文不覆盖最新AGENTS、MODEL_ROUTING及本次暂停快照。
