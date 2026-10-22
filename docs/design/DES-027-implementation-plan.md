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

- [ ] Step 1: 先写 `test_reorders_grid_and_preserves_zero_reverse_mask`；自写 3×2 x/z 非对称 fixture，坐标源顺序反转，断言 x/z 升序、x-fast u 中正/零/负字面值和 false/null 掩码。写坏 header、重复/缺坐标、NaN/Inf、partial sentinel、长度/点数限制反例；写错误 hash CLI 不创建输出、已有输出不变反例。
- [ ] Step 2: 用 `C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -p test_mean_flow.py -v` 取得因缺功能失败的 RED；在报告记录命令/关键输出。
- [ ] Step 3: 实现有界解析、固定身份与 JSON 独占输出、COMPLETE 最后写；parse_dat 明确拒绝 malformed，CLI 失败 exit 2、成功 exit 0。不改 S1 提取器。
- [ ] Step 4: GREEN 后运行 `C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -q`；实际固定 DAT 导出到 `external-cfd/verification-req032/task1/first` 和 `repeat`，核验 435×265、46182/69093 mask、零/逆流保留和字节一致，写入报告。不要重复跑全套。
- [ ] Step 5: 写使用说明/限制，`git diff --check`，只暂存这三文件并 commit `feat(cfd): extract pinned two-dimensional mean flow`，完整报告包含 TDD/真实输入/未运行项；控制者复查后立即推送。

### Task 2: 离线烟流可视化与 HTML 包装

**Files:** Create `tools/cfd/smoke_flow.js`, `tools/cfd/smoke_viewer.html`, `tools/cfd/smoke_viewer.js`, `tools/cfd/smoke_preview.py`, `tools/cfd/tests/test_smoke_flow.cjs`, `tools/cfd/tests/test_smoke_preview.py`; update `tools/cfd/mean-flow.md`。

**Interfaces:** consumes Task 1 flow.json。`SmokeFlow.validatePackage(value) -> field`、`sample(field,x,z) -> {u,w}|null`、`advance(field,{x,z},dt) -> {point,elapsed,reason,path}`；path 最多 128 个被接受子步的终点，UI 沿该折线写尾迹，不用帧起终点的弦跨洞。导出 CommonJS + 浏览器 global（无 module file:// CORS）。field 保留已验证网格，可添加 minSpacing/maxSpeed/validCells 缓存；缓存只构建一次。包装器 `bundle(flow_path: Path, output_path: Path) -> Path`，CLI 按 DES-027。

- [ ] Step 1: 写 Node node:test 解析场夹具（仅测试中 `assumed`，validator 元数据用登记身份模拟，不作为 measured evidence）；uniform `u=2,w=0`：从 (0.2,0.5) dt=0.1 到 (0.4,0.5)，reverse 对应到 (0,0.5)，stagnation 保持；linear `u=x,w=0` dt=0.1 的 RK2 手算值 0.221 从 x=0.2（单元足够大，单子步）；非均匀网格双线性插值字面结果；任意无效角返回 null、斜穿 mask 停止、域外停止、步预算实际 elapsed、NaN/Inf/坏长度/假状态/source/超大尺寸拒绝。测试 point/elapsed 使用明确浮点容差，仅软件测试。
- [ ] Step 2: 包装器先写恶意 `</script>` JSON 字符串不能逸出 data script、输出已有不改、超大/坏 JSON 不创建输出的 unittest；运行定向命令取得 RED。
- [ ] Step 3: 实现纯采样/RK2 模块、包装器与 UI；源坐标等比例、不拉伸；800 粒子/32 尾点/128 步 cap、0.05 帧 dt cap、慢放 0.005–0.05，默认 0.02；明确暂停/重置、label/focus/错误和状态、掩码、不上传。`prefers-reduced-motion` 默认暂停；文件读入代次防竞态；失败清空。可拆 UI 的私有 helper，不扩张文件/功能。
- [ ] Step 4: 用轻量 DOM/RAF stub 运行真实 UI 脚本，针对载入代次、失败清空、暂停/重置/隐藏页、帧 cap、粒子/尾迹上限断言可观察行为；不做源文本包含断言。纯数值测试与 DOM stub 分开，stub 不是浏览器视觉验收。
- [ ] Step 5: 收口运行 `C:/Program Files/nodejs/node.exe --test tools/cfd/tests/test_smoke_flow.cjs`、Python CFD 全集各一次；生成实际 `external-cfd/verification-req032/smoke-fastback.html`；控制者另做真实 Chrome 打开/截图。报告实际版本，不把 Node 24.14.1 称参考24.20.0。
- [ ] Step 6: 更新说明含一条复制可运行入口、包许可/不上传警告、Qt未改、源包未独立验真、软件/科学区别；diffcheck、精确暂存、commit `feat(cfd): add offline measured-flow smoke viewer`。记录TDD与全部缺口，控制者任务复查和最终复查后推送。
