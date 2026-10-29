---
name: cross-model-synthetic-data
description: >-
  Guidance for clearly labelled assumed or estimated vehicle data and uncertainty. GLM is retired; the former two-model execution workflow is disabled until an authorized replacement is defined.
metadata:
  unit-system: SI
  status: historical-workflow-disabled
---

# Cross-Model Synthetic Data（多模型交叉模拟数据）

> 2026-10-29：GLM 全面停用，旧 A/B 执行流程暂停；不得派发 GLM，也不得自动选择替代模型。现行规则见 [MODEL_ROUTING](../../../docs/MODEL_ROUTING.md)。以下仅为方法与历史证据，不授权外部调用。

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

## 3. 历史模型分工与当前状态

2026-10-24 的 A 为 GLM、B 为 DeepSeek Flash，第三审计模型预留；这只是历史配置。2026-10-29 用户决定 GLM 全面停用，A 无获准替代，整个 A/B 运行流程暂停。历史输出保留且不得升级为科学验收；当前规则以 MODEL_ROUTING 为准。

## 4. 历史流程（暂停，不执行）

1. 冻结要估的量：名称、SI 单位、口径、适用工况、能否取得真实参考（先登记已有 `official_spec`/`measured`）。
2. A、B 各自独立估计，互不见对方结果，也不见 C 的结论。
3. 第三方对抗复核（C）只读 A/B 两份 JSON：判定一致/分歧，找出根因，合成区间（一致→交叠或加权；分歧→取并集并标「低置信」）。C 未启用时，区间取 A/B 并集并标「低置信 / 未经独立复核」。
4. 输出 provenance card（见 §5）。
5. 用 `uncertainty-propagation` skill 做敏感性（RSS / 蒙特卡洛 / 角点枚举）。

## 5. 输出卡格式

每张卡必填：`quantity, unit, provenanceClass(assumed|estimated), methodA, methodB, center, range[lo,hi], crossModelAgreement(high|medium|low|disagree), sensitivity, purpose(display|dev|prior|robustness only), sourceBasis, date, notFor(validation)`。第三审计模型未启用时，`crossModelAgreement` 最高只能填 `low`，并在卡上写明“未经独立复核 / 待 GPT 复核”。

## 6. 历史模型提示词（暂停，不执行）

见 [references/model-prompts.md](references/model-prompts.md)。历史 A/B 提示词仅供追溯，不得派发 GLM 或擅自选择替代。
