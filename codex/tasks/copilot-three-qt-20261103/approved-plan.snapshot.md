# three-qt-complete-physics-platform-20261031 - Work Plan

## TL;DR (For humans)
**面向谁、会有什么变化：** 工程与教学使用者在一个浏览器工作区完成当前桌面程序的全部已实现功能，并能看到每项计算、数据来源和未验证范围。

**交付内容：** 共用原生物理内核的完整三维工作台；同源车身与发动机、持久实验和双车比较；可追溯网格、受控流体计算及其他模型能调用的验证接口。

**选择这条路线的原因：** 保留已实现的数值模型和实验语义，消除车身显示与计算网格不同源的问题；先建立可信数据链，再用真实算例证明接入。

**边界：** 不降低既定误差门槛，不把漂亮画面或模型意见当科学证明，不覆盖已有未提交工作。缺参照或授权时明确保留阻塞。

**Effort:** XL
**Risk:** High — 主要风险在全量功能迁移、工程几何闭合及受控流体运行的实际前置证明。
**已确认的关键选择：** Windows本地服务与浏览器；共享现有物理内核；双车同体仅换颜色；版本化接口和持久实验；科学与软件完成分开。

**下一步：** 本计划完成高精度复核后，由独立执行会话启动；本轮只交付计划与复核结论。

---
> TL;DR (machine): XL / High；6 waves、36 implementation todos、4 final verifiers；native C++ authority、full Three parity、one geometry master、controlled CFD、durable records、HTTP/MCP；frozen scientific gates retained.

## Scope
### Affected user and ideal state
**使用者：** 工程/教学人员从 Qt 进入 Three.js 主工作区；开发者和模型通过同一服务复算；证据负责人按原件而不是动画判定可信度。

| ID | 使用者与理想属性 | 原因 |
|---|---|---|
| IS-1 | 操作/教学人员在一个 Three.js 工作区完成 Qt 当前全部已实现操作，并保留 Three.js 已有数据池、回放和对比能力 | 不再在两个产品间寻找功能；按钮必须有真实后端行为 |
| IS-2 | 工程人员从每项输出追到 C++ 模型、公式、单位、坐标、作用点、参数来源、有效域、能量和数值诊断 | “物理解释器”包括解释和可复算，不仅是动画 |
| IS-3 | A/B 看见同一份最近 Qt 雕塑曲面车身和相同装配；默认唯一外观区别为颜色；颜色不影响计算 | 控制变量清楚，不把两种车壳、品牌或装饰误作性能区别 |
| IS-4 | 界面车身、工程表面、体网格、求解结果和气动图拥有同一母版的可追溯派生关系 | 真正计算屏幕上那辆车；修正底板/轮罩/装配缺陷后同步更新全部派生物 |
| IS-5 | DeepSeek 和后续模型通过同一明确接口提出案例、请求计算、读取原件、提交复核，数值结果由确定性工具产生 | 模型文字、赞同或“看起来合理”不成为计算证据 |
| IS-6 | 完整、取消、失败、校验未完成的数据均可持久追溯；失败前已接受样本不丢失；运行/工程检查/科学状态独立 | 崩溃、刷新、超时和拒绝结果不能伪装成功或消失 |
| IS-7 | 本机 Windows 一键启动；Qt 保留为迁移对照；界面缩放/键盘/图表/截图和性能有实际 QA | 使用者可检查和重复使用交付物，迁移不依赖隐式工具 |
| IS-8 | 未实现/未运行/科学阻塞逐项可见；历史结果不冒充当前候选结果 | 公开或教育用途的可信度来自适用证据，不来自功能数量 |

| GAP | 当前差距及原因 | 需关闭的工作范围 |
|---|---|---|
| GAP-1 | workbench/src/model.ts 为独立理想单挡纵向 RK4，非 Qt legacy/extended/dynamic | C++ 共享模型服务、模型能力表、冻结配置及逐样本一致性 |
| GAP-2 | Qt 多数 UI 功能没有 Three.js 等效入口 | 逐项功能迁移与行为验收矩阵 |
| GAP-3 | studio 新曲面与 neutral 网格导出并存，geometryId 字符串不足以证明同一实体 | 单一参数/曲面母版、源/配置/资产哈希与派生清单 |
| GAP-4 | studio 直接 OpenGL 曲面未形成闭合计算边界；neutral 输出明确 solverReady=false | 工程底板/轮罩/密封边界、拓扑/自交/法线、表面与体网格 |
| GAP-5 | 车轮动态间隙、机盖/发动机包装、完整外形尺寸未作当前候选检查 | 几何与机构约束审计；只修正有证据的缺陷 |
| GAP-6 | CFD configured start 在源码中明确 blocked；受控资源/所有权/清理/适配未完成 | 实际运行服务、数值验证、真实标准算例与本车算例；保留科学阻塞 |
| GAP-7 | 工作台 HTTP 只有 health/validate；MCP lab 为另一条有限作业服务 | 统一应用入口及版本化 HTTP/MCP 契约，不复制第二套业务状态机 |
| GAP-8 | 浏览器仅 12 条内存池；failRun 丢弃已有样本；校验不可用与完成文案有歧义 | 持久记录、失败前缀、可恢复作业、三维状态模型 |
| GAP-9 | 工作台 CI 未覆盖；既有截图/Node/Python/HTTP pass 绑定旧候选 | 当前候选 C++/TS/Python/API/真实浏览器集成 QA、干净目录启动 |
| GAP-10 | 三网格差异门不能单独证明实测精度；holdout/实验不确定度仍缺 | 方法预登记、数据身份隔离、独立计算和证据卡 |
| GAP-11 | 六分量 AeroMap 到完整机械消费者及重放存在明确 BLOCKED 场景 | 完成所需消费端口、六分量平移/旋转/有效域/单次施力验证 |
| GAP-12 | renderer.ts 有来源尚未确认的未提交视觉改动；原 D: 树另有大量其他工作 | 实施首项登记并保全差异，禁止覆盖或自动提交 |

### Must have
- 完整迁移冻结候选中 Qt 已实现的操作及原有 Three 数据池、轨迹、回放、导入导出；下表是最低清单，任务2必须按源码将控件、字段、动作拆成逐项行，不允许以“主要功能”替代全量。
- C++20 的 core/application 为唯一权威计算；Three.js 发命令、读取不可变快照和解释数据。原 generic-awd-1.0.0 / rk4-fixed-1.0.0 只作带旧身份的历史回放/独立复算，不与原生结果混写。
- 采用最近 Qt studio 原创曲面车身与 I4 教学机构；先修可证实的闭合、法线、轮罩、动态间隙及包装问题，Qt/Three/导出器共用母版。A/B 初始模型、参数、装配相同，外观只换颜色；用户主动变更物理控制变量必须显式列出。
- 同一命名装配状态的表面/体网格、CFD 原场、六分量载荷、AeroMap 和消费端完整追溯；真实有限求解不能以fixture替代。
- 本地 Windows 启动，HTTP JSON + MCP 薄适配，一份业务状态/记录；持久完整和失败前缀；DeepSeek用数值工具和证据复核，不生成伪流场。
- 功能/运行/工程检查/科学结论分别展示；公开版与教育版共用同一可信内核，发行许可与商业包装不在此变成新产品支线。

#### 功能迁移最低矩阵
| 域 | 必须覆盖的 Qt / 既有 Three 行为 | 适用性边界 | 任务 |
|---|---|---|---|
| 模型/动力 | legacy、extended、dynamic；燃油/电动；全部当前参数与来源、单位、默认值、约束和冻结请求 | dynamic固定RWD/挡位/燃油身份，不发明动态EV或动态双车能力 | 2,4,9,14 |
| 场景/环境 | 加速、滑行、制动、定圆、侧风；干/湿/雪/冰；坡度、风/密度/温度及已有热载荷/换挡参数 | 非零坡拒转向/侧风/AeroMap；dynamic平路；组合域依据源码逐项拒绝 | 2,14 |
| 生命周期 | 开始/暂停/继续/单步/重置/取消；安全步边界、公共步原子性、故障诊断 | 暂停不推进物理时钟；unknown不自动恢复 | 4,9,10,13,15,23 |
| 图表/解释 | 速度/加速度/距离/轮速/转速、力/功率/能量、滑移/热/燃油/诊断的所有当前适用页签 | 未建模字段为unavailable；教学RPM独立于实际RPM | 12,15,17 |
| 记录/回放/报告 | CSV+manifest、JSON包、typed replay、报告与实际journal、配对差异、Three轨迹与池 | 新旧身份、完整/部分、完成/隔离不得混淆 | 10,18,23 |
| A/B | 同步运行/暂停/继续/步进/重置、相机与时间同步、独立颜色、差异报告 | 当前paired仅legacy/extended；不把所有模型做无依据笛卡尔积 | 2,18 |
| 3D结构 | 相机预设/轨道/缩放/同步、结构显隐、剖切、爆炸、热点、测距、功率流、PNG与元数据 | 不改变科学几何/求解状态；测距SI | 7,8,16 |
| Studio | 原创曲面车身、机盖、neutral/wireframe检视；I4装配/检视/剖切/爆炸；720度、5/15/30教学RPM、冲程提示、PNG+JSON | CFD仅关闭机盖完整装配；旧neutral仅明确历史/检视，不替换默认A/B母版 | 7,8,17 |
| 风洞/数据 | 示意气流/烟雾与真实数据分层；局部压力、均值流导入/播放、色标、有效域/来源、字段视图 | 不把局部压力或DrivAer二维均流变成本车整车作用力 | 22 |
| CFD工程 | job预检/提交/状态/取消/显式继续、字段导入、网格/质量报告、AeroMap绑定与回放 | 当前blocked guard只在实际前置证明具备后解除；实时步中不运行CFD | 19–21,25–28 |
| 工作台既有能力 | 独立模型记录只读/复算、轨迹、数据比较、JSON导入和CSV导出 | 不重标历史模型、不删除用户数据 | 13,18,23 |
| 可用性 | 面板状态、快捷键/焦点、缩放、当前候选截图、性能和一次启动 | 全部按钮有真实行为或带原因的禁用状态 | 14–18,24,31,33–35 |

