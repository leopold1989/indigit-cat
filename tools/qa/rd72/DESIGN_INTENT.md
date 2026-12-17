# 设计目标输入

模型只交一个绝对目标。计划、文件身份、范围、授权和是否允许计算都留在本机。本页是 REQ-039.1、REQ-039.2 与 REQ-039.10 的离线预览，不执行真实运行，不改变科学状态。`scientific_validation` 保持 `unvalidated`。

静态形状在同目录 `design-intent.schema.json`（JSON Schema draft 2020-12）。它拒绝未知键、把目标写成 JSON 数字或布尔、单位与参数错配、target 字符串内部的换行，以及非 ASCII 数字。pattern 不使用 `$`。ECMA-262 里 `$` 可以落在最后一个 LF 之前，不能把它当成词元已经完整匹配。target 的可移植约束是 `^[0-9]+(?:\.[0-9]+)?(?![\s\S])`：类型仍是 string，长度仍是 1 到 64，参数与单位仍只按 mass-kg/kg 与 drag-area-m2/m^2 成对。字节数、重复键、对象后的空白、冻结文件身份、精确小数、动态界限和计算许可仍交给本机。不安装 jsonschema，不联网，本页也不运行第三方 schema 校验，不附带通用 Schema 解释器。本契约与答题协议、猜测功率、运行求解器分开。

共同约定的操作者命令是在仓库根执行 `python -B -m tools.qa.rd72_design_intent --input <本地输入>`。入口已经落地。契约测试用真实 subprocess 对两份公开目标核对命令、退出码、stdin 的 SHA-256 和影响摘要。PowerShell 5.1 短例只在原生 Windows 上执行；非 Windows 主机把它记为 NOT_RUN，不用 WSL 解释 Windows 路径。POSIX 短例只在原生 POSIX 宿主执行。已核实的 Windows 解释器是 `C:\Python312\python.exe` 3.12.6。未在本机执行的宿主记为 NOT_RUN，不写成通过。

同一次提交还要看到四工况比较时，操作者在这个入口上另加一次精确的 `--include-screen`。模型仍然不能选择该选项。分开的 POSIX 与 Windows PowerShell 5.1 短例、四个成功条件，以及原有边界，写在 [INTENT_SCREEN.md](INTENT_SCREEN.md)。

## 交给模型的短指令

只把下面这一段交给模型。不要附研究目录、宿主路径、命令、授权、速度、理论功率或结果。模型输出只当数据。

```text
只输出一个设计目标，不要调用工具，不要写命令，不要写路径。无法给出明确的绝对目标时，停下并向操作者提问，不造默认值，不产生工具调用，不输出 JSON。

能够给出时，只输出一个 JSON 对象，不要 Markdown，不要解释，不要结尾换行。对象只有四个字符串键：schema、parameter、target、unit。顺序可以交换，不能多、不能少。schema 固定为 rd72-design-intent-1。parameter 与 unit 只能是 mass-kg 配 kg，或 drag-area-m2 配 m^2，大小写必须一致。target 是绝对目标的十进制字符串，1 到 64 个 ASCII 字符，完整匹配 [0-9]+(?:\.[0-9]+)?，不要正负号、换行、指数、单位后缀。不要输出速度、功率、能量、路径、授权或结果。
```

模型这一段要求对象后面不再输出换行，以便与下面的示例字节一致。这只约束模型输出的形状。入口并不因此拒绝对象后的空白。

## 可以交出的两份目标

质量，绝对目标 1540 kg：

```text
{"schema":"rd72-design-intent-1","parameter":"mass-kg","target":"1540","unit":"kg"}
```

风阻面积，绝对目标 0.61 m^2：

```text
{"schema":"rd72-design-intent-1","parameter":"drag-area-m2","target":"0.61","unit":"m^2"}
```

`1540.0` 与 `1540` 都能通过模式，但是两份不同的字节。是否被精度吞没由本机按 #205 决定，schema 不判断。

字符串内部的换行和完整 JSON 外部的空白要分开看。`target` 值里的 LF、CR 或 CRLF 一律拒绝。完整 JSON 对象之后的合法空白，包括空格、单独的 LF 和 CRLF，不在任何一个字符串里面。入口接受这些外部空白：它们计入 4096 字节，也计入 stdin 的 SHA-256。下面两份示例本身没有尾随换行。保存的文件如果带了尾随空白，按原始字节原样送入，不能先改写成示例再送。成功复核的 stdout 另有一个结尾换行，那是输出，不是输入里的空白。

## 必须停下、不能生成调用

