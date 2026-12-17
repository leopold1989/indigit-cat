# 给 Grok Build 的 RD72 提交经验

## 提交前一分钟

- 核对基线、唯一写入范围和输入身份。逐文件查看 Git blob 与实际检出行尾，普通文档允许的整份 CRLF 转换和应用输出协议分别检查。
- 原始 stdout、stderr 用二进制捕获，连同退出码保存。文本 JSON 按平台合同检查，二进制 HTML 按原始字节检查，不先统一换行再验收。
- 在目标平台确认测试能导入、路径可用、示例原样复制有非空结果。替身通过与实机通过分别记录，不放宽执行策略。
- 对写入接口检查部分进展、零、None、异常、刷新及故障后复用。分别记录 main 返回值和进程最终退出码。
- 列出实际执行、失败和跳过项。给畸形诊断加反例，整份双流和精确字段都要匹配，不能凭一段关键词判通过。

本文供 Grok Build 编码和 Codex 交接使用。依据为已回读的 Windows 接收回执，以下按来源任务定位故障，不从修复任务推断原作者身份。同一故障的复验不重复计数，也不据此估算错误率。修复进入接收分支不表示已经合并 main。

## 1. Git blob 不等于检出字节

| 来源任务与故障 | Windows 发现与修正状态 |
|---|---|
| #250 的阈值测试在初始化前拒绝普通 CRLF 文档，132 个 CR 令整组未运行 | [#272 原现场](https://github.com/leopold1989/indigit-cat/issues/272#issuecomment-7786969962)。#274 修正后，[#292 复验](https://github.com/leopold1989/indigit-cat/issues/292#issuecomment-7788003963)阈值 10 项及相关专项通过 |
| #303 的 QUICKSTART 历史段检查直接拿 LF 摘要比较 CRLF 检出，14416 B 变为 14605 B，唯一差异是 189 个行尾 | [#319 原现场](https://github.com/leopold1989/indigit-cat/issues/319#issuecomment-7789636296)。#323 修正后，[#339 复验](https://github.com/leopold1989/indigit-cat/issues/339#issuecomment-7790539978)两份历史段签名及 9 类变造拒绝通过 |

最小动作是在源码根目录运行下面命令，再对需要冻结的具体文件检查原 blob 和检出内容。

```powershell
git ls-files --eol -- AGENTS.md
```

`i/lf w/crlf` 本身不能判失败。若合同允许普通文档整份行尾转换，应只接受由原 blob 推得的 LF 或 CRLF 两种完整形式，仍拒绝混合行尾和正文篡改。不要对原本已有 CRLF 的内容盲目再替换每个 LF。

## 2. 文本换行与原始二进制协议分开验

| 来源任务与故障 | Windows 发现与修正状态 |
|---|---|
| #287 的区间测试把 newline=None 和六种子进程文本输出写死为 LF，实际 CRLF 导致 7 个断言失败 | [#299 原现场](https://github.com/leopold1989/indigit-cat/issues/299#issuecomment-7788534139)。#304 修正后，[#319 复验](https://github.com/leopold1989/indigit-cat/issues/319#issuecomment-7789636296)原 7 项失败消除 |
| #317 的逆向目标测试拒绝真实提案命令的 CRLF 输出 | [#332 原现场](https://github.com/leopold1989/indigit-cat/issues/332#issuecomment-7790202925)。#337 修正后，[#351 复验](https://github.com/leopold1989/indigit-cat/issues/351#issuecomment-7791717281)相关平台失败恢复，15 个定向模块 181/181、零跳过 |

最小反例可在已核实的 Python 3.12.6 中运行，不调用产品或求解器。

```python
import io

raw = io.BytesIO()
text = io.TextIOWrapper(raw, encoding="utf-8", newline="\r\n")
text.write("ok\n")
text.flush()
assert raw.getvalue() == b"ok\r\n"
assert b"ok\n" != raw.getvalue()
```

