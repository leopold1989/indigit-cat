# RD72 四个单工况请求的一次核读

给已经持有本机只读研究的操作者一个纯函数。唯一输入是受信本地研究目录。它只服务 #111 冻结 pilot，研究身份必须是

`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`

四个工况按冻结比较组的顺序返回，每份仍是现行单工况入口的一行 JSON：

1. `v60_rr10`
2. `v60_rr12`
3. `v100_rr10`
4. `v100_rr12`

```text
python -B -c "from pathlib import Path; from tools.qa.rd72_request_set import request_set; request_set(Path('STUDY_DIR'))"
```

没有命令行旗标，不写文件，不缓存，不联网，不派生子进程，不调用求解器。返回值是四份分开的 `bytes`，不是一份多工况请求，也不会被拼进提示词、发送、填写或评分。`scientific_validation` 仍是 `unvalidated`。#117 的真实归档和模型答卷不在这里读取。

## 与单工况入口的关系

每一份使用同一次 `read_evidence` 得到的摘要和档案，再调用 `_request_from_evidence` 与 `_emit`。序列化与单工况入口相同：键排序、`,` 和 `:` 分隔、禁止 NaN/Inf、ASCII 转义，末尾一个 LF（`\n`，字节 `0A`）。函数把 `StringIO` 里的这段文本编成 ASCII `bytes`。`StringIO` 不改写换行。结果也不是宿主文本模式打开文件时可能产生的换行。

在 Linux 上 `os.linesep` 是 `\n`，所以文本模式写出的同一逻辑行与上述字节相同。这不表示两种换行都被接受。`\r\n` 和单独的 `\r` 都与返回字节不同；比较时不能 `strip`，也不能把换行折叠后当作相等。Windows 文本模式会把 `\n` 译成 `\r\n`，那是写宿主文本流时的另一层行为，本函数不写这种流。Windows 3.12.6 上的实机复核另收。

单份沿用 16384 字节上限。四份合计不超过 65536 字节。任一上限失败都不会返回另外三份。空模板、身份、原始记录、单位和限制字段保持单工况入口的原样，三个 `value` 仍是 `null`。

只准备一个工况时仍走原来的 `make_request`。那条路径没有这组前后字节戳，也不读取另外三个工况的请求体。

## 一次受检读取和新鲜度

同一次调用只调用一次 `read_evidence`。四个工况共用这次读到的摘要和档案。实现不把单工况入口调用四次，也不另开进程去准备它们。

投影包在 `rd72_request_evidence._snapshot_evidence` 里。它复用 review 已有的目录树扫描和原始字节戳，覆盖元数据（定义、计划、执行、构建收据）、CSV、manifest、封存索引、replay 树成员和文件原始字节。这里没有独立的答卷路径，因此不豁免任何文件，也不传入虚构路径。review 对调用者自己的独立答卷文件的既有豁免保持不变；受控证据路径仍然不能靠答卷路径跳过字节检查。

戳只放在这一次调用的栈上。下一次调用重新扫描、重新哈希、重新 `read_evidence`。前后两次戳一致，只说明后戳时树和原始字节与前戳相同。它不能证明两次戳之间没有发生过改写又复原。投影中途抛出时，沿用原来的 context manager：尾戳不再执行，调用仍然失败，并且不返回已投影的前几份。

## 拒绝

表面异常是 `RequestSetError`，`classification` 和异常文本只有下列固定类别，不包含路径、原始行或调用者传入的文本。`RuntimeError` 和 `SystemExit` 继续抛出。

| classification | 何时 |
|---|---|
| `identity_mismatch` | 受检摘要里的 `study_identity` 不是上面的冻结身份 |
| `unknown` | 出现四个冻结工况以外的工况 ID |
| `duplicate` | 工况与角色，或节省量行，出现重复 |
| `extra` | 冻结工况上出现三角色以外的角色，或节省量行的角色不是 `lighter` / `lower_drag` |
| `incomplete` | 缺少某个冻结工况、角色、比较或节省量行 |
| `output_budget` | 单份超过 16384 字节，或四份合计超过 65536 字节 |
| `invalid_evidence` | 路径、读取、索引、档案或首尾字节戳失败 |
| 单工况入口原有类别 | `unknown_scenario`、`missing_role`、`incomplete_execution`、`incomplete_record`、`incomplete_study`、`inapplicable_initial_sample`、`incomparable_roles` |

身份只从受检摘要读取。函数不接受调用者另行传入的身份、brief 或工况列表。

## 验证

仓库内的合成研究由冻结 `tools/qa/rd72/pilot.json` 经既有 mock 进程生成，不读取私人归档。直接专项：

```text
python -B -m unittest tests.design_study.test_rd72_request_set tests.design_study.test_rd72_answer_request tests.design_study.test_rd72_review_snapshot tests.design_study.test_rd72_answer_review -v
```

未插桩的耗时只作为同一次证据里的两个独立样本记录，不用单次差值承诺加速。#111 的唯一输入仍先 `validate` 再 `plan`。科学状态保持 `unvalidated`。
