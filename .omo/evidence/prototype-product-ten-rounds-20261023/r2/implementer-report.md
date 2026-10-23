# R2 / REQ-039.2 实现交接

状态：已实现、已本地验证、已提交，未推送。只完成 R2，没有启动 R3。

- 提交：`fb3a654792dd6b181fc5464cb8165d872b3dfdb8`
- 标题：`feat(study): add controlled ICE and EV templates`
- 基线：`feb13342f6fbc2e694347bb20ca50f731c6e2ad3`
- 分支：`codex/prototype-product-10rounds-20261023`
- 工作树：`C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`
- 执行环境：`C:/Python312/python.exe`，实际 `Python 3.12.6`；仅标准库，没有安装依赖。
- 原始证据：`.omo/evidence/prototype-product-ten-rounds-20261023/r2/`

## 改动文件与实现行为

本次提交仅含以下 8 个产品文件：

1. `tools/design_study/templates.py`：固定四个名称的注册表、`load_template(name)` 与 `write_template(name, output)`；先经 R1 `load_definition` / `make_plan` 完整准入，再以 `open("x")` 独占创建，拒绝覆盖已有路径。加载得到的 model/powertrain 必须匹配注册名称。没有复制参数解析、域校验或原生 model/csv 元数据。
2. `tools/design_study/cli.py`：增加 `template --name NAME --output NEW_JSON`；成功返回 `created`、实际路径、study ID 和身份；文件写入失败退出 1，结构化 `output_io.path` 为实际输出路径，stdout 失败仍标 `$stdout`。缺失输入 `input_io.path` 改为实际输入路径，其余 JSON 参数错误仍保持 R1 精确结构路径。
3. `tools/design_study/examples/legacy-ice.json`
4. `tools/design_study/examples/legacy-ev.json`
5. `tools/design_study/examples/extended-ice.json`
6. `tools/design_study/examples/extended-ev.json`
7. `tests/design_study/test_templates.py`：12 项测试，直接运行 CLI 或共享公开 API；包括 declared/undeclared 双变量、候选/工况重复覆盖、嵌套重复 JSON key、无效动力类型、模板身份漂移、标签等价、现有二进制 sentinel、缺失输出父目录和缺失输入路径。
8. `tools/design_study/README.md`：记录实际命令、模板 v1、物理假设、受控分组、工况、输出失败语义和当前能力边界。

四模板为 `legacy-ice`、`legacy-ev`、`extended-ice`、`extended-ev`，分别冻结 model 与 combustion/electric。每个物理参数记录均显式 `source=assumed`、`calibration_status=unvalidated`，reference 含具体示例路径与 `controlled-template-v1`。不是实车 benchmark，未添加目标或目标函数。

共同基准为 1600 kg、CdA 0.65 m²；`light` 只变质量至 1400 kg，`low_drag` 只变 CdA 至 0.55 m²。mass 组只比较 base/light，drag 组只比较 base/low_drag。根协调者已确认这些数值可用作显式 assumed/unvalidated 教学假设。

三工况为平路加速（0 m/s、throttle 0.7）、平路摩擦制动（20 m/s、throttle 0、brake 0.5）与恒坡加速（rise/run 0.05）。时长均 2 s、step 0.01 s。每模板 9 例、每例计划 201 行、共 1809 行、预留 run/replay 18 次。没有声称完成停车、0–100 加速或首期六场景。

R1 继续拒绝未声明候选差异、重复覆盖、非法输入/范围、转向/侧风/AeroMap 与 dynamic/prototype。工况差异保存在 scenario overrides，候选差异保存在 candidate overrides 与声明比较组；没有隐式覆盖优先级。

## 实际验证及结果

所有新执行启用 `PYTHONDONTWRITEBYTECODE=1`；最终证据执行还显式设 `PYTHONIOENCODING=utf-8`。没有尝试删除已有产品 `__pycache__`。

| 命令 / 检查 | 实际结果 | 原件 |
|---|---|---|
| `C:/Python312/python.exe --version` | 0，Python 3.12.6 | 执行会话回执 |
| 实现前 `C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_templates.py -v` | 1；11 tests、12 failures，无 import error；缺 template 命令及缺失输入 path 断言失败，原有复用校验正反例已通过 | `r2/red.txt` |
| 临时移除 template model/powertrain 绑定校验，运行 `... -p test_templates.py -k source_identity -v` | 隔离后退出 1；1 test 两个 subtest 都是预期 `StudyError not raised` 失败；随后恢复校验 | `r2/identity-red-isolated.txt` |
| `C:/Python312/python.exe -m unittest discover -s tests/design_study -p test_templates.py -v` | 0，12/12，约 1.96 s | `r2/targeted-final.stdout` / `.stderr` |
| `C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v` | 0，30/30，8.619 s | `r2/full.stdout` / `.stderr` |
| `C:/Python312/python.exe .omo/evidence/prototype-product-ten-rounds-20261023/r2/verify.py` | 0，19 次已完成子进程命令、5 组断言通过 | `r2/verify.py`、`r2/verification.json` |
| 已加载 programming skill 的 `scripts/python/check-no-excuse-rules.py tools/design_study/templates.py tools/design_study/cli.py tests/design_study/test_templates.py`（用注册 Python 运行） | 0，`no violations in 3 file(s)` | `r2/programming-audit.txt` |
| `git diff --check`、`git diff --cached --check` | 均 0；无 whitespace error；Git 自动换行提示未当错误隐藏 | `r2/diff-check.txt`、执行会话回执 |
| `git commit -m "feat(study): add controlled ICE and EV templates"` | 0；仅上述 8 个文件 | 提交 `fb3a654792dd6b181fc5464cb8165d872b3dfdb8` |

