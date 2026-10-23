# 方法原文归档清单 — 20261020-EVD013

- 归档位置：experiments/mcp-lab-qa/method-sources/20261020-EVD013/（git-ignored 本地持久副本，不入版本库）
- 快照/复取日期：2026-10-20（Asia/Shanghai）；精确抓取 UTC 缺失（无原始 UTC 回执，不推猜）
- 字节来源：twin-validation-pm（deepseek-v4-pro）于 2026-10-20 独立复取，UA Mozilla/5.0 Windows，自临时目录逐份 SHA-256 核对后复制到本目录
- 身份说明：两份 PDF 为稳定文档身份；三份 NIST 为动态 HTML，其 SHA-256 为本次抓取实例快照，引用应以 §/式号为主、hash 为辅
- 历史事实：DES-023 §13 / ACC-REV-003 §2.10 当时记 GUM 官方 PDF “Timeout fetching / 可访问原文缺失”，属历史访问事实、予以保留；本归档为后续复取成功的新增证据，不否定当时超时

| 本地文件 | 来源 URL | HTTP | 文档身份 | 字节 | SHA-256 |
|---|---|---|---|---|---|
| jcgm106.bin | https://www.bipm.org/documents/20126/2071204/JCGM_106_2012_E.pdf | 200 | JCGM 106:2012 “Evaluation of measurement data – The role of measurement uncertainty in conformity assessment”（Oct 2012, © JCGM 2012） | 988527 | BA029F2B71CB3123AD8D6043814F6C70096E5AC35E28715B74B1BBC0D2EEE87F |
| gum100.bin | https://www.bipm.org/documents/20126/2071204/JCGM_100_2008_E.pdf | 200 | JCGM 100:2008 “GUM 1995 with minor corrections”（First edition Sep 2008, © JCGM 2008） | 1888806 | 41BBF068FBC0D7986C98691B2D1AF6680CB3044F6A1A89B3560933ED9EF9626C |
| nist_tn1297_appA.bin | https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty | 200 | NIST TN 1297 Appendix A “Law of propagation of uncertainty”（HTML 快照） | 93450 | 1A3DBAC7E98C49177477C0809DACECF9BDEF1720F263D693441A473B3A50FDBD |
| nist_tn1297_s4.bin | https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-4-type-b-evaluation-standard-uncertainty | 200 | NIST TN 1297 §4 “Type B evaluation of standard uncertainty”（HTML 快照） | 93273 | 9AB808061642DA20A2F643E704C7A4619EA270D299F05B53FB0577448788C985 |
| nist_tn1297_s6.bin | https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-6-expanded-uncertainty | 200 | NIST TN 1297 §6 “Expanded uncertainty”（HTML 快照） | 93496 | AD31378AC897EB4C28890F900D64BED0525EEB9D9A78593FCECD65E8AE85AFE3 |

## 当前跟踪位置与原始字节核对（2026-10-23，TASK-009）

- 当前版本库跟踪位置：`docs/reference/method-sources/20261020-EVD013/`。上方 `experiments/mcp-lab-qa/method-sources/20261020-EVD013/` 是原始归档的历史位置，其 git-ignored / 不入库说明仅对应当时的本地副本；本节补充当前跟踪位置，不改写历史抓取记录。
- 表中五份 `.bin` 的字节数和 SHA-256 均指抓取实例的原始 bytes。核对时以二进制方式读取磁盘文件，并与 `git cat-file blob <提交>:docs/reference/method-sources/20261020-EVD013/<文件名>` 的原始标准输出逐字节比较，再分别核对字节数与 SHA-256；不经过文本解码或换行归一化，PDF 也不得归一化。
- checkout 问题复现：以 `09f2713ca88a4ecd0f189cff5c6d2e4e04872268` 在 Windows 新 clone 中设置仓库本地 `core.autocrlf=true` 后检出，`nist_tn1297_appA.bin`、`nist_tn1297_s4.bin`、`nist_tn1297_s6.bin` 分别为 94447、94330、94521 字节，比表中原始 bytes 多 997、1057、1025 字节，磁盘 SHA-256 不匹配；两份 PDF 仍匹配。五份 Git blob 本身均匹配原始清单，失败来自 HTML 被转换为 CRLF。
- 修复：根 `.gitattributes` 仅为 `docs/reference/method-sources/20261020-EVD013/*.bin` 设置 `-text`，使此处 PDF/HTML 快照均按原始 bytes 检出，不改变全局 Git 配置。此规则保护后续检出；既有工作树中已转换的副本仍需在确认没有本地修改后重新检出，不能直接把旧副本当成修复后的原件。
- 本次暂存索引验证：`git -c core.autocrlf=true checkout-index --all --prefix=<新的隔离目录>/` 退出 0；五份磁盘文件逐字节等于原始 Git blob，字节数和 SHA-256 均与上表一致，`git check-attr text -- <文件路径>` 均为 `unset`。最终提交还须在新 clone 中先执行 `git config --local core.autocrlf true`，再检出该提交并重复同一字节核对与 `git diff --check`。
- 实际命令、目录、退出码和修复前失败原件记录于本次专用工作树的 `.omo/evidence/task009-parallel-20261023/`：`baseline.json` 为失败复现，`staged.json` 为暂存索引检出验证，`final.json` 为最终提交的全新 clone 验证；`verify.cjs` 为仅依赖 Node 标准库与 Git 的复现入口。这里只修复归档传输/检出的字节保存，不增加科学验收结论；历史 URL、抓取日期、字节数、SHA-256 和 HTTP 结果保持不变，未重新下载原件。

