# DES-026 附录：公开 CFD / 风洞资料勘察与提取记录

日期：2026-10-22。设计输入记录，不是 EVD；科学状态 `unvalidated`。来源研究由 Codex/GPT 完成，不充当独立证据把关。首批原件在本 worktree 的忽略目录 `external-cfd/recon-20261022/`；随后用户提供的完整解压目录见 §6。不提交第三方数据、许可证全文或外形资产。Google Drive 已按用户要求跳过。

## 1. 固定来源与用途

| 来源 | 固定身份 / 原始入口 | 许可与访问 | 本轮取得 / 用途 / 限制 |
|---|---|---|---|
| AhmedML | [作者数据集](https://huggingface.co/datasets/neashton/ahmedml)，revision `02688c727cdb8dc8678e28abc6bbbb7e93c5fa15`；[原论文](https://arxiv.org/abs/2407.20801) | 仓库 LICENSE.txt：CC BY-SA 4.0；public、ungated；署名 Ashton/Maddix/Gundry/Shabestari | README、许可、run_1 两套 Cd/Cl 和几何参数 CSV；`estimated`；用于提取/归一化研究，不是实测或六分量图 |
| DrivAerML | [作者数据集](https://huggingface.co/datasets/neashton/drivaerml)，revision `5d448b209bf654503c64ce7261c34fa125f46392`；[原论文](https://arxiv.org/abs/2408.11969) | LICENSE.txt：CC BY-SA 4.0；public、ungated；完整作者/贡献者见该 revision README | README、许可、run_1 系数两种归一化、几何参数及参考量 CSV；`estimated`；无直接三个力矩列，不能当完整地图 |
| Loughborough DrivAer 实验 | [机构库](https://repository.lboro.ac.uk/articles/dataset/DrivAer_Experimental_Aerodynamic_Dataset/12881213)，[DOI v1](https://doi.org/10.17028/rd.lboro.12881213.v1)，[API v1](https://api.figshare.com/v2/articles/12881213/versions/1)；作者 Varney/Passmore/Wittmeier/Kuthada | CC BY-NC 4.0；无账号下载。本项目个人非商业研究声明见 EXTERIOR_DESIGN_IP；商用/对外分发须另审许可与权利 | README/API、ZIP 尾块、3 份力 CSV；`measured`，各 8 行；适合作为实测格式/量纲对照候选，不直接验证原创车壳或 DrivAerML |

许可标签来自实际 LICENSE/API，而不是把论文许可误当数据许可。原件/衍生数据未来共享应保留作者、版本、链接、许可及修改说明；本文不作法律结论，不把 CC BY-SA 数据混入项目代码许可。只引用数据事实与原始链接。

论文中的 AhmedML 旧 S3 README/LICENSE 地址本轮 web 请求 403；已沿作者现行 Hugging Face 入口取固定 revision。不得继续使用旧地址的成功假设。DrivAerML 现行 README 说明可公开的 runs 为 484，不把论文设计总量 500 当作已下载 500 例。

## 2. 实际格式与缺口

### AhmedML run_1

- `force_mom_1.csv` 实际表头 `cd, cl`；一行。`force_mom_varref_1.csv` 为 `cd,cl`；一行。前者固定面积，后者变面积，不能混用。
- `geo_parameters_1.csv` 有 body-length/body-height/body-width 等几何参数；文件本身没有单位列。不要仅凭数值大小就自动按 mm→m 转换，单位须链接作者定义。
- Cs、三个力矩、载荷时序/统计区间、单工况完整元数据不在已取得的这些 CSV 中。缺失不补零。
- 作者 README 提供 OpenFOAM v2212 案例设置及 validation 入口。API 查到 `openfoam-casesetup.tgz` 为 55,022 bytes；**未下载/未执行**，须先审查档内几何及动态代码引用。大流场、STL/STEP 未取得。

### DrivAerML run_1

- 系数表实际是 `Cd,Cl,Clf,Clr,Cs`，两套各一行。没有 Cmx/Cmy/Cmz、置信区间或时间序列列，不能把 Clf/Clr 直接当三个力矩。
- `geo_ref_1.csv` 表头 `lRef,aRef,forcesCoR,lRefRef,aRefRef,forcesCoRRef`；实际参考量为 `2.972,2.223,(1.4929999999999999 0 -0.3176)`，常量组为 `2.78618,2.17,(1.40009 0 -0.3176)`。长度/面积含义参照作者定义；forcesCoR 是源坐标参考点，不是项目 CG 力臂。
- 变参考/固定参考的系数需分别配本文件对应组；不能把 `constref` 系数乘变面积，或用同一长度而忽略参考点迁移。
- 原论文说明零来流角、静止车轮等研究配置；README 的 mesh 附带 `0`/`system` 是 ANSA 默认输出，**不是论文实际求解设置**。不得声称下载 mesh 就能精确复现实验。姿态、轮胎转动和移动地面的产品模型另做。
- 从面积/长度/参考点转换只能处理已有分量，缺少的矩不能恢复。首切片保留原始指标，不向车辆消费端投递。

### Loughborough 平均力

取得的 ZIP 成员：

| 成员 | 压缩 bytes / 解压 bytes | CRC32 | ZIP 内 local-header offset |
|---|---:|---|---:|
| `Mean Results/Force_Mean/ESTATEBACK_Force.csv` | 638 / 1423 | `690a8c31` | 53221078 |
| `Mean Results/Force_Mean/FASTBACK_Force.csv` | 640 / 1417 | `57e6e1b6` | 53225249 |
| `Mean Results/Force_Mean/NOTCHBACK_Force.csv` | 641 / 1417 | `b2984979` | 53229412 |

每份 CSV 8 行、20 列：PIV Plane；来流速度 m/s；温度 K；环境压力 Pa；密度 kg/m³；Yaw Angles degrees；Drag/Lift/Side Force N；Pitching/Yawing/Rolling Moment Nm；Frontal Area m²；Wheelbase Length m；六个相应系数。列顺序不是 Fx/Fy/Fz/Mx/My/Mz，必须按字段名解析。

README 定义 25% 缩比、固定地面、开冷却通道，坐标 X 下游/Z 上/右手系，参考原点为轮距与轴距中点、风洞地板高度；未做 blockage correction。这些是源实验条件，不应改写为移动地面全尺寸道路工况。原文与论文对零偏航安装误差叙述有差异（README ±0.1°，论文约 ±0.2°），标为待核对，不挑较小值。

PIV Plane 行是不同测量截面对应的平均载荷记录，**不是**八个 speed/beta/height 网格节点；不可用它伪造 AeroMap。原始力矩有值也不意味着 CG 坐标、受力方向与车体接口已经认证。本文只核实格式与数据取得，不使用查看过的行做“盲测”。

## 3. 下载与失败记录

Hugging Face 小文件经 HTTPS `raw/<revision>/<path>` 下载，未 clone 大仓库、未安装 hf/AWS CLI。Loughborough API 明示：

- README：file id `24605207`，5030 bytes，发布者 MD5 `6360a32dac652bae88486cbc9f12d8b0`。
- Mean Results.zip：file id `24605960`，53,280,829 bytes，发布者 MD5 `9b8d0f866bc2baf7de2516aae35dca66`。
- Instantaneous Results.zip：8,127,057,149 bytes，**未下载**。Tunnel_CAD.zip 和 ImagesOfSetup.zip **未下载**。

全 Mean Results.zip 首次尝试使用 curl 的 64 MiB 大小上限、120 s 超时；返回 exit 28，实际取得 4,960,676 bytes。原文件改名 `.zip.partial` 保留，不解压、不当完整成功。其 SHA256 为 `403593214659dde080dc655b67204ff5b97ef7f086f40906d07ff5f7da161eb5`。

改用 Range `53215293-53280828`，服务器实际返回 **HTTP 206、65,536 bytes**。尾块内 EOCD/central directory 记录 109 项、central-directory offset=53,265,492、size=15,315；三份力 CSV 的 local header 和压缩数据均完整位于尾块。只解压这三个精确白名单成员，核对 method=8、无加密/descriptor、central/local 元数据一致、长度、deflate 结束与 CRC32，再计算解压原件 SHA256。

**没有取得完整 ZIP，因此未验证整包发布者 MD5。** CRC32 是结构/传输检查，不是签名认证；本地 SHA256 是所取得字节的可复现标识，不自动认证实验真实性。

## 4. 可复现提取步骤

下列仅为资料提取，不运行求解器、不读取私有 Drive。先在专用新目录执行，避免覆盖已有原件。

### 4.1 固定版本小 CSV

```powershell
# 先阅读作者 README/LICENSE；此例只取已核实的 83-byte 文件。
$revision = '5d448b209bf654503c64ce7261c34fa125f46392'
$target = Join-Path (Get-Location) 'drivaerml-run_1-force_mom_1.csv'
if (Test-Path -LiteralPath $target) { throw 'Refusing overwrite' }
curl.exe --fail --location --silent --show-error --max-time 30 --max-filesize 1048576 --output $target "https://huggingface.co/datasets/neashton/drivaerml/raw/$revision/run_1/force_mom_1.csv"
if ($LASTEXITCODE -ne 0) { throw 'Download failed; do not use partial file' }
if ((Get-Item -LiteralPath $target).Length -ne 83) { throw 'Size mismatch' }
$hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -ne '0c03f93dde4cd8caa310ece063e2e56a0a03b53a8fbed9f3adeef50f5400c71f') { throw 'Hash mismatch' }
Import-Csv -LiteralPath $target
```

同理取表 1 固定 revision 的 README/LICENSE、`run_1/geo_ref_1.csv` 和另一组系数。每份分别核对 §5 大小/hash，先核实归一化和坐标再转换。未审查时只导出观测，不输出全六分量。

### 4.2 风洞三份小 CSV（本轮走通的路径）

1. 读 API v1，确认 file id/长度/许可仍与 §3 一致；不同就停止，不把下面偏移用于新版本。
2. 下载尾块，确认 HTTP 206、65,536 bytes、SHA256 与 §5 一致：

```powershell
if (Test-Path -LiteralPath 'lboro-Mean-Results.zip.tail') { throw 'Refusing overwrite' }
curl.exe --fail --location --silent --show-error --max-time 30 --max-filesize 1048576 --range 53215293-53280828 --output lboro-Mean-Results.zip.tail --write-out 'HTTP=%{http_code} bytes=%{size_download}' 'https://ndownloader.figshare.com/files/24605960'
if ($LASTEXITCODE -ne 0) { throw 'Range download failed' }
Get-FileHash -LiteralPath 'lboro-Mean-Results.zip.tail' -Algorithm SHA256
```

3. 用已登记的 Python 3.12.6 标准库解压。下面保存为研究目录的 `extract_tail.py` 后运行 `python extract_tail.py`；不用第三方 ZIP 库、不执行档内文件：

```python
import binascii
import hashlib
import pathlib
import struct
import zlib

raw = pathlib.Path('lboro-Mean-Results.zip.tail').read_bytes()
assert len(raw) == 65536
assert hashlib.sha256(raw).hexdigest() == 'f60a22d96d757339476bae22abc6a60a62aec1dbd1070fe386bbb7d4b4ec66e7'
base = 53215293
members = [
    ('ESTATEBACK', 53221078, 638, 1423, 0x690a8c31),
    ('FASTBACK', 53225249, 640, 1417, 0x57e6e1b6),
    ('NOTCHBACK', 53229412, 641, 1417, 0xb2984979),
]
for body, offset, packed_size, size, crc in members:
    pos = offset - base
    h = struct.unpack_from('<4s5H3I2H', raw, pos)
    assert h[0] == b'PK\x03\x04' and h[2] == 0 and h[3] == 8
    assert (h[6], h[7], h[8]) == (crc, packed_size, size)
    name = raw[pos + 30:pos + 30 + h[9]].decode('utf-8')
    assert name == f'Mean Results/Force_Mean/{body}_Force.csv'
    start = pos + 30 + h[9] + h[10]
    packed = raw[start:start + packed_size]
    assert len(packed) == packed_size and size <= 8192
    decoder = zlib.decompressobj(-15)
    value = decoder.decompress(packed, 8193)
    assert decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data
    assert len(value) == size and binascii.crc32(value) & 0xffffffff == crc
    target = pathlib.Path(f'lboro-{body}_Force.csv')
    with target.open('xb') as stream:
        stream.write(value)
    print(target.name, len(value), hashlib.sha256(value).hexdigest())
```

本示例只适用于已固定的尾块，不是通用远程 ZIP 下载器；不要用 Python `-O` 关闭断言。逐个对照 §5 SHA256，再按列名读取 20 列、8 行；禁止把三个形态合并为一辆车的工况网格。未做原坐标/CG 转换前只保留 source-frame 观测。

### 4.3 后续自产 CFD 的提取（未执行）

环境/研究几何/方法批准后：固定 case 字典和六分量定义→验证 pressure 量纲与 rho→checkMesh→求解并记录 forces/forceCoeffs 历史→按预登记时间窗统计→坐标/参考点转换→与独立表面积分和参考数据比较→组成真实网格。命令/列头必须针对本机已验证的具体 OpenCFD 版本取自实际输出；不能把在线旧版例子的列顺序直接写成 v2606 固定接口。参考 [OpenCFD forces 文档](https://doc.openfoam.com/2306/tools/post-processing/function-objects/forces/forces/)；本轮后续请求遭 403，未取得 v2606 本机输出样本，不声称 parser 已验证。

## 5. 已取得原件 SHA256

HF 文件 URL 模式：`https://huggingface.co/datasets/neashton/{dataset}/raw/{revision}/{source-path}`。本地名中的 `run_1-` 对应源 `run_1/`；其他 README/LICENSE 同名。下载日期 2026-10-22。

| 本地文件 | bytes | SHA256 |
|---|---:|---|
| ahmedml-README.md | 8191 | `23aeb9bdf6a2ca12b87686294bf522f9485507a3b78f3cb68bdd86699a0c4d19` |
| ahmedml-LICENSE.txt | 20138 | `28a9529c7d0bb4dc51f4bf5c116a3d16ef247a052f7591466768ddf563fd1cf5` |
| ahmedml-run_1-force_mom_1.csv | 43 | `1cd9613af910c763bd8cd50fc4573454c1d8c7977148bbf0b972f6619aba1723` |
| ahmedml-run_1-force_mom_varref_1.csv | 33 | `3fe2f52dd0e2b7ee6734768665b12a5a8652dba936a70259817149f1f479fbf2` |
| ahmedml-run_1-geo_parameters_1.csv | 283 | `4c1fcd18d4c3135348b803209a78f891227b30da18925e9bd5f8c067ba96960a` |
| drivaerml-README.md | 10645 | `c756b85adcf538791ee7aa8ec6321362336877b99843949e71a3425274cfffe5` |
| drivaerml-LICENSE.txt | 20138 | `28a9529c7d0bb4dc51f4bf5c116a3d16ef247a052f7591466768ddf563fd1cf5` |
| drivaerml-run_1-force_mom_1.csv | 83 | `0c03f93dde4cd8caa310ece063e2e56a0a03b53a8fbed9f3adeef50f5400c71f` |
| drivaerml-run_1-force_mom_constref_1.csv | 83 | `5fcc20a839f614e0113633a976d473ef91b0764a90bf54ea97666bb5ab369cee` |
| drivaerml-run_1-geo_parameters_1.csv | 413 | `b1dffcadbccf67228848daebf07a17531a62985ebb59f5097a22aa05a8ae2ea4` |
| drivaerml-run_1-geo_ref_1.csv | 125 | `ff4439f3d49ae8bedad6f9407c2ae269b01cfcc9496e2189db127b8908da6660` |
| lboro-README_V1.txt | 5030 | `1ba0439286fd5463cada3583cb409e4e9022215fb01172b40f6bf501f358bc16` |
| lboro-Mean-Results.zip.tail | 65536 | `f60a22d96d757339476bae22abc6a60a62aec1dbd1070fe386bbb7d4b4ec66e7` |
| lboro-ESTATEBACK_Force.csv | 1423 | `1b0fa036f1eaaa242873fbc68ae907654a99c82e0286017999f99da4cfbad8ec` |
| lboro-FASTBACK_Force.csv | 1417 | `0829a906e1dc3efe5b7b1b806f16d226113e17829954af90c6cc13167a4de87a` |
| lboro-NOTCHBACK_Force.csv | 1417 | `d01becd6ea95e52ff4195358384221e11846ddfcad206cd3d8628fdcee645ff1` |

另保存 API 响应 `lboro-article-v1.json`，SHA256 `a072cdce7908ffd5e243bbab10894f7bf9fc2bd1e7a3f2dd7d22d799929fa604`；API 含可变计数/元数据，重取时字节 hash 未必一致，下载文件身份应按 version/file id/bytes/发布者 checksum 核对。未取得整包 SHA256、完整载荷历史、原创模型的测量参考，明确保持缺失。

## 6. 用户补充的完整解压目录（2026-10-22）

用户随后提供 `C:\Users\leiwu\indigit-cat\car-data\Mean Results`。已将 105 个文件与固定 ZIP 中央目录逐项核对：路径、大小、CRC32 全部一致，解压总大小 306,013,281 bytes。三份力 CSV 的 SHA256 与 §5 已提取原件一致。此记录补充而不抹去 §3 的首次下载失败；原始完整 ZIP 未定位，整包 MD5 仍未验证。

详细检查见 [Mean Results 数据核查](DES-026-data-audit.md)：24 行六分量平均载荷、184 个压力测点以及 2,501,625 行二维 PIV 记录。其中 1,012,911 行速度为无效哨兵；CSV/DAT 有发布精度差异。已记录可用字段、完整性摘要及未闭合的语义，不把目录完整误写成 CFD/科学验收，也不将 CSV 与同源 DAT 拆作标定/验证两套数据。
