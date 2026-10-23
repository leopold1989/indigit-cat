# R4 / REQ-039.4 实现交接

状态：产品实现已提交，等待 root 的提交后 CLI QA / scoped review；未 push、未做科学验收。

## 精确源码身份与范围

- base：`796c11692e60db8e3417eb79b1650dea9b51c133`
- commit：`0daea88c9f3e3f73c03c1a470e882793be02e248`
- tree：`27a299414b05f109ba8e2ba007ac85bdb72db6a9`
- message：`feat(study): verify native records and summarize metrics`
- 21 个分配产品文件，1565 additions / 17 deletions。提交后产品路径相对 HEAD 无差异。
- 当前工作树实际字节 SHA256（含全部产品文件、native binary、build receipt）见
  `.omo/evidence/prototype-product-ten-rounds-20261023/r4/source-hashes.json`。
  Git 的文本 LF/CRLF 归一化与实际工作树字节 hash 分开记录，commit/tree 绑定 Git 对象。

改动路径：`tools/design_study/{records,metrics,integrity,csv_headers,native_contracts,record_io,record_types,
execution_evidence,replay,replay_ledger,replay_output,replay_types}.py`；直接相关 `cli.py`、`README.md`、
`json_input.py`、`definition_parts.py`；`tests/design_study/{test_records,test_replay}.py` 和三个
`fixtures/native_{legacy,extended_ice,extended_ev}.json` 原生字节夹具。

未改 C++/CMake/native 输入或科学门槛。root notepad/plan 修改和用户 EVD-030 留在工作树，未暂存。
未删除历史 R3 证据、保留的 __pycache__ 或其他 scratch。未委派嵌套 agent。

## API 与行为合同

- `integrity.inspect_study(Path) -> record_types.StudyIndex`：纯本地读取。重新解析定义、重建计划，
  校验执行身份/逐例调用/允许环境/调用数/预留预算，绑定五个根元数据文件与每例 CSV/manifest。
  不读取归档 build/source/solver 绝对路径，适合移动后的只读归档。不是原构建供应链重新认证。
- `integrity.seal_index(Path, StudyIndex) -> Path`：显式 fresh-check 后发布
  `indexes/<SHA256>.json`；已有相同内容复用，已有不同内容不覆盖。CLI `inspect` 默认不写，
  只有 `--seal` 写索引。replay 工作流明确执行 sealing。
- `replay.replay_study(Path, solver, *, cancel=None) -> replay_types.ReplayReceipt`：显式信任的
  vehicle_cli[.exe]，内容 hash 与归档执行一致，可运行安装目录的同字节副本。不执行记录中的命令，
  不要求原构建绝对路径仍可用。复用 R3 的 no-shell、单进程所有权、kill/wait 和实测预算。
- `record_types` / `replay_types` 为 frozen/slots typed snapshots；R5 可读取逐例 metrics，
  R4 不提供 target verdict / feasibility / frontier。共享 metric registry 现为十项，原五项及其
  定义行为兼容，objectives 数量仍保持原上限5。

原生解析仅支持四个明确身份：legacy/extended × flat/constant-grade。检查精确 schema/model/
integrator、native max_digits10 options 数组、重复/未知/改变的默认值、CSV配置/坐标前导信息、
完整列序、有限数值、EV七列严格为空、行数、初始化行、原生完成网格及末端。
时间舍入界使用 brief 指定的 `8*steps*epsilon*max(1,duration)`，未放宽原生 replay 1e-6。

逐例状态为 complete/partial/missing/invalid；hash_matches 与 semantic_matches 独立。
只有全部执行完成且全部记录完成才有 index.complete。接受前缀的有效指标是 partial；
缺失/无效为 unknown/null；能力确实不提供是 inapplicable/null。所有可见 CSV 的指标（含
inapplicable）保留实际 CSV hash；数值可用时保留零起始数据行、末端时间、native column、SI单位、
last_sample/sample_maximum。legacy work_J 与 extended source_work_J 分成不同名称，均不冒充
燃油或电能；extended EV 的 engine_K 为真正的 capability-inapplicable。

