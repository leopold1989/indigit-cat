# 本功能数据与约束

范围仅展示边界及证据，不修改Snapshot/CSV/manifest科学合同，不建新持久化数据层。实现使用最小具体结构，禁止通用反射/事件总线。下列引号内容在tasks中原文引用。

## TelemetrySample / DisplayHistory（US1定义，US2接线，US3绘图）

- `runId`：由宿主既有实验生命周期身份或显示epoch提供，不用壁钟伪造科研身份。
- `timeS`：所选接受快照物理秒；`speedMps/shaftSpeedRadS/shaftTorqueNm/mechanicalPowerW`按该模型实际定义；`availability`为`available/missing/unsupported/stale/error`之一。
- `value`：可缺失；单位、轴端位置、source和reason与值关联。原图的速度数值属性保留，新增带时间属性供新图使用。
- **C-TIME**：“timeS有限且>=0；runId变化或时间回退开启新段；同时间刷新不追加样本”。
- **C-VALUE**：“缺失/不支持/过期/错误不填0；有效值必须有限；内部单位为SI”。
- **C-HISTORY**：“每条曲线最多120点；缺测保留断点；横轴为timeS，不是样本序号”。
- 重复time但内容冲突须诊断，不当新时间采样；缺少runId/time时不追加历史。runId/段边界与相位共用重置事件。

## EnginePresentationPhase（US1定义，US3使用）

- `mode`区分教学与快照派生显示估算；`runId/timeS`、未缠绕角/等价圈数状态、当前机械/720°周期相位与诊断由展示层拥有。
- 教学输入沿现有5/15/30RPM或90°单步；估算输入为有效接受快照的轴转速，稀疏样本不冒称求解器真实曲轴角。
- **C-PHASE**：“不以当前RPM乘总时间；720°配气周期；每个已接受时间区间最多累计一次”。
- 估算使用明示线性ω插值的梯形积分；缺测/断点不跨缺口积分，恢复先锚定；回退/换实验复位；高RPM混叠须有说明/教学慢放，不能改物理RPM。

## MeanFlowIdentity / ImportGeneration（保留现有实现，US2验证，US3呈现）

- 复用`sourceId/sourceMember/sourceHash/packageHash/sourceBytesVerified/bodyIdentity/yM`、source_xz、valid遮罩与逐点timesS；坐标单位m、速度单位m/s、timesS单位s。
- 数据仍`unvalidated`，DAT匹配哈希只验证当前字节，JSON源hash仅声明；不能推出几何匹配或完整ZIP验真。
- **C-IMPORT**：“每批最多24片；仅一个worker；仅保留最新待处理请求；旧代次不得提交”。
- 代次、取消标志和完整候选拥有者沿当前代码；只在GUI成功提交候选。取消/清除/关闭的语义、join顺序和恢复旧场按场景测试核验。

## FormulaEvidence / VerificationRecord（贯穿全部故事）

- 公式条目记录实现文件/符号、方程、单位/坐标/作用点、唯一所有者、适用域、假设、oracle、尺度/容差和结论。
- **C-SOURCE**：“来源仅official_spec/measured/calibrated/estimated/assumed；来源与验证状态分开”。
- 验证记录含需求/任务ID、提交/补丁/输入/二进制hash、实际工具和硬件、命令/环境、原始日志、退出码、比较字段、结果`pass/fail/not_run`及原因。
- 格式、数学/物理一致性、与参考一致、尚未验证分别记录。统计测试与真实车辆对照不能互代，超时和零发现测试不能记pass。

## PerformanceScenario（US2）

沿冻结方法保存窗口与GL实际尺寸、DPI、场景复杂度、图形API/真实适配器、采样数/预热、每次结果、CPU提交范围；补帧间隔/最长停顿、对象/worker/GL计数及队列高水位。不能混用旧窗口面积/参考机数据来宣称改进；不为性能擅自删科学样本。
