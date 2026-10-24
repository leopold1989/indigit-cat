# R9 / REQ-039.9 implementer handoff

状态：R9 有界授权 bundle/非执行 verify 已实现，root专项授权的两项真实replay阻碍已完成确定性RED/窄修复/GREEN，21文件新候选重新冻结。等待 root 对新候选的全量、实际验收和新复核；不是最终验收通过。commit **none**（未 stage、commit 或 push）。本报告不代表独立科学复核；科学状态保持 UNVALIDATED。

工作区 `C:/Users/leiwu/.codex/worktrees/e28d/indigit-cat`，分支 `codex/prototype-product-r9-r10-20261024`，BASE `93de684ff03b5788e797e249d480dc53bae16b18`。只复用已明确授权的单一实现席位，无子 agent、安装、native/CMake/物理/冻结门槛修改；未编辑旧72c1或其EVD草稿。已读取任务brief、工程/环境/角色契约和适用技能；TDD约束促成真实CLI行为RED及历史marker关联RED，验证技能要求最终字节的实际命令证据。

## 实现范围与接口

初始产品改动17文件：`tools/design_study/{bundle.py,bundle_archive.py,bundle_inventory.py,bundle_replay.py,bundle_rights.py,bundle_types.py,bundle_verify.py,paths.py,cli.py,README.md}`；`tests/design_study/test_bundle{,_limits,_paths,_replay,_rights,_support,_verify}.py`。后经root明确授权扩展仅 `tools/design_study/process.py`、`replay.py`、`tests/design_study/test_process_scan.py`、`test_replay.py`，合计21文件。stdlib-only；R8 renderer/native/CMake不改。

```text
python -m tools.design_study bundle --study STUDY_DIR --output NEW_BUNDLE_DIR --rights RIGHTS.json
python -m tools.design_study verify --bundle BUNDLE_DIR
```

`create_bundle(study: Path, output: Path, rights_path: Path) -> BundleVerification`；`verify_bundle(bundle: Path) -> BundleVerification`（亦经bundle.py导出）。回执含包manifest SHA256、全部文件计数/总字节（含manifest自身）、研究身份、消费/剩余replay槽位、中断锁；rights为operator declaration，数值状态not_checked、科学unvalidated，绝不从历史replay文本自动升级。

授权schema `longitudinal-design-rights-1`：精确顶层字段 `schema,study_identity,operator,metadata_rights,artifacts`。每artifact精确 `path,size_bytes,sha256,redistribution,basis,authority,terms`；redistribution只能granted，basis只能original_content/explicit_permission；所有当前研究文件必须恰好一份路径/长度/hash绑定，不允许缺项、extras、重复、别名、未知字段、过期或拒绝授权。metadata_rights明确覆盖新增包装文件，来源kind绝非许可证。operator≤128字符，authority≤1024、terms≤2048。README包含完整字段说明与可执行调用。

包根保留研究结构，新增 `bundle.json`（longitudinal-design-bundle-1）、原样rights输入 `bundle-rights.json`、确定性的 `RECONSTRUCT.txt`。manifest列所有文件（除不能自hash的自身）及全目录；回执另绑定manifest自身hash。白名单包括五个顶层研究收据、每case CSV/native manifest/stdout/stderr/intent/execution、当前内容寻址indexes、连续replay marker/result/log/receipt、1–32份与当前fresh verified snapshot renderer字节相同的根HTML。真实run的逐case execution及intent强制包含并关联验证，非只依赖简化夹具。未知文件或目录整包拒绝，不偷偷遗漏；无native binaries/raw Mean Results/下载数据/厂家CAD/任意文件系统内容。

在resolve前检查root与每级祖先；拒绝symlink/reparse/junction、特殊文件、穿越、绝对引用、Windows设备/流路径、大小写/NFC别名。路径≤16层/4096字符；树≤8192条目/4096文件（包含生成文件）；metadata/rights≤16MiB，manifest(native)≤1MiB，日志≤1MiB，marker≤64KiB，CSV用冻结上限。总量包含新增包装字节并服从frozen max_disk_bytes。输出必须是源树外、父已存在的新独占目录；失败只清理本次拥有的新输出。复制中检查尺寸/hash及前后fresh源清单，失败不成功返回。

portable verify只验证有限归档字节/结构/关联，不执行内容/命令，不调用git、build或solver，不读取旧source/build/tool/solver位置。历史绝对路径是惰性文本。缺任一planned CSV或manifest拒绝；合规partial保持partial，不生成成功默认值。trusted local storage范围，不承诺恶意管理员防回滚、签名/法律证明、通用秘密检测或硬OS磁盘配额。

## 重放与再封装

