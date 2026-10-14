# EPA-SOURCE-003 v0.1：US2024 官方输入逐字段门禁（DRAFT / UNFROZEN）

| 项 | 登记 |
|---|---|
| 编号 / 版本 / 日期 | EPA-SOURCE-003 / v0.1 / 2026-10-14 |
| 授权与角色 | 已批准 NEXT_STEPS 当前周期 P0-3/P0-4；Codex 代 twin-validation-pm 撰写草案，不承担最终独立科学把关 |
| 目标 | US2024 BMW 330i Sedan RWD，fueleconomy id 46656；US2024 Tesla Model 3 RWD，id 47909。US 为项目基线决定，不伪造 API 的市场字段 |
| 结论 | **未验证；未经独立复核**。仅完成来源门禁草案；没有入选行、系数、试验质量或轮胎；不授权参数入库、车辆对比或科学状态变更 |
| 方法关联 | [VALIDATION-PATH-003 v0.1](VALIDATION-PATH-003.md)；既有 EVD-002 v0.2 / EVD-003 v0.2.1 方法仍未冻结；本文件不取代它们或 EVD-004 |

## 1. 证据链、版本与读件边界

完整读取指定研究报告、四份保留原件及 manifest、cycle 目录所有文件、EVD-004、EPA-INPUT-001、EPA-SOURCE-002、BASELINE、REQ-003/005、DES-009、EVD-003 方法 v0.2、DYNAMIC_FUEL_MODEL、PRD §5.1.1/§7.1、ACCEPTANCE §4 与 `.github/skills/parameter-calibration/SKILL.md`。另读 EVD-002 方法 v0.2 以保持 EV 候选路径边界。并行agent随后修订EVD-003到v0.2.1，本轮只读核对差异并在VALIDATION-PATH的L4引用中刷新哈希；不改对方文件。旧报告均作待核输入；本轮重算原件哈希、重新开 Sheet1（4278 行含表头）、解析两份 XML 和 36 页 PDF，并独立复算循环和核对像素，未把旧报告的 PASS 当本轮测量。

保留的 Tesla PDF 在 `%PDF-` 之前有 36 字节前导内容。直接交给现有 pypdf 6.10.0 失败；改为只在内存中从 PDF 签名开始解析后完整读取成功，**原件字节及哈希未改变**。最初显示输出还有 GBK 编码失败，最终 UTF-8 完整场景重跑 exit 0。下面 PDF 页码均为保留文件的 **1-based 物理页码**；其中 CSI 内页 1–20 对应物理页 17–36。研究报告的若干页码相差一页，不沿用：配置/轮胎在 p15，覆盖车型/官方事件表 p18，试验车/驱动/ETW/系数 p20，事件/评论 p22–25。

来源类别与门禁独立：官方原文的存在可记为来源事实；未核准的车型输入不提前标为可用 `official_spec`，未知值写 **缺失 / unresolved**。未来参数仍须只用 official_spec/measured/calibrated/estimated/assumed 五类，逐项保存原单位、口径、适用域、许可、不确定度。哈希不是认证、许可或批准。

### 1.1 引用索引（每个 S 引用展开为 URL + 访问日期 + 原始 SHA-256 + 定位）

S1–S4 原件根：`build/next-cycle-20261014/official-sources/`；研究者网络获取日 2026-10-14，本轮本地访问/复算日亦为 2026-10-14，不声称本轮重新取得这四份 HTTP 响应。S5–S11 是本轮一次性核对已引用官方说明，2026-10-14 HTTP 200；原始响应在 `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/`，没有扩展无界检索。

