# 离线 CFD / 风洞样本提取（REQ-031）

本工具将显式指定的本地 CSV 与严格来源元数据提取并封存为
`cfd-sample-1` 离线资料包。仅使用已登记的 Python 3.12.6 标准库，无安装或联网步骤。
来源事实与许可依据见 [固定来源附录](../../docs/design/DES-026-sources.md)，
软件范围见 [REQ-031](../../docs/requirements/REQ-031.md)。

当前 Python 接口：

```python
from pathlib import Path
from tools.cfd.dataset_extract import extract, parse_reference

# metadata 必须与版本化登记表及实际读取原字节匹配。
sample = extract("drivaerml", Path("local-coefficients.csv"),
                 Path("source.json"), Path("local-reference.csv"))
```

`extract(dataset, coefficients, metadata, reference=None)` 返回字典，不写文件。
DrivAerML 必须提供 reference，其他两类禁止提供。
`parse_reference(raw)` 单独执行格式检查，不证明原件身份；完整资料包必须经过 `extract` 的身份绑定。

命令行（路径须指向已登记原件及匹配的 metadata；输出目录必须尚不存在）：

```powershell
& 'C:/Python312/python.exe' tools/cfd/dataset_extract.py --help
& 'C:/Python312/python.exe' tools/cfd/dataset_extract.py --dataset drivaerml --coefficients local-coefficients.csv --reference local-reference.csv --metadata source.json --output-dir new-package
```

参数仅为 `--dataset ahmedml|drivaerml|lboro`、`--coefficients`、`--metadata`、
`--output-dir`，及仅 DrivAerML 必填的 `--reference`。拒绝未知参数和参数缩写。
不从 metadata 读取路径、不扫描邻近文件；无下载、solver 或替换登记表的 CLI/环境入口。
`main(argv=None)` 在封存成功时返回 0，输入/配置错误返回 2，I/O/封存错误返回 3。
缺参数/非法参数由 argparse 退出 2，`--help` 退出 0；错误诊断写 stderr。

## 输入与身份

生产入口只读取工具同目录的 `dataset_registry.json`；无替换登记表的参数、环境开关或自动学习。
登记范围是两份 AhmedML、两份 DrivAerML、三份 Loughborough 力 CSV。
绑定 dataset、revision、case_id、normalization、两个原件 SHA256、license_id、source_url
整组身份。相同表头不能使变参考和固定参考混配；不同 case 或数据集不能合包。
登记 hash 表明字节身份一致，不认证作者结果或物理正确性。

metadata 是 `cfd-source-1`，精确键为：`schema`、`dataset`、`revision`、`case_id`、
`configuration_id`、`source_url`、`license_id`、`provenance`、`normalization`、
`coefficients_sha256`、`reference_sha256`、`source_frame_description`、`source_frame_reference`。
未知字段（包括 `validated`）和缺键拒绝。configuration_id 可为 null；frame description/reference
同时有值或同时为 null。用户的 configuration/frame 声明保持 `declared_unverified`。
CFD 来源强制 `estimated`，风洞强制 `measured`，不允许调用者提升来源或科学状态。

metadata/registry 各不超过 64 KiB，CSV 不超过 1 MiB，物理行不超过 16 KiB
（包含 UTF-8 BOM 和 CR/LF），最多 10,000 数据行和 64 列。读取上限 + 1 即拒绝。
UTF-8 可带 BOM；原字节先绑定和 hash，再解码。拒绝 NUL、空文件、重复 JSON key、
JSON NaN/Infinity、strip 后重复/未知/缺列、错列数、多行单元格、空白数字及非有限数。
错误使用 `ExtractionError(ValueError)`，I/O 异常由调用方处理。

## 保留的字段与单位

列名只去除表头外围空格；观测按原字段名保存，数字转为有限 JSON 数值，不改变发布数值、
不重算系数，也不替换为同源 DAT 的其他精度。PIV Plane 按原单元格字符串保留，包括外围空格。

| 数据集 | 精确字段 / 行数 | 原单位与语义 |
|---|---|---|
| AhmedML | `cd,cl`，恰一行 | 原无量纲系数；分别保留 `constant-area` / `variable-area` 身份 |
| DrivAerML | `Cd,Cl,Clf,Clr,Cs`，恰一行 | 原无量纲系数；`Clf` / `Clr` 不能恢复三个力矩；保留 `variable-reference` / `constant-reference` 身份 |
| DrivAerML reference | `lRef,aRef,forcesCoR,lRefRef,aRefRef,forcesCoRRef`，恰一行 | 两组源长度、面积、参考点；CSV 没有单位列，定义仍须核实，不宣称已转换 SI/车体 CG |
| Loughborough | 以下 20 列，1..10,000 行（当前登记原件各八行） | 单位直接保留在字段名中；yaw 仍为 degrees，不转 radians |

Loughborough 精确列顺序与单位：

| 字段 | 原单位 / 类型 |
|---|---|
| PIV Plane | 字符串，测量截面身份 |
| Freestream Velocity (m/s) | m/s |
| Air Temperature (K) | K |
| Ambient Pressure (Pa) | Pa |
| Air Density (kg/m^3) | kg/m³ |
| Yaw Angles (degrees) | degrees |
| Drag Force (N) | N |
| Lift Force (N) | N |
| Side Force (N) | N |
| Pitching Moment (Nm) | N·m |
| Yawing Moment (Nm) | N·m |
| Rolling Moment (Nm) | N·m |
| Frontal Area (m^2) | m² |
| Wheelbase Length (m) | m |
| Drag Coefficient | 无量纲 |
| Lift Coefficient | 无量纲 |
| Side Force Coefficient | 无量纲 |
| Pitch Coefficient | 无量纲 |
| Yaw Coefficient | 无量纲 |
| Roll Coefficient | 无量纲 |