- 信息不足：没有绝对数字，例如只说改轻一点。停下，请操作者澄清。
- 模糊相对变化：减 5%、再小一些、比当前覆盖低一点。停下。
- 混合单位：同一份输出同时给质量和风阻，或 `mass-kg` 配 `m^2`，或把 `kg` 写成 `KG`。停下。

这些情形不造默认值，不产生工具调用，不输出 JSON。

## 留在本机

操作者自己选择本地输入。模型没有路径和命令。最多 4096 字节，对象后面的空格、LF 和 CRLF 都算在这 4096 里，也算进 stdin 的 SHA-256。UTF-8 无 BOM、重复键、冻结 pilot 身份、范围、基准、当前覆盖、无变化和可回读性，都由本机处理。使用该输入前，先在仓库根执行 validate 和 plan。不要改执行策略、代码页、PYTHONIOENCODING 或 PYTHONUTF8。不要覆盖已有文件。不要把不可信 JSON 拼进命令。

## 怎样核对真正变动

成功时退出码 0，stderr 为空。stdout 是一份 ASCII、键已排序、有限的 JSON，带结尾换行，不超过 8192 字节。`schema` 为 `rd72-design-intent-review-1`，`status` 为 `proposed`，`intent_sha256` 是实际收到的 stdin 原始字节的 SHA-256。

其余字段只从 #205 `propose` 逐字段投影：`original`、`study_identity`、`parameter`、`affected_cases`、`affected_case_count`、`unchanged_case_count`、`case_count`、`estimated_rows`、`estimated_runs`、`estimated_replays`、`estimated_invocations`、`invocations_started`、`newly_started`、`old_batch_remainder`、`further_runs_authorized`、`results`、`scientific_validation`、`pilot_write_approved`。

不复制完整 `definition`、`proposal_study_id`、`notes`、宿主文件名、自由文本、执行命令或密钥。投影里的 `absolute_reduction` 与 `relative_reduction` 只是提案原字段，不是功率或能耗结论。草案没有计算结果。`invocations_started` 与 `newly_started` 为 0，`further_runs_authorized` 为 false，`results` 为 `unknown`，`scientific_validation` 为 `unvalidated`，`pilot_write_approved` 为 false。

真正变动看 `affected_cases`：每一行只有一个 `option`，`before` 与 `after` 不同，`before_case_id` 与 `after_case_id` 不同。未改选项的工况算在 `unchanged_case_count`。操作者仍可自行再走 #205。

失败时退出码 2，stdout 为空，stderr 只有一行同形对象。`error` 只能是 `invalid_arguments`（CLI 参数）、`invalid_intent`（输入语法、类型、单位、大小）、`rejected_proposal`（原 propose 拒绝，含本地文件或目标问题）或 `input_io`（stdin 读取问题）：

```text
{"schema":"rd72-design-intent-review-1","status":"rejected","error":"invalid_intent"}
```

输出设备写失败时退出码 1，丢弃 stdout，不把部分输出当成成功。

## 端到端能追溯到哪里

模型 JSON 的原始字节，到 `intent_sha256`，到 `original.source_sha256` 与 `original.study_identity`，再到改一个值之后的 `study_identity`，再到 `affected_cases` 里的前后 case id。到此为止。没有求解结果，没有重放，没有科学验收，也没有新的运行授权。

下面的对照来自本机对冻结 pilot 调用 #205 `propose` 的投影，不是外部模型的效果，也不是答卷。不要把这一节交给模型。

