# EVD-032-INTEGRATION-001：DrivAer 本地实测基准接入的状态变更草案（把关 2：是否能对外宣称）

| 字段 | 内容 |
|---|---|
| 编号 / 日期 | EVD-032-INTEGRATION-001（状态变更草案，不替代证据卡）/ 2026-10-25（Asia/Shanghai） |
| 作者 / 授权 | twin-validation-pm（DeepSeek 家族，high；按 `docs/MODEL_ROUTING.md` 2026-10-24 路由声明 deepseek-v4-flash）；只读核对证据与代码，不改代码、参数、冻结门槛或状态列；未提交、未推送、未外发 |
| 对应证据卡 / 提交 | EVD-032、CFD-BENCHMARK-CANDIDATES-001；工程提交 `bea4431`（代码/工具/说明）、`cad9e64`（证据卡）、`843e67e`（REQ-040 需求文本）；合入候选为 REQ-040 分支 `7025197` 的进行中合并（MERGE_HEAD） |
| 结论 | **本轮材料未发现超出 EVD-032 允许范围的宣称**（未把 DrivAer 当实车/原创车壳验证、未把作者声明当已验证精度、未把 CC BY-NC 内容纳入可分发包、未出现 official_spec 混淆）。但核对时合入**尚未完成**（merge in progress，`src/desktop.cpp` 仍为未合并索引状态，工作树已手工解冲突但未暂存），且无合并后构建 / 测试证据，因此「集成完成 / 已合入 / 可对外宣称」一律**不能宣称**；状态建议维持不变 |
| 建议 | 不授权改动 `ACCEPTANCE_CONDITIONS` / `PHYSICS_AERO_STATUS` / `BASELINE_PARAMETERS` / `PRD` 的任何状态；EVD-032 与 CFD-BENCHMARK-CANDIDATES-001 维持「未验证 / 未经独立复核」 |

本卡是证据把关（把关 2）对 2026-10-25 合入候选的只读核对记录，不是科学验收，也不是发布许可。数据取得与逐文件校验的事实仍来自 DES-026 系列（physics-architect，GPT 家族）与 reference-researcher；本卡只核对这些事实的引用链是否自洽、接入工具与展示页有没有越界宣称。

## 1. 范围与只读边界

核对对象（均实际读取/计算，未修改）：

- `docs/evidence/EVD-032.md`、`docs/evidence/CFD-BENCHMARK-CANDIDATES-001.md`（HEAD 版本，工作树无改动）。
- `tools/cfd/drive-integration.md`、`tools/cfd/drivaer_review.py`、`tools/cfd/tests/test_drivaer_review.py`、`tools/cfd/dataset_registry.json`、`tools/cfd/mean_flow.py`。
- `src/desktop.cpp`（HEAD `bea4431` 版本与合并工作树版本）的证据页按钮段。
- `external-cfd/drivaer/review/index.html`、`integration.json`、各 `COMPLETE`、`flow/flow.json`、`drive-files.json`、`execution-receipt.json`（本地忽略目录，未入库）。
- 冻结文档 `docs/ACCEPTANCE_CONDITIONS.md`、`docs/PHYSICS_AERO_STATUS.md`、`docs/BASELINE_PARAMETERS.md`、`docs/PRD.md` 的 diff 与引用。
- `docs/requirements/REQ-040.md`、`tools/req040/HANDOFF.md`、本轮 staged 的 REQ-040 实现 diff。

本轮**未**：构建、运行 CTest/UI/截图、运行 Python/Node 测试、下载、跑仿真、写代码、提交、推送。使用的只读手段为 `git`（status/diff/log/show/ls-files/grep）、文件 SHA-256 计算、`flow.json` 结构读取。

## 2. 核对基准（核对时点）

