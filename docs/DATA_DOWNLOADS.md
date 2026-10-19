# 数据下载清单（DATA_DOWNLOADS）

清单目的：登记各证据卡所需外部数据的**官方下载 URL**、**仓库存放位置**与**verify 脚本接线说明**。初版URL于2026-10-12核实，新增EPA原件实际获取见§2.2。额外分支§4.1/§7的来源/HTTP/数值声明仅合并为候选记录，本次未重做外部核验；DrivAerNet 的两份 Dropbox CSV 与四份 GitHub 文件已有归档记录（§7），不再列为全部未取得；访问、下载和散列匹配仍不等于身份、许可或模型验证。2026-10-18 只读重算 D3 / DrivAerNet 两份 SHA256SUMS 共 11 项，11/11 匹配，未重做外部核验。EPA直链失效时从落点页重新提取。

存放约定（与 `docs/OWNER_ACTIONS.md` 各 O 项一致）：

| 目录 | 放什么 | 入库策略 |
|---|---|---|
| `car-data/epa/test-car-list/` | EPA Test Car List 原始文件（O-004） | 原始文件入库 + SHA-256 记入 `docs/BASELINE_PARAMETERS.md` |
| `car-data/epa/cycles/` | EPA 循环时序 txt（O-006：UDDS/HWFET；备用 FTP/US06/换挡文件同此） | 同上 |
| `car-data/epa/` | 已在库的 `vehicles.csv`（标签/调整值参照） | 已在库 |
| `data/baseline/*.params` | 由原始文件处理出的官方参数集 | 已在库，`official_spec` |
| `car-data/argonne-d3/raw/` | Argonne D3 原始时序（O-005），现仅 summary 占位 | 原始数据体量大，下载前先问所有者 |

## 1. O-004：EPA Test Car List（2024）— 试验质量 + 滑行阻力 A/B/C

| 项 | 值 |
|---|---|
| 直链（已核实 200） | `https://www.epa.gov/system/files/documents/2025-05/24-testcar-2025-05.xlsx`（OWNER_ACTIONS O-004 旧直链 `2024_test_car_list_data.xlsx` 已验失效 403，勿用） |
| 落点页 | `https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy` |
| 存放 | `car-data/epa/test-car-list/24-testcar-2025-05.xlsx` |
| 处理 | 先列出车型候选、核准配置/试验事件/质量与 Target/Set 口径及身份连接，不能直接按 `vehicles.csv` id 46656/47909 筛 XLSX。当前候选冲突与差异见 `docs/evidence/status-change-drafts/EPA-INPUT-001.md`；尚未填参数 |
| 解锁 | 下载已完成；不等于 I1–I4 通过或可开对比卡。Model 3 RWD 驱动字段冲突、330i 多组系数及关联键未核准，ACC-REV-001 仍是未批准草案 |
| 历史字段定义 | `https://www.epa.gov/system/files/documents/2026-08/fuel-economy-test-car-list-field-definitions-for-model-years-2000-2009_1.pdf`；标题明确为 **Model Years 2000–2009**，2026 年发布不证明适用于 2024，不能作为本次行选择或 CD 电耗口径依据 |

补充：同页有 2025/2026 版（`26-testcar-2026-01-21.xlsx`、`25-testcar-2026-01-21.xlsx`），年款核对/行选择用同列规则。

## 2. O-006：EPA 循环时序（UDDS + HWFET）