```json
{
  "examples": [
    {
      "absolute_target": 1540.0,
      "affected_case_count": 4,
      "affected_cases": [
        {
          "after": 1540.0,
          "after_case_id": "83908c89acfafa7dff1aaa0c35be957f24dd4d25e12f10c5be7df923d8a3ce03",
          "before": 1550.0,
          "before_case_id": "4a0db642c4beedb07bb5c5bf65eafea50f54d198a78e2bc705e7f2e5a64f8233",
          "candidate_id": "lighter",
          "option": "mass-kg",
          "scenario_id": "v100_rr10",
          "unit": "kg"
        },
        {
          "after": 1540.0,
          "after_case_id": "85c719afc9c5e17d1a6f05cf3f9ec3f19bcf4e67ae7cd37613f0440e5863cb47",
          "before": 1550.0,
          "before_case_id": "28a46aeda46071c1e3cf005689d2c86e13855d752a76e62f75412dfefa2fedba",
          "candidate_id": "lighter",
          "option": "mass-kg",
          "scenario_id": "v100_rr12",
          "unit": "kg"
        },
        {
          "after": 1540.0,
          "after_case_id": "3e847b9069b7b6c7187fe7e870c95193ce2d4be5bda54033c42eafecad4e690f",
          "before": 1550.0,
          "before_case_id": "006ae6951e83bd0f0942fb4506d784cb521103981d96074dec03a94344959d6a",
          "candidate_id": "lighter",
          "option": "mass-kg",
          "scenario_id": "v60_rr10",
          "unit": "kg"
        },
        {
          "after": 1540.0,
          "after_case_id": "c2e89163fcbf21e5500981fc31cb0602bc084fc76cae244d5f6a6c988af2c9ba",
          "before": 1550.0,
          "before_case_id": "7700d7393cdf6395a1265ff12486b54536ec35b72cc36c56961198670e7eb3a3",
          "candidate_id": "lighter",
          "option": "mass-kg",
          "scenario_id": "v60_rr12",
          "unit": "kg"
        }
      ],
      "baseline": 1600.0,
      "calibration_status": "unvalidated",
      "candidate_id": "lighter",
      "case_count": 12,
      "estimated_invocations": 24,
      "estimated_replays": 12,
      "estimated_rows": 48,
      "estimated_runs": 12,
      "further_runs_authorized": false,
      "intent_bytes": "{\"schema\":\"rd72-design-intent-1\",\"parameter\":\"mass-kg\",\"target\":\"1540\",\"unit\":\"kg\"}",
      "intent_sha256": "d799a4bac1e603730f2dc483a34ffdbdaf91c8aa9bae163f6e21ba3dcadd2cd2",
      "invocations_started": 0,
      "newly_started": 0,
      "old_batch_remainder": 0,
      "parameter_name": "mass-kg",
      "pilot_write_approved": false,
      "previous_override": 1550.0,
      "results": "unknown",
      "scientific_validation": "unvalidated",
      "source": "assumed",
      "study_identity": "1dd031d7d35fe8a56a118facd26a76c85eeb21fb25c4073b7e95d08c433df334",
      "unchanged_case_count": 8,
      "unit": "kg"
    },
    {
      "absolute_target": 0.61,
      "affected_case_count": 4,
      "affected_cases": [
        {
          "after": 0.61,
          "after_case_id": "c049fcfb360ab00436eba3b9d14d82ef6106ed22629bf7115d72a5ce1bc0602f",
          "before": 0.62,
          "before_case_id": "26359d732a41e4946ad82923b2c9b3d9cb7fd601c41662ea185699ccd823d384",
          "candidate_id": "lower_drag",
          "option": "drag-area-m2",
          "scenario_id": "v100_rr10",
          "unit": "m^2"
        },
        {
          "after": 0.61,
          "after_case_id": "456041fd64add8857722da427f3963b8f13dc2fceca3e303027f2eb49fcf64fb",
          "before": 0.62,
          "before_case_id": "70550784174e55cc7abdd68836eab0aacddbe344fb8ca01480afbe517ae2cb28",
          "candidate_id": "lower_drag",
          "option": "drag-area-m2",
          "scenario_id": "v100_rr12",
          "unit": "m^2"
        },
        {
          "after": 0.61,
          "after_case_id": "7eb457c25762ca6167dceb8405cf4f822c54d9fcb6128e6e8aab60828e6debd6",
          "before": 0.62,
          "before_case_id": "842fe648e460b13b5fcadc0b3623f87c9c4be2c01678e9cbc53d2062badfbd60",
          "candidate_id": "lower_drag",
          "option": "drag-area-m2",
          "scenario_id": "v60_rr10",
          "unit": "m^2"
        },
        {
          "after": 0.61,
          "after_case_id": "5f95e2545f31626d7bdc459d3bdd73be11cb9439732f93f097b78eb1af5b3c2e",
          "before": 0.62,
          "before_case_id": "d6d5fe1378ff08d3f9d5f46a4ec3cdf87488a90b68e6f7592f8432037a979ce4",
          "candidate_id": "lower_drag",
          "option": "drag-area-m2",
          "scenario_id": "v60_rr12",
          "unit": "m^2"
        }
      ],
      "baseline": 0.65,
      "calibration_status": "unvalidated",
      "candidate_id": "lower_drag",
      "case_count": 12,
      "estimated_invocations": 24,
      "estimated_replays": 12,
      "estimated_rows": 48,
      "estimated_runs": 12,
      "further_runs_authorized": false,
      "intent_bytes": "{\"schema\":\"rd72-design-intent-1\",\"parameter\":\"drag-area-m2\",\"target\":\"0.61\",\"unit\":\"m^2\"}",
      "intent_sha256": "cae8d5b740a272c544d438c9369fba70bd0fb8f25a1699f1a059c165cbaca36f",
      "invocations_started": 0,
      "newly_started": 0,
      "old_batch_remainder": 0,
      "parameter_name": "drag-area-m2",
      "pilot_write_approved": false,
      "previous_override": 0.62,
      "results": "unknown",
      "scientific_validation": "unvalidated",
      "source": "assumed",
      "study_identity": "02402a29e752b0852707af9c33e92fbe9fcaa1f8c08fdfc0a744cf4dc8a601a9",
      "unchanged_case_count": 8,
      "unit": "m^2"
    }
  ],
  "frozen": {
    "source_sha256": "8ccda10c0b00d7e08bb2e118bf48c72f2564a7674f301882e9481e8a89d23d38",
    "study_id": "planning_comparison_1216",
    "study_identity": "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"
  },
  "schema": "rd72-design-intent-example-check-1"
}
```