`identity-red.txt` 保留首次 mutation 反例：model 子例预期失败后创建输出，导致 powertrain 子例 FileExistsError。测试已调整为每子例独立路径；正确隔离的两项 RED 另存 `identity-red-isolated.txt`，原始记录未删除。最终全量测试是调整后的版本。

实际 CLI 的逐条 argv、cwd、exit 保存在 `verification.json`，没有把计划当求解结果：

```text
C:/Python312/python.exe -m tools.design_study template --name NAME --output <临时目录/NAME 中文.json>
C:/Python312/python.exe -m tools.design_study validate --input <同一文件>
C:/Python312/python.exe -m tools.design_study plan --input <同一文件>
```

四个 NAME 均实际执行以上三命令且退出 0。原始生成 JSON 保存在 `r2/NAME-generated.json`，命令 stdout/stderr 为 `r2/NAME-template.*`、`NAME-validate.*`、`NAME-plan.*`。每个模板另通过实际 CLI 规划仅改标签的定义，study identity 改变，cases（包含 options、case identity、contract、row budget）完全相同，输出为 `r2/NAME-relabeled-plan.*`。

实际 plan 还逐例校验了当前原生 model/csv 绑定：legacy 平路 `assumed-1d-v0.1` / `longitudinal-demo-1`，legacy 恒坡 `assumed-1d-grade-v0.1` / `longitudinal-grade-demo-1`；extended 平路 `assumed-fixed-split-slip-thermal-v0.8` / `longitudinal-slip-thermal-8`，extended 恒坡 `assumed-fixed-split-grade-slip-thermal-v0.5` / `longitudinal-grade-slip-thermal-5`；manifest 均 `vehicle-experiment-manifest-1`。这些来自共享 R1 计划层，模板未复制版本表。

对实际已有二进制 sentinel 调用 `template --name extended-ev --output <existing binary 中文.json>`，实际退出 1、stdout 空，`output_io.path` 与输入输出目标完全一致。前后 SHA256 均为：

```text
c70f7aaa3b710da777c1a9795db59e1352468e14f6d27409552259417167c54e
```

详见 `r2/existing-output.stdout`、`.stderr`、`verification.json`。该 sentinel 不是合法 JSON，证明拒绝不依赖旧输出内容。

## 清理、所有权与自审

验证脚本使用自己的 `TemporaryDirectory`，19 次 subprocess.run 全部返回后退出 context，清理成功并将回执写入 `verification.json.cleanup`。测试临时目录由 unittest cleanup 清理。保留四模板原始输出和诊断文件作证据；没有求解器进程，native_solver_invocations=0。已有 `tools/design_study/__pycache__` 和 `tests/design_study/__pycache__` 保留，未重试删除。

programming 自审：templates 模块只负责固定示例发布，cli 只负责命令边界，test_templates 只负责模板合同。核心仍传递冻结 `StudyDefinition` / `StudyPlan`；没有 Any/cast/ignore、第三方依赖、宽泛异常捕获、参数域重复实现或领域层修改。新增代码无 tagged-type if/elif 分发链；CLI 保持 exhaustive match。三个 Python 模块均低于 200 非空非注释行。共享定义/计划边界负责数值准入，不新增 Python 物理方程、燃油/电量/能量提交或科学记录路径。

提交后实际 `git status --short` 只剩 root 原有文件：

```text
 M .omo/notepads/prototype-product-ten-rounds-20261023.md
?? docs/evidence/EVD-030.md
```

未修改/提交这些文件，未写 C++、CMake 或其他需求/证据卡。任务报告和 r2 原始证据为授权的本地交接，不包含在产品提交。没有 PUSH；root 负责候选绑定复核和后续 PUSH。

## 阻塞与未验证边界

没有 R2 实现阻塞。科学状态保持 unvalidated，未经跨模型家族独立复核。C++ 构建、CTest、clang-format/format-check、真实求解器执行、求解器输出/replay、性能与科学精度均本轮 NOT-RUN：本轮仅 Python 工具改动，任务要求不作无关 C++ 全重建，原生执行由 R3 负责。未安装 Biome/LSP、ruff、basedpyright，也未将私有技能 checker 宣称为项目必需依赖。

尚未验证模板在原生求解器上的动力/热数值行为；extended 空气密度字段仍只是兼容输入，实际大气由原生模型产生。未选择的原生动力/轮胎/热默认仍为 assumed，依据计划 native_defaults_reference 和逐例版本可追溯。新文件写入途中 I/O 失败可能留下不完整新文件，文档明确说明且不会返回 created；现有文件保护已实际验证。