| 文件 | 直链（已核实 200） | 存放 |
|---|---|---|
| UDDS（LA4 城市，tab 分隔） | `https://www.epa.gov/sites/default/files/2015-10/uddscol.txt`（OWNER_ACTIONS 旧直链 2015-08 目录已验失效 403，勿用） | `car-data/epa/cycles/uddscol.txt` |
| HWFET（公路，tab 分隔） | `https://www.epa.gov/sites/default/files/2015-10/hwycol.txt` | `car-data/epa/cycles/hwycol.txt` |
| FTP（UDDS+505s 组合，后续用） | `https://www.epa.gov/sites/default/files/2015-10/ftpcol.txt` | 同上 |
| US06（激进，后续用） | `https://www.epa.gov/sites/default/files/2015-10/us06col.txt` | 同上 |
| HWFET 换挡参考（5 挡标准） | `https://www.epa.gov/sites/default/files/2015-10/hwy5spd.txt` | `car-data/epa/cycles/hwy5spd.txt` |
| FTP 换挡参考（5 挡标准） | `https://www.epa.gov/sites/default/files/2015-10/ftp5spd.txt` | `car-data/epa/cycles/ftp5spd.txt` |
| 落点页 | `https://www.epa.gov/vehicle-and-fuel-emissions-testing/dynamometer-drive-schedules` | — |

说明：换挡参考是 EPA 标准 5 挡示例，330i 为 8 挡——只作换挡策略 DES 的*形式参考*，不作参数来源。官方页面（2026-06-22 更新）另有 10 Hz 文件（`ftp10hztable.txt`、`hwy10hztable.txt`）与 "HWFET+15 idle+HWFET" 长文件（落点页内链接）。原始文件核查（2026-10-12）：`uddscol.txt` 为 1369 s；1874 s 对应 `ftpcol.txt`，不是 UDDS。EVD-003 §5 R1 城市口径含冷启动段，不得把 UDDS 与 FTP 的时长和距离混用。

### 2.1 本机下载归档（2026-10-12）

以下七个文件已从上表 EPA 官方直链下载并保留原始字节；`.gitattributes` 禁止对循环 txt 做换行转换，保证后续检出不改变哈希。

| 原始文件（相对 `car-data/epa/`） | 字节数 | SHA-256 |
|---|---|---|
| `test-car-list/24-testcar-2025-05.xlsx` | 1533005 | `e3a5378fa5e6820861d705e36fd2f2046234be8d050026bcfde29f0b8e63a6f9` |
| `cycles/uddscol.txt` | 12611 | `cc9f3edf2f0626976a6552d9f5c88867e1805ed3f321df9ec943a3e0353687b6` |
| `cycles/hwycol.txt` | 7266 | `e48e278a40312dfe84d31b5f448b601e7046c72487a6a20d3db1d4f85fb3e10a` |
| `cycles/ftpcol.txt` | 17689 | `9791a45a7fb2415de0bf01948b96e8aeff499bfd63744a8c6ca781ae88826f8a` |
| `cycles/us06col.txt` | 5700 | `84e9d8cc16fcd4ee3c30c3880f333eb25b61352e56f24e453411a7245c725ad2` |
| `cycles/hwy5spd.txt` | 917 | `5de7350c03883d26839148907f78cf66e3a920778fabd073afdb89c9150960c8` |
| `cycles/ftp5spd.txt` | 3523 | `06feae2dfb1f86f559939cbd58de9cce5d6bec86a43d71d154ffd9b039781951` |

速度文件均声明 `mph`，时间严格递增、速度非负且有限。按原始采样间线性插值及 `1 mph = 0.44704 m/s` 计算距离：

| 文件 | 样本数 | 时长（s） | 距离（m） |
|---|---|---|---|
| UDDS | 1370 | 1369 | 11990.238656 |
| HWFET | 766 | 765 | 16506.549664 |
| FTP | 1875 | 1874 | 17769.437664 |
| US06 | 601 | 600 | 12887.582048 |

这些是原始文件结构与积分统计，不是车辆对照，也不替代 REQ-003 A5 与 EPA 公布值的独立完整性核对。XLSX 已通过 ZIP 完整性检查，包含 `Equivalent Test Weight (lbs.)` 及 `Target Coef A/B/C`（lbf、lbf/mph、lbf/mph²）列；车型候选行仍需身份选择、单位转换及转录核对，尚未填入 `.params`。不得假定 Test Car List 的标识与 `vehicles.csv` id 可直接等同。

### 2.2 官方公开图表与历史定义归档（2026-10-13）

