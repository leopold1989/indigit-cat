---
name: cross-model-synthetic-data
description: |-
  Use when the user asks to generate simulated or missing vehicle data by running independent estimator models (currently opencode-go/glm-5.3-flash as A and deepseek/deepseek-v4-flash as B) plus a reserved third adversarial cross-checker. Produces clearly-labelled assumed/estimated values with ranges and sensitivity. Never promotes generated data to measured/official_spec, never uses it for scientific acceptance, keeps missing values as 缺失, and marks the aggregate step 未经独立复核 while the third audit model stays disabled.
  中文：用于用户要求用多个模型（现行 A=glm-5.3-flash、B=deepseek-v4-flash，第三审计模型预留禁用）交叉生成或估计车辆仿真缺失数据。两个模型各自独立估计，第三审计模型启用后再做分歧分析与区间聚合；结果只能标 assumed/estimated 并带区间，绝不升级为 measured/official_spec，绝不用于科学验收，缺失仍写缺失，聚合结论在 GPT 复核前标“未经独立复核”。触发词：多模型生成、交叉生成、模拟数据、假设数据、缺失数据估计、多模型、合成数据。
metadata:
  unit-system: SI
  status: active
---

# Cross-Model Synthetic Data（多模型交叉模拟数据）

Purpose: 为拿不到真实数据的量生成「有来源等级 + 有区间」的模拟估计，供显示、教学、开发、鲁棒性测试和降阶模型先验使用；**不生成科学验收证据**。本 skill 只规定协议，不产生任何数值本身。

## 1. 适用与禁止

适用：缺失参数的 `assumed`/`estimated` 估计；显示/教学用合成场；敏感性/鲁棒性输入；ROM 初始先验；测试夹具。

禁止：把生成值写成 `measured` 或 `official_spec`；用生成值去通过整车 ≤5%、CFD ≤2% 或可复现 ≤1e-6 等冻结门槛；用同一份生成数据既标定又验证；把「三模型一致」当成事实。

## 2. 红线（硬性，违反即作废该卡）

- 五类来源标签唯一来源：`official_spec / measured / calibrated / estimated / assumed`；缺失写「缺失」，不编造。
- 每个估计值必须带区间和敏感性；只给一个中心值是缺陷。
- 交叉一致 ≠ 真实；复核的职责是「发现分歧」，不是「合法化生成」。
- 来源等级与验证状态分开记录；任何操作都不升级来源等级。
- 引用本 skill 时必须同时遵守 `parameter-calibration` 和 `uncertainty-propagation` skill。

## 3. 模型分工（现行）

| 角色 | 模型 | 状态 | 交付物 |
|---|---|---|---|
| 独立估计者 A | `opencode-go/glm-5.3-flash`（high） | 启用 | 方法 A、中心值、区间、依据 |
| 独立估计者 B | `deepseek/deepseek-v4-flash`（high） | 启用 | 方法 B、中心值、区间、依据 |
| 对抗复核 + 区间聚合（C） | 第三审计模型 | **预留 / 禁用** | 启用后输出：一致性判定、分歧根因、最终卡 |

GPT 家族当前额度不可用，`deepseek-v4-pro` 已按用户决定停用：两者禁止派发、路由或静默回退。第三审计模型在启用前不得派发；此期间 A/B 的输出只能作为“未经独立复核”的双模型估计使用，聚合区间写为两模型并集并显式标注“未做第三方对抗复核”。

## 4. 流程

1. 冻结要估的量：名称、SI 单位、口径、适用工况、能否取得真实参考（先登记已有 `official_spec`/`measured`）。
2. A、B 各自独立估计，互不见对方结果，也不见 C 的结论。
3. 第三方对抗复核（C）只读 A/B 两份 JSON：判定一致/分歧，找出根因，合成区间（一致→交叠或加权；分歧→取并集并标「低置信」）。C 未启用时，区间取 A/B 并集并标「低置信 / 未经独立复核」。
4. 输出 provenance card（见 §5）。
5. 用 `uncertainty-propagation` skill 做敏感性（RSS / 蒙特卡洛 / 角点枚举）。

## 5. 输出卡格式

每张卡必填：`quantity, unit, provenanceClass(assumed|estimated), methodA, methodB, center, range[lo,hi], crossModelAgreement(high|medium|low|disagree), sensitivity, purpose(display|dev|prior|robustness only), sourceBasis, date, notFor(validation)`。第三审计模型未启用时，`crossModelAgreement` 最高只能填 `low`，并在卡上写明“未经独立复核 / 待 GPT 复核”。

## 6. 可直接复制的各模型提示词

见 [references/model-prompts.md](references/model-prompts.md)。运行时 A/B 必须隔离，只有 C 能同时看到 A/B 结果。
