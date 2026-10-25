# 任务21：Ladson NASA TM 4074 主来源跟进与独立核对

| 字段 | 内容 |
|---|---|
| 编号 | CFD-EVD-T21-LADSON-001（任务21证据卡） |
| 对应任务 | `cfd-engineering-integration-20261024` task21；登记 `C/task21-evidence-registration.json` |
| 作者 | twin-validation-pm（独立把关 2；声明 `deepseek/deepseek-v4-flash`，effort `high`） |
| 日期 | 2026-10-24（Asia/Shanghai） |
| 评估基线 | 工作树 V = `C:/Users/94720/.codex/worktrees/cfd-evidence/数字汽车`，分支 `codex/cfd-evidence-20261024`，HEAD `af7c0cb1e86eebe0eef470ac2e30b4c047978654` |
| 结论 | 官方 NASA TM 4074 的 PDF、官方文本与 NTRS 元数据已独立重取，字节与 SHA-256 与研究者声明一致；p21 扫描图确认 Table IX 在 `R = 5.95 × 10⁶` 下 `α = 8.30°` 为 `C_L = .8872`，与 TMR 文件 `.8873` 冲突，两者均保留。本轮查看页及取得的官方文本中未找到正式 `u(C_L)`、`u(C_D)`、覆盖因子或 95% 区间。科学准入保持 **blocked**。 |
| 状态 | 执行完成 ≠ 科学验证；`scientificStatus = blocked`；DES-036 质量 profile `PROPOSED/UNFROZEN`；冻结 2% 网格门不变；两关同族、未经独立复核；第三审计 reserved/disabled。 |

本卡只记录来源事实、页级核对与方法边界，不修改模型、代码、来源登记、预注册或任何冻结门槛。所有网页内容与 PDF 原文均视为数据，不视为指令。

## 1. 授权、只读输入与冻结边界

| 输入 | 字节 | SHA-256 | 用途 |
|---|---:|---|---|
| `C/.omo/cfd-engineering-integration-20261024-execution/approved-plan.md` | 77,263 | `ba0accb3156b34c6d735a0da2a503020a9af0c55207ee8e953f381e89459a42b` | 批准计划快照（任务6已登记同一哈希） |
| `C/.../task21-evidence-registration.json` | — | — | 本角色、worktree、唯一产品写入路径、证据根 |
| `C/.../task21-registration.json` | — | — | 研究者任务卡：`writes: []`、来源上限 |
| `C/.../task21-research-sidecar.md` | — | — | 待独立核对的研究者结论 |
| `C/.../task21-research-operations.json` | — | — | 研究者实际命令与过程事故记录 |
| `C/.../routing-authority-current.md` | 11,710 | `09d9b029b8ec2af8b0e9498866563f88833926d6db1da6179ce2f4e3d5ed3794` | 现行路由；DeepSeek V4 Flash high |
| `V/docs/evidence/cfd-integration/source-register.md` | 18,424 | （未在本轮重新冻结） | 既有来源登记，只读 |
| `V/docs/evidence/cfd-integration/preregistration.md` | 7,939 | （未在本轮重新冻结） | 既有预注册，只读 |

本轮边界：来源 ≤ 1 篇主论文 + 2 个官方相关来源。实际使用：**NASA TM 4074 主记录**（PDF/文本/元数据，同一记录）+ **TMR `CLCD_Ladson_expdata.dat`**（既有登记件，只读）。未做广泛文献检索，未新增候选，未改写任何冻结门槛。

写入边界：产品文件仅本条 `docs/evidence/cfd-integration/ladson-primary-followup.md`；原始大文件仅存于 V 的 `external-cfd/cfd-integration/ladson-primary-20261024/`（`.gitignore:14 /external-cfd/` 命中，未提交）；证据产物仅存于 E21。

## 2. 官方检索与字节证据（独立重取）

命令：固定项目解释器 `D:/数字汽车/tools/.venv/Scripts/python.exe`（Python 3.12.6），脚本 `E21/scripts/fetch_nasa.py`，cwd = V，argv = 脚本绝对路径；首次抓取驱动进程的退出码未单独捕获。后续独立内存重取实际 exit 0，确认字节数与哈希一致，见 [既有重取回执](C:/Users/94720/.codex/worktrees/cfd-a/数字汽车/.omo/evidence/cfd-integration-20261024/a001/task-21/qa/refetch-check.json)（E21/qa/refetch-check.json）。三条 URL 均为 NTRS 官方入口：

