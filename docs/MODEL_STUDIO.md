# 造型与发动机工作台

入口：主程序顶栏 **造型与发动机**。也可用 `vehicle_desktop.exe --model-studio` 单独启动。

## 如何检查

1. “查看对象”选择燃油版或电动版完整车身。拖动旋转、滚轮缩放；用“观察方向”查看正交前/后/侧/顶视图。
2. 选择“中性灰”检查曲面高光，选择“线框”检查采样；用机盖滑块查看铰链开启和内部机舱。
3. 选择“I4 发动机 · 独立总成”，切换装配、检视、剖切、爆炸视图。检视态静态显示拆盖后的凸轮、气门和弹簧。
4. 剖切和爆炸状态可拖动 0–720° 滑块，或开启 15 RPM 教学演示。停止后保持当前位置；底部显示每缸所处冲程。
5. “保存视图与身份 JSON”输出当前视口 PNG 和同名 `.png.json`。身份声明写明 assumed、unvalidated，与求解器数据分离。
6. 从主程序进入时，“返回仿真工作区”关闭工作台并保留原实验；独立启动时显示“关闭工作台”。小窗口侧栏可向下滚动。

新模型由代码生成，无厂家 CAD 或下载资产。燃油版和电动版共用原创外观；电动版隐藏尾管并显示电驱机舱示意。I4 是独立教学总成，不是当前车辆动力学基线的替换。工作台没有 CFD 压力导入入口。

## 本机构建与路径

- 源码：`C:/Users/94720/.codex/worktrees/vehicle-view-20261027`
- 分支：`feat/sculpted-body-teaching-engine-20261027`
- 构建：源码目录下 `build-view`
- 程序：`build-view/vehicle_desktop.exe`
- 检查图与 JSON：`build-view/model-studio-qa/`
- 环境：Qt 6.8.3 / MinGW 13.1.0 / CMake 3.31.6。复用既有 `R:` → `D:/数字汽车/tools`，使用前核对映射，不覆盖其他盘符。

PowerShell 命令（从源码目录执行）：

```powershell
$env:PATH = "R:\qt\6.8.3\mingw_64\bin;R:\qt\Tools\mingw1310_64\bin;$env:PATH"
$env:GCC_EXEC_PREFIX = 'R:/qt/Tools/mingw1310_64/lib/gcc/'
$env:QT_PLUGIN_PATH = 'R:\qt\6.8.3\mingw_64\plugins'
$env:QML2_IMPORT_PATH = 'R:\qt\6.8.3\mingw_64\qml'
rtk R:/.venv/Scripts/cmake.exe --build build-view --target vehicle_desktop vehicle_studio_model_tests --parallel 6
rtk R:/.venv/Scripts/ctest.exe --test-dir build-view -R studio --output-on-failure
rtk powershell -NoProfile -Command "Start-Process .\build-view\vehicle_desktop.exe -ArgumentList --model-studio"
```

首次配置在上述环境变量设置后执行：

```powershell
rtk R:/.venv/Scripts/cmake.exe -S . -B build-view -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=ON -DBUILD_TESTING=ON -DCMAKE_CXX_COMPILER=R:/qt/Tools/mingw1310_64/bin/g++.exe -DCMAKE_MAKE_PROGRAM=R:/.venv/Scripts/ninja.exe -DCMAKE_PREFIX_PATH=R:/qt/6.8.3/mingw_64 -DCLANG_FORMAT_EXE=R:/llvm/bin/clang-format.exe -DCLANG_TIDY_EXE=R:/llvm/bin/clang-tidy.exe
rtk R:/.venv/Scripts/cmake.exe --build build-view --target format-check
```

依赖来源按 `docs/ENVIRONMENT.md`。不能删掉 `GCC_EXEC_PREFIX`，否则 MinGW 可能回落到中文 SDK 真实路径，出现 `crt2.o` / 系统库无法定位。构建前关闭这个路径的程序，避免 Windows 锁定 exe；不终止其他工作树的程序。`build-view/` 已忽略，不应提交二进制和检查截图。

## 分级细节与性能方法

当前以静态 OpenGL 显示列表缓存车身、车轮与总成；剖切只重绘运动件。模型改变不触发仿真步骤。未来低配置档优先减少不可见螺栓、弹簧采样及轮毂径向分段，保留轮廓、轮拱和教学关键零件；近景档保留现有分段。未把这个分档方案冒充已实现的自动 LOD。

性能需要在固定 GPU/驱动、窗口分辨率与视图下测量。导出的 `lastPaintCpuMs` 只描述最近一次 CPU paint，不能换算为端到端 FPS，也不是 GPU 时间。完整测量应预热后对旋转整车、开盖机舱、播放剖切三个状态分别采样，报告 p50/p95、帧间隔和丢帧；不能由单张截图宣称帧率达标。

本轮工程验收见 `docs/evidence/MODEL-STUDIO-001.md`；假设尺寸、零件层级和技术边界见 `docs/design/DES-056-model-studio.md`。
