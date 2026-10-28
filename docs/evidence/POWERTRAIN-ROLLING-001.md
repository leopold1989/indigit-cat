# POWERTRAIN-ROLLING-001：REQ-041 动力阶段执行与复核记录

2026-10-26 UTC，alpha；对应 REQ-041 / DES-041。单一 GPT 家族执行者自检记录，**未经独立复核，不是科学批准证据卡**。
源码/工程执行/数值检查分别列证据；整车科学状态 `unvalidated`，calibration=null、holdout=null。

## 1. 当前结论和版本

事实：恢复时 HEAD `1160f052eb3712fd611187067770a3ecc4f2d3e6`，分支 `feat/wind-tunnel-cinematic-smoke`。
当前源码已包含 `src/dynamic_recording.cpp:347` 的合同副本按版本值判别修复，恢复阶段没有重新改写该 C++ 文件。
历史 75/76 日志的 `MixedIdentityContract` 失败不能当作当前结果；新独立目录重新构建后该项通过。
未放宽身份检查、测试或验收门槛。

当前二进制 SHA256：`afe8131ae231a81de122d83f8255313ba9dcc77a83091a028b7932bd266b8d51`。
构建回执 SHA256：`6a930add5e3d93e350c0aaa261626e7dc595dfafad0841f414101b30e4f74450`。
原生源码前后内容清单相等，dirty 文件逐个哈希；这绑定实际本地源码而不是声称干净 HEAD 构建。
恢复时 CMakeLists/vehicle_scene/scene preview 工具有无关修改及 Qt/几何未跟踪资产，全部保留，未切分支、reset/clean/stash、提交或推送。
既有 W: alias 与当前 D: checkout 对应；其他 Qt 工作树独立路径未写入。

构建目录 `build/powertrain-rolling-close-20261026-v2/`，归档
`car-data/powertrain/req041-close-20261026-v1/`（下称归档）。
**最终有效输入/结果为 `inputs-03` / `rolling-02` / `rejections-04`**；早期目录保留，不覆盖。

## 2. 复核清单

| 对象 | 已核对事实 / 实际证据 | 结论或阻塞 |
|---|---|---|
| 动力源→传动→轮端→纵向 | `src/dynamic_fuel.cpp` 验证固定接合后驱，`src/rwd.cpp` 端口，`src/extended.cpp` 公共 DP54；`rolling-02/*.csv` 核对 omega=6·rearOmega、轴/轮功、传动损失、前传动矩0、接触力/加速度及库存 | 当前正向暖机滚动实现并运行；不是整车数字孪生 |
| 燃油率/单位 | `src/fuel.cpp:158` 直接率插值，`:242` direct_rate 分支；`tools/powertrain_rolling/source.py:206` 来源及 `:225` 一次×.001转置；源转录保存 token/行与 XLSX 行号 | native g/s→kg/s一次；不以 BSFC 插值替代；单位/格内 oracle及拒绝测试通过 |
| 输入身份/版本 | `adapters/dynamic/dynamic_config.cpp:158` schema与身份绑定；`include/vehicle/model_identity.hpp` 独立 directRate合同；`src/dynamic_recording.cpp:348` 值比较、`:729` replay | 原75/76问题当前不再出现；混合旧schema/model、原始字节变化仍拒绝 |
| 机械/燃油图谱 | ZIP/member固定hash、CRC；literal-only解析，不执行下载脚本；`inputs-03/source-transcript.json` 的381个正功率XLSX行逐项等于源矩阵，支撑角点在正稳态凸包/WOT-min包络内 | 同源转录一致性，不是381个独立实测点/独立验证集；模型 estimated |
| 源站点和附件 | 源 DOCX stock belt与field coils段落定位保存在transcript；源站点是发动机净制动输出，附加附件显式0 W | 不重复扣源FEAD，不称发动机所有附件损失为零 |
| 来源标签/许可 | 修正WOT派生图和idle阈值继承的fixture许可/版本；新版输入metadata与真实来源分离；`rejections-04/summary.json` 核对 | 保留引用；本地研究，完整图/原件外发许可未核准 |
| 源码/构建/测试绑定 | 新build-receipt、source-before/after、工具hash/版本、git-head/status/diff、configure/build原命令及日志；最终归档inventory再次核对 | 实际HEAD+dirty源清单+solver绑定；不是第三方认证 |
| 记录/重放/失败 | 3组原生replay差0；实际低库存failure/partial、lastAccepted=lastRecorded=10，最后完整t=.02s；旧产物拒覆盖且hash不变；混合身份/来源拒绝 | 完整记录及失败前缀分开；无伪造成功manifest |
| 最小EV | `physics.powertrain_models`电机机械功上限及`extended.ev`，完整回归均通过 | assumed演示机械模型，未验证电池侧功率、SOC或Tesla电耗 |
| 文档与计划 | 模型文档、STRATEGY/NEXT_STEPS与REQ041执行口径更新；PRD-REV-003只提分阶段文字 | 不直接改PRD/ACC；草案/战略文字待用户审核，原首期EV需求保留 |
| 标定/独立实车验证 | 未取得同身份独立holdout、实车传动/控制/瞬态/热标定；源矩阵与XLSX同源 | **blocked：数据缺失；≤5%整车门槛未运行、不通过** |
| 两道独立把关 | 当前可调用协作模型入口未提供规定的DeepSeek复核模型；未调用外部模型/MCP live或用GPT替代 | **pending / NOT-RUN**；需交允许环境做把关1与2，两关同族限制仍注明 |

