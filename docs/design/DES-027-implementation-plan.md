# 实测二维烟流 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付可用用户已下载数据运行的离线二维平均流场烟流演示。

**Architecture:** 固定 DAT → 带掩码的 JSON → 纯 JS 采样/RK2 → Canvas；额外标准库包装器输出自包含 HTML。与 Qt/车辆求解隔离。

**Tech Stack:** Python 3.12.6 标准库，Node 24 标准模块，普通浏览器 Canvas，无包依赖。

**Spec:** [DES-027](DES-027.md)、[REQ-032](../requirements/REQ-032.md)。用户授权自主选择并执行，不等待逐项计划确认。

## Global Constraints

- 所有制品 `scientificState="unvalidated"`、`map_eligible=false`、`frame="source_xz"`；源数据 provenance 为 `measured`。
- 仅固定 FASTBACK_Y=0 DAT，SHA256 `25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc`；真实数据及派生包不提交。
- 无联网、上传、CDN、新包、CFD 求解、Qt 接入、载荷或状态列改动；只在隔离分支工作。
- 无效掩码不得补值或穿越；二维平均场不是三维/瞬态 CFD；同族复查不得称独立验收。
- 迭代中定向测试，任务收口相关套件一次；每任务 commit + 控制者 push/核验。一个实现者写代码。

## Review Focus

- DAT 坐标次序不等于平面内数组次序：重排 x-fast 并用不对称夹具验证（Task 1）。
- 把静止/逆流误作缺失：仅 -9999 sentinel 掩码，保留合法零/负 u（Task 1/2）。
- 非均匀网格/斜穿无效单元：四角+线段检查，实际 elapsed、128 步上限（Task 2）。
- 恶意 JSON/脚本结束字符串/极端大小：严格读取界限、转义、有限数组、失败清空（Task 2）。
- 异步换文件/后台恢复导致旧帧/突跳：载入代次、暂停时钟、帧 dt cap（Task 2）。

### Task 1: 固定 DAT 适配器

**Files:** Create `tools/cfd/mean_flow.py`, `tools/cfd/tests/test_mean_flow.py`, `tools/cfd/mean-flow.md`。

**Interfaces:** `parse_dat(text: str) -> dict` 产生 DES-027 的 x/z/u/w/valid 网格与 y_m；`extract(input_path: Path, output_dir: Path) -> Path` 严格固定 hash 并返回 flow.json 路径。常量 `SOURCE` 保存 DES-027 固定 source 元数据。CLI/包格式完全遵循 DES-027；解析内部小夹具不得成为任意源 CLI 准入后门。

- [x] Step 1: 先写 `test_reorders_grid_and_preserves_zero_reverse_mask`；自写 3×2 x/z 非对称 fixture，坐标源顺序反转，断言 x/z 升序、x-fast u 中正/零/负字面值和 false/null 掩码。写坏 header、重复/缺坐标、NaN/Inf、partial sentinel、长度/点数限制反例；写错误 hash CLI 不创建输出、已有输出不变反例。
- [x] Step 2: 用 `C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -p test_mean_flow.py -v` 取得因缺功能失败的 RED；在报告记录命令/关键输出。
- [x] Step 3: 实现有界解析、固定身份与 JSON 独占输出、COMPLETE 最后写；parse_dat 明确拒绝 malformed，CLI 失败 exit 2、成功 exit 0。不改 S1 提取器。
- [x] Step 4: GREEN 后运行 `C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -q`；实际固定 DAT 导出到 `external-cfd/verification-req032/task1/first` 和 `repeat`，核验 435×265、46182/69093 mask、零/逆流保留和字节一致，写入报告。不要重复跑全套。
- [x] Step 5: 写使用说明/限制，`git diff --check`，只暂存这三文件并 commit `feat(cfd): extract pinned two-dimensional mean flow`，完整报告包含 TDD/真实输入/未运行项；控制者复查后立即推送。

### Task 2: 离线烟流可视化与 HTML 包装

**Files:** Create `tools/cfd/smoke_flow.js`, `tools/cfd/smoke_viewer.html`, `tools/cfd/smoke_viewer.js`, `tools/cfd/smoke_preview.py`, `tools/cfd/tests/test_smoke_flow.cjs`, `tools/cfd/tests/test_smoke_preview.py`; update `tools/cfd/mean-flow.md`。

**Interfaces:** consumes Task 1 flow.json。`SmokeFlow.validatePackage(value) -> field`、`sample(field,x,z) -> {u,w}|null`、`advance(field,{x,z},dt) -> {point,elapsed,reason,path}`；path 最多 128 个被接受子步的终点，UI 沿该折线写尾迹，不用帧起终点的弦跨洞。导出 CommonJS + 浏览器 global（无 module file:// CORS）。field 保留已验证网格，可添加 minSpacing/maxSpeed/validCells 缓存；缓存只构建一次。包装器 `bundle(flow_path: Path, output_path: Path) -> Path`，CLI 按 DES-027。

