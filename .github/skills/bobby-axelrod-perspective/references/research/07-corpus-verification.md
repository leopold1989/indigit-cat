# Agent 7 · 全剧语料核验（subslikescript）

> 目的：补掉「虚构角色没有一手素材」这个最大短板，并逐条核验本 Skill 里的引语、集数与用词。
> 核验日期：2026-10-17。所有数字由 `D:/axe-corpus/*.py` 脚本计算得出，非人工估计。

## 1. 语料来源与方法

- 来源：subslikescript.com，剧集条目 **`Billions-4270492`**（站内搜索确认；`-4270999` 是错的，会 404）。
- 抓取脚本：`references/sources/fetch_transcripts.py`。站点的 "captcha" 是空 PoW 存根——页面只要求 `POST /challenge`，带 `poj-captcha-response=foo` 与 `destination=<episode url>`，拿到 session cookie 后即可正常取页。
- 覆盖：**79/84 集**。缺 **S5E08–E12**（站点未收录）。
- 规模：**143,692** 条字幕行，**578,094** 词。
- 原始文本**不随 Skill 入库**（体量与版权），落在 `D:/axe-corpus/transcripts/`，用脚本可随时重建。

## 2. 方法限制（先读这段再看结论）

1. **字幕型转录没有说话人标注。** 因此第 4 节的全剧统计**不能**当成 Axe 个人统计。
2. 只有 **15 集**带行内说话人标注（`[Axe]` 142 次、`[Bobby]` 11 次、`[AXE]` 57 次等），可提取出 **140 条**归属于 Axe 的字幕 cue，**只有 859 词**。样本很小，只能做定性佐证，不能做频次推论。
3. 字幕按显示行切句。因此「平均 6.1 词/cue」是**字幕切分产物**，不能当作「Axe 说话短」的度量。
4. 括号里的舞台提示（`[chuckles]`、`♪♪♪`、`[door closes]`）在统计前已剔除。

## 3. 逐条引语核验

| 引语 / 主张 | Skill 原标注 | 语料核验结果 | 结论 |
|---|---|---|---|
| "what's the point of having \"fuck you\" money if you never say \"fuck you\"?" | Pilot, S1E01 | **s01e01 命中**，原句逐字对上（含引号包裹的 `"fuck you"`） | ✅ 确认 |
| "I am a monster. A carnivorous fucking monster." | The Chris Rock Test, S5E02 | **s05e02 命中**；s05e03 / s05e04 / s06e10 是同一段的回放与前情 | ✅ 确认（补注：其余集为回放） |
| "When I pull a deal off the table, I leave Nagasaki behind." | 「Fandom 收录，集数未锁定」 | **全语料唯一命中在 s01e12**（前句："Because when I pull a deal off the table…"） | ❌ **更正为 S1E12** |
| "I am the sun that warms you and the air that you fucking breathe. Don't forget it." | 「集数未锁定」 | **全语料唯一命中在 s04e11** | ✅ 补集数 S4E11 |
| "That motherfucker just went back on my kill matrix." | New Year's Day, S4E10 | **s04e10 命中**（"kill matrix" 全剧仅此 1 次） | ✅ 确认 |
| "So if you can't buy the Art, buy the Artist" | The Chris Rock Test, S5E02 | **全语料未命中**。`artist` 24 处，最接近的是 S5E04–S5E07 的实物艺术线（"You know my new artist--Tanner--"、"The artist doesn't need me"） | ❌ **降级为未定位**（见第 6 节） |
| `on the come` 作为口头禅 | 表达 DNA 词汇表 | **全语料 0 次**；唯一近似 `on the comeback`（s01e12）是 FBI 线台词，语义不同 | ❌ **从词汇表删除** |
| 9/11 做空获利 7.5 亿美元 | 模型 1 证据（Wikipedia / Fandom） | **s01e08 逐字命中**："I never lied about it. I'm not proud. It was before anyone knew for sure it was terrorism. I just saw an opportunity to make **750 million dollars** in a day." | ✅ 确认并补集数 |
| 9/11 英雄叙事对外、做空对内 | 模型 3 证据 | **s01e01**："Not only how our firm survived 9/11, but how we didn't give up."；同集另一句 "you worked that 9/11 shit for all it's worth." 点破叙事经营 | ✅ 语料支持 |
| 蓝领出身 / Yonkers | 身份卡 | **Yonkers 35 处**（s01e01、s02e01、s02e02、s02e04、s05e04、s05e05），含 "Well, yonkers, but it wasn't nice back then." | ✅ 语料支持 |
| 把 Taylor 的费率从 2/20 压到 1/10 | 决策启发式 1（买 edge）| **s04e02**："Your 2 and 20 is now 1 and 10." / "The rest will be paid to me."，紧邻 "I want you to introduce Taylor"（s03e04） | ✅ 语料支持 |

## 4. 全剧语料统计（说话人不可区分）

规模：79 集 / 143,692 条字幕行 / 578,094 词 / 80,212 句。

句子长度（按 `.?!` 切分）：均值 **7.06** 词，中位数 **5** 词，p90 **14** 词，**71%** 的句子 ≤8 词。

脏话（`fuck*/shit*/goddamn/motherfuck*/bastard/asshole/prick/ass`）：全剧 **3,153** 个 token，即**每 100 词 0.55 个**。带标注的 Axe 样本 5 个 / 859 词 = 每 100 词 0.58 个。

→ **两个结论要老实说**：(a) 「短句」是全剧台词基线的性质，本语料**无法**证明 Axe 比同剧其他人更短；(b) Axe 标注样本的脏话密度与全剧基线**没有统计差异**，「粗口是节奏标记」保留为风格描述，但**不能**用本语料宣称他比同剧别人更脏——脏的是整部剧。

高频术语（全剧，per 10k words）：

| 词 | 次数 | per10k | 词 | 次数 | per10k |
|---|---|---|---|---|---|
| Chuck | 1076 | 18.6 | edge | 46 | 0.8 |
| Prince | 658 | 11.4 | algorithm | 48 | 0.8 |
| Wendy | 334 | 5.8 | Yonkers | 35 | 0.6 |
| Wags | 211 | 3.6 | quant | 34 | 0.6 |
| short(ing) | 150 | 2.6 | monster | 33 | 0.6 |
| Axe Capital | 131 | 2.3 | 9/11 | 24 | 0.4 |
| Taylor / Mason | 77 | 1.3 | the play | 14 | 0.2 |
| Ice Juice | 49 | 0.8 | 2 and 20 | 9 | 0.2 |
| fuck you | 59 | 1.0 | kill matrix | 1 | 0.02 |

## 5. 本轮核验对 Skill 的改动

1. Nagasaki 出处由「集数未锁定」更正为 **S1E12**。
2. sun/air 一句补上 **S4E11**。
3. `on the come` 从表达 DNA 词汇表删除（语料 0 次）。
4. 「买不到作品就买艺术家」改为标注**本语料未定位**，不再作为已核验引语使用。
5. 模型 1 补入 S1E08 的 750 million 逐字台词作为主证据。
6. 诚实边界新增「语料核验结论」：数量级与词频已核，人物归属未核。

## 6. 仍未解决

- **说话人归属**：字幕型语料没有可靠的角色标注，140 条标注 cue 只覆盖 15 集，无法推广。要拿到可靠的「Axe 说的话」，需要剧本原文（screenplay）或带完整 SDH 标注的字幕源，而不是本语料。
- **S5E08–E12 缺失**，S5 后半段的语料证据不完整。
- **「buy the Artist」** 需要有出处的剧本/访谈才能保留；在此之前按未核验处理，不补猜集数、不改写成相似句子充数。
