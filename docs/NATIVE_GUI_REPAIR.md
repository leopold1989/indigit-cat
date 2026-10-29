# 原生 GUI 窗口尺寸修复与呈现限制（2026-10-29）

状态：窗口尺寸修复已实现；原生白屏尚未解决。未经跨家族独立复核，不构成科学验收。

## 修改

启动窗口显示后，使用当前屏幕 availableGeometry 和已知原生 frameMargins 约束客户区尺寸及窗口位置。保留既有 1200×760 逻辑像素最小值；没有改变完整布局矩阵的请求尺寸、像素检查或任何物理参数。监视器容不下该最小客户区时仍是不支持的环境。

新增 `--window-fit-qa-dir <新的目录>` 及三个 `desktop.window_fit_*` CTest，仅检查初始窗口和强制缩小后的几何、最小尺寸、场景区域可达性。保存原生截图不意味着其内容已通过像素检查，完整 native pixel 门槛仍独立执行。

## 本次验证

基线源码：9a31c231b4589b01295e92d6e1efd7b419859b91。环境：Windows，Qt 6.8.3 / MinGW 13.1，Release。

- `desktop.window_fit_1`：PASS。
- `desktop.window_fit_1_25`：PASS。
- `desktop.window_fit_1_5`：SKIP，显示面积无法容纳原有最小客户区。
- 原有 10 项 GUI 矩阵：3 PASS（model_studio / workbench_native / inspection_qa），4 FAIL（card_ui / card_ui_dpi125 / card_ui_dpi150 / explode_parts），3 SKIP（ui_layout 的三档）。总耗时 272.90 秒，CTest 退出 8。不得把以上两个几何通过替代原生显示验收。
- 格式检查：首次因隔离构建未发现已有 clang-format 而无目标；显式配置已有 U:/llvm/bin/clang-format.exe 后 format-check 退出 0，未安装工具。
- 物理/数值测试和这项几何修改互不替代。

本批次证据位于 `car-data/repair-validation/20261029-0602/`，包括构建、格式检查、CTest、EXE SHA、原生截图及小探针源码。构建输出和证据不入仓库。

## 白屏隔离结论

同一环境的纯 QWidget/QLabel 窗口正常；加入 QOpenGLWidget 后，普通控件和场景一起白。场景 framebuffer 绿，实际 QScreen 窗口与桌面区域捕获白；CUA 观察也见白。直接 QOpenGLWindow 的双缓冲和单缓冲都复现，说明不能据此归咎车辆模型、材质或 Widgets 布局。

实际渲染器为 NVIDIA GeForce RTX 3060 Ti，OpenGL 4.6，NVIDIA 616.92。一次直接 QWindow + QOpenGLContext 原生交换探针确认：目标 HWND 与当前 HDC 绑定一致；SwapBuffers 返回 TRUE、GetLastError=0；GL_BACK 与 GL_FRONT 中心 RGBA 都为 [25,166,64,255]、GL 错误码都为 0；随后实际屏幕捕获仍白。

这将问题缩小到原生呈现与桌面/显示捕获链，尚不能区分物理显示输出和远程捕获，也不能确定 NVIDIA 或 Oray 是根因。Qt 6.8.3 Windows 交换实现不检查底层 BOOL 返回值，因此无 Qt 错误日志不足以证明显示成功：[对应官方源码](https://raw.githubusercontent.com/qt/qtbase/v6.8.3/src/plugins/platforms/windows/qwindowsglcontext.cpp)。原生返回值探针补充了这一缺口，但仍不证明物理屏幕正常。

下一步需要有人在 alpha 现有本地登录会话和物理屏幕观察同一受控探针，并与远程图像比较。若本地绿、远程白，排查远程显示/捕获；若本地也白，交图形环境维护方检查驱动—DWM—显示输出。此任务未安装组件、改驱动、改显示设置，也未给主工程加替代渲染掩盖补丁。旧缺 DLL 的系统错误框是否有关没有证据。

## 显示范围与权限

当前物理屏幕为 2560×1080；100/125/150% 的逻辑可用区约为 2560×1080、2048×864、1707×720，还需扣除窗口装饰。完整矩阵要求 1920×1080 逻辑客户区：对应物理客户区至少 1920×1080、2400×1350、2880×1620，并需额外原生装饰空间。没有通过删除尺寸断言或改变系统分辨率来获得通过。

原 PowerShell 启动器在受限令牌下遇到 UnauthorizedAccess；正式提权重试同一 `tests/run_visible_native_qa.ps1` 已成功启动并取得原生退出码。有效策略 CurrentUser RemoteSigned，其他 scope Undefined，脚本无 Zone.Identifier。未使用 Bypass、未修改执行策略，现无该审批阻塞。白屏是独立的实际显示问题。

## 复现与回退

使用项目已核实的 Qt/MinGW 环境构建桌面目标，然后运行 `ctest --test-dir <build> -R "^desktop.window_fit_" --output-on-failure`，并另跑既有 card、explode、ui_layout 测试。三档几何测试会保存独立目录和 EXE SHA。不支持环境返回 77 并明确跳过。

需要回退时，在新的安全分支上 revert 本 GUI 提交，保留本地证据；不要 reset 或覆盖其他工作树。构建目录删除不属于本补丁。