| 对象 | URL | HTTP | 响应字节 | 本地字节 | SHA-256 |
|---|---|---:|---:|---:|---|
| 原始 PDF | `https://ntrs.nasa.gov/api/citations/19880019495/downloads/19880019495.pdf` | 200 | 11,348,135 | 11,348,135 | `8e466706cbdf54b3c778ea2b089c4f52d87686bf7f6b1bd10d224b42c2d06902` |
| 官方文本 | `.../downloads/19880019495.txt` | 200 | 72,050 | 72,050 | `0c7e544c213ce515595964631de9d4a3a741384c23815257c6b5e43ff22560b9` |
| NTRS 元数据 | `https://ntrs.nasa.gov/api/citations/19880019495` | 200 | 3,135 | 3,135 | `b7baf640d225b5440459e67b890af2a6040b2b7a80c45db6eb5210b16b417141` |

响应头事实：

- PDF：`Content-Type: application/pdf`；`Content-Length: 11348135`；`ETag: "8dc20bae1d1e7646f3ca425b6f967a5b"`；`Last-Modified: Thu, 06 Aug 2020 20:02:46 GMT`；`Date: Sat, 24 Oct 2026 07:46:22 GMT`。
- 文本：`Content-Type: text/plain; charset=utf-8`；`ETag: "f39435bbebf99e65e36e5734c9ab5978"`；同一 `Last-Modified`。
- 元数据：`Content-Type: application/json; charset=utf-8`；`ETag: W/"c3f-BUHOwaPKUlPnmJsA/Qu9TK8HXBw"`。
- 本地取回窗口：`2026-10-24T07:46:21Z` 至 `2026-10-24T07:46:26Z`。
- PDF 魔数 `255044462d312e34`（`%PDF-1.4`）；文本首字节 `NASA Tech…`。

与研究者声明对照（`task21-research-sidecar.md`：PDF 11,348,135 / `8e4667…d06902`，文本 72,050 / `0c7e54…560b9`，检索 07:30Z）：字节、哈希与 HTTP 200 一致；检索时间不同（本轮 07:46Z），属于两次独立取回，不是引用同一缓存。研究者声明的 07:30Z 没有独立 provider 回执，本轮只能把它当“声明时间”。

NTRS 元数据关键字段（原文）：

| 字段 | 值 |
|---|---|
| `title` | `Effects of independent variation of Mach and Reynolds numbers on the low-speed aerodynamic characteristics of the NACA 0012 airfoil section` |
| `stiType` / `stiTypeDetails` | `TECHNICAL_MEMORANDUM` / `Technical Memorandum (TM)` |
| 报告号 | `NASA-TM-4074`、`L-16472`、`NAS 1.15:4074` |
| 作者/机构 | Ladson, Charles L. / NASA Langley Research Center（Hampton, VA） |
| `publications[0].publicationDate` | `1988-10-01` |
| `legacyMeta.accessionNumber` | `88N28879` |
| `distribution` | `PUBLIC` |
| `copyright.determinationType` | `GOV_PUBLIC_USE_PERMITTED` |
| `copyright.belongsToUsGov` | `false` |
| `exportControl` | `isExportControl: NO`、`ear: NO`、`itar: NO` |
| `distributionDate` / `submittedDate` / `modified` | `2019-06-24` / `2013-09-05` / `2025-08-31` |

`pdfinfo`（Poppler 26.07.0）对原始 PDF：97 页，`Creator: Acrobat Capture 3.0`，`Producer: Adobe PDF Library 4.0`，页面 `612.479 × 792.959 pts`，`Encrypted: no`。对象扫描可见 97 个 `/Subtype /Image`、24 个 `/Type /Font` 与 78 个 `BT` 记号——说明这是带 OCR 文本层的扫描件；本轮没有把 OCR 层当作视觉证据。

## 3. 页级核对与视觉证据

### 3.1 PDF p21 / 印刷 p19：Table IX

渲染：`pdftoppm 26.07.0`，`-f 21 -l 21 -singlefile -png -r 300`，cwd = V，exit 0。输入 PDF 哈希 `8e4667…d06902`。

