# Task 2：REQ-038 文档正例

- 文档：`docs/requirements/REQ-038.md`
- 当前文档 SHA-256：`0cc283887eb27b231a003140b20e53f9a0dc92af723e3687057e43b0e27f3824`（41644 字节）
- 认领基线：`0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296`；分支：`codex/issue-25-task2-closure`
- 文档 QA：PASS；独立 Hy4 当前字节复核：待执行；产品运行：NOT-RUN；科学验收：EXCLUDED；商业验收：未评估。

逐项对照源计划 Scope 的 IS 与 REQ-038 §2.1，再按 §1.2 查任务、PRD 和冻结验收引用。下方命令逐行重建映射并与 `coverage.json` 比较，包括来源描述、需求顺序、任务、PRD/验收引用和前置任务。§1.1/§2.2 分别记录缺失、计算失败与有效计算所得物理不可行；§1.1/.18 分列工程、科学和商业状态。

与认领字节对照，REQ-038 只改 §5 第 2 条；PRD、ACC 不变。DES-062 §§2–7.1 已写出相应设计合同（SHA-256 `e9a825dc558013675e9a99149da07b5417f3b4ade7c634108b734c465ab3ae53`），已有 Task 5 sidecar（SHA-256 `b6a73b3cb721c9b9311263ff86278f5e6f9cbdb702b7f82e61621ea6316a3555`）只给出绑定该设计字节的有限文档批准，未关闭 Task 5；保留 §5 第 3 条的温度门未决。首轮 Hy4 `REQUEST_CHANGES` 保留在 `/private/tmp/issue25-hy4-review-sidecar.json`（SHA-256 `a8475e6be0ad92a2e519f4d6ed9aa52d605770a2e9003c3c23b61021c73dfa25`），绑定上一版 REQ；第二轮 Hy4 `REQUEST_CHANGES` 保留在 `/private/tmp/issue25-hy4-rereview-sidecar.json`（SHA-256 `8cf134421bc8b1ee967a8b843695e9c467d238bc10d896d44d551977dd0f7b44`）；本轮修复其 B1，B2 的最终状态字节仍待后续独立复核。

本会话 `01a1d8ea-dbc1-7ca3-91a2-93524eb8bee1` 的 `turn_context`（2026-11-14T08:06:26.927Z，turn `01a1d917-ef39-7f11-9e69-b21e44b4474a`）记录实际 `gpt-6.1-sol` / `medium`。#25/#26 按用户明确指定使用 Medium，优先于 MODEL_ROUTING 的通用 high 建议；未改路由配置。

`coverage.json` 的 `source_plan.sha256` 绑定认领基线提交中的源计划字节。复跑用 `git show` 读取该输入，既不读取当前工作树的计划，也不要求 Task 2 处于特定勾选状态。后续关闭版本的计划哈希属于最终候选证据，须另行记录和复核。

从 #25 仓库根目录执行以下整块命令（只读，使用 Git 和 Python 标准库）：

