# RD72 Question Check（#130 题集）

离线导出无答案题卡，并核对结构化答卷。仓库内仍存答案字段；导出**不是**盲测或保密证明。科学状态保持 `unvalidated`。`model_score_claim` 恒为 `NOT_RUN`。

固定题集 SHA-256：`c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6`。摘要不符时退出 `2`，不得记为固定试题通过。读入先取上限加 1 字节。

## 题卡

```text
python -B -m tools.qa.rd72_question_check export-cards [--ids ID ...]
```

每张卡只有 `id`、`question`、`evidence_refs` 和免责 `notice`。引用只留 `ref_id`、`kind`，以及固定 `commit`、相对路径或公开/`synthetic://` 定位。不写 note、数值、polarity、labels、required_facts。合成缺项题不补题外材料。

JSON 输出在写入前检查 stdout 编码：UTF-8 保留可读 Unicode；默认 Windows 管道、GBK、ASCII 等编码无法表示完整内容时，整份 JSON 改用标准 `\uXXXX` 转义。解析后的 18 张题卡逐字段不变，受限编码下原始字节会变化；不使用替换字符、丢字符或部分 JSON，也不要求设置环境变量。

## 应答方式映射

| answer_mode | response_mode |
|---|---|
| decision_with_watts, priority_rationale, scope_boundary, distinguish_artifacts, budget_status, true_tie, interval_geometry | answered |
| reject_wrong_priority, reject_label_mix, reject_mixed_speed, reject_false_decision | rejected_inference |
| insufficient_info, insufficient_uncertainty | insufficient_info |

没有映射到 `refused`。空白拒答不是证据。`refused` / `insufficient_info` / `rejected_inference` 且事实为空时，18 题 supported 为 0，退出码不是 0。缺材料的题在 notes 中写明缺哪类证据。未覆盖的 answer_mode 或 fact kind 记 `unknown`，不默认给分。

## 答卷

Schema：`rd72-question-answer-1`。

```text
python -B -m tools.qa.rd72_question_check check --answers <sheet.json>
```

重复 `fact_id` 拒绝。数值只接受题库原文十进制或该事实显式 `display` 的同一数值，不四舍五入，不用 float 相等。`81.7220834` 既不是 q01 原文也不是 `81.722083`。区间必须同时有 `low`、`high`、`relation`；仅 `value: null` 不足。事实必须由所引材料支持：`E-111-IDENTITY` 不能单独支撑瓦数或预算。q08 的静态索引与重放、q09 的预算、q17 的错误主张与正解分开核对。

`kind` 为 `label_set` 且取值是 JSON 字符串数组时，按集合比较，不按位置。每个元素必须是原精确字符串：不折叠大小写，不去空白，不把数字、布尔、空值或其他类型转成字符串。没有重复、没有多报、没有少报时，任意排列都与原集合相同。答案里的重复字符串是多报，不能先去重再判通过。空数组、`null`、缺值、类型错误、少元素、额外元素，以及禁用标签填错，仍按原来的缺项、矛盾或结构规则拒绝。`missing_artifact` 和其他非 `label_set` 列表仍是有序序列，顺序不同就是不一致。集合比较不放宽证据引用、角色、单位、原题摘要和数字精度。

布尔、非有限数、过深嵌套、`10**309` 一类超界整数返回受控错误，不打印回溯或本机路径。错误信息不回显本机文件名、未知键或未知题号。

命令行语法错误（未知命令/选项、缺参数、额外参数）退出 `2`，stdout 为 `{"ok": false, "error": "invalid_arguments", "hint": "..."}`，stderr 为空。`hint` 仅包含固定帮助命令与参数用法，不回显传入文本。顶层及两个子命令的 `--help` 正常退出 `0`；输入数据诊断沿用既有 JSON 错误。

退出码：`0` 固定题集全部 supported；`1` 结构错误、矛盾、未知题或部分提交；`2` 命令行语法错误、题库读入失败/超限或题集摘要不符；`3` supported 为 0 的不足（含全拒答）。

**超限分工：** 题库（`--fixture`）超 512 KiB 或摘要不符 → 退出 `2`。答卷（`--answers`）超 262144 字节 → 退出 `1`。答卷路径不可读 → 退出 `2`（`cannot_read_input`）。

仅有题卡、需用中性槽位 `slot-N` 或公开语义定位再交给本检查器时，见可选 [SUBMISSION.md](SUBMISSION.md)（`rd72_question_submission` 只做元数据转换，不改本评分器）。
