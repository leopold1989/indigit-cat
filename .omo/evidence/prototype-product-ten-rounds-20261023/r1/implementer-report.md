# R1 实现交接：严格纵向研究定义与规划

日期：2026-10-23。角色：唯一产品代码写者；未委派。范围：REQ-039.1。
工作树：`C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`。
分支：`codex/prototype-product-10rounds-20261023`。
开始源码：`eb65117cccd26dcff8b543092f3a426ed45cea07`。
提交：`7040e83d4e3c051909149270b37b0d22395a4a9d`，`feat(study): add strict longitudinal study planning`。
已核对提交仅含上述 R1 的 14 个产品文件；不推送，由 root 复核后推送。

## 已实现行为

`python -m tools.design_study validate --input FILE` 与 `plan --input FILE` 现可实际执行。
仅支持 `longitudinal-design-study-1`、legacy/extended、combustion/electric 和现有 CLI 的
13 项显式 SI 标量。五类来源、来源引用、校准状态、有限范围、目标/比较组引用均严格解析。
定义、参数、案例及计划为 frozen dataclass 和 tuple；异常保持 Python traceback 所需可变性。

输入上限 256 KiB、嵌套上限 16；拒绝重复 key、未知字段/版本、NaN/Inf、布尔冒充数值、
无效 Unicode、越界 ID/标签/集合、缺单位/来源/必需值、非法原生参数域及无界展开。
显式 null 保留为缺失，规划拒绝，不变成零或物理默认值。
候选 × 工况有界展开；重叠覆盖拒绝；比较组不能隐藏未声明候选差异。

所有 JSON 数值规范化为有限 binary64，等值整数/浮点/指数编码与 ±0 同身份。
对象键排序、列表顺序保留；研究 SHA256 绑定完整规范定义；案例 SHA256 另外绑定原生
model/csv 版本、动力类型、候选/工况 ID 与全部标量。标签不改变数值/案例身份。
计划含逐例 options、版本、行数、总行数、run + replay 调用预留和冻结资源上限。
采样计数沿原生 ceil 与 n*step 校正规则，计入初始化和最后不足整步，最多 200000 行。

退出 0 为成功，2 为输入/预算错误，1 为输出 I/O 失败；错误 stderr JSON 含稳定 code/path/reason。
不调用原生求解器，不输出 CSV/manifest，不实施 Python 物理积分，不作科学精度声明。
README 固定全部实际 schema、CLI、单位/域、身份算法、资源和扩展模型默认值来源合同。

## 改动路径（14 文件，作为一个 R1 原子提交）

- `tools/design_study/__init__.py`、`__main__.py`：公开接口与模块入口。
- `tools/design_study/cli.py`：argparse 边界、结构化诊断与计划 JSON 输出。
- `tools/design_study/definition.py`：定义组装。
- `tools/design_study/parameters.py`：13 项 SI 元数据及分别核实的 legacy/extended 参数域。
- `tools/design_study/planning.py`：展开、比较约束、身份、行数及调用预算。
- `tools/design_study/errors.py`：窄类型错误。
- `tools/design_study/schema.py`：不可变领域容器与枚举。
- `tools/design_study/json_input.py`：有界 JSON、重复 key 路径、基础字段与规范编码。
- `tools/design_study/definition_parts.py`：集合、目标、引用及资源记录解析。
- `tools/design_study/README.md`：直接相关 schema/CLI 文档。
- `tests/design_study/test_definition.py`：18 项行为测试。
- `tests/design_study/fixtures/four_cases.json`、`invalid_grade.json`：完整 assumed 正反夹具。

新增聚焦模块属于 brief 允许的职责拆分。全部产品实现文件不超过 144 非空非注释行；
测试文件 208 行，处于 200–250 警戒段，未来新增测试应按职责拆分，不突破 250 行。
未改 C++、CMake、其他既有测试、REQ、状态列或外部依赖。

## RED → GREEN 证据

首先写真实 CLI 测试与明确未实现的诊断脚手架，再执行：

```text
C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_definition.py -v
Ran 14 tests in 2.759s
FAILED (failures=45)
```

失败为真实行为断言：四例计划期望 exit0 却得到 exit2、缺少正确字段诊断路径等；
没有 import 或语法错误。完整原始 RED：`.omo/evidence/prototype-product-ten-rounds-20261023/r1/red.txt`。

实现后首轮 14/14 通过，随后补公开接口深层不可变、实际 contextlib 传播、边界和标签行为测试。
最终对当前产品源码执行同一完整测试命令（TMPDIR 指向指定任务临时目录，禁写新 bytecode）：

```text
Ran 18 tests in 6.433s
OK
exit 0
```

