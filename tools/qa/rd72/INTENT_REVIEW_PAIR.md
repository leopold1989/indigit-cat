# 同一次提案的审查 JSON 与页面字节

操作者在本机调用 `tools.qa.rd72_design_intent.review_pair(pilot, raw)`。`pilot` 是受信的 `Path`，`raw` 是一份尚未解析的意图 bytes。成功时返回两个不可变 bytes：`--include-screen` 原有的完整 JSON，以及这份 screen 的 UTF-8 HTML。函数不接收现成的 review、screen、HTML 或已经解析的对象，也不新增命令、文件、保存器或模型字段。

一次调用只保留一份源快照、一次 `propose`、一份 screen。原始意图最多 4096 字节，四字段、配对和 JSON 输出上界都沿用原入口。只取 JSON 的原命令不调用 `render_html`。失败时不返回半份结果：意图不合格是 `_Intent`，提案、错位或渲染被拒绝是 `ValueError("rejected_proposal")`，JSON 超过 16384 字节是 `OSError("bounded output")`。这三类异常不带路径或原始意图。投影中的非预期故障继续把原异常交给进程内调用方，`RuntimeError`（含子类）和 `SystemExit` 都在其中。嵌入调用不能把中止收成提案拒绝。`scientific_validation` 保持 `unvalidated`。

## 失败类别

下面几类都能稳定处理。编程故障的适用对象只是进程内的 `review_pair`，以及本机 `_project` 抛出的非预期异常。真实输入和故障注入是两条路径。

| 类别 | 来源 | 受信函数 |
| --- | --- | --- |
| 意图不合格 | 调用方交给函数的真实 bytes | `_Intent`。空、超长、BOM、错字段、布尔和重复键在 `propose` 之前停下 |
| 可预期的提案拒绝 | 真实目标，或明确的 `StudyError` | `ValueError("rejected_proposal")`。错位 screen、渲染拒绝、不可序列化的输出也归这一类 |
| 输出上界 | 同一份 screen JSON | `OSError("bounded output")`。超过 16384 字节 |
| 投影编程故障 | 本机 `_project` 的非预期异常，含 `RuntimeError` | 原异常继续抛出，不改写成 `rejected_proposal`，不返回 JSON 或 HTML |
| 意外中止 | 本机 `_project` 的 `SystemExit` | 原中止继续抛出。它是中止，嵌入调用看不到业务拒绝 |
| 与既有拒绝入口重叠 | 本机 `_project` 的 `ValueError`、`KeyError` 或 `TypeError` | 投影边界不按这些类型另作放行。`ValueError` 与错位或渲染拒绝共用已有入口，`KeyError` 与缺字段共用已有入口，`TypeError` 与不可编码共用已有入口，结果都是 `ValueError("rejected_proposal")`。`StudyError` 仍先按业务错误进入同一拒绝 |

故障注入是测试在本机替换 `_project`。意图的四个字段不能请求这个替换，也不能由此授权模型、放宽目标或取得执行权限。原异常只说明这次本机投影没有返回，不说明意图字节发起了运行。真实的非法字节、无变化或越界目标仍只产生上表的拒绝。

主动命令行保持原合同。同一次投影上的非预期故障，包括 `RuntimeError` 和 `SystemExit`，仍是退出码 2，stderr 只有固定的 `rejected_proposal` 一行。该行不包含异常对象、堆栈、绝对路径或原始意图。命令行不把中止码另作一种成功或另一套错误对象交出去。

## 操作者自己的内存索引

同一次成功结果只记一条。先算三个 SHA-256，并且放在同一条里：

| 字段 | 来源 |
| --- | --- |
| `raw_sha256` | 原始意图 bytes |
| `review_sha256` | 返回的 JSON bytes |
| `html_sha256` | 返回的 HTML bytes |

再打开这份 JSON，而不是另拿一份 review。`review.intent_sha256` 必须等于 `raw_sha256`。`review.original.study_identity` 与 `screen.original_study_identity` 是改前研究身份。`review.study_identity` 与 `screen.proposal_study_identity` 是改后身份，且与改前不同。两边的 `source_sha256` 必须相同。少了 raw、JSON、HTML 或上述任一字段，或者两边不一致，就停下，不留半条。

同一绝对目标可以对应不同的原始请求。空白或键序一变，`raw_sha256` 和 JSON 里的 `intent_sha256` 就变，提案身份和 HTML 字节可以不变。因此 HTML 同字节不能反推是哪一份原始意图。只用 `html_sha256` 找到多于一条原始请求时停下，不要并成一次请求。

这三个哈希只说明该条记录里的三份字节彼此对应。它们不证明来源，不能证明字节来自 `review_pair`、这台机器或这份 pilot。本页不定义落盘格式，也不新增持久化协议。

## 内存例

下面两条都是质量目标 1540 kg，只存在于内存中。紧凑的一条是这 82 个字节：

```text
{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}
```

另一条把键序改成 unit、target、parameter、schema：左括号后换行，每个键缩进两个空格，冒号后有一个空格，右括号单独成行，对象末尾再加一个 LF。两条的改前身份都是 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`，改后身份都是 `1dd031d7d35fe8a56a118facd26a76c85eeb21fb25c4073b7e95d08c433df334`，源字节摘要都是 `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`。

| 记录 | raw_sha256 / intent_sha256 | review_sha256 | html_sha256 |
| --- | --- | --- | --- |
| 紧凑 | `d799a4bac1e603730f2dc483a34ffdbdaf91c8aa9bae163f6e21ba3dcadd2cd2` | `885f232db1bce8885b9fd55b40c0f4ff37246acea32acaf086814c21da6be76b` | `4640e8edd239437b1a7adec548707d95b97bab7f0f2805884856c9b2fafcc301` |
| 换行且换键序 | `d24c59bb6824b5ab9d80fa392a259ed9bd67cf2aa846acfd39b8b10764d64d2c` | `206881fa79ff96eb2afacc47cb5072214771d67f525e82ded13f384583669571` | `4640e8edd239437b1a7adec548707d95b97bab7f0f2805884856c9b2fafcc301` |

`html_sha256` 相同，两条原始请求不同。只拿页面摘要无法选定其中一条，应停下。把紧凑请求的 raw 配上换键序那条 JSON 时，`intent_sha256` 对不上，同样停下。
