# R10 / REQ-039.10 implementer handoff

状态：限定实现完成并冻结，等待root最终候选构建/验收/复核。commit **none**；没有stage、commit、push、merge，也没有执行root验收脚本。不能据此称完整十轮交付或科学验收完成。

Root交接更新（由root报告，不冒称本实现者执行）：六文件产品提交 `78e39741dfaa3a3351b4677d309cf9e9c7dc90e4`；无冲突合入main d3137c8后最终候选 `ff7057020cd8f61e64359f4044afd3abb85f6d1e`，六文件hash已由root核对。root正运行完整native/安装与默认无Python安装两条隔离构建；此时没有这些结果的通过声明。本实现者保持冻结，未重复完整测试。

工作区：C:/Users/leiwu/.codex/worktrees/e28d/indigit-cat；分支codex/prototype-product-r9-r10-20261024；BASE `910e97cd96fa9ee88baa2ea633bc0aa5a13f2b3f`（启动时HEAD准确、worktree clean）。root告知远端main的d3137c8仅更新路由/mcp文件，无本任务重叠；本实现者未合并，交由root在冻结后处理。使用明确授权复用席位，无子agent；单家族开发不能充当独立科学复核。

## 改动与冻结

仅六个产品文件：CMakeLists.txt、tests/package_install_test.cmake、tests/design_study/test_end_to_end.py、tools/design_study/README.md、examples/workflow-ice.json及workflow-ev.json。未改R9运行时、native物理/C++、SDK、旧四模板、root .omo/ledger、旧72c1或其EVD草稿。已读brief、实际工程/环境/角色契约与适用programming/TDD/executing-plans技能；技能促成实际安装位置RED、源外导入及逐字节行为校验。root私有流水线与交付状态仍由root维护。

| 路径 | 最终SHA256 |
| --- | --- |
| `CMakeLists.txt` | `a0438669ab87f0c3ca2008e4dcfdabe4c247b4a44a9fc44867bdc4487d31325e` |
| `tests/design_study/test_end_to_end.py` | `916850cef576b379d1dfb4b011a4cce19d97aaa8316b23f63125fba7428386cb` |
| `tests/package_install_test.cmake` | `9f5c4b014247405e4726b30e7a57b813efae3377675c2bb210eadf1471ba2ebb` |
| `tools/design_study/README.md` | `304530c51aa7c1f63146dbd19dbf00ddb31914a1b14101f5370e9e71a22f6a94` |
| `tools/design_study/examples/workflow-ev.json` | `1ecadf8d01c5f09fe9176d2a5eccf88cfe340f92bfb2997650325d0c926d3e7a` |
| `tools/design_study/examples/workflow-ice.json` | `526e930f039429362a4ed2662d9f9f7391fa9563b613489b4d4ec72b2434f099` |

当前六项按path排序的compact JSON {path:sha256}映射aggregate SHA256为 `0eabe87e21bb238caf3318ef20dd81a6ca08d73ffa4373d21cd34288d9cc189b`。首次冻结后仅按root明确授权更正README的原native构建位置（下述），其余五文件未改，现已重新冻结；本报告和临时收据不计入产品映射。旧六文件aggregate `68b47760f5bf8af3f7e8a36361001e751bb955e773eb3eb0c1b09d2dd3d93d46`保留为历史，不冒充新文档字节。

文档更正经实际build_receipt.py:127核对：原native build必须is_relative_to(source_root)。README将原在source外的构建示例改为 `$build = Join-Path $src 'build/r10-owned'`，并明示原native构建目录/证据留源内、安装目录可在源外。root明确这是纯文档修正，无需重复6项；本实现者遵守未重跑。更正后git diff --check exit0。测试中源外临时CMake构建仅用于Python组件安装/编译器探测，不被当作可准入native build receipt或实际研究run。

## 命名开关、布局及入口

- `VEHICLE_INSTALL_DESIGN_STUDY=OFF` 默认关闭。ON时安装组件名 `design_study`，只复制明确列出的53个当前Python模块、README.md、DESIGN.md和六份JSON；不查找或执行Python。
- `VEHICLE_ENABLE_DESIGN_STUDY_TESTS=OFF` 默认关闭。ON要求BUILD_TESTING=ON，显式 `find_package(Python3 3.12.6 EXACT REQUIRED COMPONENTS Interpreter)`，不存在/版本不符应失败，不回退为其他解释器。
- 默认native-only configure/build/install不引入新的Python发现或运行要求；原生CLI及MinGW/Qt运行时部署不变。完整默认OFF新native构建/安装的实际证明由root执行，不能由本轮组件测试代替。
- Python安装根 `PREFIX/share/vehicle/tools/design_study`；native仍是 `PREFIX/bin/vehicle_cli[.exe]`。运行设PYTHONPATH为PREFIX/share/vehicle，并使用源码树外cwd；不依赖源码目录碰巧在搜索路径。安装不包含Python解释器、tests、Git库、构建证据、外部数据或任意glob匹配的新内容。
- 精确CMake模块/文件注册表控制复制；package.install_layout沿用非runtime精确白名单，追加的每个Python/文档/example均比较原/安装SHA256。STUDY_FILES在实际CTest JSON中是一条完整semicolon列表argv，不被拆成多项参数。原native runtime bin规则未放宽。
- package测试在任何递归移除前将BUILD_DIR/PREFIX realpath化，仅接受精确owned BUILD_DIR/install-layout；root应仍以其新拥有的build调用它。本实现者没有执行这个会安装/运行native的完整gate。

