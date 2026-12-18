# 数据来源与用途核查

[逐文件清单](DATA_INVENTORY.tsv)以 `ffa0a9b8d90de727bf90dc134297270b23fef7f0` 的 Git 对象内容为准。共 66 个文件，包含说明文件和已有的散列清单。`HOLD` 表示本次没有签发商业批准，可能存在可用的上游许可。每行的 `delivery` 只描述当前原生安装规则，不能据此判断独立网页、源码镜像或模型训练是否使用了该文件。

| 范围 | 件数 | 当前去向 | 商用前处理 |
|---|---:|---|---|
| [外部数据目录](../car-data/README.md) | 53 | `archive`，不在默认原生安装规则中 | 不打包整仓。按下表追踪原始数据、特征、派生库和输出 |
| [退役车型参数](../data/baseline/) | 2 | `native-beta`，`data/baseline/*.params` | 即使未参与计算，仍会被复制。商业候选优先排除，或另证数据权利、车型标识和用途 |
| [AeroMap 示例](../adapters/aero/examples/) | 4 | 2 个 `.aeromap` 进入 `examples/aero/`，2 个 `.json` 仅源码 | 保留示例假设与适用范围，不能宣称来自车厂或风洞 |
| [合成循环](../tests/data/sample-cycle.txt) | 1 | `native-beta`，`examples/sample-cycle.txt` | 仅供软件演示，非 EPA 测量数据 |
| [研究样例](../tools/design_study/examples/) | 6 | `optional-install`，启用研究组件后进入 `share/vehicle/tools/design_study/examples/` | 另核示例来源、报告和再分发范围 |

## 外部来源分组

以下记录用来定位证据，不能替代下载时的条款、原件身份和变更记录。详见[历史下载记录](../docs/DATA_DOWNLOADS.md)和[来源核查草案](../docs/evidence/status-change-drafts/EPA-SOURCE-003.md)。

| 清单分组 | 依据与建议处置 |
|---|---|
| `drivaernet` | [上游许可](https://github.com/Mohamedelrefaie/DrivAerNet/blob/main/LICENSE)标记 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)。逐项对齐下载渠道、版本和许可适用范围。未另获商业权利前，商业训练、标定、演示、数据包和衍生权重均暂时排除。 |
| `argonne-d3` | [Argonne D3 原页](https://www.anl.gov/taps/d3-2020-tesla-model-3)与[本地来源记录](../car-data/argonne-d3/README.md)。核对署名、原始时序、摘要、对外使用与再许可权限。 |
| `epa`、`nhtsa` | 逐件确认政府来源、嵌入的第三方内容、数据身份、车型年款及 VIN 等标识符处理。政府网站可访问性不能单独证明全部材料可转售。 |
| `torcs`、`vdrift` | 历史记录涉及 GPL。区分文件、代码、参数事实、受保护的编排和派生材料。核清逐文件授权及组合关系前，不复制进专有资源包。 |
| `chrono`、`models`、`terrain` | 对照每个轮胎文件、模型、地形瓦片和元数据的具体版本。历史 BSD、CC0 或公开来源标记须逐项复核。 |
| `maps`、`weather` | 查 [OpenStreetMap 许可和署名](https://www.openstreetmap.org/copyright)及 [Open-Meteo 条款](https://open-meteo.com/en/terms)。分别确认衍生数据库、地图展示、数据署名和商业 API 服务权限。 |
| `index` | 历史目录说明，保留来源和局限。 |

## 新数据及派生结果

每一批次保留原始来源、授权凭证编号、原文件 SHA-256、使用目的、期限、接收方、是否可训练和再分发。记录单位、转换、车辆或几何身份、父文件、工具版本、结果摘要、标定或留出角色及科学状态。任何派生结果须能回溯到原件。参数来源枚举和科学核验状态均不能替代权利证据。

清单不覆盖仓库外的风洞原件、服务器上的 CFD 结果、模型权重、历史证据目录、所有测试夹具或未来客户资料。使用前另行登记。授权范围见[数据附件](../legal/DATA_LICENSE.md)。商业候选包还需对最终字节单独核对，特别注意文本换行转换。

## 从源码根目录检查清单

在 Python 3.12 中运行以下只读检查，比较当前提交的路径集合和 Git 文件内容。任何新增、删除或变更都应先核查原因，再更新台账。它不会读取远端或授予许可。

```python
import csv, hashlib, subprocess

def git(*args):
    return subprocess.check_output(["git", *args])

roots = ["car-data", "data/baseline", "adapters/aero/examples",
         "tests/data/sample-cycle.txt", "tools/design_study/examples"]
paths = git("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *roots)
with open("compliance/DATA_INVENTORY.tsv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))
if sorted(r["path"] for r in rows) != sorted(paths.decode().split("\0")[:-1]):
    raise SystemExit("inventory paths changed")
for row in rows:
    blob = git("cat-file", "blob", "HEAD:" + row["path"])
    if str(len(blob)) != row["bytes"] or hashlib.sha256(blob).hexdigest() != row["sha256_git_blob_content"]:
        raise SystemExit(row["path"])
print(len(rows), "tracked files matched")
```