主协调器通过 `Invoke-WebRequest` 从 EPA 原始直链获取以下原件，并核对归档与构建目录副本字节一致。官方循环页面同时链接了上述 txt 和两张 GIF。字段说明页面仍只列出 2000–2009 与更早年款的定义；尚未取得 2024 适用性证据。

| 原始文件（相对 `car-data/epa/`） | 官方直链 | 字节数 | SHA-256 |
|---|---|---|---|
| `cycles/uddsdds.gif` | `https://www.epa.gov/sites/default/files/2015-10/uddsdds.gif` | 7698 | `3a87f73e8ecb4d24ef77fd52b2b4aa6fdaa099886c9561bebdeb0e413124a4a8` |
| `cycles/hwfetdds.gif` | `https://www.epa.gov/sites/default/files/2015-10/hwfetdds.gif` | 5666 | `e6103581acabf959613c79b6f1607f8c6fa600510925332a414457ebe4550a49` |
| `test-car-list/field-definitions-2000-2009.pdf` | `https://www.epa.gov/system/files/documents/2026-08/fuel-economy-test-car-list-field-definitions-for-model-years-2000-2009_1.pdf` | 1766127 | `e38af9b1d7ac9e15ebf4e934b8a7fe2d63ca850daf68e583e2f365736092f6b5` |

主协调器直接读图：UDDS 图注为 **1369 seconds / 7.45 miles**，HWFET 为 **765 seconds / 10.26 miles**。实际 CLI 导入两份 txt 均退出 0，时长精确一致；距离分别打印 `11990.238656` m 与 `16506.549663999998` m。按精确定义 `1 mile = 1609.344 m` 换算后，两位小数显示与图注相符。这不是未舍入官方参考的验证，不是新设容差，也不是车辆能耗对照。

独立记录见 `docs/evidence/EVD-004.md`：Grok 证据角色无法接收图像像素，也未独立重算哈希或除法，不能称为独立读图验收。历史 PDF 的适用边界见 `docs/evidence/status-change-drafts/EPA-SOURCE-002.md`；不解决 Model 3 驱动冲突、BMW 多套系数或标签 id 连接。科学状态保持未验证。

## 3. 已在库：vehicles.csv（标签能耗/调整值参照）

| 项 | 值 |
|---|---|
| 直链（已核实 200） | `https://www.fueleconomy.gov/feg/epadata/vehicles.csv` |
| 存放 | `car-data/epa/vehicles.csv`（已在库；id 47909/46656 已用） |
| 用途 | R3 参考（标签综合值、调整 mpg）；刷新时重下 + 重记 SHA-256 |

## 4. data/baseline/*.params（处理产物，已在库）

- `data/baseline/tesla-model3-rwd-2024-us.params` — Model 3 卡输入
- `data/baseline/bmw-330i-sedan-rwd-2024-us.params` — 330i 卡输入（18 项缺失待 O-004/官方资料）

### 4.1 BMW气动标量候选（待核准准确车型；O-012）

| 项 | 值 |
|---|---|
| 来源 | BMW 官方新闻资料页 PDF：`https://www.press.bmwgroup.com/canada/article/attachment/T0307390EN/448943`（3 Series 技术数据表） |
| 历史分支摘录（待核） | G20两配置：`Cx` Min 0.26 / 0.27，Max 0.31；`Cx×A` 0.58–0.69 m²（另一配置0.60–0.69）；`Stirnfläche` A候选2.22 m² |
| 用法限制 | 不可直接入`official_spec`或补US2024 330i参数。先归档原PDF、记录页码/年款/市场/trim/轮胎/许可与SHA，核准准确适用身份；除法自洽不能证明车型匹配 |
| 核实状态 | PDF未落盘、本次未重新提取或核准，所有缺项保持missing。URL为加拿大资料，不推定等于美国2024基线；候选获取由agent先尝试，确需人工时才提示O-012 |
| 红线说明 | 只取官方公开**标量参数**（Cx、A、外特性、final drive）；不下载/重建厂商几何或 CAD（`docs/EXTERIOR_DESIGN_IP.md`） |

