# 实施验证记录

日期：2026-10-28。当前为实施中，尚无最终验收结论；工程执行与科学验证分开。

## V001 — 来源、环境与隔离（T001—T003）

- baseline：main 与 origin/main 均为 `57de3ecedf66a86b331868b6159a65a25f015322`；规划候选源码未变化。只核对本地远端引用，本次没有重新 fetch。
- 原工作区：`C:/Users/leiwu/indigit-cat`，tracked/staged diff 为空；未跟踪 `.specify/`、`specs/`、`car-data/Mean Results/` 原样保留。
- 实施根：`C:/Users/leiwu/.codex/worktrees/a344/indigit-cat`；分支 `codex/simplify-code-index-20261028`。原生 worktree 工具创建并核对 HEAD；没有复制旧 build 或原始数据。
- 输入：本功能 9 个 Markdown、feature.json、宪章占位模板、6 个 PowerShell 脚本及 5 个模板，共 22 文件；复制前后 SHA256 全相同。完整清单在本地 `build/feature-001-evidence/copied-inputs.json`。宪章未批准，现行 AGENTS/项目契约继续约束。
- 前置：check-prerequisites -Json -RequireTasks -IncludeTasks 退出 0；requirements.md 16/16，标记未修改；extensions.yml 不存在。分析阶段核对 FR/SC 覆盖、39 任务依赖无环，无阻断项。

| 工具 | 实测版本 | 实际路径 |
|---|---|---|
| Python | 3.12.6 | `C:/Python312/python.exe` |
| CMake / CTest | 3.31.6 | `C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/.venv/Scripts/` |
| Ninja | 1.11.1.git.kitware.jobserver-1 | 同上 `ninja.exe`；与 ENVIRONMENT 中包 1.11.1.3 的程序输出一致 |
| MinGW g++ | 13.1.0 x86_64-posix-seh | `C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/qt/Tools/mingw1310_64/bin/g++.exe` |
| clang-format | 23.1.3 | `C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/llvm/bin/clang-format.exe` |

这些已登记工具只读复用，使用显式绝对路径和私有全新 build；不复用历史应用二进制。Qt/Chrono/CFD/MCP live 不属于这两项改动的必需路径，未执行其安装或科学验证。PATH 中其他 CMake/Python 不作为替代。现有 .gitignore 覆盖 build、工具 SDK、Python cache；本轮没有新增依赖或必要忽略规则。

result：pass（来源/复制/版本盘点）；运行与格式检查尚待后续记录，不能从版本输出推断通过。

## 所有权与需求（T004—T005）

| 角色/任务 | 实际模型与 effort | worktree / 分支 | 独占写入 |
|---|---|---|---|
| 协调/文档与串行集成 | 当前主会话；不充当独立把关 | a344 / codex/simplify-code-index-20261028 | specs/001-simplify-code-index/、docs/CODE_INDEX.md、README.md；公共 CMakeLists.txt 与 include/vehicle/common/io.hpp 保留为串行所有者，本次无修改计划 |
| requirements-analyst / T004 | gpt-6.1-sol / high | 同一 a344 文档工作树 | 下一 canonical REQ 文件；与协调者无写入重叠 |

vehicle-lead 于 2026-10-28 实际审阅 [REQ-054](../../docs/requirements/REQ-054.md) 并批准有界工程范围，确认跳过物理 DES；没有批准门槛/公式/科学状态变化。当前入口先前已拒绝 DeepSeek Flash，错误为 `The 'deepseek/deepseek-v4-flash' model is not supported when using Codex with a ChatGPT account.`；本次 Get-Command 未找到 copilot。最终两关不得以 GPT 同族自检替代，暂记 not_run / 未经独立复核。

派发前追加的实现登记（均从固定基线新建独立 worktree；不得修改别人范围，不自行提交/推送）：

