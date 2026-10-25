# CFD 集成任务6：科学研究预登记（草案，阻塞）

| 字段 | 内容 |
|---|---|
| 编号 | CFD-PREREG-001（任务6预登记草案） |
| 对应任务 | cfd-engineering-integration-20261024 task6 |
| 作者 | twin-validation-pm（DeepSeek 家族；声明 deepseek/deepseek-v4-flash，effort high） |
| 日期 | 2026-10-24（Asia/Shanghai） |
| 状态 | blocked：真实标准外流案例与三层网格关系已冻结；质量 profile、近零尺度、物性/入口湍流、正式实验不确定度与六分量参考未齐 |
| 机器配置 | E/task-6/preregistration.json（UTF-8、严格 JSON；json.tool 通过） |

本文件在任何 CFD 运行之前冻结案例、指标、三层网格关系、标定/验证划分与停止条件。它不批准新门槛，不把 DES-036 的 PROPOSED 数值变成正式合同，不替代任务17的真实执行，也不改变 PRD / ACC 的冻结门。

## 1. 案例

唯一选中的标准外流基准：NASA/TMBWG NACA 0012 2DN00。

- 几何：altered NACA 0012，尖后缘，弦长归一化 1；表面点文件 12,299 个数据点（12,303 行含 4 行头）。
- Re：每弦 6,000,000；M=0.15；大部分翼面全湍流。
- 远场：供给网格距翼型约 500 弦长；壁面 no-slip。
- 主参考：Ladson NASA TM 4074 CL/CD，Re=6e6、M=0.15、tripped；80 grit 为主，120/180 grit 为同实验族。
- 不匹配项：Cp 文件为 M=0.3、free transition、展弦比 1.333；Gregory Cp 为 Re=3e6；McCroskey 为拟合线；Cf 参考缺失；六分量/CM 缺失。
- 物性与入口湍流：缺失，未用假定值补齐。

## 2. 冻结指标

冻结点：任何 CFD 运行之前。

- 关键系数：CL 和 CD。
- 预登记 alpha 点：−4.04°、−2.14°、−0.05°、2.05°、4.04°、6.09°、8.30°、10.12°。这是 80 grit 参考的附着流稳态比较子集；失速后行保留展示，但不得用于科学 pass/fail。
- 归一化形式（ACC §4 冻结）：|C_mid − C_fine| / max(|C_fine|, 物理尺度)。
- 网格门：三级网格，关键系数末两级差 ≤2%（PRD §7.1 / ACC §4 原文）。本案例对 CL/CD 逐项 AND；不允许只报阻力或挑有利点。六分量逐项规则只适用于有完整六分量的案例。
- 近零物理尺度：**缺失/未批准**。DES-036 的 S_C=(0.10,0.05,0.05,0.01,0.01,0.01) 只是 PROPOSED/UNFROZEN，不得用于真实 package 或本案例的科学 PASS。
- 正式实验不确定度：**缺失**。在 u(CL)、u(CD) 与覆盖因子取得前，不计算“实验误差 ≤2%”或任何精度声明。
- 报告同时给绝对差（CL 无量纲、CD 无量纲）和相对差；不得用相对差掩盖近零量的绝对影响。

## 3. 三层网格关系

| 层 | 网格 | 翼面点 | 已下载 | 角色 |
|---|---|---|---:|---|
| 1 | 449×129 | 257 | 否 | coarse |
| 2 | 897×257 | 513 | 否 | mid |
| 3 | 1793×513 | 1,025 | 否 | fine |

- 来源关系：每个粗网格是下一层细网格的隔点副本；索引细化比 r_index=2。
- 物理 h 比：**缺失**，不假定为 2；网格拉伸使局部间距不等比。
- 观测阶数：不计算；标 order_unavailable，直到物理间距、单调性、网格质量与壁面 y+ 检查获批准。
- 壁面分辨率：只有最细层给出 y+ 约 0.1–0.2；另两层缺失。
- 选择理由：三层均来自同一嵌套族，避免不同拓扑/不同壁面处理混比；不把未下载网格说成已核验。

## 4. 迭代/载荷稳定

- DES-036 候选：最多 2000 次 steady SIMPLE；每例 1800 s、日志 64 MiB；末 200 次残差阈值 p≤1e-5、Ux/Uy/Uz≤1e-6、k/omega≤1e-5；质量不平衡 ≤1e-4；检查点窗 801–1000 与 1801–2000；载荷稳定性 0.002。
- 状态：**PROPOSED / UNFROZEN**；不是已批准科学门。
- 适用性缺口：DES-036 候选针对六分量、六场；NACA0012 只有 CL/CD，缺少经批准的适配方法，故不能直接套用。
- 结论：没有已批准的迭代 profile 时，即使三级网格差很小，也只能报告 grid_sensitivity，不得写 iteration_established 或 scientific_validated。

## 5. 标定 / 验证划分