## 5. O-005：Argonne Downloadable Dynamometer Database（D3）

| 项 | 值 |
|---|---|
| 落点页 | `https://www.anl.gov/taps/d3-2020-tesla-model-3`（即 OWNER_ACTIONS O-005 的 Box+Cloudflare 页面；**curl/wget 403**，须人工浏览器下载） |
| 存放 | `car-data/argonne-d3/raw/`（agent 2026-10-13 已入库：xlsx 摘要 123,104 B + 4 个小 Extended txt（62005011/12/19/21，15.3–42.7 MB，SHA-256 见 `docs/DATA_DOWNLOADS.md` 仓库清单）；占位 `tesla-model-3-2020-summary.json` 同存；**全量 On-Road/DC Fast/其余 Extended 未下**） |
| 解锁 | D3 2020 双电机长续航证据卡（数据到位、实际创建时分配下一未使用编号；EVD-004 已用于循环完整性记录）；与 EVD-002 并行推进（`STRATEGY.md` §5） |
| 用途 | 实测能耗/质量/电耗曲线 → `calibrated`（注意红线：标定/验证数据分离） |

## 6. Windows 构建测试接线

下载后 Windows 侧操作（后续切换 Windows 构建测试用）：

```powershell
# 1) 下载（示例 2024 Test Car List；其余同理换 URL）
Invoke-WebRequest -Uri "https://www.epa.gov/system/files/documents/2025-05/24-testcar-2025-05.xlsx" -OutFile "car-data\epa\test-car-list\24-testcar-2025-05.xlsx"

# 2) SHA-256 登记（写入 BASELINE_PARAMETERS 与证据卡）
Get-FileHash "car-data\epa\test-car-list\24-testcar-2025-05.xlsx" -Algorithm SHA256

# 3) 构建 + 单测（EVD-002 §2 verify 扩展后，行选择/口径测试跑在本文件之上）
.\tools\build.ps1
ctest --test-dir build -R "physics|lateral|aero"   # 单测例见 .github/copilot-instructions.md

# 4) 转录/中转：按已核准的提取方法与 ENVIRONMENT 工具清单执行，保留原件和输出散列。
# 旧 ImportExcel 安装示例未登记/验证，不是当前前置；原文保存在整理归档中。
```

接线原则：原始文件只进 `car-data/epa/`，verify 脚本读原始件并校验 SHA-256；先核准数据集之间的身份连接及同一试验事件，再按事先批准的规则提取参数。`vehicles.csv` id 不视为 XLSX 的行键，不用参照能耗接近程度选择输入行。原始件和参数集分离，当前 `.params` 缺项保持 `missing`。

## 7. O-011：DrivAerNet++ 气动系数与迎风面积（CFD 见证）

