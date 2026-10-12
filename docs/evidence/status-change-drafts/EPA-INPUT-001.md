# EPA-INPUT-001：第一张证据卡输入就绪评估（状态变更草案）

| 字段 | 内容 |
|---|---|
| 编号 | EPA-INPUT-001（状态变更草案，不是对比证据卡，不替代 EVD-002/003） |
| 作者 | twin-validation-pm，2026-10-13 |
| 对应需求 | REQ-001 第一张卡的输入前置；REQ-003 A5 只标边界，本文件不判其通过 |
| 结论 | **未验证**。这些输入不能解锁第一张证据卡，也不能把任何 XLSX 单元格写入参数 |
| 建议 | 科学验收状态全部维持。本草案不授权 vehicle-lead 改状态 |

只评估输入就绪。不复核方法数学，不运行能耗，不调参，不新造门槛，不把 `assumed` 带宽覆盖写成 ≤5% 通过。文件已下载或具备全权限，都不等于车辆身份已满足。

## 1. 已核对与未做

已读角色说明、证据模板、`ACCEPTANCE_CONDITIONS.md` §4、`PRD.md` §5.1.1 与 §7.1、`BASELINE_PARAMETERS.md`、`DATA_DOWNLOADS.md`、EVD-001 与 EVD-002/003 方法草案、ACC-REV-001。确认 XLSX 路径存在且文件头为 ZIP（`PK`）。按 `id` 定位 `vehicles.csv` 两行。读了循环文件头尾。23 行候选来自父解析 TSV，保留其 `xlsx_row` 与单元文本。

未做：重开 Sheet1、重算 SHA-256、全表扫描、单位换算、行选择、填参、对比运行、追逐 2024 字段定义或官方解释。父解析未在本门禁从 XLSX 再提取，故单元格足以拒绝填参和开卡，不足以当作已复核的 `official_spec` 转录。

父解析件（仓库外，派生提取，不是官方原件）：`C:\Users\94720\.copilot\session-state\114c4cc0-6942-4321-b644-6af775e21099\files\epa-2024-candidate-rows.tsv`。表头 1 行 + 数据 23 行。父代理标明工作表为 Sheet1；本门禁未独立确认工作表名。

## 2. 证据等级

| 等级 | 对象 | 能否支撑对比 |
|---|---|---|
| 官方原件（本门禁未重算哈希） | `car-data/epa/test-car-list/24-testcar-2025-05.xlsx`；`cycles/uddscol.txt`；`cycles/hwycol.txt`；`vehicles.csv` | 否。原件存在 ≠ 行已选定 ≠ 身份已连接 |
| 已记录哈希（只核对与既有登记字符串一致） | XLSX `e3a5378fa5e6820861d705e36fd2f2046234be8d050026bcfde29f0b8e63a6f9`；UDDS `cc9f3edf2f0626976a6552d9f5c88867e1805ed3f321df9ec943a3e0353687b6`；HWFET `e48e278a40312dfe84d31b5f448b601e7046c72487a6a20d3db1d4f85fb3e10a`；vehicles.csv `33e3caeb63f7161b4d46036b6d3cb48f50d4497e23cdb3d0b2f7ec15b7ac770a` | 不是测量，也不是身份证明 |
| 派生提取 | 上述 23 行 TSV | 不能单独入库 |
| 派生统计 | DATA_DOWNLOADS §2.1：UDDS 1370 样本 / 1369 s / 11990.238656 m；HWFET 766 样本 / 765 s / 16506.549664 m | 不是 EPA 公布距离，不是 A5 通过，不是车辆测量 |
| 身份未知 | id 47909/46656 与 XLSX 无已核实 model index | 禁止当成同一试验车 |
| 方法未冻结 | EVD-002/003 方法草案、ACC-REV-001 | 不是已批准合同。现行合同只有 ACCEPTANCE §4 |

