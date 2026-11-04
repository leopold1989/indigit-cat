# EXEC-REV-015 Task15 Python 观察值核验采用浏览器 JSON 数值语义

- 状态：2026-11-05 依据用户持续委派实施。
- 前序：[EXEC-REV-014](EXEC-REV-014-task15-native-artifact-paths.md)。
- 科学状态：`unvalidated`；**未经独立复核**（仅 GPT 家族复核可用）。

## 1. 第 15 次运行事实

phase `current-candidate-task15-acceptance-20261104T170636Z`，HEAD `681c35fa`，R17；只运行 1 次、未重试，lease 已消费。浏览器子层再次 PASS（11646 项检查、201 张截图、`fullTask15:true`），原生路径 binding 已通过 Python 核验；外层仍 **FAIL**（returnCode 5）：`Preview, missing or substituted original response`。

对 `original-response-verification.json` 的 2981 条记录逐一只读诊断：preview、bodyDeferred、SHA256 和字节数均无失败；1294 条响应对象不相等。全部差异仅在 `.process.creationFileTime`、`.cleanup.creationFileTime` 和 `.cleanup.controlledIdentities[].creationFileTime`。例如代理原件整数 `134382856264456209`，浏览器 JSON 往返记录为 `134382856264456210`。

## 2. 根因与修订

JavaScript JSON 数值为 IEEE-754 binary64；Windows FILETIME 整数大于最大安全整数，解析时丢失低位，JSON.stringify 再输出最短往返十进制。Python 默认保留任意精度整数，直接比较两种表示会误报。Node 已用同一 JavaScript 解析器对观察对象和原件进行严格比较，并独立核对原始 body SHA256/字节数。

仅在 Python 最终的“浏览器已解析响应对象 vs 独立原件解析对象”比较中，两侧 JSON 数值都投影为有限 binary64，再精确比较；无 epsilon/相对误差，不改科学阈值。字典、列表结构、文本、布尔与 null 保持，溢出/NaN/Inf 明确报错。原始字节/哈希、owned-path、完整账本、原生 journal 以及进程身份监管都不变。

这不是把 FILETIME 近似值认作精确进程身份：进程监管仍从 Python/Windows 原始身份及字符串 birth 获取，不能用浏览器 JSON 的 FILETIME 低位做 ownership。原始 trace 保留全部整数位。本修复只校验实际可观察的浏览器数值表示；若未来需要浏览器精确消费 FILETIME，须另行设计十进制字符串协议，不能据本次核验宣称已有该能力。

## 3. 验证与边界

新增 `test_task15_browser_numbers.py` 覆盖实际 FILETIME 往返差异、下一个可区分 binary64 数值拒绝、安全整数/相邻浮点物理值变化拒绝、嵌套结构/文本/布尔/null/零符号保留和非有限/溢出拒绝。Python `test_task15_*.py` **75/75**，Node 绑定测试 **37/37**。

只读诊断重算第 15 次的 2981 条已记录响应，使用新投影后对象比较无剩余差异；未修改任何历史文件或执行 verdict。此结果不是重跑或通过验收。

历史第 15 次外层 FAIL 不回写；新候选仍须单次完整运行。failure 与视觉证据复核未完成，Task20 HOLD 不变。