DrivAerML 参考长度和面积必须有限且大于零；两个向量仅接受 `(x y z)` 三个有限十进制数
（可用科学计数法），不执行表达式。两组参考量都原样数值保存；不选择一组乘回系数。
forcesCoR 是源参考点，不是项目 CG 力臂。

Loughborough 按字段名保留六载荷，不能把列序解释为 Fx/Fy/Fz/Mx/My/Mz。
每包一个 case/configuration。八个 PIV Plane 记录是测量截面，不能构造 speed/beta/height 网格。
源实验是 25% 缩比、固定地面和开冷却通道；没有自动转换成全尺寸移动地面道路条件。

## 输出、缺失与阻塞

顶层固定字段：`schema`、`source`、`input_hashes`、`metadata_assurance`、`observations`、
`reference_values`、`missing`、`canonical_body_wrench`、`map_eligible`、`map_blockers`、`scientificState`。
source 保留严格 metadata；四项 input_hashes 记录实际消费的 coefficients/reference/metadata/registry
原字节 SHA256，未提供 reference 时该 hash 为 null。observations 使用从零开始的 row_id 和原字段 values。
reference_values 只对 DrivAerML 保存上述六项，向量为三个数的列表；其他两类为 null。

missing 使用稳定的语义字段路径与非空 reason，按 field 排序；路径是缺口标识，并不创建虚构的载荷节点。
所有资料包列出完整配置/条件、ride_height/pitch/roll、CG、源载荷方向、源参考点到车体转换、
参考量定义、统计平均区间及标准误差的缺失或未核实状态。
null configuration/frame 声明逐项列出；非 null configuration 仍列 `source.configuration_id_verified`
表示未验证。已有声明不关闭载荷方向和 CG 转换缺口。

CFD 两类还列来流速度/密度/yaw、力尺度及三个 `direct_loads.*_moment` 缺口。
AhmedML 再列 `direct_loads.side_force` 和 reference_values 缺失；不补零、不从对称性估算。
Loughborough 六载荷已在 observations 内，仍未核实 CG 和方向转换。
缺失保持显式 null（source 声明、reference_values、canonical_body_wrench 等）及 missing 原因；
不存在的分量不添加伪观测。

`metadata_assurance.identity` 恒为 `pinned_registry_match`，语义字段为 `declared_unverified`。
`canonical_body_wrench` 恒为 null、`map_eligible` 恒为 false、`scientificState` 恒为 `unvalidated`。
map_blockers 始终含 `conversion_not_implemented`、`not_a_same_geometry_condition_grid`。
不做归一化重算、角度/坐标转换、CG 力矩迁移、力矩恢复、插值、AeroMap 构建或车辆求解器接入。
同一输入字节和参数返回同一资料结构；没有时间戳、随机标识或本机绝对路径。

## 独占输出与封存

`write_package_exclusive(package, output_dir)` 原子独占创建新目录；已有目录、文件或链接均拒绝，
不覆盖或清理旧输出，也不自动建立缺失父目录。成功时目录仅含 `sample.json`、`COMPLETE`。
JSON 为 UTF-8、key 排序、两空格缩进、LF 结尾，禁止非有限数；不能编码为 UTF-8 的声明作为输入错误拒绝。

先独占写 `sample.json.tmp`，确认写入长度并关闭，再改名为 `sample.json`，读回与预期字节逐项比较。
随后将读回 JSON 的 SHA256（64 位小写十六进制 + 一个 LF）写入 `COMPLETE.tmp`，
确认写入长度、关闭并读回比较后，最后改名为 `COMPLETE`。写入、关闭、读回或改名失败均无有效完成标记。
失败保留本任务新目录中的临时文件/JSON，并尽力写入 `FAILED.txt`；诊断写盘失败不覆盖原始 I/O 错误。
拒绝已有路径时不会在旧目录中写诊断。失败目录需由调用者检查，并使用另一新目录重试。

消费方只接受存在 `COMPLETE` 且其内容等于 `sample.json` 原字节 SHA256 + LF 的包。
两个新目录用相同输入运行时，两文件分别逐字节一致。
封存不包含 fsync 或断电持久性保证，也不处理敌对进程篡改自有新目录。
`COMPLETE` 仅表示资料包已完成写入及字节核对，不表示科学通过。

## 许可与验证边界

AhmedML / DrivAerML 登记许可为 CC-BY-SA-4.0，Loughborough 为 CC-BY-NC-4.0。
固定版本、原链接和许可随 source 保留；作者信息见[固定来源附录](../../docs/design/DES-026-sources.md)。
衍生资料共享须补充适用的署名与修改说明，并另审适用权利。
原始观察数据不随工具提交；本实现不扩大商业使用或对外分发授权，不读取 CAD。

软件测试全部使用自写、`assumed` 数值。仅在测试进程内 mock 登记加载函数登记 synthetic 身份；
生产入口无此旁路，输出 provenance 仍遵守固定数据集契约，不把 synthetic 测试当来源/科学证据。

```powershell
& 'C:/Python312/python.exe' -m unittest discover -s tools/cfd/tests -p test_dataset_extract.py -v
```

测试、字节 hash、COMPLETE 封存标志均不是科学验收。三级网格/2% 门、实测验证与独立证据门仍未关闭。