```sh
python3 -B - <<'PY'
import hashlib
import json
import re
import subprocess
from pathlib import Path

ev = Path(".omo/evidence/prototype/wave-a/task-2")
coverage = json.loads((ev / "coverage.json").read_bytes())
cleanup = json.loads((ev / "cleanup.json").read_bytes())
req = Path("docs/requirements/REQ-038.md")
plan = Path(".omo/plans/automotive-prototype-design-20261023.md")

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def section(text, heading, next_heading):
    return text.split(heading, 1)[1].split(next_heading, 1)[0]

req_hash = digest(req)
assert coverage["document"] == cleanup["document"] == {
    "path": str(req), "sha256": req_hash
}
assert coverage["source_plan"]["path"] == str(plan)
base = "0f823a2a9a83165d8aa9b5d90ff7ed51d2df7296"
assert coverage["base_head"] == cleanup["base_head"] == base
source_bytes = subprocess.check_output(["git", "show", f"{base}:{plan.as_posix()}"])
source_hash = hashlib.sha256(source_bytes).hexdigest()
assert coverage["source_plan"]["sha256"] == source_hash
for name in ("happy.md", "failure.md"):
    assert req_hash in (ev / name).read_text(encoding="utf-8"), name

doc = req.read_text(encoding="utf-8")
source = source_bytes.decode("utf-8")
ideal_rows = re.findall(
    r"^\| (IS-\d+) \| ([^|]+) \|",
    section(source, "### Affected user and ideal state", "### Must have"), re.M
)
ids = [f"IS-{n}" for n in range(1, 11)]
assert [key for key, _ in ideal_rows] == ids
ideals = {key: value.strip() for key, value in ideal_rows}
contracts = {}
for ref, task, prd, gates in re.findall(
    r"^\| (REQ-038\.\d+) \| (\d+)；([^；|]+)；([^|]+) \|",
    section(doc, "### 1.2 ", "## 2. "), re.M
):
    assert ref not in contracts, ref
    contracts[ref] = {
        "requirement": ref, "task": int(task),
        "prd_reference": prd, "acceptance_reference": gates
    }
assert [(ref, row["task"]) for ref, row in contracts.items()] == [
    (f"REQ-038.{n}", n + 6) for n in range(1, 31)
]
assert re.findall(r"^\| (A\d+) \|", section(doc, "## 2. ", "### 2.1 "), re.M) == [
    f"A{n}" for n in range(1, 22)
]
expected = []
for key, refs, tasks, prerequisites in re.findall(
    r"^\| (IS-\d+)：[^|]+ \| (\.\d+(?:/\.\d+)*) \| "
    r"(\d+(?:/\d+)*)(?:，前置(\d+(?:/\d+)*))? \|",
    section(doc, "### 2.1 ", "### 2.2 "), re.M
):
    links = [contracts["REQ-038" + ref] for ref in refs.split("/")]
    assert [link["task"] for link in links] == list(map(int, tasks.split("/"))), key
    expected.append({
        "ideal_state": key, "source_description": ideals[key], "links": links,
        "prerequisite_tasks": list(map(int, prerequisites.split("/"))) if prerequisites else []
    })
assert [row["ideal_state"] for row in expected] == ids
assert len(coverage["mapping"]) == len(expected)
for actual, row in zip(coverage["mapping"], expected):
    assert actual == row, row["ideal_state"]
covered = {link["task"] for row in expected for link in row["links"]}
assert covered == set(range(7, 37))
assert covered <= {int(n) for n in re.findall(r"^- \[.\] (\d+)\.", source, re.M)}
print("PASS: coverage source-plan input SHA-256 " + source_hash)
print("PASS: 10 IS rows match the source plan and REQ §2.1; 30 REQ/task rows match §1.2; A1–A21 retained.")
print("PASS: coverage, happy, failure and cleanup bind REQ SHA-256 " + req_hash)
PY
```

隔离副本实跑：两次使用上方同一命令；第二次仅将副本源计划的 Task 2 标记从 `[~]` 改为 `[x]`。

- 副本当前计划 Task 2 `[~]`，计划 SHA-256 `4f388b61d07b1f8c1a944af74d0a73c7b5225e2078c81bbb900aad7eec9f39b3`，退出码 `0`。
- 副本当前计划 Task 2 `[x]`，计划 SHA-256 `2e0ec1634428a89b6e12fa28dbb755e97852dd6700af37c2ea7c3184fee4321d`，退出码 `0`。

两次输出相同：

```text
PASS: coverage source-plan input SHA-256 4f388b61d07b1f8c1a944af74d0a73c7b5225e2078c81bbb900aad7eec9f39b3
PASS: 10 IS rows match the source plan and REQ §2.1; 30 REQ/task rows match §1.2; A1–A21 retained.
PASS: coverage, happy, failure and cleanup bind REQ SHA-256 0cc283887eb27b231a003140b20e53f9a0dc92af723e3687057e43b0e27f3824
```
