# Qt 十轮显示优化交接

任务：[REQ-026](../../docs/requirements/REQ-026.md)；计划：[十轮计划](../../docs/archive/2026-12-17/omo/ui-optimization-prompt.md)。起点 `6639a2e`。仅在 `codex/ui-ten-rounds-20261018` 本地提交，不推送/合并。科学状态不变；**未经独立复核**。

最终检查入口：[原生截图 HTML](ui-optimization.html)、[工程证据与 78/100 自评](ui-optimization-evidence.md)。测量代码 `fe83273`，全套 202/202；普通/大视口各三次完整烟流 CPU P95 最大 16.303 ms，反馈三次 P95 最大 0.0888 ms。原失败及早期低值的负载限制见下文，不用历史低值替代最终结果。

## 原件与运行身份

所有路径相对本任务 worktree。原始产物保留在 `build/`，其中逐轮材料在 `build/ui-optimization/`；可携带的原生截图、最终 CSV/JSON、必要日志及失败记录归档到 `ui-optimization-assets/`。截图保留原始字节；文本原件逐字节保存于 `original-evidence.zip`，另提供 UTF-8/LF 可读副本，去除行尾空白与末尾多余空行，清单分别记录原件与副本的 SHA-256。可读诊断 diff 不作为原字节补丁使用，复现时取 ZIP 原件。不提交程序二进制。当前机器不同于 ENVIRONMENT 参考机，不能用本次数字替代参考机验证。

基线：`baseline/machine.json`、`baseline/tool-versions.txt`、`baseline/configure.log`、`baseline/build.log`、`baseline/deploy.log`、`baseline/ctest.log`。未修改布局的基线只增加原生布局采集入口，二进制 SHA256 为 `2a364f9bd5f0cddd8b3604f716d48ef06656d60b66dcc3722cd282cab3dcb948`；完整旧测试 198/198 通过，新布局回归失败（预期）。固定视角原件在 `baseline/presentation/`，三档旧布局在 `baseline/layout/`。

安装恢复：Python 3.12.6、aqtinstall 3.3.0、CMake/CTest 3.31.6、Ninja 包 1.11.1.3、Qt 6.8.3、MinGW 13.1.0、PowerShell 5.1.22621.3672 已通过实际版本命令核实。Qt 默认源重试超时，TUNA 包校验不符，USTC 返回 403；最终 aqt 使用 `https://mirrors.nju.edu.cn/qt` 及该历史 Qt 仓库发布的 `.sha1` 校验安装成功，没有关闭包校验。源清单 `Updates.xml` 没有可用旁置校验，aqt 保留警告；二进制包校验通过。配置仅在 `.omo/aqt-session.ini`，不更改工程依赖版本。