两份示例都是 4 个工况变动、8 个不变、合计 12，预计行数 48，预计运行 12，预计重放 12，预计调用 24。质量基准 1600 kg，当前覆盖 1550 kg，绝对目标 1540 kg，候选 `lighter`。风阻基准 0.65 m^2，当前覆盖 0.62 m^2，绝对目标 0.61 m^2，候选 `lower_drag`。声明范围仍由 #205 在当时的文件上读取，schema 不写死这些界限。

## 短例

操作者使用已经保存的意图文件。程序用标准库按原字节交给 stdin，不重新编码，不删尾随空白，不把 JSON 放进参数。`OUT_DIR` 已存在就停止，不覆盖旧文件。意图带 BOM、为空或超过 4096 字节时，程序退出 2，不启动入口。对象后的 LF 或 CRLF 留在原始字节里，随 4096 和 stdin SHA 一起交给入口，不在短例里先改写。

PowerShell 5.1 把含双引号的多行代码放进 `-c` 时会丢掉引号。下面不要用 `-c`。把纯 ASCII 程序经标准输入交给 `python -B -`。不要用重定向或 Out-File，以免写成 UTF-16 或带 BOM。这段贴进交互式终端运行，不要存成脚本，也不要因此改执行策略。

```powershell
$py = 'C:\Python312\python.exe'
$capture = @'
import os, subprocess, sys
from pathlib import Path

out = Path(os.environ["OUT_DIR"])
intent = Path(os.environ["INTENT_FILE"])
pilot = Path(os.environ["INPUT_PATH"])
if out.exists() or (not out.parent.is_dir()):
    raise SystemExit(2)
if (not intent.is_file()) or (not pilot.is_file()):
    raise SystemExit(2)
data = intent.read_bytes()
if (not data) or 4096 < len(data) or data.startswith(b"\xef\xbb\xbf"):
    raise SystemExit(2)
out.mkdir()
proc = subprocess.run(
    [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", os.environ["INPUT_PATH"]],
    input=data,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
with (out / "review.stdout").open("xb") as handle:
    handle.write(proc.stdout)
with (out / "review.stderr").open("xb") as handle:
    handle.write(proc.stderr)
raise SystemExit(proc.returncode)
'@
$capture | & $py -B -
```

POSIX 在仓库根目录执行。程序与上面同一段。

```sh
set -eu
python -B - <<'PY'
import os, subprocess, sys
from pathlib import Path

out = Path(os.environ["OUT_DIR"])
intent = Path(os.environ["INTENT_FILE"])
pilot = Path(os.environ["INPUT_PATH"])
if out.exists() or (not out.parent.is_dir()):
    raise SystemExit(2)
if (not intent.is_file()) or (not pilot.is_file()):
    raise SystemExit(2)
data = intent.read_bytes()
if (not data) or 4096 < len(data) or data.startswith(b"\xef\xbb\xbf"):
    raise SystemExit(2)
out.mkdir()
proc = subprocess.run(
    [sys.executable, "-B", "-m", "tools.qa.rd72_design_intent", "--input", os.environ["INPUT_PATH"]],
    input=data,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
with (out / "review.stdout").open("xb") as handle:
    handle.write(proc.stdout)
with (out / "review.stderr").open("xb") as handle:
    handle.write(proc.stderr)
raise SystemExit(proc.returncode)
PY
```

仓库里的公开输入示例是 `tools/qa/rd72/pilot.json`。`INPUT_PATH` 指向操作者自己的本地副本，`INTENT_FILE` 指向已经保存的意图文件。