| 项 | 冻结决定 |
|---|---|
| 标定族 | 无；本案例不拟合任何参数 |
| 验证族 | Ladson 80 grit CL/CD，Re=6e6、M=0.15 |
| 同族数据 | 80/120/180 grit 同设施同模型；不得拆成标定/独立验证 |
| Cp | 当前文件不匹配；不得用作同工况验证 |
| McCroskey | 拟合线；不是独立 holdout |
| DrivAer CSV/DAT | 同一实验不同格式；不得拆成标定/验证 |
| C 包 | calibration_set=null、independent_holdout=null；不得当基准或 holdout |
| 独立参考 | 缺失；scientific_validated=false |

若未来需要标定，必须使用与本验证族不同的来源/几何，并在任何验证比较之前冻结；不得看到结果后再调参、换尺度或换参考。

## 6. 资源边界

采用已批准的 cfd-offline-budget-1，仅适用于外部 CFD 执行块：

| 项 | 上限 |
|---|---:|
| 每执行块 case | 1 |
| solver 启动 | 1 |
| LLM 调用 | 0 |
| 全阶段 wall | 7200 s |
| 每 case solver | 1800 s |
| 日志 | 64 MiB |
| 内存 | 32 GiB |
| 输出 | 50 GiB |
| 每块 workers | ≤6 |
| 并发 | 1 |

- 到限保存 partial/blocked，不自动续块，不把多块拼成一次通过。
- 失败例照计；跨块累计，不重置旧 study。
- 这不是 REQ-038 原型预算：原型研究的 2 GiB 内存、2 GiB 研究盘、solver 120 s、model 300 s、400 evals 等边界保持不变；CFD 产物只以只读哈希引用进入原型。
- 本任务实际 solver 调用：0。

## 7. 判定与失败处理

| 情况 | 结果 |
|---|---|
| 缺物性/入口湍流 | blocked；不得启动可复现运行 |
| 缺质量 profile 或近零尺度 | QualityProfileUnapproved / blocked；不得科学 PASS |
| 迭代未建立/载荷不稳定 | iteration_established=false；即使网格差小也拒绝 |
| 网格身份/Q/A/L/BC 不一致 | 拒绝；不得混比 |
| 末两级差 >2% | grid_qualified=false；保留失败原件 |
| 非线性、非单调或阶数不可用 | order_unavailable；只报告诊断，不 Richardson 外推 |
| 缺独立参考 | scientific_validated=false |
| 缺许可/权利 | 本地也不得消费；不得进入分发清单 |
| 预算达到 | partial/timed_out；明确终态，不自动继续 |

## 8. 机器配置与 QA

- 配置：E/task-6/preregistration.json；含非空 actual_case、3 层 three_grid_relations、10 个 blocked_required_fields。
- 正例：D:/数字汽车/tools/.venv/Scripts/python.exe -m json.tool E/task-6/preregistration.json，exit 0。
- 合同检查：98 项，exit 0；报告 actual_case、3 层网格、10 个 blocked 字段。
- 负例（全部应拒绝，exit 2）：同族 holdout 拆分、权力缺失 CAD、未知 CofR、未批准 profile、缺尺度却 PASS、预算溢出、允许六分量已验证声明、无匹配数据却宣称基线整车已验证。
- 格式坏例：malformed JSON，exit 1；保存 stderr，未吞错。
- 所有 receipt 的 argv、cwd、exit、stdout/stderr 与 SHA-256 见 E/task-6/qa/qa-summary.json。

## 9. 不能宣称

- 不能把本预登记说成已执行的 CFD、已通过的网格门或已验证的求解器。
- 不能说与实验误差 ≤2%；没有正式 u，且 2% 只是网格末两级差门。
- 不能说 AeroMap 六分量已验证；参考只有 CL/CD。
- 不能说 C 包合格；其末两级最大差约 7.07%，map_eligible=false。
- 不能说 DES-036 profile 已批准；它仍是 PROPOSED/UNFROZEN。
- 不能把 DrivAer 数据再分发/商用，或用它代替基线整车/原创车壳。

## 10. 解除条件

按顺序取得：B1 批准 profile 与近零尺度；B2 物性/入口湍流；B3 正式 u(CL)/u(CD)；B4 匹配 Cp 或明确不使用；B5 六分量参考与 CofR；B6 独立 holdout；B9 已核实求解器；B10 完整消费端口。任一项缺失，本预登记保持 blocked，不得用“执行完成”代替。

## 11. 任务22（CFD R2）：恢复运行的输入门（2026-10-25，阻塞）

- 状态：**BLOCKED-INPUTS**，0 runs / 0 samples；不构成科学研究执行或准入。
- 精确缺项：G-PROFILE（approved profile + approval 证据）、G-REF（独立参考/不确定度/holdout）、G-SOLVER（真实运行）、G-PORTS（DES-038 交接，任务19 BLOCKED）、G-RIGHTS（真实几何/CAD 权利）。
- 预算：每 run ≤4 h，每块 wall ≤7200 s / CPU ≤1800 s，先到即停；失败块不自动重派。
- 原 C 证据：源 SHA 62895449…03fa；declared 7.07% > 2% 门；冻结式重算 70.2% → fail，不可复用为准入。
- NASA 文字估计不能填指定工况 u；缺就写缺。
- 机器可读草案：docs/evidence/cfd-integration/preregistration-task22.json（json.tool 通过）；明细见 .omo/evidence/cfd-r2/r2-a001/task-22/MISSING-INPUTS.md。