#### 架构与数据决策（批准默认）
1. 权威链：Three客户端 → 同源Node静态服务/薄代理 → Python应用适配器 → std-only C++会话worker。Python复用tools/mcp_lab的适用身份/生命周期/记录原语；不复制一套独立业务状态机，不强行把60秒lab参数域套到全部Qt功能。Node不持有第二份作业真值。内部worker使用有界NDJSON、独占stdout协议，stderr单独计量；无新增JSON库，沿用现有dynamic_io::Json。
2. 共享协议新文件workbench/contracts/workbench-api-v1.schema.json（任务5，NEW）；HTTP /api/v1，MCP为同一应用操作适配。能力表按operation+model+domain给supported/reason，不支持的组合返回明确typed error。旧/api/validate仅按旧schema进入旧reference.py。
3. 身份拆开：scientificGeometryHash（母版源/参数、命名装配、采样、组件变换及double表面）、assemblyHash、appearanceHash、artifact/packageHash。颜色/光照不改前两项或物理configHash，截图/包hash可改变。几何修复创建新身份；历史资产不可回写。渲染Float32/LOD是有manifest的派生物，不替换科学Float64表面。
4. 最小状态：executionStatus=queued/running/paused/completed/failed/cancelled/unknown；engineeringValidation=pending/passed/failed/unavailable；scientificValidation=unvalidated/blocked/validated，后者必须附适用证据卡、参照、独立性与授权。来源枚举仍为五类，不是验证状态。评审模型只能提交assessment，不能自写validated。
5. 持久接受点：原生求解器的内部accepted step不等于对外确认的durable sequence。最多128样本或20ms为一个待确认批，先持久journal事务成功才ACK/发布committed sequence；未ACK批不再推进下一批，暂停/单步/完成均flush barrier。SQLite WAL+FULL、原子封存与错误传播按现有平台能力实现；未证明设备断电持久性时只声明已测进程崩溃/OS接口范围。失败保留所有已ACK样本；重启只对账unknown，显式新generation继续，禁止盲重试。
6. 工程几何：C++共享indexed surface/assembly，double源+索引+patch manifest；Three BufferGeometry派生；求解STL/OBJ只由同一源生成。封闭外边界、轮罩/底板、开口/冷却处理、可见附件与装配状态需冻结；科学几何不从渲染材质提取。质量门含闭合、非流形、退化/重复、自交及已定义运动范围的干涉检查；未知检查不能标通过。
7. 力/力矩统一右手Z上、车X前Y左，姿态body-to-world [w,x,y,z]；每个load包含frame、作用/参考点、N/Nm及单位，搬移力矩和单次施加要可测。受限纵向/平面消费者明确投影；全六分量需独立机械消费者，不把未消费分量静默丢掉。
8. 记录承载schema/模型/二进制/源码/参数/几何/solver/seed/hash、接受与拒绝步、原始字段/日志、退出和清理原因。大网格按artifactId/hash与有界chunk读取，不内嵌LLM提示。科学字段缺失即缺失，不能按车壳体积猜质量/惯量或按外观指定Cd。

### Must NOT have (guardrails, anti-slop, scope boundaries)
- 不改PRD/ACCEPTANCE_CONDITIONS冻结值，不以模型一致、截图、CTest、native exit0、cavity/help/checkMesh或历史结果替代本候选科学证据。
- 不新写一套TS简化物理冒充Qt完整迁移；不默认接Chrono/VTK/Electron/WebEngine/WASM；不让帧率/相机/颜色/教学时钟改变物理。
- 不下载/提交厂家CAD、不把原创体冒充BMW/Tesla真实外形；不把不同几何/二维流场绑定本车CFD。
- 不启用GLM、DeepSeek Pro或第三审计，不自动换模型/供应商/effort；不让生成者审批自己的结果；保留两道DeepSeek同族和未经三家族独立复核标识。
- 不覆盖、暂存、自动提交现有renderer.ts未归属差异或D:树其他工作；本轮只生成计划。后续按明确执行授权和文件归属工作，不自动发布/购买/提权/修改共享WSL资源。
- 不新增任意shell/代码执行模型工具、未登记网络传输、静默默认值、吞异常、无界重试或无限自动恢复。保留AGENTS §1.1的必要生命周期/线程/保存保护。

## Verification strategy
> 全部验证由agent执行并保存原件；不能需要用户手动点选才能通过。运行环境/科学profile的授权属于放行条件，不是让用户代做QA。
- 测试策略：物理/协议/网格门/保存与恢复采用TDD（保留真实失败→修复通过）；UI采用tests-after+真实浏览器交互；每任务实现与直接测试同交付。已有测试门不删减。
- 证据根E固定为执行checkout下 .omo/evidence/three-qt-full/<attempt-id>/，任务1写绝对execution-context.json；每个task-N/happy、failure保存argv/cwd/时间/退出码、候选源码/二进制/输入SHA256、assertion、原始stdout/stderr/响应和必要截图。后续不覆盖旧attempt。
- 下文所有标NEW路径/命令是任务产物，不声称已存在。任务6交付 tools/three-qa.ps1 和 tools/three_qa.py：从上下文解析固定Python/CMake/CTest/Node/BuildDir/端口，检查真实候选身份；精确运行各任务注册的原生/Node/Python测试和API/浏览器场景，零场景/零断言/skip/blocked非PASS。命令格式固定为 rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task N -Case happy|failure -Context <E>/execution-context.json。文中<E>由任务1回执替换为绝对值；输出到同任务场景目录。
- 任务1–5在任务6前用列明原生命令验证；任务6补跑它们的注册入口以检查证据链。任务含浏览器交互时，用已安装OMO browser技能/浏览器工具真正点击实际URL（通过context取得），保存截图+操作/数据断言；工程可复现脚本只依赖已登记Node标准库CDP适配（任务6），不隐式依赖agent私有库。真实浏览器版本/路径需任务1登记，不自动安装。
- C++检查使用仓内固定MinGW13.1.0/CMake3.31.6/Qt6.8.3；tools/build.ps1与preset管理V:映射；不得改变别人占用的V:或混MSVC产物。npm依赖保持three0.180.0、TS5.9.3和lock；Python项目3.12.6，未建环境时按ENVIRONMENT安装验证后再用。

#### 冻结数值与状态门
| 验证层 | 不可放宽的门 | 适用/证据限制 |
|---|---|---|
| 数学/单位/力矩变换 | 归一化误差≤1e-10 | 运行前固定近零绝对尺度；显式frame/作用点 |
| 解析力学 | 光滑位置/速度误差≤0.1% | 不套到接触/不连续未证明域 |
| 能量 | 封闭10s漂移≤0.1%；耗散满足外功/损失预算 | 不把燃油热/化学未闭合当闭合系统 |
| 时间收敛 | h/h2/h4末两级≤1% | 报告非单调、roundoff、未收敛，不选择性删结果 |
| 约束 | 位置≤1e-5m、角度≤1e-4rad | 只有实际相应消费者/模型适用；Chrono未接不变通过 |
| CFD | 至少3网格，载荷统计稳定与不确定度，末两级关键系数≤2% | 细化比/近零尺度/统计窗在运行前批准；r≥1.3不是现有冻结事实 |
| 整车 | 授权同身份/同工况独立holdout主要标量≤5% | 参照与不确定度缺失仍blocked；不可重复使用标定数据 |
| 重放 | 同环境关键时序归一化最大差≤1e-6、时间轴一致 | 不外推跨编译器/跨平台 |
| 性能 | CPU渲染提交P95≤16.7ms；操作/安全步P95≤100ms；1ms步长600s实时比≥1 | 600帧丢前10、3次均过；操作1000次；raw不可择优 |

- 归一化总式 |computed-reference|/max(|reference|,预登记physicalScale)。原生replay按原manifest约定列尺度执行；新checker不得暗改旧容差。
- 浏览器适配冻结方法另写修订提案：1920×1080窗口、DPR=1、记录实际canvas像素、默认extended燃油/常规力矢量和图表、renderer.render CPU提交墙钟600帧丢10、三次；rAF帧间隔/GPU完成与CPU提交分别报告；命令记录浏览器事件→安全步ACK、入队→安全步两段1000次。适配方法获批前可以出测量结果，不能写正式性能门已替代通过。
- 旧Python reference.py仅验证generic-awd旧记录；新增native模型各自解析、能量/功率身份、独立数值/收敛checker和replay。两个调用同一C++库的一致不算独立物理验证。
- 科学阻塞台账至少包含：授权实测/独立holdout/不确定度、DES-036 profile未批准、runtime authority/DynamicUser/限额/清理证据、全六分量consumer与完整map replay、第三模型disabled。任务可以完成诚实的状态/软件检查；需真实求解或科学门的任务不能用blocked响应勾选完成。

## Execution strategy
### Parallel execution waves
六个工作波，每波六任务；波内按依赖启用，波不是必须全员等待的屏障。独立软件任务可在CFD科学/环境阻塞时继续；真实CFD和其完整集成验收不能假打勾。

| 波 | 任务 | 结果 |
|---|---|---|
| 1 | 1–6 | 基线、全量矩阵、几何规格、原生会话、协议、QA入口 |
| 2 | 7–12 | 同源车身/机构、native worker、持久记录、应用服务、数值checker |
| 3 | 13–18 | 原生Three工作区、全部控件/解释/结构/Studio/A-B与报告 |
| 4 | 19–24 | 工程网格、runtime代码、科学profile提案、场数据、恢复、浏览器测量 |
| 5 | 25–30 | 授权runtime实证、真实网格求解、六分量消费、AeroMap、DeepSeek与通用API |
| 6 | 31–36 | 全量对照、证据、构建发布包、真实UI、文档与最终候选 |

### Dependency matrix
| Todo | Depends on | Blocks | Can parallelize with |
|---|---|---|---|
| 1 | — | 2, 3, 6 | 满足依赖后，与无共同写文件的就绪任务 |
| 2 | 1 | 4, 5, 6, 14 | 满足依赖后，与无共同写文件的就绪任务 |
| 3 | 1 | 6, 7, 8, 21 | 满足依赖后，与无共同写文件的就绪任务 |
| 4 | 2 | 6, 9, 12, 27 | 满足依赖后，与无共同写文件的就绪任务 |
| 5 | 2 | 6, 9, 10, 12, 20 | 满足依赖后，与无共同写文件的就绪任务 |
| 6 | 1, 2, 3, 4, 5 | 7, 8, 9, 10, 12, 20 | 满足依赖后，与无共同写文件的就绪任务 |
| 7 | 3, 6 | 16, 19 | 满足依赖后，与无共同写文件的就绪任务 |
| 8 | 3, 6 | 16, 17, 19 | 满足依赖后，与无共同写文件的就绪任务 |
| 9 | 4, 5, 6 | 11, 33 | 满足依赖后，与无共同写文件的就绪任务 |
| 10 | 5, 6 | 11, 18, 23 | 满足依赖后，与无共同写文件的就绪任务 |
| 11 | 9, 10 | 13, 30, 33 | 满足依赖后，与无共同写文件的就绪任务 |
| 12 | 4, 5, 6 | 13, 15, 19, 21, 27, 29, 32 | 满足依赖后，与无共同写文件的就绪任务 |
| 13 | 11, 12 | 14, 15, 16, 18, 22, 23, 28, 33 | 满足依赖后，与无共同写文件的就绪任务 |
| 14 | 2, 13 | 18, 24, 31 | 满足依赖后，与无共同写文件的就绪任务 |
| 15 | 12, 13 | 18, 24, 31 | 满足依赖后，与无共同写文件的就绪任务 |
| 16 | 7, 8, 13 | 17, 18, 22, 24, 31 | 满足依赖后，与无共同写文件的就绪任务 |
| 17 | 8, 16 | 24, 31 | 满足依赖后，与无共同写文件的就绪任务 |
| 18 | 10, 13, 14, 15, 16 | 23, 24, 29, 30, 31 | 满足依赖后，与无共同写文件的就绪任务 |
| 19 | 7, 8, 12 | 21, 26, 27, 29 | 满足依赖后，与无共同写文件的就绪任务 |
| 20 | 5, 6 | 25 | 满足依赖后，与无共同写文件的就绪任务 |
| 21 | 3, 12, 19 | 26 | 满足依赖后，与无共同写文件的就绪任务 |
| 22 | 13, 16 | 24, 28, 31 | 满足依赖后，与无共同写文件的就绪任务 |
| 23 | 10, 13, 18 | 24, 29, 30, 31, 33 | 满足依赖后，与无共同写文件的就绪任务 |
| 24 | 14, 15, 16, 17, 18, 22, 23 | 32, 34 | 满足依赖后，与无共同写文件的就绪任务 |
| 25 | 20 | 26 | 满足依赖后，与无共同写文件的就绪任务 |
| 26 | 19, 21, 25 | 28, 32 | 满足依赖后，与无共同写文件的就绪任务 |
| 27 | 4, 12, 19 | 28, 32 | 满足依赖后，与无共同写文件的就绪任务 |
| 28 | 13, 22, 26, 27 | 29, 30, 31, 32 | 满足依赖后，与无共同写文件的就绪任务 |
| 29 | 12, 18, 19, 23, 28 | 30, 32 | 满足依赖后，与无共同写文件的就绪任务 |
| 30 | 11, 18, 23, 28, 29 | 31, 33 | 满足依赖后，与无共同写文件的就绪任务 |
| 31 | 14, 15, 16, 17, 18, 22, 23, 28, 30 | 32, 34, 35, 36 | 满足依赖后，与无共同写文件的就绪任务 |
| 32 | 12, 24, 26, 27, 28, 29, 31 | 35, 36 | 满足依赖后，与无共同写文件的就绪任务 |
| 33 | 9, 11, 13, 23, 30 | 34, 35, 36 | 满足依赖后，与无共同写文件的就绪任务 |
| 34 | 24, 31, 33 | 35, 36 | 满足依赖后，与无共同写文件的就绪任务 |
| 35 | 31, 32, 33, 34 | 36 | 满足依赖后，与无共同写文件的就绪任务 |
| 36 | 31, 32, 33, 34, 35 | F1–F4 | 满足依赖后，与无共同写文件的就绪任务 |

