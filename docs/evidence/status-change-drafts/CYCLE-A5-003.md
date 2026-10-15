# CYCLE-A5-003：P0-4 UDDS / HWFET 独立复算记录（状态不变）

日期：2026-10-14。执行角色：build-runner + evidence recorder，按本次明确授权只新增本文件及所属 scratch。对象：REQ-003 §4 A5；交叉核对 EVD-004 全文。**范围仅为公布显示精度与软件输入/输出完整性；绝不是车辆验证，绝不是 EPA 舍入政策。EVD-004 车辆结论保持「未验证」；冻结科学验收与所有科学状态不变。** 本记录不批准状态变更、不授权停机。

本次「独立」指另写计算方法并从原始文件重算，不表示已经完成 AGENTS.md 的跨模型家族最终把关。文档记录任务跳过设计、代码实现、构建、CTest、跨家族最终复核与车辆证据卡验收；不把这些未执行环节报成完成。

## 1. 输入、执行边界与证据位置

- 工作目录 R：`C:/Users/94720/.codex/worktrees/president-cycle-20261014/数字汽车`。
- 只读归档 A：`R/build/next-cycle-20261014/cycle`；本次完整读取其 64 个文件的字节，文本另有全量读取捕获。包括 audit 脚本/转录、所有 process/stdout/stderr、五个恶意输入、JSON、原图/PNG、原始 TXT 副本、借用构建文件、源文件比对、历史文档快照与清理回执。
- 本 lane S：`C:/Users/94720/AppData/Local/Temp/vehicle-execute-20261014.e3bG9K/cycle-record`。`archive-inventory.json` 对上述全部 64 个文件实测大小与 SHA-256；`archive-full-read.txt` 保留完整文本读取捕获。归档没有被执行、覆盖或修复。
- `omo-agent-toolkit ulw-loop status --json` 实际尝试，exit 1：命令不可用，无法取得 currentAttemptDir。遵从本任务更窄的写入范围，新增命令产物只放 S，不新增 `.omo/evidence/`。
- 不访问或执行原目录 D: 下的二进制；不编辑原目录。不提交、推送、合并、委派、重建或更改参数。下文 D: 路径仅是已读归档所记的历史命令/身份。

读取既有成功标志不等于本次验证。下文逐项区分「本次新测量」与「归档过程记录」，未把归档转录的退出码当作新观察。

## 2. 本次从原始 TXT 独立重算

实际命令（cwd=R）：

```powershell
& C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe C:/Users/94720/AppData/Local/Temp/vehicle-execute-20261014.e3bG9K/cycle-record/rederive.py
```

exit **0**。原始输出/退出码：`S/rederive.stdout.txt`、`S/rederive.stderr.txt`（空）、`S/rederive.exitcode.txt`；结构结果：`S/rederived.json`；完整可重跑脚本：`S/rederive.py`。没有运行归档的 `audit-cycle.py`，避免其写 A 和执行 D: 二进制。

本次逐行读取 `car-data/epa/cycles/uddscol.txt`、`hwycol.txt`，核对显式 mph 表头、两列有限有理数、非负速度、整数时间和所有相邻时间差恰为 1 s。把原始十进制速度放大十倍变成整数 q，不复用 C++ 积分或归档计算函数：

```text
mph·s 积分 I = Σ(q_i + q_(i+1))/20 （每个区间 1 s）
D = I × 1397/3125 m = I × 0.44704 m
mile = D / 1609.344 （精确定义换算）
T = t_last − t_first
诊断 1 kg、零道路阻力：ΔE_i = (q_(i+1)² − q_i²) × (1397/31250)² / 2 J
E+ = 正 ΔE 之和；E− = 负 ΔE 之和；E+/D = E+ / D
```

质量 1 kg 与 `--road-load 0,0,0` 只是 **assumed 任意诊断控制**。能量不代表车辆、厂家测量、燃料/电池消耗或实际再生。线性速度且非负时，零阻力惯性能量在每个区间符号不变，故可用端点动能差作独立 oracle。

