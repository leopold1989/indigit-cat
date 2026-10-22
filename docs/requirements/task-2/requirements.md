# task-2：编号需求结构证据与任务映射

日期：2026-10-23（Asia/Shanghai）；角色：requirements-analyst，GPT 家族。工作树：`C:/Users/94720/.codex/worktrees/component-dynamics-wave-a/数字汽车`；candidate：`c93973194874c75383de6e8cbe70c06ddc73b646`。HEAD 为 detached（branch --show-current 空输出）。本文件只记录需求文档交付，不宣称任务2最低版本代码接线或任务3–24已执行。

请求的证据根为 `.omo/evidence/component-dynamics/c939731/run-01/task-2/requirements.md`。角色/开发者写权限仅允许 `docs/requirements/`，故本角色不写 .omo；实际证据即本文件，由协调者按用户本轮说明记录到统一证据根。此权限限制不阻止需求交付，未标 BLOCKED。无委派、无 commit/push、无代码/设计/状态写入。

## 1. DoneClaim 与编号

**DoneClaim：需求文档部分已落盘；执行/科学状态未关闭。** REQ-035 覆盖任务2，REQ-036 覆盖3–6，REQ-037以31个局部功能条目合并7–24。三份均为“草案”，须由 vehicle-lead 批准并完成任务1盘点与适用 DES 后才能推进代码。本条任务2不能由纯文档冒充完成。

递归扫描 `docs/requirements/**/REQ-*.md`，最大号034；既有002/007缺号未填补，未复用已否决/历史缺号。引用扫描未发现035以上已分配号。写入前再核对034为最大号；实际仅新增035–037，未落盘038–043。新增文件原先不存在，补丁只添加明确路径，后续仅局部修订本角色文件。记录的是本候选工作树编号，不声称原子锁定其他未共享 checkout 的编号。

| 文件 | 模板章节/字段 | 功能条目 | 冻结验收原文引用 |
|---|---|---|---|
| docs/requirements/REQ-035.md | 5 / 6 | 3 | 5 |
| docs/requirements/REQ-036.md | 5 / 6 | 5 | 6 |
| docs/requirements/REQ-037.md | 5 / 6 | 31 | 22 |

引用均在实际 PRD/ACC 正文逐字查找；这只证明引用存在，不代表条款适用域或科学验收自动通过。39个功能条目、33条验收引用，23项任务各在其 QA 表出现一次。每条包含排除项、依赖、未决输入和适用 DES。任务3–6最新架构输入来自用户转交（预检无文件）：隐式根及充分唯一性、DynamicFuel隐式分母、实际区间气动力、时间/燃油库存扣减分别可表示、真实旧身份夹具；均已纳入035/036，不宣称预检即已批准 DES。

## 2. 任务范围映射

计划全文的 Scope/Verification/Dependencies/28项Todos/F1–F4/Commit/Success 已读取；本次只交付2–24的需求部分。未启动计划执行工作流，未调用嵌套代理。

| 任务 | 编号需求 | 冻结验收定位 | 设计前置 | 执行证据 |
|---|---|---|---|---|
| 2 | REQ-035 F01–F03 | REQ-035 A1–A5 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-2/ 由后续执行者提供 |
| 3 | REQ-036 F01/F05 | REQ-036 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-3/ 由后续执行者提供 |
| 4 | REQ-036 F02/F05 | REQ-036 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-4/ 由后续执行者提供 |
| 5 | REQ-036 F03/F05 | REQ-036 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-5/ 由后续执行者提供 |
| 6 | REQ-036 F04/F05 | REQ-036 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-6/ 由后续执行者提供 |
| 7 | REQ-037 M01/M02 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-7/ 由后续执行者提供 |
| 8 | REQ-037 G01 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-8/ 由后续执行者提供 |
| 9 | REQ-037 G02 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-9/ 由后续执行者提供 |
| 10 | REQ-037 G03/G04 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-10/ 由后续执行者提供 |
| 11 | REQ-037 S01/S02 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-11/ 由后续执行者提供 |
| 12 | REQ-037 S02–S04 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-12/ 由后续执行者提供 |
| 13 | REQ-037 D01/D02 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-13/ 由后续执行者提供 |
| 14 | REQ-037 D03/D04 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-14/ 由后续执行者提供 |
| 15 | REQ-037 P01/P02 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-15/ 由后续执行者提供 |
| 16 | REQ-037 P03/P04 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-16/ 由后续执行者提供 |
| 17 | REQ-037 X01–X03 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-17/ 由后续执行者提供 |
| 18 | REQ-037 A01/A06 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-18/ 由后续执行者提供 |
| 19 | REQ-037 X04/X05 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-19/ 由后续执行者提供 |
| 20 | REQ-037 A02/A06 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-20/ 由后续执行者提供 |
| 21 | REQ-037 A03/A06 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-21/ 由后续执行者提供 |
| 22 | REQ-037 A04/A06 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-22/ 由后续执行者提供 |
| 23 | REQ-037 M03/M04 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-23/ 由后续执行者提供 |
| 24 | REQ-037 A05/A06 | REQ-037 §2/§2.1 对应行 | 适用 DES 见对应 REQ §2.2；缺失/待交接 | NOT-RUN；E/task-24/ 由后续执行者提供 |

