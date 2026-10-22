# 固定二维平均流场提取与离线烟流查看器

对应 [REQ-032](../../docs/requirements/REQ-032.md) / [DES-027](../../docs/design/DES-027.md)。仅用 Python 3.12 标准库，离线读取用户显式指定的本地 DAT，不下载数据。

在仓库根目录运行（项目 Python 可用时优先使用；本轮实际解释器为 `C:/Python312/python.exe`、3.12.6）：

```powershell
C:/Python312/python.exe tools/cfd/mean_flow.py --input 'C:/path/Mean Results/FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat' --output-dir external-cfd/mean-flow/local-first
```

输入只准入 `FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat` 的固定原始字节，SHA256 为 `25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc`，8,605,768 bytes。对同一次有界读取的字节计算哈希，不提供跳过/自定义 hash 选项。修改换行也会拒绝；不会按文件名信任内容。

输出目录必须全新；先完整验证，再创建目录并独占写入 `flow.json`，最后写 `COMPLETE`。成功退出 0，输入/输出错误退出 2。已有目录不覆盖。无效输入不创建输出；写入失败可能保留不带成功标记的部分目录，应检查后另选新目录重试。只有 `COMPLETE` 存在才表示提取执行完成。

包格式为 `mean-flow-2d-1`，保留递增源 X/Z 轴，`y_m=0`；索引 `iz * x.length + ix`（x-fast）。原 DAT 的 I=265 对应 Z、J=435 对应 X。五个速度/统计列全部为 -9999 才是无效点，输出 `valid=false` 且 `u/w=null`；部分哨兵、非有限值、错列/错头、重复/缺点、非矩形网格均拒绝。有效零速度及逆流原值保留，不平滑、填洞、下采样或用 RMS 生成湍流。限制为 12 MiB、每物理行内容 512 bytes、150000 点，至少 2×2。JSON 不含时间戳或绝对路径，重复导出字节一致。

来源为 Varney、Passmore、Wittmeier、Kuthada，数据集 `10.17028/rd.lboro.12881213.v1;file=24605960`，[来源入口](https://ndownloader.figshare.com/files/24605960)，许可 `CC-BY-NC-4.0`；完整背景见 [DES-026 来源附录](../../docs/design/DES-026-sources.md)。固定 source 元数据随包保存，`provenance=measured` 只表示数据来源，不表示验证通过。原始及真实派生数据只留 ignored 的 `external-cfd/`，不提交。许可不授予任意商业使用权限。

输出始终 `scientificState=unvalidated`、`map_eligible=false`、`frame=source_xz`，位置单位 m、速度单位 m/s。此区域为局部实测二维平均尾流切面，不转换为车体坐标，不代表瞬态 CFD、整车场、三维烟雾或 AeroMap，不施加车辆力。Qt / C++ 主应用未修改。执行/重现性检查不能替代科学验收或跨家族独立复核。

直接用浏览器打开 `tools/cfd/smoke_viewer.html`，选择提取后的本地 `flow.json`。页面默认没有数据；只有同一 JS 校验器接受的登记来源元数据、有效数组和保留科学状态才可播放。文件和内嵌包最多 12 MiB，无 fetch、上传、遥测、CDN 或外部字体；来源 URL 只显示为文字。载入失败清空旧场；读取代次阻止旧异步请求覆盖新选择。哈希声明不是浏览器重新验证原始 DAT 的证据，页面明确显示“本地包，未独立验真”，完整源 ZIP 未独立验真。

也可生成包含本地脚本和数据的单文件 HTML。本轮 Task 1 已生成包时，下列入口可直接复制运行；输出路径必须尚不存在（重复运行另选新名字），仅消费显式 `--flow`，不扫描或下载数据：

```powershell
C:/Python312/python.exe tools/cfd/smoke_preview.py --flow external-cfd/verification-req032/task1/first/flow.json --output external-cfd/verification-req032/smoke-preview-local.html
```

用浏览器打开输出 HTML 即可。包装器将 JSON 放进 `application/json` script 并转义 `<`、`>`、`&`；只独占创建新文件，写盘失败清理本次创建的部分输出，不覆盖已有文件。包装器检查 JSON 语法及大小；语义仍由查看器同一个 `SmokeFlow.validatePackage` 最终裁定。生成的真实 JSON / HTML 和截图都属于本地数据衍生物，仅留 ignored 的 `external-cfd/`，不提交或上传；数据许可 `CC-BY-NC-4.0` 及原作者署名随包与界面保留，不授予商业使用权限。

白色烟丝在源 X/Z 坐标中等比例显示，使用原非均匀轴的双线性采样和中点 RK2。只在四角都有效的单元中插值，检查起点、中点、终点及经过的单元；出域或触及遮罩便断开轨迹并在有效单元内确定性重新播种，不补洞。有效零速保持静止，逆流保留符号。无效区域有斜线遮罩和文字图例；遮罩缓存在载入/调整画布尺寸时构建，逐帧不遍历网格。步进额外返回最多 128 个已接受的子步端点 `path`，查看器据此绘制曲线路径，避免直接连接整帧首尾跨过无效区域。

默认 400 粒子，硬上限 800，每条最多 32 尾点，每次 `advance` 最多 128 子步；每子步位移受全局最小轴间距的 1/4 约束。长帧请求最多 0.05 s，隐藏页面停止推进。默认慢放倍率为每墙钟秒推进 0.02 示踪秒，可调 0.005–0.05；不是实测瞬时录像。时钟累加本帧粒子实际推进时间的最大值，粒子提前触边时单独回收；达到步数预算会明确显示截断，不把请求时间当作已推进时间。暂停停止轨迹/时钟；重置恢复相同种子和零时钟。尊重 `prefers-reduced-motion`，默认暂停后可手动继续。

纯模块同时导出 Node CommonJS 与浏览器 `SmokeFlow` global，普通 script 可用于 `file://`。`validatePackage(value)` 返回拥有自身不可变网格及一次性缓存的 field；`sample(field,x,z)` 返回 `{u,w}` 或 null；`advance(field,{x,z},dt)` 返回 `{point,elapsed,reason,path}`，reason 为 `complete`、`invalid` 或 `budget`。非有限计算或非法步进输入抛出诊断。坐标/速度绝对值预算为 1e6，最小轴间距 1e-12，150000 节点上限；这些是软件防护，非实测精度门槛。

软件定向测试（自写 `assumed` 小夹具，未登记数据不能经 CLI 准入）：

```powershell
C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -p test_mean_flow.py -v
& 'C:/Program Files/nodejs/node.exe' --test tools/cfd/tests/test_smoke_flow.cjs
C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -p test_smoke_preview.py -v
```

收口时运行 Python CFD 全集一次：`C:/Python312/python.exe -m unittest discover -s tools/cfd/tests -q`。本轮实测 Node 24.14.1，清单历史参考 24.20.0，两者分列，不安装/升级包。DOM/RAF 测试运行真实 UI 脚本，但不是浏览器视觉验收；Chrome 155.0.8059.85 可选本机检查另录。软件 oracle 的 1e-12 绝对容差只适用于自写简单解析场，不是测量精度或科学验收。C++、Qt、CTest、参考 LLVM 格式及渲染未由上述命令执行；当前未经跨家族独立复核，两道最终把关仍待其他环境完成。
