# issue-50：US 2024 330i Sedan RWD 与 Model 3 RWD 数据准入卡

| 项 | 内容 |
|---|---|
| 角色 | Agent-DATA-ADMISSION。本卡是数据收集和准入判定，不是科学验收，也不是独立复核 |
| 起点 | `main` `c192e6ec07e956f601236f6691958c90b2a3360a` |
| 会话 | `bc-d7daa6d4-0bdd-54aa-84ef-c57c97d60bc4` |
| run-info 模型 | `originalModelName` = `grok-4.7-high-fast` |
| 抓取日 | 2026-11-16（UTC） |
| 科学验收 | 保持 EXCLUDED。1% 细化门、2% CFD 门不改。0.1% 温度门未批准 |
| 写入 | 只新增本文件和 `tools/issue-50-coastdown-si.py`。未改 `.params`、求解器、测试、CMake、验收文档或中央状态 |

关联：#50、#45、PR #47 的 `docs/evidence/issue-45-parameter-source-matrix.md` §4–§5、#46。§4.1 的 assumed 演示值（1600 kg、0.32 m、0.65 m²、0.012 等）和 §4.3 的 1500 kg **不用于填空**。

## 1. 准入结论（先看这里）

没有选定唯一基线行。两套 BMW 系数都保留。Tesla 名称匹配行的驱动字段冲突没有改写成笔误。没有独立滑行轨迹，所以 **无保留集，G-LONG 仍 blocked**。G-TIRE 仍 blocked。

| 项 | 结论 | 原因 |
|---|---|---|
| 工作簿 ETW 的转录和 SI 换算 | 有条件准入 | 列头单位是 lb，脚本已换算。它是等效试验重量，不是整备质量，也还不是求解器质量 |
| 把 ETW 当作 `test_mass` / 整备质量 | 不准入 | 2024 惯性等级、旋转惯量和燃油载荷定义本轮未取得。Tesla 申报里 ETW 与 curb 是两个不同数字 |
| BMW 厂家页整备质量 3644 lb | 有条件准入 | 只对应抓取文本里的 255 hp、后驱、4 缸技术数据块。原始 HTML 没有保存下来，也没有前后轴荷 |
| Tesla 认证文件中的 curb / 33% curb / loaded / GVW | 有条件准入 | 字段名和车辆 ID 字符串并不完全相同，见 §6。不能当成销售手册整备质量 |
| 前后轴荷 | 不准入 | missing |
| Cd、迎风面积 A、CdA | 不准入 | missing。没有用第三方 Cd 或面积相乘 |
| 轮胎规格（单一试验胎） | 不准入 | BMW missing。Tesla 认证附件有两套子配置，且车辆 ID 与试验行不一致，不能选定 |
| 名义几何半径 | 不准入 | 只对两个未选定的规格做了空载几何计算，不是受载滚动半径 |
| 滚阻系数 / 轮胎试验 | 不准入 | missing |
| Target A/B/C 的 SI 转录 | 有条件准入 | 是这些试验行公布的目标系数。不是唯一基线，也不能再当保留集 |
| Set A/B/C 的 SI 转录 | 有条件准入为测功机设定转录；不准入为车体道路阻力 | 与 Target 分列。Tesla 的 Set A 为负。不能和 Target 各施一次 |
| G-LONG | blocked | 无保留集。身份连接、唯一系数组和独立速度轨迹都未齐 |
| G-TIRE | blocked | 无选定滚动半径、无滚阻系数、无轮胎试验或 MF 系数 |

## 2. 本轮环境与命令

| 项 | 本轮观察 |
|---|---|
| OS | Linux 6.12.113+ x86_64 |
| CPU | 4 核，`Intel(R) Xeon(R) Processor`，每核 1 线程 |
| 内存 | 观察时 `free -h`：总计 15 Gi，available 4.9 Gi。这是观察值，不推断内存是否充足 |
| 磁盘 | `/` 可用 246 G |
| 编译器 / CMake | clang 18.1.3，CMake 3.28.3。本 issue 无 C++ 改动，未编译 |
| Python | 3.12.3。脚本只用标准库 |

本 issue 无产品构建。机器时间就是脚本运行时间，不按日历天估算。

