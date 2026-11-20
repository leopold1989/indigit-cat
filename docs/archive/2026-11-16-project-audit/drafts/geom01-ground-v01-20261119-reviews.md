# GEOM-01 胎底接地 v0.1 首版独立复核回执

总设计师从两名复核者完成的会话直接收取以下回执。对象是 `GEOM-01-WELL-DIAGONAL-01-GROUND-V01`，`FINAL-INPUT.json` 的 SHA256 为 `6d57d4239e44463801f376fc06a84155b331b57516427a545aba43e4b684f61f`。引述中的文件状态均指各复核者检查时的快照。

## 把关 1 原回执

来源会话 `01a1f709-a4e0-70e0-ac17-6ad918f862e7`，轮次 `01a1f70a-ac99-7020-a3a1-6fb48fe10f7c`。

静态表面冻结的哈希和四环方位与 v0.1 原文一致，不能放行体网格，也不能继承 v0.2 已验范围。本关是 `ccs-xai/grok-4.7`、`xhigh`，只读；写者模型不在已读冻结字段里，本回执不代替家族独立性证明。

独立核对命令一次，墙钟 0.214 秒：对 `STL.sha256`、`features.sha256`、`configuration.sha256`、`parent.sha256` 做 SHA256，并统计 `build/face-map.tsv` 与四条 eMesh。21 个哈希全部相符，0 缺失、0 不符。面映射 38736 行：body 29808，四胎各 2232；`child_count` 为 1 的 37624 行、2 的 32 行、3 的 1080 行。该命令没有重跑 `check_ground.py`（其日志自报 15.37 秒）。

## 已证实

硬预算仍未放行。位置是 snappyHexMeshDict（本地归档） 的 `maxGlobalCells 125000` 和 `maxLocalCells 125000`。v0.1 原文写明这只是细化控制，不是已证的 100 万上限；preflight.md（本地归档） 的结论仍是未放行。同构建 `14-a4867fc914c1` 的 v0.2 预检还写明 `danglingCellRefine` 和 21/24 面路径不受该前置判定覆盖，且每个 hex 可再增 7 个单元。本案没有新的中止机制或覆盖证明。若把 READY.json（本地归档） 的 `status: ready` 读成可以启动 snappy，单元数可能在原生限制前越过 100 万。最小修正是保持体网格 NOT_RUN，直到另有硬上限证明或创建前中止机制。

v0.2 已验几何不能转入本案。本案母件是 GEOM-01-WELL-DIAGONAL-01，STL `9c6a6263…`，`parent.sha256` 已复核相符。v0.2 提名并批准的是 GEOM-01-WELL-DYADIC-02，STL `86d58e91…`。v0.2 的粗网格续试在那个母件上 checkMesh 未通过，且缝距超过 6.25 mm。`logs/v02-provenance.verify` 只复核本案自己的清单，不证明本案是 v0.2 母件。最小修正是不要用 v0.2 的轮罩零偏差或网格结果为本案背书。

## 本关独立核过的范围

四环没有左右或前后对调。FL/FR/RL/RR 的 eMesh 分别落在 `(±1.40, ±0.86)` 附近，z 全为 0。X 跨度 0.14058554 m，Y 跨度 0.06195182 m，都大于 37.5 mm，且落在对应的 5 级接地盒内。四份 feature 哈希与 `features.sha256` 和 seam-reference 记录一致。

域字典与 v0.1 原文一致：X `[-26.4, 12.8]`、Y `[-8, 8]`、Z `[0, 8]`，98×40×20 = 78400。inlet 在 +X，outlet 在 −X，side_left 在 +Y，ground 外法向为 −Z。种子 `(8.13, 4.17, 2.19)` 不在 0–5 级基底格面上；车身原生包围盒 x 最大 2.35 m，种子在盒外。质量字典没有放宽：`maxNonOrtho 65`、边界/内部偏斜 20/4、`maxConcave 80`、`minTetQuality 1e-15`、`minTwist 0.02`、`minDeterminant 0.001`、`minFaceWeight 0.05`、`minVolRatio 0.01`。`minVol -1e30` 是合同写明的禁用项，不是新放宽。