| 项 | 事实 |
|---|---|
| HEAD | `843e67e85df462fa094ec86991973f5eb59eefeb`（main），`main...origin/main [ahead 3]`，**未 push** |
| 合入状态 | `git status`：**merge in progress. unresolved conflicts**；`MERGE_HEAD=7025197a13563b509d57ebd75284085fc06a704f`；`src/desktop.cpp` 为 `UU`（索引中仍有 3 个未合并 stage） |
| 工作树解冲突 | `src/desktop.cpp` 工作树**已无冲突标记**（`<<<<<<<`/`>>>>>>>` 计数为 0），DrivAer 按钮段保留在第 657–673 行；但未 `git add`，故未形成 merge commit，未编译、未测试 |
| 已 staged 的 REQ-040 改动 | `CMakeLists.txt`（仅 `desktop.ui_layout*` TIMEOUT 70→210）、`src/desktop_theme.hpp`、`src/paired_window.cpp`、`src/vehicle_scene.cpp/.hpp`、`tests/desktop_ui_test.cmake`、`tools/req040/HANDOFF.md`（新增） |
| 未 staged 的无关改动 | `docs/MODEL_ROUTING.md`、`docs/evidence/status-change-drafts/GATE-INDEPENDENCE-001.md`、`tests/mcp_lab/*`、`tools/mcp_lab/*`（均**不属于**本次 DrivAer 接入） |
| 未跟踪 | `.codex/config.toml`、`build-qt-evd032/`、`build-qt-review/`、`ulw_status.json` |

## 3. 逐条宣称比对（实际表述 vs EVD-032 允许边界）

| # | 位置 | 实际表述（核对到的原文要点） | EVD-032 允许边界 | 判定 |
|---|---|---|---|---|
| 1 | EVD-032 结论 | 数据身份/许可已核；可作 DrivAer 25% 缩比几何的实验基准（provenance `measured`，限零偏航/固定地面/40 m/s 的 Mean 数据）；**不得**作为 BMW 330i / Model 3 的 CdA / 下压力证据，**不得**验证原创车壳；CC BY-NC 整包不得提交 Git | 自身即边界 | 未越界 |
| 2 | EVD-032 §3/§5 | 可作 AeroMap 导入、坐标/符号/参考量、压力测点 Cp 映射、CFD 格式与量纲对照；压力测点无三角拓扑，不得导入车壳压力面、不得积分完整阻力/下压力；力/压力/流场不同时相关 | 同上 | 未越界 |
| 3 | EVD-032 §9 | 把关 1 与把关 2 同为 deepseek-v4-flash（DeepSeek 家族），结论标「未经独立复核」 | 独立性规则 | 未越界 |
| 4 | CFD-BENCHMARK-CANDIDATES-001 | AhmedML / WindsorML / DrivAerStar 登记为 `estimated` / 作者报告、只读候选；DrivAerStar「风洞验证误差低于 1.04%」标**待独立核验**，「不得引用该数字作为本项目任何精度表述」 | 不得把作者声明当已验证精度 | 未越界（明确否定且全仓无其他处把它当已验证） |
| 5 | `tools/cfd/drive-integration.md` | 「接入已核验的Drive资料」；「科学状态保持 unvalidated/map_eligible=false」；「本机仅接入这 4 份，其他 101 份没有被本工具重验；完整 ZIP 的发布者 MD5 仍未核验」；「不重算/覆盖出版系数」「不能进入 pressure_surface_import」 | 仅作 DrivAer 几何基准、不得整包入库 | 未越界（「已核验」应读作 4 文件与冻结 SHA256 一致，见 F4） |
| 6 | `review/index.html` 标题/页眉 | 「DrivAer 实测基准 · EVD-032」「DrivAer 风洞基准」「measured 来源 · scientificState=unvalidated · map_eligible=false · 未经独立复核」 | provenance `measured` 仅限 DrivAer 几何 | 未越界（限定了 unvalidated/未经独立复核） |
| 7 | `index.html` 提示块 | 「仅限源 DrivAer 几何的非商业研究，不参与当前车辆求解」「不能验证原创车壳或 BMW/Tesla」「其他 101 份文件本次没有接入」 | 不得验证实车/原创车壳 | 未越界（显式否定） |
| 8 | `index.html` 正文 | 「二维实测平均尾流…没有第三速度分量，不合成瞬态湍流，不积分车辆力」；载荷表「不是速度/偏航/离地高度地图」「未转换为车体CG六分量」；「压力Cp测点…不导入为车壳压力面」「CSV和DAT不能作为独立标定/验证集」 | EVD-032 §5 同一组限制 | 未越界 |
| 9 | `index.html` 许可段 | CC BY-NC 4.0，「原始数据及本报告仅保留本地，不进入开源/教育版发行包；再分发与商业使用须另审许可」 | 不得纳入可分发包 | 未越界（数据目录被 `.gitignore` 忽略，CMake 无 install 规则，见 §5） |
| 10 | Qt 证据页按钮 | 标签「DrivAer 实测基准 · 独立查看」；tooltip「EVD-032：非商业 DrivAer 载荷/二维平均尾流，不改变当前车辆参数或求解」；打开后提示「measured 来源 / unvalidated / CC BY-NC；不参与当前车辆求解」 | 仅作 DrivAer 几何基准、不改模型/求解 | 未越界；「实测基准」是本轮最强措辞，但主语限定为 DrivAer 且紧邻 unvalidated，属允许域，未出现「已验证/精度」 |
| 11 | `review/integration.json` | `scientificState=unvalidated`、`map_eligible=false`、`independentReview=not_independently_reviewed`、`use=local noncommercial DrivAer geometry reference only` | 同上 | 未越界 |
| 12 | 工程提交说明 | `bea4431` 写明「verified DrivAer benchmark」但同句限定 unvalidated/map_eligible=false 与两关同族；`cad9e64` 写明「Committing the originals does not promote any claim」 | — | 未越界（提交说明自带限制） |
| 13 | `external-cfd/drivaer/execution-receipt.json`（忽略目录本地回执，**未入库**） | 有 `"independentReview": "DeepSeek Flash high scoped code review: … overall independent/scientific review remains open"`、`"gpt_family_review": "pending"` | 同族复核不得称独立 | 措辞风险（非正式宣称号）：同一字段把同族 scoped review 记为 `independentReview`，仅靠后半句限定。若被对外引用会被误读，见 F2 |