| 实例/任务 | 模型/effort | 根目录尾段 / 分支 | 文件及私有输出 |
|---|---|---|---|
| C01 / T022,T024,T026,T028 | cpp-implementer / gpt-6.1-sol high | `.codex/worktrees/02cb/indigit-cat` / `codex/simplify-code-index-c01-20261028` | src/experiment_report.cpp、tests/experiment_report_tests.cpp；该树 build/feature-001-evidence/c01-*、build/c01-* |
| C02 / T023,T025,T027,T029 | cpp-implementer / gpt-6.1-sol high | `.codex/worktrees/51ac/indigit-cat` / `codex/simplify-code-index-c02-20261028` | tools/design_study/cli.py、tests/design_study/test_cli_output.py；该树 build/feature-001-evidence/c02-* |
| 索引工具 / T012—T015 | cpp-implementer / gpt-6.1-sol high | `.codex/worktrees/ec70/indigit-cat` / `codex/simplify-code-index-tool-20261028` | tools/check_code_index.py、tests/test_code_index.py、docs/CODE_INDEX.md；该树 build/feature-001-evidence/index-* |

索引文件在 ec70 由索引实例独占，a344 在其交回后串行集成。所有 specs/audit/validation/tasks、README 和公共 CMake/头文件仍仅协调者写。构建测量由各生产链实现者记录真实命令；这是当前账号下的显式同族执行，不能冒充独立 build-runner 或 reviewer。

## V002 — 审计与基线执行登记（T007—T011、T021）

已检查 [audit.md](audit.md) 六 ScopeRecord 和 C01—C06 的定义、调用/语义差异、CMake 注册及文件存在。SC-001 范围结论完整；未覆盖代码和运行环境明确写在 gaps，不宣称全仓逐行审核。两个可实施项仍待运行证据。四个未实施候选按保留/待确认处理。

C01/C02 源码基线均为上述 57de3ec；产品变动前后保存文件 SHA256、测试补丁和实际命令。工具使用 V001 显式路径；Windows ASCII 工作树无需 V: 映射，不创建或重映射盘符。选项为 Debug、Ninja、VEHICLE_DESKTOP=OFF、BUILD_TESTING=ON、C++20；PATH/GCC_EXEC_PREFIX 指向登记 MinGW。结果集合和参数固定于行为契约及 quickstart：四场景 duration=0.1、step-s=0.001，无元数据排除。每个候选采用自己 worktree 内顺序冻结基线与候选的独立构建/原件目录；冻结后不覆盖基线二进制。这是对 quickstart 两工作树示例的执行布置调整，不更改同环境/输入/补丁身份或比较要求。

索引检查器采用先失败测试再实现；C01/C02 是已有行为特征测试，须在旧实现通过后才允许产品修改。发生基线失败时保留原件，不跳过或修无关代码使门通过。

## VerificationRecord 契约（T006）

每条运行记录保留：id/candidate_ids（唯一号与受影响候选）；baseline/candidate（提交、补丁哈希、受影响文件、输入哈希）；environment（OS、工具版本、构建选项、二进制哈希、cwd）；scenario/command（场景、实际命令、预期）；actual/artifacts（退出码、断言、stdout/stderr、原件）；comparison（字段、样本数、差异数、预登记元数据排除）；result/reason（pass/fail/not_run 与原因）。

结果集合固定为 [行为保持契约](contracts/behavior-preservation.md)：C01 common/report/cli/grade/映射/partial replay/共享几何测试，legacy/extended × electric/combustion 四算例的全部 CSV、manifest、HTML（12 原件）；C02 九处格式/八命令、三预算边界、异常及真实 fixture/安装集成。数值与字节差异均要求零，元数据排除清单为空，不用 replay 现有容差放宽本轮要求。新特征测试先在旧实现通过，再改产品代码。零发现或 skip 不算 pass。

## V003 — 原始集成树构建与格式盘点

在尚未集成产品/测试改动的 a344 源码执行显式 CMake -S . -B build -G Ninja，采用 V002 选项及 V001 工具路径；configure 退出 0，112 个构建步骤完成、退出 0。CTest -N 枚举 275 项，未把枚举当运行。clang-format 23.1.3 的 `cmake --build build --target format-check` 退出 0；历史版本的格式失败不冒充当前失败或通过。