面数与原生 `surfaceCheck` 一致：body 29808，四胎各 2232；五件均闭合、单部件、日志写明非自交。FreeCAD 抽读的 body 与 tyre_FL 哈希与 `STL.sha256` 一致。车身 z 最小 0.245 m，在地面以上；胎体伸到约 −8 mm，符合合同里的地下延伸。

## 未验证，不能当成通过

`levels ((0 5))` 是否会把接缝单元加到 5 级，本关没有对照该构建的 feature 距离判定源码。接地盒 z 只到 0.075 m，而 0 级单元中心在 z=0.2 m，初始单元并不落在盒内。没有体网格，就不能证明四环周围有 5 级单元。v0.2 已验范围也把吸附和 patch 形成留在试验外。

`ground-verdict.json` 的 `PASS` 仍把 clearance、FreeCAD、原生 foam 标为 `NOT_RUN_COORDINATOR`。这些日志是在该裁决之后出现的，本关只观察、未重跑。其中 clearance 对最终 STL 给出前轮约 0.0699 m、后轮约 0.0707 m 的正间隙；这是日志观察，不是本关复算。f32 面环双射、`emesh_bit_match` 和胎-车身 `tested: 0` 同样只是 QA 回执。`tested: 0` 在该脚本里表示三角 AABB 不相交，与 70 mm 间隙可以并存，不能据此说它漏测，也不能由我确认为已复算。

母件三处轮罩对角线翻转的共面和零 Hausdorff，本关只核对了哈希绑定，没有重算。序列化后的胎体 `z_min` 为 −0.00800000037997961 m，比 −8 mm 低 3.80×10⁻¹⁰ m；接触环本身仍在 z=0。这个超出远小于约 4.3 μm 的 `mergeTolerance`，不是坐标对调。每胎另记录省略 16 个落到 binary32 的 h 处零面积薄片；原生检查仍报闭合，本关未逐片复核。

## 把关 2 原回执

来源会话 `01a1f709-a2ed-7c01-947f-76295c8979ca`，轮次 `01a1f70d-9820-7a13-8287-f4fe237fe204`。

**终核结论**

本轮换回执为 `ccs-opencode/hy4 high`，对应现行路由中的把关 2。证据层结论是 **未验证，附阻塞原因**：候选静态字节已冻结且哈希一致，`qa/ground-verdict.json` 的 `PASS` 只覆盖一组静态几何谓词；8 mm 上界存在未闭合的二进制端点差异，跨家族终审的家族配置成立但结论回执未落盘。建议保持所有科学状态不变，不签发执行或精度放行。本轮未写入任何文件。

**证据卡／状态变更草案（未落盘）**

