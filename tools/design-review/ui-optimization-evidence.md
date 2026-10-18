# Qt 十轮显示优化工程证据

**实现者自评 78/100；未经独立复核；科学状态不变。** 本卡由 cpp-implementer 整理软件执行事实，不是 twin-validation-pm 的独立证据门结论。

[打开原生截图检查页](ui-optimization.html) · [逐轮交接](ui-ten-round-handoff.md) · [REQ-026](../../docs/requirements/REQ-026.md) · [辅助审查 REV-022](../../docs/reviews/REV-022.md)。分支 `codex/ui-ten-rounds-20261018`；只做本地提交，未 push、PR、merge。

## 最终版本与验证

- 测量源码：`fe83273c8cbad52fa07d2bab1da8ffc656e93afc`；测量时工作树状态见 [source.json](ui-optimization-assets/performance/source.json)。后续仅证据/审查文档提交不改变所测二进制。
- 二进制 SHA-256：`7D27FCE2FEED092233A67AE9E2E1EFAB23EB4494117E8C2FE2AE65363616EB3D`。
- 构建成功；[全套 CTest 202/202，138.35 s](ui-optimization-assets/logs/final-ctest.log)；[format-check 退出 0](ui-optimization-assets/logs/final-format.log)；`git diff --check` 退出 0。
- PRD、ACCEPTANCE_CONDITIONS、PHYSICS_AERO_STATUS、BASELINE_PARAMETERS、EXTERIOR_DESIGN_IP 相对任务基线 `6639a2e` 无改动。未更改求解器源、科学门槛或来源标签。
- [GPU 查询 / 道路切换 / 完整负载原生 QA](ui-optimization-assets/metadata/timing.json)；[三档布局](ui-optimization-assets/metadata/layout100.json)、[125%](ui-optimization-assets/metadata/layout125.json)、[150%](ui-optimization-assets/metadata/layout150.json)、[多视角](ui-optimization-assets/metadata/presentation.json)、[双车](ui-optimization-assets/metadata/paired-layout.json)。全部图片复制后核对 SHA-256，见 [清单](ui-optimization-assets/manifest.json)。
- HTML 的相对链接、图片、唯一控件 ID 和原件字节哈希已作[初次静态检查](ui-optimization-assets/metadata/artifact-check.json)，归档后再次执行[文件与暂存字节检查](ui-optimization-package-check.json)；未执行浏览器运行时自动化。原生 Qt 截图验收与 HTML 检查分开记录。

证据归档：27 张原生 PNG 保留原始字节；152 份文本原件的编码、换行和补丁字节保存在 [ZIP](ui-optimization-assets/original-evidence.zip)。页面链接的文本为 UTF-8/LF 可读副本，仅去除行尾空白与末尾多余空行；[清单](ui-optimization-assets/manifest.json)分别记录原件和副本的大小与 SHA-256。可读诊断 diff 不能替代 ZIP 内的原始补丁。原始失败记录保留，未放宽空白检查。

## 冻结性能法

1920×1080、density 3、600 帧去前 10；普通与大视口各三次。CPU P95≤16.7 ms 门槛未改；反馈1000样本×3、P95≤100 ms。每帧工作量验证排除空、降级或不更新的烟流。GPU 为查询区间 elapsed 时间，不是 GPU busy、合成或端到端帧时间；可能含命令提交间隙。CPU/GPU 缺失不能互相替代。

| 场景 | CPU P50 ms | CPU P95 ms | CPU max ms | GPU P95 ms | GPU 缺失（去暖机） |
|---|---:|---:|---:|---:|---:|
| 普通视口 1 | 12.931 | 15.318 | 32.554 | 16.091 | 0 |
| 普通视口 2 | 12.870 | 15.138 | 16.928 | 16.117 | 0 |
| 普通视口 3 | 12.931 | 15.371 | 23.162 | 16.104 | 0 |
| 大视口 1 | 13.291 | 15.686 | 18.274 | 16.370 | 0 |
| 大视口 2 | 13.649 | 16.303 | 19.714 | 16.386 | 0 |
| 大视口 3 | 13.137 | 15.711 | 28.312 | 16.402 | 0 |

| 反馈 | 样本 | P95 ms | max ms |
|---|---:|---:|---:|
| 1 | 1000 | 0.068700 | 0.295300 |
| 2 | 1000 | 0.069200 | 0.188500 |
| 3 | 1000 | 0.088800 | 0.326600 |

