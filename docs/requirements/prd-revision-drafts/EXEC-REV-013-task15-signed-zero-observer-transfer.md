# EXEC-REV-013 Task15 观察证据传输保留负零

- 状态：2026-11-05 依据用户持续委派实施。
- 前序：[EXEC-REV-012](EXEC-REV-012-task15-dynamic-specimen-transition.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 13 次运行事实

phase `current-candidate-task15-acceptance-20261104T153647Z`，HEAD `f8b7167c`，复核记录 R15，Chrome 156.0.8078.81；只运行 1 次、未重试，lease 已消费。harness 时间 23:37:58–次日 00:07:34（UTC+8）；结果 **FAIL**（returnCode 5），`timedOut=false`，浏览器及 service/proxy 退出、profile/token 删除、清理确认。非时间、存储或内存上限错误。

- 六类 specimen 均已进入行核验，包括修复后的 dynamic-bsfc → dynamic-rate 切换；缺单位/错误单位的两次拒绝场景已执行。
- `domain-coverage.json` 已生成，记录 157 行、376 项领域义务、合计 533 槽位。这是本次执行的覆盖账本，不是完整 Task15 通过。
- 首个失败位于 `verifyOriginalResponses`：浏览器转移到 Node 的已解析响应中 `brakeForceN:0`，但独立代理原件 JSON 解析后为 `brakeForceN:-0`；嵌套力数值和向量分量也出现相同差异。原始 body 的 SHA256/字节数检查先于严格对象比较执行，没有在该记录失败。

## 2. 根因

观察器从原始响应字节独立 `JSON.parse`，保留 IEEE-754 负零，并独立计算 SHA256。后续分阶段浏览器 → Node 传输使用普通 `JSON.stringify`，将数值 `-0` 写成 `0`，导致 Node 严格对象比较与代理原件解析结果不一致。不是产品计算或原始网络字节发生变化。

修复应保留负零，而不是放宽比较、归一化参考值或删除断言。

## 3. 修订

在当前 QA 观察器模块 `native-observer-capture.mjs` 新增 `stringifyEvidence`，只对数值负零使用内建 `JSON.rawJSON('-0')`，其余值遵循原 `JSON.stringify` 规则。四个大对象转移点改用该函数：full traffic、terminal、capture、shipping batches。元信息无物理数值，仍采用原序列化方式。

接收端仍按原来的 `JSON.parse` 解析标准 JSON；不引入自定义标记字符串或额外恢复协议。严格的响应/请求对象比较、原件 SHA256/字节数核对及显式负例协议均保持不变；不改产品、原始 trace、journal、cadence、导出、时限、资源或单次启动约束。

当前注册 Node 24.20.0 已运行该 API 单测；隔离 Chrome 156.0.8078.81 实验确认 `JSON.stringify({x:-0}, replacer)` 返回 `{"x":-0}`，并再次确认真实缩放 100% → 200% → 100%。未增加依赖、未修改浏览器安装，也无 API 缺失时的静默降级；不支持的环境直接报错。

## 4. 验证与边界

- Node harness 绑定测试 **36/36**；Python `test_task15_*.py` **71/71**；harness 语法检查通过。
- 新回归用例在相同 JSON 分阶段转移后检验嵌套对象/数组、请求负零、正零、文本 `"-0"`、普通数值及显式负例；证明普通 stringify 会使严格核验失败，修复后通过。更改 SHA256、字节数、普通响应数值或请求的零符号仍须失败。
- 完整新候选实际 happy 尚待单次运行，failure 未执行；不能用单测或第 13 次覆盖账本关闭 Task15。原始 journal/网络字节依旧是科学记录来源，普通诊断 JSON 文件不宣称字节级无损副本。
