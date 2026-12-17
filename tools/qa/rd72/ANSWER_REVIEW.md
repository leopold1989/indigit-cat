# RD72 指定工况的完整回答审阅（C16 / #174）

本入口落实 REQ-039.4、.8、.10 的离线回答范围校验。工程师提供原研究和工况，
回答者仅填写 #166 请求 `answer_template` 的三个 `value`，随后运行：

```powershell
C:/Python312/python.exe -B -m tools.qa.rd72_answer_review --study STUDY_DIR --scenario-id v60_rr10 --answer filled-answer.json
```

`--answer` 是文件路径，不接受内联 JSON 或 `@FILE`。先复用请求的既有读取器和投影检查
研究及工况可出题，再从文件单次读取至多 16385 字节，以原有
`parse_answer_bytes` 校验至多 16384 字节的 UTF-8 JSON。重复对象键、重复断言 ID、
NaN/Inf、超数值范围、空白、空模板及未知字段均拒绝。BOM、UTF-16 和无效 UTF-8
不接受。编码、数字与结构校验仍由 #149 解析器负责。

两项身份必须与请求一致；三条断言的唯一 ID、type、scenario_id、candidate_id 以及
全部非 value 字段必须恰好对应模板，顺序不敏感。不允许同义重复、更换 ID、
漏答、多答、完整回答其他有效工况，或附带其他工况的正确答案。
对同一受限字节再检查原始 JSON 结构，避免解析器规范化隐藏额外字段；不会再读文件。
显式 `display_decimals` 也拒绝，瓦数必须保留请求所述 binary64 运算顺序及可往返表示，
不能依靠舍入掩盖差异或改变优胜者。没有新增评分或瓦数计算逻辑。

范围通过后才调用原 `rd72_answer_check` 的内部判定函数。请求身份先约束答卷，原 checker
再约束同次读取的 study/index，最终返回的两身份还须与请求一致。只有三项全部
`supported` 才退出 0。#166 请求及原通用 checker 保持原用法；通用 checker 可以
核对单条断言及显示精度，本入口用于要求完整作答的调用方。

### 同次复用已核验输入（C17 / #192）

每次 review 仅调用一次 `read_evidence`，完整执行既有定义、计划、执行、原生记录、
封存索引及 replay 账本/收据校验，再从同一份内部 summary/archive 纯投影出请求和 brief。
brief 仍经过原 JSON 数值编码、有界 UTF-8 检查和 `parse_float=Decimal`，随后使用原
`check_assertion` 逐条判定。没有接收外部 brief/summary 的命令选项、跨调用缓存或第二套判定。
`make_request(study, scenario_id)`、`evaluate(study, answer)` 和 `print_road_load_brief`
仍各自重新读取本地档案，保留原公开协议。

为覆盖答卷读取和判定期间的文件漂移，review 在读取校验输入之前、返回判定之后，
按定义冻结的总磁盘字节预算检查全树目录/文件集合、大小和原始字节 SHA-256；文件以
至多 1 MiB 的分块读取。原有路径、链接/重解析、条目数与文件数限制继续适用。
CSV/manifest、元数据、封存索引、replay 文件和其他研究内文件的增删或字节变化均拒绝，
不发布判定；不以 size/mtime 相同代替字节校验。所有旧读取器的内部前后检查仍保留。
所选答卷位于树内普通独立位置时，仅由原有界答卷读取负责其字节身份，不额外打开它
计算研究摘要；按规范化完整绝对路径比较，Windows 大小写等价，不按 basename 排除。
固定根元数据及 `cases/`、`indexes/`、`replays/` 内的文件始终保留证据摘要检查，
不能把必需证据路径选作答卷来绕过保护；无可配置排除列表。树集合/大小改变仍拒绝。
这些内容身份检查不能阻止并发写入后恢复相同字节，仍要求调用方保证档案只读。

## 输出和退出码