每个 QA 行给出具体正/反例与计划中的测试名/现有入口；新增名不是注册事实。特别是 `aeromap_integration.applied_vs_sampled` 在当前 CMake 无注册，REQ-036明确待新增。旧 `cli.old_manifest_replay` 以新运行删除可选字段构造旧样式，不能替代真实历史物理身份夹具。任务6增加燃油库存不可表示扣减反例，名称由实现者实际注册，不能随意伪造已存在用例。

五类 provenance 保持不变；component 为 opt-in；旧不兼容明确拒绝；力/能量唯一所有权、标定/holdout分离、固定质量/DC-link/SOC/再生/燃油化学缺口均保留。RMS提案仍 PROPOSED/UNFROZEN，无冻结范围或状态变化。

## 3. 输入与静态阅读依据

以下SHA256来自写入前1056个tracked文件的只读哈希快照。随后禁止路径diff检查核对tracked内容；完整原件/SDK、厂家数据与科学holdout未由本角色获取或估算。

| 输入 | SHA256 |
|---|---|
| `AGENTS.md` | `BE56038CDEEE6DF5EFD525BF8E7068830E107BE3E785ACE0D10D68345FB410C3` |
| `.github/copilot-instructions.md` | `13FF21799265934450AB3C40498A6E32C220F9E820224FF74150592EF7A9D0F3` |
| `docs/ENVIRONMENT.md` | `4066C6BBD1F3EF68110A5E971C36F786E400DA01B1D05DFE249805CC087AEE9D` |
| `docs/MODEL_ROUTING.md` | `0A1312F5445153727A80D4700BBEAACEC3E43BF609D08F5B4095417954DE0ECB` |
| `docs/agents/requirements-analyst.md` | `BC09A0CAE6C2460149031F4C0C3C35E483AB0625DC8F4DDB55D043D13D5D5ADC` |
| `.github/agents/requirements-analyst.agent.md` | `09FD312791CE34D9AB8A7BC84F5F02933B4B44CBEAF65454870E4C2DB7FAF3EC` |
| `.github/skills/simulation-project-delivery/SKILL.md` | `855EB86DB4AFCB578B95916F13877DFC3C82153B0164C9E9C8F5181D988A6A3A` |
| `.github/skills/parameter-calibration/SKILL.md` | `F21A81F1A08CB121AF3003256156AE5617CC5EEC2A5CE024EF0BDE7B1F7FAFEB` |
| `.github/skills/unit-dimensional-analysis/SKILL.md` | `509D4A6AA8B5A3A98FA730BA0B42DF30160863CF7DB308FC35D1AFA5FB63FD47` |
| `docs/STRATEGY.md` | `A93E003D89B7B5991083138A1F6096F4558919FB0693EFD6B190F3BCFC8A01D1` |
| `docs/PRD.md` | `035089608110079920DDFBAED03876CF7A4507FC22D3DCA3A26BF828162C07BC` |
| `docs/ACCEPTANCE_CONDITIONS.md` | `E2835794C8982EA6A2057F208249F52BBC615A510301D96887F05F893F284EAF` |
| `docs/ARCHITECTURE.md` | `09A252C94ED32D6D61627F34AAA52BBBA64639FE7AFD6A6B503DB9AEB79101F6` |
| `docs/requirements/TEMPLATE.md` | `7776DF43CF35043DBB5A7B5A6D1DB6932CB505CEB7399474BCF6236D4E414BF7` |
| `docs/requirements/REQ-022.md` | `0F8CFF43942B3F214D55F73B0AC3625713AE8B43A53F6A4EBFE799A116EA0651` |
| `docs/requirements/REQ-023.md` | `3F11D49D9391CE0465F747ABCFF9FE44CBA1E713AB773E8AA1E6DFAEF7E8D369` |
| `docs/requirements/REQ-033.md` | `6F745FD223B3CFF85B38639E3C68575D8661D8BAEC9AEFB76BC77B5414A876F8` |
| `docs/requirements/REQ-034.md` | `AE8FCC339B2D803AAFCE6F196C8509CD9F73A2DC3D4EA02FCB5071EB17EF29B1` |
| `docs/design/DES-023.md` | `3523C41491DBE762156C5142D628F70DDE71B8592D0AAA5CF7F040C957FFB4EE` |
| `docs/requirements/prd-revision-drafts/ACC-REV-003-dual-model-lab-reference-gates.md` | `A9C721B9D233BF26DC1D5285B3C4E8C6E313975EED3659FA1EB9334406763030` |
| `.omo/plans/component-dynamics-main-20261023.md` | `024AD2A1309756C6DE54832CBA54FA5A00B5F6C08089AD05756E4FB2D3360398` |
| `CMakeLists.txt` | `03C87268FC7D4D5084BA5C285E35BE060066C060CE87CD9930C732D676B2964A` |