反馈范围为 GUI enqueue→worker publication，不含 OS 分发或下一帧。普通 GL1514×824，大视口1862×824，DPR1、原生窗口 exposed。实际刷新周期约50ms；CPU通过不等于稳定60FPS，也不保证每帧≤16.7ms。CSV、负载记录、命令和进程退出码的可读副本位于 [performance](ui-optimization-assets/performance/summary.json)，原始字节见 ZIP；六次CPU/GPU和三次反馈均进程退出0。

实测为 i7-12700 / GTX745 / NVIDIA456.71 / Windows11 22631，平衡电源方案，**并非 ENVIRONMENT 的参考主机**。详见 [主机快照](ui-optimization-assets/metadata/machine.json)。工具版本 Qt6.8.3、MinGW13.1、LLVM23.1.3、PowerShell5.1。GNU Debug仅 `src/vehicle_scene.cpp` 加 `-O2`，保留`-g`/断言，不用fast-math，不改求解器编译参数；原生渲染测试用同样的源码选项。[实际编译命令](ui-optimization-assets/logs/r10-optimized-build.log)可查；优化会降低该文件逐行调试的直观性。选项依据 [GCC13.1官方文档](https://gcc.gnu.org/onlinedocs/gcc-13.1.0/gcc/Optimize-Options.html)。

## 保留失败与修正

1. `e14e9e9` 大视口CPU P95 **44.053ms失败**；普通视口4.054/4.010/3.841ms后来查明已降级，不能支持完整烟流性能通过。旧记录不删除：[首次失败](ui-optimization-assets/history/failed-performance/failure.json)、[降级诊断](ui-optimization-assets/history/fallback-diagnostic.json)。R1–R9单次CPU数字缺少逐帧增强烟流证明，只保留历史诊断身份。
2. 根因：基线道路虚线绘制漏`glEnd()`，首次道路GL错误残留到风洞纹理检查，造成降级；resize重建后恢复完整烟流，暴露真实开销。新增原生道路→风洞、不resize回归先失败：[错误原件](ui-optimization-assets/history/road-transition-red.txt)，修复后[4/4通过](ui-optimization-assets/logs/r10-road-tests.log)。未用清除错误掩盖故障。
3. 完整烟流短测优化前大/普通P95 **43.408/42.236ms**，优化渲染编译后 **14.573/14.471ms**。60帧诊断原件分别在 `ui-optimization-assets/history/complete-workload-o0/` 与 `complete-workload-o2/`，不当作冻结法验收；正式结果以上表为准。
4. 150%大窗口最初受Windows尺寸限制失败，原始 `build/ui-optimization/r09-dpi-tests.log` 保留；QA固定逻辑尺寸后取得2880×1620截图。画面包含显示器之外的QWidget区域，不代表全部可同时显示在本机屏幕上。

## 自评与剩余缺口

| 维度 | 分数 | 依据与扣分 |
|---|---:|---|
| 可用性 | 27/30 | 三档首屏可见、抽屉/详情可达；小窗口HUD仍占较多空间 |
| 车体与烟流 | 14/25 | 照明与轮廓、明暗层次改善；仍有折面/锯齿，烟流体积感有限 |
| 交互与双视图 | 13/15 | 相机预设、复位、帮助和A/B同步原生回归通过；双窗尚无独立冻结性能结论 |
| 稳健性与可访问性 | 8/10 | DPI/焦点/文字与色彩双编码；未完成人工读屏器验证 |
| 性能与证据 | 16/20 | 两档各三次和反馈三次通过、逐帧负载可查；峰值超预算、参考机和跨家族复核待完成 |
| 合计 | **78/100** | 实现者自评，不是外部验收 |

车壳原创程序化，无厂家CAD/贴图/车模下载。气流为显示模型，不是CFD或真实分子解；压力截图是assumed合成100Pa局部面元，整车下压力/Cp/实车验证继续写缺失。未添加光追/UE5能力声明。科学状态不变。

当前环境仅GPT家族辅助审查，无法关闭跨家族simulation-reviewer和twin-validation-pm两道门，均保留**未经独立复核**。下一步为参考机复测、跨家族复核及继续优化曲面/尾迹观感，不能以截图和CTest代替科学验证。

REV-022 的历史源码审查覆盖 R1–R5，本次追加道路/GPU/性能增量并重算最终 CSV；该报告明确没有自动覆盖 R6–R9 的完整源码复核。所有轮次的跨家族最终复核仍待具备条件的环境完成。
