# mesh-2：间隙诊断目标达到，整体网格仍失败

2026-10-25，REQ-047 / DES-048；GPT 家族实现与自检，**未经独立复核**。本轮只执行了一个新的静止地面/固定轮网格，无第三次网格、流场或力系数。科学未验证，solverReady/mapEligible=false。

## 决定与前后比较

`checkMesh -allGeometry -allTopology -meshQuality` 正文仍为 Failed 3 mesh checks。四个原生工具（surfaceFeatureExtract/blockMesh/snappyHexMesh/checkMesh）均退出0不构成通过；语义runner退出6、宿主会话退出1，原件分层保留。**不允许进入短流场算例**。没有放宽meshQualityDict或全检查门。

| 指标 | mesh-1 | mesh-2 |
|---|---:|---:|
| 最终单元 | 71459 | 515276 |
| 最高实际级别 | 3，50mm | 5，12.5mm |
| body-wheel共享边FL/FR/RL/RR | 90/93/92/96 | 0/0/0/0 |
| 高偏斜面 | 1 | 14 |
| 小行列式单元 | 24 | 192 |
| 凹单元 | 3109 | 1045 |
| 凹单元中无直接边界面 | 2643 | 85 |
| 最大skewness | 8.69550 | 17.6523987154 |
| 最大非正交角 | 62.6200° | 61.9789005604° |
| 最小体积 | 1.08088e-5m³ | 2.29044227827e-7m³，正 |
| 总墙钟/含同次归档 | 24.572s | 167.906682702s |
| snappy最大RSS | 163708KiB | 853560KiB（约834MiB） |

mesh-2没有触发90万细化目标或150万观察停止线，观察最高640669，最终保留515276。实际level0/1/2/3/4/5为10924/3814/23252/39420/171033/266833。资源未触顶，不通过来自质量及拓扑，不能描述为环境故障或审批拒绝。

## 首轮原因与本轮实际修订

mesh-1 snappy日志第158行得到68000，第168行写“reached limit 62500”，第215/233/251行再出现；maxGlobalCells=62500提前阻止轮部level4。其实际最细50mm，原最小54.9637mm间隙仅1.0993格。旧坏集合24个小行列式单元为每轮6个ground+wheel；唯一偏斜面在wheel_FL外侧；3109凹单元主要在内部过渡区。逐单元编号/坐标/patch/level见planning/mesh1-causes.json，没有仅凭软件退出码归因。

mesh-2在运行前冻结configuration/frozen-run及snappy字典diff：body表面25mm，轮面12.5mm，轮面75mm距离壳level5、150mm壳level4；保留粗域和level2近车盒。150°显式实体特征与原截面在z=0的接地轮廓特征，固定snap区域、tolerance=1、内部平滑5、间隔5的面分割。已核对安装2606源码/注释字典支持这些键，未套其他分支未知项。接地轮廓STL仅作特征提取，未加入实体或流体边界。

原五个实体STL和质量字典逐字节不变，geometryId=`ca718bae3dbc819089fd24e5e857b4d1367d735e54c0137b50b0acd2c44e262a`；candidate-2不变。12.5mm裁切、-25mm裙底、轮心、物理间隙不变。新mesh2 configId=`fc7394a9f4f308e1baaaf61b95280cb2d335c62ed2d24f2c5d56414cc3423e49`；frozen-run SHA=`1ffc2b55f0afd8e471de9b9c81d5caafd3ec2bba531ea381e963b6e5e7c65d68`。

## 实际间隙穿胞核查

事前目标为约55mm间隙至少4个12.5mm级别单元；离线读取最终points/faces/owner/neighbour，使用原四个最窄间隙见证点方向，扩展线段并与实际面相交，再按邻接重建穿胞序列。读取的是最终网格，非配置推算。

| 见证线 | 原离散几何间隙mm | 网格沿线流体间隙mm | 实际穿胞数 | 级别 |
|---|---:|---:|---:|---|
| FL | 54.963683 | 56.061186 | 5 | 全5 |
| FR | 54.963683 | 56.061187 | 5 | 全5 |
| RL | 55.222226 | 55.490038 | 4 | 全5 |
| RR | 55.222226 | 55.490038 | 4 | 全5 |

沿见证线的轮侧几何偏差约1.0975mm（前）/0.2678mm（后），车身侧约9nm。穿胞序列、每格线宽、交点/偏差均保存在analysis/mesh-audit.json；body-wheel共享边全域计数0。这里只核四条线和边界共享关系，**不是全轮罩最小解析度、严格最小距离或曲面精度认证**。分析为双精度面扇形求交；不适定/缺面/边点歧义会写unknown。三个解析测试含四个立方单元穿越及缺面unknown，未用实现输出反造预期。早先检查点“各4个”的简写不准确，精确数量为5/5/4/4。

## 尚未解决的位置及下一步边界

- 192个小行列式单元均直接接ground+wheel，每轮48个；整个集合z=0–0.0175584m，范围集中接地封接线附近。加密未解决该交界的退化，数量增加；不能把正体积当作行列式合格。
- 14个高偏斜面全部在body patch；按面顶点均值寻找最近源面，3个近body、5个近wheelhouse_roof_and_undertray_outer、4个近windshield、2个近backlight。最近源面仅作定位，不证明唯一原因。
- 1045凹单元中85个无直接边界面、264个接body、四轮各174个。内部平滑改善内部问题，但未消除边界贴合问题。
- checkMesh另报4个baffle重复面、79个重复非baffle面、79个非连续共享点面、245个非标准边连接面、4个bad edges和8个冲突点；这些是不同集合，可能重叠，**不能相加为缺陷总数**。body patch为multiply connected(shared edge)，仍不满足正确边界要求。
- 8个冲突点在轮罩下沿附近，坐标约x=.9706（两侧）及x≈1.818/+Y、x≈-1.821/-Y，z=.274–.300m；逐点坐标/最近原始面ID在analysis/remaining-locations.json。不能据此声称原模型真实自交或工具误报。

下一步需要对接地单元的面连接/约束和上述body局部面/特征边一一复核，区分封接角点网格退化、面分割与贴合问题，再决定有依据的修订。原表面仍有约37µm瘦三角，单纯增加全域单元不构成解决依据。本轮未进行这些新的修复或第三次试网格。

## 资源、执行与归档

事前按局部壳面积/厚度和首轮实测估计60–100万格、1–2GiB；实际515276格/834MiB，保留估计与实测差异。上限单进程OMP1、虚拟内存6GiB、总墙钟600s、子进程CPU600s、64MiB日志、单文件1GiB、150万观察停止线。正式逐次审批WSL执行；无安装升级、服务/权限/安全/网络变化、无无关进程操作。完整实际argv与所有退出码、资源原件已封存。

入口为项目tools/body_geometry/mesh2_run.py，实际运行surfaceFeatureExtract → blockMesh → snappyHexMesh -overwrite → checkMesh -allGeometry -allTopology -meshQuality。归档后的离线审计没有再次运行原生工具。Python回归22/22，实际日志/退出0在analysis/unit-tests.*；git diff --check退出0。本轮无C++改动，未跑CTest、不继承旧结果。

精确目录：`D:\数字汽车\car-data\body-refinement\diagnostics\fastback-fixed-ground-mesh-2\`。native-run原件186文件/120833657字节已逐个SHA/大小读回；整个目录最终清单另含planning、输入、源码、比较报告及完整失败case。结果明确failed，不进入maps目录；flowExecution=not_run，完整实体/运动/独立复核及科学状态仍未关闭。mesh-1和candidate-2清单/原件没有改写。