| 新复算项目 | UDDS | HWFET |
|---|---|---|
| 样本数；首/末 (s,mph) | 1370；(0,0) / (1369,0) | 766；(0,0) / (765,0) |
| T 精确分数，s | `1369` | `765` |
| I 精确分数，mph·s | `134107/5` | `369241/10` |
| D 精确分数，m | `187347479/15625` | `515829677/31250` |
| D 精确有限十进制，m | `11990.238656` | `16506.549664` |
| mile 精确分数 | `134107/18000` | `369241/36000` |
| mile 十进制展开 | `7.450388888888888…` | `10.256694444444444…` |
| E+ 精确分数，J | `204924799827/97656250` | `1137626063453/976562500` |
| E+ 精确有限十进制，J | `2098.42995022848` | `1164.929088975872` |
| E− 精确分数，J | `-204924799827/97656250` | `-1137626063453/976562500` |
| E+/D 精确分数，J/m | `146689191/838168750` | `814335049/11538781250` |

**可观察结果：两套原始文件的 duration_s、distance_m、positive_J、negative_J、positive_J_per_m 共十项精确分数逐项等于 A/independent-calculations.json 的 exact_fraction；没有发现复算分歧。** 此等号只比较两个原始数据计算结果，不声称 CLI 的所有十进制打印精确等于有理数。

CLI 打印十进制减本次精确值：UDDS 距离 0、E+ `−2E−13 J`、E− `+2E−13 J`；HWFET 距离 `−2E−12 m`、E+ `+4E−13 J`、E− `−4E−13 J`。E+/D 的精确差分分别为 `17461/13410700000000000000000` 与 `4169373/184620500000000000000000` J/m。差分只是记录，不引入允差，不据此宣称 A1–A3 数值验收。

## 3. 本次原始字节与像素核对

下列 SHA-256 和大小为本次新测量；两个 TXT 与 A 的 `.original.txt` 副本逐字节相同，两个 GIF 与 A 的 `.original.gif` 副本实测哈希相同。

| 对象 | 字节数 | SHA-256 |
|---|---:|---|
| `car-data/epa/cycles/uddscol.txt` | 12611 | `cc9f3edf2f0626976a6552d9f5c88867e1805ed3f321df9ec943a3e0353687b6` |
| `car-data/epa/cycles/hwycol.txt` | 7266 | `e48e278a40312dfe84d31b5f448b601e7046c72487a6a20d3db1d4f85fb3e10a` |
| `car-data/epa/cycles/uddsdds.gif` | 7698 | `3a87f73e8ecb4d24ef77fd52b2b4aa6fdaa099886c9561bebdeb0e413124a4a8` |
| `car-data/epa/cycles/hwfetdds.gif` | 5666 | `e6103581acabf959613c79b6f1607f8c6fa600510925332a414457ebe4550a49` |
| `A/uddsdds.pixels.png` | 6082 | `9490df927b0a3142083b6c0e1471d0e416a90afec1bc26eaa31e2487140bfa7f` |
| `A/hwfetdds.pixels.png` | 4274 | `f31721a236aaf0e82b94b08f11e068789d58283ec06d74652294ee1e3555cd7e` |

实际命令（cwd=R）：

```powershell
& C:/Users/94720/AppData/Local/Temp/vehicle-execute-20261014.e3bG9K/cycle-record/pixel-recheck.ps1
```

exit **0**。脚本以 `System.Drawing.Bitmap.FromFile` 分别解码 R 中的原 GIF 与 A 中已存 PNG，不缩放、不裁切，逐像素比对 ToArgb：两幅均 **523 × 275，143825 个像素，ARGB 不匹配数 0**。这重新验证 A/image-render-records.json 的像素/哈希记录；并非只相信其中的零。原始脚本与新测量：`S/pixel-recheck.ps1`、`S/pixel-recheck.json`、`S/pixel-recheck.transcript.txt`。

本次实际调用 `view_image(path=R/build/next-cycle-20261014/cycle/uddsdds.pixels.png, detail=original)` 与相应 `hwfetdds.pixels.png`，收到并读到像素：