### 模型、所有权与停止规则
- 用户明确继续现行路由：需求/设计/生产GPT-6.1 Sol high；Metis同设计链；DeepSeek V4 Flash high承担Momus及代码/证据门，定位和仅命令执行low；Astra只生产难题显式升级。两道DeepSeek同族、第三disabled/reserved，GLM/Pro禁用。每次派发显式effort，拒绝不换模、不自动重试。类别只是任务难度，不覆盖模型路由。
- DeepSeek任务消息加入2026-10-31更新的六条范围/复查/停止约束；代码审查再加入只看本次差异与直接调用链、一次初审/针对性验证规则。软约束不保证token/耗时；不要同时要求穷尽/无限反复检查。交付只含结论、证据、必要操作、未决项。
- 复用当前合适checkout；并行需要隔离时使用宿主管理worktree，先登记分支/任务/文件/证据路径，不因任务名创建无必要副本。执行前只读核对远端差异；不要直接重置本feat分支到main丢已有Three成果。公共CMake、API schema、共享头、main.ts、renderer.ts、状态文档由唯一集成写者串行；task7→8的studio_model共享段也串行。子模块可并行，注册/集成由负责人安排同一写者。每次只有一个build使用V:。
- REQ-060、DES-056/057/058、EVD-033为本计划保留候选编号（当前最大分别059/055/032）；执行若已被他人占用，由单一登记者按仓内规则递增并机械更新全部引用，禁止覆盖旧条目，不需重新选技术路线。
- 原renderer.ts未提交差异当前SHA256 a1d9dc0277556a487eeeb42eeeee14543bbeb0e3e0469bcd3cfa7b3cebbc73ff；先保全/确定归属，未解决前task16不得写该文件。其他不相交任务继续。
- 总预算无上限不代表单作业无限。interactive/lab/CFD各有明确profile；CFD沿cfd-offline-budget-1：并发1、≤6workers、ranks默认1、内存≤34359738368B、输出≤53687091200B、block≤7200s、solver≤1800s、总日志≤67108864B、取消≤5s、单case solver启动≤1/LLM0。真实cell/rank/input规模在task21按能力和算例预登记；缺审批/能力时拒绝，不能降预算伪通过或无界续跑。
- Runtime provisioning授权与数值/科学profile批准是两个独立前置，旧Task25条件接受不是部署许可。先完成task20/21具体对象与实值，确实需要环境/冻结方法批准时说明所据文件，再申请最后一步；用户本次批准只生成与复核计划。Task25/26/28真实链缺失时保持未完成，不能以fixture结清。
- 已满足验收就停止；只有新证据、具体矛盾、验证失败才复查。阻塞写明缺口、负责人、解除证据与可继续的无依赖任务；unknown/paused/cancelled不自动恢复。实施总完成与科学成熟度分列，不能因维持blocked而从计划删除真CFD目标。

## Todos
> 每项含实现、直接测试和真实QA；NEW为该任务要创建的路径。

- [ ] 1. 冻结执行基线、工具与未提交差异
  - Recommended task executor category: quick — 边界明确的规格/登记增量；仍需真实依据。
  - 写入归属：.omo/evidence/three-qt-full/<attempt>/；任务所有权登记。
  - What to do / Must NOT do: 读取并记录实际branch/HEAD/status、renderer.ts原始字节hash/只读备份、计划hash、工具绝对路径/版本、Qt与浏览器版本、V:映射归属；复用适用checkout，不合并或暂存未知视觉差异。生成execution-context.json及source-manifest。
  - Closes: GAP-9, GAP-12
  - Parallelization: Wave 1 | Blocked by: 无 | Blocks: 2, 3, 6；共享文件按下述独占表串行。
  - References: AGENTS.md §1.1/2.1；docs/ENVIRONMENT.md；草案 Findings基线
  - Acceptance criteria: context字段由实际命令产生；原renderer哈希不变；写入范围只含本任务证据。
  - QA happy: rtk git status --short；rtk git rev-parse HEAD；rtk node --version；rtk npm --version；固定Python/CTest --version；保存实际路径与exit0。
  - QA failure: 在独立临时context中指向错误候选或已占用V:；验证preflight明确拒绝且不覆盖原映射/源码。
  - Tool / invocation:  不要求新增产品测试；task6注册baseline happy/identity-mismatch。
  - Evidence: <E>/task-1/happy/ 与 <E>/task-1/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: N | 执行证据，不提交个人路径/凭据

- [ ] 2. 逐项冻结Qt到Three的能力与验收矩阵
  - Recommended task executor category: writing — 边界明确的规格/登记增量；仍需真实依据。
  - 写入归属：docs/requirements/REQ-060.md；workbench/contracts/qt-parity-v1.json（NEW）。
  - What to do / Must NOT do: 每个现有Qt动作/字段/页签各一行QTP编号，记录source位置、model/domain、command/snapshot字段、Three入口、API操作、happy/reject断言及交付task。包括最低矩阵全部内容和既有Three能力；unsupported不能伪装已实现。
  - Closes: GAP-1, GAP-2, GAP-7, GAP-11
  - Parallelization: Wave 1 | Blocked by: 1 | Blocks: 4, 5, 6, 14；共享文件按下述独占表串行。
  - References: src/desktop.cpp:1083-1110；src/vehicle_scene.hpp:64-149；src/paired_window.cpp；src/model_studio.cpp；src/paired_experiment.cpp:20；workbench/src/main.ts
  - Acceptance criteria: 所有可触发UI动作有行；paired仅已支持legacy/extended；动态/坡度/气动拒绝域逐项可执行；REQ不得修改科学门。
  - QA happy: rtk node --test workbench/tests/parity-contract.test.ts：验证行ID唯一、所有最低域/源码动作映射、每行对应test/task。
  - QA failure: 同命令载入删去reset、伪加dynamic-paired、缺拒绝域的变异清单必须失败，不能靠空清单过。
  - Tool / invocation:  NEW workbench/tests/parity-contract.test.ts；内容核查由F1独立对源码菜单/连接逐项审计。
  - Evidence: <E>/task-2/happy/ 与 <E>/task-2/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | docs(three): freeze full Qt parity contract

- [ ] 3. 冻结原创车身工程化和机构检查规格
  - Recommended task executor category: writing — 边界明确的规格/登记增量；仍需真实依据。
  - 写入归属：docs/design/DES-056.md；证据geometry-baseline/（NEW）。
  - What to do / Must NOT do: 记录studio源尺寸/装配/运动范围、旧neutral差异、工程状态与显示状态；列底板/轮罩/缝/法线/拓扑/自交、转向悬架扫掠、机盖/动力总成包装检查。每个边界明确通过/失败/未知及测试算法，不把BBOX当完整干涉检测。修复原则为最小原创形体改动和版本升级。
  - Closes: GAP-3, GAP-4, GAP-5
  - Parallelization: Wave 1 | Blocked by: 1 | Blocks: 6, 7, 8, 21；共享文件按下述独占表串行。
  - References: include/vehicle/studio_model.hpp；src/model_studio.cpp:169-226；src/geometry_export.cpp；tools/body_geometry/README.md；tests/studio_model_tests.cpp
  - Acceptance criteria: 明确scientificGeometryHash/assembly/appearance/package分别覆盖字段；关闭机盖装配为CFD状态；定义接缝容差来自double尺度并预登记，不把缺几何伪填通过。
  - QA happy: 现有studio_model/body_geometry测试和导出器在context固定BuildDir运行，记录当前studio与neutral身份不等、solverReady=false；这证明基线缺口，不是工程通过。
  - QA failure: 将旧neutral包冒充studio的离线manifest核查必须拒绝；未覆盖的自交/动态扫掠显示unknown。
  - Tool / invocation:  task6注册geometry-baseline；新机器若基线不可构建记录blocked，不能声称几何已检查。
  - Evidence: <E>/task-3/happy/ 与 <E>/task-3/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | docs(geometry): define studio engineering geometry contract

- [ ] 4. 提取共享原生会话命令和不可变解释快照
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：include/vehicle/workbench_session.hpp；src/workbench_session.cpp；tests/workbench_session_tests.cpp（NEW）；现有application头源的最小适配。
  - What to do / Must NOT do: 整合legacy/extended/dynamic单车生命周期、supported paired；Qt和CLI可复用同一命令转换。保留拒绝步/热/燃油公共步原子性；快照带模型/单位/frame/力作用点/能量/诊断及unavailable。此时只组件测试，不发布未持久的正式运行服务。
  - Closes: GAP-1, GAP-2
  - Parallelization: Wave 1 | Blocked by: 2 | Blocks: 6, 9, 12, 27；共享文件按下述独占表串行。
  - References: CMakeLists.txt:21-57；include/vehicle/manifest.hpp；dynamic_application.hpp；paired_experiment.hpp；src/extended.cpp；src/dynamic_application.cpp
  - Acceptance criteria: 同请求下会话和原application采样一致≤1e-6；暂停/单步/reset安全；不可组合显式拒绝；渲染侧无mutable solver state。
  - QA happy: rtk powershell.exe -NoProfile -File tools/build.ps1 后固定CTest -R workbench.session；对legacy/extended/dynamic适用案例逐样本比对、拒绝步燃油不重复提交。
  - QA failure: 同CTest：非法单位、NaN、动态坡、暂停后时间推进、重复单步序号均拒绝且接受journal不变。
  - Tool / invocation:  NEW CTest workbench.session；CMakeLists由集成者串行注册，禁止并行编辑。
  - Evidence: <E>/task-4/happy/ 与 <E>/task-4/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(core): expose shared workbench sessions