本地原件：`build/feature-001-evidence/configure.log`、`build-initial.log`、`ctest-inventory.log`、`format-baseline.log`；`initial-build.json` 绑定 OS、版本、原件 SHA256、CLI SHA256 与源码。此处未含 T022 特征测试，不能替代 C01 正式基线；最终集成仍须重新构建受影响文件并执行最终验证。

## V004 — C01：基线保护失败，产品替换撤回

完整记录在本地 `build/feature-001-evidence/c01-summary.md`，原始二进制/12算例/每条命令留在登记的 02cb 工作树。基线和尝试候选各通过受影响 CTest 62/62；四场景各 101 样本，legacy 18 列、extended 81 列，12 个 CSV/manifest/HTML 原件逐字节差异 0，无排除。两侧测试文件 SHA256 同为 `81ea74a5f75758c69e6ca1a2e365a79a0b52178282a3153d68d89f944e603858`。

MinGW std::filesystem::create_symlink 返回 error40；随后使用 Python 创建真实链接，目录外 CSV 输入的拒绝测试在两侧都失败（exit0并发布HTML），输出已有/悬空链接保护两侧通过。v1 验证器曾按链接目标字符串比较而受 Windows 扩展前缀干扰，v2 核对解析身份后确认只有输入越界失败；原始失败未删除。另一份主树全新 baseline CLI 也复现。详情、从零复现和修复交接见 [blocked-c01.md](blocked-c01.md)。

result：**fail**，不能用62/62或零差异覆盖保护失败。T022 特征测试已集成；T024、T026、T028 未完成，报告产品源码恢复基线 SHA256 `8675e568b2d1fb393ae3136a082ab18651f1f31e976996a9b6f73546a9753a89`。C01 本轮精简维护收益为0，尝试补丁留档、未集成；不擅自改变非法输入行为进行安全修复。

## V005 — C02：格式归一与前后验证

baseline/candidate：57de3ec + 同一新增特征测试；旧 cli SHA256 `97478cc2c3f742f9879eac681c4b8363d00e61b7b692a2970c6db8eebff64d02`，新 cli `8ba86aa80712b2126c1900f4a9fe8b519e261e8dea162050b21dfbda1f0cecc0`；测试 `8689c6dd10a4feb89201743970b4f801426a76165b91794a758255d8b76874d7`。只新增 _pretty_json 并替换九次格式策略，业务/预算/异常/输出位置不动。

environment/command：51ac 私有树、V001 固定 Python3.12.6/CMake/MinGW/Ninja；显式 PATH/GCC_EXEC_PREFIX、PYTHONDONTWRITEBYTECODE=1、PYTHONIOENCODING=utf-8、VEHICLE_STUDY_CMAKE/_CXX_COMPILER/_MAKE_PROGRAM。实际命令 `python -B -m unittest discover -s tests/design_study -v`，原生安装集成参与。

actual：baseline 194/194（214.930秒），candidate 194/194（153.004秒），均exit0、failures/errors/skipped均0。九个新测试方法包含64输入动作，验证状态/异常、特殊字符、非有限数、三预算边界及真实plan。16条封存文本/状态记录差异0、无排除，双方 SHA256 `73fc0345e9bcbfa4062ed488f68ffa037fd1cc9f81d28ffa76c5d99795874aea`。最初手写预算错误码按旧定义修正为resource_budget，正式基线前固定，未改产品迎合测试。

artifacts：本地 build/feature-001-evidence/c02-summary.md、c02-{baseline,candidate}-record.json、*-stdout/stderr.log、c02-comparison.json、c02-evidence-hashes.json；51ac留完整原件，轻量文件复制到a344。集成后 tools/design_study 61文件与 tests/design_study 31文件逐一SHA比对无差异，允许复用完整194项证据；a344另运行9项特征测试，exit0。result：pass（本候选工程范围），T023/025/027/029完成，维护策略9→1；未经跨家族独立复核。

## V006 — 索引结构、源码与反例

