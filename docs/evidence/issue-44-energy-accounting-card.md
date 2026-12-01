# issue-44 能量边界核算卡

## 2026-12-02 新测（原文以下保留历史身份）

本次 Windows alpha，CPython 3.12.6；`gpt-6.1-sol/high`，会话 `01a23271-f943-7981-9e19-fb6023aa60a9`。候选来源旧 PR #48 `6f454c53c8aeb72b80c0a4d9a6d5e5e667f8daff`；当前产品基线 `030cac07346da23d22d4e03107706cdecbc7b482`。本次只变更原三个文件，旧 CTest 63 项不是本次结果；本次 C++/CTest/Qt/format-check 全部 NOT_RUN（未改产品 C++）。科学 EXCLUDED，未经独立复核。

实际命令（项目根，均加 `rtk`）：`python tools/issue-44-energy-boundary-oracle.py happy` → 0；`failure` → 2，检出第二次欧姆热、数值 LHV 与缺失 LHV；无参数和 `invalid` → 1。happy stdout 4855 B / SHA256 `064b2d4b775fd88026ed93f62f95b89083650eb4d8ba1ce2a550cbae0992db47`；failure 391 B / `3af115222cec4bef9ae824423d7f4441e93b5a591975474340cffd47a07bea1a`。oracle 文件 SHA256 `a065e5d095d2ae42046964f2aefc3b9be6e8964e7d3917710e02248b31666fc6`。本地完整输出 `.omo/evidence/local-issues/44/`。

突变核验真实执行：用 `runpy.run_path` 加载本脚本，将 `failure_report.__globals__['require_chemical_closure']` 替成 `lambda _: None`，调用 `main(['oracle','failure'])` 退出 1，`missed` 同时含 `invented_lhv_not_admitted` 与 `missing_lhv_not_admitted`。突变仅内存中生效，未修改源码。这证明拒绝逻辑错误放行时负例能失败；不代表产品化学模型被测试。

字节口径：上述 oracle SHA 为 Windows CRLF 工作文件（17298 B）；提交14957c62中可下载的LF Git blob为16916 B / SHA256 `0fc0bbc9f124121f5ac26a0da3fb8dd8b0c77abfa46ada67ac42a1885e7ebffb`。两者不混作同一原字节。工具仅依赖现有CPython3.12.6；Windows官方固定发行物 https://www.python.org/ftp/python/3.12.6/python-3.12.6-amd64.exe （PSF许可），本次未安装。

当前 CLI 电热支持和 #43 仅设计的修订见 DES-064 顶部；历史“CLI 无电池/热”的结论仅限旧基线。再生 assumed 对照已分开非零反向传动损耗 100 J、摩擦制动 100 J 与 DC 回收 800 J。未新增厂家参数或放宽门槛。

| 字段 | 内容 |
|---|---|
| 编号 | `issue-44-energy-accounting`。不占用下一个 `EVD-` 整数，避免和并行的 #45 撞号 |
| 对应设计 | `docs/design/DES-064-issue-44-energy-boundary.md` |
| 对应任务 | GitHub issue #44；总清单 #46。作者是本会话的 Agent-ENERGY-DESIGN，不是 twin-validation-pm，也不是独立复核 |
| 结论 | **未验证**。本卡只核对符号、端口所有者和重复计入。不产生实车误差，不改变科学验收 |

科学验收保持 EXCLUDED。1% 细化门和 2% CFD 门未改。0.1% 温度门仍未批准。CTest 通过不是科学验收。

## 0. 运行身份

