# RD72 四个单工况请求的一次核读

给已经持有本机只读研究的操作者一个纯函数。唯一输入是受信本地研究目录。它只服务 #111 冻结 pilot，研究身份必须是

`d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`

四个工况按冻结比较组的顺序返回，每份仍是现行单工况入口的一行 JSON：

1. `v60_rr10`
2. `v60_rr12`
3. `v100_rr10`
4. `v100_rr12`

函数只有返回值。下面这段在当前进程里调用一次 `request_set`，按上面的顺序保留四份原始 bytes，并在四份都齐备之后才写出安全摘要：工况、字节数、SHA-256。摘要覆盖该份原始 bytes，包括最后一个 LF（字节 `0A`）。Windows 默认文本 CLI 会把这个 LF 写成 CRLF，那个原生字节摘要不是同一个值。预期拒绝只留下稳定类别和非零进程码。

在含 `tools` 的源码根运行。已授权目录是唯一参数。下一围栏是标准输入上的程序，不要放进 `-c`，以免嵌套 shell 引号：

```text
python -B - STUDY_DIR
```

```python
import hashlib
import json
import sys
from pathlib import Path

from tools.qa.rd72_request_set import PILOT_SCENARIO_IDS, RequestSetError, request_set

if len(sys.argv) != 2 or sys.argv[1] == "":
    raise SystemExit(1)
study = Path(sys.argv[1])
try:
    delivered = request_set(study)
except RequestSetError as error:
    sys.stderr.write(error.classification + "\n")
    raise SystemExit(1)
order = PILOT_SCENARIO_IDS
if not (isinstance(delivered, tuple) and len(delivered) == len(order)):
    raise SystemExit(1)
rows = []
for scenario_id, blob in zip(order, delivered):
    if not isinstance(blob, bytes) or not blob.endswith(b"\n") or b"\r" in blob:
        raise SystemExit(1)
    try:
        payload = json.loads(blob.decode("ascii"))
    except (UnicodeError, json.JSONDecodeError):
        raise SystemExit(1)
    if payload.get("scenario_id") != scenario_id:
        raise SystemExit(1)
    digest = hashlib.sha256(blob).hexdigest()
    if digest == hashlib.sha256(blob[:-1] + b"\r\n").hexdigest():
        raise SystemExit(1)
    rows.append((scenario_id, len(blob), digest))
if len(rows) != 4:
    raise SystemExit(1)
for scenario_id, size, digest in rows:
    sys.stdout.write("%s %d %s\n" % (scenario_id, size, digest))
```

成功时进程码为 0，stdout 是四行摘要，stderr 为空。`delivered` 只活在这次进程里：下标 0 到 3 依次是上面四个工况，`delivered[i]` 仍是含末尾 LF 的原始 bytes。同一进程里用 `json.loads(delivered[i].decode("ascii"))` 看元数据键，不打印值。键包括 `schema`、`status`、`scenario_id`、`study_identity`、`index_sha256`、`scientific_validation`、`index_numerical_reproduction`、`execution`、`record_integrity_complete`、`cases`、`units`、`calculation`、`scope`、`answer_template`、`template_status`。`scientific_validation` 仍是 `unvalidated`。`cases` 下是 `baseline`、`lighter`、`lower_drag`。`answer_template` 里三个 `value` 仍是 `null`。这段只用标准库确认 `scenario_id` 与冻结顺序一致，不另做解析器。它不打印路径、异常链、原文、答案或数据文件内容，也不把四份拼成一条提示词。读到返回值并不允许自动外发、写盘或运行。

`RequestSetError` 的进程码是 1，stderr 只有 `classification` 和文本流换行。四份不齐备时同样是进程码 1，且不写摘要。`RuntimeError` 和 `SystemExit` 仍原样抛出。进程退出后返回值不会自动留档。这段只能在含 `tools` 的源码工作树里导入。可选安装组件 `design_study` 只复制 `tools/design_study`，不含 `tools.qa.rd72_request_set`。见 [QUICKSTART.md](QUICKSTART.md) 的「入口落在哪」和 [LOCAL_BUILD_GUIDE.md](../../../docs/LOCAL_BUILD_GUIDE.md#design-study)。

没有命令行旗标，不写文件，不缓存，不联网，不派生子进程，不调用求解器。上面的参数只把已授权目录交给这段示例，不是函数的新旗标。返回值是四份分开的 `bytes`，不是一份多工况请求，也不会被拼进提示词、发送、填写或评分。`scientific_validation` 仍是 `unvalidated`。#117 的真实归档和模型答卷不在这里读取。

## 与单工况入口的关系

每一份使用同一次 `read_evidence` 得到的摘要和档案，再调用 `_request_from_evidence` 与 `_emit`。序列化与单工况入口相同：键排序、`,` 和 `:` 分隔、禁止 NaN/Inf、ASCII 转义，末尾一个 LF（`\n`，字节 `0A`）。函数把 `StringIO` 里的这段文本编成 ASCII `bytes`。`StringIO` 不改写换行。结果也不是宿主文本模式打开文件时可能产生的换行。

在 Linux 上 `os.linesep` 是 `\n`，所以文本模式写出的同一逻辑行与上述字节相同。这不表示两种换行都被接受。`\r\n` 和单独的 `\r` 都与返回字节不同；比较时不能 `strip`，也不能把换行折叠后当作相等。Windows 文本模式会把 `\n` 译成 `\r\n`，那是写宿主文本流时的另一层行为，本函数不写这种流。核对摘要必须对返回的原始 bytes 计算，不能改用 Windows 默认文本 CLI、`>` 或 `Out-File` 得到的原生字节摘要。Windows 3.12.6 上的实机复核另收。

单份沿用 16384 字节上限。四份合计不超过 65536 字节。任一上限失败都不会返回另外三份。空模板、身份、原始记录、单位和限制字段保持单工况入口的原样，三个 `value` 仍是 `null`。

只准备一个工况时仍走原来的 `make_request`。页面是 [ANSWER_REQUEST.md](ANSWER_REQUEST.md)，模块是 `tools/qa/rd72_answer_request.py`。那条路径没有这组前后字节戳，也不读取另外三个工况的请求体。它适用于操作者已经点名的一个工况，成功时向 stdout 写一行，不替代上面的四份返回值。已有答卷要按该工况模板复核时走 [ANSWER_REVIEW.md](ANSWER_REVIEW.md)，模块是 `tools/qa/rd72_answer_review.py`。复核要求操作者持有的答卷文件严格对应该工况模板。`request_set` 不读取答卷，也不调用复核。

## 一次受检读取和新鲜度

同一次调用只调用一次 `read_evidence`。四个工况共用这次读到的摘要和档案。实现不把单工况入口调用四次，也不另开进程去准备它们。这一次受检读取在底层仍会多次打开被扫描的成员。那不是重放：`index_numerical_reproduction` 仍是静态索引状态，历史 replay 收据不会把它升级。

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