测试全文读取/函数与入口盘点：`tests/extended_tests.cpp`（1189行）、`aeromap_integration_tests.cpp`（343）、`dynamic_fuel_tests.cpp`（528）、`grade_tests.cpp`（231）、`partial_replay_tests.cpp`（396）、`tire_tests.cpp`（361）、`lateral_tests.cpp`（210）、`rwd_tests.cpp`（652）、`dynamic_session_tests.cpp`（314）、`dynamic_cli_test.cmake`（71）、`experiment_report_tests.cpp`（516）、`smoke_generation_tests.cpp`（371）、`smoke_geometry_tests.cpp`（492）、`scene_geometry_tests.cpp`（232）、`desktop_workbench_tests.cpp`（93）、`desktop_workbench_test.cmake`（38）、`common_tests.cpp`（113）、`engineering_hardening_tests.cpp`（119）、`manifest_tests.cpp`（244）、`dynamic_production_tests.cpp`（655）。同时核对CMake注册、相关断言、Python ride/powertrain/CFD测试入口及Chrono离线合同目录；这不是运行测试，也不宣称对全部既有测试完成独立审查。

技能已实际读取：simulation-project-delivery、parameter-calibration、unit-dimensional-analysis；Git只读status/diff使用git-master的STATUS约束。本轮用户后续指令要求shell优先 `mcp__git_bash__run`，已通过 functions ALL_TOOLS 发现并切换；此前只读使用exec_command/PowerShell。工作流/构建/科学测试均未启动。

## 4. 可复跑结构检查

实际执行命令：

```bash
powershell.exe -NoProfile -Command '$s=Get-Content -Raw -Encoding UTF8 docs/requirements/task-2/requirements.md; $m=[regex]::Match($s,"(?s)# STRUCTURE-CHECK-BEGIN\r?\n(.*?)\r?\n# STRUCTURE-CHECK-END"); if(-not $m.Success){throw "structure script missing"}; & ([scriptblock]::Create($m.Groups[1].Value))'
```

检查程序仅在内存运行，读取文档，不生成脚本/缓存，不执行产品代码；显式UTF-8。程序如下：

