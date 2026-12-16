# car-data — 已下载数据清单

> 2026-12-02 起，两套 US 2024 实车基线已经[退役](../docs/BASELINE_PARAMETERS.md)。这里保留来源、授权和历史摘要。现行产品使用原创 `assumed` 参数，求解器不自动导入历史基线。

> 存档范围：下表原清单与总量截至 2026-10-11，不是当前完整库存。后续 D3 raw 子集、EPA 原件与 DrivAerNet 文件已取得，见 [DATA_DOWNLOADS](../docs/DATA_DOWNLOADS.md)。2026-10-18 D3 / DrivAerNet 清单11项散列匹配仅为字节核对；2020 D3 双电机不能替代 US 2024 RWD 基线。下列许可标签为历史来源摘要，非逐文件发行批准；待办见 [来源门](../docs/evidence/status-change-drafts/EPA-SOURCE-003.md) 与 [许可台账](../docs/evidence/status-change-drafts/LICENSE-LEDGER-001.md)。

本目录存放车辆动力学项目（数字汽车）所需的外部数据/参数样本。
整理日期：2026-10-11。所有条目均记录来源与许可，供实验溯源使用。

## 目录清单

| 目录 | 文件 | 来源 | 许可 / 署名 | 内容说明 |
|---|---|---|---|---|
| `epa/` | `vehicles.csv` (20.8 MB, 50,408 行) | fueleconomy.gov 官方 CSV | 美国联邦政府公开数据 | 车型油耗/CO₂/发动机/变速箱/驱动/级别/EV 电机。**不含整备质量**（已核实） |
| `nhtsa/` | `decode-vin-sample.json`, `vpic-variable-list.json` | NHTSA vPIC API | 美国联邦政府公开数据 | VIN 解码示例 + 变量字典（规格字段查询入口） |
| `argonne-d3/` | `README.md`, `tesla-model-3-2020-summary.json` | Argonne D3 | **需署名**（见下） | 2020 Tesla Model 3 摘要（整备质量 1847 kg 等）。原始测功机数据需人工经 Box 下载 |
| `torcs/` | `car1-ow1.xml`, `kc-gt40.xml`, `kc-a110.xml`, `ow1-category.xml`, `kc-a110-infos.txt` | TORCS (jeremybennett/torcs, 分支 r1-3-1) | GPL-2.0 | 参数化车辆 XML（质量/惯量/悬架/轮胎/气动/传动完整示例） |
| `vdrift/` | `M3.car`, `Z06.car`, `*-about.txt`, `pacejka-default.txt`, `pacejka-tooltip.txt` | VDrift 数据（Timo6/vdrift-data）与 VDrift/pacejka | GPL-3.0 | 基于真实车型调校的 `.car` 参数；Pacejka 编辑器默认参数表与字段说明 |
| `chrono/` | `Sedan.json`, `Sedan_TMeasyTire.json`, `Sedan_Pac02Tire.json/.tir`, `HMMWV_*.json/tir` | Project Chrono (`data/vehicle/`) | BSD-3-Clause | Chrono::Vehicle 车辆/轮胎规格示例（Pac89 / Pac02 / TMeasy / Fiala）。注：`*Tire.json` 为含 `//` 注释的 JSONC 变体，Chrono 使用 RapidJSON 注释模式解析；标准 JSON 解析器需先剥离注释 |
| `models/` | `ToyCar.glb` (5.2 MB) | Khronos glTF-Sample-Assets | **CC0** | PBR 汽车模型（ACES/clearcoat/transmission 演示资产），可直接用于渲染链路测试 |
| `terrain/` | `N39E116.hgt.gz` (5.7 MB → 解压 24.7 MB) | AWS 公开 Terrain Tiles (SRTM 1° 瓦片) | 公开数据（NASA SRTM 派生） | 北京区域高程：3601×3601 int16 大端，单位米，空隙 −32768，行序北→南；解压为 `.hgt` |
| `weather/` | `open-meteo-beijing.json` (7 KB) | Open-Meteo API | CC-BY 4.0（Open-Meteo 要求署名） | 北京逐时温度/湿度/降水/风速/风向（过去 2 天 + 未来 5 天示例） |
| `maps/` | `beijing-sample.osm` (1.0 MB) | OpenStreetMap (api.openstreetmap.org `/map`) | **ODbL**（需署名 OSM contributors） | 北京约 1×0.8 km 路网样本（bbox 116.400,39.905 → 116.410,39.912），可转 OpenDRIVE |

合计约 33 MB（截至 2026-10-11）。

## 许可与署名要求（汇总）

- **Argonne D3**：必须署名 “This data is from the Downloadable Dynamometer Database and was generated at the Advanced Mobility Technology Laboratory (AMTL) at Argonne National Laboratory under the funding and guidance of the U.S. Department of Energy's Vehicle Technologies Office.” 详见 `argonne-d3/README.md`。
- **OpenStreetMap**：ODbL，使用/分发需注明 “© OpenStreetMap contributors”。
- **Open-Meteo**：CC-BY 4.0，需注明数据来源。
- **TORCS / VDrift**：GPL（作为参数样本引用时注意派生作品许可）。
- **ToyCar.glb**：CC0（可自由使用）。
- **EPA / NHTSA**：原登记为美国联邦政府公开数据；具体文件、第三方附件及用途仍按逐文件记录核准，不能据来源标签笼统认定无限制。

## 未完成 / 需人工的下载

1. **Argonne D3 全量原始测功机数据**：已归档四个 Extended TXT 与 XLSX summary 子集；其余仍缺。2026-10-11 的 Cloudflare/Box 失败是历史观察，不能推广为所有环境均无法下载。后续获取入口和范围见 [D3 说明](argonne-d3/README.md) 与 [下载清单](../docs/DATA_DOWNLOADS.md) §5。
2. 如需更多高程覆盖：AWS Terrain Tiles 同规则
   `https://s3.amazonaws.com/elevation-tiles-prod/skadi/{N|S}{lat}/{tile}.hgt.gz`。
3. 如需更多车辆参数样本：TORCS `data/cars/models/` 其余车型、VDrift 数据仓库
   其余车型（`.car` 文本文件均较小）。

## 使用建议

- 参数进入模型前，在实验记录中标注来源（`car-data/...` 路径）与来源标签
  （`official_spec` / `measured` / `calibrated` / `estimated` / `assumed`）。
- 详见 `docs/MODELS_AND_DATA.md`：模型公式、典型参数、数据源对照与已知修正。
