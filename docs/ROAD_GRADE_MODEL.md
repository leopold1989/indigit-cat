# 恒坡与参数化风洞实现说明（REQ-019 / DES-011）

2026-10-16 实施交接。本文描述代码意图和待执行检查，不是科学验收记录。当前未构建、未运行 CTest、未启动 Qt、未运行 CFD、未测性能；本环境内开发复查不构成跨模型家族独立把关。

## 冻结输入与支持域

`Config::roadGrade` 为 rise/run，单位 1，默认 0，有限支持域为 `[-0.30,+0.30]`；正值沿前进方向上坡。CLI 使用 `--road-grade 0.1` 表示 10%，Qt 输入显示百分比。新增演示道路和外形来源为 `assumed`，验证状态为 `unvalidated`。30% 是工程支持域，不是车辆爬坡能力或科学精度指标。

legacy 与 extended 使用同一应用层配置。非零坡 extended 必须转向角为 0、侧风为 0、没有 AeroMap，否则明确拒绝。dynamic 保持严格 JSON 原字段集，`roadGrade` 即使为 0 也属于未知字段；dynamic CLI 同样拒绝任何 `--road-grade` 选项。Qt 导入 dynamic 前若演示坡度非零则拒绝导入，提示先归零；导入后控件禁用并标明只支持平路。

Qt 坡度输入只在 Ready 可编辑；其他待应用控件不会改变当前冻结实验。暂停后先点击“应用配置 / 重置”回 Ready，再修改坡度/风速，最后应用配置或在 Ready 点击运行建立新的冻结实验。单步不重读待应用控件。运行中的风洞视图与流线密度开关仅改变显示，不修改会话或输入事件。

## 共同几何与力

纯 C++20 `ConstantGradeRoad` 给出 `theta=atan(grade)`、`c=cos(theta)`、`q=sin(theta)`，世界切向 `t=(c,0,q)`，法向 `n=(-q,0,c)`，路面 `z=grade*x`。距离、速度、加速度分别为沿坡弧长 s 和切向分量。CG 坐标为 `s*t+h*n`；legacy 取 h=0，extended 取冻结 `cgHeightM`。势能以初始 CG 为零，`U=m*g*s*q`；不把初始 h 的绝对高度计入势能变化。

重力唯一所有者在 evaluate 中：世界向量为 `(0,0,-m*g)`、质心、单位 N；切向分量 `Fg=-m*g*q` 只加一次。路面聚合法向支承为 `N=m*g*c`，沿 +n，空间接触点未解析。驱动、制动、滚阻、简化气动仍按原模型作用在聚合端口。风速是空气沿道路 +t 的速度，正值顺风；相对空气纵向速度为 `v-w`。

legacy 的牵引、制动和滚阻预算改为使用上述 N；下坡的隐式速度求解上界包含正切向重力。零速的剩余负合力由 `domainReactionN` 显式抵消，其实际功为 0。该前向域约束不模拟倒溜、驻车制动或真实坡道保持。

extended 依 REQ-036-F01 / DES-030，在每个固定阶段求严格正轴载根：
`R(n)=n-f*N+(h/L)*(Ff(n)+Fr(N-n))=0`，`N=m*g*cos(theta)`。
CG 气动、重力与前向域反力不进入接地俯仰矩；重力仍仅一次进入切向平动。
保留旧非零坡静载正性预检作为额外保守域限制，不再把其坡度转移叠加到根式。
唯一性下界 `1-(h/L)*(mu_f+mu_r)>0`，否则 `LoadUniquenessNotProven`；
无内部正根为 `NoPositiveLoadRoot`。最多 80 次残差评价；停滞或达不到残差/前向误差门
为 `LoadRootUnresolved`，不回退静载或截断。轮组静止平滑被动扭矩为零，不能宣称真实驻车静摩擦。

legacy 残差是 `K-K0+U-work+dissipation`；extended 残差在平动能和轮组转动能、原功/损耗账本上增加 U。重力不再累计为 source work 或 aero work。势能从接受位移推导，不增设会在拒绝试步中累计的积分状态。

## 记录与兼容

零坡保留原 CSV schema、modelVersion、列名/顺序/注释；冻结 options 省略零坡选项。旧清单缺坡度按旧平路契约解释，不改写原件。非零坡使用下列新身份，manifest 仍为原 schema1 结构：

| 模型 | CSV schema | modelVersion |
|---|---|---|
| legacy | `longitudinal-grade-demo-1` | `assumed-1d-grade-v0.1` |
| extended | `longitudinal-grade-slip-thermal-5` | `assumed-fixed-split-grade-slip-thermal-v0.5` |

非零坡 CSV 明示沿坡距离/切向速度与力、法向支承、世界重力 Z，新增坡度、角度、世界坐标、切向重力和势能；legacy 新增域反力，extended 保留原显式域反力列。`--road-grade` 使用足精度数值冻结，重复输入拒绝。重算仍核对 CSV 哈希、模型身份、整表头/行和逐列差异；新坡身份漏坡度选项、旧平路身份带非零坡均因身份不一致拒绝。

