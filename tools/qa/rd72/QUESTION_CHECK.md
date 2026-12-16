# RD72 题卡导出与结构化核对（G19）

离线导出 #130 固定 18 题的作答题卡，并按唯一 ID 核对结构化答卷。不调用模型，不做自由文本裁判，不访问网络或子进程。科学状态保持 `unvalidated`。`model_scoring` 恒为 `NOT_RUN`。自检答卷只在测试进程内临时构造，不是模型分数，仓库不保存满分答卷。

仓库同时保存该题集的参考答案。离线导出**不是**保密或盲测证明。

The repository also stores reference answers for this fixed set. This offline export is not a confidentiality or blind-test proof.

题集 SHA-256：`c753af4ca00352084f5708acaf38561b8afb07eaff6698894ce002fd1fca3de6`

研究身份：`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`

## 导出

```text
python -B -m tools.qa.rd72_question_check export
```

stdout 为 `rd72-question-card-export-1`。每张题卡只有 `id`、`question`、`materials`。材料只保留 `ref_id`、`kind`、`commit`、`path`、`locator`、`value`（研究身份或定位），去掉注释。题干里已经写出的条件原样保留。不输出答案字段、正反标签、禁止推断、事实值、对照题关系或评分规则。

## 答卷

schema：`rd72-question-answer-1`。`mode` 必须等于该题的 `answer_mode`。`evidence` 是该题 `ref_id` 列表，空列表表示缺证据。`inferences` 只接受标识符；出现该题禁止推断标识则判矛盾。事实按 `fact_id` 对齐，并带上该事实已有的值、单位、上下界、关系、候选、工况、字段、速度标签或 `requires`。不要写 `kind`、`display` 或自由文本段落。

```text
python -B -m tools.qa.rd72_question_check score --answer '<json>'
python -B -m tools.qa.rd72_question_check score --answer @sheet.json
```

```json
{
  "schema": "rd72-question-answer-1",
  "study_identity": "<64 lowercase hex>",
  "answers": [
    {
      "id": "rd72-g9-q01",
      "mode": "<answer_mode>",
      "evidence": ["E-..."],
      "inferences": [],
      "facts": [
        {"fact_id": "F-...", "value": "<source literal or documented display>", "unit": "W"}
      ]
    }
  ]
}
```

## 核对规则

- 逐题报告应答方式、事实、数值/单位、证据是否属于该题、缺答、矛盾和禁止外推。
- 数值先与来源字面量做精确十进制相等；若该事实有 `display`，也接受不少于该显示位数且数值等于显示值的普通十进制写法。不四舍五入到显示位，不设物理容差。没有 `display` 的事实不借用其他题的显示位数。
- 只复述题号、`fact_id`、`kind` 或题干不能通过。缺证据在结果里为 `missing`，不会被当成通过。
- 证据 `ref_id` 必须属于该题。合成缺证据题不能引用其他题的事实或瓦数；这类失败带 `synthetic_borrow`。
- 未实现的 `kind` 或 `answer_mode` 记 `unknown`，即使文本相同也不给分。
- 答卷顺序不影响结果。输出不含本机路径。

## 退出码

| 码 | 含义 |
|---:|---|
| 0 | 固定题集每一题均为 `supported` |
| 1 | 出现 `contradicted`、`missing` 或 `unknown` |
| 2 | 输入、编码、题集摘要或参数错误；JSON 只写 stderr |

缺题、错值、错单位、错候选、外源证据、混杂推断、把静检当成重放、预算数错误、错误科学宣称、不该拒答而拒答，都是退出码 1，不是模型分数。
