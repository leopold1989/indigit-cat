# CdA 加速教学实验：实际执行记录（2026-10-30 UTC）

## 身份与范围

- 基线：`eed2418d8a396fa729db9eabeb44042a884dc582`，本地隔离分支 `feat/cda-teaching-20261030`；执行时源代码与该提交一致。原主工作区的 `.specify` 修改、未跟踪数据及其他工作树未改动；本轮不推送。
- 平台：Windows，Release，Qt 6.8.3（GUI 基线），MinGW 13.1.0，CMake 3.31.6、Ninja 1.11.1.git.kitware.jobserver-1、Python 3.12。独立构建 `vehicle_cli` 与 `vehicle_paired_tests`；CLI SHA-256 `43affb5b4c70b053873aedc29a3c28eeec213154b89a203b07e9c05df0969101`。GUI 使用同提交已构建的审核版（SHA-256 `67cdd355285ea49bc2b4baea1eafa06815c6373fe4e9bf4e7fb51ba5f6354236`）。配置、构建及日志见本机 `cda-evidence-20261030/`，它是本次运行的输出位置，不属于仓库内容；复现时使用新的输出父目录。
- CLI 使用 extended、combustion、0—5 s、0.001 s、A 0.4 / B 0.9 m²、两侧 Coupe；`comparison.json` 的共同冻结选项是其他所有参数的完整事实源。示例质量 1600 kg、油门 0.65、制动/纵风/初速/附加 CdA 均为 0。ρ 使用 dry-standard-pressure ideal-gas 策略，实际为 1.204118316 kg/m³，不把未使用的 legacy 1.225 值当成计算密度。真实车型/几何数据缺失；科学状态 `unvalidated`。

## 实际执行与结果

1. 按 [操作手册](../CDA_ACCELERATION_EXPERIMENT.md) 的等价命令执行 `baseline-ab`：退出 0，`completed`，5000 接受步 / 5001 样本；输出 A/B CSV、各自 manifest、比较 JSON/HTML。A CSV SHA-256 `d20a108f0a285027a63ca4620d28a5a8a31b72f484e5f2df915d008fbbf3aeb9`；B CSV `bd7e82ec4c53faad074956eba47fcd7153e137d97ce4a129e4275a1c932c7458`。完整冻结配置和每个成员哈希保存在 `comparison.json`。
2. 对两侧 manifest 执行 CLI `--replay`：均退出 0，各 5001 行、结构和哈希匹配，最大归一化差 0；这只证明同环境可重算。重新读取两个 manifest 生成独立 HTML：退出 0，仅检查记录及显示，不进行重算或科学验证。
3. 在独立新目录执行相同 A/B 和交换 CdA 的完整运行：重复结果与原结果逐侧 CSV SHA-256 一致；交换后 A 与原 B、B 与原 A 的 CSV SHA-256 一致。对所有 10002 行检查必需字段非空/有限、密度为正、时间对齐和本案例解析阻力关系；最大绝对差为 0 N（文本双精度）。同速解析示例与终点数值见手册。未把同一时刻不同速度的力比当成同速证据。
4. 现有 `paired.equality/swap/invalid/atomicity/lifecycle/limits/bundle/cli`：8/8 通过，`paired-tests.log`。已有目录再次导出实际退出 3；`comparison.json` SHA-256 前后均为 `18226cd26251ab9bb2d1a3e1e241ffabd21cd2f75b9ccffdc8d55c858dc3b089`，未覆盖。其他失败注入和状态边界属于已有测试所覆盖的具体用例，不扩展为全系统可靠性结论。
5. 使用同提交的真实 Qt 审核版运行 `--paired-smoke-dir`：进程退出 0；产生截图、`paired-layout.json` 和对比包。冒烟执行失败反馈、reset、start、pause、step、reset、export，检查两个 GL 场景及原会话冻结配置。它使用 A/B 相同 0.65 m²，导出 reset 后 `accepted_steps=0` 的 partial/ready 单点，**不是** 0.4/0.9 m² 完整桌面实验。
6. 从手册提取其独立 Python 核验代码对原包执行，退出 0；在另一个测试副本中清空 `aero_x_N` 并更新 comparison 文件中的 CSV 摘要后，手册核验器以 `missing field` 明确失败。这只测试手册核验器的缺测处理。对同一受篡改副本运行程序离线报告，因 CSV 与原 manifest 的 SHA-256 不符而退出 3，未生成报告；它验证摘要拒绝，不证明报告对重新签名的缺字段 CSV 的处理。

7. 用户解除全屏遮挡后，在审核版实际输入同一冻结燃油配置、两侧 Coupe、CdA 0.4/0.9 m² 和 5 s。运行中暂停，稳定在 0.007 s / 7 步，之后继续到 5 s / 5000 步；导出到全新 `desktop-run1`，界面确认完成。重置后显示 0 s、0 步、代次 1 和单点，再次运行至 5 s / 5000 步，导出 `desktop-run2`。两次各有 5001 点，范围 0—5 s，首次/重置代次分别为 0/1；手册核验器逐行通过，两次 A/B CSV 各自哈希与 CLI 基线一致，共同冻结选项一致。见 `desktop-run-verification.log` 和两个原始目录。
8. 从首次桌面导出的两侧 manifest 使用 CLI `--replay`：各退出 0，5001 行、哈希/结构匹配，归一化差 0。按手册 `--report-a`、`--report-b`、`--report-html` 重新读取桌面记录：受限环境内首次原子发布退出 3，未生成目标；经正式权限流程运行同一操作退出 0，生成 `desktop-reread.html`。该错误及后续结果分别保存在 `desktop-reread.log`、`desktop-reread-escalated.log`。GUI 手动取消对话框未另行测量；已有原生自动冒烟覆盖已有目录失败反馈，不等同全部存储故障覆盖。
9. 实际运行发现曲线绘制错误：第二条路径继承第一组点标记的画刷，曲线和起终点连线之间被错误填色，看似存在巨大差异；CSV 和物理计算未改变。`src/paired_window.cpp` 在画每条线前显式设 `Qt::NoBrush`，并新增重合曲线像素回归。原代码加测试的真实 Qt 冒烟退出 4，修复后退出 0；日志及 `plot-green/` 保留在证据目录。随后以相同参数启动修复版，完成 5 s / 5000 步，真实界面不再出现原来的大块填充；导出 `desktop-fixed` 并运行手册核验器，5001 点逐行通过，A/B CSV 哈希分别与 `desktop-run1` 相同。修复版 EXE SHA-256 `06d56826c654b7e64574448e5dc5ce123f88b0e3aa02301c196ff09a03a3dd0e`；构建及核验日志为 `qt-fix-build.log`、`desktop-fixed-verification.log`。此为已有错误的最小修复，不是 P3 新界面功能，也不代表规范关口关闭。

## 未完成与边界

- 曲线显示修复后原生自动冒烟及手工同参数完整运行、导出通过；手工暂停、恢复、重置与重复导出使用的是修复前审核版，不能说修复版手工重跑了全部这些交互。实验解释交付为手册内容，未加入产品界面或关闭 003 的 G1/G2/G3。悬架旧结果仅属于原记录的版本，未转移到本提交；没有重跑长仿真。
- 数值公式/不变量核对是软件证据，不是独立家族评审、实车标定、holdout 或 CFD 验证；这些均未完成。测试日志、截图和 CSV 是本地原件，未提交或上传；如需迁移，保留完整目录和 SHA-256，重新计算哈希后引用。
