# GEOM-01 胎底接地 v0.1 修订件核对回执

总设计师于 2026-11-19 收取外形设计师回执并核对最终清单。修订仅涉及四胎导出。候选身份为 `GEOM-01-WELL-DIAGONAL-01-GROUND-V01-INWARD`，组合 SHA256 `3400a0dcc39e3b5d1d864e531cc19e7572ff34c13087706b7545ace5d7c4c0c4`。13 个输入、逐面映射、STL / 特征 / 配置清单、最后的组合文件均核对相符。首版冻结件的 13 项输入和逐面映射仍通过旧清单校验。

## 交付判定

- 在最终导出坐标中，每胎一个焊接顶点向上移动一个 binary32 表示间距。其余顶点坐标及面序相同。4 个 z=0 接地环均为 26 边。胎底实测深度 7.999999448657036 mm；距严格 8 mm 上限约 0.55 nm。GLM 独立生成四胎，输出与修订文件逐字节一致。
- 导出器重算了 ASCII STL 的派生法向量。FL/RR 各 262 面、FR/RL 各 264 面的法向文本随之变化，包括部分角点未动的面。几何复核覆盖顶点和拓扑，其他读取器对法向文本的处理未验证。
- Hy4 复算通过闭合、接地环、自交和包含关系。它复核时 `FINAL-INPUT.json` 仍引用旧值；总设计师随后核过更新清单及其输入。正式把关 1 缺少独立签字，整体状态为“未经独立复核”。
- 修订目录的 `review/routes.jsonl` 将 author 记作 `gpt-6.2-sol`。实际模型以各轮 `turn_context` 为据：首版 `01a1f706-fba4-7c51-ab5a-eaac9edd6465` 由 OpenAI `gpt-6.2-sol/xhigh` 生成；修订 `01a1f71e-ed69-7180-bd1a-949fd7755eca` 由 xAI `ccs-xai/grok-4.7/xhigh` 生成；GLM 复算 `ccs-opencode/glm-5.3-flash/max`，Hy4 终核 `ccs-opencode/hy4/high`。修订作者与指定把关 1 同家族，按 `project/AGENTS.md` §5 留待处理。GLM 的复算不变更原作者身份。
- FreeCAD 保存件重新读入成功。设计师报告 GUI 底视图已见车身和四胎，展开模型树时 Qt 辅助功能崩溃。运行准备仍需核对全阶段单元硬限、资源预算及执行入口；本轮 `volume_mesh/checkMesh/solver = NOT_RUN`，粗网格等待用户单独确认。

## 四胎独立复算原回执

来源会话 `01a1f725-6d10-78d1-a1a4-58b7be26714b`，轮次 `01a1f725-6d25-7690-8c97-7ab227368857`。以下为该会话检查当时的快照。

只读复算完成，未改动冻结证据目录，只在 `/private/tmp/geom01-inward-independent/` 写入四个 STL。没有运行 OpenFOAM、`checkMesh` 或求解器。

| 文件 | 改变角点数 | min z（旧 → 新） | 修订后精确体积（m³） | 独立 SHA256 | 已发布 SHA256 | 逐字节相同 |
|---|---:|---|---|---|---|---|
| `tyre_FL.stl` | 8 | `-0.0080000003799796104` → `-0.0079999994486570358` | `0.029949772658020209291131439801106063547401237949034206546154261256257692972819010` | `2feeab1de75d62608075d376f167b8a0ba4edc9ab7fa7f8f9a90798a1bab0972` | `2feeab1de75d62608075d376f167b8a0ba4edc9ab7fa7f8f9a90798a1bab0972` | 是 |
| `tyre_FR.stl` | 8 | `-0.0080000003799796104` → `-0.0079999994486570358` | `0.029949772658020201374498057737316955300412602928676146044987641895810763041178385` | `02b60d0e77a27fad305caddb23528ab47a8ef9f8d38e6b1a5d44dc150b35d964` | `02b60d0e77a27fad305caddb23528ab47a8ef9f8d38e6b1a5d44dc150b35d964` | 是 |
| `tyre_RL.stl` | 8 | `-0.0080000003799796104` → `-0.0079999994486570358` | `0.029949772658020201374498057737316955300412602928676146044987641895810763041178385` | `f90f76c1a9ea3b7ad05ea70a2407827b0cc65b64c8a1b6dc8a3d97af1c471d07` | `f90f76c1a9ea3b7ad05ea70a2407827b0cc65b64c8a1b6dc8a3d97af1c471d07` | 是 |
| `tyre_RR.stl` | 8 | `-0.0080000003799796104` → `-0.0079999994486570358` | `0.029949772658020209291131439801106063547401237949034206546154261256257692972819010` | `b25641be03582792c54e2bd2aa615acfbb99d8e36273296ebddc7c0cc25a57a9` | `b25641be03582792c54e2bd2aa615acfbb99d8e36273296ebddc7c0cc25a57a9` | 是 |