- [ ] 5. 冻结接口、记录和分工作负载资源契约
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：workbench/contracts/workbench-api-v1.schema.json；tools/workbench_service/contracts.py；tests/workbench_service/test_contracts.py；docs/design/DES-057.md（NEW）。
  - What to do / Must NOT do: 定义capabilities/schema、run/command/status、artifact、validate/replay/assessment；版本/幂等/错误/来源/frame/hash/三种状态。interactive支持600s/1ms，lab verification和CFD各用独立profile；禁止重解释旧60s域。确定持久ACK、partial、unknown、封存和显式继续状态转换。
  - Closes: GAP-7, GAP-8, GAP-9
  - Parallelization: Wave 1 | Blocked by: 2 | Blocks: 6, 9, 10, 12, 20；共享文件按下述独占表串行。
  - References: tools/mcp_lab/schema_build.py:34-43；store.sql；workbench/src/records.ts；docs/ACCEPTANCE_CONDITIONS.md §3；tools/cfd/schemas/cfd-job-2.schema.json
  - Acceptance criteria: interactive默认并发1/queue128/单次1案例/仿真≤600s/wall≤1800s/solver≤900s/内存≤2GiB/包≤2GiB/取消≤5s；verification保留已适用20案例/120s solver；CFD沿既有有限合同且缺profile拒绝。所有预算不是科学门。
  - QA happy: rtk <固定Python> -B -m unittest tests.workbench_service.test_contracts：600s正确profile接受；60s旧包只读；schema错误有精确path。
  - QA failure: 同命令：越额、未知模型、来源第六枚举、不同payload复用幂等键、把assessment写validated、CFD未授权均拒绝且未launch。
  - Tool / invocation:  NEW unittest及schema对照fixture；不接受只凭schema自身往返生成的镜像测试。
  - Evidence: <E>/task-5/happy/ 与 <E>/task-5/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(protocol): define shared workbench contracts

- [ ] 6. 建立真实候选绑定的任务QA入口
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/three-qa.ps1；tools/three_qa.py；workbench/tests/browser-driver.mjs；tests/test_three_qa.py（NEW）。
  - What to do / Must NOT do: 注册本计划task1–36的happy/failure与原生/HTTP/浏览器场景，运行真实命令保留raw及来源；实现已登记浏览器CDP标准库适配和操作记录。未知场景、未实现、zero assertions、stale candidate/进程失败不能PASS。启动资源仅本任务拥有并有回收回执。
  - Closes: GAP-9, GAP-12
  - Parallelization: Wave 1 | Blocked by: 1, 2, 3, 4, 5 | Blocks: 7, 8, 9, 10, 12, 20；共享文件按下述独占表串行。
  - References: tools/cfd/verify_integration.py；workbench/tests/http-check.mjs；tests/run_visible_native_qa.ps1；docs/ENVIRONMENT.md
  - Acceptance criteria: 所有场景名字可枚举；未交付场景返回非零NOT_IMPLEMENTED；已实现1–5可运行；证据绑定源码/二进制/输入/实际断言。
  - QA happy: rtk <固定Python> -B -m unittest tests.test_three_qa；rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 1 -Case happy -Context <E>/execution-context.json。
  - QA failure: 上述unittest注入exit0无断言、缺二进制、旧hash、空截图/场景名；全部非PASS；不得根据stdout含PASS就认证。
  - Tool / invocation:  NEW harness tests + real self-run；helper作用只编排，不替代各任务行为断言。
  - Evidence: <E>/task-6/happy/ 与 <E>/task-6/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | test(three): add candidate-bound QA runner

- [ ] 7. 实现同源曲面母版与封闭工程车身
  - Recommended task executor category: deep-low — 明确模块边界内实现并验证。
  - 写入归属：include/vehicle/studio_geometry.hpp；src/studio_geometry.cpp；tests/studio_geometry_tests.cpp（NEW）；studio_model.hpp及model_studio.cpp必要接入。
  - What to do / Must NOT do: 抽离Qt绘制内参数为indexed double mesh及命名组件。补齐底板/轮罩/开口语义并修真实自交/退化；Qt消费同一源。参数/采样/frame固定，输出组件patch和谱系；closed-body状态与教学打开状态分离。
  - Closes: GAP-3, GAP-4, GAP-5
  - Parallelization: Wave 2 | Blocked by: 3, 6 | Blocks: 16, 19；共享文件按下述独占表串行。
  - References: DES-056（task3）；include/vehicle/studio_model.hpp；src/model_studio.cpp；tests/studio_model_tests.cpp
  - Acceptance criteria: Qt/共享mesh坐标一致；CFD外边界闭合有向流形、已定义范围内无自交/干涉；未知测试阻止solverReady。新几何hash，旧记录不改。
  - QA happy: task7 happy：固定参数两次导出double源hash相同；闭合/法线/体积正/组件变换检查，Qt显示读取同manifest并截图。
  - QA failure: task7 failure：缺一面、翻面、重复三角、自交、越界轮胎扫掠逐项拒绝；颜色改动不变scientificGeometryHash。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 7 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW CTest studio.geometry +实Qt观察；命令统一three-qa -Task 7。
  - Evidence: <E>/task-7/happy/ 与 <E>/task-7/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(geometry): unify sculpted engineering body

- [ ] 8. 实现同源发动机和整车机构装配
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：include/vehicle/studio_assembly.hpp；src/studio_assembly.cpp；tests/studio_assembly_tests.cpp（NEW）；studio_model.hpp机构抽离。
  - What to do / Must NOT do: 共享I4曲柄/连杆/活塞/气门/附件/机盖与底盘装配变换、标签和教学冲程；保留Qt既有720度/5/15/30教学时钟。扫描整周期和全部既有爆炸/检视范围，区分真实机构间隙和教学切面，不能与动力学engineRPM耦合。
  - Closes: GAP-3, GAP-5
  - Parallelization: Wave 2 | Blocked by: 3, 6 | Blocks: 16, 17, 19；共享文件按下述独占表串行。
  - References: include/vehicle/studio_model.hpp；src/model_studio.cpp；docs/MODEL_STUDIO.md；tests/studio_model_tests.cpp
  - Acceptance criteria: 0/180/360/540/720度机构连续闭合；机盖运动和正常装配无已定义非接触穿透；工程状态与教学状态身份明确。
  - QA happy: task8 happy：一周期轨迹、冲程/气门时序、已定义clearance断言及Qt装配截图一致。
  - QA failure: task8 failure：错误连杆长度/变换/教学RPM写入物理config或机盖开启求解状态被拒绝；几何缺失不画伪实体。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 8 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW CTest studio.assembly +单周期数值断言。
  - Evidence: <E>/task-8/happy/ 与 <E>/task-8/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(studio): share engine and vehicle assembly

- [ ] 9. 实现C++原生会话协议worker
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：src/workbench_worker.cpp；tests/workbench_worker_test.py（NEW）；CMakeLists集成注册。
  - What to do / Must NOT do: 以有界NDJSON承载prepare/advance/pause/step/reset/close与快照批ACK；只有共享application算力，stdio协议/诊断分开；batch序号幂等，等待持久ACK再推进。worker单个会话，进程和日志有身份及上限，不能任意exec客户端命令。
  - Closes: GAP-1, GAP-7, GAP-8
  - Parallelization: Wave 2 | Blocked by: 4, 5, 6 | Blocks: 11, 33；共享文件按下述独占表串行。
  - References: task4 workbench_session；task5 schema；src/headless.cpp；tools/mcp_lab/native_process.py
  - Acceptance criteria: 相同输入原CLI/worker记录一致≤1e-6；未ACK最多128样本待确认；重复ACK/命令不重复进步；异常有非成功终态。
  - QA happy: task9 happy：真实子进程prepare→advance→ACK→pause→step→close，比较CLI样本和接受/拒绝诊断。
  - QA failure: task9 failure：截断/超长JSON、stdin EOF、进程kill、协议乱序、慢消费者；不继续算、不把未ACK发布为durable。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 9 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW worker subprocess tests；three-qa -Task 9。
  - Evidence: <E>/task-9/happy/ 与 <E>/task-9/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(core): add native workbench worker

- [ ] 10. 实现持久实验日志、封存与失败前缀
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/workbench_service/records.py；tools/workbench_service/store.py；tests/workbench_service/test_records.py（NEW）；复用mcp_lab适用存储原语。
  - What to do / Must NOT do: SQLite索引和不可变实验包只追加已ACK序列；事务成功后确认批，完成需seal。保留原始输入、模型/几何身份、prefix、退出原因与hash。最大128/20ms批不改变科学采样；失败/cancel/unknown均可导出部分包。保留lab旧DB schema，适配或明确新版本迁移不就地破坏。
  - Closes: GAP-8
  - Parallelization: Wave 2 | Blocked by: 5, 6 | Blocks: 11, 18, 23；共享文件按下述独占表串行。
  - References: tools/mcp_lab/store.py；store.sql；recording.py；recovery.py；workbench/src/records.ts；task5 DES-057
  - Acceptance criteria: 进程崩溃、写盘失败或刷新后全部已ACK样本存在且无重复；最后未确认批不得标完整；seal原子发布，完整标记不早于原件。
  - QA happy: task10 happy：两批写入→seal→重开验证样本/hash/单位/身份与ACK序号；完整与部分包均可读取。
  - QA failure: task10 failure：在事务前/后、ACK前/后、rename前/后kill独占进程，模拟ENOSPC/权限错误；前缀一致、失败无COMPLETE、未决账不清零。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 10 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW unittest record persistence/crash boundary；真实磁盘目录，不全用mock。
  - Evidence: <E>/task-10/happy/ 与 <E>/task-10/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(records): persist accepted prefixes and sealed runs

- [ ] 11. 接通同一应用服务和同源HTTP入口
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/workbench_service/application.py；http_api.py；__main__.py；tests/workbench_service/test_http_api.py（NEW）；workbench/server.mjs。
  - What to do / Must NOT do: 应用服务是job唯一真值，复用lab身份/限额/取消原语；Node只静态与同源代理。127.0.0.1绑定、每启动随机会话token、Origin/Host检查、有限body/chunk、路径按artifactId；web请求不能指定可执行程序或绝对路径。协议暴露schema/capabilities与内部job操作，不提前开放远程网。
  - Closes: GAP-7, GAP-8
  - Parallelization: Wave 2 | Blocked by: 9, 10 | Blocks: 13, 30, 33；共享文件按下述独占表串行。
  - References: tools/mcp_lab/service_api.py；service.py；artifact_access.py；workbench/server.mjs；task5schema
  - Acceptance criteria: 真实请求驱动C++并持久记录；单槽/排队/幂等/取消有效；HTTP错误码与typed error一致；旧/api/validate仍仅旧schema。
  - QA happy: task11 happy：HTTP prepare/submit/status/pause/step/cancel/replay，核实际PID/受影响journal与冻结输入。
  - QA failure: task11 failure：错误token/Origin、路径穿越、非有限数、超body、幂等冲突、忙槽；无solver启动/无越权文件读取，取消≤既定grace或unknown。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 11 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW Python HTTP tests +Node proxy tests +真实HTTP原件。
  - Evidence: <E>/task-11/happy/ 与 <E>/task-11/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(service): connect native runs to local HTTP

- [ ] 12. 补齐按模型分流的数值校验和解释索引
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/workbench_service/verification.py；tests/workbench_service/test_verification.py；workbench/contracts/physics-catalog-v1.json（NEW）；旧reference.py保持旧路由。
  - What to do / Must NOT do: 为legacy/extended/dynamic分别建适用的解析/单位/功率/能量/热/燃油端口/步长收敛checker与公式源索引；复用经核验lab oracle但独立计算关键身份。声明检查的input域和不适用项；native replay只标复现，不冒充第二物理实现。
  - Closes: GAP-1, GAP-10
  - Parallelization: Wave 2 | Blocked by: 4, 5, 6 | Blocks: 13, 15, 19, 21, 27, 29, 32；共享文件按下述独占表串行。
  - References: workbench/reference.py:18-24；tools/mcp_lab/oracles.py；oracle_methods.py；src/extended.cpp；src/dynamic_fuel.cpp；docs/PRD.md §7.1
  - Acceptance criteria: 已知解析case达到冻结门；故意变号/重复力/燃油重提交被抓；native包不能通过旧generic verifier；unavailable有理由。
  - QA happy: task12 happy：无阻力恒力/封闭10s、h/h2/h4、轴扭矩×速度、动态接受/拒绝步能源账；raw residual及适用门。
  - QA failure: task12 failure：数学量纲错、torque frame错、重复接受步、非单调收敛；对应check失败/未验证而非多数投票通过。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 12 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW verification unittest +独立公式/解析oracle；全是已冻结尺度。
  - Evidence: <E>/task-12/happy/ 与 <E>/task-12/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(validation): add model-specific numerical checks

