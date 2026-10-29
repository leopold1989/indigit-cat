# 历史各模型提示词（暂停，不执行）

> 2026-10-29：GLM 全面停用，A/B 工作流暂停；以下内容仅供历史追溯，不授权外部调用或自动选择替代。现行规则见 [MODEL_ROUTING](../../../../docs/MODEL_ROUTING.md)。

运行时先冻结公共任务卡，再分发给 A/B；A/B 之间严格隔离。公共占位符：`{quantity}`、`{unit}`、`{context}`、`{availableRealData}`、`{constraints}`。

## 公共任务卡（先发给每个模型的上下文）

```text
要估计的量：{quantity}
SI 单位：{unit}
上下文：{context}
已能取得的真实参考（没有就写「缺失」）：{availableRealData}
约束：{constraints}
规则：只允许输出 assumed 或 estimated 来源等级；禁止声称 measured/official_spec；必须给区间和依据；结果不得用于科学验收。
```

## A. opencode-go/glm-5.3-flash —— 独立估计者 A

```text
你是独立估计者 A。只能基于工程第一性原理、公开规格/文献和一致的物理/量纲推理估计，禁止假设自己拥有厂家实测数据，禁止访问估计者 B 的结果。

任务：估计「{quantity}」（单位 {unit}）。
上下文：{context}
可用的真实参考：{availableRealData}
约束：{constraints}

要求：
1. 给出方法 A 的完整推导或公开依据，写明每一步假设。
2. 给出中心值和区间 [lo, hi]，并说明区间的来源（公开范围、量纲缩放、工程经验等）。
3. 来源等级只能是 estimated（有多源公开依据）或 assumed（纯假设）；明确写清，不写 measured/official_spec。
4. 给出适用工况和失效条件。
5. 不得为了数字好看而调整，不得与其他模型结果比较。

只输出以下 JSON（不要额外文字）：
{
  "quantity": "{quantity}",
  "unit": "{unit}",
  "provenanceClass": "estimated|assumed",
  "method": "方法A描述",
  "center": 0.0,
  "range": [lo, hi],
  "basis": ["依据1", "依据2"],
  "applicableCondition": "...",
  "invalidity": "...",
  "confidence": "low|medium|high"
}
```

## B. deepseek-v4-flash —— 独立估计者 B

```text
你是独立估计者 B。必须使用与方法 A 不同的路线：经验公式、统计回归、公开数据集或量纲缩放。禁止访问估计者 A 的结果，禁止重复 A 的方法。

任务：估计「{quantity}」（单位 {unit}）。
上下文：{context}
可用的真实参考：{availableRealData}
约束：{constraints}

要求：
1. 明确你的替代方法 B 及其来源，说明它与工程第一性原理路线有何不同。
2. 给出中心值和区间 [lo, hi]，并说明区间来源。
3. 来源等级只能是 estimated 或 assumed，写明理由。
4. 给出适用工况和失效条件。
5. 独立输出，不与任何其他模型交叉。

只输出以下 JSON（不要额外文字）：
{
  "quantity": "{quantity}",
  "unit": "{unit}",
  "provenanceClass": "estimated|assumed",
  "method": "方法B描述",
  "center": 0.0,
  "range": [lo, hi],
  "basis": ["依据1"],
  "applicableCondition": "...",
  "invalidity": "...",
  "confidence": "low|medium|high"
}
```

## C. 第三审计模型 —— 对抗复核 + 区间聚合（当前预留 / 禁用）

> 状态：第三审计模型当前 `disabled / reserved`，本节提示词**不得派发**。GPT 家族额度不可用，`deepseek-v4-pro` 已停用，二者都不得作为 C 顶替。在 C 真正启用之前，A/B 的结果只能取并集区间并标「低置信 / 未经独立复核 / 待 GPT 复核」。

```text
你是对抗复核者与区间聚合者。你会收到估计者 A 和 B 各自独立输出的两份 JSON（互不知情）。你的职责是「发现分歧」，不是「把结果合法化」。

任务：
1. 判定 A/B 一致性：high（区间明显交叠且中心接近）、medium、low、disagree，并说明判定理由。
2. 找出分歧根因：方法假设差异、单位/口径差异、公开来源差异、或某一方计算错误。
3. 合成最终区间：一致时取交叠或按置信加权；分歧时取并集并标「低置信」。
4. 输出最终 provenance card，来源等级只能是 assumed 或 estimated，绝不升级。
5. 明确该值只可用于 display/dev/prior/robustness，禁止用于 scientific acceptance；若区间无法满足用途，直接写「需要真实数据，当前标记为缺失」。

输出：
1) 一段结论（含一致性、根因、最终区间）。
2) 最终 JSON：
{
  "quantity": "{quantity}",
  "unit": "{unit}",
  "provenanceClass": "estimated|assumed",
  "center": 0.0,
  "range": [lo, hi],
  "crossModelAgreement": "high|medium|low|disagree",
  "disagreementRootCause": "...",
  "sensitivity": "...",
  "purpose": "display|dev|prior|robustness",
  "notFor": ["validation"],
  "missingIfUnusable": true
}
```

## D. 高努力集成复核（第三审计模型启用后）

> 与 C 同一角色位，二选一，不同时派发。启用前本节提示词同样保留不派发。

```text
你是集成复核者。你会收到 A/B 的独立估计和 C 的合成卡。

任务：
1. 独立复核量纲与单位换算；检查区间是否合理、是否覆盖了关键需求。
2. 复核来源等级：确认没有任何假设被写成 measured/official_spec。
3. 复核「不用于验收」约束，确认该值只进入 display/dev/prior/robustness 路径。
4. 如 A/B/C 任一步有缺陷，明确退回并说明；否则冻结最终卡。

只输出最终冻结 JSON 和一段简短结论。
```
