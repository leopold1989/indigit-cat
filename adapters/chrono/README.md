# Chrono 多体后端适配器检查（M0 决策门证据）

> 以下 compiled-verified 指 2026-10-11 的独立 MSVC 工程记录，并非当前应用或当前机器复跑。执行前先读 [ENVIRONMENT](../../docs/ENVIRONMENT.md) 的工具路径与 Eigen 身份限制；此目录未接入主应用。

**状态：已编译验证（compiled-verified）；未接入应用（IDynamicsBackend 适配层待开发）。**

目的：为 ARCHITECTURE §12 的 M0 决策门——"Chrono 单车约束/轮胎、Windows 构建"——提供
可复现证据。本目录是**独立 MSVC 工程**，与 MinGW 原型构建完全隔离（禁止 MSVC/MinGW 混链）。

## 内容

- `vehicle_backend.hpp`：与呈现无关的最小快照契约（时间/位置/车速/加速度/横摆/四轮转速与
  法向载荷），SI、世界系 Z 上、车体 X 前（与 ARCHITECTURE §4.2 一致）；未来映射到
  `IDynamicsBackend`——本检查不依赖 Qt。
- `vehicle_backend.cpp`：加载 Chrono 官方 **BMW E90** 模型 + **TMeasy** 轮胎 + 刚性地形；
  轮速取 `ChSuspension::GetAxleSpeed`，轮荷取 `ChTire::ReportTireForce().force.z`。
- `vehicle_backend_main.cpp`：无头 CLI，逐步写 CSV，打印摘要，失败非零退出。

## 构建与运行

```powershell
# 构建（MSVC；自动定位 vcvars64）
.\tools\build-msvc.ps1 -Component chrono

# 运行（需要 Chrono DLL 目录在 PATH，并设置数据目录）
Set-Location V:\build-msvc\chrono
$env:CHRONO_DATA_DIR = 'V:\tools\thirdparty\chrono-msvc-install\data'
$env:PATH = "V:\tools\thirdparty\chrono-msvc-install\bin;$env:PATH"
.\vehicle_chrono_check.exe --duration 5 --output accel.csv
.\vehicle_chrono_check.exe --duration 6 --brake-at 4.0 --brake 0.8 --output brake.csv
.\vehicle_chrono_check.exe --duration 6 --steer-at 3.0 --steer 0.05 --output steer.csv
```

## 验证证据（2026-10-11）

| 场景 | 结果（exit=0） |
|---|---|
| 直线加速 5 s（1 s 起 throttle 0.6） | 末速 12.088 m/s；末加速度 2.142 m/s²；四轮法向载荷合计 18748 N（≈1911 kg 当量） |
| 加速后制动（4 s 起 brake 0.8） | 末速 ≈0（-0.14 m/s 残余爬行）；**前轴荷 7273→11504 N（+4231），后轴 11438→7254 N（−4184）**，总量近似守恒 |
| 转向（3 s 起 0.05 rad） | 横摆角 0.262 rad，说明转向/轮胎横向力链路工作 |

下采样证据：`evidence/brake-downsampled.csv`（每 100 步 1 行）；
**全分辨率证据：`evidence/brake.csv`**（制动场景全部接受步，上表载荷转移数字可直接复现：
t=3.5 s 时前 7273/后 11438 N，t=4.8 s 时前 11504/后 7254 N）。

## 已知限制（勿过度解读）

- 使用 Chrono 官方 **BMW E90** 模型（借作基线参考），**不是** PRD 基线的 BMW 330i（G20）；
  参数未冻结、未标定，未与任何实测数据比对。
- 加速度为车速差分；横摆存在小幅数值漂移（直线工况末 yaw ≈ -0.02 rad）未单独核实。
- 未接入应用（无状态回滚/能量提交/命令边界）；属于后续实现，见 ARCHITECTURE §4.1/§5。
- 通过本检查**不等于**任何科学验收（PRD §7 门槛未触及）。