- [ ] 13. Three客户端切换到持久原生会话
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：workbench/src/native-client.ts；session-store.ts；tests/native-client.test.ts（NEW）；main.ts与solver-worker.ts。
  - What to do / Must NOT do: 默认新实验用原生服务，浏览器仅提交命令/显示committed snapshot；旧TS worker留历史演示/复算独立身份。显示connection/lifecycle/engineering/scientific三轴，断线恢复按runId读取，不自动重启unknown。
  - Closes: GAP-1, GAP-7, GAP-8
  - Parallelization: Wave 3 | Blocked by: 11, 12 | Blocks: 14, 15, 16, 18, 22, 23, 28, 33；共享文件按下述独占表串行。
  - References: workbench/src/main.ts:144-182；solver-worker.ts；model.ts；task5/11契约
  - Acceptance criteria: 刷新可回到同run和durable序列；UI标完成/待验证可并存；无服务时诊断且不静默回落简化模型。
  - QA happy: task13 happy：真实浏览器新建原生run、刷新/重连，API/journal/画面序号一致；旧记录只读回放身份明确。
  - QA failure: task13 failure：服务断开/旧schema/worker失败/迟到旧generation事件；无假成功或样本覆盖。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 13 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW Node native-client tests +浏览器真实会话；three-qa -Task 13。
  - Evidence: <E>/task-13/happy/ 与 <E>/task-13/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(three): consume authoritative native sessions

- [ ] 14. 迁移完整参数、场景和环境控制
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/src/ui/config-panel.ts；scenario-panel.ts；tests/config-panel.test.ts（NEW）；main.ts集成点串行。
  - What to do / Must NOT do: 按QTP矩阵渲染全部当前配置字段、来源/单位/有效域、车型动力与模型选择、五场景/四路况/坡度、热/换挡/风环境，提交完整冻结请求。控件disabled给原因；科学冻结运行期间禁止偷偷写参。
  - Closes: GAP-2
  - Parallelization: Wave 3 | Blocked by: 2, 13 | Blocks: 18, 24, 31；共享文件按下述独占表串行。
  - References: src/desktop.cpp:1083-1110；include/vehicle/manifest.hpp；docs/ROAD_GRADE_MODEL.md；task2matrix
  - Acceptance criteria: 所有QTP配置行可由真实控件设置并在native request读回；非法组合无新job；初值和显式值可区分。
  - QA happy: task14 happy：燃油/EV与支持模型、场景逐行改变→提交→读回实际配置；键盘焦点和单位一致。
  - QA failure: task14 failure：dynamic坡、非零坡+侧风/转向/AeroMap、NaN/缺单位、冻结后改参；拒绝路径/焦点提示清晰。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 14 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW config tests +真实浏览器逐行QTP操作与request断言。
  - Evidence: <E>/task-14/happy/ 与 <E>/task-14/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(three): port all Qt configuration controls

- [ ] 15. 迁移运行控制、仪表和物理解释视图
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/src/ui/run-controls.ts；telemetry.ts；physics-panel.ts；tests/telemetry.test.ts（NEW）。
  - What to do / Must NOT do: 运行/暂停/继续/单步/重置/取消安全命令；所有Qt适用图表和诊断，实际RPM/车速/风速分开。物理解释显示公式源、力frame/作用点、能量账、来源/有效域；HUD不遮车体/流线，不伪联动教学RPM。
  - Closes: GAP-1, GAP-2, GAP-8
  - Parallelization: Wave 3 | Blocked by: 12, 13 | Blocks: 18, 24, 31；共享文件按下述独占表串行。
  - References: src/desktop.cpp；src/card_panel_bridge.cpp；src/vehicle_scene.hpp；task12catalog
  - Acceptance criteria: 图表值可反查native样本，不从动画推导；暂停/渲染降频不改模拟时间；unavailable不显示0冒充测量。
  - QA happy: task15 happy：run→pause→step→resume→cancel，对照journal时间/序列；选力条目高亮作用点和公式，导出数值一致。
  - QA failure: task15 failure：延迟旧快照、参数缺失、重复单步、reset未确认持久状态；不得提前清空记录/误推进。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 15 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 Node telemetry tests +浏览器真实控制/HUD截图；three-qa -Task 15。
  - Evidence: <E>/task-15/happy/ 与 <E>/task-15/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(three): add native controls and physics explanation

- [ ] 16. 迁移同源车身与全部3D观察工具
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/src/geometry-loader.ts；scene-tools.ts；tests/geometry-loader.test.ts（NEW）；renderer.ts仅归属澄清后由本任务单写。
  - What to do / Must NOT do: 消费同源mesh/assembly，区分A/B颜色材质和科学身份；移植结构显隐、剖切、爆炸、热点/测距、功率流、相机/同步、PNG+metadata。先确认renderer既有差异所有者并最小整合，未澄清则保全且暂停该文件，不覆盖。
  - Closes: GAP-2, GAP-3, GAP-5
  - Parallelization: Wave 3 | Blocked by: 7, 8, 13 | Blocks: 17, 18, 22, 24, 31；共享文件按下述独占表串行。
  - References: src/vehicle_scene.hpp；src/vehicle_scene.cpp；include/vehicle/display_parts.hpp；task7/8manifest；当前renderer.ts
  - Acceptance criteria: Qt/Three组件数量、transform、世界坐标和测距一致；颜色变更科学hash/config不变；显示状态不写工程边界。
  - QA happy: task16 happy：实际浏览器逐工具操作，与Qt同manifest关键点/截面/组件语义核对；截屏元数据含姿态/geometryHash。
  - QA failure: task16 failure：未知组件、错hash/NaN transform/缺asset、断网载入失败；拒绝且保持旧有效场景，不能画替代车壳当成功。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 16 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 Node mesh/transform tests +真实浏览器与Qt配对截图；three-qa -Task 16。
  - Evidence: <E>/task-16/happy/ 与 <E>/task-16/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(three): port shared body and inspection tools

- [ ] 17. 迁移完整发动机教学工作台
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/src/ui/studio-panel.ts；engine-animation.ts；tests/engine-studio.test.ts（NEW）。
  - What to do / Must NOT do: I4装配/检视/剖切/爆炸、机盖、neutral/wireframe检视、720度/5/15/30RPM、冲程提示与PNG+JSON，全部由canonical assembly计算变换；教学时间与实验时间隔离。
  - Closes: GAP-2, GAP-3, GAP-5
  - Parallelization: Wave 3 | Blocked by: 8, 16 | Blocks: 24, 31；共享文件按下述独占表串行。
  - References: docs/MODEL_STUDIO.md；src/model_studio.cpp；task8 assembly
  - Acceptance criteria: 0/180/360/540/720相位与Qt一致；冻结/滑条/转速切换不改run；发动机缺失组件明确提示。
  - QA happy: task17 happy：一完整周期含暂停/拖动相位/速度三档/切视图/导出，核组件transform与metadata。
  - QA failure: task17 failure：把教学场景提交CFD、教学RPM写native、越界角/缺组件；明确拒绝，实验journal不变。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 17 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 Node engine tests +浏览器教学全过程与Qt关键帧；three-qa -Task 17。
  - Evidence: <E>/task-17/happy/ 与 <E>/task-17/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(studio): port complete engine teaching workbench

- [ ] 18. 迁移双车实验、报告和原始记录导出
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：workbench/src/ui/paired-panel.ts；report-panel.ts；export.ts；tests/paired-report.test.ts（NEW）；共享paired必要适配。
  - What to do / Must NOT do: 双车同geometry/assembly、默认同config仅颜色不同；允许显式物理差异并列出。支持域复用paired同步事务、相机/步进/重置、CSV/manifest/报告，保留单车轨迹与JSON下载。失败前缀按partial导出，不虚造齐全双车。
  - Closes: GAP-2, GAP-3, GAP-8
  - Parallelization: Wave 3 | Blocked by: 10, 13, 14, 15, 16 | Blocks: 23, 24, 29, 30, 31；共享文件按下述独占表串行。
  - References: include/vehicle/paired_experiment.hpp；src/paired_window.cpp；src/experiment_report.cpp；workbench/src/records.ts
  - Acceptance criteria: 同输入A/B输出一致≤1e-6；改颜色无物理影响；导出包可原生replay，manifest/实际文件吻合；dynamic paired明确unsupported。
  - QA happy: task18 happy：legacy/extended A/B同步完整run→报告→下载→原CLI重放；显式质量/环境差异在报告标明。
  - QA failure: task18 failure：一侧失败、缺CSV、错hash、不同几何冒充同体、dynamic paired；保留真实prefix，报告非完整比较。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 18 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 paired native regression +Node export tests +浏览器下载文件原件；three-qa -Task 18。
  - Evidence: <E>/task-18/happy/ 与 <E>/task-18/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(three): port paired experiments and reports

- [ ] 19. 交付工程表面导出和网格准入门
  - Recommended task executor category: deep-low — 明确模块边界内实现并验证。
  - 写入归属：src/geometry_export.cpp；tools/body_geometry/package.py；tools/body_geometry/quality.py（NEW）；tests/body_geometry_tests.cpp及对应Python测试。
  - What to do / Must NOT do: 导出canonical double表面、STL/OBJ和patch/assembly manifest；source/参数/采样/变换/bytes全绑定。实现task3规定闭合/自交/法线/退化与扫掠质量检查、冻结计算装配、明确Aref/Lref/Q/流体/地面轮运动；unknown依赖不能标solverReady。
  - Closes: GAP-3, GAP-4, GAP-5
  - Parallelization: Wave 4 | Blocked by: 7, 8, 12 | Blocks: 21, 26, 27, 29；共享文件按下述独占表串行。
  - References: tools/body_geometry/README.md；package.py:165-188；task3DES-056；task7surface
  - Acceptance criteria: 同母版Qt/Three/export一致；render mesh不当volume mesh；颜色不变科学身份但package可能变；各质量检查有实际原件。
  - QA happy: task19 happy：关闭机盖装配导出→检查→再次导出同hash；mesh/manifest往返到Three关键点一致。
  - QA failure: task19 failure：旧neutral、开启机盖、裂缝/翻面/退化/自交、漏patch、单位错/不明Q，各项不可准入并指出几何元素。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 19 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW Python geometry quality tests +C++export regression；three-qa -Task 19。
  - Evidence: <E>/task-19/happy/ 与 <E>/task-19/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(mesh): export traceable engineering surfaces