原始 GREEN：`r1/green.txt`。覆盖明确 SI、缺值/非有限/bool、未知/重复字段、资源上限、
原生行数边界、比较覆盖冲突、目标单位/引用、模型域和真实 JSON 输出。

## 实际 CLI 命令与结果

以下均从任务工作树执行，解释器 `C:/Python312/python.exe` 实测为 3.12.6：

```text
C:/Python312/python.exe -m tools.design_study --help
exit 0 -> r1/help.txt
C:/Python312/python.exe -m tools.design_study validate --input tests/design_study/fixtures/four_cases.json
exit 0 -> r1/validate.json
C:/Python312/python.exe -m tools.design_study plan --input tests/design_study/fixtures/four_cases.json
exit 0 -> r1/plan-first.json
C:/Python312/python.exe -m tools.design_study plan --input tests/design_study/fixtures/four_cases.json
exit 0 -> r1/plan-second.json
C:/Python312/python.exe -m tools.design_study plan --input tests/design_study/fixtures/invalid_grade.json
exit 2 -> r1/invalid-grade.stderr.json; stdout 为 0 字节
```

四例各 4 行，共 16 行，预留 8 次调用。两次计划字节一致，SHA256 均为
`39b5211847f70aef2882e08e91ffdec206faf5657377b2ac91d0c29bf85c840c`。
研究身份：`b44e635919711f049b94d76b9fb1fb224a26a18781728dc46e2269ebeab0b0b2`。
非法坡度诊断：`out_of_domain`，路径 `$.baseline.road-grade.value`。
另在指定 TMPDIR 下新建空工作目录，以实际模块 CLI 运行非法夹具，返回 2，目录项仍为空；
没有 solver 输出。回执：`r1/no-solver-artifacts.json`，临时目录由其所有者正常释放。
概要及退出码：`r1/qa-summary.json`、`r1/exits.txt`。
对象键重排、等值数字写法和负零等同性由真实子进程测试覆盖。

## 审查与其他检查

执行 Python stdlib 规则审计：
`C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study`。
最终 exit0，`no violations in 11 file(s)`，原件 `r1/python-audit.txt`。
首次审计曾指出 5 个 JSON 边界 match 缺少 assert_never；已改为穷举 JSON 变体并保留类型错误分支。
`git diff --check` exit0；仅 root 现有 notepad 有 LF/CRLF 提示。
root 的只读 Ruff/LSP 检查发现一处未使用 Model 导入，已删除；root 后续确认诊断 0。

自审：文件职责明确；未验证 JSON 留在解析边界，规划消费不可变类型；
没有 Any/cast/type-ignore、宽 except、shell/网络/安装依赖、未核实求解选项或随机身份；
无燃油/电量/能量提交逻辑。仅输入错误被明确转换，缺值和原生失败不会输出假成功。
所有断言验证行为，不断言源码文本；关键期望值为手算四例/每例四行/八次调用。

R1 不改 C++/CMake，因此未重复全量原生构建。root 报告当前基线 266/266 CTest、format-check0，
并对当前 R1 执行 18/18 测试和 6 项相邻原生回归；这些是 root 的回执，不冒称本写者运行。
不同模型家族独立复核未执行，本改动仍为“未经独立复核”。

## 身份、清理与剩余限制

全部 14 个产品文件 SHA256：`r1/source-sha256.txt`；完整 QA 原件根目录为
`.omo/evidence/prototype-product-ten-rounds-20261023/r1/`（被项目忽略，不强制提交）。
保留其他写者的 `.omo/notepads/...`、`docs/NEXT_STEPS.md` 与未跟踪 `docs/evidence/EVD-030.md`。
未触碰外部 SDK、其他工作树、V:、父任务临时目录或用户原始数据；未推送。
全部 CLI 子进程由同步 subprocess.run 等待退出；无启动的求解器进程。

尝试删除仅本任务生成的 `tools/design_study/__pycache__` 和 `tests/design_study/__pycache__` 时，
自动审批以 `blocked by policy` 拒绝了 PowerShell 清理命令，未提供更细原因；
未切换手段绕过，保留两处可再生忽略缓存，不将其入库。

没有实现阻塞。实际运行、记录字节/磁盘/墙钟限制和二进制身份匹配属于 R3；
R1 的行/次数准入不证明实际 CSV 字节数、稳定积分或求解成功。
extended 非选择项来自已标明的 native assumed 模型合同；其中空气密度输入为原生兼容字段，
实际密度由环境/海拔替换，README 和计划均明确提示。
真实车辆输入、独立参考数据与科学有效性证据缺失；两夹具仅为 assumed 教学输入。
