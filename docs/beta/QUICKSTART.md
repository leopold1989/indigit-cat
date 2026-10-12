# 快速上手（约 15 分钟）

> 提示：本软件**所有参与仿真计算的**车辆参数为**假设值（assumed）**（`data\baseline\` 的基线参数文件尚未接入动力学），所有结果**未验证（unvalidated）**，只用于教学与方法演示，不代表任何真实车型的性能。

## 1. 安装（2 分钟）

1. 解压 `DigitalVehicle-<版本>-win64.zip` 到任意目录（路径可含中文）。不需要安装 Qt、编译器或 Python。
2. 目录结构（主要部分）：

| 路径 | 内容 |
|---|---|
| `bin\vehicle_desktop.exe` | 桌面端（3D 显示 + 曲线） |
| `bin\vehicle_cli.exe` | 命令行（无界面计算、导出、复现） |
| `data\baseline\` | 基线参数文件（带来源等级；**尚未接入动力学**） |
| `examples\` | 示例循环工况与示例气动图（合成/假设数据） |
| `docs\beta\` | 本材料包 |
| `README-BETA.md` | 内测说明（先读） |
| `VERSION.txt` | 版本与提交号（反馈时请附上） |
| `LICENSES-PENDING.txt` | 第三方许可证待审说明 |

以下命令都在解压目录下用 PowerShell 执行。

## 2. 第一次运行（5 分钟）

1. 双击 `bin\vehicle_desktop.exe`。
2. 左侧选择"动力：电动"，场景"加速"，点**运行 / 继续**。
3. 观察：车速曲线、受力箭头、轮胎温度配色。窗口顶部（标题与橙色警示条下方）始终显示**"科学验证状态：未验证（unvalidated）"**。
4. 点**数据来源账本**：每个参数都标有来源等级；当前全部为 `assumed`。
5. 点**暂停**，再点**单步 1 ms**：物理时间只前进 1 ms，与画面刷新无关。

预期：画面流畅，暂停后时间不再变化。若窗口无法打开，请记录 `VERSION.txt` 与显卡型号，填入反馈表"安装与启动"一节。

## 3. 导出（3 分钟）

桌面：暂停后点**导出完整步记录 CSV**，保存为 `my-run.csv`。同目录会生成 `my-run.csv.manifest.json`（实验清单）。

命令行：

```powershell
.\bin\vehicle_cli.exe --model extended --powertrain electric --duration 10 --output ev.csv
```

预期输出含 `scientific validation: UNVALIDATED`，并生成 `ev.csv` 与 `ev.csv.manifest.json`。CSV 开头的 `#` 注释行写明模型版本、参数、单位、坐标系与"未验证"状态。

## 4. 复现（3 分钟）

```powershell
.\bin\vehicle_cli.exe --replay ev.csv.manifest.json
```

预期：`hash_matches=1`、`max_normalized_difference` ≤ `1e-06`，结尾为 `-> REPRODUCED`。
然后用记事本改动 `ev.csv` 中任意一个数字再执行一次：预期哈希不一致，复现失败。

> 复现只证明"同一程序、同一输入得到同一结果、数据未被改动"，**不证明结果与真车一致**。

## 5. 下一步

- 学生实验：`LAB-01-ice-vs-ev.md`。
- 反馈：`FEEDBACK_FORM.md`（约 10 分钟）。