| 图标题 | 可见 Length / Distance | 与什么对照 |
|---|---|---|
| EPA Urban Dynamometer Driving Schedule | 1369 seconds / 7.45 miles | 本次原始 TXT 精确 T=1369；精确英里展开作两位小数显示为 7.45 |
| EPA Highway Fuel Economy Test Driving Schedule | 765 seconds / 10.26 miles | 本次原始 TXT 精确 T=765；精确英里展开作两位小数显示为 10.26 |

图中 Average Speed 分别为 19.59 mph / 48.3 mph；只是读图记录，本次没有为该项作验收。没有从低分辨率速度曲线反推完整采样点；比较的是标题下的时长与距离显示。

`.2f` 是本次 Python Decimal 默认 ROUND_HALF_EVEN 的**分析显示操作**；两值均非半点。独立精确 mile 与归档 CLI distance_m 换算的归档显示均为 7.45 / 10.26。只确认公布显示精度，不能推出 EPA 采用这种舍入方法、未舍入官方距离相等或科学误差达标。没有补造物理尺度、百分比、绝对容差或舍入政策。

来源登记仍是 EVD-004 的 EPA 日程页与 2015-10 TXT/GIF URL。此离线 recheck 不重新认证 HTTP 状态、获取时间、发布链、许可或这些 URL 当前内容。归档 image-render-records.json 对 D:/数字汽车/build/epa-official-20261013 的哈希相同是历史记录；本次仅验证隔离 worktree 内的副本，不声称重测 D: 副本。

## 4. 归档真实 CLI 捕获与身份（本次没有重跑 CLI）

A/audit-cycle.py 及其 transcript/exitcode 记载一次标准库 subprocess 实际运行，exit 0；每个子进程有独立 process.json/stdout/stderr。以下原文来自这些实际进程捕获。**本次新验证的是捕获文件与 process.json 的 stdout/stderr 编码字节完全一致、八个其他/循环进程加 help 共九个记录的 executable_sha256 与 binary-identity.json 一致；本次没有独立重新观察进程退出或二进制字节。** 归档自洽不能证明日志真实，或替代新运行。

归档身份：`D:/数字汽车/build/vehicle_cli.exe`，SHA-256 `c55deaea5d60e7b3c87b4a1b9149d7a732ea0c87b9bafa272bcc79979fec28e8`，11214979 字节，last-write UTC `2026-10-13T15:37:11.4687025Z`。FileVersion/ProductVersion 均空；相邻 VERSION 为 `DigitalVehicle 0.1.0` / `git 52e2d23`。归档 source_head=`7be82268d0e54a839e1f03d4e1aa59c1bd5f55d3`，rebuild_performed=false；配置时 git 标签陈旧，不能绑定此二进制到该 HEAD。

归档 preflight 与 final-source-check 记录 `git diff --exit-code 7be8226 -- CMakeLists.txt src include adapters` exit 0；source-byte-comparison 52 项中 5 项不同，source-newline-differences 记为 Chrono 路径仅换行差异。借用 CMakeCache/Ninja 文件确实写 Debug、MinGW `V:/tools/qt/Tools/mingw1310_64/bin/g++.exe` 与 `V:/` 源路径。这些是已读构建记录，不是本次跨目录源比对或构建证明。本次没有改盘符映射。

EVD-004 历史二进制记录 `c1f63eb1d5e3b9b4bef46d6013e14a637a6248964a401954b3a26fc586de82a9` 与本次所读归档二进制身份不同；不能把两者悄悄合并为同一次执行，也不能从当前归档证实历史二进制。

两个归档 argv（cwd=R）：

```text
D:\数字汽车\build\vehicle_cli.exe --cycle-energy C:\Users\94720\.codex\worktrees\president-cycle-20261014\数字汽车\car-data\epa\cycles\uddscol.txt --road-load 0,0,0 --mass 1
D:\数字汽车\build\vehicle_cli.exe --cycle-energy C:\Users\94720\.codex\worktrees\president-cycle-20261014\数字汽车\car-data\epa\cycles\hwycol.txt --road-load 0,0,0 --mass 1
```