`json_input.read_json` 增加 keyword max_bytes / allow_empty_strings；默认仍是定义256KiB、
非空字符串。R4 metadata 使用16MiB独立上限并允许执行 reason=""，native manifest限1MiB，
字符串4096字符、嵌套16层、CSV行64KiB，另受冻结 case/CSV/总disk预算约束。有效execution JSON
加合法尾随空白超过256KiB仍可读取；16MiB+1被拒绝；definition加相同空白仍拒绝。该测试不是
200例实际native运行的声明。

## Durable replay 与不可变证据

独占 `replays/lock` mkdir。启动前 xb/flush/fsync 发布顺序 attempt marker，立即扣一次调用和
完整有效秒数；crash、未启动或无result均不退款。后续扫描已有marker，已消费case不重试，
不明/损坏计账 fail closed。存储故障/中断保留锁；不自动删锁或猜测进程已死。
测试还证明：即使操作者明确移除故障锁，原合法未完成marker仍计费，原case不会重跑。

每例最多一个 replay slot，总量为原冻结 case_count；每slot为
`min(case_timeout_s,total_timeout_s/(2*case_count))` 秒，另用本次剩余总墙钟deadline检查启动。
marker慢写导致deadline耗尽时保留charged/not_started，不启动solver。回执空间保守预留
`65536*(case_count+1)` 字节，不足拒绝。相同研究树不授予额外预算；这不是防管理员删账/复制
目录或断电回滚的安全机制，也不是任意程序sandbox/硬diskquota。

TEMP/TMP/TMPDIR 指向自有 attempt/scratch，原生正常删除临时 CSV；wrapper仅移除空scratch。
遗留非空scratch保留诊断且不能报告 reproduced。新 result.json / receipt-<hash>.json 绑定
execution/index/CSV/manifest hash、实际process、native数值结果、输入未变与cleanup；不改历史
execution.json 或原CSV/manifests。仅唯一完整且 exit/hash/structure/rows/difference/tolerance/verdict
一致的原生 Replay 行可给 reproduced/mismatch；timeout/IO/resource失败不能被正向stdout覆盖。

## RED → GREEN 与实际验证

证据根：`.omo/evidence/prototype-product-ten-rounds-20261023/r4/`。详细 argv、原始 stdout/stderr、
exit/timeout 见各 JSON，不在报告重复整份日志。

- 初轮 `red.json`：缺实现导致失败，另含后来修正的重复临时目录 setup 错误；保留原始日志，不把
  setup错误当行为RED。`inspect-semantic-red.json` 独立证明刷新hash后CSV配置改变被错误接受；
  `coordinate-frame-red.json` 证明frame改变被错误接受；`metric-binding-red.json` 证明
  inapplicable指标缺CSV绑定；均补实现后由最终suite覆盖GREEN。
- `replay-red.json`：五项缺 durable replay 实现的明确失败。最终8项 replay tests 覆盖
  parser矛盾/重复输出、整槽扣账、重复请求/竞争锁、marker写盘失败、crash、缺result继续计费、
  result写盘失败、timeout不能被stdout覆盖、慢marker后不启动。它们使用mock fault process，
  不是实际native成功证据。
- `verification.json`：最终行为候选执行
  `PYTHONDONTWRITEBYTECODE=1 C:/Python312/python.exe -m unittest discover -s tests/design_study -p 'test_*.py' -v`
  为 **69/69，exit0，26.118s**；随后唯一产品调整是删除 native_contracts.py 末尾一个空行，
  使包含新文件的 `git diff --cached --check` 通过，没有行为变更。
- 同文件：`C:/Python314/Scripts/ruff.exe check tools/design_study tests/design_study` exit0；
  `C:/Python312/python.exe C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/programming/scripts/python/check-no-excuse-rules.py tools/design_study tests/design_study`
  exit0 / 33 files，无违规；实际 `--help` exit0，列出 inspect/replay。
