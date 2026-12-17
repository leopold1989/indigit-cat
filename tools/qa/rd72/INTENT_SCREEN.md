# 一次提交同时取得预算审查和四工况比较

操作者在原入口上增加一次精确的 `--include-screen`。模型仍然只交四个字符串，不能选择这个选项，也不能提交路径、工况、预算或第二个提案。成功时同一次 `propose` 的结果同时进入预算审查和四工况初始阻力功率比较。不写文件，不改执行策略，不启动求解器、外部模型、重放或原生运行。`scientific_validation` 保持 `unvalidated`。

比较页就是 `rd72_proposal_screen._project` 的完整值。本入口不复制算式，不调用第二个命令，不生成临时文件。

本页从 [DESIGN_INTENT.md](DESIGN_INTENT.md) 的普通说明链出，用完回到那一页。模型短指令、已审代码块、示例 JSON 和 SHA 仍以那一页为准。

## 操作例

在仓库根、已经打开的终端里粘贴。标准输出直接出现在终端，不创建文件。不要把下面存成脚本，不要设置或绕过执行策略，不要改环境或编码。不要使用动态命令、编码命令、`eval`、`Invoke-Expression`、`shell=True` 或网络。先对本地输入做 `validate` 和 `plan`。公开示例是 `tools/qa/rd72/pilot.json`。

POSIX 与 Windows PowerShell 5.1 分开写。不要把多行 `python -c` 贴进 PowerShell 5.1。嵌套引号会被剥掉，Python 收到 `data = b{...}`，于是 SyntaxError，退出码 1，stdout 为空。不要经 `-Command -` 把同一段喂进去。那样可能退出码 0，同时 stdout 和 stderr 都是空的。两流都空就不是成功。

两段外壳里的 Python 源码是同一份固定 ASCII。它只把下面的原始请求字节经 `subprocess.run` 的 `input=` 交给入口。参数是固定列表。试点路径只出现为 `"tools/qa/rd72/pilot.json"` 这一个参数，不从环境、路径拼接或模型输出插进源码，也不执行任意数据。源码保持 ASCII，避免管道按本机代码页改写字节。

质量请求，83 字节，没有尾随换行：

```text
{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}
```

风阻请求，89 字节，没有尾随换行：

```text
{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}
```

对象后面的空格、LF 或 CRLF 若留在字节里，计入 4096 字节上限，也计入 `intent_sha256`。上面这两份没有尾随换行。长度和 SHA-256 按这两份实际字节计算，不重新编码。

| 目标 | 原始字节 | SHA-256 | 编辑后 study_identity |
| --- | --- | --- | --- |
| 质量 | 83 | `d799a4bac1e603730f2dc483a34ffdbdaf91c8aa9bae163f6e21ba3dcadd2cd2` | `1dd031d7d35fe8a56a118facd26a76c85eeb21fb25c4073b7e95d08c433df334` |
| 风阻 | 89 | `cae8d5b740a272c544d438c9369fba70bd0fb8f25a1699f1a059c165cbaca36f` | `02402a29e752b0852707af9c33e92fbe9fcaa1f8c08fdfc0a744cf4dc8a601a9` |

### POSIX

在仓库根执行。

```sh
python -B - <<'PY'
import subprocess, sys
data = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
raise SystemExit(subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", "tools/qa/rd72/pilot.json", "--include-screen"], input=data).returncode)
PY
```

### Windows PowerShell 5.1

贴进已经打开的 PowerShell 5.1。受信解释器是 `C:\Python312\python.exe` 3.12.6。单引号 here-string 把上面同一份固定源码原样送进该解释器的标准输入。不要存文件，不要用重定向。

```powershell
@'
import subprocess, sys
data = b'{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}'
raise SystemExit(subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", "tools/qa/rd72/pilot.json", "--include-screen"], input=data).returncode)
'@ | & 'C:\Python312\python.exe' -B -
```

风阻只替换外壳内部的 `data` 那一行，外壳和其他 Python 行都不要改。替换行写在 `<<'PY'` 或单引号 here-string 里面，不要单独当成 PowerShell 命令粘贴：

```text
data = b'{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}'
```

## 怎样确认四个条件

退出码 0 单独不能认定成功。四个条件都要成立。

1. 退出码是 0。POSIX 看这条命令自己的退出状态。已打开的 PowerShell 5.1 看 `$LASTEXITCODE`，不要只看上一条命令留下的状态。
2. stdout 是非空的一条 JSON，stderr 为空。stdout 与 stderr 都空，即使退出码是 0，也不是成功。
3. schema 与身份摘要相符。顶层 `schema` 是 `rd72-design-intent-screen-1`。`review.original.study_identity` 与 `screen.original_study_identity` 都是冻结身份 `d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933`。`review.study_identity` 与 `screen.proposal_study_identity` 彼此相同，等于上表该目标的编辑后身份，并且不同于冻结身份。`review.intent_sha256` 等于上表该目标的 SHA-256。`review.original.source_sha256` 与 `screen.source_sha256` 都是 `8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38`。目标参数在两边一致。
4. 预算和权限保持不变。预计行 48、运行 12、重放 12、调用 24。`invocations_started` 与 `newly_started` 为 0，`further_runs_authorized` 为 false，`pilot_write_approved` 为 false，`results` 为 `unknown`，`source` 为 `assumed`，`scientific_validation` 为 `unvalidated`。

返回 [DESIGN_INTENT.md](DESIGN_INTENT.md)。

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