| 项 | 内容 |
|---|---|
| 落点页 | https://github.com/Mohamedelrefaie/DrivAerNet （README 的 "Drag values ... Here" 链接） |
| 系数 CSV（HF README 名） | `DrivAerNetPlusPlus_Drag_8k.csv` — `https://www.dropbox.com/scl/fi/cfuv2zyaoxp87r7zgr0si/DrivAerNetPlusPlus_Drag_8k.csv?rlkey=3fd4c3c5a38plue3ir2r8kx7b&dl=1` |
| 系数 CSV（GitHub README 旧名） | `DrivAerNetPlusPlus_Cd_8k_Updated.csv` — `https://www.dropbox.com/scl/fi/2rtchqnpmzy90uwa9wwny/DrivAerNetPlusPlus_Cd_8k_Updated.csv?rlkey=vjnjurtxfuqr40zqgupnks8sn&st=6dx1mfct&dl=1` |
| 迎风面积 CSV | `DrivAerNetPlusPlus_CarDesign_Areas.csv` — `https://www.dropbox.com/scl/fi/b7fenj0wmhzqx64bj82t1/DrivAerNetPlusPlus_CarDesign_Areas.csv?rlkey=usbunuupxwmx6g49r9r7dh8zk&st=xcmc3gm7&dl=1` |
| 参数表（GitHub raw） | `https://raw.githubusercontent.com/Mohamedelrefaie/DrivAerNet/main/ParametricModels/DrivAerNet_ParametricData.csv` |
| split ×3（GitHub raw） | `https://raw.githubusercontent.com/Mohamedelrefaie/DrivAerNet/main/train_val_test_splits/{train,val,test}_design_ids.txt` |
| 列名（代码核实） | `Design`、`Average Cd`、`Average Cl`、`Average Cl_f`、`Average Cl_r`（+ `Std *`）；面积 CSV 列名**待核** |
| 参考量 | `u∞=30 m/s`，`ρ=1.184 kg/m³`，`q=½ρu∞²=532.8 Pa`（arXiv 2406.09624v2 Table 6） |
| 存放 | `car-data/drivaernet/`（保留原文件名 + 记录 SHA-256） |
| 许可 | CC BY-NC 4.0（禁商用，需署名）；引用 BibTeX 见下方代码块；许可/再分发适用范围为开放问题（`docs/requirements/REQ-008.md` §5.2） |
| 核实状态 | **6 文件已落地**（2026-10-13，agent 经本机系统代理 `127.0.0.1:10808`）：Dropbox ×2（`DrivAerNetPlusPlus_CarDesign_Areas.csv` 197,291 B、`DrivAerNetPlusPlus_Cd_8k_Updated.csv` 273,749 B）+ GitHub raw ×4（`DrivAerNet_ParametricData.csv` 1,441,150 B + train 86,235 / val 17,048 / test 17,155 B splits）；SHA-256 已记录随文件 |
| 实测表头（2026-10-13） | Areas：`Car Design,Frontal Area (m2)`（8,007 数据行）；ParametricData：31 列（1 id + 23 参数 + Average/Std Cd、Cl、Cl_f、Cl_r），**4,165 数据行**（HPC 子集，非全 8k）；Cd_8k_Updated：`ID,Drag_Value`（8,121 行）；splits：每行一个 design id |
| 注意 | 只取小体积 CSV（约 39 TB 的 STL/VTK/Cp/点云几何/场数据不下载）；`Drag_8k` 旧直链无 `st=` 签名 → 返回 Dropbox HTML 页，**不可用已弃**（系数列由 ParametricData 覆盖）；**id 体系混杂**：`ParametricData`/`Areas` 用 `E_S_WWC_WM_xxx` 型，`Cd_8k_Updated` 兼含 `F_D_WM_WW_0001` 型且 8,121 行 > 8,000——导入 join 键先以 ParametricData↔Areas 同 id 体系为准（`docs/requirements/REQ-008.md` §5.5） |

引用 BibTeX（信息取自 arXiv 2406.09624v2 与 NeurIPS 2024 D&B 页面）：

```bibtex
@inproceedings{NEURIPS2024_013cf29a,
  author    = {Elrefaie, Mohamed and Morar, Florin and Dai, Angela and Ahmed, Faez},
  booktitle = {Advances in Neural Information Processing Systems},
  pages     = {499--536},
  title     = {DrivAerNet++: A Large-Scale Multimodal Car Dataset with Computational Fluid Dynamics Simulations and Deep Learning Benchmarks},
  volume    = {37},
  year      = {2024}
}
```

## 8. 维护注

- 2026-10-19 新增 [汽车三维重建资料清单](CAR_3D_DATA_SOURCES.md)：3DRealCar、CO3D、厂家媒体库与生成工具候选。仅登记获取入口，未新增原件下载；DrivAerNet 已取得文件仍以本文 §7 为准。

- URL 更新责任：`vehicle-lead`（本文件属数据获取运维文档）；等级/证据归属由 twin-validation-pm 证据卡记录。
- 新增候选O-012 BMW标量核准见§4.1；O-011 DrivAerNet++见§7。O-007保留为干净Windows内测包验证，不复用编号。资料合并不批准PRD-REV-001或第六来源类别。
