# Issue #26 · Task 5 · DES-062 独立数学复算

本记录覆盖 [原型设计计划 Task 5](../../../../../plans/automotive-prototype-design-20261023.md#todos)
的 assumed 夹具，回应两轮 Hy4 `REQUEST_CHANGES`。本轮仅提交 oracle 预复核材料；
Task 5 仍为 `[~]`，计划、status 和 ledger 保持原样。科学验收：**EXCLUDED**。

- 分支：`codex/issue-26-task5-oracle`；认领基线及复算时 HEAD：
  `0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296`。
- 冻结输入：[DES-062 §8](../../../../../../docs/design/DES-062.md#8-独立数学-worked-oracles原创-assumed)，SHA-256
  `e9a825dc558013675e9a99149da07b5417f3b4ade7c634108b734c465ab3ae53`；
  O4 旧侧输入为 [DES-031 §9.1](../../../../../../docs/design/DES-031.md#91-固定夹具a和解析预期)，SHA-256
  `232bcff4ddfef7162efd2eb08f296bf60970ef7787fd23dd258c624e0164a2c7`。
- 路由：Codex 会话 `01a1d8e9-e98b-77a2-883a-82986d1f9ad4` 的
  修订轮 `turn_context`（`2026-11-14T08:06:07.402Z`）记录
  `model=gpt-6.1-sol, effort=medium`。用户明确授权 #25/#26 使用
  GPT-6.1 Sol Medium，覆盖 [MODEL_ROUTING](../../../../../../docs/MODEL_ROUTING.md) 的通用 high
  配置。本轮保持 medium；未发现路由或配额拒绝，未切换模型或发起委派。
- 首轮 Hy4：`ccs-opencode/hy4 / high`，会话 `01a1d8f2-bfd9-7c80-9441-bb01fab912e6`；
  sidecar `/private/tmp/issue26-hy4-review-sidecar.json`，SHA-256
  `81f3307458b1d80312be72220419dc336b2887a470f2d243548d1542299ef580`。
  该结论绑定迁移前制品；B1 是目录/可追踪性，B2 是 F3 回滚证据。
- 第二轮 Hy4 sidecar `/private/tmp/issue26-hy4-rereview-sidecar.json`，SHA-256
  `354800a8ff745ab22d5d870311e43812a06b6a769ce0b28fcad565fed078f237`。
  本轮修订 R2-B3 的独立 F1/F2 判定；状态与 PR 由后续流程处理。两份拒绝 sidecar 均保留。

在仓库根一条命令重跑（Windows 可用项目 Python 3.12.6）：

```sh
python3 .omo/evidence/prototype/wave-a/task-5/independent-oracle/oracle.py
```

本轮 macOS Python 3.9.6，只有标准库。脚本先核 DES-062 字节，再用
有理数计算，每个数值按 A1 的 `abs(calc-ref)/max(abs(ref),S) <= 1e-10`
对照，`S=1` 取该行标记的 SI 单位；精确条件单列，不用 A1 近似。
算术在 Python 中精确计算，未测产品 binary64 舍入误差。脚本不调用生产派生函数。

| 项 | 独立推导与结果 |
|---|---|
| O1 | 将叶 2 的局部 CG 和主轴旋转至 B，按各叶到总 CG 的垂距平方及交叉积累加张量。G=(2/5,6/5,3/5) m；九个元素均相符，K=17.5 J、Ug=30 J。省去旋转会同时改变 CG 和张量；非零横向 CG（包括 1e-12 m）不能映射为 v1 的精确零。 |
| O2 | 由总力和 x 一阶矩求前/后轴各 5000 N，再用 y 一阶矩及交叉预载求左右差，得到 (3000,2000,4000,1000) N；四个平衡残差均为零。等载的 x 残差为 0、y 残差为 −5500 N·m、交叉残差为 +2000 N。x 项确实满足平衡，沿用 EVD-038 N2 的措辞说明。原 RR.y=−2 m 与 RL.y=1 m 不能无损写成 v1 后轮距；将 RR.y 改成 −1 m 并沿用原轮载，y 残差变为 +1000 N·m。 |
| O3 | 从相对轴速和扭矩得 1000→900 W，按低电流支求得 10 A、119 V；100+190+10 W 损失扣去 30 W 边界散热，热存储率 270 W，全账 −30 W。独立恒电流 2 s 账为 2400=2380+20 J；漏记焦耳热差 20 J。重复计齿轮热差 +100 W；忽略载架 −90 W 会多计 90 W。 |
| O4 | 新侧从五叶求总 CG/锁轮张量，旧侧从轴距参数、轮距及总 CG 高度反推五叶。逐分区比较质量、CG、张量，逐轮比较 P、W/U、两半径和 J；总惯量及 N/Ug 与文档相符。保留 v1 支撑域和 spin 上界反例。夹具没有实际源记录和规范字节；两版配置 hash、父来源保留及生产适配不在本次执行范围。 |
| F1 | 独立判定要求每个主惯量严格为正、最大主惯量不超过其余两项之和。diag(−1,3,4) 和仅失去正定性的 diag(0,2,2) 拒绝；diag(1,1,3) 虽正定，仍因不可实现而拒绝。三者实际码均为 `InvalidInertia`；二阶质量矩半正定的合法边界 diag(1,1,2) 接受。本轮判定范围是给定的刚体主惯量，不覆盖缺参数。 |
| F2 | 从直接计量叶与包覆盖成员的两组 massElementId 输入出发，逐项登记所有权。直接重复引用和整包与包内叶并计均返回 `DuplicateMassOwnership`；非法输入若忽略拒绝会多计一个 3 kg 叶得到 8 kg。仅计整包的对照接受，总质量 5 kg。 |
| F3 | 独立参考事务以 O3 台架的规定常率推进一个 1 µs 私有步；第二步中点（1.5 µs）的标量机械方程使用零主元，返回 `MechanicalSolveFailure`。私有 ΔQout=1e-5 C、ΔSOC=−1e-9、ΔT=2.7e-7 K、Δ热储能=2.7e-4 J，电池/EDU/齿轮热及边界散热积分均推进。CSV 逐项记录公开 51 个 Y 槽、热储能、时间/锚、模式/事件/游标、求解缓存/统计、快照全文、journal 条数和完整字节、完成标志；全部与请求前精确相等。去掉注入后从失败返回的公开状态重跑，结果（含快照及 journal）精确等于从原初态干净运行。夹具只演示 §7.1 的提交语义；规定台架功率与标量失效点不代表车辆动力学轨迹。 |

[完整 CSV stdout](result.csv)：12 行机器可读输入，342 条 PASS（其中 231 个数值比较，
归一化误差均为 0），另有 5 条预期 REJECT 和 2 条合法 ACCEPT。每条判定独立列出实际码、
期望码和差异；不符为 FAIL，退出 1。两次正常执行退出 0，stderr 为空，stdout 逐字节相同。
[命令与反例回执](oracle-checks.log) 保存退出码及完整诊断：篡改参考质量或设计副本、
分别绕过 F1/F2 四项输入检查、泄漏私有 Qout 或电池热账均退出 1。反例 stdout 可由正常 CSV 的相同前缀及所记录
的首条 FAIL 行逐字节重建；临时副本已清理。复算范围内未发现设计数值错误。

单列的[产品运行回执](product-runtime.log)保存完整版本、配置/构建命令、二进制 SHA-256、
CTest 输出与退出码。macOS 无 Qt 构建及定向 `prototype_session.joint_late_mechanical_rollback`
均退出 0（1/1）。该夹具以 0.25 ms 步上限运行，在 `0.00525 s` 已有五个私有接受步，
于 `0.00545 s` 的 `public-step-2/trial6/3` 触发 `AngleDomain`。
[产品测试断言](../../../../../../tests/prototype_joint_tests.cpp#L115)核实私有 SOC/Qout 改变，
公开机械/电气/热快照、规范字节、journal、epoch 和完成状态没有泄漏，并核对干净重跑。
产品日志不打印私有热差，也未运行 1 µs/`MechanicalSolveFailure` 参考夹具。
未运行产品 F1/F2、全量 CTest、Qt 或格式门。

| 文件 | SHA-256 |
|---|---|
| [oracle.py](oracle.py) | `4dc53ab6fc8b5c3dc9b4d2e82e9876b1c3cecbd1aac63c4fb62f053cd60a80b1` |
| [result.csv](result.csv) | `63588b2d5108f83d86c2a8696f6c6ead1fbea396d227145372bb291ce73a5849` |
| [oracle-checks.log](oracle-checks.log) | `593c1ae13919b457c6eadfee62c87e9a15df1ab0834cf698a2369619061a8696` |
| [product-runtime.log](product-runtime.log) | `264a93608341300e820218161c0e2550eeb27a9c213d13a12e7bf5bd22f7187f` |

`/.omo/` 默认忽略。仅将本次五个制品强制纳入，保留既有 ignore 规则：

```sh
git add -f -- .omo/evidence/prototype/wave-a/task-5/independent-oracle/{README.md,oracle.py,result.csv,oracle-checks.log,product-runtime.log}
```