这是文本包装器的转换示例，不是 Windows 实机验收。二进制输出的 LF 也不能一律改成 CRLF。[#339](https://github.com/leopold1989/indigit-cat/issues/339#issuecomment-7790539978)确认同次意图接口的二进制 JSON、HTML 在 Windows 仍与 API 原始字节相同并保留 LF。给每个接口单独固定完整双流、摘要和退出码。

## 3. 宿主专有假设会让测试根本没运行

| 来源任务与故障 | Windows 发现与修正状态 |
|---|---|
| #250、#258 联验树中的 screen_streams 使用 /proc/self/fd/1、2，Windows 出现 3 项错误 | [#272 原现场](https://github.com/leopold1989/indigit-cat/issues/272#issuecomment-7786969962)。#277 去除该依赖并保留严格写入检查，[#292 复验](https://github.com/leopold1989/indigit-cat/issues/292#issuecomment-7788003963)相关故障与恢复通过 |
| #306 的测试顶层 import pwd 在 Windows 导入失败，7 个用例未执行 | [#321 原现场](https://github.com/leopold1989/indigit-cat/issues/321#issuecomment-7789692332)。#325 移除 pwd 和切换用户依赖，[#339 复验](https://github.com/leopold1989/indigit-cat/issues/339#issuecomment-7790539978)980 个方法可导入，读取失败在真实 Path.open('rb') 处注入 |

开工先在目标平台导入受影响测试模块，再按任务授权运行具体用例。把 `import pwd` 放在跨平台测试顶层、把 `/proc/self/fd/1` 当通用路径，都是可以直接查出的反例。失败注入应保留实际接口及错误语义。

另外两项单次提醒来自 [#279](https://github.com/leopold1989/indigit-cat/issues/279#issuecomment-7787556122) 的 PowerShell 5.1 嵌套引号丢失，以及 [#280](https://github.com/leopold1989/indigit-cat/issues/280#issuecomment-7787582763) 的十万字符 argv 在进程创建前触发 WinError 206。前者经 #283 修正后在 [#299](https://github.com/leopold1989/indigit-cat/issues/299#issuecomment-7788534139)原样操作例复验通过。后者经 #285 修正后，[#307 复验](https://github.com/leopold1989/indigit-cat/issues/307#issuecomment-7788791779)十万字符直接 main 退出 2，8192 字符经真实 argv 进入应用并退出 2。创建进程失败没有被测进程退出码，直接 main(argv) 只覆盖函数入口。

## 4. 输出交付要覆盖写入、刷新和最终退出

| 来源任务与故障 | Windows 发现与修正状态 |
|---|---|
| #272 受测树在 #258 接入后仍有提案比较借用流短写或 None 误报完整、HTML 缺 .buffer 抛 AttributeError 的原缺陷 | [#272 原现场](https://github.com/leopold1989/indigit-cat/issues/272#issuecomment-7786969962)。#268 是后续修复，当时不在受测提交。#277 包含其补丁，[#292 复验](https://github.com/leopold1989/indigit-cat/issues/292#issuecomment-7788003963)29 个独立故障进程与 57 组借用流及恢复通过 |
| #329 合并后 equivalence 的 HTML 流 .buffer getter 抛 OSError 时由受控失败退化成 traceback，proposal 两版都误标 input_io | [#345 原现场](https://github.com/leopold1989/indigit-cat/issues/345#issuecomment-7791457520)。[#350 修复任务](https://github.com/leopold1989/indigit-cat/issues/350)的结果待核实，不能因 138 项专项全过就关闭异常边界 |

最小检查矩阵沿用已有测试接口，覆盖每次仅前进一部分、零、None、写异常、flush 失败、取 buffer 失败及后续恢复。逐项核对完整内容和失败诊断，确认借用流未关闭，不能只断言返回非零。

另将函数状态与进程状态分列。#320 的新断言要求闭管道最终为 1，[#331](https://github.com/leopold1989/indigit-cat/issues/331#issuecomment-7790102489)实际记录 main=1、缓冲进程=120。#334 修正后，[#349](https://github.com/leopold1989/indigit-cat/issues/349#issuecomment-7791637330)确认该实机失败消除，带缓冲最终仍为 120、无缓冲为 1。不能把 120 泛化为成功，也不能把这些合成故障说成真实磁盘写满。

## 5. 宽断言和跳过会留下验收盲点

| 来源任务与故障 | Windows 发现与修正状态 |
|---|---|
| #316 的独立参照把源码 CRLF 检出判错，伴随两项平台跳过，未完成目标覆盖 | [#332 原现场](https://github.com/leopold1989/indigit-cat/issues/332#issuecomment-7790202925)。#336 修正后，[#351 复验](https://github.com/leopold1989/indigit-cat/issues/351#issuecomment-7791717281)恢复失败与跳过，旧单方法选择器因方法改名需同步核对 |
| #334 的闭管道测试辅助误收 5 种畸形诊断，包括噪声前缀、混排行尾、错误附文和多余结构字段 | [#349 原现场](https://github.com/leopold1989/indigit-cat/issues/349#issuecomment-7791637330)。[#354 修复任务](https://github.com/leopold1989/indigit-cat/issues/354)的结果待核实，真实命令未观察到这些污染 |

提交前列出实际测试 ID、导入失败和跳过理由，不能把发现数量写成执行数量。给诊断匹配至少加入一个噪声前缀和一个多余字段的拒绝反例。先保留原始字节，再验证完整行尾、字段集合及精确允许的清理段，不用 strip() 或仅搜索 output_io 隐去污染。

## 紧凑回执示例

下面是填写格式，不代表本次已执行这些测试。替换占位符，重试另编号并保留首败。

```text
平台 Windows / Python 3.12.6 / 实机或替身
版本 实际会话及模型版本，无法核实填 unknown
提交 <完整 HEAD>，树 <tree>，父序 <parents>，工作树 <clean 或实际改动>
PASS <原始 argv、cwd、退出码、实际测试 ID 与数量>
FAIL <首败编号、原始双流及错误，后续复验另列>
BLOCKED <具体阻塞，没有则写无>
NOT_RUN <未运行的平台、构建、CTest、原生计算、重放及其他检查>
证据 <精确相对路径、字节数、SHA-256、原始 GitHub 评论直链>
科学状态 unvalidated
```

包装脚本错误、网络失败和未运行的平台单列。只把可归因的产品或测试故障写入经验，工程复验通过不构成科学验收。
