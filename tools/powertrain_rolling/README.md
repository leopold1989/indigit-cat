# REQ-041 本地固定后驱滚动复现

这组标准库 Python 工具只调用本项目实际 `vehicle_cli.exe`，不下载、不运行 MATLAB、不调用模型。
采用 EPA 2016 Honda 1.5L L15B7 Tier 2 Version 2018-05 拼接燃油图的窄域，车辆是显式假设通用平台。
不是 BMW / Tesla / Honda 整车模型；冷机、起步、怠速耦合、换挡、完整循环油耗及电池侧电耗未验收。

## 已执行入口

从仓库根目录用已安装工具运行。每次输出使用新的目录；拒绝覆盖已有输入、构建和记录。
Windows MinGW 需要**已经核对指向同一仓库的 ASCII 路径**。本机 W: 已存在，本工具不创建或重映射驱动器。
不能把 `Path.resolve()` 后的 Unicode 路径送给 MinGW 链接器；构建入口保留 ASCII alias。

```powershell
tools/.venv/Scripts/python.exe -m unittest discover -s tests/powertrain_rolling -v
tools/.venv/Scripts/python.exe -m tools.powertrain_rolling build --source W:/ --out W:/build/<new-build> --headless
tools/.venv/Scripts/python.exe -m tools.powertrain_rolling prepare --map-zip build/powertrain-rolling-req041/source/map.zip --test-zip build/powertrain-rolling-req041/source/test-data.zip --out car-data/powertrain/<new-inputs>
tools/.venv/Scripts/python.exe -m tools.powertrain_rolling run --inputs car-data/powertrain/<new-inputs> --solver W:/build/<new-build>/native/vehicle_cli.exe --build-receipt W:/build/<new-build>/build-receipt.json --out car-data/powertrain/<new-run>
```

`build` 记录真实配置/编译命令、工具版本/哈希、Git HEAD/dirty diff、原生源码前后哈希、二进制/Cache/Ninja 哈希。
`--headless` 只关闭 Qt；不代替 Qt 验收。`prepare` 校验固定源 ZIP/member、CRC、安全成员路径、literal 数组及 381 行 XLSX 同源一致性，记录源 token/行/单元格。
`run` 核对准备工具/输入/原生源码/solver 身份，执行 3 个 2 秒实验及 3 次原生 replay；再核对端口功、车体加速度、直接率和库存。
成功总结在最后身份检查之后写入。原生 replay 的临时目录需要正常文件创建/rename 权限；沙箱拒绝时记录失败并使用正式审批，不更换路径绕过限制。
二进制 DLL 搜索路径来自构建回执的 MinGW 和项目 Qt 目录，不依赖全局安装。

## 数据与边界

- 官方源 URL、哈希及许可状态见 [复核记录](../../docs/evidence/POWERTRAIN-ROLLING-001.md)。不重复下载可靠本地原件。
- `engine.fuel_map_gps` 是 g/s、31 扭矩行 ×22 角速度列；转为 speed-major 后只乘一次 0.001。运行时配置的 originalUnits/siUnits 描述**已规范化的 SI 表**，原生单位与变换另在 sourceReference/transcript 明示。
- 正功 1500–3000 rpm、40–100 N·m 中的原节点构成实际支撑域（精确端点见输入）；支撑角点在正稳态凸包及 WOT/min 包络内。凸包不是 EPA 认证域，也不能证明拟合图格内均为实测。
- WOT 包络来自 EPA；比例控制 u∈[0.25,0.35] 是 assumed，非实测节气门响应。传动比6、效率、质量/轮胎/温度和初态均为假设夹具。
- 源试验含皮带附件，发电机无励磁/无电输出；本实验额外外部轴端附件0 W，不表示源发动机附件损耗为零。
- 350 K 仅地图 bookkeeping 标签，未验证热响应。固定质量、开放机械账本；无燃油化学能闭合。
- 三档公共步 h=.002、h/2=.001、h/4=.0005 s；内部最大步=.001 s。因此末两级一致性不证明全域阶数。末两级归一化差≤1%，尺度 m、m/s、.001 kg、J；不把 2 秒实验替代 10 秒/完整循环验收。
- 源包含拟合、补点和估计高负荷区域；`estimated`，非逐点 `measured`。同源 XLSX 比对不是独立验证集。

原件及完整派生数据仅本地研究；EPA 支持模型/分析/出版复用并要求引用，尚未确认统一开源或无限制商业再分发许可。不要将 ZIP、完整地图或本地实验归档自动推送/外发，不标 MIT/CC0。
引用：US EPA NVFEL NCAT, *2016 Honda 1.5L L15B7 Engine Tier 2 Fuel – ALPHA Map Package*, Version 2018-05, 2018。

2026-10-26 归档：`car-data/powertrain/req041-close-20261026-v1/`；最新有效 `inputs-03`、`rolling-02`、`rejections-04`。
工程执行完成；异家族把关与独立实车验证 pending/unvalidated。
