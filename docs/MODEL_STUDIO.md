# Qt 造型与发动机工作台

本页说明 Qt 桌面参考入口。在主程序顶栏选择 **造型与发动机**，或运行 `vehicle_desktop.exe --model-studio`。浏览器入口和独立展示导出器见 [Three.js 工作台的 /studio](THREE_WORKBENCH.md#studio)。两边的教学运动都不改变实验参数或工程网格。

## 如何检查

1. “查看对象”选择燃油版或电动版完整车身。拖动旋转、滚轮缩放；用“观察方向”查看正交前/后/侧/顶视图。
2. 选择“中性灰”检查曲面高光，选择“线框”检查采样；用机盖滑块查看铰链开启和内部机舱。
3. 选择“I4 发动机 · 独立总成”，切换装配、检视、剖切、爆炸视图。装配态可观察外部传动轮旋转，检视态可观察拆盖后的凸轮、气门和弹簧，剖切/爆炸态可查看活塞连杆。
4. 拖动 0–720° 滑块定位，选择 5/15/30 RPM 教学速度后播放；默认 15 RPM。这是放慢的教学时钟，不是车辆求解器的发动机转速。暂停保持当前相位；90° 单步先暂停再前进。切换结构或查看对象会暂停。
5. 剖切/爆炸态可打开或关闭进气、排气和点火流程提示。旋转件与提示共用同一教学相位；色彩和运动只说明事件次序，不表示真实燃烧、温度、流量或 CFD 结果。底部文字显示每缸所处冲程。
6. “保存视图与身份 JSON”输出当前视口 PNG 和同名 `.png.json`。元数据包含展示资产身份、教学速度、过程提示开关及 assumed / unvalidated。两个文件不是跨文件原子事务，保存报错后需检查输出是否齐全。
7. 从主程序进入时，“返回仿真工作区”关闭工作台并保留原实验；独立启动时显示“关闭工作台”。小窗口侧栏可向下滚动；教学大字仍可使用。

新模型由代码生成，无厂家 CAD 或下载资产。燃油版和电动版共用原创外观；电动版隐藏尾管并显示电驱机舱示意。I4 是独立教学总成，不是当前车辆动力学基线的替换。工作台没有 CFD 压力导入入口。

## 构建与运行

依照 [ENVIRONMENT](ENVIRONMENT.md) 安装固定 Qt 6.8.3 / MinGW 13.1.0 / CMake 3.31.6。从有项目 `tools/` 的仓库根目录执行；独立 worktree 将 `$studioSdk` 指向同一已核实 SDK，不重新安装或修改盘符映射：

```powershell
$studioSdk = (Resolve-Path ./tools).Path.Replace('\', '/')
$studioBuild = Join-Path (Get-Location) 'build/studio'
New-Item -ItemType Directory -Force -Path "$studioBuild/tmp" | Out-Null
$env:TEMP = "$studioBuild/tmp"
$env:TMP = $env:TEMP
$env:PATH = "$studioSdk/qt/6.8.3/mingw_64/bin;$studioSdk/qt/Tools/mingw1310_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = "$studioSdk/qt/Tools/mingw1310_64/lib/gcc/"
$env:QT_PLUGIN_PATH = "$studioSdk/qt/6.8.3/mingw_64/plugins"
$env:QML2_IMPORT_PATH = "$studioSdk/qt/6.8.3/mingw_64/qml"
& "$studioSdk/.venv/Scripts/cmake.exe" -S . -B $studioBuild -G Ninja -DCMAKE_BUILD_TYPE=Release -DVEHICLE_DESKTOP=ON -DBUILD_TESTING=ON "-DCMAKE_CXX_COMPILER=$studioSdk/qt/Tools/mingw1310_64/bin/g++.exe" "-DCMAKE_MAKE_PROGRAM=$studioSdk/.venv/Scripts/ninja.exe" "-DCMAKE_PREFIX_PATH=$studioSdk/qt/6.8.3/mingw_64"
& "$studioSdk/.venv/Scripts/cmake.exe" --build $studioBuild --target vehicle_desktop vehicle_studio_model_tests --parallel 2
& "$studioSdk/.venv/Scripts/ctest.exe" --test-dir $studioBuild -R '^scene\.studio_model$|^desktop\.(model_studio|inspection_qa)$' --output-on-failure -j1
Start-Process -FilePath "$studioBuild/vehicle_desktop.exe" -ArgumentList '--model-studio' -WindowStyle Normal
```

保持 `GCC_EXEC_PREFIX`，避免 MinGW 在中文 SDK 真实路径下无法定位 `crt2.o` / 系统库。格式检查使用 ENVIRONMENT 指定的 clang-format 23.1.3，可在配置时通过 `CLANG_FORMAT_EXE` 指定已验证的安装路径，再执行 `cmake --build <build> --target format-check`。构建前关闭该构建路径的程序，避免 Windows 锁定 exe；不终止其他工作树的程序。二进制留在 build 目录，选择的验收证据按 manifest 归档。

## 分级细节与性能方法

当前以静态 OpenGL 显示列表缓存车身、车轮与总成；剖切只重绘运动件。模型改变不触发仿真步骤。未来低配置档优先减少不可见螺栓、弹簧采样及轮毂径向分段，保留轮廓、轮拱和教学关键零件；近景档保留现有分段。未把这个分档方案冒充已实现的自动 LOD。

性能需要在固定 GPU/驱动、窗口分辨率与视图下测量。导出的 `lastPaintCpuMs` 只描述最近一次 CPU paint，不能换算为端到端 FPS，也不是 GPU 时间。完整测量应预热后对旋转整车、开盖机舱、播放剖切三个状态分别采样，报告 p50/p95、帧间隔和丢帧；不能由单张截图宣称帧率达标。

初版工程验收见 [MODEL-STUDIO-001](evidence/MODEL-STUDIO-001.md)，包含当时机器与原始路径；五轮 UI 复查见 [REV-078](reviews/REV-078.md)。新增运动范围见 [REQ-057](requirements/REQ-057.md) 与 [DES-059](design/DES-059-engine-visual.md)。原始假设尺寸和技术边界见 [DES-056](design/DES-056-model-studio.md)，不因视觉增强升级为科学验证。