许可：`car-data/README.md` 将 EPA/fueleconomy.gov 记为美国联邦政府公开数据，建议署名。该说明覆盖 `vehicles.csv`。XLSX 与循环的 URL 在 DATA_DOWNLOADS；README 清单日期为 2026-10-11，未逐文件列入新原件。公开数据许可不是车辆身份授权，也不是整车验证授权。

`car-data/epa/test-car-list/` 只有该 XLSX。DATA_DOWNLOADS §1 所引字段定义 PDF 标题为 model years 2000–2009，不能当作 2024 定义。ETW 是否为与 Target 系数配套的测功机惯量、Target 与 Set 哪一套是试验设定、电力试验 `RND_ADJ_FE`（单位 MPG）能否换成 kWh/mi，均未由本门禁取证。不推测。

## 3. 身份

对照身份取 STRATEGY §5 / BASELINE §5：美国 2024 Tesla Model 3 RWD，以及美国 2024 BMW 330i Sedan 后驱。轮胎未冻结。参数文件不读入动力学。

`vehicles.csv` 共 50409 行。只定位已引用 id，不声称它们是唯一的 2024 同名行。

| 项 | id 47909，文件第 41680 行 | id 46656，文件第 40291 行 |
|---|---|---|
| 年款 / 配置 | `year=2024`，`Tesla`，`Model 3 RWD`，`Midsize Cars`，`atvType=EV`，`mfrCode=TSL`。市场“美国”来自数据集与战略决定，不是该行市场列 | `year=2024`，`BMW`，`330i Sedan`，`baseModel=3 Series`，`Compact Cars`，`mfrCode=BMX` |
| 驱动 | `Rear-Wheel Drive` | `Rear-Wheel Drive` |
| 动力标签 | `Automatic (A1)`；`evMotor=192 kW ACPM 3-Phase` | `Automatic (S8)`；`displ=2.0`；`cylinders=4`；`tCharger=T`；`Premium Gasoline` |
| 轮胎 / 质量 / A/B/C | 均无列 | 均无列 |
| 标签量（不新增参数） | `combE=25.4472`，`cityE=24.1353`，`highwayE=27.0506`，`range=272`，`UCity=199.5`，`UHighway=178.0` | `city08=25`，`highway08=34`，`comb08=29`，`UCity=32.8405`，`UHighway=49.722` |
| 与 XLSX 的键 | 无 Test Vehicle ID、config、test number 或 model index | 同左 |

反例，不扩大身份：第 41679 行 id 47908 为 `Model 3 Long Range AWD`，`All-Wheel Drive`，`UCity=195.1`，`UHighway=176.7`。第 40292 行 id 46657 为 `330i xDrive Sedan`，`All-Wheel Drive`。

DATA_DOWNLOADS §1“筛 id 46656/47909 行”不是已证明连接，不得执行成填参。

观察到但禁止用作身份键：id 47909 的 `UCity=199.5`、`UHighway=178.0` 与行 3262/3263 的 `RND_ADJ_FE` 199.5 / 178 在显示精度上相同；id 47908 的 195.1 / 176.7 与行 3250/3251 同样相同。这不是公布的连接键。用参照油耗选输入行，就是事后挑选子集。id 46656 的 `UCity=32.8405`、`UHighway=49.722` 不等于行 37–41 的任一 `RND_ADJ_FE`（32.9、50.4、33.4、31.2、46.2）。禁止四舍五入后宣称相同。`Rated Horsepower` 与 `evMotor` 是不同字段；本门禁不做换算，不把接近当成同一电机。

## 4. Sheet1 候选差异（23 行都未入选）

单元文本来自父解析 TSV。系数单位是 lbf、lbf/mph、lbf/mph²，不是 SI。这些行的 `FE_UNIT` 都是 `MPG`，表头没有 kWh/mi 列。空的 ADFE 试验重量列为空。