| 命令 | 退出码 | 耗时 | 结果 |
|---|---:|---:|---|
| `python3 tools/issue-50-coastdown-si.py` | 0 | 0.803 s（`time.perf_counter` 包住同一次进程） | stdout SHA-256 `8885b9a240d6fdb2c4131ef2edf2b28b57c092bcf9bb0bc4e2637bf7a975252a` |
| 同一命令再经管道 `sha256sum` | 0 | 未单计 | 同一 SHA-256。stderr 为空。换行是 LF |
| `python3 -m py_compile tools/issue-50-coastdown-si.py` | 0 | 未单计 | 通过 |
| CTest、`format-check`、CFD、GitHub Actions | — | — | **NOT_RUN**。无 C++ / 工作流改动 |

脚本文件 SHA-256：`8092432ab485d4c76f8289738d2f0c8a4965ecb20f7e572463119431e6e27d9d`。

工作簿：

| 路径 | 字节 | SHA-256 |
|---|---:|---|
| `car-data/epa/test-car-list/24-testcar-2025-05.xlsx` | 1533005 | `e3a5378fa5e6820861d705e36fd2f2046234be8d050026bcfde29f0b8e63a6f9` |

与 #50 和 #45 §4.12 的登记一致。脚本在换算前核对这个哈希，不一致则退出码 2。工作表只有 `Sheet1`，表头在第 1 行，数据行 4277，末行 4278。

`car-data/epa/vehicles.csv` 本轮重算 SHA-256 `33e3caeb63f7161b4d46036b6d3cb48f50d4497e23cdb3d0b2f7ec15b7ac770a`。id 46656 在文件第 40291 行，id 47909 在第 41680 行。这只核身份标签，CSV 没有 ETW、A/B/C、轮胎或质量列。

## 3. 换算公式

脚本使用 `decimal.Decimal`，精度 80。常量按 #50 原文，不另取近似值。

```
1 lbf = 4.4482216152605 N
1 mph = 0.44704 m/s
1 lb  = 0.45359237 kg
```

质量：

```
m_kg = ETW_lb × 0.45359237
```

道路负荷多项式的原单位是列头上的 lbf、lbf/mph、lbf/mph²。速度换成 m/s 之后：

```
A_N = A_lbf × 4.4482216152605
B_N·s/m = B_lbf/mph × 4.4482216152605 / 0.44704
C_N·s²/m² = C_lbf/mph² × 4.4482216152605 / 0.44704²
F_N = A_N + B_N·s/m × v_m/s + C_N·s²/m² × v_m/s²
```

中间比例，脚本原文：

| 比例 | 值 |
|---|---|
| `LBF_TO_N / MPH_TO_MPS` | `9.9503883662770669291338582677165354330708661417322834645669291338582677165354331` |
| `LBF_TO_N / MPH_TO_MPS²` | `22.258384856561083860804085244534125431887227410818458000552364741093118549873463` |

50 mph 自检只证明两条路径相同：先在 mph 下算出 lbf 再乘 `LBF_TO_N`，以及直接用 SI 系数。脚本对每一组都给出 `delta_N = 0E-77`。它不是新的测量。

由 lbf 与 mph 换成马力用的是单位关系 `hp = F_lbf × v_mph / 375`（因为 `1 hp = 550 lbf·ft/s`，`1 mph = 5280/3600 ft/s`，`3600×550/5280 = 375`）。这是派生单位换算，不是 EPA 另行公布的马力，除非认证文件自己印了 RLHP。

车体坐标：右手，Z 向上，X 向前，Y 向左。工作簿多项式是测功机道路负荷目标，**还不是**已经投影到车体 X 轴、写明作用点的力。本卡不规定求解器符号。Target 与 Set 不能各施一次。

XML 里的数字按 `<v>` 原文进入 `Decimal`，不把 `0.16200000000000001` 改写成 `0.162`。这种长小数是工作簿里实存的十进制文本。

## 4. 车辆身份与全部匹配行

筛选是脚本里的规则，不是油耗接近度：

- 年款单元格 `A = 2024`。
- BMW：`D = BMW` 且车型名含 `330`。名称正好是 `330i Sedan` 且 `S = 2-Wheel Drive, Rear` 的行进入换算。330e、330e xDrive、330i xDrive 只列表、不换算。
- Tesla：`D = Tesla` 且车型名以 `Model 3` 开头。名称正好是 `Model 3 RWD` 的行进入换算。Long Range、Performance、AWD 只列表、不换算。
- 原表没有 M Sport 列。不能把任一 330i 行标成 M Sport 或非 M Sport。
- 不用 `UCity` / `RND_ADJ_FE` 连接 fueleconomy id。观察到 id 47909 的 `UCity=199.5`、`UHighway=178.0` 与行 3262/3263 的 `RND_ADJ_FE` 199.5 / 178 相同；id 46656 的 `UCity=32.8405`、`UHighway=49.722` 与行 37–41 的 `RND_ADJ_FE`（32.9、50.4、33.4、31.2、46.2）不同。这只是观察，不是选择理由。