ec70 新检查器缺文件RED及字段空格RED均真实失败，最终固定Python3.12.6的17项反例/合法夹具全部通过，无skip；早期误用Python3.14/编码失败日志保留，不作为门禁结果。检查器文件 SHA256 `b47108aa5ce3cae53cd88543145d750331ac7329a5fc7f150920b1e40a8b2be1`，测试 `2c923cf0045f0c10f32222ece60d21d634c7dfdc96c0817ae8b8effa45b5b827`。

串行集成补齐报告失败边界、QML文件、C02新测试与body_geometry包入口后，索引34条：核心9/应用5/适配5/UI6/数据6/测试3。`python -B tools/check_code_index.py --index docs/CODE_INDEX.md` exit0、errors0、external0；a344 `python -B -m unittest discover -s tests -p test_code_index.py -v` 17/17、无skip、exit0。本地日志 index-integrated-check.log / index-integrated-tests.log。核对全部本地引用；实际定义/foreach注册及新增字段记录见 [index-symbols.md](index-symbols.md)，275项headless枚举只用于注册对照，可选路径不伪造运行。SC-002 源码/结构检查通过，不能替代SC-003。

导航冻结索引 SHA256 `9b555666fc7a01d6ebf29b07bd40babc66fc805360c28faaefd4e56c9e77c68e`；[题目](navigation/questions.md)与[参考答案](navigation/reference-answers.md)分开。README增加单一入口，不改变产品完成度。

## V007 — 导航结果

[AI逐题原答案](navigation/ai-results.md)：新上下文 feature001_fresh_navigation，gpt-6.1-sol/high；2026-10-28 16:36:17—16:37:26 +08:00，起止索引哈希一致，只给索引/题目并允许循链接读源码，未读参考答案。根保存原答案并与事前参考逐项核对；角色受只写docs/design的限制，未让其违反边界写验收文件。

| 题目 | 职责/边界 | 实现入口 | 测试入口 | 结论 |
|---|---|---|---|---|
| A1 | 固定质量/后驱、化学能未闭合 | validateDynamicFuel + ExtendedExperiment::step | dynamic_fuel.initial_oracle等 | pass |
| A2 | 有限容量记录与核心推进分离 | app::runDynamicToMemory | memory_compatibility / dynamic_session.lifecycle | pass |
| A3 | SDK-free与真实MSVC/Chrono分开 | 独立CMake选项与ChronoVehicleBackend | chrono.contract.derivative / 真实条件项 | pass |
| A4 | 显示master不等于封闭CFD边界 | visitNeutralBodyPatches及两调用方 | scene.body_master_patches | pass |
| A5 | CLI编排/预算与格式分离 | main/plan_document/_pretty_json | CliOutputTests与完整unittest入口 | pass |
| A6 | 只读结构检查不能认定语义/运行 | check/main/exact_path/anchors | CodeIndexTests及两命令 | pass |

AI 6/6，human [6题均not_run](navigation/human-results.md)。总验收仍为6项有通过证据、6项缺实际回答，不是12/12；T018完成，T017/T019/SC-003未完成。该AI参与是导航验证，不是跨家族把关。

文档终检发现A2参考稿附带的交互journal文件名有误，已在参考稿公开勘误并保留原稿；实际为dynamic_recording.hpp/.cpp。题目所要求的runDynamicToMemory职责/主入口/测试标准原本正确且未变，AI原答案独立给出了正确路径，索引/问题/原答案均未改。此勘误不是修改运行断言或科学门槛。

## V008 — 最终集成检查与未闭合门

最终代码为基线+README导航、C02 cli.py、新CLI特征测试、C01报告特征测试、只读索引检查器/测试及文档。C01报告产品、公共转换/头、CMake、PRD、ACCEPTANCE_CONDITIONS和PHYSICS_AERO_STATUS的 `git diff --exit-code HEAD -- <paths>` 均为空；未改任何物理源码或数据。实际文件身份见本地 `build/feature-001-evidence/review-files.json`，可审阅diff含新增文件而非仅tracked diff。原main未改变。