Tesla 共同字段：2024；Tesla / TSL；Car；Displacement `1E-3`；Transmission `A` / Automatic / 1 挡 / Lockup `N`；Overdrive `1` / `No gear ratio < 1`；ETW `4250`；Axle Ratio `1`；Shift Indicator `1` / `Not eqipped`；Originator `MFR`；Analytically Derived FE `No`；Fuel `62` / Electricity；Configuration `#` `0`。

| xlsx_row | 车型名 | Test Vehicle ID | HP | Engine / Testgroup | Drive | N/V | Test Number | Procedure / Category | RND_ADJ_FE | Target A / B / C | Set A / B / C |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3250 | Model 3 Long Range AWD | 3D224-649671 | 370 | L23 / RTSLV00.0L23 | A / All Wheel Drive | 115 | RTSL10083324 | 81 CD UDDS / CD | 195.1 | 30.98 / 0.15959999999999999 / 1.41E-2 | -0.52 / 9.2600000000000002E-2 / 1.41E-2 |
| 3251 | 同上 | 同上 | 370 | 同上 | 同上 | 115 | RTSL10083325 | 84 CD Highway / CD | 176.7 | 同 3250 | 同 3250 |
| 3252 | Model 3 Long Range AWD-E | 3D224-758491 | 397 | L23 / RTSLV00.0L23 | A / All Wheel Drive | 115 | RTSL10086298 | 81 / CD | 190.5 | 30.98 / 0.15959999999999999 / 1.41E-2 | -3.45 / 7.3400000000000007E-2 / 1.3100000000000001E-2 |
| 3253 | 同上 | 同上 | 397 | 同上 | 同上 | 115 | RTSL10086299 | 84 / CD | 173.7 | 同 3252 | 同 3252 |
| 3254 | Model 3 Long Range RWD | 3R124-782214 | 302 | L13 / RTSLV00.0L13 | R / 2-Wheel Drive, Rear | 115 | RTSL10086700 | 84 CD Highway / CD | 183 | 27.02 / 0.2873 / 1.2200000000000001E-2 | -3.87 / 0.1585 / 1.1299999999999999E-2 |
| 3255 | 同上 | 同上 | 302 | 同上 | R / 2-Wheel Drive, Rear | 115 | RTSL10086702 | 81 CD UDDS / CD | 207 | 同 3254 | 同 3254 |
| 3256 | Model 3 Performance AWD | 3D224-695495 | 510 | L23 / RTSLV00.0L23 | A / All Wheel Drive | 114 | RTSL10085991 | 81 / CD | 157.30000000000001 | 39.03 / 0.3014 / 1.43E-2 | -2.69 / 1.61E-2 / 1.29E-2 |
| 3257 | 同上 | 同上 | 510 | 同上 | 同上 | 114 | RTSL10085992 | 84 / CD | 143.80000000000001 | 同 3256 | 同 3256 |
| 3258 | 同上 | 同上 | 510 | 同上 | 同上 | 114 | RTSL10085993 | 2 CVS 75 / FTP | 空 | 同 3256 | 同 3256 |
| 3259 | 同上 | 同上 | 510 | 同上 | 同上 | 114 | RTSL10085994 | 3 HWFE / HWY | 空 | 同 3256 | 同 3256 |
| 3260 | 同上 | 同上 | 510 | 同上 | 同上 | 114 | RTSL10085995 | 86 CD 20°F FTP / CD | 28.8 | 同 3256 | 同 3256 |
| 3261 | 同上 | 同上 | 510 | 同上 | 同上 | 114 | RTSL10085997 | 95 SC03 / SC03 | 空 | 同 3256 | 同 3256 |
| 3262 | Model 3 RWD | 3R124-649670 | 257 | L13 / RTSLV00.0L13 | 4 / 4-Wheel Drive | 115 | RTSL10083348 | 81 CD UDDS / CD | 199.5 | 27.02 / 0.2873 / 1.2200000000000001E-2 | -2.36 / 0.17829999999999999 / 1.14E-2 |
| 3263 | Model 3 RWD | 3R124-649670 | 257 | 同上 | 4 / 4-Wheel Drive | 115 | RTSL10083349 | 84 CD Highway / CD | 178 | 同 3262 | 同 3262 |