实际注册的CTest测试名为 **design_study.python**：

```text
CMAKE_COMMAND -E env
 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8
 VEHICLE_STUDY_CMAKE=CMAKE_COMMAND
 VEHICLE_STUDY_CMAKE_CXX_COMPILER=CMAKE_CXX_COMPILER
 VEHICLE_STUDY_CMAKE_MAKE_PROGRAM=CMAKE_MAKE_PROGRAM
 Python3_EXECUTABLE -m unittest discover -s tests/design_study -v
```

WORKING_DIRECTORY=source根，TIMEOUT=300s。这里是完整discovery，不是新测试子集；root约定只通过该可选CTest入口跑一次完整Python并保留LastTest.log，不重复独立full run。直接stdlib unittest仍可用；新安装集成测试仅在显式VEHICLE_STUDY_CMAKE环境存在时启用，普通直接调用未提供时会明确skip，不冒称已验证安装。可选CTest入口自动传当前工具路径，嵌套配置BUILD_TESTING=OFF/测试开关OFF，只安装Python组件，不递归运行suite或编译native产品。

本机CMAKE_COMMAND实际规范化为SDK `.venv/Lib/site-packages/cmake/data/bin/cmake.exe`，是同一已核实3.31.6安装的真实程序；完整原始CTest argv保留于收据。并没有将其说成另装工具。

## 两份明确assumed练习

`examples/workflow-ice.json`为legacy/combustion，`workflow-ev.json`为legacy/electric。基于既有six-case sensitivity pattern，全部单位/SI、source=assumed、calibration_status=unvalidated、reference说明只是R10 coast software练习。

明确改变相对于该fixture的初始速度为10m/s、throttle0；duration0.025s、step0.01s。两家族各low/baseline/high：a质量1400/1600/1800kg、CdA0.65m²；b质量1350/1500/1700kg、CdA0.55m²，shared level不是相同delta承诺。共6例、12次run+replay预留、单调用10s、总120s、总磁盘16MiB/每CSV1MiB。required目标final_speed>=0只是练习可行性；objective最大final_speed；敏感度选择器：

```text
--group designs --parameter mass-kg --metric final_speed_mps --declaration mass_speed
```

不把空比较当作正向分析、不引入新物理/燃油/SOC能力，不把这些练习值当厂家数据或科学接受门槛。四个既有template及其9-case/18-invocation合同保持原样，并有定向回归。

README现在给出ON/OFF语义、只读SDK/无V:配置命令、明确本地source/Git/build receipt前提、源外cwd/安装PYTHONPATH及origin probe、ICE/EV每步validate→plan→run→inspect/seal→evaluate→compare→sensitivity→report→显式rights→bundle→verify→replay→新rights/新包/verify的命令。rights示例要求实际operator/authority/terms输入，只适用于有权声明的自编synthetic内容；不将来源kind自动当许可。replay后旧静态manifest失效/消费槽位不退款的R9合同保留。新receipt必须来自冻结native源码后实际configure/build原始记录，不能把安装模块位置冒充native source_root，不能伪造当前HEAD已编译。

## 实际验证

解释器C:/Python312/python.exe（3.12.6），PYTHONDONTWRITEBYTECODE=1、PYTHONIOENCODING=utf-8，TMPDIR=下述owned child。目标测试显式设置：

```text
VEHICLE_STUDY_CMAKE=C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/.venv/Scripts/cmake.exe
VEHICLE_STUDY_CMAKE_CXX_COMPILER=C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/qt/Tools/mingw1310_64/bin/g++.exe
VEHICLE_STUDY_CMAKE_MAKE_PROGRAM=C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/.venv/Scripts/ninja.exe
GCC_EXEC_PREFIX=C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools/qt/Tools/mingw1310_64/lib/gcc/
```

