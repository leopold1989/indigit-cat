> HISTORICAL SNAPSHOT / 历史原文：`adapters/params/README.md` @ `8752261`. [归档说明](../../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# 基线参数适配器

`vehicle_baseline_params` 是仅用标准库的 C++20 文件适配器；依赖 `vehicle_core`，
复用 `vehicle::app::sha256`，不要求 Qt。

- 文件以 `schema=vehicle-baseline-params-1`、`vehicle`、`market`、`model_year`、
  `identity_source` 五个非空 `key=value` 头字段开始，空行后为 TSV：
  `name	value	unit	provenance	source`。年款为正整数；`#` 开头的行是注释。
- 参数按文件顺序保留，重名、未知 schema、重复/未知头字段和畸形表格均拒绝。
  单位必须非空；已知字段检查预期 SI 单位，`1` 表示无量纲、`text` 表示字符串；
  非 `text` 的现值必须为完整可解析的有限数值。
- 有值时，来源只能为 `official_spec`、`measured`、`calibrated`、`estimated`、
  `assumed`，出处不可空或为 `-`。缺值写 `missing`，来源与出处均写 `-`，
  单位仍保留。不得自动填零或套用示例车参数。
- `parseBaselineParams` / `loadBaselineParams` 返回原始字节的 `fileSha256`
  （包含注释与换行；可读取 LF/CRLF）、有序条目和身份；
  `provenanceSummary()` 统计五类来源与 `missing`。
  `number(name)` 对缺值返回 `nullopt`，对未知或非数字字段抛出 `invalid_argument`。
  格式错误带 1 起始行号；文件打开/读取失败抛出 `runtime_error`。

**未接入动力学，导入成功≠验证。** 本轮只入库与检查格式；模型继续使用 `assumed`
示例值。EPA 标签电机功率不是峰值扭矩/效率映射，能耗与续航不是轮端模型参数。
测试质量及滑行阻力 A/B/C 等缺项见 `docs/OWNER_ACTIONS.md` O-004。