结论：未发现 `official_spec` 混淆（全仓新材料的 official/官方 出现处均为否定句），未发现把 DrivAer 当实车/原创车壳验证，未发现把 DrivAerStar 的 1.04% 当已验证精度，未发现把 CC BY-NC 数据放进 Git 或发行包。

## 4. 哈希与一致性核对（只读重算）

### 4.1 四份本地输入

| 文件 | 字节 | 实测 SHA-256 | 与 drive-integration / registry / mean_flow / integration.json 一致 |
|---|---:|---|---|
| ESTATEBACK_Force.csv | 1423 | `1b0fa036…bad8ec` | 一致 |
| FASTBACK_Force.csv | 1417 | `0829a906…de87a` | 一致 |
| NOTCHBACK_Force.csv | 1417 | `d01becd6…45ff1` | 一致 |
| FASTBACK_Y=0_FlowField_Mean.dat | 8605768 | `25a150c2…f2b7dc` | 一致 |

另：`DES-026-sources.md` §5 记录的三份力 CSV 哈希与上表、与 `docs/evidence/EVD-032.md` 的引用一致；`EVD-032` 引用的 105 文件（33 CSV+72 DAT）、总字节 306,013,281、集合摘要 `b9996663…` 与 `DES-026-data-audit.md` 记录一致；EVD-032 §5 的 2,501,625 行 / 1,012,911 行 -9999（约 40.49%）与 DES-026-data-audit 一致（均为**继承**值，本卡未重算 105 文件，见 F5）。

### 4.2 COMPLETE 标记

| 标记 | 内容 | 实测绑定对象 | 结果 |
|---|---|---|---|
| `review/COMPLETE` | `e87cfc27…46de2` | `sha256(index.html)` = `e87cfc27…46de2`，且等于 `integration.json` 的 `index_sha256` | 一致 |
| `review/ESTATEBACK/COMPLETE` | `c36d953a…c542` | `sha256(ESTATEBACK/sample.json)` | 一致 |
| `review/FASTBACK/COMPLETE` | `5fba763a…588` | `sha256(FASTBACK/sample.json)` | 一致 |
| `review/NOTCHBACK/COMPLETE` | `7d39c95f…e143f` | `sha256(NOTCHBACK/sample.json)` | 一致 |
| `review/flow/COMPLETE` | `mean-flow-2d-1` | 由 `mean_flow.py` 写入的 schema 标识（非哈希） | 与代码一致 |

内容一致性抽查：`flow.json` 为 435×265 网格、115,275 点，其中有效 69,093 / 无效 46,182，与 `execution-receipt.json` 的「69093 valid + 46182 invalid」一致；`index.html` 载荷表 24 行，三份 CSV 各 9 个物理行（表头+8 条 PIV 截面）且均 20 列，与页面「每种 8 个测量截面记录，共 24 行」「完整来源/20 列」一致；`frame=source_xz`、`y_m=0`、`units=m, m/s`、`scientificState=unvalidated`、`map_eligible=false`。

