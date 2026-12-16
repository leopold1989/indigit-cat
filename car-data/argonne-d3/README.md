# Argonne D3（Downloadable Dynamometer Database）存档说明

> 当前归档范围（2026-10-18 整理）：除页面摘要外，`raw/` 已有 62005011/12/19/21 四个 Extended TXT 与 XLSX summary，见 [下载清单](../../docs/DATA_DOWNLOADS.md) §5；全量仍未齐。下述站点访问、车型覆盖与署名要求是原获取时期记录，本轮未联网重验。2020 Dual Motor 的数值不适用于 US 2024 RWD；署名不是完整用途/再分发批准。

D3 是 Argonne 国家实验室 Advanced Mobility Technology Laboratory (AMTL) 发布的
实车底盘测功机实测数据库，覆盖约 52 辆车（23 燃油 / 16 纯电 / 13 混动），
包含时间分辨的测功机工况数据（车速、轮上功率/扭矩、电池功率等），
适合作车辆动力学模型的实验校核数据。

- 项目主页：https://www.anl.gov/taps/downloadable-dynamometer-database
- 燃油车清单：https://www.anl.gov/taps/conventional-vehicle-testing
- 纯电车清单：https://www.anl.gov/taps/electric-vehicle-testing
- 混动车清单：https://www.anl.gov/taps/hybrid-electric-vehicle-testing

## 2026-10-11 自动下载失败记录（历史）

1. `www.anl.gov` 部署了 Cloudflare 挑战页，命令行直接请求会被拦截（浏览器可正常访问）。
2. 每个车型页面的 “Data and Reports” 区块是一个 **Box.com 嵌入文件夹**
   （`anl.app.box.com/embed/s/<token>`），Box 未登录会话无法匿名列出文件夹内容
   （EUA API 返回 401），因此无法用脚本枚举/下载其中的文件。

## 人工下载步骤（浏览器）

1. 打开车型页面（见下方链接），等待页面加载完成。
2. 在 “Data and Reports” 区块中打开嵌入的 Box 文件夹（可能需要允许 box.com 内容）。
3. 在 Box 里逐个下载需要的文件（报告 PDF / 数据表 / zip 等）。
4. 放入本目录（建议按 `argonne-d3/<车型>/` 分目录存放）。

示例（2019 Chevrolet Blazer 的 Box 文件夹直链，供参考格式）：
https://anl.app.box.com/embed/s/qc7324oek427s6o7olypubrb9vd2m5xc?sortColumn=date

<a id="与本项目基线车型相关的条目"></a>

## 历史车型与参数格式参考

2026-12-02 起，两套实车基线已[退役](../../docs/BASELINE_PARAMETERS.md)。本页的 2020 双电机数据不能补入 2024 后驱车，更不能自动导入现行产品。

| 车型 | D3 页面 |
|---|---|
| 2020 Tesla Model 3（Dual Motor Long Range） | https://www.anl.gov/taps/d3-2020-tesla-model-3 |
| 2019 Chevrolet Blazer（RS AWD，用于参数格式参考） | https://www.anl.gov/taps/d3-2019-chevrolet-blazer |

当时的目录核对没有找到 BMW 330i 条目，只记录到 2014 BMW i3 BEV。

已归档的页面级摘要（非测功机原始数据）：

- `tesla-model-3-2020-summary.json` — 2020 Tesla Model 3 的 D3 车辆摘要
  （整备质量 1847 kg / 试验质量 1928 kg / 前 147 kW + 后 188 kW / 主减速比 9.04 / 75 kWh）。

## 使用许可与署名要求（重要）

D3 数据使用必须署名，原文要求：

> "This data is from the Downloadable Dynamometer Database and was generated at the
> Advanced Mobility Technology Laboratory (AMTL) at Argonne National Laboratory under
> the funding and guidance of the U.S. Department of Energy's Vehicle Technologies Office."

任何使用 D3 数据的实验记录（按本项目 `docs/MODELS_AND_DATA.md` 的溯源约定）应将该
署名写入数据来源字段，并保留车型页面 URL 与获取日期。

联系方式：d3info@anl.gov

<!-- doc-organize-legacy-anchors -->
<details>
<summary>旧版章节入口（完整原文）</summary>

- <a id="为什么没有自动下载数据文件"></a>[为什么没有自动下载数据文件](../../docs/archive/2026-10-18/original/car-data/argonne-d3/README.md#为什么没有自动下载数据文件)

</details>
