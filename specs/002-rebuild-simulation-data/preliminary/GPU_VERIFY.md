# SPEC002 手动 GPU 对照验证

对应需求：[FR-006、FR-011、FR-015、FR-016](../spec.md)。本附件只验证既有假设实验的数值一致性，不引入新车辆模型、训练、推理或 CFD。

当前状态：用户已于 2026-10-29 08:28 UTC 执行完整对照，三张 RTX 4090 均完成 135 点和 UDDS/HWFET 计算。81 组数值检查全部通过，最大归一化误差 `1.3093855289626934e-16`，容差仍为 `1e-10`；内部运行退出码为 0。已通过终端 SSH 只读收取原始回执并校验哈希，见[本次结果及证据边界](gpu-run-001/README.md)。科学状态仍为尚未验证。

此前用户提供的[设备探测片段](user-cuda-probe.json)显示 Python 3.12.3、PyTorch 2.10.0+cu129、CUDA 12.9，以及三张 RTX 4090 各自得到 `14.0`。该历史片段没有最后的 `CUDA_CHECK_PASS` 或退出码；不补写它，也不覆盖两次 MCP 拒绝记录。

## 计算内容与门槛

1. 验证输入、脚本及原始 CPU 结果的固定哈希；两份 EPA 源文件使用初算固定哈希。
2. 用现有 `calculate.py` 在服务器重新计算 135 点和 UDDS/HWFET，先与 Windows 已归档结果比较。
3. 每张 GPU 分别用 `torch.float64` 重算九列力/功/轮速/载荷及附着标志，与本次服务器 CPU 结果比较。
4. CPU 为工况准备功率零点分段和二点 Gauss 积分节点；GPU 在节点上计算三次功率多项式，并归约正/负轮端功及滚阻/气动耗散。每个分段上二点 Gauss 对三次多项式精确，只有浮点舍入误差。它与初算的直接多项式积分使用不同求积表达式，但仍共享同一物理假设，不能称独立实验验证。
5. 逐卡检查功预算，三卡所有检查通过才输出 `SPEC002_GPU_COMPARE_PASS`。任何缺卡、版本不符、非有限值、哈希错误或超容差都会失败；不存在 CPU 自动回退。

容差继续使用 `1e-10`。每列误差为 `abs(actual-reference)/max(abs(reference),1 SI单位)`；能量预算先按 `max(W_positive,abs(W_negative),1 J)` 归一化。物理量及其单位沿用 [inputs.json](inputs.json)，不改变冻结门槛。CPU 与 GPU 不要求字节相同，因为运算顺序及归约可能不同，参见 [PyTorch 2.10 数值精度说明](https://docs.pytorch.org/docs/2.10/notes/numerical_accuracy.html)。张量显式指定双精度和 CUDA 设备，参见 [torch.tensor 参数](https://docs.pytorch.org/docs/2.10/generated/torch.tensor.html)。

## 环境与执行

[gpu-runtime.json](gpu-runtime.json)记录已存在的远程环境；该附件不安装或升级包，不成为 Windows 应用构建依赖。PyTorch 在当前 Windows Python 中不存在，因此本地仅运行标准库准备测试和 shell 语法检查，完整 PyTorch/CUDA 路径需要服务器执行。

远程包包含 manifest 所列脚本/配置/原始结果，以及 `sources/uddscol.txt`、`sources/hwycol.txt`。SFTP 上传被连接器拒绝，未上传文件；自动步骤只创建了一个空目录。固定提交的匿名 GitHub 下载地址实际返回 404，因此本次交付离线 ZIP 包，由用户手动上传。原始两份 EPA 文件保持初次取得的相同字节；不需要再次联网下载或提供 GitHub 凭据。入口验证所有文件哈希后才开始测试与计算，不修改连接器审批策略。

已经取得并校验包后，在包目录执行：

```bash
bash run-gpu-validation.sh
```

入口先运行两组共 10 项标准库测试，再执行 CPU 和 GPU 对照。每次以 `umask 077` 创建不同的 `gpu-run-XXXXXXXX` 目录，保留全部日志及 `exit-code.txt`，不会覆盖旧结果。输出目录成功创建并安装退出处理后，正常退出或命令失败都会打印 `RUN_DIRECTORY=...`、`EXIT_CODE=...`；成功另有 `SPEC002_GPU_COMPARE_PASS`。目录创建前失败或进程被强制终止时，以终端错误为准，不保证生成回执。

主要产物：`cpu/results.json`、`cpu/demand-grid.csv`、`gpu-validation.json`、`bundle-check.log`、`scalar-tests.log`、`preparation-tests.log`、`cpu.log`、`gpu.log`、`exit-code.txt`。如果执行在生成 JSON 前失败，使用对应日志和退出码诊断，不伪造完成结果。

使用服务器现有 Bash、mktemp 和 Python 标准库解压；先对完整 ZIP 校验 SHA-256，再解压到新建私有目录。ZIP 的名称、哈希与交接状态见 [gpu-handoff.json](gpu-handoff.json)。此包只包含小型计算文件，不含大型模型或厂家 CAD。校验失败停止，重试使用新目录以保留失败现场。

后续复算完成后保留终端末尾和运行目录；可用 MCP 只读下载，或在正常授权范围内通过终端 SSH/SCP 收取回执。本次 MCP 自动遮盖了部分非敏感检查项名称和路径，因此改用只读 SCP 保留原始字节，未改连接器审批设置，也未代为执行先前被拒绝的计算命令。即使数值对照通过，科学状态仍是 `not_validated`，跨家族模型/证据双关尚未完成。此次是执行链和算术核对，不是三卡性能基准测试。

## 准备阶段验证（历史）

- 新测试先运行并得到 5 项预期失败（验证器尚未存在），实现后 5/5 通过；原初算测试 5/5 通过。
- shell 入口通过 Git Bash 的 `bash -n`；解析通过不代表 Linux 全链执行通过。
- 准备提交时本地实际 PyTorch/CUDA 路径未执行，远程完整对照待用户执行；该阶段回执保留于 [gpu-preparation-checks.json](gpu-preparation-checks.json) 和 [gpu-handoff.json](gpu-handoff.json)。后续实际执行与收取证据另存 [gpu-run-001](gpu-run-001/README.md)，不改写历史回执。只读同家族核对不代替跨家族科学验收。