**标记覆盖的缺口**（见 F3）：根 `COMPLETE` 只绑定 `index.html`，不覆盖 `flow.html`、`integration.json` 与子包 `sample.json`；Qt 按钮只检查 `index.html` 与 `COMPLETE` 是否存在，不校验哈希。

### 4.3 执行回执与源码身份

| 项 | 结果 |
|---|---|
| `drivaer_review.py` / `test_drivaer_review.py` / `drive-integration.md` | 工作树与 HEAD blob 的 SHA-256 **均等于**回执 `source_sha256` |
| `src/desktop.cpp` | 回执 `afcf12b7…` = `bea4431`/HEAD blob 的 **CRLF 变体**（LF blob `0a87aa70…`）；当前合并工作树为 `90f814a2…`（CRLF）→ **回执只覆盖合并前 `bea4431` 版本，不覆盖合并候选** |
| 生成页 | 当前 `index.html` SHA-256 = 回执 `post_fix_generated_index_sha256` = 根 `COMPLETE` |
| 测试数 | `test_drivaer_review.py` 实有 5 个测试，与提交说明「5/5 OK」相符；回执 `qt_tests: 8`、`python_tests: 73` 等均为合并前候选的执行记录 |

### 4.4 REQ-040 文本身份

`docs/requirements/REQ-040.md` 的 SHA-256 = `31da99d0c3720865984b50920e0e1425caea5521b167f7e306fc3e40d381b664`，与 `tools/req040/HANDOFF.md` 声明的用户批准哈希一致；HEAD 与工作树字节相同。

## 5. Git 与数据入库核对

| 检查 | 结果 |
|---|---|
| `git ls-files external-cfd` | **空**；`git log --all -- external-cfd` 也为空 → 原始 Loughborough 数据从未入库 |
| 忽略规则 | `.gitignore:14` `/external-cfd/`；`git check-ignore -v` 对 `external-cfd/drivaer/review/index.html` 与 `raw/FASTBACK_Force.csv` 均命中该规则 |
| 本轮提交内容 | `bea4431` 仅 4 个代码/工具/说明文件，`cad9e64` 仅 2 张证据卡，`843e67e` 仅 REQ-040 文本；**均无原始数据或大写值表** |
| 可分发包 | `CMakeLists.txt` 的 install/CPack 未引用 `external-cfd`；CC BY-NC 生成页与数据仅存在于忽略目录 |
| 冻结文档 | `git diff 105f48a..HEAD -- docs/ACCEPTANCE_CONDITIONS.md docs/PHYSICS_AERO_STATUS.md docs/BASELINE_PARAMETERS.md docs/PRD.md` **为空**；工作树相对 `105f48a` 与 staged 相对 `105f48a` 的同一命令也为空 |
| 冻结文档引用 | 四份冻结文档中无 `EVD-032` 引用（无提前改状态） |
| push 状态 | `main` 领先 `origin/main` 3 个提交，核对时未 push |
| 卫生风险 | `build-qt-evd032/`、`build-qt-review/` 未被忽略且未跟踪（内含构建产物与测试夹具副本，未发现 Loughborough 数据）；`review-before-marker-fix/` 为旧一轮生成目录，仍与标准 `review/` 并存（均被忽略） |
| 既有数据许可 | `car-data/drivaernet/DrivAerNetPlusPlus_*.csv` 为本轮之前已跟踪（提交 `34b1208`/`cd07354`），`CAR_3D_DATA_SOURCES.md` 记其数据声明为 CC BY-NC 4.0；**不属于**本轮 diff，但仓库/发行若商业化须另审（见 F6） |

## 6. REQ-040 合入是否引入科学精度声明