- [ ] 20. 补齐受控CFD运行代码和可审查配置包
  - Recommended task executor category: deep-high — 涉及权限/跨模型物理不变量，整块保留共同推理。
  - 写入归属：tools/cfd/job.py；linux_job.py及任务专属运行helper；tools/cfd/tests/；docs/design/cfd-runtime-binding-proposal.md和persistent-storage-proposal.md的实施补充。
  - What to do / Must NOT do: 实现现行Task25唯一候选：fresh DynamicUser、root私有持久有限ext4 image、全writer FSIZE/目录界、protected registry、真实UID握手、同journal计量/原deadline/取消核空/continue/seal。输出具体路径hash/允许argv/依赖闭包/owned对象和回滚包供task25。保留guard直到真实能力有回执；不沿用旧UID1000/tmpfs候选，不借计划自动root apply。
  - Closes: GAP-6
  - Parallelization: Wave 4 | Blocked by: 5, 6 | Blocks: 25；共享文件按下述独占表串行。
  - References: tools/cfd/environment-update-proposal.md §25；docs/design/cfd-persistent-storage-proposal.md §8；cfd-runtime-binding-proposal.md；tools/cfd/job.py:838-852
  - Acceptance criteria: 代码通路可在隔离测试触达，所有writer/阶段受同资源账，准备包值真实且完整；缺授权/限额能力仍exit3/solverLaunches0。软件通过不写runtime ready。
  - QA happy: task20 happy：当前固定runtime版本适配、HELLO/ready/owner/账务/continue/seal的组件与无提权集成测试；具体apply/rollback清单可审查。
  - QA failure: task20 failure：伪approved JSON、UID复用、错误registry、计量遗漏、deadline重开、sealed缺件、共享cgroup变动、kill不明PID；全部阻止启动/释放。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 20 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 tools.cfd.tests受影响全集+针对已实现边界新增测试；原生root场景由task25，不能在此stub宣称通过。
  - Evidence: <E>/task-20/happy/ 与 <E>/task-20/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(cfd): complete controlled runtime implementation

- [ ] 21. 冻结CFD数值方法、参照和准入profile提案
  - Recommended task executor category: writing — 边界明确的规格/登记增量；仍需真实依据。
  - 写入归属：docs/design/DES-058.md；docs/evidence/cfd-integration/three-preregistration.md；tools/cfd/profiles/three-studio-proposed.json（NEW）。
  - What to do / Must NOT do: 基于安装OpenCFD2606 rc2精确身份，预登记同几何simpleFoam稳态不可压kOmegaSST候选及标准外流基准；风速30m/s、yaw0作为assumed首算例，rho/nu及湍流/地面轮/域/层/y+、离散格式/残差/力统计窗/细化路线都给来源与固定值后申请数值profile批准。Aref/Lref从母版几何确定、Q按同CG契约，不能用观测结果回选尺度。三网格目标2%不变；未批准保持PROPOSED_UNFROZEN。
  - Closes: GAP-4, GAP-6, GAP-10
  - Parallelization: Wave 4 | Blocked by: 3, 12, 19 | Blocks: 26；共享文件按下述独占表串行。
  - References: docs/design/DES-036.md；tools/cfd/quality.py:118-132；docs/evidence/cfd-integration/preregistration.md；PRD §7.1；NASA spatial convergence来源
  - Acceptance criteria: proposed JSON能严格解析且故意不能准入真实数据；每个关键参数/尺度/场/阈值有明确值/来源，授权参照、holdout和不确定度缺口独立列出；无推导数值冒充厂家。
  - QA happy: task21 happy：schema与规则测试确认完整proposal/来源/三层计划/适用域；明确审批对象与hash，仍unapproved。
  - QA failure: task21 failure：改阈值>2%、缺统计窗/近零尺度、重复标定验证数据、未知许可或PROPOSED试准入；全部拒绝。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 21 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 profile contract tests；未来外部依据仅用官方文档/授权原件，不启动solver/调参。
  - Evidence: <E>/task-21/happy/ 与 <E>/task-21/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | docs(cfd): preregister studio CFD validation profile

- [ ] 22. 迁移风洞、压力和均值流可视化
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/src/field-loader.ts；wind-tunnel.ts；ui/field-panel.ts；tests/fields.test.ts（NEW）。
  - What to do / Must NOT do: 局部压力和实测mean-flow按原schema/frame加载、时间/色标/范围播放；示意气流单独开关/图例，使用连续车前到尾迹和边界alpha，不画尾气当CFD。速度与压力颜色映射分别有单位和实际变量，不暗示普遍速度高=压力低。网格透明/对比和HUD可见，来源常驻。
  - Closes: GAP-2, GAP-3
  - Parallelization: Wave 4 | Blocked by: 13, 16 | Blocks: 24, 28, 31；共享文件按下述独占表串行。
  - References: src/vehicle_scene.cpp；scientific_colormap.hpp；tunnel_presentation.hpp；tools/cfd/mean_flow.py；src/pressure_surface_import.cpp
  - Acceptance criteria: 渲染值与原场抽样一致，缺单位/参照拒绝；DrivAer异体标overlay/display-only；切示意不改变任何真实数据/力。
  - QA happy: task22 happy：导入已许可局部压力/均值流→抽样读值/单位/frame→播放/截图，示意层开关视觉可区分。
  - QA failure: task22 failure：错geometry/frame/单位、缺坐标、超大/坏网格、示意层冒充load；不得进入AeroMap或validated。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 22 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 Node field parser tests +真实浏览器字段拾取/图例截图；three-qa -Task 22。
  - Evidence: <E>/task-22/happy/ 与 <E>/task-22/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(three): port truthful wind and field visualization

- [ ] 23. 接入持久数据池、旧记录迁移和恢复
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：workbench/src/records.ts；ui/record-pool.ts；tests/records.test.ts；tools/workbench_service/migration.py（NEW）。
  - What to do / Must NOT do: 替换12条纯内存池为持久索引/分页；旧JSON原件只读保存及显式迁移映射，不把generic变native；完整/失败/取消/未知/待复核全可筛选导出。恢复核hash/序列/owner，unknown不自动resume，显式continue保留父链与累计资源。
  - Closes: GAP-8
  - Parallelization: Wave 4 | Blocked by: 10, 13, 18 | Blocks: 24, 29, 30, 31, 33；共享文件按下述独占表串行。
  - References: workbench/src/main.ts:179-182；records.ts；tools/mcp_lab/recovery.py；task10/18
  - Acceptance criteria: 重启/浏览器刷新不丢ACK前缀；用户原件不覆盖；无重复进步；completed与engineering pending并列合理。
  - QA happy: task23 happy：保存>12条混合身份记录，刷新/服务重启→按runId重读→部分包导出与显式continue父链。
  - QA failure: task23 failure：磁盘满、截断包、错hash、同ID不同内容、owner未知、迁移中断；保留原件/失败诊断且不重跑。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 23 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 Node records regression +Python migration/recovery +浏览器池交互；three-qa -Task 23。
  - Evidence: <E>/task-23/happy/ 与 <E>/task-23/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(records): add durable pool and explicit recovery

- [ ] 24. 建立浏览器性能测量和可访问性验收
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/src/performance.ts；tests/browser-performance.mjs；docs/requirements/prd-revision-drafts/ACC-THREE-MEASUREMENT.md（NEW）；直接相关样式。
  - What to do / Must NOT do: 严格使用Verification strategy的浏览器测量边界，保存原始600帧/10预热/三轮、1000安全步操作、600s/1ms native连续记录。区分CPU提交/rAF/GPU，不用last paint当FPS。键盘、焦点、缩放、长文字和1920/1366窗口无遮挡；方法变化先提案不改冻结阈值。
  - Closes: GAP-2, GAP-9
  - Parallelization: Wave 4 | Blocked by: 14, 15, 16, 17, 18, 22, 23 | Blocks: 32, 34；共享文件按下述独占表串行。
  - References: docs/ACCEPTANCE_CONDITIONS.md §§2–3；PRD §6.1；docs/MODEL_STUDIO.md；task5interactive profile
  - Acceptance criteria: 各次P95按floor(0.95n)，性能不择优；未批准测量映射标方法待批准；600秒任务不被60秒lab上限截断。真实场景和canvas尺寸可复现。
  - QA happy: task24 happy：登记浏览器/GPU/驱动/DPR与viewport，三次性能测量、1000命令以及600s记录，键盘与缩放截图。
  - QA failure: task24 failure：故意慢帧/延迟ACK/未ACK积压、遮挡核心控件/异常尺寸，检查测量能失败和数据背压不丢科研样本。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 24 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW browser performance adapter+实际UI操作；如机器不达标保留失败，不能改阈值/只测空场景。
  - Evidence: <E>/task-24/happy/ 与 <E>/task-24/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | perf(three): measure native-backed browser workload

- [ ] 25. 落实受控runtime配置并证明原生限额
  - Recommended task executor category: deep-high — 涉及权限/跨模型物理不变量，整块保留共同推理。
  - 写入归属：仅task20具体包中列明的owned配置/资源；tools/cfd/tests原生证明；docs/ENVIRONMENT.md事实补充。
  - What to do / Must NOT do: 先完成实际固定身份/有限apply+rollback对象和维护者登记，按现有授权边界取得环境写入授权后，执行Task25选定的fresh owned配置。实测protected registry/DynamicUser/全部writer/CPU内存磁盘日志/原deadline/停止核空/持久化；不改共享cgroup/关WSL/装替代solver。
  - Closes: GAP-6
  - Parallelization: Wave 5 | Blocked by: 20 | Blocks: 26；共享文件按下述独占表串行。
  - References: task20包；tools/cfd/environment-update-proposal.md §25.2–25.6；linux_job.py；当前已接受binding/storage设计
  - Acceptance criteria: 许可和技术证明均齐备才runtime ready；取消/lease检测+退出核空≤5s；未知保留占用；实际数值UID不能认领旧raw。无授权时保持BLOCKED且此任务未完成。
  - QA happy: task25 happy：获权后在fresh owned资源运行有限原生探针，读回quota/FSIZE/UID/FD/日志/进程出生identity，封存并核回收；每项有真实原件。
  - QA failure: task25 failure：超内存/输出/聚合日志、bridge死亡、UID回收、时钟/暂停、cleanup busy、ENOSPC；failed/unknown，不COMPLETE、不杀非自有进程。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 25 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 运行task20冻结的原生场景；three-qa -Task 25分授权前拒绝证据和授权后真实证明，不以拒绝通过替代完成。
  - Evidence: <E>/task-25/happy/ 与 <E>/task-25/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(cfd): verify authorized owned runtime

- [ ] 26. 运行标准外流和同车三层网格求解
  - Recommended task executor category: deep-low — 明确模块边界内实现并验证。
  - 写入归属：tools/cfd/cases/three-studio/；tools/cfd/meshing.py；tests/cfd mesh/case tests；独占实验artifact（NEW）。
  - What to do / Must NOT do: 仅在runtime和数值profile批准后按固定blockMesh/snappyHexMesh/checkMesh/simpleFoam路径生成体网格并有限求解；标准基准和本车各粗/中/细独立job；至少3层、boundary/单位/身份、网格尺度/质量/层/y+/残差/载荷统计/资源原件齐全。遵守已有block7200s/solver1800s/≤6workers/32GiB/50GiB/64MiB日志，单case solver启动≤1、LLM=0；无法收敛不扩额偷跑。
  - Closes: GAP-4, GAP-6, GAP-10
  - Parallelization: Wave 5 | Blocked by: 19, 21, 25 | Blocks: 28, 32；共享文件按下述独占表串行。
  - References: tools/cfd/cases；quality.py；result_import.py；task19mesh/task21approved profile；OpenCFD2606官方snappy文档
  - Acceptance criteria: surface与volume不同身份且可追溯；真实六分量原场/积分可复核；三个网格级别都运行而非复制文件；未过统计/2%保留未收敛。真实运行缺席任务不能完成。
  - QA happy: task26 happy：三层标准外流→三层同车按各job预算执行，核软件/网格/原场hash/原生exit/完整日志与清理，生成未裁剪收敛报告。
  - QA failure: task26 failure：错误patch/负体积/错geometry、超预算/非收敛/损坏场；拒绝进入可信map，保留failed/partial/unknown和solverLaunches实数。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 26 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 mesh contract tests+真实受控solver原件；three-qa -Task 26，科学不通过不改门。
  - Evidence: <E>/task-26/happy/ 与 <E>/task-26/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(cfd): execute traceable studio mesh studies

