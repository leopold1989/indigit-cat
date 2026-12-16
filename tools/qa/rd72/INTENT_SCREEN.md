# 一次提交同时取得预算审查和四工况比较

操作者在原入口上增加一次精确的 `--include-screen`。模型仍然只交四个字符串，不能选择这个选项，也不能提交路径、工况、预算或第二个提案。成功时同一次 `propose` 的结果同时进入预算审查和四工况初始阻力功率比较。不写文件，不改执行策略，不启动求解器、外部模型、重放或原生运行。`scientific_validation` 保持 `unvalidated`。

比较页就是 `rd72_proposal_screen._project` 的完整值。本入口不复制算式，不调用第二个命令，不生成临时文件。

## 操作例

在仓库根执行。下面把公开质量目标的原始字节交给 stdin，标准输出直接出现在终端，不创建文件。Windows 使用已核实的 `C:\Python312\python.exe` 3.12.6，在已经打开的终端里执行同一段。不要把这段存成脚本，不要设置或绕过执行策略。

```sh
python -B -c 'import subprocess, sys
data = b"{\"schema\":\"rd72-design-intent-1\",\"parameter\":\"mass-kg\",\"target\":\"1540\",\"unit\":\"kg\"}"
raise SystemExit(subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", "tools/qa/rd72/pilot.json", "--include-screen"], input=data).returncode)'
```

风阻面积把 `data` 换成这 86 个字节：

```text
{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}
```

对象后面的空格、LF 或 CRLF 若留在字节里，计入 4096 字节上限，也计入 `intent_sha256`。短例上面这两份没有尾随换行。先对本地输入做 `validate` 和 `plan`。公开示例是 `tools/qa/rd72/pilot.json`。

## 成功输出

退出码 0，stderr 为空。stdout 是一条 ASCII、键已排序、有限数字的 JSON，加一个 LF，整个不超过 16384 字节。顶层恰好三个键：

| 键 | 值 |
| --- | --- |
| `schema` | `rd72-design-intent-screen-1` |
| `review` | 原 `_review(raw, proposal)` 的完整对象 |
| `screen` | 原 `_project(proposal)` 的完整对象 |

`review.original.study_identity` 与 `screen.original_study_identity` 都是冻结研究。`review.study_identity` 与 `screen.proposal_study_identity` 是同一次编辑后的新身份，与冻结身份不同。`review.original.source_sha256` 与 `screen.source_sha256` 相同。目标参数在两边一致。四个 `affected_cases` 对上四条 `scenarios` 的工况和前后 case id，另外八个工况不变，合计 12。预算仍是预计行 48、运行 12、重放 12、调用 24。`invocations_started` 与 `newly_started` 为 0，`further_runs_authorized` 为 false，`pilot_write_approved` 为 false，`results` 为 `unknown`，`source` 为 `assumed`，`scientific_validation` 为 `unvalidated`。

`screen.scope` 保持 `analytical_initial_road_load_only`：legacy 模型，平路，静风，初速为正，油门和制动为零，只改质量或只改 CdA 之一。这是初始瞬间的阻力功率，不是行程能量，不是测量，也不是减重竞赛的名次。

## 功率差的符号

节省的正方向沿用原 screen：相对原始基准少掉的初始阻力功率。质量用 `delta_mass_kg * 9.80665 * Crr * v`，CdA 用 `rho * delta_cda_m2 * v^3 / 2`。`delta` 是基准减目标，取记录到的十进制，不用两个二进制浮点相减的残差。

`change_in_saving_W` 是这份提案的 after 节省减去当前覆盖的 before 节省。

- 质量。1540 kg 低于当前覆盖 1550 kg，四个工况的 `change_in_saving_W` 为正：这份提案比当前覆盖更省初始阻力功率。1599 kg 仍低于基准 1600 kg，但高于当前覆盖，四个工况的 `change_in_saving_W` 为负：比当前覆盖少省。负号表示相对当前覆盖的节省变小，基准对比的 `after_saving_W` 仍为正。
- CdA。0.61 m² 低于当前覆盖 0.62 m²，`change_in_saving_W` 为正。0.64 m² 仍低于基准 0.65 m²，但高于当前覆盖，`change_in_saving_W` 为负，含义与质量相同，是相对当前覆盖少省，不是阻力升过基准。

`margin_after_W` 是改过的候选在 after 的节省减去没有改动的那个候选的节省。正值表示这一工况里改过的候选更省，负值表示没改的候选更省。`preferred_after` 按精确有理数取 `lighter`、`lower_drag` 或 `tie`。六位小数显示成同一个数仍然不是 `tie`。

这两种符号回答的不是同一个问题。1540 kg 的 `change_in_saving_W` 为正，高速静风工况的 `margin_after_W` 仍可为负，`preferred_after` 仍是 `lower_drag`。0.64 m² 的 `change_in_saving_W` 为负时，`preferred_after` 仍可以是 `lighter`。正负号不表示减重胜出，也不表示降阻胜出。

## 边界

不写 `--include-screen` 时，成功和失败的退出码、stdout、stderr 和 8192 字节上限保持原入口。该模式不调用 `_project`。

选项只来自操作者的命令行，完整拼写 `--include-screen`，且只能出现一次。重复、缩写、`--include-screen=true`、`--include-screen=false`、`--include-screen=0`、选项后再跟一个词，都拒绝，退出码 2，stderr 为原来的 `invalid_arguments`，不读 stdin。

stdin 仍最多 4096 字节，只接受原来的四个字符串。空白、BOM、超长、非法键、在 JSON 里请求 `include-screen`、把提案对象嵌进字段或改交 `rd72-design-proposal-1`，都是 `invalid_intent`。这些拒绝不调用 `propose`。原始字节做 SHA-256，不重编码。重复键同样拒绝。

无 screen、场景不是四个、身份或参数对不上、结果不可表示、投影抛出异常：退出码 2，stdout 为空，stderr 仍是 `{"schema":"rd72-design-intent-review-1","status":"rejected","error":"rejected_proposal"}`。不退回只有预算审查的成功对象，不回显原文、路径或异常文本。

整段输出超过 16384 字节，或 stdout 写失败：退出码 1，不把已经写出的片段当成成功。stderr 设备写失败同样是退出码 1。