| 检查 | 结果 |
|---|---|
| 需求文本 | REQ-040 自述「仅 UI 工程合同，不表示实现、测试或科学验收完成」「不新增科学精度门槛」「不宣称整款桌面应用已获 WCAG AA 合规认证」「不以此宣称医学意义的疲劳改善」 |
| 既有门槛引用 | §2 的 A5（P95 ≤ 16.7 ms、反馈 P95 ≤ 100 ms）为软件性能；A6 只引冻结「主要标量误差 ≤ 5%」「无授权参考数据只能发布未校准研究原型」，属引用而非新增声明 |
| 排除范围 | §3 明确不改物理/积分器/参数、不新增 CFD/车型校准/真实压力/整车下压力、不把烟流/热色标/原创外壳当科学结果；§7 保留「未验证 / 非 CFD / 数据缺失」 |
| staged 实现 diff | `CMakeLists.txt` 仅 UI 测试超时；主题/布局/`vehicle_scene`/UI 测试为显示与断言改动，抽查未见力/压力/气动常数的数值改写；未改冻结文档 |
| 判定 | **未引入科学精度声明**；REQ-040 仍只是 UI 工程合同，其实现与测试尚未由把关 1 复核、合入候选未构建测试，不能据此宣称任何实现/科学验收 |
| 附带事实 | 合并工作树保留了 DrivAer 按钮段（657–673 行），但 `tests/` 中**没有**引用 `drivaerReference` 的自动断言；其可用性目前只有合并前的手动回执支撑 |

## 7. 发现与处置

| 编号 | 级别 | 发现 | 处置建议 |
|---|---|---|---|
| F1 | **阻塞（状态层面）** | 合入未完成：`src/desktop.cpp` 仍 `UU`（索引未解决），未生成 merge commit；无合并后构建/CTest/format-check 证据。此时对外称「已合入 / 接入完成」不成立 | 由集成者 `git add src/desktop.cpp` 完成 merge commit，再对合并候选重跑受影响测试、UI 测试与 format-check；证据落盘前本卡只承认「工程提交已存在、合入进行中」 |
| F2 | 限制 | `execution-receipt.json` 的源码身份只覆盖合并前 `bea4431`（`desktop.cpp` 为 CRLF 变体 `afcf12b7`），当前合并工作树为 `90f814a2`；回执中 `independentReview` 字段把 DeepSeek 同族 scoped review 记为「independentReview」（后半句限定「overall … remains open」） | 不得把回执当作合并候选证据；对外引用前把该字段改为「same-family review / independence open」或删去 |
| F3 | 限制 | 根 `COMPLETE` 只绑定 `index.html`；`flow.html`、`integration.json`、子包未被根标记覆盖；Qt 只查存在性不查哈希；旧 `review-before-marker-fix/` 仍并存 | 写入 EVD-032 的残余限制即可；如需更强完整性，另行增加覆盖清单哈希（属工程改动，须走需求/复核） |
| F4 | 措辞建议（非阻塞） | 「接入已核验的Drive资料」「已逐字节核对」在严格意义上指「与工程冻结 SHA256 一致」，且 101 份文件/完整 ZIP 未重验；页眉「实测基准」是最强措辞 | 可选改为「与工程冻结 SHA256 一致的 4 份本地文件」与「DrivAer 实验基准（仅几何参照）」，避免读者把 4 文件核对扩读为 105 文件或发布者身份认证；不改也不构成越界，因上下文已限定 |
| F5 | 限制 | EVD-032 的「105 文件身份已核」继承自 DES-026（GPT 家族）与 reference-researcher，本卡只核引用链自洽（数量/字节/摘要/三份 CSV 哈希均一致），未重算 105 文件、未核发布者 MD5 | 继续按 EVD-032 的原文表述，不得升级为「本次独立重验 105 文件」 |
| F6 | 既有事项（本轮外） | 仓库跟踪的 DrivAerNet++ 两份 CSV 声明 CC BY-NC 4.0，属本轮之前提交；不在本次 diff，也不在打包 install 规则内 | 交 vehicle-lead 记录：仓库/发行保持非商业；不在本卡变更范围 |
| F7 | 卫生 | 未跟踪 `build-qt-evd032/`、`build-qt-review/`；未 staged 的 `MODEL_ROUTING.md`、`GATE-INDEPENDENCE-001.md`、`tests/mcp_lab/*`、`tools/mcp_lab/*` 与本接入无关 | 不要把上述文件扫进本次 merge commit；构建目录建议在提交前清理或加入忽略 |

## 8. 仍不能宣称的清单