先verify，再明确执行现有 `replay --study BUNDLE_DIR --solver MATCHING_EXTERNAL_VEHICLE_CLI`；replay本身不隐式执行bundle verify。外部solver必须与归档SHA一致，另需同平台runtime。本包不包含solver/SDK；工具要求Python3.12.6及design_study模块。

复制保留所有消费marker、连续序号、空replays/lock和空scratch。未完成attempt也占完整槽位，有锁不恢复/退款。replay增加文件后旧静态manifest拒绝是预期；不重签、不重置。可执行再封装路径：在包外创建当前全部研究/新replay字节的新rights，然后 `bundle --study BUNDLE_DIR --rights UPDATED_RIGHTS.json --output NEW_BUNDLE_DIR`。只排除并重建完整且已知schema的旧bundle.json/bundle-rights.json/RECONSTRUCT.txt三件套；旧manifest可已失效，不继承旧授权；其余所有账本和空目录仍原样保留。部分/未知包装或未批准scratch残留拒绝，不做迁移/删除。

## 验证与失败分类

所有Python使用 `C:/Python312/python.exe`（3.12.6），环境 `PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8`，测试TMPDIR为下述owned child。精确stdout/stderr/exit/最终命令与UTC在原始收据中，不复制整套长日志到报告。

| 阶段 | 实际命令主体 | 结果 |
| --- | --- | --- |
| PIN | `-m unittest tests.design_study.test_records tests.design_study.test_replay -v` | 21通过，14.911s |
| 必要行为RED | `-m unittest tests.design_study.test_bundle.BundleCliTests.test_bundle_creates_authorized_tree_and_returns_verified_identity -v` | 1项FAIL，CLI未知bundle退出2；非import/syntax失败 |
| 中间GREEN | 显式test_bundle/test_bundle_rights/test_bundle_paths/test_bundle_verify模块 | 14通过，46.513s |
| marker关联RED | `-m unittest tests.design_study.test_bundle_replay.BundleReplayTests.test_marker_historical_argv_must_match_its_case_and_result -v` | 1项FAIL：错误历史argv未被拒绝；修正后由最终定向覆盖 |
| 修复前冻结定向 | `-m unittest discover -s tests/design_study -p 'test_bundle*.py' -v` | 23/23通过，73.829s |
| 修复前冻结全量 | `-m unittest discover -s tests/design_study -v` | 176/176通过，127.523s，exit0；仅旧17文件候选，不属于新21文件候选 |
| Ruff | `C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` | exit0，All checks passed |
| 编程审计 | `C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study` | 75文件零违规，exit0 |

专项修复后，最终定向命令为 `-m unittest tests.design_study.test_process_scan tests.design_study.test_execution tests.design_study.test_replay tests.design_study.test_bundle_replay -v`，同上述Python/TMPDIR环境：31/31通过，33.308s。新候选Ruff exit0；同一编程审计76文件零违规；独立 `git diff --check` exit0。按root明确分工，本实现者没有重复全量，新候选全量由root执行。

保留的中间失败不冒充额外需求RED：初版validator误用了finished_at而非现有ended_at；replay TMPDIR归档字段起初被run环境白名单错误拒绝，已窄化为replay允许TMPDIR而run不放开；预算测试夹具起初未同步frozen execution-start.limits，这是夹具修正，不是产品回归发现；一次focused discover误加 `-t .` 导致零测试启动，是命令/harness错误；Ruff最初仅未用import，已移除。以上原始失败均保留。最终测试覆盖实际Windows junction祖先、逐项文件字节篡改、missing/unknown native schema、不可用历史路径+Popen执行tripwire、授权拒绝、复制故障/源变更清理、元数据占预算、空锁/崩溃计费/序号gap及完整直接重封装。fake lifecycle仅为fault tests，不称native证据。

## 实际原生归档 CLI 证明

driver：owned child内 `implementer-native-qa.py`，执行 `PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 PYTHONPATH=. TMPDIR=OWNED_CHILD C:/Python312/python.exe OWNED_CHILD/implementer-native-qa.py`，exit0。完整逐次argv、cwd、UTC、耗时、stdout/stderr、源文件hash/回执见implementer-verification.json/native_proof。

只读来源为committed R8 root-windows-copies/legacy、ev，分别6案例；创建自有副本及明确synthetic original_content operator声明，bundle→检查owned绝对目标→移位→隐藏自有原路径→verify均成功，两个root源树前后逐文件hash完全一致。legacy调用外部匹配solver实际6次replay，全部reproduced，剩余0；随后旧manifest退出2，新rights直接重封装/verify成功、保留6已消费槽位；独立CSV篡改副本verify退出2；真实bundle/verify --help退出0。