| 项 | 值 |
|---|---|
| 认领时 main HEAD | `c192e6ec07e956f601236f6691958c90b2a3360a`。`git ls-remote` 的 `origin/main` 与此相同。当时没有 `codex/issue-44-energy-design`，打开的 PR 列表为空 |
| 会话 | `bc-50b861f8-8715-54a5-909b-8021c23a710c` |
| 模型 | `cursor-cloud run-info` 的 `originalModelName` 为 `grok-4.7-high-fast`。MODEL_ROUTING 给 physics-architect 声明的是 `gpt-6.1-sol` / high。两者都如实保留，不把声明模型写成实际模型 |
| 工作树 | `/agent/repos/indigit-cat` |
| OS | Linux 6.12.113+，x86_64。不是 ENVIRONMENT.md 里的 Windows 路径，也不是该文所说的 Mac |
| CPU | 4 核，Intel Xeon，每核 1 线程 |
| 内存 | 可见 15 GiB；当时可用约 4.9 GiB。`balloon_inflate` 2621440 页、`balloon_deflate` 0，气球约 10 GiB。长测试进程 RSS 约 14 MiB，未见 OOM |
| 磁盘 | 根分区 254 G，可用约 246 G |
| 编译器 | 实际使用 `/usr/bin/g++` 13.3.0、`/usr/bin/gcc` 13.3.0。`/usr/bin/c++` 是 Clang 18.1.3，会选中不完整的 GCC 14 目录，链接时报找不到 `-lstdc++`。第一次 CMake 因此退出 1。改用 g++ 后配置退出 0。没有安装新编译器 |
| CMake / 生成器 | CMake 3.28.3。PATH 中没有 Ninja，使用 Unix Makefiles。没有安装 Ninja |
| Python | 3.12.3。不是环境文档中的 3.12.6。oracle 只用标准库 |
| clang-format | 不在 PATH。`format-check` **NOT_RUN**。本轮没有改 C++/头文件 |
| 构建目录 | `/tmp/build-issue-44`，不入库。`-DVEHICLE_DESKTOP=OFF -DCMAKE_BUILD_TYPE=Release` |
| 构建 | `cmake --build /tmp/build-issue-44 -j2 --target` 八个测试目标。退出码 0，耗时 81 s。构建日志 SHA-256 `dfeb14e1072e0091f03ef0abc5c14522f5b4cacdc89719e83107285b60247242` |
| 独立复核 | 无。保持未复核 |

首次定位后的机器时间：配置失败一次后成功配置约 0.3 s；上述定向构建 81 s；正则 CTest 的历史数量级由 `prototype_powertrain.integration_refinement` 主导。本轮该测例 811.89 s，整组 real time 813.65 s。oracle 每次不到 0.02 s。本轮没有产品代码返工。若只改本文字，不必重建；复查同一正则大约再要 14 分钟。

## 1. 车辆身份核对

| 项 | 模型配置 | 对照数据 | 一致？ |
|---|---|---|---|
| 年款 / 市场 / 配置 | 无实车身份。四族都是假定或探索性模型 | 无本轮测量 | 否 |
| 驱动形式 | legacy/extended 为演示拓扑；dynamic 为固定齿比后驱；prototype 为四轮悬架加可选电池 | 无对照试验 | 否 |
| 轮胎 | prototype 使用调用方系数；其他族为假定 | 无 | 否 |
| 质量 | 各配置自己的质量，dynamic 燃油不改变质量 | 无试验质量 | 否 |

身份不一致，结论只能是未验证。

## 2. 对照数据

| 项 | 内容 |
|---|---|
| 数据集与文件 | 无外部测量。oracle 是 `assumed` 代数。D2 的 `-7308/-9744/2436 W` 只复算 `tests/dynamic_fuel_tests.cpp` 里已有断言的代数，不代替该二进制 |
| 来源 URL、访问日期 | 不适用 |
| 许可与署名 | 仓库内源码与测试 |
| 数据哈希 | 见第 3 节。oracle 输出不入库 |
| 来源等级 | oracle 与夹具为 `assumed`。LHV 等缺项保持缺失，不新增来源 |

## 3. 方法与绑定

事前规则在 DES-064：四族账本不相加；每个焦耳一个所有者；电池正电流为放电；热端口热量为进入节点；环境热离开节点为正；化学闭合保持拒绝。比较阈值 `1e-8` 只用于这份手写代数，不修改产品断言，也不是新的科学门。

源码基线 `c192e6ec07e956f601236f6691958c90b2a3360a` 的 SHA-256：