实现规则是：只改精确 binary32 中严格小于 `-1/125` 的 z；对这些负值做 IEEE 位整数减一，产生朝 +0 的下一档。每个文件恰好 8 个被改角点，新旧 min z 都是上表两个值。其他坐标未改。normal 按修订后三角面用双精度叉乘、`sqrt(math.fsum(...))` 归一，并以 `.17g` 输出；vertex 用能回读同一 binary32 的 `.17g`。面序保持不变。

验证结果：

- 四个独立 STL 与发布件 `cmp` 均退出 0。
- `body.stl` 冻结与发布目录 `cmp` 退出 0。
- 四个 `tyre_*-contact.eMesh` 冻结与发布目录 `cmp` 均退出 0。
- 体积用 `fractions.Fraction` 对 binary32 坐标做有理数三角形有向体积求和；这里假定 STL 面序构成闭合外壳。
- 未安装依赖，未运行体网格、`checkMesh` 或求解器。

已读取 `project/AGENTS.md`、`project/.github/copilot-instructions.md`、`project/docs/ENVIRONMENT.md`、`project/.github/agents/cpp-implementer.agent.md`，以及五个指定技能文件。仓库根目录本身没有这些文件；它们在 `project/` 子树中。

实际运行模型身份：UNKNOWN（当前工具接口未暴露模型身份）。本结果是只读复算，不是独立终审。

## 静态终核原回执

来源会话 `01a1f725-7b08-7a71-b8ae-bbbc5fa90e77`，轮次 `01a1f725-7b1f-7623-b5e2-1ff43eb67d56`。以下为该会话检查当时的快照。

本会话按用户指派承担 Hy4 终核；签字范围只覆盖本轮实际复算的静态事实和治理缺口。根级 `AGENTS.md`、`project/AGENTS.md`、`project/.github/copilot-instructions.md`、`project/docs/ENVIRONMENT.md`、`project/.github/agents/twin-validation-pm.agent.md` 及 `project/docs/OMO_ROUTING.md` 已读。根工作区的 `.github/` 和 `docs/ENVIRONMENT.md` 不存在，实际项目检出在 `project/`；五个指定技能的 `SKILL.md` 均从 `project/.github/skills/` 完整读取。

**通过项**

- 按顶点坐标语义，四胎各 2232 个面中恰有 8 个 facet/corner 出现位置的 `z` 改变。焊接后，这 8 处对应每胎 1 个唯一顶点。冻结值 `-8589935/1073741824 m` 低于 `-1/125 m`，新值 `-4294967/536870912 m` 是朝域内升一档的 binary32，步进 `1/1073741824 m`，比界高 `37/67108864000 m`。所有 `x/y`、其余 `z`、面序和结构相同；冻结件中低于界的 `z` 出现数也是每胎 8，修订件中为 0。用项目 Python 3.12.6 在内存中重跑 inward_round.py（本地归档），生成的四份 STL 及 inward-round.json（本地归档） 与现有字节完全一致。
- `body.stl`、四条 `*-contact.eMesh`、`blockMeshDict`、`controlDict`、`meshQualityDict`、`snappyHexMeshDict` 与冻结目录逐字节相同，`cmp` 均为 0。相应的 `features.sha256`、`configuration.sha256` 校验通过；`parent.sha256` 的 9 条父件哈希和冻结目录的受检 `snappyHexMeshGuarded` 哈希均通过。`build/face-map.tsv`、`build/proof-initial.json` 亦逐字节相同。
- ground-verdict.json（本地归档） 的 `verdict` 确为 `PASS`，`held=false`；四胎 `z_min` 均为 `-4294967/536870912`。我用项目 Python 3.12.6 重跑静态 check_ground.py（本地归档），拦截全部写操作，14.859 秒后生成的 `ground-verdict.json`、`predicate-proof.json` 与现有文件逐字节相同；判据脚本相对冻结件只改了缺件分支的输出文件名，最终 `PASS` 表达式未改，`predicates.py` 相同。
- 闭合、四环、自交字段由文件和独立解析共同确认：五壳有向边成对、单部件、正体积，重复面、退化面、坏顶点链接均为 0；每胎从 `z>0` 面集导出一条 26 边、`z=0`、无跨平面边的闭环，四条 eMesh 均有 26 点、26 边、单环且与截环逐位匹配；`ground_holes=4`，外边界复形 `pass=true`。四胎自交各精确检查 14949 对，`illegal=[]`、`hold=false`；全部相交项无非法、无 hold，包含检查通过。胎与 body、胎与胎的 `tested=0` 来自 AABB 不相交。
- 版本与方法记录可核对：Foundation 14 `14-a4867fc914c1`，FreeCAD `26.3.0` commit `9fb16e7f981adb09f7d7f130ce085d68e9825358`；freecad/import.json（本地归档） 记录的五件 STL 哈希与当前文件一致。静态判据遍历全部四胎坐标，没有挑选子集或看到结果后调整界限、物理尺度或参数。

