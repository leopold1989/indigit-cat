# EXEC-REV-016 独立 failure 准入源码复核

## 范围和身份

显式 case 的 context/packet、grant、Python argv、Node 场景一致性；外层单次启动器；执行根签发器；相关测试。未修改物理、产品 UI、冻结预算或 run16 历史原件。实际 diff/status（含未跟踪文件内容和 runtime issuer 差异）保存在本会话 `exec-rev-016-r1.diff/status`、`exec-rev-016-r2.diff/status`。

源码评审均为 `simulation-reviewer`、`gpt-6.1-sol`、high。用户允许自主选择复核模型；这些是同家族源码复核，**未经独立复核**，不关闭最终科学或跨家族门禁。

## R1：REQUEST_CHANGES

agent `18c92af5-240f-4294-bf99-0b1c81439d93`：

- P1：一次用户授权可以跨 phase 重复兑换 grant/lease。处置：按稳定 `authorizationId` 原子领取永久 issuance marker，绑定 case、candidate、唯一 phase；重签或领取后中断均不释放、不自动重试。
- P2：launcher/运行时 issuer 未纳入受审源码字节核验。处置：签发前强制核对原三适配器、launcher、runtime issuer 的受审 LF-normalized SHA256 与 candidate，五项身份纳入 review snapshot。
- 其余有界核对未发现正常入口跨 case 落入 happy、覆盖旧 grant 的路径；7 application / 9 admission / 16 worker、9 下载、533 槽位在静态上可成立，不证明实际 failure 资源消耗。

原 R1 为同步 agent，后续 `write_agent` 被工具拒绝（仅支持 background agent）；未切换模型或回退。R2 使用相同获准模型，仅复核上述两项修正，不重复全量评审。

## R2：APPROVE_TWO_FIXES

确认 marker 仅按稳定授权 ID 定位，使用排他创建，先领取后写 grant，无释放路径；确认五项受审源码身份在 gate 前强制核验并持久化。测试源码覆盖同授权跨 phase/candidate 拒绝、同 HEAD 的 launcher/issuer 变化拒绝、缺失哈希拒绝以及 CRLF 规范化。

协调者实际运行：Task15 Python **81/81**、Node 指定三套观察器/绑定回归 **39/39**，浏览器脚本与 runtime issuer 语法检查通过。评审者未重跑这些命令，未签发或启动 live 任务。

## 运行许可和剩余门禁

单次 failure 的授权询问没有取得用户明确批准；工具返回用户暂不可响应、要求自主推进。该通用指示不扩展先前明确限定为 happy 的运行许可。因此只交付准入实现和复核记录，**未签发 failure grant、未领取 live 授权 marker、未运行 failure**。执行根 issuer 要求含稳定授权 ID 的 case 专用授权记录，不能拿旧 happy 许可填充。

run16 happy 工程证据及限定视觉复核已批准，另有非阻断 P3 提示遮挡未修复。Task15 仍 open；failure 为 NOT-RUN、科学状态 `unvalidated`、**未经独立复核**。后续任务及 Task20 环境权限未被本记录放行。
