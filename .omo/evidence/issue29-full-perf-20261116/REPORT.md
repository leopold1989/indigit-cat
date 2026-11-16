# #29 当前 macOS 候选：全量 CTest 与正式 CLI 性能验证

本轮执行和数据完整性检查完成；独立 Grok 复核 APPROVE / CLEAR，无阻塞项。候选 `9e66cdb7800cb3cb16fe9a4b5c013d28d5413b6d`，分支 `codex/issue-29-geometry-reuse`；未合入 main。科学验收 **EXCLUDED**。结果仅覆盖本机当前配置，不关闭整个 #29 / Task 34。

## 结论与范围

- 新构建树 `build-issue29-full-perf-20261116`：配置、完整 Release 构建（214 步）、全仓 format-check 均 exit 0。
- 全量 CTest **379/379 PASS，exit 0**，372 fast + 7 long；无缺项、额外项、重名、失败或跳过。CTest 总墙钟 16503.52 s；外层监控为 16503.854813 s，口径不同。
- legacy 与 extended 默认 combustion 场景各连续三次，均为 600 s / 0.001 s / 600000 接受步；六次各自实时比 ≥1、exit 0。没有平均抵消失败，也没有重试。
- 六份 CSV 均 600001 行（含初态），时间从 0 到 600 s 严格递增；manifest 完成状态、字节数、SHA-256 以及同模型场景选项一致。每模型三份 CSV 哈希也相同，这是本轮重复性观察，不是跨实现或科学正确性证明。
- `summarize.py` 本轮 exit 0，95 份冻结输入哈希全部不变。本轮未修改产品代码、测试、容差、注册、CMake 或 Actions；旧日志未代填本轮结果。

## 固定配置与命令

Apple Clang 21 / C++20 / Release / VEHICLE_DESKTOP=OFF / BUILD_TESTING=ON，original-body ON，三个可选测试开关 OFF。配置见 `selected-cache.txt` 和 `registration.json`。这是当前候选的 headless 配置，**不覆盖 Qt 或已关闭的可选测试，也不是中性再分发包配置**。

`prepare.py` 保存显式工具路径、配置、全量构建、格式与注册清单；`run_verification.py` 仅执行一次，不可在现有目录重启。CTest 命令没有测试名或标签筛选，`ctest --test-dir <build> -j 1 --no-tests=error --output-on-failure --output-junit <full-ctest.xml>`。原 long 时限 3600 s，pitch/refinement 为 7200 s；原串行属性未变。完整 argv、UTC、原始输出、退出码在各阶段 invocation/result/exit-code 文件。

之后串行执行 `vehicle_cli --model legacy|extended --powertrain combustion --duration 600 --step-s 0.001 --output <raw/run.csv> --perf-report <case/run.json>`，每模型连续三次；与 CTest 和构建没有重叠。runner 本身最终 exit 0，逐阶段退出码见 `execution-exits.json`。

## 七项 long 本轮结果

| 测试 | 秒（JUnit） | 结果 |
|---|---:|---|
| prototype_powertrain.integration_refinement | 2024.210 | PASS |
| prototype_drive.coupled_pitch | 5797.420 | PASS |
| suspension.static_equilibrium | 672.003 | PASS |
| suspension.accel_brake | 295.437 | PASS |
| suspension.left_right | 298.907 | PASS |
| suspension.coupled_energy | 829.276 | PASS |
| suspension.refinement | 6074.890 | PASS |

CTest 文本保留两位小数，JUnit 保留更多位，不把两者舍入差当作不同运行。两项原超时测试本轮均在原 7200 秒内通过；不据此抹去历史超时或推断耗时改善全由优化造成。

## 六次正式性能测量

| 次数 | exit | CLI 循环秒 | 实时比 | 全进程秒 |
|---|---:|---:|---:|---:|
| legacy-1 | 0 | 12.545510969 | 47.825871858 | 14.259820215 |
| legacy-2 | 0 | 11.599235149 | 51.727548609 | 13.327353021 |
| legacy-3 | 0 | 12.352880134 | 48.571668590 | 14.025942823 |
| extended-1 | 0 | 129.228494917 | 4.642938853 | 135.519459111 |
| extended-2 | 0 | 122.443597354 | 4.900215389 | 129.525301763 |
| extended-3 | 0 | 129.785499192 | 4.623012615 | 137.027894357 |

