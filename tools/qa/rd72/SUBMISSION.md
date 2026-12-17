# RD72 Question Submission（题卡侧答卷）

面向**只拿到公开题卡**的回答者：用中性槽位或题内公开语义定位事实，再转换给既有 `rd72_question_check` 评分。不新增评分器，不按答案值挑选可得分项，不补全缺失事实/单位/引用/应答方式，不做模糊匹配。

固定题集 SHA-256：`c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6`。`model_score_claim` 恒为 `NOT_RUN`。科学状态 `unvalidated`。

题卡导出与明文 `fact_id` 协议见 [QUESTION_CHECK.md](QUESTION_CHECK.md)。本格式可选；评分侧仍持有题库中的内部编号与判定键。

全局作答术语见 [ANSWER_TERMS.md](ANSWER_TERMS.md)。该页写明哪些只能确定拼法，哪些仍缺公开原件或精确字面量。空白槽位和工件目录见 [BLANK_SHEET.md](BLANK_SHEET.md#artifact-index)。

## 由引用找到原件

公开卡、版本化文件、公开回执、合成缺项、空白槽位、格式已知但原件不可得、词汇未公布，是不同的层。空白表里的 `ref_id` 只是名字。在含 `tools` 的源码根执行：

```text
python -B -m tools.qa.rd72_question_check export-cards
```

成功：退出码 `0`，stderr 为空，stdout 是一个 JSON 对象，`ok` 为 true，`count` 等于 `cards` 的张数。每张卡只有 `id`、`question`、`evidence_refs`、`notice`。引用上只有实际导出的 `ref_id`、`kind`、`commit`、`path`、`locator`。这是公开卡。退出码 `0` 不表示工件已核实，也不是盲测或模型评分。

失败：退出码不是 `0`，或 `ok` 不是 true。停在这一层。不要打开题库、评分器、已有答卷或内部映射去补地址，也不要把 stderr、参数或本机绝对路径写进答卷。语法错误、题库读入失败、超过 512 KiB，以及与上文固定题集摘要不符，都退出 `2`。那份摘要不是答卷界限：答卷超过 262144 字节退出 `1`。研究身份也不是这份额集摘要。

然后只看这一条引用上实际出现的字段，按顺序命中就停，不要用下一层回填。空白槽位不写 `value`。材料不够时用 `insufficient_info`，事实为空。空白 `refused` 不是证据。

1. `locator` 以 `synthetic://` 开头：合成缺项。不要把这段文字当相对路径打开，不要换成工件目录里的标识，也不要改用同条引用上的其他字段回填。停，槽位留空。
2. `commit` 为 40 位且 `path` 是不含 `..` 的仓库相对路径：版本化文件。执行 `git cat-file blob <commit>:<path>`。退出码 `0` 时 stdout 才是指定版本原件；否则停，槽位留空。工作区同路径文件必须与这份 stdout 逐字节相同，不同就不要改用工作区文件。不要改写路径，不要使用绝对路径。
3. `locator` 以 `https://` 或 `http://` 开头：公开回执。读到正文才算这一层在手。链接写在卡上不算已核实。读不到就停，槽位留空。
4. 没有以上地址，或 `commit` 与 `path` 不成对：公开卡没有给出地址。`kind` 不是路径。停，槽位留空。

原件已经读到时仍可能不能填。[ANSWER_TERMS.md](ANSWER_TERMS.md) 写出的生成格式，若原件没有印出对应字符，是格式已知但原件不可得，槽位留空。该页写明机器词汇未公布的，不要把散文压成新词，槽位留空。标识只来自 [BLANK_SHEET.md](BLANK_SHEET.md#artifact-index)，不来自定位符或仓库路径。

## 回答者可见信息

- 题卡：`id`、`question`、公开 `evidence_refs`（`ref_id` / `kind` / commit / 相对路径 / locator）
- 本说明：字段类型、SI 单位、精确十进制与区间写法、`response_mode` 枚举

回答者**不需要**阅读含答案的题库，也不应依赖内部 `F-…` 编号、golden 值、polarity、是否反例、正确方向、题库 note 或完整评分键。

## Schema

`rd72-question-submission-1`（推荐）或把既有 `rd72-question-answer-1` 里的 `fact_id` 换成 `slot-1`、`slot-2`、…

```text
python -B -m tools.qa.rd72_question_submission convert --sheet <submission.json> [--out answers.json]
python -B -m tools.qa.rd72_question_submission check --sheet <submission.json>
```

`convert` 只做元数据映射。成功时 **stdout 就是一份可直接交给** `rd72_question_check check --answers` **的** `rd72-question-answer-1`（仅 `schema` / `answers`，不含 `ok`、提示键或其它顶层包装）。可选 `--out` 与 stdout **语义相同**，且只能在**尚不存在**的路径上独占创建（`O_CREAT|O_EXCL`）；同一路径、别名、软/硬链接或任何已有占位文件一律受控失败（`output_exists`），不会截断输入，也不会留下看似有效的半成品覆写。不要对已有答卷或哨兵文件使用 `--out`。`check` = 转换后调用既有 `score_sheet`（同一判定与退出码语义）；转换不替用户补全答案。
### 槽位（中性编号）

每题按固定题集中该题 `required_facts` 的稳定顺序：

| 槽位 | 含义 |
|---|---|
| `slot-1` | 第 1 个必填声明 |
| `slot-N` | 第 N 个必填声明 |

在 submission schema 里用字段 `slot`；或在 answer schema 里把 `fact_id` 写成 `slot-N`。转换端把槽位换成内部 `fact_id`，**原样保留**你填写的 `kind` / 数值 / 单位 / 属性 / 引用。

**显式槽位必须规范：** 仅 ASCII `slot-` + 无前导零的正整数（长度有界）。拼错、空、零、负号、前导零、非 ASCII 数字、超长、类型不符或超出本题槽位数 → 受控失败，**不会**再按 `kind` 等语义去猜。

`slot` 与 `fact_id` 是否出现，只看原始对象里**有没有这个键**。JSON `null`、空字符串、纯空白、布尔、数字、数组或对象都算写了该字段，不能先按真值或类型洗掉再当成没写。两个键只要同时出现（包括任一为 null 或空文本）就拒绝。单独给出的空值、空白、前后缀、非 ASCII 数字或混合数字同样拒绝，不会被改写成合法 `slot-N` 或内部 `fact_id`。只有这两个键都不存在时，才允许按已公开元数据做唯一语义匹配；同一题多种写法映到同一事实会拒绝。

### 公开语义定位

当不使用槽位时，可用你声明的 `kind` 以及题内公开属性 `candidate`、`scenario`、`field`、`speed_label`、`role` 唯一定位。转换端**从不**用 `value` / `display` / `low` / `high` / `relation` 去匹配或改写。无法唯一映射时返回受控错误（含题号与槽位/kind），不会宣称 supported。

同题多个同 kind 且无区分属性时，必须用槽位，不能靠猜内部编号。

## 填写约定

| 项目 | 要求 |
|---|---|
| `response_mode` | `answered` / `rejected_inference` / `insufficient_info` / `refused`。由回答者根据题意选择；转换端不填入题库 `answer_mode`。空白 `refused` 不是证据。 |
| `evidence_ref_ids` | 只用题卡上的 `ref_id`。 |
| 数值 | 精确十进制字符串或 JSON 数字原样；不四舍五入；不用 float 相等。单位用 SI（功率 `W`，无量纲 `1` 等）。 |
| 区间 | 同时给 `low`、`high`、`relation`；仅 `value: null` 不足。 |
| 列表 | 如标签集合，用 JSON 数组，元素为字符串。 |

示例（结构示意，非满分答案）：

```json
{
  "schema": "rd72-question-submission-1",
  "answers": [
    {
      "question_id": "rd72-g9-q01",
      "response_mode": "answered",
      "facts": [
        {"slot": "slot-1", "kind": "choice", "value": "…", "unit": null},
        {"slot": "slot-2", "kind": "saving", "candidate": "lighter", "scenario": "v60_rr10", "value": "…", "unit": "W"}
      ],
      "evidence_ref_ids": ["E-G1-SAVINGS"]
    }
  ]
}
```

## 退出码与超限

与题卡检查一致的评分退出码：`0` 全部 supported；`1` 结构/映射/矛盾/部分；`3` supported 为 0。命令行语法错误退出 `2`。

**超限分工（避免与 QUESTION_CHECK 混淆）：**

| 输入 | 上限 | 超限退出 |
|---|---|---|
| 题库 / `--fixture` | 512 KiB（先读上限+1 字节） | **2**（摘要不符同为 2） |
| 答卷 / `--sheet` | 262144 字节 | **1** |
| 答卷路径不可读 | — | **2**（`cannot_read_input`） |

受限 stdout 编码（GBK/ASCII 等）下整份 JSON 使用 `\uXXXX` 转义，不截断、不换替换字符。

## 留在评分侧的信息

内部 `fact_id`、`required_facts` 期望值、`answer_mode`、`polarity`、`forbidden_inferences`、证据 note、正确性标签与完整评分键仍只在题库/评分侧。转换成功不表示模型实测得分。