### 4.1 进入换算的行

BMW 330i Sedan、后驱描述、试验车 `FM00689`、试验组 `PBMXJ02.0B4X`、发动机 `B4620O1-G20-S`、255 hp、排量 2 L、4 缸、ETW 单元格都是 `3875`。驱动码 `R`。两套系数，不合并。

| Sheet1 行 | 配置 | 发起方 | 试验号 | 程序 | RND_ADJ_FE | Target A/B/C 原文 | Set A/B/C 原文 |
|---|---|---|---|---|---|---|---|
| 37 | 0 | MFR | PBMX10076007 | Federal fuel 3-day exhaust | 32.9 | 44.6 / -0.126 / 1.891E-2 | 19.5 / 0.16200000000000001 / 1.487E-2 |
| 38 | 0 | MFR | PBMX10076008 | HWFE | 50.4 | 同 37 | 同 37 |
| 39 | 0 | MFR | PBMX10076010 | Federal fuel 3-day exhaust | 33.4 | 同 37 | 同 37 |
| 40 | 1 | EPA | PBMX91005150 | Federal fuel 2-day exhaust (w/can load) | 31.2 | 51.5 / -0.10299999999999999 / 1.9380000000000001E-2 | 21.4 / 0.28699999999999998 / 1.502E-2 |
| 41 | 1 | EPA | PBMX91005151 | HWFE | 46.2 | 同 40 | 同 40 |

单元格例子：`V37`、`BC37:BE37`、`BF37:BH37`，配置 1 为 `V40`、`BC40:BE41`、`BF40:BH41`。

Tesla 名称匹配只有两行，系数相同，所以系数组只有一套。驱动单元格**不是**后驱：

| Sheet1 行 | 车型 | 试验车 ID | 配置 | 驱动码 / 描述 | ETW | 试验号 | 程序 | Target 原文 | Set 原文 |
|---|---|---|---|---|---|---|---|---|---|
| 3262 | Model 3 RWD | 3R124-649670 | 0 | `4` / `4-Wheel Drive` | 4250 | RTSL10083348 | Charge Depleting UDDS | 27.02 / 0.2873 / 1.2200000000000001E-2 | -2.36 / 0.17829999999999999 / 1.14E-2 |
| 3263 | 同上 | 同上 | 0 | 同上 | 4250 | RTSL10083349 | Charge Depleting Highway | 同 3262 | 同 3262 |

试验组 `I3262:I3263 = RTSLV00.0L13`，额定马力 `K = 257`，发动机码 `L13`。fueleconomy id 47909 的 `drive` 是 `Rear-Wheel Drive`，`evMotor` 是 `192 kW ACPM 3-Phase`。驱动字段冲突保留，不改写成笔误，也不改用 Long Range RWD 行。

### 4.2 列出但排除、不换算

| 类别 | Sheet1 行 | 车型 | 试验车 ID | 驱动 | ETW lb | 排除原因 |
|---|---|---|---|---|---:|---|
| BMW | 23–29 | 330e Sedan | FM00670 | All Wheel Drive | 4500 | 插电混动，不是 330i |
| BMW | 30–36 | 330e xDrive Sedan | FM00680 | All Wheel Drive | 4500 | 插电混动且 xDrive |
| BMW | 42–45 | 330i xDrive Sedan | FM00688 | All Wheel Drive | 4000 | xDrive，不是后驱基线 |
| Tesla | 3250–3251 | Model 3 Long Range AWD | 3D224-649671 | All Wheel Drive | 4250 | 长续航四驱 |
| Tesla | 3252–3253 | Model 3 Long Range AWD-E | 3D224-758491 | All Wheel Drive | 4250 | 长续航四驱另一试验车 |
| Tesla | 3254–3255 | Model 3 Long Range RWD | 3R124-782214 | 2-Wheel Drive, Rear | 4250 | 名称、马力 302、试验号和 Set 系数都与 3262/3263 不同。Target 数值相同也不合并 |
| Tesla | 3256–3261 | Model 3 Performance AWD | 3D224-695495 | All Wheel Drive | 4250 | Performance 四驱 |

计数：名称匹配 BMW 5、Tesla 2；排除 BMW 18、Tesla 12。与脚本 `COUNT` 行一致。没有第二辆同名 330i Sedan RWD 或 Model 3 RWD。