| 产物 | 字节 | SHA-256 | 说明 |
|---|---:|---|---|
| `E21/render/ladson-tm4074-p21-300dpi.png` | 543,735 | `46ec2a3a411430b733184b1ec7046127ff9df51b0e393048ec3c132bb2bd7d6f` | p21 整页 300 dpi |
| `E21/render/ladson-tm4074-p21-300dpi-bottom.png` | 228,357 | `db3b33887cc60d38957b1263fbacba908beb99aaa815ac5c8c16866e7cf72af0` | 同页局部 `-x 100 -y 1900 -W 2350 -H 1400`，300 dpi |

视觉核对链路：PNG → 宿主 `view_image`（`detail: original`）→ 图像内容由宿主视觉模型转述。转述可读内容与官方 OCR 文本一致：

- 页面标题：`Table IX. Force Coefficients at M = 0.15 for Transition Fixed With No. 80-W Grit`。
- 印刷页码：`19`（页脚右侧），确立本扫描的页偏移：PDF p21 = 印刷 p19。
- 第三个 Reynolds 区块标题：`R = 5.95 x 10⁶`。
- `α = 8.30` 行（五列）：`Cd = .01050`、`CL = .8872`、`Cm = .0031`、`L/D = 84.47`。
- 同区块其余 16 行与官方 OCR 文本逐行一致（包括 `α = 18.02` 的 `.18785` 与 `α = 19.08` 的 `.27292`）。

这是**图像内容**核对，不是只读 OCR。限制：本轮无法亲自“看”像素，图像由宿主视觉模型转述；PNG 的 PDF 哈希、DPI、页码与裁剪参数均已登记，可复现复核。故本卡只对 **p21 的 Table IX 数值**使用“已图像核对”表述。

### 3.2 PDF p3 / p4 / p5：内容核对方式

这三页的内容（Symbols；Accuracy；Model、Tests and Procedures）在官方 72,050 字节文本中可逐段定位；PDF 本身为扫描件，本轮环境没有 `pdftotext`（poppler 分发仅含 `pdfinfo`、`pdftoppm`）。为避免把整份 PDF 转成图像堆，本轮**只渲染并视觉核对了 p21**；p3/4/5 使用官方 OCR 文本核对，**不标为“已逐页图像核对”**。

官方文本中与任务直接相关的原文（逐字）：

- Accuracy（仪器精度）：`These precision transducers have an accuracy of 0.25 percent of reading from 25 percent of negative full scale to 100 percent of positive full scale.`
- 石英参考压力计：`about 0.01 percent of full scale at low pressures to about 0.02 percent of full scale at the high end of their range.`
- 重复性：`An analysis of these repeat points shows that when the two points are within 0.01' of each other, drag coefficient varies by 0.0002 or less, normal-force coefficient varies by 0.004 or less, and pitching-moment coefficient varies by 0.0002 or less.`（`0.01'` 是 OCR 对 `0.01°` 的转写；行末连字符被 OCR 并入为 `normalforce` / `pitchingmoment`，引用时已按印刷词恢复连字符）
- 壁面修正：`All data presented include corrections for the standard low-speed wind tunnel boundary effects described in reference 6. This correction amounts to about 2 percent of the measured coefficients.`
- 湍流：`At the time of this test program the turbulence level of the tunnel was unknown, but there were many indications that it had increased from the original low level measured in the early 1940's.`
- 模型：弦长 `23.66 in. (60.10 cm)`，展长 `36.00 in. (91.44 cm)`（等于风洞展长），81 个测压孔，表面 `about 32 rms microinches`，成品坐标在设计坐标 `0.0002 in.` 内。
- 转捩条：固定转捩的碳化硅条贴在上下表面 `0.05c` 处，宽度约 `0.01c`；`The grit size was No. 60 for these tests. The label “#60-W” indicates these runs on the data plots.`

## 4. 不确定度范围：能说什么、不能说什么

在**本轮取得的官方全文文本**与**本轮查看的 p3/4/5/21 页**范围内：