**失败项**

- 严格按整份 STL 字段或字节差异理解“只改 `z`”，此项不成立。`inward_round.py` 全量重算了 `facet normal`：FL/RR 各 262 面、FR/RL 各 264 面的法向令牌改变，其中每胎 8 面有 `z` 改变，其余 254/256 面只有派生法向变化。冻结法向符合原生成脚本的直接点积公式，修订法向符合新脚本在 Python 3.12.6 下的 `sum` 公式；无角点变化的面上最大分量差 `2.22e-16`，`z` 改变面上最大分量差 `3.02e-8`。静态 QA 只读 `vertex` 行，不验证法向。若“每胎 8 个角点”要求 8 个不同的焊接顶点，也不成立，实际为 8 个 facet/corner 出现位置、1 个唯一顶点。
- 修订件的身份清单未更新。`INPUTS.sha256` 与 `STL.sha256` 对四胎各报 4 次 `FAILED`；[FINAL-INPUT.json](../evidence/geom01-ground-v01-inward-20261119/FINAL-INPUT.json) 仍绑定冻结 STL 哈希、`geometry_and_dictionary_bytes: FROZEN` 和 `execution.state=NOT_AUTHORIZED`。这些文件可证明冻结父件来源；修订件哈希目前由 `inward-round.json`、`ground-verdict.json` 和 `freecad/import.json` 记录。修订目录还缺 `guard.sha256`。
- 按 [project/AGENTS.md §5](../../../../AGENTS.md)，题设中的 xAI Grok 自查不闭合独立把关 1。修订目录的 `review/` 为空；冻结目录 routes.jsonl（本地归档） 只记录旧候选的 `gpt-6.2-sol` 作者、`gpt-6-astra` 设计、`ccs-xai/grok-4.7` 复核和 `ccs-opencode/hy4` 终核，不是本修订的把关 1 回执。本修订应标 **未经独立复核**；本次 Hy4 终核不能补齐该关。
- 授权仍未闭合：v0.1 合同标“待批准”，`FINAL-INPUT.json` 明确 `NOT_AUTHORIZED`。修订件没有新的用户批准或冻结候选身份记录。

**未核对项**

- 本会话实际模型家族的派发回执不在证据目录中。“Hy4 终核”来自用户指派，我不把模型身份列为已核对事实；若实际回执不是 `ccs-opencode/hy4`，按 §5 保留 **未经独立复核**。`project/.github/agents/twin-validation-pm.agent.md` 仍写旧模型，当前 `project/.codex/agents/twin-validation-pm.toml` 与 `docs/OMO_ROUTING.md` 写 Hy4。
- 修订目录没有本轮 `qa/check-ground.stdout` / `check-ground.time`。`freecad/import.json`、`logs/clearance.stdout` 及受检二进制哈希属于现有回执或冻结目录记录；本次没有重跑 FreeCAD 原生导入、Foundation 原生表面工具、clearance、体网格、checkMesh 或求解器。`ground-verdict.json` 的 `clearance`、`freecad`、`foam_native` 仍是 `NOT_RUN_COORDINATOR`。
- 法向变化对任何下游读取器的影响未核对；车型年款、市场、配置、驱动、轮胎、质量定义、授权接触数据、独立实测参照、统计误差带、标定/验证划分及三网格收敛均缺失。本次没有事后调阈值，也没有建立归一化误差的物理尺度。
- 只读证据卡草案的适用域限于 `original-sculpted-fastback-engineering-v2` 的 v0.1 inward binary32 静态离散几何：SI 米、Z 向上、`z=0` 地面、静止、零转向、名义车高，且仅适用于这两个目录的当前字节快照。不确定度只有确定性的 binary32 单档步进 `9.313e-10 m` 和界内余量 `5.513e-10 m`；没有 Type A/B、GUM、Monte Carlo 或覆盖区间。不能宣称体网格质量、checkMesh 结果、CFD 或整车精度、真实轮胎接地面、求解器就绪、精度达标或状态变更；建议保持 `unvalidated`、`solverReady=false`、`mapEligible=false`，草案不落盘。

明确状态：`volume_mesh = NOT_RUN`；`checkMesh = NOT_RUN`；`solver = NOT_RUN`。scope.md（本地归档） 与 `FINAL-INPUT.json` 均如此记录，本轮也没有运行体网格。静态 `PASS` 只覆盖上述表面几何谓词。全程只读，未修改任何文件；审计后两目录最近 3 分钟无文件改动，`qa/` 哈希不变。
