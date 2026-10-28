# C01 阻塞：Windows 报告接受目录外 CSV 符号链接

状态：已复现、尚未修复；2026-10-28。这是固定 main 基线 `57de3ecedf66a86b331868b6159a65a25f015322` 的失败，不是 C01 路径转换精简引入的回归。C01 产品补丁已撤回，保留 Unicode 特征测试与显式符号链接能力日志。

## 实际结果与边界

Windows 11 10.0.22631、MinGW GCC 13.1.0、Debug/headless，CMake/CTest 3.31.6。Python 3.12.6 可创建真实符号链接，但该 MinGW 的 `std::filesystem::create_symlink` 返回 error 40 / Function not implemented，既有 report.paths 条件分支因此未执行。不能用 CTest 通过推断该保护已经验证。

使用 Python 创建 `inside/record.csv → outside/record.csv`，清单在 inside，保留正确 CSV 大小与 SHA256。预期是拒绝目录外 CSV；实际 baseline、尝试候选和主集成树另一份全新 baseline CLI 都退出 0、生成完整 HTML。CLI 实际读取并解析了目录外 CSV，不仅是报告命令启动成功。指向已有文件或不存在文件的输出链接两种场景均退出 3，原件/链接未修改。

失败位置：[experiment_report.cpp](../../src/experiment_report.cpp) load 中 `fs::canonical` 与父目录比较（基线 L195/L210—212）。**根因未确认**：不能仅凭症状认定 MinGW canonical 的具体实现问题。还需验证 Windows 文件重解析、最终路径和目录身份；本功能不擅自新增平台兼容层。

## 从零复现

使用当前源码构建的 vehicle_cli 和已登记 MinGW DLL PATH，以下仅写新的 `build/c01-repro`，已存在则停止，避免覆盖证据：

```python
from pathlib import Path
import shutil
import subprocess

root = Path.cwd()
case = root / "build/c01-repro"
case.mkdir(exist_ok=False)
inside, outside = case / "inside", case / "outside"
inside.mkdir()
outside.mkdir()
cli = root / "build/vehicle_cli.exe"
csv = outside / "record.csv"
subprocess.run([str(cli), "--duration", "0.1", "--step-s", "0.001",
                "--output", str(csv)], check=True)
manifest = inside / "record.csv.manifest.json"
shutil.copyfile(str(csv) + ".manifest.json", manifest)
link = inside / "record.csv"
link.symlink_to(csv)
assert link.is_symlink() and link.resolve().parent != inside.resolve()
result = subprocess.run([str(cli), "--report-a", str(manifest),
                         "--report-html", str(inside / "report.html")])
print("exit", result.returncode, "report_exists", (inside / "report.html").exists())
# 本轮实际：exit 0 report_exists True；契约要求失败且不发布报告。
```

## 证据和处置

- C01 私有树 `C:/Users/leiwu/.codex/worktrees/02cb/indigit-cat/build/feature-001-evidence/`：c01-summary.md、c01-symlink-supplemental-v2.json、两侧 supplemental-v2/input-escape/result.json 与 csv-parsing-evidence.json。目标 CSV 32958 字节、101 样本；SHA256 `01f1f06c26d817622cad5eef987f8d6fa4969d8d829f383ae0481894396e00cf`。
- 集成树本地 `build/feature-001-evidence/c01-lead-reproduction-v2/result.json`：未改产品的独立构建 CLI SHA256 `ab8322088e093971388f5467220d02d57f740dc43c7525ec5e2c7c5099283db3`，exit 0、output_exists=true。第一次复现脚本遗漏运行 DLL PATH，未完成导出；修正环境后使用新目录完成 v2，未把环境失败当产品结果。
- C01 两侧常规 62/62、四组 12 原件零差异仍保留，但不能覆盖本失败；T024、T026、T028 不勾选。尝试候选补丁保存在私有树 c01-candidate/final.diff，未集成报告产品变更。
- 后续负责人：vehicle-lead 为路径边界修复安排单独编号需求，cpp-implementer 定位并修复，build-runner 使用 Python 实际创建链接检验基线失败/修复通过，simulation-reviewer 复核。修复将改变该非法输入的现有行为，超出 REQ-054 两处等价替换白名单；本次先提供具体可审阅证据，不以精简掩盖安全修复。
- 修复验收至少保留：真实目录外 CSV 拒绝、目录内合法路径/Unicode、现有输出/悬空链接 no-clobber、大小/哈希/记录兼容，以及相同正常算例零差异。不得仅检查符号链接创建被跳过的 CTest 结果。