### 4.3 为什么不选定唯一行

- BMW 配置 0 与配置 1 的 Target 和 Set 都不同，发起方分别是 MFR 与 EPA。没有官方 crosswalk 把 fueleconomy id 46656 连到 `FM00689` 的某一配置。id 46656 的 efid 是 `RBMXJ02.0B4X`，工作簿试验组是 `PBMXJ02.0B4X`，前缀不同，本卡不把它们当成同一个键。
- 配置 0 的三行共享同一套系数，配置 1 的两行共享另一套。同一系数上的 FTP `RND_ADJ_FE` 仍有 32.9 和 33.4 两个数。不能靠更接近标签油耗来挑。
- Tesla 行 3262 与 3263 是同一试验车的两个程序，系数相同，但驱动描述与标签后驱冲突。认证文件里还有另一个 ID 字符串 `3R024-649670`，见 §6。在这个冲突解开之前，不把这两行写成“已连接到 id 47909 的唯一道路负荷”。

主减速比单元格读到了（BMW `W37:W41 = 2.81`，Tesla `W3262:W3263 = 1`），不在本 issue 的四类里，**不准入**。Tesla 认证页也印有 Axle Ratio 1 和 Final Drive ratio 1；2024 这个数字的机械含义本卡不解释，不拿去替换别的车的主减速比。

## 5. SI 结果

ETW：

| 组 | 原值 | 单元格 | SI |
|---|---:|---|---:|
| BMW 行 37–41 | 3875 lb | `V37:V41` | 1757.67043375 kg |
| Tesla 行 3262–3263 | 4250 lb | `V3262:V3263` | 1927.76757250 kg |

系数组。A/B/C 的 SI 是脚本 stdout 的全文，权威值以 stdout SHA-256 为准。

| 组 | 角色 | A / N | B / (N·s/m) | C / (N·s²/m²) |
|---|---|---|---|---|
| BMW cfg 0，行 37–39 | Target | 198.39068404061830 | -1.2537489341509104330708661417322834645669291338582677165354330708661417322834646 | 0.42090605763757009580780525197414031191698747033857704079044521725407087177810719 |
| BMW cfg 0，行 37–39 | Set | 86.74032149757975 | 1.6119629153368849420235687021407480314960629921259842519685039370078740157480315 | 0.33098218281706331701015674758622244517216307159887047046821366370005467283661840 |
| BMW cfg 1，行 40–41 | Target | 229.08341318591575 | -1.0248900017265377941969037388041338582677165354330708661417322834645669291338583 | 0.43136749852015382748076802860015521167405971175578714793793223950084263804891246 |
| BMW cfg 1，行 40–41 | Set | 95.19194256657470 | 2.8557614611215180096536499972933070866141732283464566929133858267716535433070866 | 0.33432094054554747958927736037290256398694615571049323916829651841121864061909942 |
| Tesla 行 3262–3263 | Target | 120.190948044338710 | 2.8587465776314013287401574803149606299212598425196850393700787401574803149606299 | 0.27155229525004524536019469654440019107310941894611061949396626065979404686082099 |
| Tesla 行 3262–3263 | Set | -10.497803012014780 | 1.7741542457072009339606832663631889763779527559055118110236220472440944881889764 | 0.25374558736479635601316657178768902992351439248333042120629695804846155146855748 |

50 mph 中间力。`F_lbf = A + B×50 + C×2500`，再乘 `LBF_TO_N`。SI 路径与它的差是 0。

| 组 | 角色 | F(50 mph) / lbf | F / N | 派生 hp = F_lbf×50/375 |
|---|---|---:|---:|---:|
| BMW cfg 0 | Target | 85.57500 | 380.656564725917287500 | 11.41000 |
| BMW cfg 0 | Set | 64.77500000000000050 | 288.133555128498889724110807630250 | 8.6366666666666667333333333333333333333333333333333333333333333333333333333333333 |
| BMW cfg 1 | Target | 94.800000000000003000 | 421.6914091266954133446648457815000 | 12.640000000000000400 |
| BMW cfg 1 | Set | 73.29999999999999900 | 326.054644398594645551778384739500 | 9.77333333333333320 |
| Tesla | Target | 71.885000000000002500 | 319.7604108130010536205540381512500 | 9.584666666666667000 |
| Tesla | Set | 35.05499999999999950 | 155.932408722956825275889192369750 | 4.6739999999999999333333333333333333333333333333333333333333333333333333333333333 |