UDDS 归档 UTC `2026-10-14T01:02:27.400791+00:00`，exit 0，stderr 空；`A/udds.process.json` + `A/udds.stdout.txt` 原文：

```text
cycle_sha256=cc9f3edf2f0626976a6552d9f5c88867e1805ed3f321df9ec943a3e0353687b6
duration_s=1369
distance_m=11990.238656
positive_J=2098.4299502284798
negative_J=-2098.4299502284798
positive_J_per_m=0.17501152482719023
scientific_validation=unvalidated
```

HWFET 归档 exit 0，stderr 空；UTC 与完整 argv 保留在 `A/hwfet.process.json`，`A/hwfet.stdout.txt` 原文：

```text
cycle_sha256=e48e278a40312dfe84d31b5f448b601e7046c72487a6a20d3db1d4f85fb3e10a
duration_s=765
distance_m=16506.549663999998
positive_J=1164.9290889758724
negative_J=-1164.9290889758724
positive_J_per_m=0.070573748765711306
scientific_validation=unvalidated
```

cycle_sha256 与本次原始 TXT 新测哈希分别相等；图注 T 与新复算/归档 CLI 的整数秒数分别相等。输出没有模型/backend 版本，也没有本次循环能量运行的完整车辆 manifest；未制造 manifest，不声称 replay 覆盖。

归档 `--help` exit 0，明确写 wheel-end energy / no efficiency, regeneration or 5-cycle adjustment；`--version` exit 2、stdout 空、stderr=`Configuration error: Missing value for --version`。对应 `A/help.*`、`A/version-option.*` 均读到并核对捕获字节。

## 5. 两个 HWFET 打印字符串已按层次解答

本次脚本重新对两个 literal 作精确 Fraction 与 float64 运算（输出见 S/rederive.stdout.txt）：

- DATA_DOWNLOADS 打印及原始数据精确积分：`16506.549664`。
- EVD-004 历史 CLI 与本次所读归档 CLI 打印：`16506.549663999998`。
- 作为精确十进制，两者**不相等**，前者减后者=`1/500000000000 m = 2E−12 m`。
- 两个字符串分别解析为 IEEE binary64，均为 `0x1.01ea32db1e9f2p+14`，其精确分数均为 `2268642911253753/137438953472`，binary64 差为 0。

所以是「不同十进制字符串映射到同一 binary64」，不是「两个字符串本来相同」，也不是「精确积分等于 binary64 有理数」。保留两种写法，不选择方便的写法充作未公布的官方米数。这与 A/hwfet-printed-strings.json 独立相符。

## 6. 恶意输入归档审计与发现

本次读取全部五个 fixture 的内容，并用 rederive.py 核对各自 process JSON 与 stdout/stderr 文件字节一致；未重新执行 A4 测试。共同历史命令结构为 `D:\数字汽车\build\vehicle_cli.exe --cycle-energy <fixture> --road-load 0,0,0 --mass 1`，完整 fixture argv 位于各 `A/<name>.process.json`，指向历史 scratch `C:\Users\94720\AppData\Local\Temp\vehicle-execute-20261014.e3bG9K\cycle\<name>.txt`。不以 S 中的新文件冒充该路径的历史输入。

| 场景 / A 中前缀 | 读到的 fixture（换行用分号表示） | 归档 exit / stdout | 归档 stderr 核心原文 |
|---|---|---|---|
| missing-unit | `time speed;0 0;1 1` | 2 / 空 | `line 2: numeric row before a speed unit declaration` |
| nonincreasing-time | `mph;0 0;0 1` | 2 / 空 | `line 3: time must be strictly increasing` |
| negative-speed | `mph;0 0;1 -1` | 2 / 空 | `line 3: speed must be nonnegative` |
| nonfinite-speed | `mph;0 0;1 nan` | 2 / 空 | `line 3: expected a finite number` |
| insufficient-samples | `mph;0 0` | 2 / 空 | `line 3: at least two samples required` |

