# Fastback 静态组件检查：有界完成，试网格未运行

2026-10-25；REQ-045 / DES-046；GPT 家族实现与自检，**未经独立复核**。本记录补充 candidate-2，不改历史 quality.json 或准入状态。

## 固定输入与门槛

只读 `experiments/body-refinement-req044/release/fastback/`，manifest 的 9 个文件逐一 SHA-256 验证。geometryId=`c3be4ec5e1a50b44064f933e5f720a7361e4360c45bff232589b4cb1a3e4afdc`，configId=`9287473343822d9de8c4c9ab0b96cfe76507093199f67f61d9cb82a266b4cb4c`。SI，X 前/Y 左/Z 上，原点 O=(0,0,0)。静态未转向四轮；无运动/滚动路面假定。

AGENTS §5 和仓库契约 Definition of done 要求跨家族复核才能宣称独立完成；DES-026 §12.6、DES-036 §3–5、DES-042 §3.5/§6 限制真实气动准入及科学结论。本次不生成真实气动节点、不调用 cfd-job 服务、不变更批准 profile。未找到禁止所有只读静态诊断的条款。当前失败来自几何前提，**不是审批拒绝或 WSL 访问失败**。

## 实际结果

使用项目 Python 3.12.6 标准库、新增只读脚本 `tools/body_geometry/static_clearance.py`。事前限定昂贵三角对阶段全局 300000 对/120 秒；本次遍历完成，实际 140314 个叶三角对。AABB 仅为分支限界的距离下界；叶对计算点面和边边距离，并检查三角形相交，没有把包围盒不交当完整曲面证据。

| 组件对 | 最小表面距离 m |
|---|---:|
| body–FL / body–FR | 0.05496368288635758 |
| body–RL / body–RR | 0.055222225698724904 |
| FL–FR / RL–RR | 1.42 |
| FL–RL / FR–RR | 2.10 |
| FL–RR / FR–RL | 2.586996714338849 |

所有十对边界均有正距离，双向代表点绕数均近 0，未检出组件相互包含。完整距离见证坐标、0-based OBJ 面编号和全部绕数在 `experiments/body-refinement-req045/fastback-static.json`。包含推理依赖每个边界连通、闭合、不自交：闭合/连通沿用冻结质量原件，实际 OpenFOAM 2606 表面检查原件在 `experiments/body-refinement-req044/openfoam-final/fastback/`；没有重复运行。结论限于离散网格的双精度诊断，不是精确 CAD 认证或制造公差保证。

车身最低 z=0.25m，四轮最低 z=0，最高 z=0.7m，未检出穿入地面。每轮接地结构恰为两个顶点、一条 0.16m 长的边，接地三角形数量 0；坐标为 x=±1.4，左轮 y=[0.78,0.94]，右轮 y=[-0.94,-0.78]，z=0。它是自由胎形与地面的**零面积线接触**，不是加载胎形的有限接触斑；未声明该处流体域闭合/裁切/接触处理。不得用粗网格隐式吞掉狭缝、移动轮胎或人为留缝来掩盖。

车身最小边 36.6666666667µm、最小三角高 36.6658143278µm，均出现在 OBJ 0-based 面 30632；这与历史 OpenFOAM 输出的三角标签顺序/格式化精度不同，不把它们当同一个索引。四轮最小边 20.7628283859mm，最小高 19.4839962810mm。此前 Fastback OpenFOAM 最差质量 1.33733e-5 仍保留；本次不修改质量门或声称这些瘦面适合求解。

## 运行与未执行项

实际命令，退出 0：

```powershell
& tools/.venv/Scripts/python.exe -B -m tools.body_geometry.static_clearance --package experiments/body-refinement-req044/release/fastback --output experiments/body-refinement-req045/fastback-static.json
& tools/.venv/Scripts/python.exe -B -m unittest tools.body_geometry.test_package tools.body_geometry.test_engineering tools.body_geometry.test_panel_repair tools.body_geometry.test_static_clearance -v
git diff --check
```

Python 15/15；其中新增 4 项用解析平行面、穿面、立体角四面体与 BVH/穷举比较验证。未改 C++，未重跑 CTest 或历史表面检查，不借用历史结果充当本轮执行。

**粗体网格 not_run；流场 not_run；六分量/残差/收敛/风洞验证 not_run。** 未生成 blockMesh/snappyHexMesh/checkMesh 字典或调用 WSL；本步没有以网格失败为名隐藏失败日志，因为尚未执行网格。solverReady/mapEligible 继续 false。

下一步需要可审查的轮胎–地面流体边界方案及尺寸依据（例如有依据的加载接触斑/接地封接定义，或另立明确改变边界的实验配置），并记录其与 candidate-2 的差别；本轮没有相关尺寸依据，停止于真实前置缺项。后续才固定单次粗网格的域、资源/单元上限、墙钟和退出条件。完整实体精确谓词、共享顶点三角内部重叠、运动/悬架/转向接触仍未关闭。

## car-data 解压

四个已交付原始 ZIP 的大小/SHA 与保存回执一致，安全预检拒绝绝对路径、路径穿越、特殊文件、符号链接/目录联接、大小写冲突和内容覆盖冲突；只写缺失文件。目标 `car-data/body-refinement/sealed-candidate-2/`，115 文件，155973105 字节。全部文件读回一致，三份 candidate-2 manifest 的 27 个引用文件 hash 一致。再次幂等执行新增 0 文件。未执行压缩包内任何脚本，未改候选/原包。

精确源路径、ZIP SHA、目标逐文件清单见 `experiments/body-refinement-req044/car-data-extraction-receipt.json`。提取脚本为同目录 `extract_candidate2.py`。