## 3. 来源身份与使用条件

来源均为 US EPA NVFEL NCAT 的 **2016 Honda 1.5L L15B7 Tier 2 Engine**，非BMW或Tesla。
[官方总索引](https://www.epa.gov/vehicle-and-fuel-emissions-testing/combining-data-complete-engine-alpha-maps)。

| 原件 | SHA256 |
|---|---|
| [Map ZIP](https://www.epa.gov/sites/default/files/2019-02/2016-honda-1-5l-l15b7-engine-tier-2-fuel-alpha-map-package-02-04-19.zip)，1,013,515字节 | da1e4e8b75b93755b3cf2c8ddbac2c38d6e63d51ee887685c98f46cf487b710c |
| [Test ZIP](https://www.epa.gov/sites/default/files/2019-02/2016-honda-1-5l-l15b7-engine-tier-2-fuel-test-data-package-02-04-19.zip)，24,874,306字节 | 52f65436e65b59493eda45a4693a8a457897c367d3cba36fc0cd1efe5cb60cbd |
| `7- engine_2016_Honda_L15B7_1L5_Tier2.m` | 547b3d3ff56b8271481b985a0a6a70fc59e75638ceb60deff25b6a6bd62a1d80 |

本机原件在 `build/powertrain-rolling-req041/source/`，本阶段没有重复下载。
引用 Version2018-05；内部生成2018-05-16、概述2018-04、URL包日期2019-02-04分别记录，不能混为测试年款。
源包含Steady State FuelMeterFlow、高负荷InjectorFuelFlow标定估计、补点及拟合/外推；不称全矩形实测域。
核验节点 MATLAB[11,10]：omega209.41804553170351rad/s，T61.523N·m，q.8850695764830635g/s；XLSX133行。
P12884.026415246993W，BSFC247.30238612119038g/kWh；仅用于同源单位核对，求值仍直接率。

EPA明确支持模型、分析、出版复用并要求引用；未认定为统一MIT/CC0或无限制商业再分发许可。
原件/完整派生图及本地归档不自动上传、共享、推送或打包发行。旧Ford5750rpm×464Nm问题仍隔离，Mazda内部Tier2/LEVIII对调源未选用；Argonne2020 AWD不填2024 RWD缺项。

## 4. 实际执行与结果

完整命令在归档build回执、run/replay/rejection JSON及 `commands.md`；使用已有Python3.12.6、CMake/CTest3.31.6、MinGW13.1.0、LLVM23.1.3；无安装升级。

| 检查 | 实际结果 |
|---|---|
| 新headless配置及全构建 | exit0；build-receipt绑定原生源码前后hash一致 |
| 当前 `direct_rate.config_replay` 单项 | 1/1通过；config-replay-current.log |
| 所有本配置注册核心CTest | **262/262通过**，239.07s；JUnit失败0、跳过0；含旧BSFC/directRate/RWD/EV/库存/拒步/记录重放 |
| format-check | exit0；format-check.log |
| Python标准库检查 | **10/10通过**，.028s；literal/非方形/单位oracle/zip路径/拒覆盖/CSV等 |
| 源转录 | 两ZIP及member固定hash/CRC通过，381行XLSX同源数值一致 |
| h/h2/h4 2秒实验 | 1001/2001/4001行；端口/直接率/库存逐行检查通过 |
| 3次原生replay | 均exit0，hash/结构匹配，maxNormalizedDifference=0，原门槛1e-6 |
| 9类实际拒绝命令+失败状态/元数据检查 | rejections-04全部符合预期；输入身份/单位/缺图/双图/温度域外/低库存/覆盖旧输出/混合模型/来源字节变化 |
| Qt、CFD、新DES042数据接入 | **NOT-RUN**，本阶段范围外；headless软件数学回归不表示Qt验收或启动CFD |
| 科学整车精度/完整循环/冷机瞬态/独立把关 | **NOT-RUN**，前置证据缺失或复核入口待接 |

初态v=10.819932352471348m/s、传动比6，mass1420kg，driveEfficiency.9/back.85，外部额外附件0W，fuel.05kg；均显式假设车辆配置。
固定源原节点支撑约1500–3000rpm、40–100N·m，warm标签350K非实测热标定；控制.28为假设WOT比例。

| 最细步长终态（t=2s） | 值 |
|---|---|
| 位置 / 速度 | 22.87860518730397m / 12.065637763312722m/s |
| 消耗 / 剩余燃油 | .002092233871007028kg / .047907766128992835kg |
| 轴端功 / 传动损失积分 | 30740.370496668253J / 3074.03704966683J |
| 开放机械预算残差绝对最大值 | 5.793481250293553e-10J |

末两级匹配网格最大归一化差：位置6.3155e-12、速度6.6044e-12、燃油7.8886e-11、轴端功3.1260e-8，均≤事前1%。
内部最大步1ms，h=2ms/h2=1ms共享部分内部步；**不从此推出阶数、全域收敛或真实车辆准确度**。
残差是开放机械账本的数值恒等式，不是燃油化学能效率；2秒不替代项目10秒或循环验收。

## 5. 保留失败、修改范围和交接

保留历史 `targeted-unsandboxed-01.log`75/76失败。恢复阶段v1构建因 `.resolve()` 把ASCII alias变成Unicode路径而链接失败，修正构建助手保留已核对ASCII绝对路径后v2成功，不改变映射或安装工具。
初期沙箱临时文件权限失败与正式审批后执行分别保留；拒绝检查脚本前三轮因预期诊断大小写/具体名称及options路径矛盾而停止，原生均明确拒绝；第4轮准确定位原始字节拒绝并完成。没有修改原生拒绝检查或把非目标错误当通过。

恢复阶段实际修改仅构建/实验助手、来源标签、10项Python测试及直接相关计划/证据/模型说明；原生身份修复已在HEAD中。
mergeable.patch仅包含本阶段清单文件相对HEAD差异，新文件另有完整快照；不含无关CMake/Qt/几何修改。原生构建仍如实绑定恢复时已有dirty CMake及未跟踪几何输入。

**建议**：现阶段稳定接口是schema2配置与完整版本化CSV/manifest3，固定接合后驱正功滚动；后续Qt只消费接受步快照与真实来源标签。先完成独立复核，再由父任务按用户顺序继续Qt/气动/旧数据接入。起步/怠速耦合、换挡、完整循环燃油、电池侧电耗逐项另立需求及独立数据，不在本轮一次性扩展。