BMW Target 的 B 为负，Set 与 Target 每一项都不同。这些符号和差异来自单元格，本卡没有改。Tesla Set 的 A 为负，只作为测功机设定转录，不准入为车体道路阻力。

来源等级：`regulatory_test`。许可：`car-data/README.md` 将 EPA 数据记为美国联邦政府公开数据，并写明这不是逐文件再发布批准。本卡只转录数字，不重新提交 xlsx。

## 6. 认证文件、厂家页和其他来源

### 6.1 本轮直接取到并哈希的响应

| 来源 | URL | 结果 | 字节 | SHA-256 |
|---|---|---|---:|---|
| fueleconomy id 46656 | https://www.fueleconomy.gov/ws/rest/vehicle/46656 | HTTP 200 | 3080 | `8406d3b3d2c758ec193cb071beca081308413c4448990da81405defb134840a8` |
| fueleconomy id 47909 | https://www.fueleconomy.gov/ws/rest/vehicle/47909 | HTTP 200 | 3071 | `2c360e8262e01631cda19af5b2358b23188c6da9462516c40472b1e5241f4a5b` |
| EPA Test Car List 落地页 | https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy | HTTP 200 | 75475 | `6badb0daaa03ffac1428fc646fb9d8366844b11b3299cb28468366c8f8665ad8` |
| EPA 文档索引 docid 60742 | https://dis.epa.gov/otaqpub/display_file.jsp?docid=60742&flag=1 | HTTP 200，`Date: Mon, 16 Nov 2026 08:02:29 GMT`，文件名 `FOIA_RTSLV00.0L13_APPIPT1_02.PDF` | 1046851 | `80e55073181d90ba5d1a567bf7b7c9aa01f0fa972c0aecbce2755d9185a61ac3` |

两份 XML 都没有质量、Cd、迎风面积或轮胎元素。身份字段与仓库 CSV 一致：46656 为 2024 BMW 330i Sedan、Rear-Wheel Drive、Automatic (S8)、2.0 L、4 缸、`tCharger=T`、efid `RBMXJ02.0B4X`；47909 为 2024 Tesla Model 3 RWD、Rear-Wheel Drive、Automatic (A1)、`evMotor=192 kW ACPM 3-Phase`、`range=272`、`combE=25.4472`、efid `RTSLV00.0L13`。实时 XML 里 47909 的 `youSaveSpend` 是 8000，仓库 CSV 是 9250。该字段不参与本卡，不据此改身份。

落地页 Help 只链接两份字段定义：2000–2009，以及 1999 及更早。2024 下载项指向本仓库这份 xlsx。**2024 字段词典：missing。** 单位来自 2024 工作簿列头和认证文件里印出的单位，不把 2000–2009 词典回写成 2024 定义。

docid 60742 的响应体前 36 字节是回车换行，其后才是 `%PDF-1.6`。哈希覆盖整个响应体。PDF 未入库。正文由本轮解压 Flate 流后摘字段，不是沿用旧证据卡的数字。文件中有 “Copyright © 2022 Tesla, Inc.”。下面只记字段，不摘大段原文。

认证摘要页（CSI “Page 4 of 20”，车辆 ID `3R124-649670 / 0`，车型 Model 3 RWD，2024，Rated Horsepower 257，Drive Mode While Testing `4-Wheel Drive`，评语写明 2024 Model 3 RWD、Rear Motor Power = 192 KW）：

| 字段原文 | 原值 | SI（同一 lb 常量） | 等级 |
|---|---:|---:|---|
| Curb Weight (lbs) | 3891 lb | 1764.92791167 kg | regulatory_test |
| Equivalent Test Weight (pounds) | 4250 lb | 1927.76757250 kg | regulatory_test |
| GVWR (lbs) | 4814 lb | 2183.59366918 kg | regulatory_test |
| Target A/B/C | 27.02 lbf，0.2873 lbf/mph，0.0122 lbf/mph² | 与 §5 Tesla Target 同一组 | regulatory_test |
| Set A/B/C | -2.36 lbf，0.1783 lbf/mph，0.0114 lbf/mph² | 与 §5 Tesla Set 同一组 | regulatory_test |
| EPA Calculated Total Road Load Horse Power | 9.6 | 认证页印出的就是 9.6。工作簿 Target 的 C 原文是 `1.2200000000000001E-2`，脚本由此派生 9.584666666666667000 hp。PDF 子配置 0 印的是 C `0.0122` 和 RLHP `9.59`。三处文本都保留，不互相改写 | regulatory_test |