外部solver只读 `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/build/ten-rounds-baseline/vehicle_cli.exe`，当次测量SHA `a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`，native source `64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，不是当前rebuild。仅为该进程PATH前置brief指定mingw1310_64/bin与Qt6.8.3/mingw_64/bin，无SDK修改。

证据时序限制：真实native driver发生在最后marker关联强化、file_count口径澄清及后续专项lifecycle修复之前，不能冒称重放是在最终21文件逐字节上重跑；原生binary全程未改，176项与23项绑定的是旧17文件候选，专项31项绑定新21文件候选。早期native回执file_count排除了自manifest，最终接口已明确包括自身并有行为断言。root负责新冻结候选的全量与独立真实验收；本实现者未追加原生重放或宽泛历史测试。

## 专项窄修复与状态边界

Root独立实际QA `r9/root-cli-attempt-1/command-06.json` 在legacy第3次replay有WinError145：scratch含空native子目录，前2次reproduced、当次无result.json。原失败树保持原样；root的另一次新副本诊断6/6 reproduced也不能否定这个失败。只读诊断位置为 `C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-replay-diagnostic-Cy76uR/diagnostic.json`。

经root专项授权后，先运行确定性RED（4项：1 FAIL、2 ERROR、1安全守卫通过）：模拟os.walk已枚举但实际消失的文件，真实Python子进程因测量lstat的FileNotFoundError被杀成IO_ERROR；直接测量也抛FileNotFoundError；fake replay创建真实零字节空子目录，准确触发WinError145并丢失当次result。两个代码机制已确定，不冒称记录到了原自然竞态的精确时序。

最小修正：measured_bytes仅catch lstat的FileNotFoundError继续测量，其余权限/IO异常照旧失败，现存文件字节、CSV上限、symlink/reparse守卫保持；replay不再把零字节等同于空目录，有任何条目即保留scratch并将结果标UNKNOWN，检查/rmdir的OSError也形成可诊断UNKNOWN并继续保存process/result。绝不递归删除，不把原生正面stdout覆盖成成功，不退款/重试消费marker。回归确认空子目录/每个result.json保留、过程收据保持、4槽已用/0剩余且不可再启动。未为诊断残留放宽bundle目录白名单；不支持残留仍fail-closed，不静默删文件。

仍缺root最终实际CLI/浏览器/新gate verdict、跨家族独立复核和科学/商业证据；本环境成功只是工程验证。严格HTML当前字节校验意味着升级renderer后应明确迁移/重建，而非自动接纳旧任意页面；本轮不提供版本迁移。可信本地存储下检查有限普通变更，不承诺敌对写者的原子文件系统快照或防管理员改写。

Root同时授权最小README状态纠正（R1–R9、bundle/verify已实现）及1行EOF空白去除，未重写历史构建证据。新候选diff-check通过。当前没有未处理的定向测试失败或安装依赖阻塞；最终验收仍待root完成，不能把31项或旧176项当作新候选全部通过。

## 源绑定与资源

**当前冻结21产品文件** SHA清单 `OWNED_CHILD/revision-1-source-hashes.json`，文件SHA `2b2e84c91bfd3d93d1f64d3b60d6c8c9d5dcb5ab412788d62832b2622ab6a7fe`；其path排序compact JSON映射aggregate SHA256：`825dee9553b2acb362619d78ed7552ddab5fe1078a38ff7382939d9ceef25a94`。新专项完整RED/GREEN/质量命令与stdout/stderr/exit、21项SHA在 `OWNED_CHILD/revision-1-verification.json`，文件SHA `8678ffec549e65b0dfd730b9a8bb8275df82eadbb24bffc233f9f6caf247185e`。

旧17文件SHA清单 `OWNED_CHILD/final-source-hashes.json` 仅作为历史证据保留，不覆盖：文件SHA `b19423915a96401ab2bb02400d2ec9db9e1d7d27a27a75cda37349e334ce736a`，旧aggregate `da9beafc88f9a1eb6d6c1b09d5c2e58861cdc959e2581db903eb69b0bfe3fc6f`。

修复前原始综合回执 `OWNED_CHILD/implementer-verification.json` SHA256 `691b773fde934d9e1ddca88b286918103f818cdd648f073bf2be974e7d1d22c7`。另保留pin.json、red-cli.json、green-initial.json及driver；不覆盖历史R3–R8或root QA证据。完整21项最终SHA与17项历史SHA分别可机械读取，root可在聚合时复制到r9 evidence。

OWNED_CHILD为 `C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-implementer.Vt0Jc3`，最后资源测量2,350,602字节（原始收据、revision-1证明、driver、正/负/移位/重封装自有树）。这些资源保留以供root汇总；未删原研究、旧拒绝清理路径或root失败目录。测试TemporaryDirectory按自身所有权正常清理；复制故障测试确认仅新输出被清理，既有输出和源不变。无本任务遗留浏览器或监听服务；真实native/CLI子进程均已返回，不声称root的进程资源由我清理。