```powershell
# STRUCTURE-CHECK-BEGIN
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$files=@('docs/requirements/REQ-035.md','docs/requirements/REQ-036.md','docs/requirements/REQ-037.md')
$gates=((Get-Content -Raw -Encoding UTF8 docs/PRD.md)+(Get-Content -Raw -Encoding UTF8 docs/ACCEPTANCE_CONDITIONS.md))
$result=@();$tasks=@()
foreach($p in $files){
$s=Get-Content -Raw -Encoding UTF8 -LiteralPath $p
$n=[regex]::Match($p,'REQ-\d{3}').Value
$headings=@([regex]::Matches($s,'(?m)^## ([1-5])\. ')|ForEach-Object{$_.Groups[1].Value})
if(($headings -join ',') -ne '1,2,3,4,5'){throw "Template sections: $p"}
foreach($field in @('编号','状态','作者','批准人','对应 PRD 章节','对应战略阶段')){if($s -notmatch ('\| '+[regex]::Escape($field)+' \|')){throw "Missing field $field"}}
if($s -notmatch '\| 状态 \| 草案 \|'){throw 'Status not draft'}
foreach($v in @('official_spec','measured','calibrated','estimated','assumed','component','缺失','NOT-RUN','DES')){if(-not $s.Contains($v)){throw "Missing constraint $v"}}
$accept=@([regex]::Matches($s,'(?m)^\| A\d+ \|'))
$table=(($s -split '## 2\.')[1] -split '### 2.1')[0]
$quotes=@([regex]::Matches($table,'“([^”]+)”')|ForEach-Object{$_.Groups[1].Value})
foreach($q in $quotes){if(-not $gates.Contains($q)){throw "Frozen quote not found: $q"}}
$qa=(($s -split '### 2.1')[1] -split '### 2.2')[0]
$ts=@([regex]::Matches($qa,'(?m)^\| (\d+) \|')|ForEach-Object{[int]$_.Groups[1].Value})
$tasks+=$ts
$ids=@([regex]::Matches($s,('(?m)^\| ('+$n+'-[A-Z]\d+) \|'))|ForEach-Object{$_.Groups[1].Value})
if($ids.Count -eq 0){throw "No functional identifiers: $p"}
if(@($ids|Group-Object|Where-Object Count -ne 1).Count){throw 'Duplicate functional identifier'}
if($s -match '(?m)[ \t]+\r?$'){throw "Trailing whitespace: $p"}
if(-not $s.EndsWith([string][char]10)){throw "Missing final newline: $p"}
$result+=[ordered]@{path=$p;sections=$headings.Count;fields=6;acceptanceRows=$accept.Count;verifiedFrozenQuotes=$quotes.Count;functionalRows=$ids.Count;tasks=$ts;sha256=(Get-FileHash -LiteralPath $p).Hash}
}
if((($tasks|Sort-Object) -join ',') -ne ((2..24) -join ',')){throw 'Task coverage mismatch'}
if(@($tasks|Group-Object|Where-Object Count -ne 1).Count){throw 'Duplicate task coverage'}
$wave=Get-Content -Raw -Encoding UTF8 $files[1]
foreach($v in @('隐式分母','燃油库存扣减','R(n)=','实际 appliedY')){if(-not $wave.Contains($v)){throw 'Missing Wave A clarification'}}
$identity=Get-Content -Raw -Encoding UTF8 $files[0]
if(-not $identity.Contains('真实旧 manifest')){throw 'Missing historical identity fixture'}
[ordered]@{check='requirements-structure-and-traceability';result='PASS';tasks=($tasks|Sort-Object);files=$result}|ConvertTo-Json -Depth 6
# STRUCTURE-CHECK-END
```

最终命令/退出码和文件哈希回执见下节；初次结构检查的失败不能抹去。结构检查不等于C++编译、CTest、原生Qt或科学验收。

## 5. 命令回执与失败记录

