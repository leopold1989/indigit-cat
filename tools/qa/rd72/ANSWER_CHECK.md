# RD72-G14 结构化回答核对

离线核对少量版本化断言。证据只来自本进程调用的只读入口
`tools.design_study.road_load_brief.print_road_load_brief`
（[#124](https://github.com/leopold1989/indigit-cat/commit/35e6a8530534ecdb0b90705a1e19c706d95425a4)，
树 `a74d3d96b5eb149d09f6251ef7d151e7e115cba1`）。回答里自带的简报、路径、命令和表达式都不会被执行或采信。

```text
python -B -m tools.qa.rd72_answer_check --study <已有研究目录> --answer <有限 JSON>
python -B -m tools.qa.rd72_answer_check --study <已有研究目录> --answer @answer.json
```

回答模式 `rd72-answer-check-1`。结果模式 `rd72-answer-check-result-1`。
`study_identity` 与 `index_sha256` 必须与刚取到的简报一致，否则退出 2，不产生判定。

## 断言

| type | 必填 | 含义 |
|---|---|---|
| `preferred` | `scenario_id`, `value` | 该工况未舍入优先选择：`lighter`、`lower_drag`、`tie`、`unknown` |
| `saving_W` | `scenario_id`, `candidate_id`, `value` | 候选相对同工况基准的初始阻力功率节省量，单位 W。`candidate_id` 仅为 `lighter` 或 `lower_drag`。`value` 可为 JSON `null` |
| `index_numerical_reproduction` | `value` | 静态索引状态，不读取重放回执 |
| `replay_receipt_state` | `value` | 单张回执的 `state`。多张回执时必须给出 `receipt_index` 或 `receipt_sha256` |

可选 `unit` 只能是 `W`。可选 `display_decimals` 为 0 到 12 的整数。未知字段、未知类型、重复键、布尔冒充数值、非有限数、过长输入和身份不符都拒绝。

每条结果含 `verdict`（`supported`、`contradicted` 或 `insufficient`）、`scenario_id`、`assertion_id`、`fields`、`cases`、`receipts` 和 `reason`。科学状态原样转述，保持 `unvalidated`。不推断燃油、电耗、续航或实车验证。工况不在简报中时拒绝外推。并列只有声称 `tie` 才可支持；未知、缺失和部分重放不能把赢家、瓦数或 `reproduced` 说成支持。

## 显示舍入

只在 `saving_W` 带 `display_decimals` 时比较显示值。精度就是该整数所给的小数位数。未舍入证据先用 `json.dumps` 得到往返十进制，再按 `decimal.ROUND_HALF_EVEN` 量化到这些位，用定点数比较，不用科学计数，也不加相对或绝对容差。结果里的 `refs.saving_W_display` 是量化后的定点文本，`refs.saving_W_unrounded` 仍是未舍入值。优先选择只看简报里的未舍入 `preferred`。显示值相同不能把优胜者改成并列。

## 退出码

| 码 | 含义 |
|---:|---|
| 0 | 每条都是 `supported` |
| 1 | 至少一条 `contradicted` 或 `insufficient` |
| 2 | 输入、身份或证据读取错误。stdout 为空，stderr 为 JSON `error` |

stdout 和 stderr 不写本机绝对路径。

## 可支持例

合成夹具工况 `s10-10` 的未舍入选择是 `lighter`，静态索引是 `not_checked`。与简报中的 `study_identity`、`index_sha256` 和 `savings_W.lighter` 一致时全部支持，退出 0：

```json
{
  "schema": "rd72-answer-check-1",
  "study_identity": "<brief.study_identity>",
  "index_sha256": "<brief.index_sha256>",
  "assertions": [
    {"id": "p", "type": "preferred", "scenario_id": "s10-10", "value": "lighter"},
    {"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter", "unit": "W", "value": 20.0},
    {"id": "i", "type": "index_numerical_reproduction", "value": "not_checked"}
  ]
}
```

`tests/design_study/test_rd72_answer_check.py` 的 `test_supported_choice_watts_and_static_index` 用临时研究复现该结果。

## 反例

错单位在读证据前拒绝，退出 2：

```json
{"id": "s", "type": "saving_W", "scenario_id": "s10-10", "candidate_id": "lighter", "unit": "kW", "value": 20.0}
```

错工况 `v200_rr20` 的节省量断言为 `insufficient`（不外推），退出 1。无重放回执时声称 `reproduced` 同样是 `insufficient`。`s20-10` 两项节省量在 3 位小数下都显示为 `20.000`，但未舍入优先选择仍是 `lower_drag`；把优先选择说成 `tie` 为 `contradicted`。
