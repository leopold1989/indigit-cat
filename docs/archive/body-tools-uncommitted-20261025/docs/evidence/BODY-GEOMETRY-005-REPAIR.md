# sealed-candidate-2局部修复与实际复测

2026-10-25；REQ-044 / DES-045；GPT家族设计/实现/自检，未经跨家族独立复核。原sealed-candidate-1、旧Library包、显示主模型及无关动力/路由工作保留。

## 诊断依据和最小修复范围

candidate-1的OpenFOAM实测为Track5条自交检测项、2组打印坐标，位于左右侧窗—柱面补面附近。没有把5行点记录冒充5个独立缺陷或完整triangle-pair IDs。原件、公式与源面邻域见BODY-GEOMETRY-004-DIAGNOSIS；原定位小包已保存Library，libfile_5b215607e2488191a6cad6fd6db2b5dc，版本0。

旧cabin_panel把几乎重合的X事件贯穿整个补面再中心扇分，产生微米宽而较长的瘦片；后续边界节点细分也触发原面中心扇分。旧非共享顶点配对检查跳过相关共顶点面，因此不足以反驳OpenFOAM结果。未把端盖共面预期分割误认为这5条检测项。

新版本只重做**新增柱/门槛连接面的三角剖分**：保留同一冻结engineering-input、原窗口孔与外环母边，用约束耳切和标准XZ空圆Lawson翻转。原端盖、底板、轮罩和车轮构造/尺寸不变，未扩大1nm节点识别半径、删组件、任意封孔或改主曲面/Qt显示。

最初局部试作已使Track实际检查不自交，但仍有长瘦门槛面（最低5.15024e-8），未据此宣布完成。随后采用确定性局部事件队列，在等价100次初始全边扫描的固定上限内完成空圆翻转；最终每侧约8.7k–9.7k边检查、上限76.3k，队列均清空。未清空即明确失败，不产生成功清单。此为算法执行上限，不是后调科学质量门。

## 最终实际OpenFOAM复测

环境：已安装OpenFOAM-2606 Build `_481094f-20260618`，包2606.0~rc2-1，Ubuntu24.04.5。每份 `surfaceCheck -checkSelfIntersection`，输入SHA256冻结，单进程，60s/4GiB虚拟内存上限；正文、退出码、资源和分区定位文件在同一调用内持久归档。

| profile | 三角面 前→后 | OpenFOAM最低质量 前→后 | 工具自交检测项 前→后 |
|---|---:|---|---:|
| Coupe | 41500→32626 | 6.38057e-13→**4.07459e-5** | 0→0 |
| Fastback | 41178→32626 | 2.80606e-11→**1.33733e-5** | 0→0 |
| Track | 41118→32626 | 2.00310e-11→**5.62061e-5** | 5→**0** |

三份正文均“Surface has no illegal triangles”“Surface is closed. All edges connected to two faces.”及“Surface is not self-intersecting”。无badFaces输出，5个不连通物理组件、5个一致法向区；退出码均0，但本结论依据正文及输入身份，不依据退出码单项。质量为安装源码定义A/(R²·3√3/4)，不与均比代理混用。

最低面已移至保留的wheelhouse_inner_web，工具面号30604，靠近X=-.806875m、Y=-.64m、Z≈.25m的薄壁起始区。**残余各向异性仍存在**，不将1.3e-5等数宣称为通用CFD准入门已通过；没有为消除此值改变原轮罩/底板尺寸。真实几何质量profile、接触/包含及网格需求仍需单独限定。

## 拓扑、法向、几何与身份

三份均0开放边、0非流形边、0同向共边、0退化/重复三角，5个独立闭合物理组件；每组件带符号体积朝外。主造型母边/包围盒与candidate-1相同，display.obj逐字节相同。OBJ与STL所有三角顶点读回完全一致。非共面补面的内部对角改变导致局部离散插值及体积微变，故另立geometry/config身份，不宣称整个求解面字节或所有内点位置不变。

车身体积差（candidate-2减candidate-1）：Coupe +0.0001013273m³、Fastback +0.0000621749m³、Track +0.0001061297m³，仅为离散几何比较，不是实车体积精度。

新geometryId：

- Coupe `7be6f1fea498ec33c078fe6491525bd8fd8a03c4d12ced4e19cffb15489ac2d9`
- Fastback `c3be4ec5e1a50b44064f933e5f720a7361e4360c45bff232589b4cb1a3e4afdc`
- Track `f8499c2f3cc33d7b83849771accce62bcbb67f9a437aeaa64256cd659a64841f`

configId/displayId及完整源/产物hash见release-summary.json和各manifest。Fastback独立重导出geometryId/configId/displayId一致。三份对现有assumed-stage图实际退出2，具体为geometryId不匹配；没有借旧Cd/流场补成功。

## 实际回归与交付

- Python11/11：原身份/篡改/旧源/外来图/有界输入、独立四面体与相交oracle、两孔面积与边界保留、非法孔拒绝及空圆方向oracle。
- CTest4/4：scene.body_master_patches、scene.airflow_envelope_determinism、scene.smoke_phase、scene.smoke_bounds，14.15s。无全库通过声明。
- format-check退出0，git diff --check退出0；相关C++/渲染/动力没有本轮改写。
- 实现：panel_repair.py、repair_package.py、test_panel_repair.py、package.py的schema3身份分支、相关README/复现脚本及REQ/DES/报告。没有引入依赖或更换OpenFOAM版本。
- 本机最终目录 `experiments/body-refinement-req044/release/{coupe,fastback,track}`；实际OpenFOAM日志 `openfoam-final/{profile}/surfaceCheck.log`；原件/过程试作均保留。
- 复现：项目Python3.12.6运行 `python -B -m tools.body_geometry.repair_package --baseline <冻结candidate-1单配置目录> --output <新目录>`；三配置包装脚本reproduce_candidate2.ps1。实际执行的check-all-candidate2.sh包含固定路径、SHA及限额；重跑需选择新证据目录，不覆盖旧数据。WSL仍用平台正式逐次受审路径，不变更安全设置。

## 结论边界

本轮预先声明的局部工程比较目标已达到：保留母边/组件/显示，闭合拓扑保持，实际工具未检出自交/非法面，三配置最低质量改善。**这不等于完整实体、接触/运动、CFD或科学验收**。标准库非共顶点配对回归仍只是有限检查，OpenFOAM也不是全部精确实体谓词；相互包含、共享邻接面内部极端重叠、轮地/悬架运动等仍须各自证据。

solverReady=false、mapEligible=false、scientificState=unvalidated；体网格/CFD/六分量/残差/三级收敛与跨家族两关均not_run。依本次用户限制没有启动体网格或CFD。下一阶段先处理/明确轮罩薄壁质量要求及接触/实体包含条件，再决定有限试网格，不能用本报告放宽冻结门。