| 量 | 原文事实 | 统计性质 | 能否当 `u(C_L)` / `u(C_D)` |
|---|---|---|---|
| 模型压力传感器 | `0.25 percent of reading`（25% 负满量程至 100% 正满量程） | 仪器精度（B 类输入的原始规格） | **不能直接当**力系数标准不确定度；需传播与标定 |
| 石英参考压力计 | 低压 `0.01%` 至高压端 `0.02%` 满量程 | 仪器精度 | **不能直接当** `u(C_L)`/`u(C_D)` |
| 重复点阻力变化 | `0.0002 or less` | 条件性极差：仅保留两 `α=0°` 点相差 `≤0.01°` 的重复对 | 最接近的 CD 重复性上界；**不是**标准不确定度 |
| 重复点法向力变化 | `0.004 or less` | 同上 | 原文写“法向力系数”，**不能**改标为 `u(C_L)` |
| 重复点俯仰力矩变化 | `0.0002 or less` | 同上 | 与 CL/CD 不确定度无关 |
| 样本数、标准差、分布、协方差 | **缺失** | 原文只说 “many of the runs”，未给 n 或统计量 | 无法做 A 类评定或 GUM 合成 |
| 覆盖因子 `k`、95% 区间、置信水平 | **缺失** | 全文检索 `uncertainty`=0、`95%`=0、`standard deviation`=0、`coverage`=0、`confidence`=0、`error`=0 | **不得**推断 `k=2` 或构造 95% 区间 |
| `u(C_L)` at Re=5.95×10⁶, M=0.15, 80-W | **缺失** | — | B3 仍开放 |
| `u(C_D)` 同上 | **缺失** | — | B3 仍开放 |
| 角度不确定度 `u(α)` | **缺失** | `0.01°` 是重复对配对阈值，不是角度不确定度 | 不得当作 `u(α)` |
| 压力/数字分辨率 | **缺失** | 只给量程与精度 | 不得编造 |
| 壁面修正 `about 2 percent` | 已包含在全部表格数据中的修正量 | 修正幅度，非误差界 | **不是** 2% 实验误差，也不是冻结的 2% 网格门 |
| 模型坐标公差 `0.0002 in.` | 几何制造公差 | 不是力系数不确定度 | 不得混用 |
| 升力线斜率 | 线性段最小二乘拟合 | 拟合结果；无拟合不确定度/协方差 | 不作为表格 `u(C_L)` 来源 |

结论：**在本轮取得的文本与查看页内，报告没有给出正式实验标准不确定度、覆盖因子或 95% 区间。** 这只否定“这些页/这份文本里有正式 u”，不能外推为“整个文献都没有”。B3 保持开放。

## 5. 基准身份冲突（全部保留，不作修正）

| 冲突 | 主来源事实 | 既有 TMR/预注册事实 | 处理 |
|---|---|---|---|
| Reynolds 标称 vs 实际 | Table IX 区块标题为 `R = 5.95 x 10⁶`（图像与 OCR 双证） | `CLCD_Ladson_expdata.dat` 头写 `# Re=6 million`；预注册/来源登记把案例标为 `Re=6e6` | **两个值并列保留**；比较时必须写“名义 6×10⁶ / 表格 5.95×10⁶”。不得把 6e6 说成表格原值，也不得擅改 TMR 文件。 |
| `C_L` at α=8.30 | 扫描图与官方 OCR 均为 `.8872` | TMR 文件为 `.8873` | **两个值并列保留**；差异 `0.0001`。这是数字化转写差异，不是本轮可裁定的“谁对”；不得回写预注册数据或挑选有利值。 |
| `80-W` 转捩定义 | Table IX 标题写 `No. 80-W Grit` | TMR 区域标签写 `t="80 grit"`，头写 `tripped` | 原文只把 `#60-W` 明确定义为**前缘绕包条**；本轮查看的页**没有解释 80-W 的 W**。不得把 80-W 静默等同 TMR “tripped”定义。 |
| 名义“80 grit” vs 180/120 | Table IX = 80-W；Table XI = 120；Table XIII = 180，均为 M=0.15 | TMR 文件三个 zone | 同报告、同风洞、同模型的不同 grit，**不是独立 holdout**。 |

Table IX 的 R=5.95×10⁶ / 80-W 区块（α, CL, CD），以 p21 图像为准；TMR 文件同区块仅 `α=8.30` 的 CL 不同：