每项证据为 `A/<name>.fixture.txt`、`.process.json`、`.stdout.txt`、`.stderr.txt`；非空 process JSON 和 stderr 支撑历史拒绝记录，空 stdout 不单独支撑完成结论。

归档发现：`A/P0-4-manual-qa.md` 提到额外 `artifact-inventory.json`，但本次完整读取的目录中不存在该文件。不得把该路径当作已有证据；本次自己的 `S/archive-inventory.json` 另有实际内容，也不冒充归档中的缺失文件。此外 `REQ-003 §6` 仍登记原始文件「缺失」，与本次实际读到的原始 TXT 不一致；只记录事实，不编辑 REQ。

## 7. 验证 ledger、限制与清理回执

| 成功条件 / 确切场景 | 本次 invocation | 二元可观察结果 | 实际产物 |
|---|---|---|---|
| 全归档字节读取与证据清点 | §2 的 rederive.py | 64 项完整读取，inventory 非空；缺失 artifact-inventory.json 已报 | S/archive-inventory.json；S/archive-full-read.txt |
| UDDS/HWFET 原始数据独立复算 | §2 的 rederive.py | exit 0；两套各五项 exact_fraction 全 true | S/rederived.json；S/rederive.stdout.txt；S/rederive.exitcode.txt |
| 原始图与已存 PNG / 原图副本 | §3 的 pixel-recheck.ps1 | exit 0；两图 ARGB mismatch=0；原图/副本哈希相同 | S/pixel-recheck.json；S/pixel-recheck.transcript.txt；A 两个非空 PNG |
| 图注读取 | §3 两次 view_image(detail=original) | 像素可见 1369/7.45 与 765/10.26 | A/uddsdds.pixels.png；A/hwfetdds.pixels.png；本文件 §3 |
| 实际 CLI 历史捕获审计 | §2 的 rederive.py | 九项 process/stdout/stderr bytes_equal=true；归档 executable hash 自洽 | S/rederive.stdout.txt；A/*.process.json 及 raw stdout/stderr |
| HWFET 字符串问题 | §2 的 rederive.py | 精确十进制差非零；binary64 相等 true | S/rederive.stdout.txt；本文件 §5 |
| 文档 whitespace | `git diff --check`，另用空文件对新增文档执行 `git -c core.autocrlf=false diff --no-index --check` | 普通检查 exit 0；no-index exit 1（新文件与空文件不同），无 whitespace 诊断；新文档未因 untracked 而漏检 | S/diff-check.txt |
| 保护历史 EVD/REQ，记录写入集合 | Get-FileHash 前后核对；git status --short | EVD-004/REQ-003 哈希不变；本 lane 仓库写入仅此文档 | S/protected-input-hashes.txt；S/final-verification.txt |
| 清理 | 清点本 lane 自有文件并保留证据；不创建 fixture、缓存、映射或后台进程 | 无待清理运行资源；证据目录有意保留 | S/cleanup-receipt.json |

仍无法核实：未舍入官方距离、官方 EPA 舍入规则；网络来源/许可/获取链；归档日志真实性、新观察 CLI 退出码、D: 原始二进制当前哈希及历史 EVD-004 二进制身份；二进制与源码 HEAD 的完整构建链；车辆身份/Drive Code、轮胎、试验质量、Target/Set 系数、标定、效率、燃料/电池、实际再生、标签/D3 对比和冻结科学验收。退出 0、图像一致、精确积分互相一致不能解除这些缺口；本次不作对外车辆精度声明。

清理回执：S 只保留命令脚本、输出、结果、归档清点与核对记录供父级复核；没有生成恶意 fixture、安装依赖、启动后台服务或改变驱动器映射，因而无运行资源要关闭。没有删父级/其他 lane 文件。A/scratch-cleanup-receipt.json 是历史 cycle lane 的五 fixture 清理记录，不作为本次清理证明。S/cleanup-receipt.json 是本次单独清点回执。仓库最终交付只有本文件；D: 原目录未编辑。证据保留目录未删除，避免将缺失证据报成完成。
