# 风洞工况、实测切片和圆角场景交付记录（2026-10-30）

对应 [REQ-058](../requirements/REQ-058.md) / [DES-060](DES-060-tunnel-modes-studio.md)。基线 main `ae6582a`。用户要求按前述建议实施，并明确无需构建 Qt；本轮不构建或启动 Qt。执行状态与科学状态分开记录。

## 可使用入口与数据边界

默认卡片的“风洞工况与实测数据…”按钮与经典面板按钮打开同一个控制窗口。道路模拟保留当前车身、来自接受快照的轮转与道路位移；相对来流、道路速度、轮速分开显示。旧版快照不含独立轮速字段，明确显示缺失及已有轮角，不按显示轮胎半径伪造数值。

实测模式使用三维场景内的独立数据平面，隐藏不匹配的当前车身和程序烟雾，保留圆角风洞设施。通过“导入 DAT / flow.json（可多选）…”读取本地 `Mean Results/FlowField_Mean/*.dat`，最多24份；切换选择显示其中一份，不跨切片补横向速度。也接受原工具生成的中心 FASTBACK `mean-flow-2d-1` JSON。数据不内置、不随代码提交；未导入明确显示缺失。

导入及示踪预计算在独立QtCore工作线程进行，GUI保持原场可用；提供取消，且新导入只保留最新待处理请求。取消、清除和关闭使旧结果失效，工作线程不捕获scene，GUI在queued完成回调及线程退出后提交完整候选。析构最多等待当前文件解析/单段示踪退出，不等待整批；这条Qt交互路径本轮仅审读源码，尚未运行验证。

源坐标为 X下游/Z向上、右手系；显示转换为 `Rz(pi)`，即 X和Y同时反号、Z不变，再整体等比放大和平移。实际数组仍以原始米和米每秒保存，保留原y切面、1:4来源和参考几何身份。显示缩放不等于将缩比实验升级为全尺寸仿真，也不赋予当前原创车壳相同绕流。

实测路径以中点RK2沿两个已测速度分量积分，保留零速、逆流及遮罩。每个接受端点同时记录实际累计时间，播放在时间戳间定位；到遮罩、场外或预算终点停住，不循环穿过缺测区域。0.05倍慢放是显示选择，时间值仍为示踪的物理秒。平均场中的示踪不等于实测瞬态烟雾录像，不从RMS生成三维湍流。

风机为固定安装的 assumed 视觉模型，其有界旋转速率随速度模长变化；相位按时间增量累积，零风/重复时刻不推进，时间回退复位。道路模式使用相对来流，实测模式仅把局部速度上限作为明确标注的动画参考，不把它当自由来流或标定设备RPM。横风不再将风机移动到平台外；这仍不是偏航转台或真实风机流量模型。

## 实际源码分工

| 模块 | 文件 | 用途 |
|---|---|---|
| 源数据与二维积分 | [mean_flow_import.hpp](../../adapters/flow/mean_flow_import.hpp)、[实现](../../adapters/flow/mean_flow_import.cpp) | const验证网格、限定输入、固定DAT字节身份、双线性采样、遮罩安全RK2与端点时间 |
| 圆角设施 | [tunnel_geometry.hpp](../../include/vehicle/tunnel_geometry.hpp) | 只含标准库的原创实体网格，不是CFD或制造CAD |
| 显示时间和坐标 | [tunnel_presentation.hpp](../../include/vehicle/tunnel_presentation.hpp) | 工况、相位、独立切片时钟、时间游标、右手显示变换与拾取策略 |
| Qt消费和生命周期 | [vehicle_scene.cpp](../../src/vehicle_scene.cpp)、[声明](../../src/vehicle_scene.hpp) | GL缓存、数据平面、控制、HUD与导出；本轮未编译 |
| 默认面板与传统入口 | [desktop.cpp](../../src/desktop.cpp)、[bridge](../../src/card_panel_bridge.cpp)、[CardPanel.qml](../../qml/CardPanel.qml) | 共享控制窗口，不创建两套展示状态 |

源码未改变车辆动力学公式、验收阈值、参数来源或科学记录。读取 DAT 时对同一次有界读取验 SHA256；JSON 中的原DAT哈希只是来源声明，另记当前包字节哈希，UI区别显示。DAT匹配允许列表也不能代替完整ZIP验真或科学验收。