原数值门逐次为 realtime_ratio = 600 / wall_time_s ≥1；本轮六次均满足。CLI 计时包含逐步 CSV 写入，**不包含 manifest 哈希**；全进程计时包含。每次独立 Python 进程只启动一个 CLI 子进程，Darwin ru_maxrss 单位为字节；CPU 时间、RSS、负载、资源限制和前置 vm_stat 原值分别保存在 process.json、invocation.json 和 *-memory.json 中。不得把外层 monitor 用时或 ps 的 KiB 当成这些字段。

## 主机与运行条件

macOS 26.7.3 / Darwin 25.6.0 x86_64，Intel i9-9980HK、8 核16线程、32 GiB，kern.hv_vmm_present=0。首次沙箱硬件查询失败原样保留在 host.json；原生采集另存 host-native.json。没有新装工具或修改电源配置。`caffeinate -i` 仅阻止命令期间空闲睡眠，不能阻止合盖睡眠。

CTest 环境共 **1629** 个约10秒采样，最大 UTC 间隔 **10.540864 s**，UTC/单调时钟差的 >5 s 诊断标记为 0，查询失败为 0。这不是对未采样瞬间的保证。

- 08:18:29 UTC 至 08:41:33 UTC 记录为电池供电，137 个采样；其余1492个为 AC。用户接电并保持开盖后，日志确认恢复 AC。原测试保留、未重启，不能称整轮持续 AC。
- 09:36:00.649 UTC（coupled_pitch 期间）有 **1** 个 CPU_Speed_Limit=20 的采样，其余为100；原件与提取见 `ctest-power-limit-events.json`。不能推断实际降频幅度或因果。
- 六次性能阶段所有采样均为 AC、CPU_Speed_Limit=100，查询均成功；legacy 每次仅2个采样，extended 为14/13/14个。实际 CPU 温度、频率均 **UNAVAILABLE**，限制值不能替代它们。
- 桌面和系统后台进程仍存在，负载原值保留；未建立严格独占、恒定温度或固定频率的参考机条件。结果是当前本机的软件数值门证据，不构成跨机器性能保证，也不关闭冻结参考环境的全部条件。

## 证据完整性与体积

`frozen-inputs.json` 绑定候选、构建配置及二进制；`summary.json` 和 `summary-command.*` 记录逐门审计。原始性能 CSV 总计 2,862,233,532 字节，位于本机 build/formal-perf，不入 Git；其逐文件路径/字节/哈希在 summary.json，各 manifest 复制到 perf 子目录。完整 Task13 等 CTest 产物仍在本机构建树。

环境 JSONL 以 gzip 无损归档入库，未删除本机原件；`archive-manifest.json` 记录压缩前后哈希和字节。查阅可用标准 gzip 解压；离线重做汇总须同时具备冻结二进制、原始 CSV 和解压后的 environment.jsonl。仓库中的小体积证据不能单独重建大型原始轨迹。

## 剩余边界与复核

Task 34 保持 `[~]`：Qt 帧预算/交互延迟、Linux 对应参考环境、CPack 归档和干净系统部署/缺依赖负例仍未完成；Windows 打包继续 DEFERRED。package.install_layout 本轮通过只覆盖安装布局，不替代 CPack ZIP 或干净系统。0.1% 温度门未批准，其余冻结门槛未变。

独立 Grok 新会话已复核提交 `de2f41b`，结论 **APPROVE / CLEAR**，无阻塞项；原文和两条 LOW 的处置见[复核报告](../../reviews/issue29-full-perf/REVIEW.md)与 sidecar.json。本轮不借用上一轮复核。运行时 turn_context 记录选中 `ccs-xai/grok-4.7` / high；复核正文自述 Grok 4.6，两者均在 model-receipt.json 保留。未独立核实上游后端型号，不用自述覆盖宿主回执。合并未授权，本轮不合入 main。科学验收 EXCLUDED。