配置附件 03.03，Model Type `Model 3 RWD`，**Vehicle ID tested `3R024-649670`**，Configuration #0。这个 ID 与 CSI / 工作簿的 `3R124-649670` 不是同一个字符串。本卡不解释成录入错误。

| 子配置 | 字段 | 原值 | SI | 等级 |
|---|---|---:|---:|---|
| 0 和 1 | Gross Vehicle Weight (lbs) | 4815 lb | 2184.04726155 kg | regulatory_test |
| 0 和 1 | 33% Curb Mass (lbs) | 3891 lb | 1764.92791167 kg | regulatory_test |
| 0 和 1 | Loaded Vehicle Weight (lbs) | 4191 lb | 1901.00562267 kg | regulatory_test |
| 0 和 1 | Equivalent Test Weight (lbs) | 4250 lb | 1927.76757250 kg | regulatory_test |
| 0 | Base wheel / Tire (F&R) | 235/45R18 | 见 §6.3 | regulatory_test（规格）；半径是 estimated |
| 0 | Target A/B/C | 27.02 / 0.2873 / 0.0122 | 同 §5 Tesla Target | regulatory_test |
| 0 | RLHP @ 50mph | 9.59 | PDF 印出 9.59。用同一行印出的 27.02、0.2873、0.0122 按 `hp = F_lbf×50/375` 得 9.58466…，两位小数是 9.58，与印出的 9.59 不相等。两个文本都保留，不互相改写。工作簿 C 原文 `1.2200000000000001E-2` 只在远小于显示位的位置不同于 0.0122，脚本派生 hp 为 9.584666666666667000 | regulatory_test（印出的 9.59）；换算值是 estimated 核对，不是第二条测量 |
| 1 | Wheel / Tire | 235/40R19 | 见 §6.3 | regulatory_test（规格） |
| 1 | Target A/B/C | 34.91 / 0.2098 / 0.0145 | **未换算进基线**。工作簿名称匹配行没有这组数 | regulatory_test，但不准入为 3262/3263 的系数 |
| 1 | Road Load HP @ 50mph | 10.89 | 未当作基线 | regulatory_test |

同一附件写明：FEDV 的 curb mass 计入 take rate 大于 33% 的选装，以及销量最高的轮/胎组合；Tesla 确认道路负荷功率和目标系数适用于该车的 ETW。因此 “33% Curb Mass” 不是 “整备质量 × 0.33”，本卡也不把 3891 反推成另一套整备质量。

CSI 的 GVWR 4814 lb 与附件的 GVW 4815 lb 差 1 lb。两个字段都保留，不取平均。附件的车辆 ID 是 `3R024`，CSI 和工作簿是 `3R124`。子配置轮胎因此**不能**证明就是行 3262/3263 的试验胎。工作簿 Target 与子配置 0 的 Target 数值相同、与子配置 1 不同；这个相同不用作选择 18 英寸轮胎的证明。

同一 PDF 里还有 Model 3 Long Range RWD（`3R024-782214` / CSI `3R124-782214`，curb 3847 lb，ETW 4250 lb）。那是排除行，不进入基线。其 SI 仅作核对：3847 lb = 1744.96984739 kg。不准入。

试验页上还有 `4WD Test Dyno=Yes`。它和 “Drive Mode While Testing = 4-Wheel Drive” 都是原文。它们没有把标签上的 Rear-Wheel Drive 改写成四驱，也没有把四驱字段改写成笔误。

PDF 中未找到 Cd、drag 或迎风面积字段。

### 6.2 厂家页：直接请求没有留下原始字节

| URL | 本环境直接请求 | 页面抓取工具 |
|---|---|---|
| https://www.bmwusa.com/vehicles/3-series/3-series-sedan/3-series-sedan-2024-g20-lci-ice-technical-data.html | `curl` 退出 92（HTTP/2 `INTERNAL_ERROR`）；`urllib` 超时 | 2026-11-16 返回可读表格，无原始响应 SHA-256 |
| https://www.tesla.com/model3 | HTTP 403 | 同样 403 |
| https://service.tesla.com/docs/Model3/ServiceManual/2024/en-us/GUID-92AB1F42-7358-45AD-BACC-90A41BB3E715.html | HTTP 403 | 返回了可读文本，无原始响应 SHA-256 |
| https://www.tesla.com/ownersmanual/model3/en_us/GUID-FDDB10EF-FFA9-46EB-B8CC-03614AE92B6B.html | HTTP 403 | 本轮未另存原始响应 |

