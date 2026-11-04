# EXEC-REV-014 Task15 证据绑定使用原生绝对路径

- 状态：2026-11-05 依据用户持续委派实施。
- 前序：[EXEC-REV-013](EXEC-REV-013-task15-signed-zero-observer-transfer.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 14 次运行事实

phase `current-candidate-task15-acceptance-20261104T163118Z`，HEAD `c09c8b57`，R16；只运行 1 次、未重试，lease 已消费。

浏览器子测试首次完成：TAP 1/1，`result.json` 为 PASS、`fullTask15:true`，11655 项检查、201 张截图。`shipping-summary.json` 记录 7 application、9 admission、613 个 cadence distinct、3 导出意图 / 9 下载事件 / 9 保存文件、157 行 / 376 领域义务 / 533 槽位、0 次传输恢复；原始响应严格核验已完成。以上仅为子层结果，不是整项验收。

外层仍为 **FAIL**（returnCode 5）：Python 证据校验器报告 `missing, empty or stale file: …browser-0654e1f3\QTP-0019.proof.json`。实际文件存在，39651 bytes，SHA256 与声明相同；声明路径字符串为 `…browser-0654e1f3/QTP-0019.proof.json`。

## 2. 根因与修订

`three_qa.require_file` 比较完整 identity 字典，包括 `str(Path.resolve())` 的原生绝对路径。Node 用字符串拼接 `out + '/…'` 生成混用分隔符路径，与 Windows Python 规范路径字符串不同；因此虽然字节与哈希正确，严格 identity 拒绝。

只读盘点第 14 次运行：533 个 domain slot、157 个 coverage criterion 和 1 个显式负例 binding 均有相同路径表达问题；21 个 Python 产出的 native audit binding 无此问题。

在 harness 增加共享的 `artifactBinding(file,raw)`，以 `path.resolve(file)` 生成路径，并以原始 bytes 计算 SHA256 和字节数。domain slots、criteria 和显式负例文件这四处 binding 构造统一使用。`require_file`、目录所有权检查、哈希/字节核验和所有接受判据不改；产品、原始 trace 与第 14 次历史产物不改，也不把旧 FAIL 回写成 PASS。

## 3. 验证与边界

新增 Node 单测验证临时文件的混合分隔符、冗余 `./` 都归为本机绝对路径，哈希/长度仍来自确切原字节，改字节不能保持原身份。Node 针对性测试 **37/37**、Python `test_task15_*.py` **71/71**，语法检查通过。

只读交叉语言诊断：Node 用新 helper 对第 14 次的 691 个受影响 binding 重新计算（先确认历史哈希/长度未变），经标准输出传给未修改的 Python `require_file`，全部接受；未修改任何历史文件。这仅验证生产/消费接口修复，旧运行仍为 FAIL，新候选仍须完整执行。

本修复只处理证据生产者与消费者的路径表达一致性，不放宽内容验证。完整 happy 仍须新签发的单次运行，failure 与视觉证据复核仍未完成；Task20 HOLD 不变。