- `final-inspect-*.json`：最终API检查legacy、extended ICE coast、extended EV coast，三组各4例
  complete/exit0；原始extended-ice为1partial+3complete、extended-ev为4partial，均exit1。
  路径/bytes/identity、未知schema、重复option、改变defaults、缺cell、短endpoint、空格cell、
  EV伪造zero、partial/missing、旧外部路径不可用、stale/differing index均有直接测试。
- root负责的 `root-native-regression.json`：既有build上9/9相关CTest，exit0，5.82s；
  包含精确命令、UTC和当前binary hash。是未修改native基线覆盖，不是本轮新C++构建，未重跑266。

## 实际 native 正/负例（与 mock fault 分开）

实际编译native source：`64b096ecff7ff7f79b0549c781a0a4fd67de9eb5`，tree
`a686bb27c63ff2dd0d6bf1d5bd81caee4451ca13`；binary
`build/ten-rounds-baseline/vehicle_cli.exe` SHA256
`a40a0e46252cfc92485fb51ec270f9d7da452cdff6958a2f912bd7023ffa6b5d`。
R3 build-receipt SHA256为`d491d1a92b2de5a861fa1d5d4d90ae8256de9b5ed5e2231e80999c91e13738f6`。
未把当前Python HEAD冒充native编译来源；保留operator provenance，非签名供应链证明。

本轮实际run study共5组各4调用（20）；三组正例与一个独立mutation-copy各4次 replay（16），
逐study始终不超原冻结4run+4replay。初次缺 studies父目录的三次CLI setup失败没有启动native，
日志保留为 *-run.json，准备目录后的运行见 *-run-ready.json；未修改其输入来掩盖故障。

- `legacy-replay.json`：真实legacy flat+grade四例原生REPRODUCED。
- `extended-ice-coast-replay.json`、`extended-ev-coast-replay.json`：分别四例原生REPRODUCED，
  覆盖extended flat+grade，以及EV七个空engine/gear列。每study消费4调用/40s分配、剩余0/0。
- 独立coast配置在run前冻结：initial-speed10、throttle0、step0.0001、duration0.0003、
  duration range[0.0001,1]，其余mass1600/1400和grade0/0.05保留，来源assumed。它是独立schema
  coverage，不是单变量诊断或原始加速输入StepExhaustion的修复。原始错误argv/config/stdout/
  stderr/部分文件均在 studies/extended-{ice,ev}。原因未建立、未修复，未再搜索参数或改C++。
- `semantic-tamper-change.json`：独立新副本只把首例最终 speed_x_m_s 加0.5，刷新native manifest
  的csv_bytes/csv_sha256；原研究与execution.json保留。`semantic-tamper-inspect.json`及最终inspect
  均exit0、complete/hash/semantic true。实际 `semantic-tamper-replay.json` **exit1 / mismatch**：
  hash_matches=true、structure_matches=true、rows4、差值0.933065、worst speed_x_m_s、tolerance1e-6。
  其余三例REPRODUCED，证明不是仅用bytehash拒绝篡改。
- `native-cleanup-verification.json`：全部16个真实replay process有PID、reaped=true、inputs_unchanged=true；
  scratch_cleanup=native_removed_temporary_csv，scratch目录均已空清理。未按任意PID/进程名清理。

native replay proof是在实现过程中采集，之后补了更严格的前后metadata稳定检查、metric来源指针
和坐标前导校验；原proof不覆盖写、不冒称在最终commit后运行。最终完整Python suite及
final-inspect重新覆盖这些边界；root将按既定流程做committed CLI QA。

## 未解决 / 未验证

没有实现阻塞。原始extended加速StepExhaustion仍是native基线限制；coast正例不能替代它。
没有科学有效性、跨环境数值精度或跨家族独立复核结论；所有science状态unvalidated。
没有第三方依赖、安装、full C++重构、目标判定、报告产品或bundle接口实现。未运行不可用的
basedpyright/JSON LSP，未安装工具。`inspect`不证明旧构建原件仍存在；`replay`只接受显式信任
且匹配归档hash的native字节。文件不可变是发布合同，不是管理员防篡改权限机制。

已经停止产品编辑。仅本报告与R4证据留给root后续归档/提交；未push。
