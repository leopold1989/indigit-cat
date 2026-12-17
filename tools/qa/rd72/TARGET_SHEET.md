# 四工况单变量目标比较页

从含 `tools` 的源码根，用已核实的 Python 3.12.6 标准库，在内存中取得页面：

```python
from pathlib import Path
from tools.qa.rd72_target_sheet import render_target_sheet

html_bytes = render_target_sheet(Path("tools/qa/rd72/pilot.json"))
assert isinstance(html_bytes, bytes)
html_text = html_bytes.decode("utf-8", errors="strict")
```

函数只有本地冻结 pilot 路径一个参数，没有 CLI，也不保存文件。需要留样时，操作者自行选择新的独占路径，并用二进制 `xb` 模式写入 `html_bytes`；路径已存在便失败，勿覆盖旧样张。返回完整、无 BOM 的严格 UTF-8 静态 HTML，上限 128 KiB。无第三方库、网络资源、脚本、表单或跳转；不依赖可选安装组件，须从源码调用。

首屏比较区 `.target-overview` 按方向分行、密度口径分列，直接列出四个独立目标；浅色名义列用于提案。每行注明未改对手，每格列出该目标在受检行中的初始阻力功率范围（W）。范围仅取既有逐行功率的最小与最大值，不重新计算功率；任何一行缺失便明确标为范围缺失，不使用剩余行冒充完整范围。大号数字是绝对目标的精确十进制 token；基准、当前 override、减量、未改对手、固定参数和合法闭区间分别列出。目标还须严格低于控制行的开临界，相等失败。最小正余量以 W 表示“对手功率减候选功率”。“少改一格”保留精确 token、合法性、性能、相等标志和最差行证据，合法不代表达到性能要求。

下方两个可展开区域保留名义与压力口径的全部逐项判断和原始 24 行证据。密度声明范围两端作为教学压力测试，并非实测不确定度、概率或新增执行。质量方向由较高密度收紧，CdA 方向由较低密度收紧。两方向不能拼成联合改造，也不能由这些点推断全域最优、制造可行或真实能耗。

展开逐行证据可核对车速 m/s、Crr（无量纲）、密度 kg/m³、严格开界、双方功率 W、余量及原计划 case 身份。所有物理数值附精确分数；“约”只用于方便阅读，非零小量保留科学计数和符号，显示舍入不改变判决。没有可表示目标显示为缺失而非零。输入身份分列原始字节 SHA-256（包括换行）与规范定义身份，不显示本机路径。表格有标注且可键盘聚焦横滚；首屏四目标在窄屏保持两列，逐项细节在窄屏换为单列。首屏使用正文原有字号及可换行栅格；320 × 568 CSS px 下的完整可读性与桌面证据入口位置由协调者在 Vessel 实机复验，静态测试不代替像素测量。打印可展开证据；打印和高对比样式的真实浏览器表现需另核。

接收与校验沿用 `all_case_targets(path)`：每次仅调用一次，复用其单次 256 KiB 有界读取、身份绑定、Fraction 结果及原有拒绝。本页不重新计算功率或目标；上游错误直接传播，不返回成功页面。输出超上限抛 `ValueError`。

这是接收层之上的展示。来源保持 `assumed`，结果 `unknown`，科学状态 `unvalidated`。生成 HTML 不代表原生运行、重放或科学验收，不授权额外预算，也不修改 pilot。冻结 pilot 的数值通路与缺失、极小量、转义等纯显示分支在 `tests/design_study/test_rd72_target_sheet.py` 分开测试；显示分支不构造新产品输入。

定向测试（不启动求解器或浏览器）：

```powershell
& C:/Python312/python.exe -B -m unittest discover -s tests/design_study -p test_rd72_target_sheet.py -v
```