- [ ] 27. 补齐六分量气动机械消费者
  - Recommended task executor category: deep-high — 涉及权限/跨模型物理不变量，整块保留共同推理。
  - 写入归属：include/vehicle/aero.hpp；component_dynamics.hpp；src/aero.cpp；component_dynamics.cpp；adapters/aero/；tests/aero allocation与component tests。
  - What to do / Must NOT do: 按既有G-PORTS、DES-036六分量合同和DES-033广义力合同补完整机械载荷端口及record/replay：body/world变换，Q→簧上CG S力矩平移并只施于簧上刚体一次；瞬时总CG G仅作等价报告，不能套用vS。功率按F·vQ+MQ·OmegaBody核对；六分量进入有对应自由度的原生消费者。legacy/平面限制保持explicit projection，不把roll/pitch/Fz静默丢弃后宣称full consumer；新增consumer单独model identity且默认未科学验证，不强加Chrono。
  - Closes: GAP-1, GAP-11
  - Parallelization: Wave 5 | Blocked by: 4, 12, 19 | Blocks: 28, 32；共享文件按下述独占表串行。
  - References: docs/design/DES-036.md:16,43-76,97；docs/design/DES-033.md:299-313；docs/design/DES-038.md（仅导数优化，不作为气动合同）；include/vehicle/component_dynamics.hpp；adapters/aero/README.md；tests/aero_allocation_tests.cpp；tools/cfd/verify_integration.py:57-73
  - Acceptance criteria: 每个分量对应运动/能量/力矩反应可独立测试；转换≤1e-10；零/对称case正确；trial/reject无重复施力。纯合成fixture仅证明机械端口。
  - QA happy: task27 happy：六个单分量激励、对称正负、Q偏移和body/world往返，整段record/replay≤1e-6，显式投影剩余项列明。
  - QA failure: task27 failure：重复load、缺Q/单位/frame、无对应DOF、过域map；拒绝或明确受限，不冒充完整六分量。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 27 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW native G-PORTS tests+独立力矩/功率oracle；three-qa -Task 27。
  - Evidence: <E>/task-27/happy/ 与 <E>/task-27/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(aero): complete six-component mechanical consumer

- [ ] 28. 接通同几何AeroMap、原场与完整回放
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/cfd/build_aeromap.py；verify_integration.py；workbench/src/ui/cfd-panel.ts（NEW）；shared application aero binding及对应测试。
  - What to do / Must NOT do: 真实job结果→质量门→候选map→明确适用域消费→记录→replay；UI显示job状态/原场/六分量/缺门。通过软件积分不等于实测准入；unapproved科学profile和缺holdout禁止promotion，exploratory模式用既有明确允许身份并常驻unvalidated。补目前blocked的完整map消费者handler，不能只改返回码。
  - Closes: GAP-4, GAP-6, GAP-11
  - Parallelization: Wave 5 | Blocked by: 13, 22, 26, 27 | Blocks: 29, 30, 31, 32；共享文件按下述独占表串行。
  - References: tools/cfd/build_aeromap.py；verify_integration.py:57-73；src/cfd_job_client.cpp；src/desktop.cpp:3734-3774；task26/27
  - Acceptance criteria: 真实同geometry+config+units+frame绑定；map系数→负载→journal→replay链可见；missing.csv fixture永不晋升；真实结果缺数据门仍blocked。
  - QA happy: task28 happy：实际本车结果在允许模式完整消费及回放，浏览器读取field+report与native同源；全部handler有执行样本>0。
  - QA failure: task28 failure：错geometry/Q/Aref/工况、缺原场或坏hash、伪complete fixture、超域插值；拒绝且旧有效map保持，科学状态不升格。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 28 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 cfd integration handlers+native map tests+真实浏览器job流程；three-qa -Task 28。
  - Evidence: <E>/task-28/happy/ 与 <E>/task-28/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(cfd): connect studio results to dynamics replay

- [ ] 29. 接入DeepSeek有限验证与证据工作流
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/workbench_service/assessments.py；tools/mcp_lab/prompts/three-verifier.langgpt.md；tests/workbench_service/test_assessments.py（NEW）。
  - What to do / Must NOT do: LangGPT角色模板内显式纳入本机新Flash六条范围/复查/停止约束和代码审查句，保留必要思考；模型只提案例/调用确定性检查/读取有界artifact/提交assessment。当前Flash high，requested/effective/alias/输入输出hash/工具调用/退出原因入回执；一个有限批次，不开启定时器；生成者不批准自身数据。
  - Closes: GAP-7, GAP-10
  - Parallelization: Wave 5 | Blocked by: 12, 18, 19, 23, 28 | Blocks: 30, 32；共享文件按下述独占表串行。
  - References: docs/MODEL_ROUTING.md；tools/mcp_lab/model_routes.py；live_receipt.py；oracles.py；用户新提示词备份记录；task12checkers
  - Acceptance criteria: fixture/live分列；模型文本不能产原场/validated；调用拒绝立即记录不换模型/不盲重试；第三disabled、GLM/Pro不派发。live未获授权/可用性未证保留not_run。
  - QA happy: task29 happy：已获当前调用授权时Flash high针对一份实际包调用适用check并生成带原件引用assessment；离线契约与真实调用回执分别记录。
  - QA failure: task29 failure：伪身份、缺原始计算、诱导直接批准/任意shell、同数据自审、超批次/超token预算或provider拒绝；无自动扩展/换模，status诚实。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 29 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 offline assessment/route tests+一次有界live（若授权缺失则该live验收未完成）；three-qa -Task 29。
  - Evidence: <E>/task-29/happy/ 与 <E>/task-29/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(validation): add bounded DeepSeek evidence review

- [ ] 30. 交付通用HTTP与MCP模型接口
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/workbench_service/mcp_adapter.py；examples/client.py；workbench/contracts/openapi-v1.json；docs/THREE_MODEL_API.md；tests/workbench_service/test_mcp_adapter.py（NEW）。
  - What to do / Must NOT do: 对外开发者交付在UI功能接入后进行；capabilities/schema、geometry/package、submit/get/pause/resume/cancel、artifact chunk、validate/replay、submit_assessment。MCP与HTTP调用同应用命令和存储，工具列表不含shell；文档包含鉴权、幂等/错误、源/身份、预算和blocked示例，供应商凭据不进工程记录。
  - Closes: GAP-7
  - Parallelization: Wave 5 | Blocked by: 11, 18, 23, 28, 29 | Blocks: 31, 33；共享文件按下述独占表串行。
  - References: tools/mcp_lab/service_api.py:49-93；transport.py；client.py；task5schema；task29prompt
  - Acceptance criteria: 两通道同request得到同job/artifact/错误；不因不同模型绕过证据/授权门；第三模型只是reserved扩展位置，不启用。
  - QA happy: task30 happy：独立示例客户端与真实MCP client完成capabilities→submit→observe→artifact→validate→assessment，核同job和原件hash。
  - QA failure: task30 failure：坏token/Origin/path、重复冲突请求、未知schema/模型、禁止命令、超chunk/数据注入；拒绝无副作用，不日志输出凭据。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 30 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 真实HTTP+MCP transcript与负例；three-qa -Task 30。
  - Evidence: <E>/task-30/happy/ 与 <E>/task-30/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | feat(api): expose provider-neutral verification interface

- [ ] 31. 完成逐行Qt功能对照和回归闭环
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：workbench/contracts/qt-parity-v1.json；tests/three_parity/（NEW）；直接缺失行为的最小补丁。
  - What to do / Must NOT do: 对task2每一QTP行通过Qt/原生基准→Three→HTTP/MCP同输入复核，逐行链接真实QA，包含所有拒绝域。不能把尚未实现行改成out-of-scope；遗漏补回负责模块后定向重验。
  - Closes: GAP-1, GAP-2, GAP-7, GAP-9
  - Parallelization: Wave 6 | Blocked by: 14, 15, 16, 17, 18, 22, 23, 28, 30 | Blocks: 32, 34, 35, 36；共享文件按下述独占表串行。
  - References: task2matrix；src/desktop.cpp；src/vehicle_scene.hpp；src/model_studio.cpp；src/paired_window.cpp；task6harness
  - Acceptance criteria: 每行有实现位置/测试/当前候选证据和精确适用状态；新增六分量消费者与旧Qt边界单独列明；未运行/blocked行不得打勾。
  - QA happy: task31 happy：运行完整QTP corpus，diff所有适用native数值与Three展示/导出、API状态；证据索引无空链。
  - QA failure: task31 failure：删除一入口/改一单位/旧截图/旧hash/零样本，矩阵验收失败；unsupported组合拒绝才算该拒绝行完成。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 31 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW parity corpus+实际Qt/Three操作/协议回执；three-qa -Task 31。
  - Evidence: <E>/task-31/happy/ 与 <E>/task-31/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | test(parity): verify complete Qt feature migration

- [ ] 32. 汇总数值、实测和科学阻塞证据
  - Recommended task executor category: writing — 边界明确的规格/登记增量；仍需真实依据。
  - 写入归属：docs/evidence/EVD-033.md；docs/evidence/status-change-drafts/three-qt-full.md（NEW）；不直接改ACC状态列。
  - What to do / Must NOT do: 分别汇总算法/单位/能量/收敛/复现、CFD与授权实测证据；冻结候选、输入尺度和许可，逐项报告门与未满足原因。独立holdout/不确定度、DES-036批准、真实车数据缺失继续blocked；两道DS同族/第三disabled说明，不把计划审核充当科学审核。
  - Closes: GAP-9, GAP-10, GAP-11
  - Parallelization: Wave 6 | Blocked by: 12, 24, 26, 27, 28, 29, 31 | Blocks: 35, 36；共享文件按下述独占表串行。
  - References: PRD §7.1；ACCEPTANCE_CONDITIONS.md §4；docs/BASELINE_PARAMETERS.md；task12/21/26/28/29原件
  - Acceptance criteria: 每个精度结论可回到适用原件和冻结门；无证据只能pending/blocked/unvalidated；状态草案由有权角色处理，本任务不批准自身战略。
  - QA happy: task32 happy：证据索引逐项重算hash/指标，校验源/标定/holdout隔离与表述范围；已有真实结果如实给pass/fail。
  - QA failure: task32 failure：同数据既标定又验证、异车外推、两DS冒三家族、换近零尺度、历史pass套新hash，校验拒绝。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 32 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 task6 evidence checker真实读取原件；缺科学参照时软件可出诚实台账，但科学目标不完成。
  - Evidence: <E>/task-32/happy/ 与 <E>/task-32/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | docs(evidence): report validated scope and scientific blockers