不得判笔误，不得混用：

- 行 3262/3263 年款 2024、车型名 `Model 3 RWD`，但 Drive Code `4`、描述 `4-Wheel Drive`。与 id 47909 的 `Rear-Wheel Drive` 及冻结后驱身份不一致。
- 行 3254/3255 车型名 `Model 3 Long Range RWD`，驱动明确为 `R` / `2-Wheel Drive, Rear`。Target A/B/C 与 ETW 4250 lbs 和行 3262/3263 相同，但 Test Vehicle ID、HP、试验号、`RND_ADJ_FE`、Set 系数不同。道路阻力相同不是合并两台车的理由。
- 行 3250–3253、3256–3261 不是后驱基线。

BMW 330i Sedan 行 37–41 共同字段：2024；BMW / BMX；`330i Sedan`；Test Vehicle ID `FM00689`；Displacement `2`；Testgroup `PBMXJ02.0B4X`；HP `255`；4 缸；Engine `B4620O1-G20-S`；`SA` / Semi-Automatic / 8 / Lockup `Y`；Drive `R` / `2-Wheel Drive, Rear`；Overdrive `2`；ETW `3875`；Axle Ratio `2.81`；N/V `24`；Fuel `61` / `Tier 2 Cert Gasoline`。驱动文字与 id 46656 方向一致，但没有键证明同一配置，且两套系数未选定。

| xlsx_row | Config | Originator | Test Number | Procedure / Category | RND_ADJ_FE | Target A / B / C | Set A / B / C |
|---|---|---|---|---|---|---|---|
| 37 | 0 | MFR | PBMX10076007 | 31 Federal fuel 3-day exhaust / FTP | 32.9 | 44.6 / -0.126 / 1.891E-2 | 19.5 / 0.16200000000000001 / 1.487E-2 |
| 38 | 0 | MFR | PBMX10076008 | 3 HWFE / HWY | 50.4 | 同 37 | 同 37 |
| 39 | 0 | MFR | PBMX10076010 | 31 / FTP | 33.4 | 同 37 | 同 37 |
| 40 | 1 | EPA | PBMX91005150 | 21 Federal fuel 2-day exhaust (w/can load) / FTP | 31.2 | 51.5 / -0.10299999999999999 / 1.9380000000000001E-2 | 21.4 / 0.28699999999999998 / 1.502E-2 |
| 41 | 1 | EPA | PBMX91005151 | 3 HWFE / HWY | 46.2 | 同 40 | 同 40 |

不得并入后驱基线：`330i xDrive Sedan`，`FM00688`，Engine `B4620O1-G20-X`，Drive `A` / All Wheel Drive，ETW `4000`，Axle Ratio 仍 `2.81`。

| xlsx_row | Config | Originator | Test Number | RND_ADJ_FE | Target A / B / C | Set A / B / C |
|---|---|---|---|---|---|---|
| 42 | 0 | MFR | PBMX10075987 | 30.8 | 49.1 / -0.14899999999999999 / 2.001E-2 | 7 / 0.111 / 1.55E-2 |
| 43 | 0 | MFR | PBMX10075988 | 48.5 | 同 42 | 同 42 |
| 44 | 1 | MFR | PBMX10075989 | 29.6 | 56.2 / -0.127 / 2.0490000000000001E-2 | 11.6 / 9.8000000000000004E-2 / 1.6760000000000001E-2 |
| 45 | 1 | MFR | PBMX10075990 | 44.8 | 同 44 | 同 44 |

不选行的原因：后驱 330i 有两套 Target 和对应 Set，Set 与 Target 每一行都不同；同一系数上的 FTP 能耗也不止一个；方法草案按 model index 列行无法执行，且草案未冻结；现在按“更接近标签”或“EPA/MFR 优先”挑选属于事后挑选。

