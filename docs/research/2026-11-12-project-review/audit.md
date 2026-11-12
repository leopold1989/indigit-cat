# 三轮架构、文档、公式与运行时审计

基线与执行限制见 [总览](README.md)。以下本地链接相对本报告目录；行号均指基线提交。后续代码变化时，应在 GitHub 用该提交的 permalink 复核，不把旧行号当最新结论。P1=优先修复的主要流程问题；P2=局部缺陷或明确模型缺口；P3=低优先级说明/数值边界风险。严重度不是科学验收等级。

## 现状架构

```mermaid
flowchart TB
  QT["Qt 桌面 / SimulationSession"] --> APP["C++ 应用与模型核心"]
  CLI["CLI / 批处理"] --> APP
  UI["Three.js 默认 native 客户端"] --> NODE["Node 静态资源与 HTTP 代理"]
  NODE --> PY["Python application / registry / 持久记录"]
  PY --> WORKER["C++ workbench worker / WorkbenchSession"]
  WORKER --> APP
  LEGACY["?client=legacy"] --> TS["TS Worker 理想 AWD 演示"]
  LEGACY --> REF["Python 独立复算"]
  PROTO["PrototypeInteractiveSession"] --> MECH["组件悬架机械积分"]
  PROTO --> ET["电池 / 热端点耦合"]
  APP --> MOD["legacy / extended / dynamic 等模型"]
```

图表达源码职责，不表示所有路径互通或已验收。原型会话不是默认原生工作台全部能力的同义词。Qt、workbench、prototype 的生命周期层需要分别解释；共享部分物理核心不等于共享所有暂停/重置/持久化语义。

建议保留清晰分层：求解器拥有物理状态和域检查；应用层拥有实验身份和命令事务；持久层拥有字节、哈希及确认边界；UI只投影已确认结果。旧 TS 演示继续单独标模型身份。没有证据支持立即把所有模型塞进一个通用框架。

## 第一轮：文档与架构一致性