BMW 抓取文本的第一块是：汽油、255 bhp @ 4700–6500 rpm、295 lb-ft、8 速自动、rear-wheel drive、4 缸、1998 cc、Curb Weight 3644 lbs、轴距 112.2 in、长宽高 185.9 / 71.9 / 56.8 in。第二块是同样功率的 all-wheel drive，整备质量 3752 lbs。第三、四块是 386 hp。抓取文本没有在该表旁印出 “330i” 三个字；URL 路径含 `2024-g20-lci-ice`。第一块的功率、缸数、排量和后驱与 US 2024 330i 标签一致，并与 xDrive、M340i 那几块分开。页上的 City/Highway 28/35 mpg 不等于 fueleconomy id 46656 的 25/34，本卡不用这个油耗。页上没有 Cd、迎风面积、轮胎规格或前后轴荷。

3644 lb × 0.45359237 = **1652.89059628 kg**。来源等级 `official_spec`，准入是有条件的：原始 HTML 未哈希；称重规程（含不含驾驶员、选装、燃油）页上未说明；它不是 ETW，也没有连到 `FM00689`。3752 lb 属于抓取文本中的四驱块，不准入为后驱基线。

Tesla 现售页没有取到。检索摘要里出现过后驱整备质量 3759 lb 和 EPA 续航 321 mi。321 mi 不等于 id 47909 的 272 mi，而且本环境没有拿到该页正文。**3759 lb 不准入。** 2024 销售手册整备质量：missing。

服务手册抓取文本的标题是 “Table 1. 2024+ Model 3”，列出 235/45R18、235/40R19，以及 20 英寸前 235/35R20、后 275/30R20。原文说原装轮胎取决于车型和市场。没有滚阻系数，只有定性的 “improved rolling resistance”。因为直接请求是 403，这份清单不升为已哈希的 `official_spec`。它不改变 §6.1 的两套认证子配置，也不提供 Crr。

### 6.3 名义几何半径（不是滚动半径）

只对认证附件里两个未选定的规格计算。公式：

```
侧壁高 mm = 断面宽 mm × 扁平比 / 100
半径 m = (侧壁高 mm + 轮辋英寸 × 25.4 / 2) / 1000
```

25.4 mm/in 是英寸的定义换算。这是尺寸标记的空载几何半径，不是胎压、载荷下的滚动半径，也没有把前轮和后轮分开（这两个规格都写 F&R 或未写前后不同）。

| 标记 | 中间值 | 半径 | 等级 | 准入 |
|---|---|---:|---|---|
| 235/45R18 | 侧壁 105.75 mm；轮辋 457.2 mm | 0.33435 m | estimated | 不准入为 `tire_rolling_radius` |
| 235/40R19 | 侧壁 94 mm；轮辋 482.6 mm | 0.3353 m | estimated | 不准入为 `tire_rolling_radius` |

脚本末尾用同一公式打印了这两个数。BMW 没有官方规格，所以没有 BMW 半径。

### 6.4 查过、不采用的来源

| 查过的材料 | 为什么不准入 |
|---|---|
| Car and Driver / Cars.com 的 2024 330i 整备质量 3582 lb、轮胎 P225/45HR18 | 不是厂家或 EPA/NHTSA 原文 |
| Motor Matchup 的 Cd 0.34 | 第三方，且与其他第三方彼此不一致 |
| car-specs.net 的欧规 330i 245 hp、整备质量约 1525 kg、Cd 0.25 | 不是 US 2024 255 hp 后驱 |
| autoevolution 的 G20 LCI Cd 0.23、迎风面积 2.25 m²、轮胎 225/50 R17 | 第三方汇编，功率 245 hp，不是本基线 |
| 2016 年 BMW 新闻稿里的 Cd×A = 0.29×2.20 m² | 另一代车身和另一套轮胎 |
| InsideEVs / MotorTrend / Not a Tesla App 关于 Highland Cd 0.219 或整备质量的转述 | 不是本轮取到的 Tesla 或 EPA 原文。中国申报的 CLTC 续航和 3880 lb 也不是 US 2024 id 47909 |
| #45 §4.1 的 1600 kg / 0.32 m / 0.65 m² / 0.012，以及 §4.3 的 1500 kg | assumed 演示值。禁止拿来填这两辆车 |
| Argonne D3 2020 Model 3 双电机、整备 1847 kg | 年份、驱动和电机都不同 |
| 工作簿没有轮胎列；两份 XML 没有轮胎或 Cd 元素 | 记 missing，不补 |