1. 不能宣称 DrivAer 数据验证了**原创车壳**、BMW 330i / Model 3 的 CdA 或整车下压力——EVD-032 §3 与页面均明确排除，本轮无任何整车对照运行。
2. 不能宣称项目气动模型「已验证」或精度被提高——无新 measured 整车参照、无标定/验证划分，科学状态仍 `unvalidated`。
3. 不能宣称 DrivAerStar「<1.04%」为已验证精度——该数字仅为作者报告，标「待独立核验」，不得用于任何对外精度表述。
4. 不能宣称 105 文件或完整 ZIP 在本次接入中被重验——本次只接入并逐字节核对 4 份；发布者 MD5 仍未核验。
5. 不能宣称接入材料构成 AeroMap、三维压力面或完整流场——力 CSV 是 8 个 PIV 截面/形态的 24 行记录，流场是二维均值切面（无第三速度分量，含 -9999 掩码）。
6. 不能宣称 DrivAer 数据可填 baseline 缺项、可记 `official_spec` 或升级任何参数来源等级。
7. 不能宣称「已合入 / 集成完成 / 可发布」——F1 未关闭（merge 未完成、无合并后构建测试证据）。
8. 不能宣称 CC BY-NC 内容可商用或可纳入开源/教育版发行包；也不得把本地忽略目录的数据打包。
9. 不能宣称两道把关相互独立或已完成独立复核（见 §10）。
10. 不能宣称任何状态列据此变更——本卡建议全部维持不变，且无权改冻结文档。

## 9. 状态变更建议

| 文档 / 位置 | 当前状态 | 建议状态 | 依据 |
|---|---|---|---|
| `ACCEPTANCE_CONDITIONS.md` 状态列 | 原状 | **不变** | 无新整车/CFD 科学运行，无新 measured 整车参照 |
| `PHYSICS_AERO_STATUS.md` 状态列 | 原状 | **不变** | 同上；DrivAer 数据仅作几何基准 |
| `BASELINE_PARAMETERS.md` 各参数/来源等级 | 原状 | **不变** | 未写入任何参数，未升级来源等级 |
| `PRD.md` 冻结门槛 | 原状 | **不变** | 无门槛修订，REQ-040 仅 UI 工程合同 |
| EVD-032 | 未验证 / 未经独立复核 | **不变** | 本卡未增加独立核验 |
| CFD-BENCHMARK-CANDIDATES-001 | 未验证 / 未经独立复核 | **不变** | 均为只读候选，未升级 |
| EVD-018 §2 measured 行 | 旧表述「Loughborough 原件本机缺失」 | 按 EVD-032 §4 修正为「已取得、但当时未放入该任务工作树」，**不改验收状态** | DES-026 §6 的 105 文件身份核对 |
| REQ-040 | 已批准（仅 UI 工程合同） | **不变**；不表示实现、测试或科学验收完成 | REQ-040 状态行 / §8.2 |

## 10. 独立性与限制（两关同族 → 未经独立复核）

- 2026-10-24 路由：把关 1（simulation-reviewer）与把关 2（twin-validation-pm）均为 `deepseek/deepseek-v4-flash`（**DeepSeek 家族**）；设计/实现/需求链为 `gpt-6.1-sol`（GPT 家族）；`gpt-6-astra` 属 GPT 家族且仅限生产链难题，不得用于把关；`deepseek-v4-pro` 与 GLM 家族已停用，第三审计模型 disabled / reserved。
- 因此**两关同属 DeepSeek 家族 → 本卡结论标「未经独立复核」**；不得以「两个不同角色」冒充「两个不同家族」。该结论在可运行其他家族环境（或引入第三家族）并按同一 diff / 制品 / 日志重跑前持续有效，且不得据此作任何对外精度表述或科学验收。
- 本卡也不替代 EVD-032；EVD-032 仍是 Loughborough DrivAer 数据集的准入卡（身份/许可/适用域），本卡只登记 2026-10-25 合入候选的宣称边界与状态建议。

## 11. 解除限制的前置条件

1. 完成 merge commit（解决 `src/desktop.cpp` 索引冲突，保留 DrivAer 按钮与 REQ-040 布局），记录最终 commit/tree。
2. 对合并候选重跑受影响构建、`desktop.ui_layout*`、按钮缺失/打开失败诊断、集成 CTest 与 format-check，保存逐项结果（不能用合并前回执代替）。
3. 把关 1（simulation-reviewer）对合并候选出结论；把关 2 需在可运行其他家族的环境重跑，方可改标「已独立复核」。
4. 如要升级任何状态列，须由 `twin-validation-pm` 新出证据卡、`vehicle-lead` 落盘，并经用户审核；本卡不授权。

