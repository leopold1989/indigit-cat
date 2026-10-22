# CFD 离线样本资料包 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把三类已核实的源 CSV 转成有来源、缺失清单且不可直接投入车辆求解的 `cfd-sample-1` 离线资料包。

**Architecture:** 独立 Python 标准库提取器，只读显式本地输入，以受版本控制的来源登记表、严格解析和数据集适配器生成 JSON。首切片不生成 AeroMap、不启动 OpenFOAM、不进入 C++ 默认构建；后续图谱/姿态接入另立需求。

**Tech Stack:** 已登记 Python 3.12.6 标准库（csv/json/hashlib/pathlib/argparse/unittest），无需 pip/NumPy/VTK/hf/AWS CLI。

**Spec:** [DES-026](DES-026.md)，[真实文件/来源附录](DES-026-sources.md)。按 AGENTS 的设计文件写入范围，本计划置于 `docs/design/`，不使用技能默认目录。

## Global Constraints

- 2026-10-22：S1 已形成 [REQ-031](../requirements/REQ-031.md)，vehicle-lead 的工程执行授权见 [NEXT_STEPS](../NEXT_STEPS.md#2026-10-22req-031-离线-cfd--风洞资料包执行授权)。按下列 Task 1–3 实施；未勾选项目仍未完成。不借 REQ-004/REQ-017 授权新工具，不据此宣称科学验收。
- 项目内部量 SI；原 CSV 在 `observations` 中保留原字段名/原单位，不混称已转换的 SI body wrench。
- 来源五类不变；本工具两类 CFD 强制 `estimated`，风洞强制 `measured`；`scientificState` 永远为 `unvalidated`。
- 缺失保持 null + 原因；不补零，不估算未公开值，不新增 `simulated` 或冒充官方规格。
- 不联网、不安装依赖、不运行数据内代码、不读取 Drive、不下载/提交 CAD；测试夹具自写 `assumed` 数值，不复制第三方数据入库。
- `canonical_body_wrench` 永远 null，`map_eligible` 永远 false；首切片不实施坐标/CG 力矩转换，不生成或修改 `aeromap-1`，不调用车辆积分器。
- 软件通过不等于科学验收；三级网格/2%/实验验证门不由本切片关闭。

## Review Focus

- 两套相同表头、不同归一化的 CSV 被混配：文件 hash 与 `normalization` 必须绑定；Task 2 反例。
- metadata 把 CFD 写成 measured/validated：按 dataset 固定来源，拒绝越权状态；Task 1 反例。
- 空列、重复表头、NaN/Inf、超长行使输出看似可信：解析有界且失败；Task 1 反例。
- 三种几何或 PIV Plane 行被当成同一车采样网格：每包一个 case/config，始终 map_eligible=false；Task 2 反例。
- 重复运行、写盘失败、源文件被换后生成成功包：不覆盖、按实际读取的同一份字节核 hash、封存后才成功；Task 3 反例。

## 1. 冻结的候选输入/输出契约

入口已实现，最终软件候选 `80c952f`；下例路径占位符须替换，当前机器使用已核实的 `C:/Python312/python.exe`：

```powershell
python tools/cfd/dataset_extract.py --dataset drivaerml --coefficients <local.csv> --reference <geo_ref.csv> --metadata <source.json> --output-dir <new-directory>
```

`--dataset` 只允许 `ahmedml|drivaerml|lboro`；DrivAerML 必须给 reference，其他两类不得给；禁止从元数据解析文件路径或自行找临近文件。几何参数 CSV 在本轮来源目录保留，但**不属于 S1 输入**，其未明单位不会被工具猜测转换。

### 1.1 可信身份绑定：首版封闭登记表

这是设计者根据可实施性复核作出的有界选择：S1 **只接纳附录已取得的 7 份系数/力 CSV**（AhmedML 2、DrivAerML 2、lboro 3），不是任意本地 CSV 导入器。新增 `tools/cfd/dataset_registry.json`，仅包含这些文件的事实性身份和 hash，不包含原始数据；新样本须追加登记并走普通 diff/review，不开放 CLI 指定/覆盖登记表，也不自动学习新 hash。

登记键完整绑定 `(dataset, revision, case_id, normalization, coefficients_sha256, reference_sha256, license_id, source_url)`。HF URL 必须为附录固定 revision 的精确 CSV raw URL；lboro URL 为 `https://ndownloader.figshare.com/files/24605960`，revision 固定 `10.17028/rd.lboro.12881213.v1;file=24605960`，case_id 为 ESTATEBACK/FASTBACK/NOTCHBACK，对应附录成员及解压 hash。HF case_id 均为 run_1；DrivAerML 两条均绑定同一 `geo_ref_1.csv` hash。登记表的字段和数值逐项取自附录 §1/§5，不把资料包调用者提供的 source.json 当可信登记。

先对实际读取的原件求 hash，再同时比对登记项和 metadata 的整组身份。因而正确 constref hash 加错误 variable-reference 也必须拒绝；仅凭相同表头绝不允许混配。哈希匹配仅表示本轮来源样本身份一致，不认证作者实验或 CFD 科学正确。

metadata 中 configuration_id/source_frame_description/source_frame_reference 仍是使用者的未验证声明，不能据此做转换或提升 map_eligible。输出显式记录此区别。unit tests 可用 `unittest.mock` 在进程内替换登记加载函数，注入清楚标注 synthetic 的自写样本登记；生产 CLI 没有相应参数/环境开关。跨进程 CLI 对未登记 synthetic 输入必须失败，不能把 mock 测试冒充真实来源准入。

`source.json` 必填且拒未知键：

| 键 | 类型 / 语义 |
|---|---|
| schema | 常量 `cfd-source-1` |
| dataset | 与命令一致 |
| revision | 非空字符串；HF 完整 revision 或 Figshare DOI v1/file id 组合 |
| case_id | 非空字符串，例 run_1 或 ESTATEBACK；不是可执行路径 |
| configuration_id | 非空字符串或 null；缺失必须出现在 missing 中 |
| source_url | https URL，作为引用保存，不请求 |
| license_id | CFD 两类 `CC-BY-SA-4.0`；lboro `CC-BY-NC-4.0` |
| provenance | 与本计划 dataset 强制映射一致 |
| normalization | ahmedml：`constant-area`/`variable-area`；drivaerml：`variable-reference`/`constant-reference`；lboro：`published-force-and-coefficients` |
| coefficients_sha256 | 64 位十六进制，必须匹配实际读取原字节 |
| reference_sha256 | DrivAerML 为 hash；其他为 null |
| source_frame_description | 非空字符串或 null，原文/审核说明，不解释成旋转矩阵 |
| source_frame_reference | 支持上述描述的 https URL 或 null；description/reference 同时有值或同时 null |

文件大小上限：metadata 64 KiB，单 CSV 1 MiB，单记录物理行 16 KiB、行数 10,000、列数 64。均为 REQ-031 已批准的工程防护预算，不是物理验收门；物理行按完整原始字节计数，包含 BOM 和 CR/LF。读取到上限+1即拒绝；不得先无限读取。UTF-8（接受 BOM），拒 NUL、空文件、重复 JSON key、非标准 JSON NaN/Infinity；原始 hash 在解码/去 BOM 前计算。CSV 表头 strip 空格后匹配精确字段名，拒重复/未知/缺列及不等宽行；禁止多行单元格。数字均需 finite；无空白数字转 0。

输出新目录：`sample.json`、`COMPLETE`。COMPLETE 内容为 `sample.json` 的 SHA256 + 换行，仅在 JSON 完成写入/关闭并读回核验后生成；这是**资料包封存标志，不是 scientific passed**。失败目录保留诊断，不出现 COMPLETE。调用方只认 COMPLETE 与 hash 一致的包。

`sample.json` 顶层固定为：

- `schema: cfd-sample-1`、`source: <metadata>`、`input_hashes: {coefficients, reference, metadata, registry}`（实际读取字节）；`metadata_assurance: {identity: pinned_registry_match, semantic_fields: declared_unverified}`。
- `observations: [{row_id: <0-based integer>, values: {<原字段>: <finite number/string>}}]`。除 lboro 的 PIV Plane 外，系数表全部数值；geo_ref 的两个向量由下述专用解析处理。原表单位见已核实表头/来源，不隐式改角度单位。
- `reference_values: null | {lRef, aRef, forcesCoR:[x,y,z], lRefRef, aRefRef, forcesCoRRef:[x,y,z]}`。只保存源数值/源坐标；不等于项目 CG 力臂。
- `missing: [{field: <稳定路径>, reason: <非空字符串>}]`，按 field 排序。必列完整条件/CG/源载荷方向尚未核实的阻塞；三种源分别列缺的直接力矩/侧力，不把“作者另有数据”视为已取得。
- `canonical_body_wrench: null`、`map_eligible: false`、`map_blockers: [...]`（至少包含 `conversion_not_implemented`、`not_a_same_geometry_condition_grid`）。
- `scientificState: unvalidated`。

确定性：同一输入字节/参数产生相同 JSON 字节，UTF-8、key 排序、两空格缩进、LF 结尾、禁止非有限 JSON；不加入当前时间、绝对本机路径或随机 ID。取得时间由上游下载记录保存，不污染可重复提取。

## Task 1：严格输入与来源准入

**Files:** 新建 `tools/cfd/dataset_extract.py`、`tools/cfd/dataset_registry.json`、`tools/cfd/tests/test_dataset_extract.py`。不改 CMake 或已有 solver。

**Interfaces:**

- `read_bounded(path: Path, limit: int) -> bytes`：拒超限，不执行内容。
- `load_source_metadata(raw: bytes, dataset: str) -> dict[str, object]`：严格 schema/字段/来源/许可/hash 格式。
- `read_csv_rows(raw: bytes, expected_headers: tuple[str, ...]) -> list[dict[str, str]]`：有界、严格列数/表头、保持数据行。
- `load_registry() -> tuple[dict[str, object], str]`：返回登记内容和同一原始字节的 SHA256；只读模块同目录受版本控制的 `dataset_registry.json`，上限 64 KiB、严格 schema `cfd-source-registry-1`/重复键检查，恰 7 个互不重复 identity 条目及原件 SHA256；无联网回落。
- `verify_source_binding(metadata: dict[str, object], coefficients: bytes, reference: bytes | None, registry: dict[str, object]) -> None`：按 §1.1 核对实际 bytes hash 和全部身份；不匹配抛 ExtractionError。

- [x] 写 `test_metadata_rejects_wrong_provenance`：drivaerml+measured、ahmedml+official_spec 均拒；lboro+measured 可解析但无 validated 输出。
- [x] 写 `test_input_limits`、`test_duplicate_keys_headers`、`test_csv_invalid_numeric`、`test_multiline_cell_rejected`：恰上限/上限+1、重复 key/strip 后重复列、空值/NaN/Inf/NUL、嵌入换行均有断言。
- [x] 运行 `python -m unittest discover -s tools/cfd/tests -p test_dataset_extract.py -v`，确认因缺实现或目标断言失败，不能把未发现测试当 RED。
- [x] 实现上述函数和固定登记表；选定单一异常 `ExtractionError(ValueError)`，消息含字段/行号但不回显整份输入。测试登记表与附录 7 组身份逐项一致，未知条目拒绝。
- [x] 重跑同一命令，全部发现且通过；记录解释器版本和实际测试数。
- [x] 提交本任务精确三文件，附软件测试结果，不写科学通过。

## Task 2：三种真实格式与缺失语义

**Files:** 修改 `tools/cfd/dataset_extract.py`、`tools/cfd/tests/test_dataset_extract.py`；新建 `tools/cfd/dataset-extraction.md`（工具文档）。

**Interfaces:**

- 消费 Task 1 函数。
- `extract(dataset: str, coefficients: Path, metadata: Path, reference: Path | None = None) -> dict[str, object]`：返回 §1 资料包，不写盘。
- `parse_reference(raw: bytes) -> dict[str, object]`：DrivAerML 精确六列表头，一行；向量只允许 `(x y z)` 三个 finite 数，不用 eval。

- [x] 写 `test_ahmed_missing_components`：输入自写 cd/cl 一行，原值不变；侧力/三矩缺失；canonical=null/map_eligible=false。
- [x] 写 `test_drivaer_reference_pairing`：变参考与固定参考相同表头、不同已登记 hash；错误 hash 拒绝；正确 constref hash 配 variable-reference 也拒绝；跨 dataset/revision/case_id 拒绝；正确输入分别保存登记的 normalization，不执行转换。另测参考向量长度错误/非正 area,length。
- [x] 写 `test_lboro_preserves_measurement_identity`：精确 20 列、8 行的自写夹具，PIV Plane 为字符串，其余 finite；不同 case_id 不合包，20 列按名保存；不把记录当网格，六载荷保留、CG/方向转换仍阻塞。
- [x] 写 `test_no_provenance_escalation`：把一个正确源包改填“validated”未知字段、混数据集 hash 或缺 configuration_id 均不产生可用图；前两类拒绝，合法 null configuration_id 只允许 incomplete 资料包。
- [x] 运行上述 unittest 命令确认 RED；实现 extract/parse_reference 与稳定 missing/map_blockers；行数 ahmed/drivaer 必须恰一行，lboro 允许 1..10000 行（8 行是当前已取样本，不伪装全版本永恒约束）。
- [x] 重跑并记录 GREEN；离线人工运行可对照 DES-026-sources 的原件，但不把这些原件变成默认测试依赖或盲测集。
- [x] 提交本任务三文件；文档列明列名、单位保留、未支持转换及科学状态。

## Task 3：命令行、封存与失败反例

**Files:** 修改 `tools/cfd/dataset_extract.py`、`tools/cfd/dataset-extraction.md`、`tools/cfd/tests/test_dataset_extract.py`。

**Interfaces:**

- 消费 `extract(...)`。
- `write_package_exclusive(package: dict[str, object], output_dir: Path) -> None`：原子占用新目录，拒既有路径；先写临时 JSON/关闭、换为 sample.json，最后写 COMPLETE；失败不得伪成功。
- `main(argv: list[str] | None = None) -> int`：成功封存 exit 0；输入/配置问题 exit 2；I/O/封存问题 exit 3；拒绝未知参数；无网络/solver 分支。

- [x] 写 `test_cli_no_overwrite`、`test_write_failure_no_complete`、`test_cli_missing_reference`：预存目录不变、写盘/关闭失败无 COMPLETE、DrivAerML 缺参考 exit 2。
- [x] 写 `test_hash_checked_on_consumed_bytes`：输入改一个字节后 hash 不符拒绝；不重新读取另一份文件作 hash；成功输出四项 input_hashes 与实际原件一致。另测 CLI 不接受 `--registry` 或通过环境变量替换登记表。
- [x] 写 `test_reproducible_output`：相同输入到两个新目录，sample.json 和 COMPLETE 完全相同；不存在科学 passed、猜测 CG、全六分量零补值。
- [x] 运行 unittest，确认 RED；实现参数装配、错误分类和输出目录所有权；不删除或覆盖用户旧输出。
- [x] 重跑 GREEN，人工 `--help` exit 0，非法参数 exit 2；一次显式本地小样本封存并验 hash（只验证工程通路）。
- [x] 提交精确文件；GPT 同族开发复核已检查实际 diff/status，不标独立复核通过。
- [ ] AGENTS 要求的跨家族 simulation-reviewer / twin-validation-pm 最终把关：本环境未完成，不随软件交付勾选。

## 自检与范围交接

S1 覆盖 DES-026 的离线样本保真与缺失语义，不覆盖 S2 runner、S3 外流三网格、S4 图谱生产、S5 姿态或 S6 代理模型。后五项是独立子项目，不能用本计划给它们偷渡实现授权。

未实现代码/命令必须明确标未来。需求审批、设计复核完成后，建议单一 implementer 顺序执行三任务：它们共享一个小型提取模块，没有并发写文件的收益。执行后做软件独立复核；本切片不能出整车精度证据卡，不修改科学状态列。

2026-10-22 builder check 的唯一重要问题为“归一化身份不能仅由调用者 metadata/hash 自证”。已按 §1.1 收敛为固定 7 样本登记，显式区分 pinned identity 与未验证语义声明；未把该 GPT 家族检查当作跨家族把关。

2026-10-22 后续 [Mean Results 全目录核查](DES-026-data-audit.md) 发现 CSV/DAT 发布精度不同及 PIV 无效掩码。S1 仍按原始 CSV 值保真，不重算或覆盖系数，不将 DAT 默默替换进既有 hash 登记；压力/PIV/DAT 扩展另立需求。收到完整数据本身不代表实施批准；后续批准及 S1 软件执行记录如下。

## 2026-10-22 S1 软件执行记录

- 授权：REQ-031 / NEXT_STEPS；实现提交 `c6c2752`、`e0c94fc`（BOM 行字节预算修正）、`467cec8`、`f11817b`、`80c952f`（合法 hash 大小写比较与署名文案修正）。工具入口及复跑说明见 [dataset-extraction](../../tools/cfd/dataset-extraction.md)。不包含原始数据提交。
- 控制器在 `80c952f` 使用 Python 3.12.6 执行 `-m unittest discover -s tools/cfd/tests -v`，实际 51/51、exit 0；`git diff --check` exit 0。三任务及全分支同族开发复核已完成，两次有界修复后的增量复核无剩余问题。此记录不是跨家族最终结论。
- 七份真实登记 CSV 各在新目录运行两次，14 次 CLI 均 exit 0；合计 28 条观测逐字段与原 CSV 对照一致；四项 input_hashes、COMPLETE 的精确 hash+LF、重复运行 JSON/标记字节均通过。Loughborough 直接读取用户 Mean Results/Force_Mean 原件。最终候选结果留在忽略的 `external-cfd/verification-req031-80c952f/`；旧候选结果仍保留，不改写为新结果。它们不是默认测试依赖或独立盲测。
- 另对真实 DrivAerML 原件运行三种 metadata：大写/混合大小写的系数及参考 hash 都 exit 0，source 原串和 metadata 原字节 hash 保持；错误 hash exit 2 且无输出目录。合计本候选 17 次 CLI，其中一次预期拒绝。比较只规范化 hash 值，不放宽其余身份字段。
- 实施裁决：登记表容器采用 `schema` + `sources`；PIV Plane 文本与两列 reference 向量由专用适配器解析；16 KiB 按原始物理行字节计数（含 BOM/CR/LF）。这些是工程契约解释，不改变科学门槛。
- C++/Qt/CTest、参考 LLVM 格式门与渲染 NOT-RUN；未安装环境或启动 CFD。资料包始终 `scientificState=unvalidated`、`canonical_body_wrench=null`、`map_eligible=false`。下一项二维实测平均流场演示另立需求；本轮 UI/烟流未改变。
