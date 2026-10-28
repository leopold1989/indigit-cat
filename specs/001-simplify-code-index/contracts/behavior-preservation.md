# 精简前后行为保持契约

依据：[spec.md](../spec.md) FR-003—007、[research.md](../research.md) C01/C02。本文件是本功能的兼容约束，不新增科学验收或产品 API。

## 1. C01：报告路径转换

现有外部入口：[writeExperimentReport](../../../include/vehicle/experiment_report.hpp)，CLI 由 [headless.cpp](../../../src/headless.cpp) 的报告参数转交。公共转换：[io.hpp](../../../include/vehicle/common/io.hpp)。

| 场景 | 必须保持的结果 |
|---|---|
| ASCII、中文、空格目录及 CSV/manifest/report 叶文件名 | 相同文件被读取；展示保留正确 UTF-8；相同输入 HTML 字节相同 |
| 空文件名、点/双点、斜杠/反斜杠、冒号、NUL、父目录/绝对路径 | 原校验顺序及错误行为不变，不能变成外部文件读取 |
| canonical 后 CSV 越出清单目录 | 拒绝；符号链接场景在支持环境实际测试，不支持时明确记录 |
| CSV 字节数/哈希不符、未知 schema/模型、超限输入 | 原诊断、状态及拒绝保持；不新增默认值 |
| 输出已存在、输出别名/硬链接指向输入、父目录不存在 | 保留用户原字节，失败明确，不创建伪成功；临时资源按原规则清理 |
| 常规报告、比较报告、支持的历史记录 | 原表格内容、字段、状态、错误文本与编码不变 |

局部转换函数删除后，输入验证、canonical、文件读取、大小/哈希检查、HTML 转义、独占发布和所有异常处理仍由原逻辑负责。不得顺手合并 JSON quote 或文件读取器。

基线覆盖：common.*、report.*、cli.manifest_roundtrip、cli.replay_determinism、cli.replay-export 及其 fixture。新增中文端到端场景扩展现有 report 测试分支，优先避免修改中央测试注册。

固定 legacy/extended × electric/combustion 四组短算例；默认平路、相同参数、同工具链与配置、单线程，使用相同 CSV 叶文件名。前后 CSV 所有字节（含全部物理列、时间轴和空单元格）、manifest 和基于这些输入的报告字节一致。另以现有 grade、映射、partial replay 相关注册覆盖记录兼容；任何额外接触到的代码必须扩展影响分析。

## 2. C02：设计研究 CLI 格式

入口：[cli.py](../../../tools/design_study/cli.py) 的 `plan_document` 与 `main`；调用形式保留 `python -m tools.design_study ...`。

私有格式函数仅接收原调用处已经组装的 JSON payload，返回字符串；严格保留 `ensure_ascii=True`、`sort_keys=True`、`allow_nan=False`、`indent=2`。不追加换行、不打印、不执行 dataclass 转换、不检查磁盘/预算、不转换或吞掉异常。

调用方继续负责：

- plan_document 的 schema、cases/options、native_defaults_reference。
- bundle/verify/report/inspect/replay/sensitivity/compare/evaluate 的 asdict、状态决定和原有退出码。
- sensitivity/compare/evaluate 的 UTF-8 payload 字节上限，超限先失败且不写成功 stdout；精确等于上限保留原行为。
- 原 print 的唯一末尾换行；原 I/O、错误路径及 try/except 范围。

不得替换 run/template/validate/错误输出的紧凑格式，不改变 canonical 身份字符串、持久化文件编码或末尾换行。业务计算、模型调用和原生仿真调用次数保持。

特征测试先在旧实现运行：八个命令的成功与失败状态、plan_document 文本；嵌套对象/空容器/Unicode/引号/控制字符/布尔/整数/浮点/负零；NaN/±Inf 仍按原路径拒绝；三种预算各测等于上限和超出上限，保留具体错误。字符测试使用手写预期或从旧版本封存的固定结果，不能调用待测 helper 生成期望值。

调用位置可用受控依赖返回值覆盖格式分支，但不能只有 mock 测试：既有真实 report、bundle、definition、records、targets、comparison、sensitivity 等 fixture 测试仍须通过。既有保存/路径/篡改/预算反例不删除。原生数值零差异由同环境算例/真实 fixture 的完整数值列提供，不能用假 solver 说明物理正确性。

## 3. 证据与比较规则

1. 先固定源码、补充特征测试、输入、版本、编译选项和结果集合，再运行基线；精简后用同一组测试/输入重跑。
2. 对重复维护点记录原位置与最终实现，C01 两套转换归一，C02 九处格式规则归一；仅移动代码不算收益。
3. 默认非确定性排除清单为空。若确需运行时路径、构建身份或时钟例外，比较前逐字段登记原因，原件保留；不可排除物理数值、时间轴、模型身份、来源、哈希完整性或状态。哈希随被排除元数据变化时，须单独验证各自原件的哈希正确性，不能笼统忽略。
4. 同环境 CSV/JSON 数值零差异；跨平台不要求字节相同，但各平台内基线/候选分别比较。现有 replay 1e-6 不变，不作为精简放宽依据。
5. 任一必要测试失败/未运行或结果差异未解释时，该增量不能通过。静态研究、多个模型意见一致、格式检查成功均不能替代运行证据与科学验收。