当前没有新增真实历史 CSV + manifest 兼容夹具。已有新测试检查的是当前省略/显式 0 的身份、当前生成的正负坡冻结重算和篡改，不代表真实历史文件已经验证兼容。schema2 AeroMap 和 schema3 dynamic 的持久字段集保持原样；仍需运行既有回归与真实历史夹具。

## Qt 与显示包络

道路、车轮、阴影、车壳和流线共享绕 +Y 旋转 `-atan(grade)` 的坡面姿态；相机/天空保持世界竖直。重力箭头在坡面坐标中逆表达，变换后始终世界 -Z；支承沿 +n。透明面排序使用逆坡变换后的相机，保留原缓存与结构透视路径。

原创 neutral sedan 使用 `display_geometry.hpp` 的连续截面曲面：实际轮拱侧面缺口、顶棚/前后玻璃和分区侧窗；独立饰件包含灯罩/纤细灯片、保险杠、格栅/下唇、门缝/把手和后视镜。金属蓝灰车漆与深色玻璃无品牌标志，也不对应厂家工程几何。厂家精确尺寸、气动工程几何仍为缺失。

`bodyEnvelope` 与纯 CPU 流线 helper 依赖同一原创轮廓参数，并保守覆盖玻璃、饰件、轮胎和轮拱外包。内部外形采用全长高顶以覆盖后玻璃；轮胎转向扫掠半宽 1.41 m 与余量同时用于包络、快速剔除、线段分片和来流投影。neutral 显示半轮距为 assumed 0.86 m，internal 保留 1.00 m；阴影/轮胎热图/结构显示装配同步，动力学参数与导出不改变。当前绕流为外包络展示，内部/底盘真实流场缺失；此包络不是碰撞网格、封闭 CFD 网格或排量体积。流线与箭头每条线段用包络分片 AABB 检查，穿包络的段不绘制，低于路面的段不绘制；并非只检验端点。现有侧向来流支持当前接受快照的解析方向示意，不宣称真实粒子轨迹。

纵向相位来自 `s-w*time`，按迎背风方向归一化；侧向相位只用接受 time 和固定显示尺度。尾迹在来流方向下游、幅度/长度有界；零相对风无运动线和箭头。没有随机噪声、墙钟或渲染帧累加。相同快照和显示设置重用 flow 缓存，模式切换不反馈动力学。

风洞为开放测量通道、空间网格和进出口方向标记。车速仍来自道路求解快照；改变来流必须走环境页风速与新实验重置路径。界面持续标“参数化风洞展示 / 非 CFD / 未验证”。没有 CFD 启动/完成按钮，也没有 VTU/OpenFOAM 场导入实现；后续外部场契约在 DES-011 §9。

## 检查交接

本轮实际执行仅包括限定文件 clang-format、`git diff --check` 与离线设计页的导出/JS 几何健全性检查。离线预览 `tools/design-review/scene-upgrade.html` 从 C++ sedan helper 和 neutralShell patch 回调自动转写，不运行 C++、Qt 或物理。Chrome 页面截图为 `scene-upgrade-preview.png`，已标“设计预览，非 Qt 运行截图”；轮胎/饰件为简化参照，车壳 13,536 个曲面单元来自实际 Qt 源码。预览不包含实际 Qt 光照、透明排序或参数化流线，不能替代 Qt 画面与性能检查。

以下注册检查均 **NOT-RUN**：

- `physics.grade_geometry/downhill/uphill_stop/invalid/extended/recording`：几何、无耗散下坡解析/能量、上坡停车及域反力、下坡制动、非法输入/组合、轴荷守恒、机械预算、正负坡重算与身份篡改。
- `scene.airflow_envelope_determinism`：正/逆/侧向风、两外形、零流、整段穿壳反例、同快照确定性与路面边界；另直接采样 Qt 共用的真实后玻璃 callback（顶点和边中点）、真实轮胎 profile 的转向/轮转点、neutral 车壳曲面，检查其被包络覆盖，避免用同一碰撞谓词自证覆盖。
- 既有 `dynamic_config.strict_json` / `dynamic_cli.strict`：补充坡度字段/选项拒绝；`dynamic_recording.schema_ports` 的世界初值用例补充共同/extended 坐标一致及 reset 断言。

仍需后续执行：全量构建/CTest/格式目标；真实历史 CSV+manifest 兼容；extended 有牵引匀速抵坡载荷和 h/h2/h4 收敛（当前测试不覆盖稳定匀速牵引工况）；Qt 正/负坡与多视角/轮转/结构、风洞反流/侧流/暂停、较小窗口和性能；跨家族独立复核；全部科学证据闭环。任何编译成功、页面截图或开发复查均不等于科学通过。


任务 4（REQ-036-F02 / DES-030）：初始化/reset、每次纵向 evaluate（含试算和停止
事件）及发布前显式要求有限且严格正轴载/半轴载。不能通过截断或缩步跨过接触域。
根不存在的公共诊断保留 NoPositiveLoadRoot 并明确 NonPositiveAxleLoad；坡道原
静载检查仍优先。失败不提交任何候选时间、能量或状态。grade 身份沿共享合同递增，
积分器追加 `;contact=strict_positive_v1`；legacy 不变。非零坡仍无横向层。