| 字段 | 内容 |
|---|---|
| 编号与作者 | `GEOM-01-GROUND-V01-GATE2-DRAFT`；`twin-validation-pm`，实际 `ccs-opencode/hy4 high` |
| 适用域 | `original-sculpted-fastback-engineering-v2` 的原创离散几何；闭盖、静止、非爆炸、零转向、轮相位 0、名义车高；SI m，X 向前、Y 向左、Z 向上，地面 `z=0`。仅一次静态粗网格几何可行性试验的离散边界与字典 |
| 车辆身份与质量 | 案卷没有年款、市场、配置、驱动或轮胎身份；[BASELINE_PARAMETERS.md](../../../BASELINE_PARAMETERS.md) 虽冻结美国 2024 BMW 330i Sedan RWD / Tesla Model 3 RWD，轮胎规格和试验质量仍为 `missing`。`inputs/audit.json` 明确“signed volumes only; no mass or inertia inferred”。轮胎形状、接触区和网格策略为 `assumed`，厂家接触印迹与变形数据缺失 |
| 授权与版本 | [v0.1 原文](../evidence/geom01-exact-20261117/contract-draft.md) 标“待批准”，[FINAL-INPUT.json](../evidence/geom01-ground-v01-20261119/FINAL-INPUT.json) 写 `execution.state=NOT_AUTHORIZED`。参考工具为 Foundation 14 `14-a4867fc914c1`、固定镜像 `sha256:8908b25b…`；FreeCAD 为 26.3.0、commit `9fb16e7f…`。无求解器、物性、来流速度或气动力系数 |
| 冻结与哈希 | `geometry_and_dictionary_bytes: FROZEN` 可静态核实：7 份清单共 37 条哈希、`FINAL-INPUT` 中 4 份清单哈希、v0.1 哈希 `b581222f…`、原始母件 `27e328a9…`、4 个来源身份、父候选 STL 与派生表示全部匹配，0 处不符。`face-map.tsv` 38,736 行，与 `build/proof-initial.json` 一致 |
| 事前指标与划分 | v0.1 事前写定 `h=0.075 m`、`delta=0.008 m`、四环 X/Y 跨度 ≥37.5 mm、域盒、网格等级及质量阈值；未设归一化误差的物理尺度，未建立标定集／验证集，无独立实测参照。静态 QA 遍历五壳、四环及成对相交；`predicates.py` 与来源脚本字节一致，`check_ground.py` 的差异仅为运行路径、父 OBJ 路径／哈希和方法标签，最终 `PASS` 表达式未改，未发现事后调阈值或挑有利子集 |
| 工程执行结果 | ground-verdict.json（本地归档） 为静态 `PASS`、`held=false`、坏边／坏顶点链接 0；五 STL 为 ASCII，顶点为 Float32 序列化值，面数 29,808／2,232×4；四 eMesh 均 26 点、26 边、z 全为 0，跨度约 140.586×61.952 mm；四字典引用齐全、六边界 patch 和 ground wall 存在。`freecad/import.json` 与 `native-coordinates.json` 记录静态导入及 `surfaceCheck` 输出 |
| 科学验证结果 | **未验证**。`scientificValidation=unvalidated`、`solverReady=false`、`mapEligible=false`；`volume_mesh`、`checkMesh`、solver、clearance coordinator、FreeCAD coordinator、foam native coordinator 均 `NOT_RUN`。[ACCEPTANCE_CONDITIONS.md](../../../ACCEPTANCE_CONDITIONS.md) 的 CFD 2%、整车 5% 门槛仍阻塞，静态 `PASS` 不构成其通过 |
| 不确定度与缺失 | 无 Type A／B、GUM 合成不确定度、Monte Carlo 或覆盖区间；`3.7998e-10 m` 是确定性的 Float32 序列化残差，不是统计误差带。仍缺用户批准、终核结论原件、8 mm 解释或批准容差、QA 脚本哈希清单、源提交／dirty 快照复验、授权接触数据、独立参照及物理尺度 |
| 不能宣称 | 体网格质量、checkMesh 结果、流场或系数、连续 CAD／动态接触认证、真实轮胎接地面、车辆质量或精度、CFD／整车门槛达标、求解器就绪、用户已批准、跨家族终审已闭合。v0.2 条款未作为放行依据，阈值未改 |
| 状态建议 | `ACCEPTANCE_CONDITIONS.md` 与 `PHYSICS_AERO_STATUS.md` 状态列保持原状；保留 `NOT_RUN`、`unvalidated`、`solverReady=false`、`mapEligible=false`、`DRAFT_AWAITING_USER_APPROVAL`，新增 `8mm_binary_endpoint_pending`，由 `vehicle-lead` 在缺口关闭后处理 |

**8 mm 必须保留待决**

v0.1 一处写“最多约 8 mm”，另一处把“偏差上界 8 mm”列为静态门槛，且没有批准浮点容差。实际五 STL 的 Float32 最低 z 为 `-8589935/1073741824 m`，即 `-0.0080000003799796104 m`；相对严格 `-1/125 m` 超出 `51/134217728000 m = 3.799796104431152e-10 m`，约 0.38 nm、相对量 `4.75e-8`。`build/proof-initial.json` 的 `max_downward_deformation_m` 也比精确 `1/125 m` 大 `1/168884986026393600 m`，来自 0.008 的二进制表示。更关键的是，check_ground.py（本地归档） 的最终 `ok` 表达式没有检查 8 mm 上界，所以静态 `PASS` 不能覆盖该项。需由合同所有权人先行明确 8 mm 约束作用于解析变换还是序列化坐标，并批准容差或修订合同；随后重新冻结和复核。不得把差值当作舍入误差自行放行，也不得事后改阈值或用 v0.2 追认旧结果。