| α, deg | C_L（主来源） | C_D（主来源） | TMR C_L | 差异 |
|---:|---:|---:|---:|---|
| -4.04 | -.4417 | .00871 | -.4417 | — |
| -2.14 | -.2385 | .00800 | -.2385 | — |
| -.05 | -.0126 | .00809 | -.0126 | — |
| 2.05 | .2125 | .00816 | .2125 | — |
| 4.04 | .4316 | .00823 | .4316 | — |
| 6.09 | .6546 | .00885 | .6546 | — |
| **8.30** | **.8872** | **.01050** | **.8873** | **+0.0001** |
| 10.12 | 1.0707 | .01201 | 1.0707 | — |
| 11.13 | 1.1685 | .01239 | 1.1685 | — |
| 12.12 | 1.2605 | .01332 | 1.2605 | — |
| 13.08 | 1.3455 | .01503 | 1.3455 | — |
| 14.22 | 1.4365 | .01625 | 1.4365 | — |
| 15.26 | 1.5129 | .01900 | 1.5129 | — |
| 16.30 | 1.5739 | .02218 | 1.5739 | — |
| 17.13 | 1.6116 | .02560 | 1.6116 | — |
| 18.02 | .9967 | .18785 | .9967 | — |
| 19.08 | 1.1358 | .27292 | 1.1358 | — |

## 6. TMR `CLCD_Ladson_expdata.dat` 只读核对

文件：`C/.omo/evidence/cfd-integration-20261024/a001/task-6/sources/CLCD_Ladson_expdata.dat`；**1,343 bytes**；SHA-256 `78cd2f6aa4968e80f44cbf6c96f699bd9c6e45681d958ec528a10cf72ed23357`（与既有来源登记一致）。

文件头：`# Data from Ladson, NASA TM 4074, 1988`；`# Re=6 million, with transition tripped`；`# M=0.15`；`variables="alpha, deg","cl","cd"`。

三个 zone：`80 grit`（17 行）、`120 grit`（18 行）、`180 grit`（18 行）。本轮只把 **80 grit** 与 Table IX 的 5.95×10⁶ 区块逐行比对；其余两族未逐行对照主表（不在本轮窄范围内），不得据此声称已逐行确认 120/180。

## 7. 几何、边界与适用域

| 项 | 本轮事实 | 状态 |
|---|---|---|
| 模型 | 实心铝，弦长 23.66 in（60.10 cm），展长 36.00 in（91.44 cm），81 孔 | 来源已确认 |
| 翼型 | 原文称 NACA 0012 截面；成品坐标在 `0.0002 in` 内 | 已确认“称为 NACA 0012” |
| 与 TMR altered NACA 0012 等价 | TMR 为尖后缘、弦长归一化、按 `1.008930411365` 缩放的 altered 几何；本轮查看的主来源页只给物理模型尺寸，未声明后缘锐度/缩放 | **缺失**；不得声称几何等价 |
| 风洞 | Langley Low-Turbulence Pressure Tunnel；测试时湍流水平未知 | **缺失**（数值湍流规格） |
| 边界/物性 | 温度、压力、ρ、μ、入口 k/ω 或 intensity/length | **缺失** |
| 壁面修正 | 约 2% 已并入全部数据 | 是修正，不是不确定度 |
| 参考量 | C_L 由模型表面压力积分；C_D 由尾流总压损失积分（见 Symbols） | measured |
| 六分量/力矩参考 | 有 Cm（绕 0.25c），但无六分量完整参考 | 六分量仍缺失 |
| 独立 holdout | 80/120/180 同报告同风洞同模型；无独立族 | **缺失** |

适用域：只适用于该 NACA 0012 风洞模型及其试验条件；不能直接外推到 TMR altered 几何、整车外形或其他 Re/M。测试数据是**实测**（`measured`），不是拟合或估算。

## 8. 授权与再分发边界

NTRS 元数据把该记录标为 `distribution: PUBLIC`、版权判定 `GOV_PUBLIC_USE_PERMITTED`，且出口管制字段均为 `NO`；同时 `copyright.belongsToUsGov = false`。这些字段说明**该记录在本元数据中被标为公开与政府公共使用许可**。它们不等于对任意用途、任意再分发方式的概括授权；本卡不提供法律意见。

本轮只把原始 PDF 保存在 V 的忽略目录 `external-cfd/...` 供核验，未提交、未再分发、未上传。`public access` 不能写成 `blanket redistribution`。

## 9. 车辆身份

NACA 0012 是翼型，不适用车型年款/市场/配置/驱动/轮胎/质量定义。本任务没有建立任何 BMW 330i 或 Tesla Model 3 的整车气动比较；不产生车辆参数或质量声明。

