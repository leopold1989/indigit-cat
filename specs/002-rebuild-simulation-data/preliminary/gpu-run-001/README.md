# SPEC002 首次完整三卡对照回执

用户于 2026-10-29 08:28:20 UTC（北京时间 16:28:20）运行已交付的离线包。三张 RTX 4090 均完成 135 个设计点和 UDDS/HWFET 工况；**81 组数值检查通过，内部运行退出码为 0**。这只证明本次假设模型的数值一致性，科学状态仍为 `not_validated`，跨家族独立复核尚未完成。

执行包对应准备提交 `fb893afcc7f985c111bbe3e1891fd9d93e1ec7c3`；输入及脚本由 [bundle manifest](../gpu-bundle-manifest.json) 固定。服务器运行目录为 `/nfs/indigit-cat-leiwu/spec002-verify-pbf389yX/gpu-run-ram4KWh9`。运行环境为 Python 3.12.3、PyTorch 2.10.0+cu129、CUDA 12.9，显式使用 `float64`。

## 检查结果

| 项目 | 结果 | 证据 |
|---|---|---|
| 包内文件完整性 | 10 份脚本/配置/原始结果及 2 份 EPA 文件通过 | [bundle-check.log](bundle-check.log) |
| 标准库测试 | 两组各 5 项，共 10 项通过 | [scalar-tests.log](scalar-tests.log)、[preparation-tests.log](preparation-tests.log) |
| 服务器 CPU 与原归档 | 21 组对照值完全相同；135 行需求 CSV 字节相同 | [CPU 结果](cpu/results.json)、[需求表](cpu/demand-grid.csv) |
| GPU 0 / 1 / 2 | 每卡 20 组检查均通过；每卡最大归一化误差均为 `1.3093855289626934e-16` | [gpu-validation.json](gpu-validation.json) |
| 固定门槛 | `1e-10`，未改变 | [输入检查策略](../inputs.json)、[GPU 验证器](../gpu_verify.py) |
| 完成标记与退出码 | `SPEC002_GPU_COMPARE_PASS`、内部退出码 0 | [gpu.log](gpu.log)、[exit-code.txt](exit-code.txt) |

81 组包括 21 组 CPU 对照和 60 组 GPU 检查，共 5307 个标量比较；它们与前述 10 项标准库测试分别计数。本地收取时重新计算了 GPU 报告内的 30 组工况能量/预算误差，并核对全部检查项名称、数量、容差与逐卡最大误差。GPU 网格的原始张量没有导出，网格证据是冻结验证器记录的误差汇总，不声称收取阶段独立复算了那些原始 GPU 数值。

完整 CPU JSON 并非字节一致：Python 版本由 3.12.6 变为 3.12.3，两个工况的逐段动能累加尾差各相差约 `9.09e-13 J`。首次收取检查中“除 Python 版本外整个 JSON 相同”的假设因此失败；随后明确记录差异，并按既有 `1e-10` 归一化容差核对，两工况端点动能差均为 0，其他结果字段一致。未修改初算脚本、GPU 验证器或门槛。具体数值见 [receipt-checks.json](receipt-checks.json)。

服务器 CPU 结果仍保留原计算器写入的 `gpu.execution=not_run` 字段，描述该 CPU 计算步骤自身；本次 CUDA 步骤的实际状态以单独的 [gpu-validation.json](gpu-validation.json) 为准。原始输出不作事后改写。

## 原始文件与收取完整性

先通过 MCP 只读读取时，连接器自动遮盖了三个非敏感检查项名称和若干路径。因此改用终端 OpenSSH/SCP 只读下载原文件，启用 `StrictHostKeyChecking=yes`。收取阶段仅运行远程 `sha256sum` 和下载，未改审批策略、未写远程文件、未执行先前被拒绝的计算命令。

9 份原始产物逐字节保留；其 SHA-256 与远程相同。另核对离线 ZIP、manifest、四份脚本/输入及两份 EPA 来源，共 17 个远程哈希；本地还逐项验证 manifest 中的 12 份内容。[远程哈希输出](remote-sha256.txt)与[收取核验结果](receipt-checks.json)可交叉检查。原始 GPU JSON 的 SHA-256 为 `6371727563127092d3edaa4197b4e606a2c44fc05016a5d2ad42c64a625eec91`。

归档包含 [CPU 日志](cpu.log)以及上述报告、测试日志和退出码。历史 [交接回执](../gpu-handoff.json)、[准备检查](../gpu-preparation-checks.json)和此前 MCP 拒绝记录保持原样；它们的“待执行”状态描述当时事实，本目录记录后续完成事件。

## 外层粘贴错误与证据边界

[用户终端片段](user-terminal.txt)在成功标记及 `EXIT_CODE=0` 后出现 here-document 缺结束标记和 `SHbash: command not found`。这与粘贴时 `SH` 结束标记粘连相符；没有完整外层命令，不能确定具体粘贴位置。外层 shell 退出码未提供，不宣称整个粘贴命令退出 0。这些错误不在内部运行日志中；已取得的内部退出码、完整产物、哈希及数值检查足以确认本次计算完成，无需仅因该粘贴错误重跑。

车辆参数仍为 `assumed`，EPA 工况是规定速度输入，不是该原型的实测性能。三卡使用相同物理假设；本次未执行 CFD、DoMINO 推理/训练、车辆精度验证或三卡性能基准测试。科学验收和跨家族模型/证据双关仍未完成。本次归档只改变证据和说明，未改产品代码，未运行 C++ 全量构建或 CTest。
