# EVD-002 效率链文献依据（调研记录 v0.1，2026-10-12）

| 字段 | 内容 |
|---|---|
| 编号 | EVD-002-LIT v0.1（调研记录，非证据卡） |
| 目的 | EVD-002 方法草案 §5.2 中 η_pt 0.90 [0.82, 0.97]、η_regen 0.60 [0.40, 0.80] 的文献支撑 |
| 撰写 | Sisyphus（GLM 5.2 会话，2026-10-12）；沿用撰审分离，复核前不得用于对外表述 |
| 红线 | 本文件**不改变 η 带宽取值**（仍 `assumed`）；文献仅论证带宽量级合理性。对照目标（EPA 官方标签能耗）不变 |

## 1. 主文献 A（Model 3 全车实测，开源数据集）

Rosenberger, N. et al., "Quantifying the State of the Art of Electric Powertrains in Battery Electric Vehicles: Comprehensive Analysis of the Tesla Model 3 on the Vehicle Level", *World Electric Vehicle Journal* 15(6):268, 2024（TU München / Lienkamp 组）。开源版 PDF：hub-edrive.de/fileadmin/media/Publikation/Tesla_Model_3.pdf；配套 1 GB 开源测量数据集。

车辆：2020 Tesla Model 3 Standard Range Plus（LFP）。

与本卡相关的实测要点：
- 功率单元（电机+逆变器合体）**效率图谱实测**：底盘测功机稳态工况点法，覆盖两版整车软件（2021.4.18 / 2022.20.8）
- SOC 影响量化：参考区间 30–60% SOC；低 SOC 区相对参考最大偏差 −3.2%，高 SOC 区最大 +1.6%（高转速高扭矩区几乎无偏差）
- 再生回收：urban 循环回收率 31.2%；130→100 km/h 松开踏板最大再生功率 66.9 kW 进电池
- 能量路径：urban 单循环电池净取出 1.3 kWh vs 高速 7.9 kWh；高速循环电池内部损失最高 7%；高速 >10000 rpm 时效率最高
- 电芯实测：单体内阻 0.79 mΩ（50% SOC、20 °C、1C、10 s 脉冲）

**对本卡的意义**：效率图谱实测给了确认 η_pt 不是一个常数而是工况相关量——低负荷城市点效率明显低于峰值区；[0.82, 0.97] 带宽覆盖"城市低负荷点 → 高速峰值"跨度合理。η_pt 单点 0.90 为带内折中值，与该文献"urban 回收 31.2%、inverter-to-wheel 损失占比随循环类型大幅变化"的量级自洽。

## 2. 主文献 B（再生制动实测，Argonne）

SAE 2026-01-0453, "Characterizing Regenerative Braking of the Tesla Model 3 Using Chassis Dynamometer Testing"（Argonne 国家实验室，四轮测功机 + CAN 采集 + 高分辨率功率分析，2020 Model 3）：
- MCT 循环实测能耗（mi/kWh，燃油经济性单位，非效率）：city 3.62 mi/kWh、highway 3.40、aggressive 2.53
- 再生回收最有效区间 10–30 mph；该车急减速时电量回收最高
- Standard 模式滑行减速度较 Low 模式 +57%；mode 影响到 20 km/h 为止

**对本卡的意义**：η_regen [0.40, 0.80] 带宽与"回收率随循环类型/模式大幅变化"一致；文献给出的是**电池端**回收占比（31.2% / 66.9 kW），折算到机械端效率需以**轮端制动能量为分母**、乘以电池充电（单向）效率——不引入额外放电效率（放电损耗归 η_pt），两段假设不得重复计入（EVD-002 §5 已声明单链一次 η_regen，本条作为口径核对提示）。

车辆身份差异警示：文献 A/B 车为 **2020 SR+ / 2020（双电机测试中提及前后电机）**；本卡对象为 **2024 RWD LFP**。文献用于效率链先验合理性论证，**不得**将其实测能量数字当作对照目标。

## 3. 次级参考（非正式，仅 sanity）

- Tesla 论坛车主实测（Scan My Tesla，2019 SR+）：town 短途电池→轮上功率效率均值 88.3%（8.918 kW / 7.874 kW，样本少、含怠速段，`assumed` 级旁证）
- EPA 认证文件（dis.epa.gov docid=56623，2023 MY Model 3 AWD）：动力单元拓扑（前感应 131/98 kW + 后永磁 190/195 kW，固定比减速器集成功率电子），电池系统 360 V / 235（Ah，厂标示）。**AWD 版**，仅拓扑佐证

## 4. 结论

1. EVD-002 §5.2 三参数均保持 `assumed` 不变；本文件作为"带宽量级与公开实测自洽"的引用依据条目入卡。
2. 若复核时决定把 η_pt 从带宽折中升级为文献点估计（如效率图谱某工况点），必须列为子场景显式声明，且认定该点工况与 EPA 循环加权分布的差异为未验证项。
3. 再生链确认：η_regen 为**机械→电池单向回收（充电）效率**（不含放电段，放电损耗归 η_pt），只允许在能量链计入一次，不重复计电池放电损耗（文献 B 的 31.2% 为电池端口径回收量，与 η_regen 同侧）。