- RED：`C:/Python312/python.exe -m unittest tests.design_study.test_end_to_end.InstalledWorkflowTests.test_installed_modules_resolve_outside_source_without_source_pythonpath -v`，exit1，1项FAIL（2.505s）。真实CMake配置/组件安装调用本身成功，但源树外真实CLI不能发现尚不存在的installed tools.design_study，返回1而期待0；不是测试模块import或syntax失败。
- 首次GREEN：新增installed测试+旧模板合同5/5（4.260s）；加入精确字节/清单行为后6/6（4.311s）。
- 最终代码GREEN（上述README更正之前）：`C:/Python312/python.exe -m unittest tests.design_study.test_end_to_end tests.design_study.test_templates.TemplateTests.test_all_templates_expand_controlled_candidates_and_scenarios -v`，**6/6，4.291s，exit0**。其中5项为新的actual installed-component integration，1项同时验证四模板旧合同。之后只改README，两处纯文档差异未按root指示重复测试，不声称更正后的README安装字节已由本实现者重测。
- 实际安装集成将完整项目配置为headless、BUILD_TESTING=OFF、install ON、Python tests OFF、CMAKE_DISABLE_FIND_PACKAGE_Python3=TRUE，然后仅 `cmake --install BUILD --prefix OWNED --component design_study`。没有vehicle_cli产品build。所有模块spec origin必须在安装前缀，cwd在源码/安装树外、PYTHONPATH仅安装根；逐文件SHA/精确文件集合与源相符。两个6例workflow实际plan；缺文件诊断指出真实路径；错误外部solver在已验证native archive入口被拒绝、replays目录未创建，未执行假solver。
- 另一次实际配置用两个开关ON、明确Python3_EXECUTABLE=C:/Python312/python.exe，CMake输出found suitable exact version3.12.6、exit0。只生成编译器识别/ABI探测及构建规则，不是native产品编译证明。
- `ctest --test-dir OWNED_CHILD/registration --show-only=json-v1 -R '^(design_study.python|package.install_layout)$'` exit0，确认完整真实argv/timeout/工作目录/精确白名单参数；**仅注册检查，没有运行CTest**。
- 最终 `C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` exit0；programming checker针对新test_end_to_end.py审计1文件零违规；`git diff --check` exit0。没有通过修改既有失败门槛使其通过。

自查：新Python文件只负责可选安装集成，低于250纯LOC；边界通过真实subprocess与安装文件观测，无mock、Any/cast/忽略类型或宽泛异常。模板JSON是明确数据，不是新solver。CMake只追加开关/显式registry/入口，未重构中央构建规则或无关领域。文档流程与目前R3/R9 APIs逐项对应。

完整shell命令（含每个绝对工具/TMPDIR参数）、stdout/stderr/exit和最终六项SHA保留于原始收据，避免在报告复制长日志。

## 证据、资源及root待做

OWNED_CHILD = `C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r10-implementer.vzjuwk`。

- implementer-verification.json：SHA256 `2420d5d57b83ba6b1c03cbf1368a58b51dbcfc59416f04e62cff7af7988a55bf`（文档更正前完整命令/代码验证原件，不覆盖）。
- final-source-hashes.json：SHA256 `8a400a486ed355d6e3f8399b01815c8c493dce9556d89a2c8e401d67fc14e289`（旧六项hash）。
- 当前doc-revision-source-hashes.json：SHA256 `f80810f5bcee3fc3371c0e6822910f0588a4a27d4026b9f98f6c65524ce03c24`。
- doc-revision-verification.json：SHA256 `a9b5d2677d0e0fd9d43fd588e19d3dba9c15268b81060cfbdaf55af66a5da2d6`（授权/差异/当前hash/独立diff-check）。
- 保留registration配置树与原始收据，最后资源639,123字节；各unittest TemporaryDirectory按自身所有权清理。没有删除root失败树/历史证据/用户数据或旧拒绝清理路径。没有新服务/监听器/浏览器；同步子进程均已返回。没有SDK安装/修改、V:映射或后台调度器。

**本实现者NOT-RUN**：新vehicle_cli完整native build、全CTest、完整Python suite、固定版本native format-check、安装solver真实ICE/EV完整run/replay链、浏览器验收、fresh development/gate review、远端main集成与push。root负责在source freeze与实际candidate commit之后唯一fresh configure/build receipt、tool/cache/ninja/原+安装solver绑定，以及上述最终验收；不能复用旧构建/旧通过计数。实际package.install_layout完整native执行也待root。本报告不代替这些结果。

剩余风险/未验证假设：真实新binary对两个显式coast练习能完整执行、安装运行时SDK-free可用、全部原生/格式门通过，均需root实际验证；本轮只有定义规划和Python组件安装证明。纯bundle verify仍非执行，科学/跨家族/商业状态仍未验证。若任何native/GUI/复核失败，应保留原始失败并回到明确范围修复，不宣布十轮或原36任务已全部完成。产品已停止编辑，等待root结果，不自动进入其他工作。
