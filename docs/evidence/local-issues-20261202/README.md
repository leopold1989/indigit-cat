# 本机工单验证，2026-12-02

原始清单见 [queue.json](queue.json)，共 42 张工单，基线 `030cac07346da23d22d4e03107706cdecbc7b482`。下表链接到各自实际推送的提交与回执。同一份文件在不同分支可能对应不同结果，请使用表中版本。

已回填的结果覆盖工程实测、历史原件核对与具体阻塞。科学验证边界以各工单的原合同为准。

|工单|已回读的本机验证结果|工件|工单回执|
|---|---|---|---|
|#22|本批待回填|—|—|
|#29|本批待回填|—|—|
|#31|本批待回填|—|—|
|#41|PARTIAL。48/53 个历史可变量、单列回充量和五项缺列沿用原证据。本机未取得三档原始状态与 13 个公共接受端点，五字段复算阻塞；Linux 118 的终态文件也未取得。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/41.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/41#issuecomment-7317915350)|
|#42|本批待回填|—|—|
|#43|本批待回填|—|—|
|#44|本批待回填|—|—|
|#45|本批待回填|—|—|
|#46|已对照 GitHub 实际合入提交核清求解器依赖。#39、#40 的工程入口分别经 PR #49、#71 合入；#42 对应的气动候选 PR #79、#44 的能量核算 PR #48、#45/#50 的数据证据 PR #47/#51 仍是开放草稿。#41 缺少原接受端点，#103/#106 缺原件，正式 #80 保持等待。其余独立工单在本机推进。|[f5dba7f8](https://github.com/leopold1989/indigit-cat/blob/f5dba7f8a9ff49016de6929915e9d9e314b745f6/docs/evidence/local-issues-20261202/pr-bindings.json)|[回执](https://github.com/leopold1989/indigit-cat/issues/46#issuecomment-7317964599)|
|#50|本机已复算固定 EPA 工作簿，正确输入退出 0，错误哈希退出 2。Tesla 记录的驱动方式与目标身份冲突，仍缺独立留出集，纵向实车验证保持阻塞。|[b2109431](https://github.com/leopold1989/indigit-cat/blob/b210943185afd054ff348d7c2666be0aa8c78bf2/docs/evidence/local-issues-20261202/50.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/50#issuecomment-7317618496)|
|#53|本机核对固定提交与既有 Windows pilot 回执，原只读 HEAD 检查在历史范围内 PASS。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/53.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/53#issuecomment-7317863702)|
|#54|BLOCKED。冻结时无原 Mac 回执，本机未取得原日志。缺少原检出身份与一次可核验的终态。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/54.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/54#issuecomment-7317865218)|
|#55|已核既有 H03 静态复核回执与受审版本，PASS 限于原审查范围。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/55.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/55#issuecomment-7317866782)|
|#56|原生工具链预检仍为历史 BLOCKED。两份原回执的构建和 CTest 均为 NOT_RUN，候选与主线提交身份可复核。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/56.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/56#issuecomment-7317868383)|
|#58|PARTIAL。alpha 实跑候选的离线 PowerShell 生命周期测试退出 0；本机无对应部署目录或匹配的计划任务，部署与跨机结果仍待证。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/58.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/58#issuecomment-7317869970)|
|#60|固定 claims 树核到了竞争胜方的 DONE，以及其他独立派发的 BLOCKED、EXHAUSTED 与补回执记录，历史限定范围 PASS。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/60.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/60#issuecomment-7317871504)|
|#62|既有固定温度兼容设计与历史回执已核，设计范围 PASS，实际旧版本重放另见 #65。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/62.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/62#issuecomment-7317873136)|
|#65|BLOCKED。G1 候选可读；固定 G2 提交 `9f58a26a893b155a421357449eae6d78cae3e300` 在本机缺失，按完整 SHA 拉取返回 `not our ref`。未取得 G2 原字节以重放旧记录。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/65.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/65#issuecomment-7317875790)|
|#67|PARTIAL。已核历史执行前证据矩阵与回执，跨机互斥部分仍缺可复算材料。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/67.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/67#issuecomment-7317877275)|
|#68|已核原 G3 五分钟续租回执与终态，历史合同范围 PASS。G2 的过期 CLAIMED 单列，未接管旧租约。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/68.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/68#issuecomment-7317878929)|
|#70|PARTIAL。已有审查回执可核；本机缺原部署文件，无法逐字节复算原部署差异。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/70.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/70#issuecomment-7317880614)|
|#72|补证 BLOCKED。未取得 #72 G2 的 27988 字节原报告，因此五行来源、单位、作用点和取数位置无法逐项签收。保留历史 DONE。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/72.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/72#issuecomment-7317917046)|
|#73|补证 BLOCKED。缺 7323 字节原报告、回放示例和分项材料，无法把 completed 4 / partial 1 映射到 A–E，也无法核实真实 CLI 重放。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/73.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/73#issuecomment-7317918711)|
|#74|PARTIAL。已核 G1 与 #76 恢复回执，本机未取得四份端点归档、宿主校验记录或原报告。平台恢复与原 #74 限域失败分别保留。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/74.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/74#issuecomment-7317920374)|
|#75|补证 BLOCKED。缺 3494 字节 G2 报告、左右镜像夹具、非法时段夹具及原日志。可验收出口为原件哈希、轮位/单位及实际解析结果。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/75.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/75#issuecomment-7317922414)|
|#77|PARTIAL。已有 Mac→Windows 固定版本接力记录，恢复场景仍缺验收证据。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/77.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/77#issuecomment-7317882143)|
|#78|已核固定 SHA 的 G3→G4 历史接力，限定范围 PASS。另发现旧 G2 有 PASS 评论，固定 claim 仍为 RUNNING 且未登记回执 ID，两个代次分别保留。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/78.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/78#issuecomment-7317883531)|
|#80|本批待回填|—|—|
|#81|本机重跑 24 组离线灵敏度算例。已知排名、近并列差值区间含零、失效样本排名为空均符合合同；原始 JSON 随提交保存。|[c7236311](https://github.com/leopold1989/indigit-cat/blob/c723631164c77f3420c66090dfd28a28a2ff318d/docs/evidence/local-issues-20261202/81.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/81#issuecomment-7317620090)|
|#82|本批待回填|—|—|
|#83|本批待回填|—|—|
|#84|本批待回填|—|—|
|#85|本机 Python 3.12.6 验证 assumed 泵模型的液压功率 3000 W、轴功率 4000 W、电输入约 4444.444 W。正常运行退出 0，故障注入将非零泵损耗置零后退出 1，恢复后退出 0。结果限于合成工程算例。|[2e62afc2](https://github.com/leopold1989/indigit-cat/blob/2e62afc260a47ec8a521d43d9437a428c641fac4/docs/evidence/local-issues-20261202/85.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/85#issuecomment-7317990438)|
|#86|本机 Python 3.12.6 验证合成 1R1C 模型。对 0.37 h 的开关事件作时间分割后，末端误差约 4.60×10⁻⁷ K；关闭分割后约 0.0160 K，故障检查退出 1。单位拒绝与稳态下热容不可辨识均已检查，实楼持出数据仍缺。|[813952cd](https://github.com/leopold1989/indigit-cat/blob/813952cd366b6b8e24ccb6ec861499fd730bc8b3/docs/evidence/local-issues-20261202/86.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/86#issuecomment-7318015318)|
|#88|历史 Mac Symphony 接单与只读 HEAD 回执可核，限定范围 PASS。原回执未验证实际模型，保留该缺项。|[94438b55](https://github.com/leopold1989/indigit-cat/blob/94438b55e23ce770e61feb14f828bb8691b3370d/docs/evidence/local-issues-20261202/88.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/88#issuecomment-7317885033)|
|#91|本批待回填|—|—|
|#92|本批待回填|—|—|
|#94|本批待回填|—|—|
|#97|本批待回填|—|—|
|#102|本批待回填|—|—|
|#103|BLOCKED。本机在原单约定与授权的搜索范围内，未找到 3458 字节的原报告、原 JUnit 或三类解释器配置的日志。原派发 DONE 和 build/CTest=NOT_RUN 按原值保留，当前无法核准 Windows 测试通过。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/103.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/103#issuecomment-7317924322)|
|#106|BLOCKED。未找到 #103 可交接的匹配原件，也未找到 #106 G2 本机报告。解除条件是取得原报告和它指向的原 JUnit/配置记录，并核对字节数、哈希和被测树。|[c01fef90](https://github.com/leopold1989/indigit-cat/blob/c01fef90b8a42036b5a417b2303d004f83b2a644/docs/evidence/local-issues-20261202/106.md)|[回执](https://github.com/leopold1989/indigit-cat/issues/106#issuecomment-7317926441)|
