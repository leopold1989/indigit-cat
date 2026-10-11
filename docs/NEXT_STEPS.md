# 下一阶段任务计划（NEXT_STEPS）

**更新时间：2026-10-12。** 本文是给次日 agent 的执行计划。角色与模型见 `docs/MODEL_ROUTING.md`；
每个任务给出负责人、输入、证据与停止条件。完成一项就更新本表与 `README.md` 状态。

## 0. 已完成（本轮）

- **A0**：大胆参考流行轿车比例的**原创**快背外形（`fastbackZ` 车顶线、贯穿式前后灯带、下压流线），个人研究非商业（`docs/EXTERIOR_DESIGN_IP.md`）。
- **A2**：气流动画平滑流线。
- **B2**：线性二自由度横向模型接入扩展模型（接受步耦合、`ExternalInput` 侧风力）；界面转弯/侧风场景、HUD、相机随航向、前轮转角可视化；CLI `--steer/--crosswind`；CSV 侧向列；`extended.lateral_turn` 测试。**局限：仅扩展模型有侧向层，legacy 无；路径不渲染（道路仍直线）。**
- **B3（纵向）**：准静态纵向载荷转移 + `extended.load_transfer`。
- **C1/C2**：CI 工作流（未验证）、`.clang-format` + `format-check`/`lint` 目标。
- 验证：`build.ps1` **37/37**、`build-sci.ps1` **38/38**、桌面 smoke（含转弯场景）通过。
- 注意：本轮 agent 的模型**不支持图像输入**，A0 外形只通过 smoke/几何不变量验证，**外观需人工看图**。

## 1. 明日任务（按优先级）

### 1.1 视觉验收与外形迭代（最高优先，需用户/看图能力）
- **任务**：打开 `build\smoke-a0\`（desktop.png / rear.png / front 相关截图）核验 A0 快背外形；
  列出要调整的比例点（车顶曲率、尾部衔接、灯带亮度/位置、轮拱）。
- **负责人**：`vehicle-lead` + `cpp-implementer`。
- **停止条件**：用户确认外观方向；给出下一轮外形清单。
- **注意**：若用无图像能力的 agent 改外形，必须加"渲染确定性 + smoke 通过"之外的几何检查，避免盲改。

### 1.2 B2 收尾
- 转弯场景的**路径渲染**：道路/轨迹随 heading 弯曲或显示车体侧移（当前相机转、路不动）。
- legacy 模型补侧向层，或明确声明"侧向仅扩展模型"。
- **负责人**：`cpp-implementer`。**证据**：`extended.lateral_turn` 保持通过 + 新截图。

### 1.3 B3 侧向载荷转移
- 过弯时左右轮荷转移，与 lateral 层耦合（需侧向加速度 → 左右轴荷）。**负责人**：`physics-architect` 设计 → 实现。

### 1.4 B4 气动升级
- 侧风侧向力的显式来源标注（当前 `crossWindDragAreaM2` 为 assumed）；可选：CFD 气动图谱导入（`tools/cfd` 通路已能跑）。
- **负责人**：`physics-architect`。**证据**：气动系数来源、适用域、导入校验。

### 1.5 C1：CI 落地
- 在 GitHub Actions 上真实验证 `windows-build.yml`（subst/V:、Qt 缓存、超时）。
- **负责人**：`build-runner` + 实现。**停止条件**：green badge 或明确记录阻塞原因。

### 1.6 C2：全树格式化
- 用 `.clang-format` 一次性重排 `src/include/tests` 并提交；`format-check` 转绿。
- **负责人**：`cpp-implementer`。**证据**：`cmake --build --preset windows-mingw-debug --target format-check` 退出 0。

### 1.7 B1 基线冻结（阻塞，需用户）
- 见 `docs/BASELINE_PARAMETERS.md`：330i 市场/年款（日本官网无 330i）与官方资料、Model 3 配置。
- **负责人**：`reference-researcher`。

## 2. 通用规则

- 小任务直接做；物理改动先 `physics-architect` 定稿；完成后由不同模型家族 reviewer 复核（`docs/AGENT_AUTOREVIEW.md`）。
- 禁止下载/提交厂家 CAD；外形为原创程序化几何（`docs/EXTERIOR_DESIGN_IP.md`）。
- 任何"通过"要有可复现命令与证据；`CTest 通过 ≠ 科学验收`。