实测截图sidecar记录模式、源成员/源与输入哈希、字节核验、y坐标、独立示踪时钟、显示比例/源和显示原点/Rz(pi)、1:4及unvalidated。车辆几何、车辆时刻/速度和车体检查字段标为不适用，保留原有原子保存保护。实测模式同时屏蔽隐藏车体的旧测量点、热点与拾取；相机旋转仍可用。

## 几何与美学约束

新设施共6个场景部件、20个风机部件，其中8个旋转部件，合计116792个三角面。以连续椭圆截面进气环为视觉主体，配七片后掠、有厚度且闭合的叶片、流线轮毂、圆管护环和少量非等距弧架。平台、路带、脚座为圆角实体；测量线与遮罩叉号是非实体数据图形。

代码最小外露圆角约束为 `0.0005 m`，平台设计圆角为 `0.08 m`、道路带 `0.035 m`、脚座 `0.09 m`。盒体以圆角核心构造，椭球/椭圆环按解析尺寸选取保守曲率界；后掠叶片和弧架为平滑参数面，并检查离散网格曲率。测试中最小采样弦长/法线转角半径为 `0.00444455 m`；网格闭合、非退化、单位法线和转子扫掠间隙检查通过。**采样结果不是连续曲面全域解析曲率证明或制造认证**。现有车辆网格不因本次设施改造而成为制造CAD。

静态设施和旋转部件使用三组 OpenGL display-list，保留已有上下文释放机制；不在每帧重建网格。未做Qt实时性能测量，不据三角面数量推算帧率。

## 验证与明确未执行项

| 项目 | 本轮证据 |
|---|---|
| 原场景基线 | 用前任务对应源码的无桌面二进制执行 `scene.*`，8/8通过；不是新Qt验证 |
| 新增定向 RED/GREEN | 几何空实现失败后通过；流场缺实现/遮罩变异被捕获；显示相位、末尾小步时间及坐标手性先失败后通过 |
| 无Qt集成构建 | `VEHICLE_DESKTOP=OFF`，9个相关测试目标，25个编译/链接动作完成，退出0 |
| 首次集成回归 | `scene.*` + `flow.mean_field`，11/11通过，退出0；最终补丁复验结果见末尾 |
| 全工程格式 | 首次集成 `format-check` 退出0；新adapters/flow已加入该目标 |
| 真实输入读取 | 24份DAT均成功并匹配登记字节哈希；1份原Python输出JSON成功，115275点，原DAT字节未重新核验标记false |
| 读取耗时观察 | Release工具单独读取中心DAT约1.67s；因此多文件解析/预计算须后台进行，不作为正式性能基准 |
| Qt构建 / 启动 / 视觉 | **NOT-RUN，按用户要求**；没有取得新桌面二进制或原生截图，不宣称界面/线程场景已经运行通过 |
| Vessel几何截图 | 新建本地SVG预览标签未实际加载；截图工具返回需要Premium，未取得截图，未切换其他浏览器；关闭该空标签调用无响应后终止该次等待 |
| 科学验收 / 独立把关 | **未完成 / 未经独立复核**。当前账号不支持要求的DeepSeek角色；同家族生产链审读不替代两道独立把关 |

公式/软件测试容差仅适用于自写oracle，不是测量精度门槛。上一任务三项悬架长测超时不在本轮修改范围，本轮没有重跑、也没有将其写成通过。

生产链实际差异复查发现截图sidecar身份问题，已按上述模式分离修复；主集成检查发现坐标反射与隐藏车体拾取，补右手转换oracle并收紧显示入口；实际读取耗时触发后台加载改进。最终同家族源码复核未发现遗留可证实阻断或中等问题，涵盖启动前取消、generation失效、候选提交和析构路径。该结论不替代Qt运行和跨家族独立把关。

最终无Qt复验：更新坐标手性/拾取策略后重新编译显示测试，11/11相关CTest通过（2.26 s，退出0）。随后Qt详情区增加滚动、HUD精简为六条语义行；全工程format-check已在这些最终改动后再次退出0。原件为 `core/build-final.log`、`core/ctest-final.log`、`core/results-final.xml`、`core/format-final.log`；这些纯标准库测试不覆盖Qt行为。

## 提交与产物身份

实现提交 `99abe85735844a0e61274c470bdb654265b75d1d` 已推送功能分支和 main，并用 `git ls-remote origin refs/heads/main` 回读确认。已集成的几何提交为 `4d3a2bf`，流场与逐点时间提交为 `f9465f5`、`fe33f00`。本记录与索引更新随后单独提交；没有提交本地 Mean Results、生成的数据或构建产物。

