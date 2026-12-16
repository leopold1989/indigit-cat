# RD72 Question Check（#130 题集）

离线导出无答案题卡，并核对结构化答卷与证据引用。仓库内仍存有答案字段；导出**不是**盲测或保密证明。

## 题卡导出

```text
python -B -m tools.qa.rd72_question_check export-cards [--ids ID ...]
```

题卡仅含：`id`、`question`、最小 `evidence_refs`（`ref_id`/`kind`/`note`）。不含 polarity、labels、required_facts、forbidden_inferences、contrast、评分规则。

## 答卷核对

答卷 schema：`rd72-question-answer-1`。

```json
{
  "schema": "rd72-question-answer-1",
  "answers": [
    {
      "question_id": "rd72-g9-q01",
      "response_mode": "answered",
      "facts": [{"fact_id": "F-q01-choice", "kind": "choice", "value": "lower_drag", "unit": null}],
      "evidence_ref_ids": ["E-G1-SAVINGS"],
      "refusal": null
    }
  ]
}
```

```text
python -B -m tools.qa.rd72_question_check check --answers <sheet.json>
```

逐题按唯一 ID 对齐：应答方式、事实、单位、证据是否属于该题、缺答、矛盾、禁止外推。数值按来源精度或题内 `display` 位数精确核对，无物理容差。未覆盖规则记 `unknown`，不默认给分。`model_score_claim` 恒为 `NOT_RUN`。

退出码：`0` 无矛盾；`1` 结构错误/矛盾/未知题；`2` 读入失败；`3` 全员不足。


## G26 integrity notes

- Soft modes (`refused` / `insufficient_info` / `rejected_inference`) with empty facts never score supported.
- Export cards strip answer-leaking notes; fixture SHA must match #130.
- Numeric claims must equal source exactly or the explicit display literal (no second rounding).