- `git rev-parse HEAD`：0，c93973194874c75383de6e8cbe70c06ddc73b646。
- `git branch --show-current`：0，空输出（detached）。
- `git status --short`：0；初次干净，后续盘点可见他人build-probe-task1/、build-task1/，本角色未清理/写入；最近回执仅本角色REQ新增。
- 最大号复核：`find docs/requirements -type f -name 'REQ-*.md' | sort | tail -5`：0，写入前最大034；递归PowerShell扫描同样034。
- `git diff HEAD --exit-code -- . ':(exclude)docs/requirements/**'`：0，禁止路径tracked差异为空。
- `git diff HEAD --exit-code -- docs/PRD.md docs/ACCEPTANCE_CONDITIONS.md`：0，冻结文档内容/状态未改。
- `git diff --no-index --check -- /dev/null docs/requirements/REQ-035.md`（036、037同命令各一次）：均1，文件与空输入有新增差异，无空白错误输出；存在LF→CRLF配置警告，不将退出1冒充0。另用上节程序明确检查行尾空白/末尾换行。
- 初次大批量shell写入：工具启动报 `spawn ENAMETOOLONG`，无进程退出码，未创建文件；已改为逐路径补丁并合并为3份需求，未保存临时脚本。
- 初次PowerShell结构检查：1，默认读取编码导致中文字段误读；改为UTF-8。第二次检查：1，原文断言误包含非验收正文“未经独立复核”；缩小为验收表后检查，不放宽原文匹配。第三次结构检查：0，3文件/23任务/33原文引用；之后补充燃油可表示性和RMS单位文字，最终重新执行上节程序。
- 初始组合读取中 `rg --files` 对尚不存在的指定.omo证据目录返回1；后续Windows `rg docs/requirements/REQ-*.md` 的literal glob路径返回1（os error123），已用 `rg docs/requirements -g 'REQ-*.md'`；搜索未命中未注册组件/新编号时rg返回1，属无匹配，不当作测试FAIL或PASS。
- 需求结构最终回执：执行§4原样命令，退出0，stdout为PASS；3文件各5章/6字段，39功能编号无重复，33条验收原文逐字存在，23项任务各一次，五类来源/opt-in/缺失/NOT-RUN/DES、WaveA隐式分母/根/区间实际气动力/燃油库存、真实历史夹具及行尾空白/末尾换行检查通过。

最终文件SHA256（与结构检查同次读取）：

| 文件 | SHA256 |
|---|---|
| `docs/requirements/REQ-035.md` | `96413DE936E695A4AAEC661CCB0208C846EF194A6FAF0B82A9D43413D6FF3613` |
| `docs/requirements/REQ-036.md` | `3333C4C320001ACC34873BB952E310AE8E61D069589C67DC4462EA6068F2F334` |
| `docs/requirements/REQ-037.md` | `6B6176010258F7DAC2D32BAD0A1DDB9724E776741E02151605AB231E2EE6918D` |

最终附加检查曾退出1：证据内存脚本拼接损坏正则表达式，PowerShell解析失败，未运行产品代码、未改需求内容。随后两次补丁请求在验证阶段被拒绝（同一路径Delete/Add、以及定位到命令内标记），无文件变更；改用行首标记定位后修复，再以上述最终命令退出0。失败记录保留，不将其计作产品测试。

最终禁止路径检查（命令原样）：

```bash
git diff HEAD --exit-code -- . ':(exclude)docs/requirements/REQ-035.md' ':(exclude)docs/requirements/REQ-036.md' ':(exclude)docs/requirements/REQ-037.md' ':(exclude)docs/requirements/task-2/requirements.md'
git diff HEAD --exit-code -- docs/PRD.md docs/ACCEPTANCE_CONDITIONS.md
git diff --check
git ls-files --others --exclude-standard
git status --short
git rev-parse HEAD
```

实际退出码依次为0/0/0/0/0/0；前三条stdout无差异。untracked精确为REQ-035.md、REQ-036.md、REQ-037.md和task-2/requirements.md四文件；HEAD仍c93973194874c75383de6e8cbe70c06ddc73b646。前次见到的任务1构建目录最终不在git状态中，本角色未执行其清理。仅四个上述文档为本角色写入物；无禁止路径tracked改动，无额外untracked交付物。清理回执：task-owned临时文件0、cache0、常驻进程0、端口0，无需删除；保留协调者统一证据归档入口，未自行写.omo。

## 6. 清理与交接边界

未启动应用、服务、仿真、构建、浏览器或常驻进程；无本角色拥有的端口、temp/cache、SDK、输出包或临时脚本。失败长命令在spawn前终止，无需清理半成品。保留所有他人并行工作；没有删除/回滚任务1目录或任何用户文件。未使用git add/commit/push/reset/stash/checkout。

本轮跳过实现、构建、数值运行、两道跨家族最终复核与科学证据签发，因为本次只分配需求文档；这些环节是待执行，不视为通过。最终独立复核状态为“未经独立复核”。任务1与DES前置、真实数据缺失及科学状态均保持原限制。