**跨家族终审判断**

review/routes.jsonl（本地归档） 记录案卷作者 `gpt-6.2-sol xhigh`、设计 `gpt-6-astra xhigh`、把关 1 `ccs-xai/grok-4.7 xhigh`、终核 `ccs-opencode/hy4 high`；实现／设计、xAI 复核与 Hy4 终核属于不同家族，符合现行路由。旧 `.github/agents/twin-validation-pm.agent.md` 仍写 `deepseek-v4-flash`，但当前 `.codex/agents/twin-validation-pm.toml`、`docs/OMO_ROUTING.md` 和本轮回执均为 Hy4 high。可是 `review/` 只有路由行，没有终核判决正文；父案卷的 review-closure.md（本地归档） 与 Hy4 补证回执明确限定于旧离散几何证据，且“不批准最终接地件、合同或启动体网格”。因此家族边界成立，最终接地候选的跨家族终审结论尚未闭合；本回执只能作为限定范围的静态证据草案。

**实际运行限制**

案卷原有日志显示 `generation.time real 4.20 s`、静态 Foundation 14 容器 `static-foam.time real 8.27 s`（只做字典展开、`surfaceFeatureConvert`、`surfaceCheck`、`surfaceConvert`）、`qa/check-ground.time real 15.37 s`、`freecad/import.json elapsed_s 2.5207`。这些是历史静态执行回执；`ground-verdict.json` 仍把 coordinator 的 FreeCAD、原生 FOAM 和 clearance 标为 `NOT_RUN_COORDINATOR`，需要负责角色解释状态口径。没有体网格、`checkMesh`、求解或三网格收敛结果。

**命令与计时**

实际读取使用 `cat`、`head -n 8`、`tail -n 8`、`wc -l`、`rg -n`、`ls -la`、`diff -u`，覆盖治理文件、五项技能、指定案卷文本、四字典、`face-map.tsv` 首尾、v0.1 原文、父案卷复核链与脚本差异。一次进程内合并计算为 `python3 -B - <<'PY' … PY`：校验清单、源文件、v0.1 哈希，解析五 STL 的 Float32 端点、四 eMesh 点／边，并用 `fractions.Fraction` 计算精确差值。等价的最小复算命令为：

```sh
cd /Users/wuray/Downloads/digit-cat
E=.omo/evidence/geom01-ground-v01-20261119
( cd "$E" && shasum -a 256 -c INPUTS.sha256 STL.sha256 features.sha256 configuration.sha256 FINAL-INPUT.sha256 )
shasum -a 256 -c "$E/parent.sha256" "$E/guard.sha256"
awk '/^[[:space:]]*vertex[[:space:]]/ {z=$4; if (!n++ || z<min) min=z} END {printf "min_z=%.17g; overshoot=%.17g\n", min, (-min)-0.008}' "$E"/case/constant/geometry/*.stl
```

第一次合并脚本因 `parent.sha256` 路径基准写错，在 0.0629 s 后提前退出，前五份清单通过且无写入；修正后的有效进程工具墙钟 0.3836 s、脚本内部 `elapsed_s=0.417104`、读取 51,261,680 字节、`mismatches=0`。两次 Python 墙钟合计 0.4465 s；其余读取命令工具回报 0.0000 至 0.0185 s，`diff -u` 为 0.0001 s，计算预算远低于 10 s。未编译、未启动 Docker、未跑体网格／checkMesh／求解、未外发。

治理路径说明：根级 `AGENTS.md` 已读；根目录 `.github/copilot-instructions.md`、`docs/ENVIRONMENT.md`、`\.github/agents/twin-validation-pm.agent.md` 及五项 `.github/skills/<技能>/SKILL.md` 不存在，原因是实际项目检出在 `project/`。已读取其 `project/` 下同名文件及五项技能正文；未从缺失路径声称加载技能。本轮变更路径：无。