- [x] Step 1: 写 Node node:test 解析场夹具（仅测试中 `assumed`，validator 元数据用登记身份模拟，不作为 measured evidence）；uniform `u=2,w=0`：从 (0.2,0.5) dt=0.1 到 (0.4,0.5)，reverse 对应到 (0,0.5)，stagnation 保持；linear `u=x,w=0` dt=0.1 的 RK2 手算值 0.221 从 x=0.2（单元足够大，单子步）；非均匀网格双线性插值字面结果；任意无效角返回 null、斜穿 mask 停止、域外停止、步预算实际 elapsed、NaN/Inf/坏长度/假状态/source/超大尺寸拒绝。测试 point/elapsed 使用明确浮点容差，仅软件测试。
- [x] Step 2: 包装器先写恶意 `</script>` JSON 字符串不能逸出 data script、输出已有不改、超大/坏 JSON 不创建输出的 unittest；运行定向命令取得 RED。
- [x] Step 3: 实现纯采样/RK2 模块、包装器与 UI；源坐标等比例、不拉伸；800 粒子/32 尾点/128 步 cap、0.05 帧 dt cap、慢放 0.005–0.05，默认 0.02；明确暂停/重置、label/focus/错误和状态、掩码、不上传。`prefers-reduced-motion` 默认暂停；文件读入代次防竞态；失败清空。可拆 UI 的私有 helper，不扩张文件/功能。
- [x] Step 4: 用轻量 DOM/RAF stub 运行真实 UI 脚本，针对载入代次、失败清空、暂停/重置/隐藏页、帧 cap、粒子/尾迹上限断言可观察行为；不做源文本包含断言。纯数值测试与 DOM stub 分开，stub 不是浏览器视觉验收。
- [x] Step 5: 收口运行 `C:/Program Files/nodejs/node.exe --test tools/cfd/tests/test_smoke_flow.cjs`、Python CFD 全集各一次；生成实际 `external-cfd/verification-req032/smoke-fastback.html`；控制者另做真实 Chrome 打开/截图。报告实际版本，不把 Node 24.14.1 称参考24.20.0。
- [x] Step 6: 更新说明含一条复制可运行入口、包许可/不上传警告、Qt未改、源包未独立验真、软件/科学区别；diffcheck、精确暂存、commit `feat(cfd): add offline measured-flow smoke viewer`。记录TDD与全部缺口，控制者任务复查和最终复查后推送。

## 2026-10-22 S2 软件执行记录

两个任务均已实现并执行，不应再次领取。Task 1 `ab58092`；Task 2 `4b0a8a8`；源坐标比例修正 `c940af9`；最终显示/回归补修 `ddc284877c346bd306c48d3763abdfd1e6e09dba`；需求交接 `d4414993214530ff6e64608c73d930c0e97d772f`。各任务及修复检查点已实际 push 到 `codex/cfd-integration-design-20261022` 并通过 `git ls-remote` 核验，不是仅本地提交。main 未合并、未改变，用户原件未上传。

本轮实际工具：Python 3.12.6；Node v24.14.1（不冒充参考清单的历史 24.20.0）；Chrome 155.0.8059.85。没有安装包、插件或求解器。Node/Chrome 是这次工具/可视化的执行环境，不替代 C++/Qt 参考机验收。