前后轴荷：BMW 厂家页和 Tesla 认证摘录都没有前/后轴荷。**missing。**

Cd、迎风面积、CdA：上述官方材料里没有可核对的 US 2024 330i Sedan RWD 或 Model 3 RWD 数字。**missing。** 不把 Cd 和某个面积相乘。

滚阻系数和轮胎试验曲线：**missing。**

## 7. 标定集与保留集

同一来源、同一样本不能既标定又验证。

| 数据 | 计划中的角色 | 为什么不能当保留集 |
|---|---|---|
| 若以后的实现 issue 冻结 BMW 的一套 Target，或 Tesla 行 3262/3263 的 Target | 只能作为模型输入（道路负荷定义） | 它就是输入本身。用同一套系数再验收滑行，是同一样本两用 |
| BMW 配置 0 与配置 1 | 不能拆成训练集和保留集 | 配置号、发起方和三组系数都不同，不是同一配置的重复样本 |
| Tesla 子配置 0 与子配置 1 | 不能拆成训练集和保留集 | 轮胎标记和 Target 都不同，而且子配置页的车辆 ID 还不是试验行的 ID |
| Set 系数 | 不进入车体道路负荷标定 | 它是另一列。再拿来验证 Target，仍是同一次试验的配对设定，不是独立道路测量 |
| ETW、认证 curb、厂家 3644 lb | 质量定义候选，彼此不是验证对 | 没有独立称重记录。三个数也不能互相验证，因为口径不同 |
| 速度–时间滑行或加减速轨迹 | 保留集所需要的观测量 | **本轮不存在** |

因此：**无保留集，G-LONG 仍 blocked。** 本卡不指定“用配置 0 标定、用配置 1 验证”。

## 8. 仍缺失，以及 G-LONG / G-TIRE 还差什么

缺失：

- 2024 Test Car List 字段词典，尤其是 ETW 如何取整、Target 与 Set 哪一列是道路负荷、哪一列只进入测功机。
- fueleconomy id 46656 到 `FM00689` 配置 0 或 1 的官方 crosswalk。
- `3R024-649670` 与 `3R124-649670` 的官方说明，以及 “4-Wheel Drive” 测试模式 / `4WD Test Dyno` 与标签 Rear-Wheel Drive 的关系。
- 行 3262/3263 的事件级轮胎、胎压和轮荷。不能由系数相同推出 235/45R18。
- US 2024 330i Sedan RWD 的官方轮胎规格。
- 两辆车的前后轴荷、受载滚动半径、滚阻系数、轮胎试验或 MF 系数。
- 两辆车的 Cd、迎风面积和 CdA。
- US 2024 Model 3 RWD 的销售手册整备质量（认证 curb 与 “33% Curb Mass” 已转录，但不是这个缺口的替代品）。
- 任一辆车的独立滑行或加减速速度轨迹，以及与标定样本不重叠的保留测量。
- BMW 厂家页原始响应的 SHA-256。

G-LONG（#45 §5）还差：唯一且身份已连接的试验质量、CdA、滚动半径、只使用一次的滑行 A/B/C，以及不与这些输入重叠的实测保留组。现在每一项至少有一个缺口。无保留集，结论保持 blocked。

G-TIRE 还差：带 provenance 的轮胎系数或试验表，外加一份未用于拟合的工况。尺寸标记和空载几何半径不够。

## 9. 局限

- 本卡未经独立复核。同家族的另一会话也只能算分会话复核。
- 科学验收保持 EXCLUDED。没有跑车辆仿真，没有把数字写进 `.params`。
- CTest、format-check、CFD、GitHub Actions 均为 NOT_RUN。
- BMW 3644 lb 来自页面抓取工具的可读文本，直接 GET 失败，没有原始 HTML 哈希。
- Tesla 服务手册同样没有原始响应哈希。
- 认证 PDF 的文本由解压后的字符串拼接得到，表格的视觉栏序以字段名和已知列头核对；CSI 页上 Target/Set 六个数字的顺序与工作簿列值一致。PDF 本身不入库。
- 长小数是工作簿 XML 原文。不把它们四舍五入后再当作原始测量。
- 认证附件子配置 0 印出的 RLHP 9.59，与用同一行 A/B/C 按 `F×v/375` 算出的 9.58466… hp 不完全相等。本卡两个数都留下，不把差异收成一个“已吻合”的值。
- 主减速比、轴距和 GVW 被读到，但除质量类字段外不作为本 issue 的准入项。