增量构建退出0；最终CLI仍为 V003 的 SHA256（没有C++产品修改）。完整CTest于16:35:04开始，至16:45:08由协调者有界中止；17项已通过，suspension.static_equilibrium / suspension.accel_brake仍消耗CPU但没有结果，不能认定计算失败。只在核对PID/ExecutablePath/CreationDate/父子关系后停止本轮CTest及两个a344子进程；回执 full-ctest-stop.json。完整回归exit=-1，状态 incomplete/operator_stop，T036未完成。原Testing/Temporary先复制留档，没有用后续定向结果覆盖它。

随后运行 quickstart 同一受影响regex，增加单项120秒运行上限（不修改断言或数值门槛），`ctest --test-dir build -R <affected> --no-tests=error --output-on-failure --parallel 2 --timeout 120`：62/62，0失败，8.27秒，exit0。固定LLVM23.1.3的 `cmake --build build --target format-check` exit0。索引/特征及Python结果见V005/V006，不重复或合计成全套通过。

| 原件（本地build/feature-001-evidence/） | SHA256 |
|---|---|
| build-integrated.log | e575013386552c08f290ae1c63e3269189afb4d5089d8e30902a7aed87478441 |
| ctest-integrated.log（中止） | e604d5c8a3f8253a48cd07cec90d93222f6da4ac5047fa7ba6a8f2f60f1e5a1a |
| ctest-affected-integrated.log | 85b450ce5d0b8ffed31e5e4b574b29d1ce1b09bdc774c3c6ef03e2f461037153 |
| format-integrated.log | 8da88ecc7b2a782e6b7e6e67a8deba9b7a10a43ef51adaec72535c550e21f425 |
| index-integrated-check.log | 6468d8cd25a6c924593425b97b5a7c6371ec9fdf48878b08593a3e0fc0257484 |
| index-integrated-tests.log | 7f345ad71bad242a633e324af30e40d7e4c0c671ce6905408f24385f7575b9fc |
| c02-integrated-characterization.log | 97d11d35bd712d34ddba0103389e84fa3d65d0e848740512104072e047876241 |
| full-ctest-stop.json | 7a1b622b88bae6ed9dcef162eecdeccfa0060e13dd02b4442b2dc6cc686db24d |

Windows PowerShell重定向日志为UTF-16LE，保留原件编码；汇总读取按BOM识别，不修改日志来使校验通过。上述工程结果不解除C01失败、完整CTest未完成、缺human与最终两关的阻塞。

[delivery.md](delivery.md) 已逐条引用审计、版本、实际日志和未决负责人；这是协调者可审核交接，不冒充T035独立追溯。T032—T034已有当前状态文档，但原依赖未闭合，不勾选最终完成。after_implement检查：本功能工作树没有 .specify/extensions.yml，无后置hook；功能总状态仍为未完成。

## 待执行

提交授权补记（2026-10-28）：用户在阅读上述局限后明确要求“提交推送到main”。fetch核对远端仍为57de3ec，无新源码冲突；本次只集成已记录增量，不关闭剩余验收、不改科学状态。发布前重跑受影响CTest62/62（6.90秒）、CLI特征9/9、索引反例17/17、34条索引结构和LLVM23.1.3 format-check，均退出0；完整194项前后证据仍按V005引用，未重复全套长时悬架运行。Spec Kit已有初始化脚本/模板及元数据一并保存，8个缺少的上下文文件从原main白名单复制、逐一哈希相同；本机feature.json按原.gitignore排除。此前“未提交/main未改”描述属于对应验证时点，以本授权和后续git历史为准。

- T017/T019 真实导航与合并判定。
- T024/T026/T028 因C01保护失败阻塞；依赖这些结果的T030/T031未闭合。
- T032—T039 交付、集成检查与最终把关。缺 human 参与或独立模型时保留未完成。

入库空白核对：git diff --cached --check发现tasks.md与tests/test_code_index.py各一处多余EOF空行，仅删除尾部空白；检查器测试再次17/17通过（3.216秒）。当前测试文件SHA256为`5b78cd66f3c2c6de20370698e59f25124b0eacdcf949b79944532f5d2162e792`，V006保留其当时原始哈希；索引正文和导航冻结版本未改。
