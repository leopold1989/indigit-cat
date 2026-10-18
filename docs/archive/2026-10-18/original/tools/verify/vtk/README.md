> HISTORICAL SNAPSHOT / 历史原文：`tools/verify/vtk/README.md` @ `8752261`. [归档说明](../../../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# VTK 显示路线验证（M0 决策门证据）

**状态：已编译验证（compiled-verified）——帧预算/线程安全/部署三项证据齐备；未接入应用。**

对应 ARCHITECTURE §12 决策表 "Qt + VTK：帧预算、线程安全更新、部署"。

## 工程

- 独立 MSVC 工程（`CMakeLists.txt`），与 MinGW 原型隔离；构建入口
  `.\tools\build-msvc.ps1 -Component vtk`。
- `src/vtkqt_snapshot_bench.cpp`：基准（本次决策的主要证据）
- `src/vtkqt_demo.cpp`：最小 Qt+VTK 集成（真实窗口 + 截图）
- `src/vtk_render_demo.cpp`：独立 VTK 窗口（历史证据；本机自建 wgl 上下文路径存在
  GL 函数初始化问题，见"遗留问题"）

## 验证结果（2026-10-11，640×400 窗口，600 帧，快照生产 1 kHz）

| 指标 | 数值 |
|---|---|
| frame ms mean | 7.494 |
| frame ms P50 | 6.795 |
| **frame ms P95** | **9.440**（复跑 10.019；两次均 ≤ 16.7 ms 目标，PRD §6.1） |
| frame ms max | 472.0 / 364.9（首帧/窗口创建离群，正式验收中应剔除预热帧） |
| 生产者发布数 | 4791（1 kHz 运行 ~4.8 s，无阻塞） |

- **线程安全**：生产者线程只写 mutex 保护的"最新快照槽"；VTK 对象仅在 GUI 线程访问，
  每帧只更新 actor 变换（不重建渲染管线）。
- **部署**：复制 `vtkqt_snapshot_bench.exe` + VTK DLL 到干净目录，`windeployqt` 补齐 Qt
  运行库后，从该目录直接启动成功（exit=0），产出 CSV+PNG。

证据：`evidence/vtk_snapshot_bench.csv`（逐帧）、`evidence/vtk_snapshot_bench.png`（画面）。

## 结论与限制

- 结论：VTK 路线的帧预算在该简化场景下**满足 P95 ≤ 16.7 ms**；建议维持 ARCHITECTURE
  §2.1 的"推荐候选"，但最终冻结仍取决于真实车辆网格/场数据场景（本基准仅单 actor）。
- 未做：多视图、场数据切片、真实车辆网格量级；正式验收需按 PRD §6.1 固定参考机与场景。
- 遗留问题：不经 Qt 的独立 VTK 窗口路径在本机报 `Failed to initialize OpenGL functions`
  并崩溃（QVTK 路径不受影响）；应作为 QTBUG/驱动问题单独排查，不阻塞 Qt 集成路线。
