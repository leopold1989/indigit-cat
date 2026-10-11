# 下一步开发计划（NEXT_STEPS）

供其他 agent 次日接手。每条给出**目标 / 负责人 / 输入 / 证据 / 停止条件**。
角色与模型见 `docs/MODEL_ROUTING.md`；`vehicle-lead` 负责拆分与整合。

**通用规则**：小任务直接做；高风险物理/图形改动必须先由 `physics-architect` 或本文件对应条目定稿设计，
完成后由**不同模型家族**的 `simulation-reviewer` 复核；任何"通过"都要有可复现命令与截图证据。
不要下载/提交厂家 CAD 或冒充厂家参数。

---

## A. 视觉（用户明确反馈，优先级最高）

### A1. 汽车模型美化（"模型很丑"）
- **目标**：把当前**块状低面数**车身提升到"可信的运动轿车近似"，仍为**原创程序化几何**，非厂家 CAD。
- **负责人**：`cpp-implementer`（图形），设计由 `vehicle-lead` + 一次 reviewer 把关。
- **现状**：`src/vehicle_scene.cpp` 的程序化曲面/补丁（车身、玻璃、轮组）面数与曲率不足；轮圈/轮胎是简单几何；
  无材质区分（车身/玻璃/轮胎/镀铬）。
- **做法（建议顺序）**：
  1. 车身主曲面细分加倍并保持逐顶点法线平滑；增加腰线/肩线转折，避免"平板感"。
  2. 轮组：轮胎用圆柱+倒角，轮圈单独用辐条/盘面几何，加轮毂盖。
  3. 玻璃：单独半透明材质，深色、带轻微反射高光；保证与不透明网格透明排序正确。
  4. 细节：灯组、进气口、后视镜、门缝线用低面数但形状正确的小几何。
  5. 材质：车身金属漆（高光+环境反射近似）、轮胎哑光、镀铬高光。
- **约束（必须遵守，见 AGENT_HANDOFF §7）**：不要恢复固定排序数组；上下文销毁要释放缓存；
  保持 **MSAA samples=0** 与 GL 状态重置，否则 smoke 的"暂停整帧相等"会失败。改完必须重跑 smoke。
- **证据**：`--smoke-dir` 的 `desktop.png/front/rear/interior` 截图（前后对比）；`build.ps1` 全绿；smoke 四条路径冻结通过。
- **停止条件**：截图达到"可辨识的运动轿车"且不破坏 smoke 严格帧相等。

### A2. 气流动画美化（"风向粒子很丑"）
- **现状**：已做第一轮改进（`drawAirflow` 改为 3 层×7 道×2 packet 的平滑渐隐流线，见本次提交）。
- **后续**：可加"绕流"更强、加轻微湍流抖动、按高度/速度上色、加可控透明度滑杆；
  **绝不能**暗示它是 CFD 或真实压力场（HUD 文案保持"解析示意·非 CFD"）。
- **负责人**：`cpp-implementer`。**证据**：改前后 `desktop.png` 对比 + smoke 通过。

---

## B. 物理与气动（真实性，见 `docs/PHYSICS_AERO_STATUS.md`）

### B1. 冻结基线参数（阻塞中，需用户）
- 需要用户提供：330i 的市场/年款配置（注意日本官网 3 系页面未列 330i）与官方资料、Model 3 配置、许可范围。
- **负责人**：`reference-researcher` + `vehicle-lead`。做成前不动任何模型常数。

### B2. 横向模型接入应用
- **目标**：把已实现的 `vehicle::lateral`（线性二自由度）接入快照与界面，提供"恒定半径转弯/侧风"场景。
- **负责人**：`physics-architect` 定契约 → `cpp-implementer` 实现 → reviewer 复核。
- **证据**：`lateral.*` 测试保持通过；新增场景的 CSV 与截图；不破坏旧纵向路径。

### B3. 载荷转移与耦合
- 纵向加减速下的前后轴荷转移；随后与横向侧倾耦合。**负责人**：`physics-architect` + 实现。

### B4. 气动升级
- 先加**侧风侧向力**与显式 CdA 来源标注，再考虑 CFD 气动图谱导入（`tools/cfd` 通路已能跑，需产出/导入）。
- **负责人**：`physics-architect`。**证据**：气动系数来源、适用域、导入校验。

---

## C. 工具与工程

### C1. CI 与回归
- 在 GitHub Actions 上跑 `build.ps1`（Windows runner）；当前只能本地。**负责人**：`build-runner` + 实现。

### C2. 格式/静态检查
- 增加 `.clang-format` 与 `format-check`/`lint` 目标（`tools\llvm\bin` 已有工具）。
- **负责人**：`cpp-implementer`。**证据**：`cmake --build --preset … --target format-check` 通过。

### C3. 应用场景帧预算稳定化
- `docs/ACCEPTANCE_CONDITIONS.md` §2 记录了一次瞬时抖动（P95 12.17 ms）原因未明；需在独立显卡下复测并定位。

---

## D. 里程碑对应

- 上述 A、B2、B3、C1 是 M1 的主要工作（交互式高保真、六类场景）。
- B4 与 CFD 属 M2/M3。
- 每完成一项都要更新 `README.md`、`docs/ARCHITECTURE.md` 状态表，并把证据落到 `docs/` 或对应 `evidence/`。