- [ ] 33. 交付可复现构建、启动和CI
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：tools/build-three.ps1；tools/run-three.ps1；tests/three_package_test.ps1（NEW）；workbench/package.json；.github/workflows/windows-build.yml；docs/ENVIRONMENT.md。
  - What to do / Must NOT do: 在已登记参考工具上构建native service+Three，固定依赖锁和解释器；一键启动本地服务/浏览器，端口冲突与退出清理只作用自有进程。干净解压目录可运行，Qt对照保留；CI覆盖C++/TS/Python/API，真实GUI与live CFD有明确专用机门，不拿无桌面skip作PASS。
  - Closes: GAP-7, GAP-9
  - Parallelization: Wave 6 | Blocked by: 9, 11, 13, 23, 30 | Blocks: 34, 35, 36；共享文件按下述独占表串行。
  - References: tools/build.ps1；tools/run.ps1；CMakePresets.json；workbench/package.json；.github/workflows/windows-build.yml；ENVIRONMENT.md
  - Acceptance criteria: rtk powershell.exe -NoProfile -File tools/build-three.ps1退出0；干净目录run-three启动可用，无个人PATH/agent库依赖；只保留规范产物路径及manifest。
  - QA happy: task33 happy：全新任务包目录npm ci --ignore-scripts→build→固定服务启动→真实浏览器run/export→正常退出，记录工具/产物/端口/PID。
  - QA failure: task33 failure：缺DLL/Python/错误Node版本/占用端口/错误V:归属；明确诊断，不杀他人进程/回退模拟实现/下载latest。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 33 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW packaging integration+CI触发配置检查+本机干净目录实测；three-qa -Task 33。
  - Evidence: <E>/task-33/happy/ 与 <E>/task-33/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | build(three): add reproducible native-backed package

- [ ] 34. 完成真实浏览器端到端和故障验收
  - Recommended task executor category: visual-engineering — 用户界面行为和视觉验收必须共同完成。
  - 写入归属：workbench/tests/browser-e2e.mjs（NEW）；直接发现缺陷的对应模块最小修复。
  - What to do / Must NOT do: 真实交互覆盖配置→运行→解释→A/B→Studio→字段→CFD状态/实包→池→导出→刷新/重启→HTTP/MCP；1920和1366宽、100/150/200%缩放、键盘、长中文和错误诊断。记录视觉/数据/API证据；断线/崩溃后同prefix验证，非DOM静态截图冒充流程。
  - Closes: GAP-2, GAP-8, GAP-9
  - Parallelization: Wave 6 | Blocked by: 24, 31, 33 | Blocks: 35, 36；共享文件按下述独占表串行。
  - References: task31matrix；task24metrics；task33package；workbench/tests/http-check.mjs
  - Acceptance criteria: 实际候选每条关键链能走通，按钮不空转，无阻塞控制台/网络错误；所有已ACK数据与下载内容匹配；截图可看清状态/图例/HUD。
  - QA happy: task34 happy：完整一条燃油extended、EV支持模式、dynamic单车与Studio/CFD实际包操作，下载重放、刷新恢复、MCP检索同run。
  - QA failure: task34 failure：服务kill/存储错误/无效字段包/超预算/输入冲突，在真实界面显示原因、partial留存、不假成功；renderer上下文丢失恢复不改native记录。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 34 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 真实浏览器技能/已登记CDP runner，截图+操作日志+原始API/文件双证据；three-qa -Task 34。
  - Evidence: <E>/task-34/happy/ 与 <E>/task-34/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | test(three): verify real browser workflows

- [ ] 35. 交付功能地图、未完成清单和操作文档
  - Recommended task executor category: writing — 边界明确的规格/登记增量；仍需真实依据。
  - 写入归属：docs/THREE_WORKBENCH.md；docs/THREE_MODEL_API.md；workbench/public/project-map.html（NEW）；README.md相关入口。
  - What to do / Must NOT do: 生成本候选功能/未实现/未运行/科学阻塞可视化地图，链接每行QTP与证据；构建启动路径、模型/mesh来源、旧记录迁移、失败恢复、有限调用LangGPT示例。开源/教育同可信门；不写虚假已验证/无阻塞，不自动发布站点。
  - Closes: GAP-2, GAP-6, GAP-7, GAP-9, GAP-10
  - Parallelization: Wave 6 | Blocked by: 31, 32, 33, 34 | Blocks: 36；共享文件按下述独占表串行。
  - References: task2matrix；task32EVD；task33build/run；docs/MODEL_ROUTING.md；docs/EXTERIOR_DESIGN_IP.md
  - Acceptance criteria: 地图状态来自版本化manifest而非手工全绿；所有文档命令在干净包验证；数据许可/原始参照/两DS同族等限制可见。
  - QA happy: task35 happy：浏览器打开地图逐类筛选、点证据/启动/API示例，核版本与当前候选一致；新使用者可按文档一键启动。
  - QA failure: task35 failure：引用不存在原件、陈旧hash、把blocked改pass、删科学限制，文档一致性检查失败。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 35 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 NEW docs/manifest link checker+真实HTML查看；three-qa -Task 35。
  - Evidence: <E>/task-35/happy/ 与 <E>/task-35/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | docs(three): publish local feature and evidence map

- [ ] 36. 冻结集成候选并准备最终验证包
  - Recommended task executor category: unspecified-high — 明确模块边界内实现并验证。
  - 写入归属：仅本计划范围变更；.omo/evidence/three-qt-full/<attempt>/final/；docs/experiments/THREE_QT_MIGRATION.md（NEW）。
  - What to do / Must NOT do: 按依赖集成原子提交，核差异范围和未归属renderer保全；固定源码/二进制/lock/profile/数据证据清单，运行受影响全套与format-check，核自有进程/端口/临时资源清理。未完成依赖不得用报告替代；此任务准备审查对象，不自批/自动推送main。
  - Closes: GAP-9, GAP-12
  - Parallelization: Wave 6 | Blocked by: 31, 32, 33, 34, 35 | Blocks: F1–F4；共享文件按下述独占表串行。
  - References: AGENTS §2.1/5；docs/AGENT_AUTOREVIEW.md；tools/build.ps1；task31–35证据
  - Acceptance criteria: 当前候选所有必须软件检查通过；完整度计数基于实际任务，历史失败保留；无自有活动泄漏；科学blockers清楚，不声称完成它们。
  - QA happy: task36 happy：真实C++全套/format、npm build/test、固定Python/HTTP/MCP、当前包场景与证据hash检查，生成最终manifest。
  - QA failure: task36 failure：旧build/新增dirty/缺任务证据/漏清理/静默skip，拒绝handoff完成；不扩大测试到无关环境或改门。
  - Tool / invocation: rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task 36 -Case happy -Context <E>/execution-context.json；再以 -Case failure 运行。 three-qa -Task 36调用实际检查清单；F1–F4据该冻结候选独立验收。
  - Evidence: <E>/task-36/happy/ 与 <E>/task-36/failure/；receipt.json + 原始断言/日志/数据，UI另附截图。
  - Commit: Y | chore(three): freeze verified migration candidate

## Final verification wave
> 全部实现任务的实际依赖已完成后并行启动，四项均需APPROVE。软件可验收与科学阻塞分别给结论；不能把未运行的必需真实链视为已完成。若有缺陷，落回对应任务最小修复并定向复验，不新增无依据范围。

- [ ] F1. 计划与功能矩阵合规审计
  - Recommended task executor category: unspecified-high
  - 独立读取完整计划、task31 QTP逐行证据、当前源码/实际diff/status（含未跟踪）；核对8个IS/12个GAP与36任务交付，不接受摘要替代原件。
  - QA: 运行task31和task36证据完整性/身份检查；抽取每个功能域至少一条真实行为，删除一条必需证据的副本应使audit失败。Evidence: <E>/final/F1/；缺行或stale hash则REQUEST_CHANGES。
- [ ] F2. 代码、物理与数据完整性复核
  - Recommended task executor category: unspecified-high
  - simulation-reviewer / DeepSeek V4 Flash high，遵循新提示词；只读本次实际diff与直接调用链，核SI/frame/唯一施力、公共步原子性、存储ACK、资源和取消。不能由实现者自审关闭。
  - QA: 对发现的具体缺陷做一次针对性复现，引用现有任务命令/原始输出；有证据的问题阻塞，风格偏好/假想风险只notes。Evidence: <E>/final/F2/，记录requested/effective及同族限制。
- [ ] F3. 真实使用与交付验收
  - Recommended task executor category: visual-engineering
  - QA执行者按task33/34启动当前干净包，真实浏览器操作全部关键链并核下载、native状态、截图；复跑task24适用性能，不能用mock/DOM快照冒充用户行为。
  - QA: happy执行task34全链；failure真实断线/坏包/partial恢复。Evidence: <E>/final/F3/，每条行为同时有表面证据与数据断言。未批准测量方法/不满足性能逐项列明，不修改阈值。
- [ ] F4. 理想状态与科学声明边界审计
  - Recommended task executor category: unspecified-high
  - twin-validation-pm / DeepSeek V4 Flash high逐个IS行检查下表证明；核真实CFD链、来源/授权/holdout/不确定度/冻结门、历史隔离和第三disabled。F2/F4彼此同族，明确未经三家族独立复核。
  - QA: 运行task32/35证据检查与实际功能地图；插入异车数据/伪通过副本应拒绝。Evidence: <E>/final/F4/；不可达的IS回到具体任务，不能只在总结留note。

## Commit strategy
- 本轮仅正式计划和复核材料，**不实现、不commit/push**。用户后续明确ulw-execute才启动任务；公开发布、main合并和外部环境更改按实际授权处理。
- 实施每个Y任务按表内行为原子提交，包含直接测试/相关文档；stage指定路径，不使用git add .混入既有renderer差异/秘密/原始大数据。多个共享文件改动由同一集成者按依赖提交。
- 根计划与证据位于.omo（当前被忽略），不能假定远端能看到。后续若需远端执行，显式交付计划副本/任务卡和SHA256，纳入授权分支；本轮没有该发布动作。
- 提交信息沿仓内样式调整；失败/历史证据不回写为通过。最终只有当前候选通过适用检查和F1–F4才可声明实施交付；科学blocked保持单列，禁止写成所有目标已科学完成。

## Success criteria
| IS | Delivering todo(s) | Proving QA scenario | Evidence |
|---|---|---|---|
| IS-1 | 2,4,9,13–18,22,23,31 | 完整QTP逐行Qt→native→Three行为+拒绝；保留旧Three能力 | <E>/task-31/；final/F1,F3 |
| IS-2 | 4,12,15,27,32 | 原生力/作用点/能量解释、独立解析/收敛、六分量单施力 | <E>/task-12/；task-15/；task-27/ |
| IS-3 | 3,7,8,16–18 | 同geometry/assembly、仅颜色差异、同输入A/B输出一致；720度同源机构 | <E>/task-16/；task-17/；task-18/ |
| IS-4 | 3,7,19–21,25–28 | source→surface→volume→真实job→map→consumer→replay身份链与错配拒绝 | <E>/task-19/；task-26/；task-28/ |
| IS-5 | 5,11,12,29,30 | 同业务HTTP/MCP真实客户端、有限DS工具回执、伪assessment拒绝 | <E>/task-29/；task-30/ |
| IS-6 | 5,9–11,13,18,23,34 | ACK边界崩溃/磁盘故障、刷新重连、完整与partial下载/父链 | <E>/task-10/；task-23/；task-34/ |
| IS-7 | 1,6,24,31,33,34 | 干净包一键启动、实际浏览器全链、三次性能和600s native | <E>/task-24/；task-33/；task-34/ |
| IS-8 | 12,21,25,26,28,32,35 | 缺门/缺参照保持blocked；地图与原件一致；历史/fixture拒晋升 | <E>/task-32/；task-35/；final/F4 |

12个GAP均由任务Closes字段覆盖。task32/35完成的是诚实证据/状态交付；不会关闭缺授权实测、holdout、不确定度或尚未通过的CFD科学目标。task25/26/28需要的真实运行没完成时，整体实施仍部分完成，不能凭blocked路径测试判全计划完成。

本计划源基线为a45937eae46e7c8c9054c7ca6fe42c906eabf667，已知renderer未提交增量保留。五路研究与Metis核验见同名draft；计划复核结果单独写draft/复核记录并绑定本文件SHA256，避免把review文字写回计划造成hash自变。
