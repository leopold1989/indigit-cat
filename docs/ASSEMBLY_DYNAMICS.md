# 装配动力学预览

在固定工况下，可以用两份装配比较增重、配重位置、轴距或轮距变化。预览每次读取完整定义，重新计算整车质量、质心、惯量和接地几何。当前只接入 C++ 和 CLI。改变显示外壳或拖动展示模型不会改写装配。

## 运行

在仓库根目录执行。下例使用单配置 Ninja 构建，Windows 也可在程序名后加 `.exe`。

```sh
cmake -S . -B build-preview -G Ninja -DVEHICLE_DESKTOP=OFF
cmake --build build-preview --target vehicle_cli vehicle_assembly_dynamics_tests
./build-preview/vehicle_cli --assembly-preview tests/data/prototype/definition-ev.json
./build-preview/vehicle_cli --assembly-preview tests/data/prototype/definition-ice.json
ctest --test-dir build-preview -R '^(assembly_dynamics[.]|cli[.]assembly_preview$)' --output-on-failure
ctest --test-dir build-preview -V -R '^assembly_dynamics[.]variations$'
```

只接受一份 [prototype-definition-1](../tests/data/prototype/definition-ev.json) 文件。复制定义后，按修改的物理部件更新模型质量、安装变换、局部质心与惯量及其来源。移动轮组时同步更新轮心、接地点和相关质量单元。安装件和配重都须有唯一质量归属。不要修改原夹具或旧会话所绑定的定义。

成功后标准输出为一条 `assembly-mechanical-preview-1` JSON。原文件字节、规范化定义和装配分别用 `definition_file_sha256`、`definition_sha256`、`assembly_sha256` 标识。比较时同时核对求解器版本、工况与动力类别。失败返回非零退出码并输出诊断。此命令不写 CSV、回放清单或科学验收记录。

## 从装配到计算

[导入器](../adapters/prototype/prototype_import.cpp)校验数据格式和来源。[装配层](../src/prototype_assembly.cpp)先将各质量单元变换到车体坐标系 B，再按平行轴定理合并。B 系 X 向前、Y 向左、Z 向上，位置以固定原点 O 表示，内部使用 SI。预览取整车锁轮惯量张量在质心处的 ZZ 分量，不重复添加轮组惯量或载荷。

[makeAssemblyPreview](../src/assembly_dynamics.cpp) 取前、后轴接地点的纵坐标和道路高度，使用同一份数据构造 [ExtendedExperiment](../src/extended.cpp)。

| 量 | 计算关系 |
| --- | --- |
| 质心到前、后轴的距离 | `a = x_front − x_cg`，`b = x_cg − x_rear` |
| 轴距、质心离地高 | `L = a + b`，`h = z_cg − z_road` |
| 前、后轮距 | 各轴分别取 `y_left − y_right` |
| 水平路面静态法向支承 | 前轴 `m g b / L`，后轴 `m g a / L`，方向为接地点处的 +Z，单位 N |
| 轮速和旋转动能 | 使用有效滚动半径，每轴自转惯量为该轴两轮自转惯量之和 |

运动中的轴荷由求解器用轮胎接触力计算。输出中 `initial_*_normal_n` 是初始支承，`front_normal_n` 和 `rear_normal_n` 是结束时的支承。车速、纵向加速度和横摆角速度均为 1 秒末瞬时值。燃油示例可能正在换挡，`torque_cut` 表示当时是否断扭。

## 可复现的配重比较

[变体测试](../tests/assembly_dynamics_tests.cpp)在电驱夹具上新增 100 kg 的点质量，Y 为 0，Z 为 0.8 m。末条 CTest 命令会打印三组结果。下表为 Windows 本地运行的舍入值，仅适用于此假设工况。

| 布置 | 总质量 kg | 初始前轴支承 N | 横摆惯量 kg·m² | 末速度 m/s | 末横摆角速度 rad/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原装配 | 1200 | 6584.465 | 2530.667 | 10.17317 | 0.032855 |
| 配重 X 为 +0.8 m | 1300 | 7425.035 | 2594.769 | 10.00238 | 0.031274 |
| 配重 X 为 −0.8 m | 1300 | 6864.655 | 2584.923 | 10.00278 | 0.033150 |

同一配重前移 1.6 m 时，前轴支承增加 `100 × 9.80665 × 1.6 / 2.8 = 560.38 N`，后轴减少同样大小。测试还检查整车平移不改变响应，前轮位置变化会同时更新轴距、轮距与横向参数。

## 使用边界

- 固定平路、干地、初速 8 m/s、油门 0.4、前轮左转 0.01 rad、步长 0.001 s、时长 1 s。仅从已安装实例识别纯电驱或纯燃油类别。动力曲线、扭矩分配、轮胎和侧倾刚度分配沿用假设演示。缺少驱动类别或同时出现两类时拒绝计算。
- 该降阶模型要求共面接地、同轴两轮 X 对齐、正轮距、质心在两轴之间且高于路面、两轴中线均经过质心的横向位置。车轮自转轴须沿 +Y，四轮有效半径相同，前后轴自转惯量总和相同。几何等值判断使用对应 SI 量或轴向分量的绝对容差 `1e-9`，其余范围由 Extended 原有校验约束。偏载或斜置车轮等不支持的输入会被拒绝。
- 简化轮组只读取已给出的自转惯量。若提供转子分解，须四轮完整并通过原有校验。完整多体求解仍须单独满足其准入条件。该预览不执行输入定义声明的求解器、端口或联合热电模型。
- 预览关闭气动力，不读取外形、风洞数据、气动图或 CFD。未来有同配置的实验室或车厂数据时再单独评估接入。现有手工气动输入和历史回放保持原逻辑。
- [旧演示几何差异](../tools/qa/physics_core/p4_geometry/README.md)仍保留在原入口。预览统一几何，沿用线性横向模型和准静态载荷转移。[纵横向轮胎力仍未共享同一个附着预算](../tools/qa/physics_core/p2_combined_grip/README.md)。不能据此预测极限操稳、轮胎离地后的运动或实车安全性。工况来源为 `assumed`，科学状态为 `unvalidated`。
