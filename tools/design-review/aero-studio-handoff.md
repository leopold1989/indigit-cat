# REQ-020 / DES-012 实现交接

2026-10-16，唯一 cpp-implementer，开发工件；未提交，未经跨家族独立复核。

## 实际源码改动

- `display_geometry.hpp` 增加实际 `sedanRoofPatch`，Qt / 导出器共用；删除悬浮平顶盒。车肩和机盖只改显示比例；所有尺寸仍为 assumed。
- 27 个整数行列喷嘴，行高 0.32 / 0.92 / 1.48 m；喷耙、流线及粒子头尾调用同一连续路径。低行沿 side 侧向避让，上行抬高 Z；正向 / 反向 / 侧向随来流旋转，全部可见线段执行完整包络守卫。
- 拒绝非有限 / 负时间 / 静止来流；相位按接受时间或相对行程生成，以 fmod 有界；解析尾迹使用各自正确角周期。流线最多 2,808 段，烟丝最多 648 条，密度夹到 1…3。
- EV / ICE 饰件分别在 GL 初始化缓存，按当前 electric 身份选择；EV 不绘尾管，原默认 ICE / extended、物理、道路、求解与记录契约未修改。
- 流线和粒子共用完整 FlowInput 缓存键；无效输入清空缓存。烟丝使用低透明蓝白短线与稀疏小点，保持深度测试并恢复绘制状态。
- Qt 深石墨 / 青蓝主题、钛灰材质和风洞暗背景；HUD 明示非 CFD、压力 / Cp 缺失、分子碰撞不可用。`sceneMode_` / `flowDensity_` 成员在宏外，只有 `bodyStyle_` 受内部车身宏控制。

## 预览来源与区别

入口：[scene-upgrade.html?mode=tunnel](scene-upgrade.html?mode=tunnel)，项目索引和 README 已加入入口。

车壳及屋顶来自当前 C++ 几何，源文件组合 SHA256 写在生成页；Canvas 的轮胎、饰件、材质、静态烟丝是代理 / 示意，未运行 C++ 路径或 Qt。页面没有真实快照、压力或示例收敛曲线。ImageGen 概念图及完整 prompt 原样复制到同目录，PNG 字节一致；仅作为设计目标，保留原图。

## 实际执行

- LLVM clang-format 21.1.8 对 5 个改动 C++ 文件执行格式化，随后 `--dry-run --Werror` 退出 0。
- `python tools/export_scene_preview.py` 退出 0；重复导出字节一致，生成页无行尾空白。
- `node tools/check_scene_preview.cjs` 退出 0：13,536 个有限源车壳单元，道路 / 风洞在 -30%、0、+30% 的页面脚本可执行。这不是 Qt 或科学检查。
- `git diff --check` 退出 0；Git 只提示 README / Python 文件以后可能 LF 转 CRLF。
- UTF-8 扫描无损坏的连续问号或替换字符；概念图复制前后字节一致。

## 未执行与后续

遵守用户 no-build / no-download：没有配置 CMake、编译 C++、CTest、启动 Qt、下载依赖或资产。TDD 回归先写源码，但 red / green 均 NOT-RUN。回归覆盖实际屋顶、27 通道、上行和侧向分支、正反及侧来流、完整尾段、NaN / ±Inf / 极端有限字段、负时间、密度边界、确定性与相位连续性。没有声称这些 C++ 测试已通过。

原生 Qt 宏 OFF / ON 构建、真实 EV / ICE 装配与 HUD、生命周期、高 DPI、性能测量、科学验证和两道跨家族最终复核均待执行。根协调者另行进行浏览器页面 QA 及开发复查；其结果不由此交接预先声明。