| 文件 | SHA-256 |
|---|---|
| `src/prototype_joint_stage.cpp` | `3b90567ccb16db9ca7f0eee5aae02f3921892272d6da08f063b9d1d46af03c7b` |
| `src/prototype_powertrain.cpp` | `b5c69db0b6ce698b75fd5a0f94a204747872c308edcec77d7bcdcfa1b5ff61bb` |
| `src/prototype_electrical.cpp` | `2876af937d4beca95ad46a24bd682e1f4dc1c5f7d156ea65dd26f60f92942f9b` |
| `src/prototype_thermal.cpp` | `076b5dfa5fc26344a93dc76fcc6bff9193dcac5c77e30f5314088b96e00c6c19` |
| `src/component_suspension.cpp` | `c1b2bc4ab64e8bda34225917c277a922843241979607f43803ee6d1f00b2bd67` |
| `src/extended.cpp` | `816741d44e9c09cf483052d729cd9b89842673bcfa26a1eb7f03ac39093fc95d` |
| `src/fuel.cpp` | `9971252b55e8c27c631137f17a706fd8b437623b367fa25e1c4ac5b0c00bafc6` |
| `src/rwd.cpp` | `e5aff234c299b3596c652d17edab8d255ff7b2884fdaa14809b4eb4c0c05f9f6` |
| `src/dynamic_fuel.cpp` | `787090d73e9f6b20540d1786033f26cd595f777dcce12bdf0308b95b358f4453` |
| `src/prototype_joint_internal.hpp` | `550ff73af85d6fdba7454e985c5813c204e33a4008ea8648c836295a86420517` |
| `src/simulation.cpp` | `2115fa9102f1d287d801b97428382b702d52013228e5288499d6f8624d36d227` |
| `src/headless.cpp` | `e74935baceeb5da853a5cead440fd3ac9b544da1fc3bb3d4eeaf033b8e2100ec` |
| `include/vehicle/prototype_electrical.hpp` | `15688335482ffcd17a4809a900f90a871584fee1ff1551065c91736d68fd52a9` |
| `include/vehicle/prototype_thermal.hpp` | `f14aaf1f4fef675cdbc4936839f6f980522afe478e2841063c3c11c72fc22848` |
| `include/vehicle/prototype_powertrain.hpp` | `89cc237a5f3ea3f5d1dcbafd395a36e3cadb29fbef57fe08f0ba8156588f77e3` |
| `tools/issue-44-energy-boundary-oracle.py` | `3e1448a36eab018c95bdbf84f2d3cd0f69866708cffd0ad95ec2ae0e7b7ad976` |
| `docs/design/DES-064-issue-44-energy-boundary.md` | `b4317e99d6125fecd7b5b4dff95199eab3c5c5415ecdb6472b271c0e4f43751b` |

本轮二进制 SHA-256（Release，上述构建目录）：

| 二进制 | SHA-256 |
|---|---|
| `vehicle_prototype_powertrain_tests` | `1c7aa7c74f08f21e6a8d15901008217d4ce3abd02492c8a395de0c338e396fb6` |
| `vehicle_prototype_electrical_tests` | `57124a1b68b5238e859bb2b6d4fe50bf874bc5cea508c8eed4392ba417b9137c` |
| `vehicle_prototype_thermal_tests` | `0d1a40f318adc0009bfabe4c9cdfd5f3d7c0e976a3c19b710827ed11041c6efe` |
| `vehicle_prototype_session_tests` | `514f2482dfb644929ed142a0dbe181171aa28097cab403c797ad61313456c629` |
| `vehicle_direct_rate_tests` | `c671e82f7dffa733a0a0fc2a8ba1c5824c826c81015c2be97cef7fd0067c3bb9` |
| `vehicle_dynamic_fuel_tests` | `f32fc2fd7996e1c10ce66416850d785fe25bff6151d0499fe0bc8f6d1246a3a2` |
| `vehicle_rwd_tests` | `9630ca8fe6b58f9a7aaa6342dbc30cab642c3df99ecb1546a38ce6e171f305c3` |
| `vehicle_fuel_tests` | `dad1dbe193260a62b106403cb6568900e61edc50d2921228174a5d93e943cbff` |

oracle 标准输出不入库。`happy` 4646 字节，SHA-256 `eb797992b6a2a031d51314dae27bf6a18f699af82b4e64791fb8ac92eb11e54a`。`failure` 380 字节，SHA-256 `147e638a61fdf54ed30b603441923c9c9ed1053f94c3c67fdfdaf20a22a8e2f1`。

## 4. 结果

### 4.1 本轮重跑的 oracle

| 命令 | 退出码 | 耗时 | 结果 |
|---|---|---|---|
| `python3 tools/issue-44-energy-boundary-oracle.py happy` | 0 | 0.0185 s | `result=pass`，`failures=[]` |
| `python3 tools/issue-44-energy-boundary-oracle.py failure` | 2 | 0.0178 s | `result=detected`，`missed=[]`。退出码 2 是预期的故障检出，不是漏报 |

