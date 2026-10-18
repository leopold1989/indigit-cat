# 速度循环导入与轮端能量（REQ-003）

`vehicle_cycle_import` 是无 Qt 的标准库适配器，直接链接 `vehicle_application` 复用 SHA-256，并传递依赖 `vehicle_core`；领域 `vehicle::cycle`
不做文件 I/O，也不接入已有仿真求解器。文件开头为说明/列头（时间列为秒，
速度单位须声明 `mph` 或 `km/h`，大小写不敏感），随后每行两列数字，
以空格或制表符分隔；接受 CRLF。导入器转换到 SI，并对原始字节保存 SHA-256。
格式错误以 `invalid_argument` 报告行号，读文件失败以 `runtime_error` 报告。

速度在采样间线性插值，使用调用方显式提供的 SI 道路阻力 A/B/C 和等效质量。
A/B/C 可为任意有限值，质量必须为正有限值。牵引功率在区间内过零处分段，
三点 Gauss-Legendre 精确积分三次多项式；距离为精确梯形积分，零距离拒绝。
结果为正牵引能量、带负号的负牵引能量、距离、时长、正能量/距离。

**导入成功、循环能量计算成功 ≠ 车辆验证**。没有传动/电机/电池效率、
实际再生制动策略或 EPA 5 循环标签修正；负能量不代表实际回收能量。
参数来源及等效质量口径须由调用方的证据卡另行记录；本接口不推断厂家参数。
`tests/data/sample-cycle.txt` 是标明 synthetic 的合成软件夹具，**不是 EPA 数据**。
UDDS/HWFET 与 EPA 试验原件已取得（O-006/O-004）；REQ-003 A5 的独立完整性核对、车型行/口径与车辆方法仍待核准，见 [OWNER_ACTIONS](../../docs/OWNER_ACTIONS.md) 与 [DATA_DOWNLOADS](../../docs/DATA_DOWNLOADS.md)。