clang-format 初始来自固定 [23.1.3 Windows wheel](https://pypi.org/project/clang-format/23.1.3/)，校验 SHA256 `6c2b74c3a3e942ec172d768e7b945f8e136db05a7b735d49ecfc69bda97643ad` 后仅提取独立 exe 到 `tools/llvm/bin`。随后已取得并核验 [官方 LLVM 23.1.3 x64 发行包](https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.3)，归档 SHA256 `9ee6a2192fbb30c776415af529927f76ca6b5d1d55699bb1315f9878e610b5b8`，从中提取 format/tidy。当前实际版本为 LLVM 23.1.3，format exe SHA256 `63bca48b0c3076d5a7700d1e6f32a0ef89bf40abef6036f86670b4bc60ba2321`，已重新执行全树 `format-check` 退出 0（`r01/format-official.log`）。没有使用全局 21.1.8 关闭格式门。

## 逐轮记录

| 轮 | 改动与证据 | 实际结论 |
|---|---|---|
| R1 | 中央视口独立伸缩、配置/数据侧栏、小窗口默认收起。`r01/build.log`、`r01/ctest.log`、`r01/format.log`、`r01/layout/` | 构建、原生布局回归、全树 format-check、diff-check 退出 0。三档 GL 逻辑尺寸 842×303、794×608、1514×888；默认完整可见。900×495 可展开数据侧栏，参数编辑未改变冻结配置。旧 HUD 在矮视口仍拥挤，交 R3 处理。 |
| R2 | 提亮烟流、按喷口行列区分透明度与宽度、暗网格、“仅烟雾”开关；修正天空四边形交叉顶点造成的蓝色缺口。`r02/layout/`、`r02/presentation/` 与同名基线可对比 | 新开关回归先失败后通过；14 项烟流/压力/相机/布局回归通过，背景修正后 3 项重点回归再通过；构建、全树格式、diff-check 退出 0。切换仅烟雾前后快照、相机、压力摘要和恢复图像一致。所有宽度仍在原几何支持范围内。 |
| R3 | 全局一行摘要、详情侧栏、10 pt HUD、小窗口紧凑信息与隐藏力箭头、通知恢复全局可见。`r03/layout/`、`r03/presentation/` | 新详情/通知回归先红后绿；4 项针对性回归通过，真实非法 JSON 导入断言加强后布局再通过。三档 GL 为 842×271、794×576、1514×856；`invalid-import-visible.png` 证明折叠侧栏时错误可见，旧会话保持。构建、全树格式、diff-check 退出 0。 |
| R4 | 钛灰车漆与清漆式高光、暖主光/冷填充/后轮廓光、玻璃与轮胎层次。`r04/presentation/` | 同视角侧面与前后斜视可见改善；5 项 GL/深度/压力回归、构建、全树格式、diff-check 退出 0。原生 600 帧单次 CPU P50 1.414 ms、P95 1.848 ms、max 4.717 ms，进程退出 0。不是光学标定或光追。 |
| R5 | 原创车壳降低车顶/后甲板、收紧轮拱、加强侧面收腰和扩散器；快背整体变形同步用于网格、玻璃、法线与边框。`r05/presentation/` | 13 项针对性回归 + `scene.airflow_envelope_determinism` 通过；未扩大保守包络/轮胎轮距/坐标或改动求解参数。几何身份升 `modular-body-2`；旧 v1 压力面元拒绝套用新车壳（先红后绿）。构建/格式/diff-check 退出 0；单次 CPU P95 1.934 ms。 |
| R6 | 上游收束、下游展开/变淡、柔化烟团、按高度微调蓝白色。`r06/presentation/` | 7 项相位/几何/bounds/cache/shader/presentation/fallback 回归通过；构建/格式/diff-check 退出 0。最大宽度系数 1.0，中心与相位不变；不是新增湍流或流体解。单次 CPU P95 1.914 ms；形状仍为有界参数化示意。 |
| R7 | 可见相机栏/近车/全景/复位/帮助、风洞气流命名、可选受力标注；矮视口镜头偏移避开 HUD。`r07/final-layout/`、`r07/compact-layout/` | 相机按钮回归先红后绿；4 项交互/GL 回归通过，新增暂停/重置/帮助采集后布局再过；紧凑镜头调整后深度/fallback/布局 3/3 通过。单次 CPU P95 1.804 ms（大视口镜头不受紧凑调整影响）；构建/格式/diff-check 退出 0。 |
| R8 | 双车默认全窗口 A/B 视口，配置/完整来源/曲线分标签，文字与蓝/琥珀边框双重标识，相机同步状态显式可见。`r08/native/` | 新首屏断言先失败，首版视口仍偏矮再次失败；压缩头部和控件后 10 项双车/GL 回归通过。760×640 的 A/B 为 344/343×274，1200×800 为 564/563×434，1920×1080 为 924/923×714，均完整可见且高度≥40%。暂停、重置、相机独立/重新同步、配置页原件保留；构建/格式/diff-check 退出 0。 |
| R9a | 压力图例限宽 560、中文层级与独立色带；实际载入合成压力后测试有烟/无烟/仅烟雾切换。`r09-legend/layout/` | 8 项压力色标/积分/Qt 事务/fallback/布局回归通过；压力颜色、完整摘要、相机与快照在开关前后保持一致；恢复图像一致。合成 100 Pa 面元只用于显示回归，不是真实车身压力。构建/格式/diff-check 退出 0。 |

每轮的构建/针对性检查只证明该轮范围；最后全套回归、冻结性能三次及跨家族复核结果另列。未记录的轮次仍为待执行。

R9b：100% / 125% / 150% 三档布局、截图物理像素、原生键盘焦点及可访问名称检查通过；原有深度检查保留 DPR 1/2 并增加 1.25/1.5，四档全部通过，相机键盘检查通过。新增青色视口焦点框，A/B 保留文字与蓝/琥珀双重编码，科学色标未改。最终布局原件分别在 `build/ui-layout-81b4927d08ee/`、`build/ui-layout-621b36d40437/`、`build/ui-layout-afafaa9822d4/`；125%/150% 截图已目视检查。150% 的 1920×1080 逻辑窗口为 2880×1620 像素，大于实际显示器；初次被 Windows 限制尺寸而失败（`r09-dpi-tests.log`）。QA 给大 DPI 窗口设定明确最小尺寸后原尺寸检查通过，未放宽阈值；截图包含屏幕之外的原生 QWidget 区域，不宣称整个窗口可同时显示在该显示器上。构建、全树格式、diff-check 退出 0；未修改正常应用的最小窗口限制。

R1 首次性能试运行 `r01/perf/` 受宿主启动时隐藏窗口影响，230 s 才采齐，期间实验可能已完成，不作为有效性能验收。已用 Win32 只读查询确认窗口不可见；后续原生测量显式正常显示被测 Qt 窗口并使用新目录，保留原始异常记录。

R1 有效单次诊断：`r01/perf-exposed/`，600 帧去前 10，1920×1080 / density 3 / GL 1514×888，CPU P50 1.454 ms、P95 2.434 ms、max 3.561 ms，约 29.1 s 完成。单次不代替最终三次验收。

R2 单次诊断：`r02/perf/`、`r02/perf-summary.json`，相同窗口、密度及方法，CPU P50 1.432 ms、P95 2.347 ms、max 3.575 ms。截图为实际 Qt 原件；纯烟雾仍显示原避碰车壳的空洞，不是移除流场障碍，也不是 CFD。

R3 单次诊断：`r03/perf/` 完整 600 帧与完成 JSON，CPU P50 1.417 ms、P95 1.785 ms、max 3.229 ms。采集脚本在进程结束后读取空 ExitCode 误报失败；输出/错误日志均为空且完成 JSON/600 行齐全，保留此次脚本失败。后续预先保留 Process Handle 以取得实际退出码；不把该次空退出码报告成 0。

R3 辅助审查追加修正：压力动作改两行、长分组标题简化并保留 tooltip、侧栏长文本按可见宽度换行，动态状态 tooltip 移到最终状态设置之后。新增“整段告警左右边界都在可见宽度内”回归先失败后通过，`r03-followup/layout/warning-details.png` 已人工查看确认完整可读；构建/布局回归/全树格式/diff-check 退出 0。动态 tooltip 另增加原有动态原生自检断言，尚待最终运行该入口。

动态原生入口补验完成：`--dynamic-smoke-config tests/data/dynamic-d1.json --smoke-dir build/ui-optimization/r03-followup/dynamic` 退出 0，动态 tooltip 断言及导入、暂停、单步、重置、封存失败/完成路径均通过；原件/JSON 在该目录。R5 版本升级只更改显示面元适用身份，原始 v1 数据不可简单改标签冒充适配，需要数据来源重新提供匹配几何的面元。

R5 辅助审查 F4：遗漏的纯压力测试仍把 v1 正向匹配当前壳，实际运行失败，原件 `r05/old-version-test.log`。保留全部 v1 积分/力矩/非法输入测试及原精度门槛，将版本适用性明确为 v1 拒绝 + 独立合成 v2 接受，并增加 v2 错车型/内部壳拒绝与积分不随身份变化检查。补跑纯积分、Qt 事务、外壳包络 3/3 通过（`r05/version-test.log`），构建/格式/diff-check 退出 0；未删除或禁用测试。

R8 测量边界：`paired.qt_native` 原生双 GL/导出/关闭流程 2.86 s，不是帧时间验收。最终固定三次 paintGL 门槛仍针对主窗口；双视图尺寸与原生错误检查另列。原双车 CTest 包装器每次递归覆盖旧输出，现改为唯一目录并保留退出码/日志，没有删除旧失败文件。

R10a：增加每视口独占的 8 槽 GPU 查询环，仅 opt-in 采样；仅在 `isResultAvailable()` 为真时取值，不调用 glFinish；CPU/GPU 以帧号对齐，换代采样拒绝旧结果，未支持/未就绪保留 null/“缺失”。GPU 范围是 paintGL 内 OpenGL 指令，排除子 HUD、窗口合成、呈现与 OS 输入。真实查询、注入不支持、重启、实际 GL 查询释放/重建、前后像素不变的原生回归通过（`build/tunnel-qt/timing-0eab27608f1d/timing.json`）。构建、全套 **202/202 CTest**（151.84 s）、全树格式与 diff-check 退出 0。新 `tools/perf/measure-display.ps1` 固定三次 600 帧/三次 1000 反馈，另跑一次全视口压力测量；本段尚不宣称这些性能采集已完成。Qt 查询行为依据 [官方 Qt 6.8 文档](https://doc.qt.io/qt-6.8/qopengltimerquery.html)。

R10b / 性能阻断与道路修复：`e14e9e9` 首次最终测量保存在 `build/ui-optimization/final-performance/`。普通视口 CPU P95 4.054 / 4.010 / 3.841 ms，折叠侧栏后的 1862×824 视口 P95 **44.053 ms（失败）**，脚本因此未执行反馈测量。后续诊断证实普通视口已经降级为备用线条，不能用上述低值宣布完整烟流达标。R1–R9 的单次数字也没有逐帧增强烟流证明，只保留为历史 CPU 诊断。

根因是基线 `drawRoad()` 道路虚线的 `glBegin(GL_QUADS)` 缺少配对 `glEnd()`，初始道路帧产生 GL_INVALID_OPERATION；主窗口显示后才应用 `--tunnel`，残留错误被下一帧纹理分配检查捕获，导致烟流降级。折叠侧栏引起尺寸改变，恰好触发资源重建，恢复完整烟流并暴露实际几何生成开销。临时分段诊断 `diagnostic-01` 至 `diagnostic-08` 和源码差异均保留；诊断代码已移除。修复只补齐道路图元结束，不清除或忽略错误。

新增道路→风洞、不经过 resize 的原生回归，先失败（`r10-road-red-test.log` / `timing-16e8990b03f9/error.txt`），补齐后 timing / presentation / lifecycle / paired 4/4 通过（`r10-road-tests.log`）。完整烟流性能问题仍待下一有界改动与重测，不因这次功能回归通过而记作性能通过。

R10c / 完整负载与渲染编译优化：每个计时帧增加只读 `frame-content.csv`，记录 GL 有效、增强烟流/降级、当前输入、27 条烟丝 / 1539 采样点 / 648 烟团及时间/代数推进。正式脚本拒绝空、降级或冻结的负载，主视口和折叠侧栏后的大视口均测三次 600 帧；反馈保持三次 1000 样本。CPU 原计时边界和 CSV 第 5 列不变。

分段诊断将完整负载主要开销定位在未优化的显示几何循环。GNU Debug 仅 `src/vehicle_scene.cpp` 加 `-O2`，保留 `-g` 和断言，不使用 fast-math；求解器及其他源文件的编译参数、采样/避碰/相位/密度/像素不变。该源码属性同时用于原生渲染测试。代价是该文件逐行调试时局部变量/执行位置可能被优化；这不是完全未优化的 Debug 性能对照。参数依据 [GCC 13.1 官方优化选项](https://gcc.gnu.org/onlinedocs/gcc-13.1.0/gcc/Optimize-Options.html)，实际命令保存在 `r10-optimized-build.log`。

同为有效完整烟流的 60 帧诊断：优化前大/普通视口 P95 43.408 / 42.236 ms，优化后 14.573 / 14.471 ms（`complete-workload-o0/`、`complete-workload-o2/`）；这些短测不代替冻结法。最终源候选全套 **202/202 CTest，138.35 s**（`final-ctest.log`），全树 format-check、diff-check、冻结文档未变检查通过；正式性能仍需后续记录。

R10 最终测量：`verified-performance/` 脚本退出 0，六次原生帧采集和三次反馈均退出 0。普通 GL1514×824 的 CPU P95 为 15.318 / 15.138 / 15.371 ms，大视口 GL1862×824 为 15.686 / 16.303 / 15.711 ms；每次 600 帧去前 10，density3、1920×1080、DPR1。逐帧完整工作量检查通过，GPU 每次 600/600 有效、无缺失；GPU 区间 P95 最大16.402 ms，独立列为观察值。反馈1000样本×3的P95为0.0687 / 0.0692 / 0.0888 ms。原始CSV、物理像素、GL驱动、源身份和二进制hash均已打包。大视口余量有限，CPU max最高32.554 ms；不是每帧保证或稳定60FPS。跨家族复核、参考机和科学验证仍待完成。