## 12. 收口更新（2026-10-25，仅追加；前文不改）

- 合并已提交（核实时 HEAD `155f745`）：DrivAer 代码 `bea4431` + 证据 `cad9e64`；REQ-040 合并提交 `d8550c6`（冲突解决同时保留 DrivAer 按钮与 `sceneDetails_`/`thermalScale_`，其 `desktop.cpp` 内容与 REV-073 审阅的工作树版本一致：LF blob `8dae0e10…` / CRLF 变体 `90f814a2…`）；测试登记 `eb8ecc7`；把关 1 记录 `REV-073`=`99a259e`；本草案 `bd74728`；vehicle-lead 状态记录 `155f745`（仅 `NEXT_STEPS.md`）。**F1 已解决**；核对时 `main` 仍领先 origin、未 push。
- 实际验证（由 lead 报告，本卡只读佐证）：`W:\build` 构建通过；完整 CTest **263/266 Passed**；`desktop.ui_layout`、`desktop.ui_layout_dpi125`、`desktop.ui_layout_dpi150` 依 REQ-040 §1.3 以 `REQ-040_LIMITED_ENVIRONMENT` 标 **Skipped（环境受限）**；`format-check` 退出 0（无落盘回执，按 lead 报告记录）。佐证：`build/Testing/Temporary/LastTest.log` 显示三项按该正则跳过，`LastTestsFailed.log` 恰只列这 3 项、无其他失败；`ui-layout.json` 显示 100% 可用 2560×1080（帧 4/1920×1080 受限）、125% 2048×864（帧 0、4 受限）、150% 1707×720（帧 0、1、4 受限）；受限帧唯一失败为 `requested-client-size-not-honored` 且 `sizeCapped=true`，可兑现帧的布局断言通过，`nativeMonitorOperation` 均标 NOT-RUN。
- 因此只能称「合并候选构建通过、263 项 CTest 通过、3 项 UI 矩阵因环境原因 NOT-RUN/Skipped」，**不能**称 REQ-040 §1.3 矩阵全部通过（高 DPI 矩阵仍未运行）。`ui-layout.json`（150% 报告）证据页含 `drivaerReference` 控件（enabled、11 pt、`textFits=true`），说明合并保留了按钮且布局容纳其文案；但点击/缺失/失败诊断无自动化断言、合并后未重新手测，不得称「DrivAer Qt 入口已合入并验证」。
- F2/F3 不因合并改变：`execution-receipt.json` 仍是本地未入库回执，其 `independentReview` 措辞不准确，勿对外引用；根 `COMPLETE` 只绑定 `index.html`、Qt 只查存在性。`eb8ecc7` 已把该残余写入 `tools/cfd/drive-integration.md`，按本地可信文件管理。
- F7 确认：`d8550c6`（8 个代码/说明文件）、`eb8ecc7`（3 个文件）、`155f745`（仅 `NEXT_STEPS.md`）均未扫入 `MODEL_ROUTING`、`GATE-INDEPENDENCE-001`、`tests|tools/mcp_lab/*` 等无关未提交改动，也未提交 `build-qt-*`、`.codex/config.toml`、`ulw_status.json`。
- 状态与独立性不变：`ACCEPTANCE_CONDITIONS` / `PHYSICS_AERO_STATUS` / `BASELINE_PARAMETERS` / `PRD` 无改动；EVD-032 与 CFD-BENCHMARK-CANDIDATES-001 仍「未验证 / 未经独立复核」；两关同属 DeepSeek 家族不变。
- push 风险评估：**没有新的阻止 push 的声明风险**，前提是 push 后口径保持——(1) 三项 `desktop.ui_layout*` 写 Skipped/NOT-RUN，不写「矩阵通过」；(2) 不引用 `execution-receipt.json` 的 `independentReview` 字段作为独立复核；(3) 不称 DrivAer Qt 入口经自动化验证或科学状态升级；(4) 不把 `external-cfd`/生成 HTML 纳入发行。上述前提已由 `155f745` 与 `eb8ecc7` 文本满足。本段为追加，尚未提交。