| 引用 | 官方 URL | 访问日 | 原件 / bytes / raw SHA-256 | 定位 |
|---|---|---|---|---|
| S1 | [fueleconomy-46656.xml](https://www.fueleconomy.gov/ws/rest/vehicle/46656) | 2026-10-14 | `build/next-cycle-20261014/official-sources/fueleconomy-46656.xml` / 2848 / `591a2efba26cccf2f2209353de3ebca43ef8c9dd1baf3051344a4f22e1c3c25e` | line 1; XPath 见逐字段表 |
| S2 | [fueleconomy-47909.xml](https://www.fueleconomy.gov/ws/rest/vehicle/47909) | 2026-10-14 | `build/next-cycle-20261014/official-sources/fueleconomy-47909.xml` / 2839 / `876729e3add45a2e65876be9bb3d8c703af7cdb4a1e72be78df0c203d1aa895c` | line 1; XPath 见逐字段表 |
| S3 | [24-testcar-2025-05.xlsx](https://www.epa.gov/system/files/documents/2025-05/24-testcar-2025-05.xlsx) | 2026-10-14 | `build/next-cycle-20261014/official-sources/24-testcar-2025-05.xlsx` / 1533005 / `e3a5378fa5e6820861d705e36fd2f2046234be8d050026bcfde29f0b8e63a6f9` | Sheet1; row/column 见逐字段表 |
| S4 | [tesla-2024-RTSLV00.0L13-csi.pdf](https://dis.epa.gov/otaqpub/display_file.jsp?docid=60742&flag=1) | 2026-10-14 | `build/next-cycle-20261014/official-sources/tesla-2024-RTSLV00.0L13-csi.pdf` / 1046851 / `80e55073181d90ba5d1a567bf7b7c9aa01f0fa972c0aecbce2755d9185a61ac3` | 物理 p15/17–25；版权 p13 |
| S5 | [ev-testing.html](https://www.epa.gov/greenvehicles/fuel-economy-and-ev-range-testing) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/ev-testing.html` / 69908 / `1b426d74fa2e1a87f239846077e88ed0f7d0e556ebdde5f9b62e378697a0496f` | raw line494；标签说明 |
| S6 | [data-license.html](https://edg.epa.gov/EPA_Data_License.htm) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/data-license.html` / 10968 / `deff40a15da6593a56f4c3bf4a975b1430c809635d382da95cb9dbd3da4ef052` | raw line136/141 |
| S7 | [testcar-landing.html](https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/testcar-landing.html` / 75479 / `a1dfea7fe5651faa6175bc34755881f24238741b20e1cba39d5053b3c49b2f44` | raw line412–443；2024项 raw line499–500 |
| S8 | [target-set-program.pdf](https://www.epa.gov/sites/default/files/2016-05/documents/epact-v2-e89_program_design_data_collection_420r13004-appendix-o.pdf) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/target-set-program.pdf` / 2240662 / `7688775fa469e4b62355663b63fd9a6bcb9b4a5b57a6150ce9e28a4ce1834153` | 物理 p27；§2.4.4/Table9；复制限制 p2 |
| S9 | [copyright-policy.pdf](https://www.epa.gov/system/files/documents/2023-02/posting_copyrighted_works_on_epa_website_policy.pdf) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/copyright-policy.pdf` / 215638 / `071eaeabb3f666321c68da5bc4feeac94f5c17841544a07d23ffcf6c761e9c0d` | 物理 p2–3；§6/§9 |
| S10 | [label-47909.html](https://www.fueleconomy.gov/feg/noframes/47909.shtml) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/label-47909.html` / 35550 / `cbfdd5d1676139801a43790190c7049f699c1ab680113facce4b2408254e0797` | raw line505/526–553 |
| S11 | [label-46656.html](https://www.fueleconomy.gov/feg/noframes/46656.shtml) | 2026-10-14 | `.omo/evidence/twin-validation-pm-p0-3-p0-4/sources/label-46656.html` / 35521 / `21d93791701c75b81e0e3ad5e8027adcfccb52cc72609a4f7f89696e056339b1` | raw line505/526–554 |
| S12 | [uddscol.original.txt](https://www.epa.gov/sites/default/files/2015-10/uddscol.txt) | 2026-10-14（本地读取；本轮未HTTP重取） | `build/next-cycle-20261014/cycle/uddscol.original.txt` / 12611 / `cc9f3edf2f0626976a6552d9f5c88867e1805ed3f321df9ec943a3e0353687b6` | line1–1372；时间/速度原 token |
| S13 | [hwycol.original.txt](https://www.epa.gov/sites/default/files/2015-10/hwycol.txt) | 2026-10-14（本地读取；本轮未HTTP重取） | `build/next-cycle-20261014/cycle/hwycol.original.txt` / 7266 / `e48e278a40312dfe84d31b5f448b601e7046c72487a6a20d3db1d4f85fb3e10a` | line1–768；时间/速度原 token |
| S14 | [uddsdds.original.gif](https://www.epa.gov/sites/default/files/2015-10/uddsdds.gif) | 2026-10-14（本地读取；本轮未HTTP重取） | `build/next-cycle-20261014/cycle/uddsdds.original.gif` / 7698 / `3a87f73e8ecb4d24ef77fd52b2b4aa6fdaa099886c9561bebdeb0e413124a4a8` | 523×275 像素；顶端 Length/Distance 图注 |
| S15 | [hwfetdds.original.gif](https://www.epa.gov/sites/default/files/2015-10/hwfetdds.gif) | 2026-10-14（本地读取；本轮未HTTP重取） | `build/next-cycle-20261014/cycle/hwfetdds.original.gif` / 5666 / `e6103581acabf959613c79b6f1607f8c6fa600510925332a414457ebe4550a49` | 523×275 像素；顶端 Length/Distance 图注 |

S1/S2 XML 均仅一行，精确定位用 line 1 + XPath，避免把格式化派生行当原件行号。S3 定位用 Sheet1 的实际 Excel 行/列；所有候选均仅记录。HTML 行号按保存原始响应的换行计数。派生提取 `workbook-rows.json`、`tesla-full.txt` 不替代原件哈希。

## 2. 标签身份与事件连接：分别判定，不用油耗补键

| 字段门 | BMW id 46656：已建立的事实 | Tesla id 47909：已建立的事实 | 未决边界 / 放行条件 |
|---|---|---|---|
| 标签身份 | S1 line 1 `/vehicle/{id,year,make,model,drive,trany}`：46656、2024、BMW、330i Sedan、Rear-Wheel Drive、Automatic (S8) | S2 同 XPath：47909、2024、Tesla、Model 3 RWD、Rear-Wheel Drive、Automatic (A1) | 只确认标签身份；不确认事件轮胎、质量、动力图或市场列 |
| 其他标签字段 | S1 line 1 `/vehicle/{displ,cylinders,tCharger,fuelType1}`：2.0、4、T、Premium Gasoline；`{city08,highway08,comb08}`：25/34/29（MPG 口径由 S11 原件 line 526–554 确认） | S2 line 1 `/vehicle/{evMotor,range,city08,highway08,comb08}`：192 kW ACPM 3-Phase、272、140/125/132；MPGe/标签 kWh 单位见 S10 line 526–553 | 电机字符串不是持续/峰值扭矩或效率图；range 原 token 不是事件 DC 可用电量；禁止从峰值反推完整图 |
| emissions efid | S1 line 1 `/vehicle/emissionsList/emissionsInfo/efid`：RBMXJ02.0B4X | S2 相同 XPath：RTSLV00.0L13 | efid 本身不是 Test Vehicle ID；必须继续核对型号/配置/事件 |
| 工作簿实际试验组 | S3 I37:I41：PBMXJ02.0B4X；F37:F41：FM00689；G37:G39=0，G40:G41=1 | S3 I3262:I3263：RTSLV00.0L13；F3262:F3263：3R124-649670；G3262:G3263=0 | BMW **unresolved**：R/P 前缀不同，不等同，不推断跨年沿用；需官方 crosswalk |
| 官方事件链 | S3 AA37:AA41 与 AB37:AB41 仅列候选，见下表 | S4 p17–18：2024 RTSLV00.0L13 包含 RWD 和 Long Range RWD；p20–21：Model 3 RWD / 3R124-649670 / config 0；p22/p24：RTSL10083348/349。S3 F/G/I/AA3262:3263 与之精确相符 | Tesla **部分建立**：label efid→试验组→报告中 RWD 试验车/config/事件有来源链；组同时覆盖两车型，不能只用 efid 唯一选行。最终 label 配置/子配置/轮胎→事件 crosswalk 仍 **unresolved**，驱动冲突也未解 |

BMW 五个事件均不入选；每项引自 S3 同行 E/F/G/I/AA/AB/AH/AI/AL：

| Sheet1 行 | Config / Originator | Test Number | 程序文字 / Category |
|---|---|---|---|
| 37 | 0 / MFR | PBMX10076007 | 31 / Federal fuel 3-day exhaust / FTP |
| 38 | 0 / MFR | PBMX10076008 | 3 / HWFE / HWY |
| 39 | 0 / MFR | PBMX10076010 | 31 / Federal fuel 3-day exhaust / FTP |
| 40 | 1 / EPA | PBMX91005150 | 21 / Federal fuel 2-day exhaust (w/can load) / FTP |
| 41 | 1 / EPA | PBMX91005151 | 3 / HWFE / HWY |

S3 E3254:E3255/F3254:F3255/AA3254:AA3255 是 Model 3 Long Range RWD、3R124-782214、RTSL10086700/702，不能替换 47909 的候选事件。既不按名称/相同系数，也不按 MFR/EPA 优先、时间或接近标签的 mpg 选行。

## 3. 逐字段 official-input gate

| 门 ID / 字段 | 原件实际建立的内容（精确定位） | 仍 unresolved / 禁止推断 | 责任人及关闭证据 |
|---|---|---|---|
| G01 BMW label→event | S1 efid 与 S3 I37:I41 是不同字符串；候选 ID/config/event 见 §2 | 缺 46656→FM00689/config 0或1/具体事件与轮胎连接；不等同 RBMX 与 PBMX | reference-researcher 收集，EPA OTAQ 提供、用户负责外部联系；需有日期/哈希/页或键的官方 crosswalk 或明确纠正 |
| G02 Tesla 最终配置连接 | S2→S4 p17–25→S3 3262/3263 支持上述部分链；S4 p15 的配置页却写 **3R024-649670**，p20 是 **3R124-649670** | 两 ID 不等同；未证明 p15 的子配置/轮胎实际属于这两个事件；不能由相同 Target 推导 | 同 G01；需官方解释 3R024/3R124 差异，并给 47909→完整配置/子配置→事件的键链 |
| G03 Drive System Code 2024 语义 | S3 R37:S41 为 R / 2-Wheel Drive, Rear；R3262:S3263 为 4 / 4-Wheel Drive；S4 p18 覆盖车型是后驱，p20 测试 Drive Mode 是 4-Wheel Drive，p22/24 另有 4WD Test Dyno=Yes | 2024 工作簿全局代码定义未取得；测功机类型与车辆驱动模式不是已证明同义；Tesla 冲突仍 **unresolved**，不判笔误 | EPA OTAQ 官方 2024 定义 + 针对此事件驱动字段的书面解释/更正；reference-researcher 归档，twin-validation-pm 重评 |
| G04 ETW 名称/单位与质量 | S3 V1 明示 Equivalent Test Weight (lbs.)；V37:V41=3875，V3262:V3263=4250；S4 p15/p20 区分 ETW 4250、curb 3891，p15 loaded 4191，单位 lb/pounds | 字段名/报告单位成立；2024 推导、惯性等级、旋转惯量/燃油载荷及模型等效质量关系 **unresolved**。ETW 不复制为整备/试验车辆质量；也不采用上述 curb 数字填参 | EPA OTAQ 给 2024 ETW/惯性等级定义及匹配事件设定；physics-architect 给经批准质量适配；用户/数据持有人提供可追溯实际质量/载荷，PM 核准 |
| G05 Target / Set | S3 BC1:BH1 给 Target/Set A/B/C 和 lbf、lbf/mph、lbf/mph**2；S4 p20 分列两组。S8 p27（印刷 p18）§2.4.4/Table9 展示历史项目由目标道路负荷导出测功机设置的区别 | S8 是历史项目的角色说明，不是 2024 全局定义/行选择规则。道路目标还是事件测功机复现必须事前点名；BMW 两套配置和每套 Target/Set 均不选；测试台内部损失不能当道路阻力再施一次 | EPA 2024 事件设置/适用定义；physics-architect 给道路/测功机场景唯一施力与惯量设计；PM 冻结匹配参照角色后方可另案核准输入 |
| G06 BEV CD 程序/原单位 | S3 AH/AI/AJ/AK/AL3262:3263 明示 81 Charge Depleting UDDS、84 Charge Depleting Highway、62 Electricity、CD；AT3262/3263=199.5/178，AU=MPG。S4 p22/24 一致，测试日期 11/14/2023、原车型年2024见 p20 | 程序名称可确认；AT/AU 的 2024 BEV MPG 计算/调整状态/量纲映射 **unresolved**。不能改叫标签 MPGe、kWh/mi，不能拿数值吻合补身份键 | EPA OTAQ 提供 AT/AU 定义、CD/MCT/各 phase 的计算与调整程序及数据 lineage；reference-researcher 归档 |
| G07 wall-AC 标签边界 | S10 line 526–553 标 MPGe、33.7 kWh/gal-equivalent、25 kWh/100 miles；S2 line1 `cityE/highwayE/combE` 原 token 24.1353/27.0506/25.4472。S5 line494 明确 EPA MPGe 含 Level2 AC 的 EVSE/车载充电损失，测量至墙插 | 标签 wall-AC 边界成立；API 原 token 不成为 DC 消耗。缺事件到该 label 的调整/加权/充电/附件映射，不能把 wall-AC 与 onboard-DC 直接比较 | EPA/数据持有人给同事件、同口径充放电与调整计算链；physics-architect 设计电驱/再生/附件/充电模型；PM 在运行前锁定墙端参照 |
| G08 onboard-DC 评论值与假数据 | S4 p23 Manufacturer Test Comments 列 UDDS phase DC Wh/mi（weighted 149.6），p25 Highway DC Wh/mi（average 167.7）；p22/24 Integrated DC KW-HRS=0、Recharge Event Energy=68.879 kWh，而评论 p23/25 将 KW-HRS 标为 dummy | 原文评论声明的 DC 指标存在，尚未批准为参考列；不能用 dummy/0 填可用电量或 DC 总量，不能自动把 recharge 68.879 当可比消费。原始时序、phase 权重/积分域、SOC修正、测量不确定度/可用能量定义仍 **unresolved** | Tesla/EPA 或授权数据持有人给可追溯 DC 时序、MCT phase 与权重、实际里程/时间、SOC校正、量纲和不确定度；PM 锁定评论字段或新的明确列 |
| G09 事件轮胎 / 子配置 | S4 p15 为 Model 3 RWD config0：base subconfig0 235/45R18，subconfig1 235/40R19，并列不同 Target；p15 ID 为3R024。S3 全部表头 A1:BO1 无 tire 列 | Tesla 只有配置层候选，事件层 **unresolved**；BMW 对应官方认证资料/事件轮胎 **缺失**。不按系数一致选18寸，不按销售量说明代替事件记录 | Tesla/BMW/EPA 官方事件 build sheet 或可追溯授权试验记录，带轮胎规格/状态/压力、子配置和事件键；用户取得，researcher核对，PM判门 |
| G10 单文件 reuse | S6 line136/141 的一般 EPA 产出数据声明附例外/metadata限制；S9 p2–3 区分第三方作品及权限范围；S4 p13（亦其他制造商页）存在 Tesla 2022 版权声明；S8 p2 另有 SwRI 复制限制 | 一般公开数据声明不是每个 API/XLSX/制造商 PDF 的统一许可。单文件/附件再发布与衍生使用条款 **unresolved**；不凭 EPA 域名授权打包重发 | 用户/数据授权负责人向 EPA/对应权利人核准每文件/附件的内部分析、摘录、衍生与再发布范围、署名和限制；PM 建逐文件许可账本。当前只保留内部审计快照 |

Target/Set 只记录差异，不选择：S3 BC37:BH39 原值为 Target 44.6/-0.126/0.01891、Set 19.5/0.162/0.01487；BC40:BH41 为 Target 51.5/-0.103/0.01938、Set 21.4/0.287/0.01502；BC3262:BH3263 为 Target 27.02/0.2873/0.0122、Set -2.36/0.1783/0.0114。原单位依各列头，未换算为参数。S3 W37:W41=2.81、W3262:W3263=1 仅是 Axle Ratio 单元格，不认定车型实际传动比；不与 EVD-003 历史候选 2.813 或 D3 数据合并。

### 3.1 逐文件复用账本（当前均不签再发布许可）

| 原件 | 已读条款依据 / 当前范围事实 | 未决权限与关闭证据 / owner |
|---|---|---|
| S1 id46656 XML | 原响应 line1无单文件license元素；S6 line136/141仅一般EPA数据声明 | API响应自身许可/署名/衍生与再发布范围 unresolved；用户授权负责人取得DOE/EPA适用条款，PM归档 |
| S2 id47909 XML | 同上；不由S1自动覆盖S2 | 同上，独立登记文件/hash与适用条款 |
| S3 2024 workbook | 本轮读取工作簿Sheet1全表，无取得此文件特有license附件；S7只提供下载，S6是一般政策 | 内部分析/衍生数值/原件再发布及metadata限制 unresolved；EPA数据负责人回复与适用原件，用户/PM留档 |
| S4 Tesla certification report | p13的制造商页有Tesla版权；S9 p2–3的权限范围说明不把EPA发布许可转授给下游 | 制造商附件与CSI页须分别确认摘录/衍生/再发布范围；Tesla/EPA/用户授权负责人书面范围→PM账本 |
| S12 UDDS txt | 原文line1–1372是日程数据，不含已取得的独立再发布条款；S6一般声明不替代逐文件核准 | EPA适用许可/metadata与署名原件；用户授权负责人/PM |
| S13 HWFET txt | 原文line1–768同上，与S12分文件记录 | 同上，不从车辆CSV说明移植许可 |
| S14 UDDS GIF | 全图像是官方归档日程图；本轮核对像素不是reuse判定 | 图像/衍生PNG/发布范围与署名，EPA适用条款或确认；用户授权负责人/PM |
| S15 HWFET GIF | 同S14，保留独立raw hash | 同上，逐文件绑定，不将一般政策称为该图授权 |
| S5/S7/S10/S11官方说明HTML | 留作内部审计快照；原文定位及S6一般政策在§1.1 | 网页整体及嵌入内容不推断统一许可；若外发/重发另核具体范围，用户授权负责人 |
| S6/S9政策原文 | 是许可边界的说明材料，不是其他文件的授权证明 | 不为其他文件签许可；政策/附件外发范围亦由用户授权负责人核准 |
| S8历史程序PDF | p2有SwRI复制限制，p27只用于角色说明 | 不将EPA-hosted等同公开域，不整份外发；用户授权负责人向权利人核准必要使用范围 |

这里只记录“尚未取得的文件特有许可”，不由未见license字样断言文件没有许可或作法律结论。科学使用还须满足身份、方法与数据门；许可事实本身不解除它们。

## 4. 尝试记录与保留缺口

2024 字典 **unresolved**：本轮 S7 raw line412–443 的 Help 只链接2000–2009与1999及以前；其2024下载项链接 S3。这是本轮页面范围的事实，**不声称世界上不存在2024定义**。历史词典不是2024证明；研究报告记录已尝试两旧定义、两个 API/标签页、docid60742、许可/政策、eCFR 600.116-12（当时访问不可用）。本轮仅核对已列原件及这些支持说明，未重试 eCFR，未做新BMW官方认证搜索，未发送外部请求。

| 旧缺口 | 本轮核对结果 | 仍保留的部分 |
|---|---|---|
| EPA-INPUT-001 原件未重开/哈希未重算 | 四份 preserved-source 哈希与字节数均逐项重新一致；Sheet1 已重开 | 不代表行已核准或模型可读参数 |
| Tesla 无任何官方连接 | 新报告原件支持 §2 部分事件链 | 完整 label配置/轮胎连接、3R024/3R124 和驱动仍未解 |
| 2024 ETW 无单位 / Target与Set不分 | 单位由2024列头和报告可读；两组角色有报告/历史实例 | 2024惯量定义、实际质量及场景选用仍缺 |
| CD 无名称与AC/DC证据 | 2024报告已明示CD程序与评论DC单位；官方说明确认标签墙端边界 | AT/AU解释、事件积分/权重/调整/充电链仍缺 |
| EVD-004 循环像素/积分未独立核对 | 本轮重新复算并实际看PNG，见 VALIDATION-PATH-003 §2 | 未舍入官方距离/舍入政策、二进制构建来源、车辆实验manifest仍缺；EVD-004历史正文不改 |

## 5. 下一外部请求（明确 DRAFT / UNSENT）

**本节仅草拟，未发送，也不是发送授权。** 责任人：用户/授权外部联系人；接收候选：EPA OTAQ 数据负责人，必要时转 BMW/Tesla/权利人。researcher 只负责将回复原始字节、日期、URL或授权记录、哈希与字段定位交回 PM。

> 请求适用于 MY2024 Test Car List 的字段定义与 id 46656/47909 的官方 crosswalk。请明确 Drive System Code/Description、ETW 的单位/推导/惯性等级与实际质量关系、Target/Set 的道路目标与具体测功机事件角色、RND_ADJ_FE/FE_UNIT 在 BEV CD 行的调整状态和能量量纲。
>
> 请说明 id46656 的 RBMXJ02.0B4X 与候选 PBMXJ02.0B4X/FM00689/config0或1/五事件是否有关联，不将前缀相似视为关联。请确认 id47909 的具体配置/子配置/事件，解释 docid60742 p15 的3R024-649670与p20的3R124-649670差异，协调后驱标签/覆盖表与4-Wheel Drive测试模式及4WD测功机字段。请给出两车各事件的实际轮胎/压力/子配置。
>
> 请提供 RTSL10083348/349 的 DC 测量、CD/MCT phase/权重/时序/距离/SOC校正/不确定度，解释评论中 dummy KW-HRS 和 recharge energy 字段，提供其与墙端AC标签的充电、附件及调整链。请逐文件/附件说明 API、2024 workbook、制造商认证页与日程文件可用于内部分析、摘录、衍生数据、再发布的范围/限制/署名。

## 6. 交付与剩余责任

G01–G10 每项的关闭证据与负责人见 §3；模型/方法/分离/尺度/批准门另见 VALIDATION-PATH-003。twin-validation-pm 接收新证据后另建版本，不在看到对比结果后改输入、子集或方法；vehicle-lead 仅在正式独立卡具备后按原流程处理状态。当前无任何科学状态升级建议。

本轮文档 QA / 原件核对证据根：`.omo/evidence/twin-validation-pm-p0-3-p0-4/`，成功场景/精确命令/二元观察/非空产物及清理实录见 `receipt.md`。该目录为执行器强制审计记录；版本化写入仅本文件与 VALIDATION-PATH-003。原 D:/数字汽车未编辑；无嵌套委派、提交、推送、合并、停机或外发。文档任务跳过实现、构建、CTest和最终独立把关，不将它们记为完成；草案保持未经独立复核。

## 7. 2026-10-15 门状态（本轮）

状态依据：仅基于 §1–§4 已记录证据，本轮无新线索、无新增外部回复；下列状态不构成科学状态升级或参数放行。复查时点统一为：**下次阶段结算或 90 天到期（取先到者；本轮尚未发送请求，90 天期限自请求实际发送日起算）**。

| 门 | 状态 | 本轮动作 | 复查日期 |
|---|---|---|---|
| G01 | UNRESOLVED（基于既有证据，无新线索） | 整理 BMW 46656 → `FM00689` / config / 事件官方 crosswalk 请求；未发送 | 下次阶段结算或 90 天到期 |
| G02 | UNRESOLVED（基于既有证据，无新线索） | 整理 Tesla 47909 完整配置/子配置/事件及 3R024/3R124 差异请求；未发送 | 下次阶段结算或 90 天到期 |
| G03 | WAITING-EXTERNAL（基于既有证据，无新线索） | 纳入 MY2024 Drive System Code 定义和 Tesla RWD/4WD 字段解释请求；未发送 | 下次阶段结算或 90 天到期 |
| G04 | WAITING-EXTERNAL（基于既有证据，无新线索） | 纳入 ETW 推导、惯性等级及实际质量关系请求；未发送 | 下次阶段结算或 90 天到期 |
| G05 | WAITING-EXTERNAL（基于既有证据，无新线索） | 纳入 Target/Set 定义、道路目标与具体测功机事件设定请求；未发送 | 下次阶段结算或 90 天到期 |
| G06 | WAITING-EXTERNAL（基于既有证据，无新线索） | 纳入 AT/AU 原名、单位、BEV CD 计算/调整及 phase lineage 请求；未发送 | 下次阶段结算或 90 天到期 |
| G07 | UNRESOLVED（基于既有证据，无新线索） | 本轮未取得标签 wall-AC 与事件口径映射的新证据；列入逐门复核 | 下次阶段结算或 90 天到期 |
| G08 | WAITING-EXTERNAL（基于既有证据，无新线索） | 本轮未取得 Tesla/EPA DC 时序、SOC/权重或 dummy 字段解释；保持既有请求边界 | 下次阶段结算或 90 天到期 |
| G09 | WAITING-EXTERNAL（基于既有证据，无新线索） | 将 BMW/Tesla 事件轮胎、压力和子配置记录纳入请求；未发送 | 下次阶段结算或 90 天到期 |
| G10 | WAITING-EXTERNAL（基于既有证据，无新线索） | DATA-REQUEST-001 明确逐文件许可确认的最小范围；未发送且未取得许可 | 下次阶段结算或 90 天到期 |

本轮请求包：`DATA-REQUEST-001.md`，状态 DRAFT/UNSENT；发送须用户授权。以上状态只记录证据追踪，不放宽冻结门槛、不确认缺失参数，也不授权数据复用。
