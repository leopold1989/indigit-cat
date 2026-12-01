# 只读四轮行程查看

显示身份 `original-guided-wheel-travel-display-v1`。这是 prototype 已接受快照的独立机构标记图；不绑定或修改 Studio 车壳、封闭工程网格、旧装配身份或 I4 教学机构。没有控制臂硬点，故不画运动控制臂。参数仍是输入配置所声明的来源，科学状态保持 `unvalidated`。

在已构建 `vehicle_cli` 的终端运行（输出目录必须不存在，父目录必须存在）：

```powershell
rtk vehicle_cli --model prototype --prototype-config tests/data/prototype/ev-assumed.json --prototype-wheel-travel-output C:/Temp/wheel-travel
```

输入也可用现有 `tests/data/prototype/ice-assumed.json` 或用户已有的合法 prototype 配置；示例文件显式为 assumed，不代表实车数据。产品入口使用与正常 prototype 运行相同的配置读取和 session；没有从测试夹具生成产品数据。

默认选择完整 journal 的最后一帧；增加 `--prototype-wheel-travel-sample 0` 查看初始帧，其他非负索引选择对应已接受公开步。每次只输出一帧、两个文件，避免按长实验批量产生文件。索引越界、未完成运行、已有输出目录或 I/O 失败明确报错，不修改 journal。`--output` CSV 记录路径和该查看路径二选一；需要科学记录时继续使用原有 CSV/manifest 命令。查看件不是科学记录或可重放实验包。

用 FreeCAD **文件 → 打开** 选择 `wheel-travel.obj`；在 FreeCAD 1.1.4 的导入器对话框中选 **Wavefront OBJ - Arch module**，打开后展开模型树的 `wheel_travel` 组，再“适合全部”并切换轴测/前/侧视。它由可见三角面构成，合计 16 个有名对象，每轮分别为 `<轮位>_spring`、`<轮位>_carrier_X/Y/Z`；轮位为 FL/FR/RL/RR。每个弹簧的 48 段合为一个可选择对象。OBJ 数值单位 **mm**（适配 FreeCAD 无单位网格导入）；JSON 位置和长度单位 **m**。两者均使用体坐标系 B，以 `O_body` 为原点，X 向前、Y 向左、Z 向上。载体轴标记长度 0.20 m、线圈半径 0.04 m、段半宽 0.012 m 均为 assumed 显示尺寸，不是悬架实体尺寸或净空模型。

`wheel-travel.json` 绑定显示身份、session 配置 SHA256、机械配置 SHA256、快照 SHA256、时间和已接受步序号。每轮给出轮心、载体到车体的行主序矩阵、弹簧上下端点、安装长度及 `spring_travel_m`。矩阵的列是载体 X/Y/Z 基轴在 B 中的分量。弹簧下端为轮心 W，上端为同一快照的 springUpper；长度为 `installation_length_m - spring_travel_m`。行程是带符号相对量，正值缩短弹簧，不等于含静态预载的绝对压缩量；径向轮胎压缩 cM 不用于弹簧。

映射只允许按 session journal 索引读取不可变快照，基于该快照 FullState 一次推导运动学，直接读取 W 和 springUpper 的 `pointBFromO_m`；该运动学字段已经完成减去 O 并乘 bodyToWorld 转置的坐标转换，不重复转换。载体基轴由同一运动学逆旋转得到。没有额外积分、第二份求解器状态或配置回写。未提交 worker 候选、拒绝步、过期 worker 都没有可选 journal 索引；不存在由调用者拼接其他时间戳或配置的运动学入口。

针对性检查：`rtk ctest --test-dir <build> -R '^prototype_session[.]guided_wheel_travel$' --output-on-failure`。覆盖静态、FL 路面抬升、非零原点与 yaw/roll/pitch，逐轮重建世界位置、载体三轴和弹簧长度；检查不可变性、未提交/过期 worker、越界、缺失来源、错轮位、非有限值、未完成导出和已有目录失败。OBJ 检查单位换算、面索引及每个段的逐面朝外非零体积。此测试及可视观察均不构成科学验收。
