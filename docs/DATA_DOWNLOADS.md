# 数据下载清单（DATA_DOWNLOADS）

清单目的：登记各证据卡所需外部数据的**官方下载 URL**、**仓库存放位置**与**verify 脚本接线说明**。所有 URL 于 2026-10-12 用 `curl -I` 核实 HTTP 200（ANL 一页除外，见 §5）。EPA 文件直链偶尔随官网改版迁移；404 时从各条"落点页"重新提取。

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
| 处理 | 筛 id 46656（330i）与 47909（Model 3 RWD）行 → 试验质量 + A/B/C 入 `data/baseline/*.params` |
| 解锁 | EVD-002 / EVD-003 身份核对 I1–I4 + 达标类输入；ACC-REV-001 接近验收路径的阻塞项 1 |
| 字段定义 | `https://www.epa.gov/system/files/documents/2026-08/fuel-economy-test-car-list-field-definitions-for-model-years-2000-2009_1.pdf`（字段名口径） |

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

说明：换挡参考是 EPA 标准 5 挡示例，330i 为 8 挡——只作换挡策略 DES 的*形式参考*，不作参数来源。官方页面（2026-06-22 更新）另有 10 Hz 文件（`ftp10hztable.txt`、`hwy10hztable.txt`）与 "HWFET+15 idle+HWFET" 长文件（落点页内链接）。UDDS 两个口径都要记：官方四相 UDDS（1874 s，`uddscol.txt`）与 EPA75-FTP 组合内的 UDDS 部分——EVD-003 §5 R1 城市口径含冷启动段指的就是 UDDS 起步段。

## 3. 已在库：vehicles.csv（标签能耗/调整值参照）

| 项 | 值 |
|---|---|
| 直链（已核实 200） | `https://www.fueleconomy.gov/feg/epadata/vehicles.csv` |
| 存放 | `car-data/epa/vehicles.csv`（已在库；id 47909/46656 已用） |
| 用途 | R3 参考（标签综合值、调整 mpg）；刷新时重下 + 重记 SHA-256 |

## 4. data/baseline/*.params（处理产物，已在库）

- `data/baseline/tesla-model3-rwd-2024-us.params` — Model 3 卡输入
- `data/baseline/bmw-330i-sedan-rwd-2024-us.params` — 330i 卡输入（18 项缺失待 O-004/官方资料）

## 5. O-005：Argonne Downloadable Dynamometer Database（D3）

| 项 | 值 |
|---|---|
| 落点页 | `https://www.anl.gov/taps/d3-2020-tesla-model-3`（即 OWNER_ACTIONS O-005 的 Box+Cloudflare 页面；**curl/wget 403**，须人工浏览器下载） |
| 存放 | `car-data/argonne-d3/raw/`（现目录下只有 `tesla-model-3-2020-summary.json` 占位，原始时序缺 = O-005 本体） |
| 解锁 | D3 2020 双电机长续航第三张证据卡（EVD-004 候选）；与 EVD-002 并行推进（`STRATEGY.md` §5） |
| 用途 | 实测能耗/质量/电耗曲线 → `calibrated`（注意红线：标定/验证数据分离） |

## 6. Windows 构建测试接线

下载后 Windows 侧操作（后续切换 Windows 构建测试用）：

```powershell
# 1) 下载（示例 2024 Test Car List；其余同理换 URL）
Invoke-WebRequest -Uri "https://www.epa.gov/system/files/documents/2025-05/24-testcar-2025-05.xlsx" -OutFile "car-data\epa\test-car-list\24-testcar-2025-05.xlsx"

# 2) SHA-256 登记（写入 BASELINE_PARAMETERS 与证据卡）
Get-FileHash "car-data\epa\24-testcar-2025-05.xlsx" -Algorithm SHA256

# 3) 构建 + 单测（EVD-002 §2 verify 扩展后，行选择/口径测试跑在本文件之上）
.\tools\build.ps1
ctest --test-dir build -R "physics|lateral|aero"   # 单测例见 .github/copilot-instructions.md

# 4) xlsx → csv 中转（verify 脚本按 CSV 读；Export-Excel 需 ImportExcel 模块，或手工 XLSX→CSV 一次）
Import-Module ImportExcel   # Install-Module ImportExcel -Scope CurrentUser（离线用可行手工另存 CSV）
```

接线原则（复用 EVD-002 §2）：原始文件只进 `car-data/epa/`，verify 脚本读原始件 + 校验 SHA-256 + 筛行（id 47909/46656），输出进 `.params`——原始件和参数集分离，防转录错。

## 7. 维护注

- URL 更新责任：`vehicle-lead`（本文件属数据获取运维文档）；等级/证据归属由 twin-validation-pm 证据卡记录。
- 新增 O 项（含 O-007 BMW 官方外特性/final drive）到位后在本表追加行。