| ID / 级别 | 静态证据 | 影响与最小建议 |
|---|---|---|
| AD-01 / P1 | [THREE_WORKBENCH](../../THREE_WORKBENCH.md) L9–18、[start.ps1](../../../workbench/start.ps1) L7–9构建前端并启动Node，未启动或配置原生服务；[main.ts](../../../workbench/src/main.ts) L564–571默认native；[server.mjs](../../../workbench/server.mjs) L13,29缺少WORKBENCH_SERVICE_SESSION返回503 | 干净环境按指南无法闭合默认启动链。分别列出原生服务/注册表/存储/会话描述符步骤和legacy入口。不是“项目没有可启动链”：浏览器QA已装配服务。 |
| AD-02 / P2 | THREE_WORKBENCH L3,31–34,46仍描述Web Worker、0.01s RK4、601对样本与generic-awd；main.ts L490–495读取原生模板/schema；[workbench_session.hpp](../../../include/vehicle/workbench_session.hpp) L12–14有不同模型 | 文档将旧模型说明套到根路径。顶部明确默认native与legacy的积分器、配置和验证边界，链接REQ-060；未证明运行时模型混用。 |
| AD-03 / P2 | THREE_WORKBENCH L38称仅页面内存12条；main.ts L296,490为Python持久记录+localStorage引用；[application.py](../../../tools/workbench_service/application.py) L480–501落盘与ACK | 分别说明刷新、断线、服务重启、reset后的数据所有者和恢复路径。不能以源码路径推定崩溃恢复通过。 |
| AD-04 / P2 | [CODE_INDEX](../../CODE_INDEX.md) L7自称唯一入口，应用表L129–180及服务表L375–384没有prototype/native-service主链；[CMakeLists](../../../CMakeLists.txt) L106–116,134–135已有相应目标 | 补齐prototype、workbench session、worker、Python服务、Node代理、native-client及相关测试导航。历史索引本身没错，继续作为唯一现行入口才有缺口。 |
| AD-05 / P2 | [ARCHITECTURE](../../ARCHITECTURE.md) L54–67,95主要解释Qt/CLI；[desktop.cpp](../../../src/desktop.cpp) L127–135自有实验线程，workbench_session.hpp L103–127单所有者会话；[DES-057](../../design/DES-057.md) L8–9定义Python运行状态 | 增加生命周期对照表：谁拥有状态、线程、命令确认、记录、关停。先解释边界，不为消除名称重复而重构。 |
| AD-06 / P2 | [SPEC003](../../../specs/003-physics-first-workbench/spec.md) L7与[tasks](../../../specs/003-physics-first-workbench/tasks.md) L5保留未开始；[REQ-059](../../requirements/REQ-059.md) L3已覆盖旧Qt-only迁移范围且要求保留历史状态 | 添加后继授权交叉引用及仍适用任务。不要直接勾完003，也不要把迁移视为科学门关闭。 |
| AD-07 / P3 | THREE_WORKBENCH L20–24推荐npm run check；[package.json](../../../workbench/package.json) L11–12仅选tests/*.test.ts | 说明命令覆盖范围，链接中央QA。第三轮确认[three_qa.py](../../../tools/three_qa.py) L1349–1364,1397–1416另覆盖服务/.mjs/浏览器；不能说这些测试全都漏掉。 |
| AD-08 / P2 | [README](../../../README.md) L3及[文档索引](../../README.md) L3导向[CURRENT_STATUS](../../CURRENT_STATUS.md) L5–13，主要是10月29日记录；NEXT_STEPS又已标历史 | 现行接手链没有新增服务/原型/Three.js增量入口。由状态文档所有者增加按提交绑定的导航，不更改历史结果。 |

正确后继入口：[REQ-060](../../requirements/REQ-060.md) L38明确legacy路径，L58保留迁移未验收状态；[协同任务入口](../../../codex/tasks/copilot-three-qt-20261103/README.md)及[TASKS](../../../codex/tasks/copilot-three-qt-20261103/TASKS.md)记录受控QA。它们不能替代普通用户启动说明。[Windows workflow](../../../.github/workflows/windows-build.yml) L28–34主要调用setup/build/CTest，不能由此推定本轮Node/browser检查已执行。

## 第二轮：运行时与数据保护

以下均未动态复现；“确定性高”指源码控制流充分，不代表有运行日志。

### RT-01 / P1：终态封包失败未持久化故障

[application.py](../../../tools/workbench_service/application.py) L553–571先设completed/cancelled，调用_close_worker；L536–551清active并保存，之后才seal/export_partial。若这里磁盘满、权限变化或校验失败，L795–797因active为空直接返回；自动循环L831–834也走此路径。作业可能无错误地保留终态，但缺少公共package。前面的finalize_before_close可能已保存其他原生导出，不能夸大为全部数据丢失。

建议：把“机械运行结束”与“录制封包成功”分开；封包异常按runId持久诊断，不依赖仍存在的worker。后续在封包发布前注入OSError，检查state/error/recordingStatus/artifacts和重启后的观察结果。

### RT-02 / P1：提交响应丢失留下当前客户端无法找回的运行

[main.ts](../../../workbench/src/main.ts) L509临时生成幂等键，仅收到POST结果后保存runId。服务已持久创建但响应丢失时，浏览器没有保留键；再次提交生成新键。application.py L826–830会将旧作业启动到ready并占单原生槽。服务端的幂等表存在，缺的是客户端重连对账。

建议：发送前持久化带配置hash的提交意图，允许用原键查回同一运行；明确列举/回收所属运行。后续模拟提交已入库但响应被丢弃，核查旧ready、新queued及用户是否能恢复控制。

### RT-03 / P1：reset回执丢失后只读刷新不能完成恢复

[native-client.ts](../../../workbench/src/native-client.ts) L412–419的intent仅局部存在；L442–444要求匹配reset确认才能跨generation。[run-controls.ts](../../../workbench/src/ui/run-controls.ts) L70–81只读刷新没有confirmation。服务器已重置但回执丢失时，这道正确的保护会拒绝新generation。

建议：保存原reset意图与父边界，提供明确的幂等重试/回执对账协议。**不能删除generation防线，也不能让任意历史GET授权reset。** 后续对提交成功/响应丢失、页面刷新、断线重连逐项故障注入。

### RT-04 / P2：bfcache恢复可能返回已销毁页面

main.ts L558在pagehide无条件disposed并销毁renderer/控件，没有pageshow恢复路径。若浏览器实际将页面置入往返缓存，后退恢复时模块不会重跑。是否命中该缓存依赖浏览器条件，须以pageshow.persisted确认。

建议：区分进入缓存的暂停与真正退出，恢复时重建/恢复必要资源。未来仅用Vessel完成前进/后退场景，记录canvas、轮询及控件状态；本轮未启动浏览器。

### RT-05 / P2：旧校验接口的HTTP期限短于计算期限

[server.mjs](../../../workbench/server.mjs) L65给Python复算60s，L109全局socket inactivity timeout=15s；/api/validate未像export路由延长期限。合法复算若16–59s无HTTP活动，将先断连接；main.ts L165会quarantine，子进程可能继续。

建议：为该路由对齐有界请求/子进程期限，并取消失去消费者的计算。后续用约20s的确定性替身检查连接与子进程结局。范围限legacy复算路径，不能扩大为全部原生请求超时。

### RT-06 / P2：并发同目标导出共享固定暂存文件

[prototype_recording.cpp](../../../src/prototype_recording.cpp) L167–173先检查不存在，再以trunc打开固定.partial；两个进程可同时通过检查。L206–211清理可能删除另一写者暂存/发布文件。[prototype_import.cpp](../../../adapters/prototype/prototype_import.cpp) L355–363已存在独占ScratchDirectory与hard-link发布思路。

建议：使用独占暂存与不覆盖发布，明确CSV/manifest成对完成标志；仅清理当前事务拥有的文件。后续两个进程在检查后同步放行，核验最终hash和失败方清理。不能仅用进程内互斥解决跨进程竞争。

## 第二轮：物理和数学

### PH-01 / P2：端点电热耦合是已声明的精度限制

[prototype_application.cpp](../../../src/prototype_application.cpp) L93机械内部积分，L103–121取endpoint DC功率乘公共步时长，L129–137类似提交热源。L136已明确unvalidated；[DES-062](../../design/DES-062.md) L184,229–233则是未来同stage联合积分设计，不能把尚未落地的设计当当前承诺。

纸面反例：若合法区间内P(t)=P0+kt，真积分P0h+kh²/2，端点矩形P0h+kh²，差kh²/2。机械内部更细不能自动消除公共步能量误差，端点合法也不证明中间始终在功率域。该推导未用工程代码计算。

建议后续按现有设计统一stage，或明确限常功率模型。验证应包含变化功率解析解、公共步h/h2/h4及区间越域，不只看能量账本闭合。[prototype_session_tests](../../../tests/prototype_session_tests.cpp) L282–314,353–354当前样例不能覆盖这一反例。

### PH-02 / P2：mechanicalBrakeJ无法区分转换损失与摩擦制动

[prototype_electrical.cpp](../../../src/prototype_electrical.cpp) L334–337用机械吸收请求减DC回收；[头文件](../../../include/vehicle/prototype_electrical.hpp) L87–88确实是不同端口。纸面例：轮端1000W，转换损失100W，DC900W，全由发电制动承担，摩擦制动应为0；该字段却相当于100W。

第三轮追踪确认生产commit L361只取inventory，热源也不读取mechanicalBrakeJ；**不能称已多施加制动力或重复发热**。应补齐实际机械再生功、转换损失和摩擦余量的语义。后续用有损再生案例核对每项所有者，不能只测机械/DC同功率样例。

### PH-03 / P2：fixture查询速度与动压速度未绑定

[prototype_aero.cpp](../../../src/prototype_aero.cpp) L192–200仅验证querySpeedMps域，L308–314另用speedMps计算q=ρv²/2。L273–310没有一致性约束，运动学仅检查有限性。哈希同时封印两个字段不保证其物理一致。

纸面反例：域[0,20]m/s、querySpeed=20，但speed=200并重算合法fixture seal，域检查不拦截，动压放大100倍。建议采用唯一明确的相对气流速度来源或验证三者关系。后续测试“查询域内/缩放域外”及与velocityAtQ−wind矛盾的输入。[prototype_aero.hpp](../../../include/vehicle/prototype_aero.hpp) L8–10,101–103限制为assumed fixture，本轮没有证明真实CFD准入受影响。

### PH-04 / P3：热解析解的小步消减风险

[prototype_thermal.cpp](../../../src/prototype_thermal.cpp) L174–175,192–197使用exp(−Hh/C)、1−exp以及接近量相减。入口L149–151要求有限正h，但没有可表示增量限制。初温等于环境且Q>0时应有ΔT≈Qh/C；指数舍入到1可能丢失温升、将Qh归环境，closure仍接近0。

建议用−expm1(−Hh/C)等稳定形式并分别验证储热和环境项的渐近量；温度增量无法表示时应诊断。此项**尚未实测，也不证明常用步长存在显著误差**。不能仅因闭合量为零宣布热积分正确。

## 第三轮：反证、降级与确认

| 初步判断 | 反查结果 | 最终处理 |
|---|---|---|
| npm默认测试遗漏新服务测试 | three_qa.py已有额外.mjs、Python与浏览器入口；有历史执行记录 | AD-07降P3，仅说默认命令范围不清 |
| 默认原生链无法启动 | QA脚本可正确启动；普通指南/start.ps1缺前置 | AD-01限启动文档闭环 |
| 新旧模型已混用 | 原生客户端/legacy分支和身份隔离存在 | AD-02降P2，限文档适用性 |
| 再生字段导致重复制动/发热 | 未发现生产机械/热消费者 | 撤回施力/发热断言，保留PH-02接口问题 |
| 电热耦合偷偷宣称高阶准确 | 源码已注明端点耦合unvalidated，DES-062明确是未来语义 | PH-01记已知限制/设计差距 |
| 气动封印能防止速度矛盾 | 封印只保证对应字节，两速度没有物理约束 | 确认PH-03，但限fixture |
| 小步风险会使所有热结果错误 | 极限可由公开接口进入，常用参数尚未测 | PH-04降为边界风险 |
| 历史README/ENVIRONMENT日期旧即错误 | 页面有日期/提交范围 | 不列错误，不更新历史验收数字 |
| TS无滑移轮惯量牵引预算仍错 | model.ts L71–84已有有效质量/牵引区分与相关测试源码 | 不重复报告旧问题 |
| Qt退出必然悬空 | desktop.cpp L1960附近有timer/控件/session销毁次序保护 | 无足够证据，不列Qt缺陷 |

抽查未见上述特定关系的符号/单位问题：[extended.cpp](../../../src/extended.cpp) L413–417,530–541的转矩份额与加权轴速功共轭；[rwd.cpp](../../../src/rwd.cpp) L89–116的正/反传动效率方向；[fuel.cpp](../../../src/fuel.cpp) L230–245的附件边界和kg/J×W=kg/s；[component_suspension.cpp](../../../src/component_suspension.cpp) L1786–1832,2212–2242的接触力偶/功端口/矩阵残差；候选私有推进后公开提交的路径。**这是局部静态结论，不是全部公式正确证明。**

## 后续实施顺序

1. 修RT-01/02/03与AD-01：保证用户能启动、找回运行并识别真正保存成功。分别建立故障注入测试，不同时改物理公式。
2. 修PH-03及RT-06；PH-02先定端口语义再修改接口。保留现有错误提示、身份与数据保护。
3. 按DES-062后继需求处理PH-01，明确数据与积分误差预算；PH-04补数值边界用例。
4. 更新索引/状态导航和模型合同；再实施交互建议。
5. 进行外部数据准入和独立验证。不得将本报告、历史测试或多模型一致自动升级为科学通过。

未覆盖证明：全部平台运行、GPU模型训练、长期内存泄漏、所有网络攻击面、每条CLI参数组合、全量第三方许可、所有轮胎/电机数据真实性。本轮未发现不等于这些方面已安全或正确。