抽出的代数结果：再生闭合残差 `-1.98e-14 J`；边界功残差 `0`；把外部功折进滑移后残差 `-15 J` 并被检出；电池+热+轮端合并账 `0`，再加一次 50 J 欧姆后残差 `50 J`；`m=0.5` 时缩放源损失 `100 W`、缩放直流 `1100 W`，不等于未缩放图差；legacy 功通道 `2000 J`，extended 功通道 `1500 J`；反拖损失 `2436 W`；缺失 LHV 和数值 LHV 都被拒绝。failure 注入的 `0.001 kg/s * 43 MJ/kg - 20000 W = 23000 W` 被标为 unsupported，不是热端口。

### 4.2 本轮重跑的既有 CTest

先列举，再执行。零匹配没有发生。

```text
ctest --test-dir /tmp/build-issue-44 -N -R '^(prototype_powertrain.|prototype_electrical.|prototype_thermal.|prototype_session.|direct_rate.|dynamic_fuel.|fuel.|rwd.)'
```

退出码 0，耗时不到 1 s，`Total Tests: 63`。清单 SHA-256 `6b66d3f784675d5b04a50645366a4bddb3e83890f2e67a11de61184ef08ad471`。

```text
ctest --test-dir /tmp/build-issue-44 --output-on-failure -j4 -R '^(prototype_powertrain.|prototype_electrical.|prototype_thermal.|prototype_session.|direct_rate.|dynamic_fuel.|fuel.|rwd.)'
```

退出码 0。real time 813.65 s。63 通过，0 失败，0 超时，正则内 0 未运行。日志 SHA-256 `49cd455b2961b5e53594286fd97dfae664f56ae29258e7289aedb86510d94a93`。

| 前缀 | 匹配数 | 本轮 |
|---|---|---|
| `direct_rate` | 4 | 通过 |
| `prototype_powertrain` | 7，其中 `integration_refinement` 为 long | 通过。该测例 811.89 s |
| `prototype_electrical` | 3 | 通过 |
| `prototype_thermal` | 2 | 通过 |
| `prototype_session` | 7 | 通过。含已有的 `joint_quadrature` |
| `dynamic_fuel` | 14 | 通过 |
| `rwd` | 14 | 通过 |
| `fuel` | 12 | 通过 |
| 合计 | 63 | 本轮已重跑。不是“本轮未重跑” |

标签汇总：fast 62 项，进程时间 4.15 s；long 1 项，811.89 s。正则之外的 CTest、完整 CFD、Qt 桌面和 `format-check` 均为 **NOT_RUN**。这些通过不证明整车闭合，也不证明 #39 或 #43 已完成。

## 5. 适用范围与限制

- 局部账已经存在：电池 `storedEnergyJ`、欧姆焦耳、`dcNet = draw - return`，以及单节点 `port - environment - CΔT`。联合向量在电池或热对象存在时是 49 槽，不是 DES-062 的 50+n。
- main 的 CLI `prototypeSession` 不填电池和热，并固定 ICE 燃油率图。库内联合测试通过不等于 CLI 已接入。#39 待定。
- `dcBoundaryPowerW` 与电池库存是否为同一 `Pdc` 的所有者，待 #39/#43。本轮不指定获胜者。
- 机械制动、滑移和阻尼按当前联合文本留在热节点外。整车热闭合仍缺。
- ICE 的 LHV、燃烧、排气和燃油化学库存保持 unsupported。`requireChemicalClosure` 未改。
- 没有实车精度结论。

## 6. 状态变更建议

与 DES-064 第 8 节同一份草案。建议保持科学验收 EXCLUDED、化学闭合拒绝、整车能量未闭合。**本轮不修改** `CURRENT_STATUS`、`ACCEPTANCE_CONDITIONS`、`PHYSICS_AERO_STATUS`、ledger 或 `status.json`。

| 文档与行 | 当前状态 | 建议状态 | 依据 |
|---|---|---|---|
| 科学验收 | EXCLUDED | 不改 | 无测量、无独立复核 |
| 整车能量闭合 | 未闭合 | 不改 | 第 5 节缺口仍在 |
| ICE 化学闭合 | unsupported | 不改 | 拒绝路径仍在，且未提供 LHV |

## 7. 缺口与下一步

依赖 #39 和 #43 的最终设计标为待定。化学子模型不在本 issue 的授权内。下一份实现须另开 issue，并重新测试；不能把本卡的 63 项通过写成那次修复已经通过。