不得填入的其他单元格：BMW Axle Ratio `2.81` 与方法草案中的第三方 `2.813` 不是同一文本。Tesla Axle Ratio 单元格为 `1`，2024 含义未定义，不得替换 D3 另一台车的 9.04。轮胎在这 23 行和两行 CSV 中都没有。

## 5. 循环只确认结构

`uddscol.txt` 第 1 行是 UDDS，第 2 行单位 mph，文件以时间 `1369`、速度 `0` 结束，与 1370 样本 / 1369 s 一致。`hwycol.txt` 第 1 行是 HWFET，以时间 `765`、速度 `0` 结束，与 766 样本 / 765 s 一致。距离积分未重算，也未与 EPA 公布距离核对。REQ-003 A5 **没有通过**。

## 6. 不能解锁第一张卡

现行合同是 ACCEPTANCE §4：归一化误差须事先写定物理尺度；整车验证 ≤5%，状态为「阻塞：需授权参考数据」。PRD §7.1 相同。PRD §7.2：无授权参考数据时只能称未校准研究原型。

失败项：驱动冲突且轮胎、质量口径不能判断；无 model index；方法、指标、物理尺度、标定/验证划分未冻结；无对比测量、无 manifest；用 FE 接近选行会把参照量卷进输入选择。ACC-REV-001 未批准，接近验收不是现行状态，带宽覆盖不是 ≤5% 通过。EVD-002 草案中的 R1 kWh/mi 列不在已解析表头中。CTest 通过不建立科学有效性。

不写 EVD-002/003 对比卡。EVD-001 维持未验证。O-004 下载完成不等于参数可填。

## 7. 给 vehicle-lead：维持这些状态

| 位置 | 建议 |
|---|---|
| ACCEPTANCE §4「整车验证」 | 维持「阻塞：需授权参考数据」 |
| ACCEPTANCE §4 其余行与门槛原文 | 维持；不落盘 ACC-REV-001；不新造声明档 |
| PHYSICS_AERO_STATUS 开篇与 §2 参数 | 维持「未冻结 / 不构成科学有效车辆模型」 |
| PHYSICS_AERO_STATUS §2 循环能量「待 O-006/O-004」 | 现在不改该文件。若日后只改措辞，只能写成「原件已下载，身份与口径未核准，仍非车辆验证」 |
| EVD-001 | 维持未验证 |
| EVD-002/003 方法草案 | 不冻结、不执行 |
| `.params` 缺项与已有 official_spec 值 | 不改、不填 |
| BASELINE §5 表内数值 | 不改值 |

没有可供改成「已对比」的证据卡编号。本草案编号不能充当那张卡。

## 8. 下一有界任务（只提案）

另派 reference-researcher，只读、不估算：归档标题或正文写明适用于 2024 的 Test Car List 字段定义；若官方文本定义 Drive Code `4` 与 `R`，只原样摘录，不得解释成笔误，不得改用行 3254/3255；只寻找官方的 fueleconomy `id` 与 Test Car List 键对照，找不到就写「未找到」，禁止用 `UCity`/`RND_ADJ_FE` 补连接，禁止选 BMW config。记录 URL、访问日期、路径、SHA-256 后停止。不换算、不填参、不跑能耗、不改 ACCEPTANCE。完成前第一张卡保持锁定；完成后回到本角色重评输入，而不是直接开对比。

## 9. 阻塞

1. 本门禁未从 Sheet1 独立再提取单元格，也未重算哈希。
2. 行 3262/3263 驱动冲突无官方解释；不得与行 3254/3255 混用。
3. BMW 行 37–41 两套系数没有已冻结选择规则；行 42–45 不是后驱基线。
4. 无 model index 连接 id 47909/46656。
5. 2024 字段定义、轮胎、试验质量口径未就绪。
6. 方法与物理尺度未冻结；无对比测量。
7. EPA 公布循环距离未取证，A5 未通过。