成功及内容判定在 stdout 输出一行 `rd72-answer-review-1` JSON，stderr 为空。
包含工况、study/index 身份、提交原始字节 SHA-256、执行文件 SHA-256，以及三角色
case ID、CSV/manifest SHA-256、第零行引用。每项仅给固定模板 ID 和原 checker
verdict，不提供更正值、用户输入值、理由自由文本或模型分数。

参数、结构、身份、范围和证据读取拒绝时 stdout 为空，stderr 为固定 JSON：

```json
{"schema":"rd72-answer-review-1","status":"rejected","error":{"classification":"scope_mismatch"}}
```

| 退出码 | status / classification | 含义 |
|---:|---|---|
| 0 | `supported` | 三项全部 supported |
| 1 | `content_mismatch` | 至少一项内容与证据矛盾 |
| 1 | `output_io` | 输出 I/O 或编码失败；双流均失败时可能无诊断 |
| 2 | `invalid_arguments` | 参数缺失、未知或缩写 |
| 2 | `answer_io` | 答卷文件不可读 |
| 2 | `invalid_structure` | 原解析器拒绝编码、大小、JSON、字段、数字或空模板 |
| 2 | `output_budget` | 写入前输出超过上限 |
| 3 | `identity_mismatch` | 答卷或判定使用的身份与原请求不一致 |
| 4 | `invalid_scenario` | 工况格式不合法或不存在 |
| 4 | `scope_mismatch` | 未严格填写指定模板，含显式 display_decimals |
| 5 | `invalid_evidence` | 档案不可读、损坏或校验失败 |
| 5 | `insufficient_evidence` | 请求缺角色/不完整/不适用，或原 checker 无足够证据 |

输出含换行至多 16384 字节，固定键排序、ASCII 转义、禁止非有限数字，适用于
`PYTHONIOENCODING=ascii:strict`。不回显宿主路径或用户自由文本。`--help` 为
argparse 帮助文本、退出 0。输出故障时丢弃可能已写入的前缀，始终先检查退出码。

## 验证与限制

```powershell
$env:RD72_REVIEW_REAL_STUDY = 'READ_ONLY_117_STUDY'
$env:RD72_REVIEW_EVIDENCE = 'NEW_PRIVATE_EVIDENCE_DIR'
C:/Python312/python.exe -B -m unittest tests.design_study.test_rd72_answer_review -v
C:/Python312/python.exe -B -m unittest tests.design_study.test_rd72_answer_request tests.design_study.test_rd72_answer_check -v
C:/Python312/python.exe -B -m unittest tests.design_study.test_rd72_review_snapshot tests.design_study.test_road_load_brief tests.design_study.test_rd72_brief_contract -v
```

测试复用既有合成夹具（mock 原生进程），真实子进程调用 Python 请求、通用 checker
和严格审阅入口；真实档案需显式选择，否则该项 skip。测试仅从请求证据计算三个值，
检查四工况与旧接口曾通过的漏答/换题反例，并比较真实档案前后目录和文件 SHA-256。
设置证据目录时保留各测试独占夹具、答卷、argv、退出码和 stdout/stderr 原件；
否则使用临时目录。测试不为 Python 子进程设置超时。
快照回归另检查每次调用仅读取一份受检输入、下一调用重新发现损坏，以及真实修改
CSV（同大小并恢复 mtime）、定义身份、manifest、封存索引和 replay 树时拒绝发布。
旧身份漂移 mock 随读取点改为内部投影/判定点；身份错配断言保留，并增加上述文件反例。

实现没有子进程、网络、求解、重放、封存、研究写入或替答动作；科学状态保持
`unvalidated`。身份是内容哈希，非签名。身份连续检查不代替对抗并发恶意写入的
文件系统快照或锁；调用方应保证审阅期间档案只读。通过仅表示指定工况的三项
工程断言与校验档案一致，不证明实车精度、模型成绩或独立科学验收。
