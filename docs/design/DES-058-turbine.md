# REQ-056 风洞入口涡轮展示

本增量独占 `src/vehicle_scene.cpp`、`src/vehicle_scene.hpp` 与本文。对应 REQ-056 §3，遵守 DES-058-unified-workbench 的展示边界。

## 实现设计

原创程序化工业风扇，环形厚机壳、双端法兰与螺栓、七片有后掠与桨距变化的叶片、轮毂、固定稀疏护网、支撑与底座。无外部资产、厂家 CAD 或新增依赖。全部尺寸为 `assumed` 展示米制几何；外径 3.30 m、机壳长 0.70 m、轴心高 1.70 m，和已有宽 6.8 m、高 3.2 m 的开放风洞展示比例相配。

以当前烟雾 FlowInput 的有符号 XY 气流方向为轴，轴心置于上游 6.15 m；反向气流将设备移至相反入口，横风随 XY 方向转动。有效零流时保留默认 +X 入口的静止设备；无效运动输入传空 FlowInput，不伪造有效气流。烟雾与车辆原几何、相机预设、科学色标及阈值不变。

叶片相位使用已有烟雾快照时间，展示频率固定 0.18 cycles/s，仅为视觉节奏，非风机转速或基于风速的工程映射。输入时间不变时图像保持静止，零气流不随时间转动；仅烟雾模式隐藏全部设备，风洞关闭时不绘制设备。没有新计时器或 GPU 资源所有权，不增加力、压力、功率、累计能量或求解器输入。

风洞非隔离画面始终注明“涡轮示意 · 非 CFD / 实体设备模型”。该标记与烟雾原有非 CFD 说明共同保留；关闭 HUD 不会把示意变成设备仿真。

## 原生验证入口

`vehicle_desktop.exe --tunnel-qa-dir <新的空输出目录> --tunnel-qa-case turbine`

复用现有 QA 的进程/二进制身份记录与目录所有权保护。输出 `turbine.json` 的 `passed`、`scope` 和十个 `frames`，每帧含 `name`、`png`、`visible`、`moving`、`phaseRad`、`upstreamX`、`upstreamY`、`illustrativeOnly`。同名 PNG：

- turbine-forward、turbine-paused：正向上游、暂停像素一致。
- turbine-rotor-start、turbine-rotor-next：关闭烟雾，两时刻纯转子像素变化。
- turbine-reverse、turbine-crossflow：反向与横风上游位置符号。
- turbine-zero、turbine-zero-next：有效零流动，两时刻像素一致。
- turbine-smoke-only、turbine-off：隔离模式/关闭风洞隐藏设备，隔离模式保留 enhanced 烟雾。

每次抓图检查接受快照未修改；不以截图或 QA 冒充科学验证。测试注册与中央 CMake 由 root 独占集成。

## 验证记录

2026-10-29，固定 CMake 3.31.6 / MinGW GCC 13.1.0 / Qt 6.8.3 / clang-format 23.1.3；共享 SDK 只读，独占输出为主检出的 `build/ui-refresh-20261029/turbine/`，没有重映射 V:。

- `cmake --build <上述输出> --target vehicle_desktop format-check --parallel 2`：退出 0，全工程格式检查通过。
- `tests/run_visible_native_qa.ps1` 启动 `vehicle_desktop.exe --tunnel-qa-dir <输出>/qa-001 --tunnel-qa-case turbine`：退出 0；`qa-001/turbine.json` 的十帧通过，`native-start.json` 固定实际二进制 SHA-256 为 `1089db5c5bfca3607286e786604899215933e970b070b25a496fc897f2882cc0`，`native-process.json` 确认 Normal 窗口、退出 0、无超时/强杀。
- `ctest --test-dir <上述输出> -R '^scene.smoke_qt_(hud|presentation)$' --output-on-failure`：2/2 通过，12.81 s。呈现原件 `tunnel-qt/presentation-7188138ad75b/`，HUD 原件 `tunnel-qt/hud-a10549d2e2bc/`，详细 CTest 记录 `Testing/Temporary/LastTest.log`。
- 已人工读取新二进制的正向、反向和仅烟雾截图：涡轮机壳/轮毂/叶片可见，反向设备位于另一侧上游，仅烟雾没有设备；底部原有两行与新增第三行说明无重叠。整机完整展示的涡轮 QA 使用显式 18 m 距离；保留六个原有近距离车辆检查预设，用户可沿既有缩放操作查看完整入口设备。
- `git diff --check`：退出 0。未安装任何依赖；未修改或注册中央测试，交 root 集成。

环境过程保留实际限制：外部 Python/clang-format 的原位替换曾返回 Permission denied，改为 PowerShell 明确 UTF-8 落盘；一次在本实例旧 Ninja 尚未结束时重新配置导致日志重整失败，之后串行构建退出 0。没有修改 ACL，也没有将这些过程失败计为通过。

跨家族独立复核与科学验收尚未执行；上述结果仅建立合成输入下的软件展示行为，不建立风机工程有效性或车辆科学精度。

## root 集成补充

已注册 `scene.smoke_qt_turbine`，验证报告及十个真实 PNG。主窗口既有全景按钮现为「风洞总览」，相机距 18 m、俯仰 18°，原六个检查预设不变；实际窗口截图确认入口设备、整车和尾迹同时可见。图例统一为正文 11 pt，并按字体行距计算高度，明确写「涡轮示意 · 非 CFD / 非实物模型」。最终二进制与原生结果见 [交付记录](UI-REFRESH-2026-10-29.md)。
