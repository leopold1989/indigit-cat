# 固定二维平均流场提取器

对应 [REQ-032](../../docs/requirements/REQ-032.md) / [DES-027](../../docs/design/DES-027.md)。仅用 Python 3.12 标准库，离线读取用户显式指定的本地 DAT，不下载数据。

在仓库根目录运行（项目 Python 可用时优先使用；本轮实际解释器为 `C:/Python312/python.exe`、3.12.6）：

```powershell
C:/Python312/python.exe tools/cfd/mean_flow.py --input 'C:/path/Mean Results/FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat' --output-dir external-cfd/mean-flow/local-first
```

输入只准入 `FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat` 的固定原始字节，SHA256 为 `25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc`，8,605,768 bytes。对同一次有界读取的字节计算哈希，不提供跳过/自定义 hash 选项。修改换行也会拒绝；不会按文件名信任内容。

输出目录必须全新；先完整验证，再创建目录并独占写入 `flow.json`，最后写 `COMPLETE`。成功退出 0，输入/输出错误退出 2。已有目录不覆盖。无效输入不创建输出；写入失败可能保留不带成功标记的部分目录，应检查后另选新目录重试。只有 `COMPLETE` 存在才表示提取执行完成。

包格式为 `mean-flow-2d-1`，保留递增源 X/Z 轴，`y_m=0`；索引 `iz * x.length + ix`（x-fast）。原 DAT 的 I=265 对应 Z、J=435 对应 X。五个速度/统计列全部为 -9999 才是无效点，输出 `valid=false` 且 `u/w=null`；部分哨兵、非有限值、错列/错头、重复/缺点、非矩形网格均拒绝。有效零速度及逆流原值保留，不平滑、填洞、下采样或用 RMS 生成湍流。限制为 12 MiB、每物理行内容 512 bytes、150000 点，至少 2×2。JSON 不含时间戳或绝对路径，重复导出字节一致。

来源为 Varney、Passmore、Wittmeier、Kuthada，数据集 `10.17028/rd.lboro.12881213.v1;file=24605960`，[来源入口](https://ndownloader.figshare.com/files/24605960)，许可 `CC-BY-NC-4.0`；完整背景见 [DES-026 来源附录](../../docs/design/DES-026-sources.md)。固定 source 元数据随包保存，`provenance=measured` 只表示数据来源，不表示验证通过。原始及真实派生数据只留 ignored 的 `external-cfd/`，不提交。许可不授予任意商业使用权限。

输出始终 `scientificState=unvalidated`、`map_eligible=false`、`frame=source_xz`，位置单位 m、速度单位 m/s。此区域为局部实测二维平均尾流切面，不转换为车体坐标，不代表瞬态 CFD、整车场、三维烟雾或 AeroMap，不施加车辆力。本增量只交付数据提取器；浏览器演示在下一任务。执行/重现性检查不能替代科学验收或跨家族独立复核。

软件定向测试（自写 `assumed` 小夹具，未登记数据不能经 CLI 准入）：

```powershell
C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -p test_mean_flow.py -v
```

收口时运行 Python CFD 全集一次：`C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -q`。C++、Qt、CTest、参考 LLVM 格式及渲染未由此命令执行。