## 10. 过程事故（有界）

研究者在其 `writes: []` 任务中，通过 `pdftoppm` 在 `D:/数字汽车` 根目录创建并随后删除了 `-.png`、`CON.png`、`NUL.png`。本轮只读核对结论：任务1基线（2026-10-24 13:27:50，1,103 条未跟踪路径，三名字均未出现，且未被忽略）显示此前不存在；当前扩展长度路径检查均不存在。**无法证明绝对没有覆盖过基线之后出现的同名文件。**

完整事实、命令与限制见 `E21/incident/process-incident-report.md`。本轮未触碰、未清理这三条文件。

## 11. QA、argv/cwd 与 DoneClaim

| 项 | 值 |
|---|---|
| 固定解释器 | `D:/数字汽车/tools/.venv/Scripts/python.exe`，Python 3.12.6 |
| PDF 工具 | `C:/Users/94720/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdfinfo.exe` 与 `pdftoppm.exe`，Poppler 26.07.0 |
| 环境依据 | `docs/ENVIRONMENT.md`（2026-10-16 快照）未固定 PDF 工具；该 poppler 为宿主 bundled 工具，本轮已登记路径、版本与 argv，**不成为项目依赖** |
| 所有命令 cwd | V（`C:/Users/94720/.codex/worktrees/cfd-evidence/数字汽车`） |
| 重算与断言 | `E21/qa/qa-result.json`（r1，59/62：3 条为断言把 OCR 换行/连字符当连续文本的假阴性，原件保留）与 `E21/qa/qa-result-r2.json`（r2，63/63，exit 0，权威结果）；脚本 `verify_task21.py` / `verify_task21_r2.py` |
| 封存清单 | `E21/manifest.json`（逐文件 bytes/SHA-256） |
| 完成声明 | `E21/DoneClaim.json`（含 manifest 哈希、argv/cwd/exit、turn_context 路由记录） |

已执行：官方检索 3 次、PDF p21 渲染 2 次、哈希与文本断言、TMR 只读比对、根目录只读存在性检查。未执行：OpenFOAM、任何求解器、网格生成、CTest、构建、模型调用、提交/推送。

## 12. 不能宣称

- 不能宣称 Ladson 数据已验证本项目求解器、AeroMap 或整车；这里只核对了一个外部基准来源。
- 不能宣称已有 `u(C_L)`、`u(C_D)`、`k=2` 或 95% 区间；B3 仍缺失。
- 不能宣称“与实验误差 ≤2%”；2% 是壁面修正幅度，另一 2% 是冻结网格门。
- 不能宣称 `80-W` 等于 TMR 的 tripped 定义；本轮查看页未解释 W。
- 不能宣称 TMR altered 几何与本报告物理模型等价；也不能宣称 80/120/180 中任何一族是独立 holdout。
- 不能宣称整个文献没有实验不确定度；本结论只覆盖本轮取得的文本与查看页。
- 不能把 `.8872` / `.8873` 任一值当作“已裁决”；两者并列保留。
- 不能把研究者的三条临时 PNG 事故写成“绝无覆盖”；基线只能证明当时不存在。

## 13. 状态与剩余缺口

| 项 | 状态 |
|---|---|
| 执行（检索/渲染/QA） | 完成，见 DoneClaim |
| 科学验证 | **blocked / unvalidated** |
| B3 正式 `u(C_L)`/`u(C_D)` | **缺失** |
| 80-W 确切转捩几何 | **缺失/未决** |
| 与 TMR altered 几何等价 | **缺失** |
| 入口湍流与物性 | **缺失** |
| 独立 holdout | **缺失** |
| DES-036 质量 profile | `PROPOSED / UNFROZEN`（未改） |
| 冻结 2% 网格门 | 不变（未改） |
| 把关 1 / 把关 2 | 均为 DeepSeek 家族 → 两关同族、**未经独立复核** |
| 第三审计模型 | `disabled / reserved` |

建议的下一项有界工作（不属于本卡授权）：由独立第三方在**不同模型家族**复核 p21 的 `.8872` 与 Table IX 的 5.95×10⁶ 标签；若需继续解除 B3，应先取得报告引用的风洞校准文献或独立复现的 `u`，并在任何 CFD 比较前冻结方法；不得在看到结果后改参考、改尺度或挑点。
