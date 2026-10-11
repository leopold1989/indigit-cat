# 数字汽车 · C++ M0 原型

当前交付是 **未校准、假设参数的直线降阶演示**，不是 PRD 中的完整科研平台，也不是 BMW 330i / Tesla Model 3 的厂家模型。

## 运行

本机已安装项目隔离的 Qt 6.8.3 / MinGW 13.1.0、CMake 3.31.6 和 Ninja。重新打开窗口：

```powershell
.\tools\run.ps1
```

或直接打开 `build\vehicle_desktop.exe`。界面可选择燃油/电动示例、加速/滑行/制动，调整初始配置，运行、暂停、单步、重置、旋转/缩放相机和导出 CSV。运行期间配置冻结；修改配置需重置为新实验。默认实验 60 s、固定物理步长 1 ms，计算落后时不丢物理步骤。

新环境需 Python 3.12、网络访问及空闲 `V:` 盘符：

```powershell
.\tools\setup.ps1
.\tools\build.ps1
.\tools\run.ps1
```

`setup.ps1` 从 Qt 官方下载源安装固定版本的开发 SDK，工具位于 `tools\qt`，Python 依赖位于 `tools\.venv`，不修改系统 PATH。`build.ps1` 使用 `subst` 将当前目录映射到 `V:`，并设置 GCC 的搜索前缀，规避 MinGW 链接器对中文 SDK 路径的限制。该映射保留供增量构建；不使用时可执行 `subst V: /D`，只移除映射，不删除文件。正式发行前仍须完成依赖许可证、部署和安全更新评估。

## 无界面计算

GUI 和 CLI 共用 `vehicle::Experiment`，CLI 不加载 Qt：

```powershell
.\build\vehicle_cli.exe --powertrain electric --duration 10 --output build\electric.csv
.\build\vehicle_cli.exe --powertrain combustion --duration 10 --output build\combustion.csv
.\build\vehicle_cli.exe --throttle 0 --brake 0.7 --initial-speed 27.7777777778 --duration 10 --output build\braking.csv
```

CSV 注释记录固定配置、来源 `assumed`、模型版本、单位、坐标、积分器和未验证状态；每个接受步写入一行。CLI 必须指定输出文件，错误返回非零，失败的文件可能不完整；GUI 导出要求先暂停，并以临时文件原子提交。CSV 不是完整实验包，不支持回放、重算导入、HDF5 或哈希校验。

## 已实现边界

| 部分 | 当前能力 |
|---|---|
| 物理 | 平路前向 1 自由度、相对风二次阻力、滚阻、静态重力/支承、共享附着力预算 |
| 动力 | 假设电动恒扭矩/功率上限；假设燃油扭矩查表/固定传动比，不含换挡、离合器 |
| 数值 | 无副作用模型评估、固定网格隐式中点、停止事件处理、接受步提交功/耗散 |
| 界面 | Qt Widgets + 自定义 OpenGL 示意车、车轮动画、载荷箭头、速度曲线、计算速度和有效性标识 |
| 数据 | 配置冻结、显示最新快照、全部接受步的有界内存记录、CSV 导出 |

**未实现**：六自由度、轮胎滑移/联合滑移、悬架与接触求解、坡道/转弯/侧风横向响应、再生制动、电池/SOC、燃油消耗、Chrono、VTK、CFD、正式车辆数据、完整实验包与录像式回放。

动力、制动和滚阻是沿 X 的聚合载荷，重力和静态支承沿 Z，箭头参考点为示意质心。能量预算仅覆盖平动动能、外部输入功和机械耗散，不包含车轮惯量或电池/燃油储能。参数来自代码中的显式假设，不从现有 `car-data` 目录自动选取或拼接未冻结车型数据。

## 验证

```powershell
.\tools\build.ps1
# build.ps1 创建 V: 映射后：
Set-Location V:\
.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^physics\.constant_acceleration$'
.\build\vehicle_tests.exe convergence
```

现有 CTest 覆盖解析匀速/恒加速、滑行能量、制动/静止、顺风符号、步长细化、可复现性、非法配置、生命周期、终止时间/功率关系、附着预算、双动力模型、失败原子性，以及 CLI 导出/非法输入。它们只证明测试工况下的软件与简化模型性质，**不等于整车科学验收**。

收敛检查包含光滑工况及跨越扭矩/功率分段点的工况，最后两级差值保留 PRD 的 ≤1% 门槛。分段点附近存在非单调细化，测试显式输出 `UNVALIDATED` 诊断；不声称整个适用域已验证收敛阶。尚未测定 1080p 帧时间 P95、10 分钟实时性和响应 P95。

桌面烟雾检查会实际创建窗口、运行、暂停、单步，并导出截图、CSV 和诊断后退出：

```powershell
$p = Start-Process .\build\vehicle_desktop.exe -ArgumentList '--smoke-dir','V:\build\smoke' -Wait -PassThru
$p.ExitCode
```

实现与后续科学验收契约见 `docs\PRD.md`、`docs\ARCHITECTURE.md`。M0 中 Qt/VTK 对比、Chrono 后端和外部 CFD 通路尚未完成，不能把此原型标为完整 M0 验收通过。