| 检查 | 实际结果与版本边界 |
|---|---|
| Task 1 测试与真实输入 | 新增 12 项先 RED 后 GREEN；当时 Python CFD 63/63。固定 DAT 双导出，115275 点逐点核对，46182 无效 / 69093 有效、5142 有效逆流，真实已有输出拒绝；未用数据作独立验证 |
| Task 2 数值/包装/控件 | 初版 Node 20/20、Python CFD 68/68；包含四角掩码、斜穿/曲线、实际 elapsed、128 子步及恶意/超大/异步输入等反例 |
| 源坐标比例修正 | 原先宽高分别限幅在 320px 拉伸；两个反例先失败后通过，Node 22/22。真实 Chrome 的 320px 与强制 4000×1000 画布确认共同缩放，仅余整数像素舍入 |
| 最终补修定向验证 | 已准入输出冲突断言先因 hash 错误失败，再仅测试进程替换 fixture hash，确认异常指向旧目录且全部旧字节不变；标签两例先失败后通过；受影响 Python 文件 12/12、Node 24/24 |
| 控制者最终相关套件 | `C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -q`：68/68，exit 0，1.226s；`node --test tools/cfd/tests/test_smoke_flow.cjs`：24/24，exit 0，202.243ms。使用上方实际 Node 绝对路径；未重复 C++ 无关套件 |
| 最终真实浏览器 | `browser-check.cjs .../smoke-fastback-delivery.html .../browser-delivery`：exit 0 / Chrome 0；生成 9 PNG，实际查看桌面、320px、200% 字号/暗色/绿色盲模拟图。暂停/重置/倍率、实际文件导入/错误清空、减少动态、键盘焦点正常；页面 Runtime 异常 0、HTTP 请求 0。仅证明页面观测，不认证浏览器后台网络 |
| 窄屏与文字修正 | 旧探针 `scrollWidth > innerWidth` 漏掉滚动条宽度；保留失败截图和修正探针记录。交付版使用 clientWidth 核对，320px 为 305/305，无横向滚动条；Z 标题/顶刻度分离，根字号 200% 时 Canvas 标注随之放大 |
| Git / 范围 | 最终代码后 `git diff --check` exit 0，工作树干净；显式暂存工具、测试和文档，没有真实数据、HTML、截图或缓存 |

### 可打开的本地制品

当前直接入口：`external-cfd/verification-req032/smoke-fastback-delivery.html`，2333930 bytes，SHA256 `87b557966df78e595cc35bb1cbfe37e92cf424f23a57b08a2f5e3a9186511a0b`。该文件在本轮隔离工作树 `C:/Users/leiwu/.codex/worktrees/fc92/indigit-cat` 下；双击用浏览器打开。仓库内可复现入口见 [mean-flow 使用说明](../../tools/cfd/mean-flow.md)，也可打开 `tools/cfd/smoke_viewer.html` 后选择本地 flow.json。无需下载游戏、安装浏览器插件或启动服务。

实际数据包 `external-cfd/verification-req032/task1/first/flow.json` 与 `repeat/flow.json` 均为 2305784 bytes，SHA256 `03cae550724dc71b5e49c25043e0a1dc5dc10e68858d1dda01f4e66f71679de0`。原件 SHA256 仍为 DES-027 登记值，完整来源 ZIP 的发布者 MD5 未独立验证。来源许可 CC-BY-NC-4.0，不把本地读取/可视化解释成商业使用许可。

旧版 `smoke-fastback.html`、`smoke-fastback-final.html`、`smoke-fastback-r1.html` 及各自截图/报告保留，未覆盖。真实数据、派生包和截图均在本地忽略目录，不因 push 上传。

### 复查与声明边界

两个任务的 GPT 同族开发复查完成，原窄屏比例 Important 已修复并定向复核通过；整分支复查 [REV-045](../reviews/REV-045.md) 未发现 Critical/Important，四项 Minor 已集中补修，最终定向复核结论以 REV-045 后续记录为准。同族复查不关闭 AGENTS 的两道跨家族最终门，不能写成独立通过。

可见效果是局部源 X/Z 切面内的短烟丝平流，默认 400 粒子、最多 32 个已接受子步尾点；没有三维烟雾密度、瞬态湍流、车壳附近完整流场或车辆受力。保持 `scientificState=unvalidated`、`map_eligible=false`。C++/Qt 构建、CTest、参考 LLVM 格式门、原生风洞、三维 CFD、整车精度、完整 ZIP 验真、OS 大字号及全浏览器/无障碍认证均未由本轮完成。

### 自主判断及代价

1. 先交独立 Python/Canvas 二维实测演示：现有数据和工具能立即形成可见增量；判断若不合用户优先级，代价是 Qt 接入需后续工作。
2. 使用用户无人监督授权，保留定向 TDD、任务收口相关套件与远程检查点：减少确认及重复测试；判断若偏离，用户后续可按文档调整排期。
3. 保留最多 128 个已接受子步端点折线，避免用帧起终点直线跨缺测区：代价是有界额外内存和绘制工作。
4. 四项 Minor 一次补修且仅一次定向复核：提高当前可见交付和防重复领取质量；代价是有限的收尾时间，不再开启第二轮扩张。
5. 对 REV-045 六类未认证行为逐项保留边界：本地软件证据不足以认证来源、敌对存储、全无障碍、法律/科学或 Qt/三维能力；代价是依赖这些保证前仍需额外数据、工具和独立复核。

下一阶段不是重复 REQ-032，而是另立原生应用/三维接入需求，先核实可复现 Qt 构建工具链、数据与原创几何/工况对应关系，并安排异家族最终把关。只有二维平均场时不补造三维速度或瞬态湍流。用户将在仓库文档中审核本轮工程选择；不承诺会话结束后自动续跑，也无法获知账号精确剩余额度。