`core/identity.json` 保存14份候选源码的逐文件SHA256、以下实际测试二进制身份及 `qtCompiled=false` / `qtStarted=false`。Qt源码仅归档身份，不表示编译通过。

| 实际测试二进制 | SHA256 |
|---|---|
| `vehicle_mean_flow_tests.exe` | `4184990bfde71f5f7a439c22a57660be28eaec9108fe6856224aa16b9114fc36` |
| `vehicle_tunnel_geometry_tests.exe` | `5e25e25392a8efb8f49379606966befab3a3ed877831ad70f75ccd6ba083712f` |
| `vehicle_tunnel_presentation_tests.exe` | `631f68a0ecefc901082a7d47081e7603e98b25e91d8a06cc620f3525d35b2e45` |

文档收尾仅记录实施结果和入口，不更改验收状态；未额外执行需求设计、构建或两道独立把关。源码的独立复核缺口按上表保留。

收尾检查：五份本次文档中的129个本地Markdown链接均指向存在的文件；14份源码字节哈希与验证记录一致，`git diff --check` 退出0。

## 构建机复验入口

```powershell
$tunnelTools = 'C:/Users/leiwu/indigit-cat/tools'
$tunnelSource = 'C:/Users/leiwu/.codex/worktrees/e8aa/indigit-cat'
$tunnelBuild = 'C:/Users/leiwu/indigit-cat/build/tunnel-studio-20261030/core'
New-Item -ItemType Directory -Force -Path "$tunnelBuild/tmp" | Out-Null
$env:TEMP = "$tunnelBuild/tmp"
$env:TMP = "$tunnelBuild/tmp"
$env:PATH = "$tunnelTools/qt/Tools/mingw1310_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = "$tunnelTools/qt/Tools/mingw1310_64/lib/gcc/"
& "$tunnelTools/.venv/Scripts/cmake.exe" --fresh -S $tunnelSource -B $tunnelBuild -G Ninja -DVEHICLE_DESKTOP=OFF -DBUILD_TESTING=ON -DCMAKE_BUILD_TYPE=Release "-DCMAKE_CXX_COMPILER=$tunnelTools/qt/Tools/mingw1310_64/bin/g++.exe" "-DCMAKE_MAKE_PROGRAM=$tunnelTools/.venv/Scripts/ninja.exe" "-DCLANG_FORMAT_EXE=$tunnelTools/llvm/python/clang_format/data/bin/clang-format.exe"
& "$tunnelTools/.venv/Scripts/cmake.exe" --build $tunnelBuild --parallel 6 --target vehicle_mean_flow_tests vehicle_tunnel_geometry_tests vehicle_tunnel_presentation_tests vehicle_scene_geometry_tests vehicle_body_geometry_tests smoke_geometry_tests smoke_generation_tests vehicle_studio_model_tests vehicle_display_parts_tests
& "$tunnelTools/.venv/Scripts/ctest.exe" --test-dir $tunnelBuild -R '^(scene\.|flow\.mean_field)' --output-on-failure --parallel 4 --timeout 120 --output-junit "$tunnelBuild/results.xml"
& "$tunnelTools/.venv/Scripts/cmake.exe" --build $tunnelBuild --target format-check
$tunnelData = @(Get-ChildItem -LiteralPath 'C:/Users/leiwu/indigit-cat/car-data/Mean Results/FlowField_Mean' -Filter '*.dat' | Select-Object -ExpandProperty FullName)
& "$tunnelBuild/vehicle_mean_flow_tests.exe" @tunnelData
```

这组命令明确不构建Qt。日志在主仓库 ignored 的 `build/tunnel-studio-20261030/` 下：`core/`保存集成 configure/build/ctest/results/format/real-data，`flow/`、`geometry/`、`presentation/`保存各任务RED/GREEN。`geometry/preview.svg`和`preview-front.svg`来自实际网格的静态投影，既未作为Qt截图，也未通过本轮可视审阅。这些本地原件不入Git，远端保存本记录中的结果和身份；其他机器须独立复现。

## 待构建机执行的原生场景

在以后获得Qt构建/运行授权的环境中，至少验证：默认卡片入口；合法单片/24片后台导入；导入过程中取消、清除、替换、关窗口；非法包保留旧场并显示原因；暂停/复位和旧截图元数据；非零Y切面位置；静态地面与车轮读数；零风/逆风/横风风机显示；高DPI文字可达；实际高光、阴影、圆角和转子间隙；GL上下文重建/关闭无资源泄漏。该列表当前不是通过记录。
