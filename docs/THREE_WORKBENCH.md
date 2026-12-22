# Three.js 车辆实验与教学造型

先选入口。主页面的 REQ-059 浏览器实验、可选原生服务和造型工作室各有自己的输入与记录。

| 入口 | 使用场景 | 计算和数据边界 |
|---|---|---|
| `/` 的浏览器实验 | 双车比较、直线轨迹、独立风洞估算、数据池 | `generic-awd-1.0.0` 由 Web Worker 固定步积分，Python 标准库独立复算。输入为 `assumed`，输出为 `estimated`，科学状态为 `unvalidated` |
| 主服务的可选 `/api/v1/` 接口 | 按已有会话连接本地原生服务 | 需要显式的 `WORKBENCH_SERVICE_SESSION` 等会话配置。启动网页不会自动取得原生计算原件 |
| [`/studio` 教学造型](#studio) | 整车、机盖与独立直四机构 | C++ 导出展示数据，Three.js 绘制。无求解或气动映射资格 |
| [`/studio` 设计集成](#studio-design) | 同一原创车尾上的原版、A、B、C | 工程候选。科学状态保持 `unvalidated`，不是科学验收 |

要比较减重和减风阻的**初始阻力功率**，请使用[设计研究工具](../tools/design_study/README.md#rd72)读取已核验的原生研究目录。浏览器导出的实验 JSON、样本 CSV 和教学显示包不能替代研究目录。

## 启动与复现

[锁定依赖](../workbench/package.json)包括 Node.js 24.20.0、npm 10.9.2、Three.js 0.180.0、@types/three 0.180.0 和 TypeScript 5.9.3。主服务及 Python 复算另需 Python 3.12.6。版本和许可见[环境清单](ENVIRONMENT.md)。浏览器需支持 WebGL2。

从仓库根目录：

```powershell
Set-Location workbench
npm ci --ignore-scripts --no-audit --no-fund
npm run build
$env:WORKBENCH_PYTHON = 'C:/Python312/python.exe'
npm start
```

主服务默认只监听本机。打开 <http://127.0.0.1:4173/> 进入实验，或访问 <http://127.0.0.1:4173/studio> 查看造型。用 `PORT` 更改端口。运行前核对 `WORKBENCH_PYTHON` 路径，主服务在解释器不符合要求时会拒绝启动。也可从仓库根目录执行 `.\workbench\start.ps1`。用 Ctrl+C 停止该服务。

完整检查需要本次 `studio.display` 生成的车窗、灯腔和设计 A 原件。在另一个终端从仓库根目录[生成并绑定原生展示证据](../workbench/tests/README.md#native-evidence)，使用相同的解释器设置，再进入 `workbench`。仅运行网页和 HTTP 检查时无需准备这些检查原件。

```powershell
npm run check
# 等价于 TypeScript 构建 + Node测试 + Python独立校验测试
# 另开终端，服务已启动后执行真实HTTP检查（可选第二参数为证据目录）
node tests/http-check.mjs http://127.0.0.1:4173
```

[测试入口与跳过条件](../workbench/tests/README.md)列出自动发现范围。提交 [`4c1a971`](https://github.com/leopold1989/indigit-cat/commit/4c1a971fb8a82b4baf4fe18b08541ff362661b9a) 的 24 项 Node、20 项 Python 和浏览器交互检查是 [REQ-059 历史记录](experiments/THREE_WORKBENCH_GUI_20261031.md)。当时的测试数量不覆盖后来新增的工作室功能。

<a id="studio"></a>

## 教学造型与发动机

在 `/studio` 顶栏点击“专注布局”，或直接访问 [专注布局](http://127.0.0.1:4173/studio?layout=focus)。默认入口沿用原布局，切换时复用当前画布、设计记录和手动锁。开启后按钮改为“退出专注布局”；没有进行中的尺寸事务或输入框聚焦时，可按 Esc 退出。布局偏好写入本地，刷新后恢复。进入专注布局时默认打开“尾唇”组。专注布局将设计工具分为视图、尾唇、零件和复核。点击“尾唇”后按提示切换到工程轮廓，再取得手动锁进行编辑。尾唇面板以“应用尺寸”为主操作，手动锁为单一开关；锁定后文案为“已锁定 · 点击释放”。本地保存、重新打开、从文件打开、原版 / 候选 A/B/C、合成夹具和绑定原创车尾放在“更多”中，并按文件操作、候选版本、工程复核分组。展开后首项保持在右栏可视区内。顶栏状态灯在就绪时缓慢呼吸，加载展示数据时加快闪烁。“比较”和“检查”保留候选、需求、检查与评审包入口。尺寸未应用时可以一键回到原输入框。取消预览后尺寸框回到已提交值。普通布局常显科学状态和简短限制，“模型说明”可展开完整范围与缺口。

另见[十套独立交互提案](../tools/design-review/fastback-ui/README.md)与[工作室浏览器检查](../workbench/tests/README.md#studio-focus)。提案中只有第一套的部分布局和操作已接入。概念图、演示版本和离线读数不会写入工作室。

[PR #110](https://github.com/leopold1989/indigit-cat/pull/110) 将 C++ 展示导出接到 `/studio`。如果只查看造型，可以在已配置的 CMake 构建目录里单独构建导出器，再从 `workbench` 启动精简服务。下例从仓库根目录执行，沿用[无 Qt 的 Linux 配置](LOCAL_BUILD_GUIDE.md)。已安装锁定依赖并构建前端时可跳过重复安装与编译。

```sh
cmake --build build-linux --target vehicle_studio_display_export
cd workbench
npm ci --ignore-scripts --no-audit --no-fund
npm run build
npm run studio
```

精简服务不要求 Python。它与 `npm start` 都默认使用 4173 端口，选一个启动即可。访问 <http://127.0.0.1:4173/studio>。导出器可用性见 `/api/studio/status` 的 `exporter` 字段。服务先检查 `WORKBENCH_STUDIO_EXPORT` 指定的可执行文件，再查仓库下的 `build-linux/vehicle_studio_display_export`、`build/vehicle_studio_display_export.exe` 与 `build/vehicle_studio_display_export`。未找到时会报告 `unavailable`。

- **整车**　选择燃油或电动示意，机盖范围为 0–65°。整车只支持装配模式。没有车门开闭或悬架运动，座椅和方向盘是静态件。
- **独立直四**　切换装配、检视、剖切、爆炸四种模式，改变教学曲轴相位。渲染帧间隔、首次整车导出和单次姿态计算需要分别计时。
- **几何身份**　原创展示几何为 `original-sculpted-fastback-display-v1`。闭合工程几何 `original-sculpted-fastback-engineering-v2` 只含壳体和四条轮胎。展示姿态不改工程几何，不生成 CdA 或 CFD 数据。显示包的 `solverReady` 与 `mapEligible` 都是 `false`。
- **展示家具**　`original-sculpted-fastback-visual-v1` 只加在展示生成里：轮拱唇、3.5 mm 视觉缝、玻璃立柱与遮蔽边、灯腔/透镜、五辐轮与制动盘。`materialPart` 带这个前缀的批次不能当测量、剖切、载荷或流场依据。工作室锚点只属于这辆 Fastback：轮心 X=±1.4 m、Y=±0.86 m、Z=0.35 m，轴距 2.80 m，轮距 1.72 m，轮胎半径 0.35 m。车身壳体 x 测得 -2.35 m 到 2.35 m，长度 4.70 m。不要把这组数套到别的车。

### 展示边界（GT405-S03）

`upperBody` / `drawSharedGeometry` / `bodyShell` 画的是 `studioGeometry()` 的工程主面。玻璃和机盖是同一网格的另外两块。主工作台的工程测量读 sculpted-scene 里 `materialPart` 为空、`materialSolid` 为 0 的壳体、玻璃、机盖和轮胎。`/studio` 通过 `studio-service` 请求的是 model-studio。造型展示不再叠一层旧壳。

| 层 | 身份 | 谁在画 | 能不能当测量依据 |
|---|---|---|---|
| 工程轮廓 | `original-sculpted-fastback-engineering-v2` | `presentation=native` 时的 `drawSharedGeometry` | 能。测量、载荷、剖切、流场仍只认这层 |
| 可变展示面 | `original-sculpted-fastback-design-surface-v1` | `presentation=design` 时替换壳体、玻璃和机盖 | 不能。`materialPart` 非空，测量拒绝 |
| 装配硬点 | 轮心 X=±1.4、Y=±0.86、Z=0.35 m；铰链 x=1.02 m；壳体 x 约 ±2.35 m；轮拱半径 0.425 m | 两条曲线共用，不随造型移动 | 硬点本身不是一张可替换的壳 |

产品默认 `--presentation design --curve A`。界面和导出写「造型展示」。`原生忠实` 或 `--presentation native` 恢复工程壳，清单里不写「造型展示」。两条曲线的几何哈希不同，也和工程壳不同。曲线 B 的身份是 `original-sculpted-fastback-design-curve-b-v1`，只供复拍，加载器拒绝把它绑成生产挂点。尾唇仍挂在工程轮廓上，造型面绑上去会被拒绝。

生产曲线 A 是更长的顶弧和缓降的尾部。曲线 B 后肩更高、座舱尾部更陡，不作为生产方案。机盖中线在剪口内抬高 46 mm，剪口和铰链仍落在工程面上。下门只有一处 8 mm 浅凹，肩线不是黑色装饰条。曲率来自五次埃尔米特和有限差分；铰链过渡和机盖鼓包是 C1，不是已证明的 G2。本阶段不做最终车漆、轮毂、灯腔和镜壳。

复拍仍走 S02 的 Vessel 入口 `node tests/studio-review-capture.mjs --serve`。服务在姿态没有写 `presentation` 时按 design 导出，所以采集页拿到的 model-studio 整车是造型面。正交镜头是已有的 `ortho-front`、`ortho-rear`、`ortho-side`、`ortho-top`。灰模用 hero、rear、side。条纹位置 0、1、2。机盖 0/32/65，ICE 与 EV 各导出一次。没有显示器时这些帧记 `NOT_RUN`。

```sh
"$WORKBENCH_STUDIO_EXPORT" --output <树外目录>/design-A --surface model-studio --object body --mode 0 --phase-deg 0 --hood-deg 0 --electric false --effects false --appearance A --presentation design --curve A
"$WORKBENCH_STUDIO_EXPORT" --output <树外目录>/design-B --surface model-studio --object body --mode 0 --phase-deg 0 --hood-deg 0 --electric false --effects false --appearance A --presentation design --curve B
"$WORKBENCH_STUDIO_EXPORT" --output <树外目录>/native --surface model-studio --object body --mode 0 --phase-deg 0 --hood-deg 0 --electric false --effects false --appearance A --presentation native
```
- **运动**　机盖仍绕既有铰链，角度来自姿态，不来自渲染时钟。轮毂和制动盘吃已提交的轮角；`wheel-caliper` 只跟随转向，不随盘转。没有轮角时保持静止，并保留说明。A/B 换色只改 `body-paint`。侧栏「原漆 / 灰模」可键盘切换，默认原漆；灰模只把这些车漆换成中性浅灰，玻璃、灯、橡胶和金属不动，切回后颜色、透明、清漆、线框和选中态回来。摄影棚环境贴图在创建视图时生成一次。重载、燃油/电机舱、开盖、换镜头和独立 I4 不把原始载荷涂灰。

### 复拍

复核镜头不是用户默认镜头。产品镜头仍是视野 40°、位置 (5.2, −3.4, 2.2)、目标 (0.4, 0, 0.7)。复核画布固定 1280×720、设备像素比 1、透视垂直视野 28°，默认目标 (0, 0, 0.71)。镜头清单是 `REVIEW_CAMERAS`：hero、side、rear、front、wheel、lamp、roof、hidden（隐藏 wheels），以及 θ 从 0° 到 350° 每 10° 的环绕。前、后、侧、顶和机盖 0/32/65° 在正交组，不拿透视图冒充正交图。本阶段没有改灯光，光照模式只有 `studio-default`，所以不另拍一套旧灯光。

日常控件只有「原漆 / 灰模」。纯黑剪影和反射条纹在侧栏「测试检查」里，不在这组控件中。剪影把真实网格涂黑，并在读取时藏起地面网格、坐标轴和接触阴影，读完再恢复。条纹用视线和法向的反射方向，三个位置是 0、1、2；坐标跨面共用，法向断开时条纹会折断。这些材质在读完后释放。灰模仍然只改车漆。

页面上的「读取复核帧」从 WebGL 画布读像素，不是页面截图，也不把隐藏页面的帧间隔当成帧率。它要求当前画面是已显示的整车、车身壳体可见、并且地址栏或 `gt405-git-sha` 带有 40 位提交 SHA。没有整车、只剩其他部件、独立 I4、正在加载、请求对不上、残帧、没有实际三角形或主体像素为空时返回诊断，不写图片。成功时下载 PNG、原始 RGBA 和逐帧 JSON。`imageSha256` 是 `readPixels` 的原始 RGBA8（宽×高×4，左下原点，无文件头）。`pngSha256` 是 PNG 文件字节。PNG 从上到下存行，每行多一个过滤字节，并带有签名、IHDR 和 zlib 包装，所以两个哈希不相等。复算时分别对 `.rgba` 和 `.png` 做 SHA-256。

离线检查不读画布。从 `workbench/` 执行：

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build
node --test tests/studio-review-entry.test.ts
```

要读画布，用两次检出。没有 Chrome 或 `DISPLAY` 时，下面这条不带 `--serve` 的命令仍把 15 张镜头记为 `NOT_RUN`，不写图片：

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build
node tests/studio-review-capture.mjs --no-export --evidence <树外目录>
```

Vessel 里不要靠这条命令。它在打开服务之前会找 Chrome 和 `DISPLAY`。改用 `--serve`。这个模式只监听环回地址，打印一个 URL，等页面自己把帧 POST 回来，校验后写入文件和汇总再退出。它不启动浏览器，不开调试端口，也不关闭沙箱。

两次检出、构建、导出、服务和访问：

1. 检出本阶段。在这份 `workbench/` 执行 `npm ci --ignore-scripts --no-audit --no-fund` 和 `npm run build`。候选目录就是这次得到的 `workbench/dist`。
2. 另一次检出固定在 `792af392595c990ed01a33997a928387ee027de6`。在那份 `workbench/` 执行同样的 `npm ci` 和 `npm run build`。原始目录是那份 `workbench/dist`。不要把本阶段的 `dist` 当作原始产物。
3. 如需单独识别导出包，在导出器可用时执行。`WORKBENCH_STUDIO_EXPORT` 或标准相对路径上的 `vehicle_studio_display_export`：

```sh
"$WORKBENCH_STUDIO_EXPORT" --output <树外目录>/sculpted-scene --surface sculpted-scene --object body --mode 0 --phase-deg 0 --hood-deg 0 --electric false --effects false --appearance A
```

这一步得到的是 sculpted-scene。页面通过 `/api/studio/display` 实际渲染的是 model-studio。报告把两者分开。没有被页面加载的包不是画面来源。

4. 回到本阶段的 `workbench/`，只启动本地服务：

```sh
node tests/studio-review-capture.mjs --serve \
  --baseline-dist <792af392 工作树>/workbench/dist \
  --candidate-dist ./dist \
  --evidence <树外目录> \
  --package <树外目录>/sculpted-scene
```

5. 用 Vessel 打开标准输出第一行的 `http://127.0.0.1:<端口>/tests/studio-review-capture.html?session=...`。页面会先用 `tests/studio-review-baseline-adapter.mjs` 读取原始 4 张，再读取候选 11 张和 2 张 hero 远近帧。Node 写完 RGBA、PNG、JSON 和 `review-capture.json` 后退出。

`--candidate-dist` 是 HTTP `/dist/` 实际返回的目录。`--baseline-dist` 是 `/baseline-dist/` 实际返回的目录。服务只接受本次 URL 里的会话、`http://127.0.0.1:<端口>` 同源 POST，单次 POST 不超过 16 MiB，帧数不超过 17。原始适配器只导入那份产物自己的 `StudioView` 和 `loadNativeDisplay`，用同一显示请求、hero / wheel / roof / hidden、设备像素比 1 和既有工作室灯光设置原版 renderer 与 camera，再 `render` / `readPixels`。它不调用本阶段才有的采集接口。缺的原始文件或灯光会写明未完成，不补图。

原始提交与本阶段提交都要拍 hero、wheel、roof、hidden，再拍一组灰模和 hero 上的三个条纹位置。同一 hero 会在用户视距大于 8.5 m 和小于 6.5 m 之后各读一次；两次的绘制数和三角形数必须相同。没有这些帧时不要补缺陷清单。导出器不在标准相对路径时，设置 `WORKBENCH_STUDIO_EXPORT`。报告里用 `native-display` 和 `base-body` 这两个名字，不要求复核机复用构建机的绝对路径或某一平台的几何哈希。

源码见 [Studio 服务](../workbench/studio-service.mjs)和[姿态约束](../workbench/src/studio-session.ts)。桌面参考入口见 [Qt 造型工作室](MODEL_STUDIO.md)。

<a id="studio-design"></a>

## 工作室设计集成

这条候选接在现有 `/studio` 上。它选择原创车尾，接受“比较两款尾唇，含安装件 ≤3 kg，保留尾门开合与尾灯区域”，给出可编辑的原版、A 和 B，在同一视角对照，显示一条有效质疑，拒绝高度冲突，并在明确批准 A 的高度与 B 的展长后生成 C。源版本仍可打开。撤销、重做和重新打开走同一条设计记录。

改一个尺寸会使绑定该版本的证据失效。旋转镜头不会。质量按显式实体体积、密度和安装件质量给出依据；尾门间隙和阻力在没有同版本证据时保持未知。机盖动画不是尾门开合，外形也不能写成 CdA。离线包接受完整字节，并拒绝被改过的一行。没有宿主时仍可直接编辑，调用不会发出。

科学状态保持 `unvalidated`。本地双路是离线替身，不是真实双模型。没有真人会话时人工试验为 `NOT_RUN`。没有原生展示导出器、浏览器或 `DISPLAY` 时，对应项分别记 `NOT_RUN` 或 `BLOCKED`，不能用测试替身充当实车画面，也不能把工程通过写成科学验收。

### 复现

从 `workbench/`：

```sh
npm run build
npm run studio
```

打开 <http://127.0.0.1:4173/studio>。右侧需求栏点击“运行首版集成”。然后：

1. 底部版本条应有原版、A、B、C。点原版确认源版本仍能打开，再用撤销、重做和“重新打开”。
2. 点“比较”，原版、A、B 使用同一视角。质疑写在需求栏，高度冲突被拒绝。
3. 点“检查”，查看质量依据、未知尾门间隙和未知阻力。
4. 离线包一栏写出完整包通过、改动行被拒绝。摘要只检查一致性。

离线工程检查：

```sh
node --test tests/studio-design-integration.test.ts
node --test tests/studio-design-evaluation.test.mjs
node --test tests/studio-design-browser.integration.mjs
```

`studio-design-evaluation.test.mjs` 是 G4 的可执行检查。浏览器文件在没有 Chrome 或 `DISPLAY` 时把浏览器和截图记为 `NOT_RUN`，不代替上面的离线测试。证据写在仓库外的 `studio/G11-evidence/`。

组合入口是 [connect.ts](../workbench/src/studio-design/connect.ts)。比较模块仍不调用 `chooseCandidate`；已有版本的打开接在集成层。C 只在预览并明确批准后写入。

<a id="使用闭环"></a>

## 主页面的浏览器实验

以下操作、数值约定和局限只适用于 REQ-059 的 `generic-awd-1.0.0` 示例。

1. 左栏设置共同环境和A/B参数。默认30s，A无翼，B尾翼+成对侧翼；两车其他参数相同。输入有界且禁止缺失、NaN、无穷和未知字段。每片侧翼的面积/展长单独输入，但两片相同。
2. 点击“生成并校验”。配置与SHA256冻结，所有参数控件禁改；同一worker持有A/B状态。求解步0.01s、记录间隔0.05s，默认601对记录，包括t=0与t=30；所有记录样本保留。
3. 暂停在输出边界确认；科学时间与样本数停止。继续从原状态推进。取消记录完整前缀并隔离，不能成为完成结果。“取消并重置”先等待取消及记录处置，再清空视图，数据池仍保留。普通重置保留草稿参数和数据池。
4. 自动执行规范JSON/散列/版本/单位/配置/时序/力功率能量快速检查，再由Python独立从初始状态重积分全部记录。只有联合通过且完成时才接受。Python不可用或复算未完成会隔离；坏身份、坏数据或数值不一致会拒绝。曲线的正常显示不是接受依据。
5. 数据池可筛选接受/隔离/拒绝记录。选择结果后场景、图表和游标使用该记录的冻结配置；修改草稿不会替换历史配置。隔离记录明确标记，拒绝记录不能作为正常轨迹显示。
6. 完整JSON包含规范化payload字符串、SHA256及检查review，可导入重新校验并回放；不信任文件自称的历史review。CSV保留所有样本、runId、配置摘要、单位与完成状态，用于分析，不提供无身份CSV导入捷径。JSON才是重载入口。

数据池是当前页面的内存会话，最多12条；满额明确阻止新生成/导入，不静默淘汰记录。刷新/关闭前导出，浏览器会给出未持久化提示。所有失败均保留在状态与检查理由中；求解失败前缀不作为完整结果提交。

双车图使用真实求解时间，不按数组序号冒充时间，不平滑或故意拉开曲线。独立差值图显示B−A，纵轴按差值范围标注。三维车道横向±2.2m仅为展示偏移，纵向位置差不放大。轨迹页只显示直线运动历史，不支持转弯动力学；“适配视图”可框住完整真实历史。记录游标/回放只读取已计算样本。切换工作模式会停止回放并保留游标；不会停止正在运行或已暂停的求解worker。

风洞页是独立稳态来流0–80m/s检查，固定车体，A/B共享同一气动函数。输入来流速度会实际改变q、阻力和下压力；CdA是几何/系数派生值，零风仍保留。可导出0–80m/s、2m/s间隔的完整A/B扫描CSV，含冻结配置和摘要。风洞数据不伪装为车辆运行轨迹。烟线为解析教学示意，不是CFD或压力场；力矢量是偏置示意，图示1m=1000N，均非车体表面压力采样。

## 数值与来源合同

详细设计见 [DES-061](design/DES-061-three-workbench.md)。`generic-awd-1.0.0`，`rk4-fixed-1.0.0`，记录schema `three-workbench-record-1`。SI，右手X前/Y左/Z上。车辆共用原创车体，4.5×1.8×1.35m；非厂商CAD，不对应BMW/Tesla等真实身份。

| 输入 | SI单位 / 范围 | 本版意义 |
|---|---|---|
| mass | kg，600–3000 | 不含外挂翼面的裸车质量 |
| wheelInertia / wheelRadius | kg·m²，0–30 / m，0.2–0.5 | 四轮合计惯量，等效质量项J/r² |
| torque / power | N·m，0–1000 / W，0–500000 | 电机机械转矩/功率包络；不是电池电功率 |
| ratio / efficiency | 1，2–15 / 1，0.5–1 | 固定减速比/传动效率 |
| friction / rolling | 1，0.2–1.4 / 1，0–0.04 | 理想全轮总抓地/车身等效滚阻 |
| cd / frontalArea | 1，0–0.8 / m²，1–4 | 假设车体阻力系数与迎风参考面积 |
| density / headwind | kg/m³，0.8–1.5 / m/s，0–30 | 恒定空气密度/沿车轴逆风；不支持侧风或反向来流 |
| grade | rise/run，−0.15–0.15 | θ=atan(grade)，正为上坡 |
| rear.area / rear.span | m²，0.02–1 / m，0.5–2 | 尾翼面积/展长 |
| side.area / side.span | m²，0.02–0.3 / m，0.2–1 | 每片侧翼面积/展长，共两片 |
| angleDeg / aspect ratio | 度，0–12 / 1，1–16 | 小攻角教学域，不是测得失速范围 |
| duration / initialSpeed | s，1–120 / m/s，0–50 | 完整记录时长/初速；运行速度超过100m/s明确域错误 |

所有这些值的来源均为assumed；没有填充厂商数据。翼面附加质量=5kg/m²×面积+每片1.5kg支架；e=0.82、CD0=0.018均是假设。`CL=2πα/(1+2/(e·AR))`是教学有限翼近似，忽略翼车干扰/地效和非线性失速；小攻角限制也未经实测标定。阻力参考面积与系数必须配套，[NASA阻力方程](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/drag-equation/)说明了这一关系；诱导项采用`CL²/(πeAR)`，[NASA诱导阻力说明](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/induced-drag-coefficient/)给出其理论背景，不能据此认定本车身/翼面系数已验证。

无滑移条件下M=m+J/r²，轮端需求受转矩/功率上限；实际接地力Fc=Fdrive−(J/r²)a。仅Fc受μN限制，不能把轮端广义驱动力先钳为μN再除M。下压力增加N，进而影响抓地和滚阻；翼面同时增加质量与阻力，加翼不保证更快。滚阻只作为车身等效外阻一次施加，坡度重力和法向只各算一次。

记录中的`wheelPower`是轮端机械功率，`sourcePower=wheelPower/efficiency`是传动前机械功率，**不是电池电耗**。累计`driveEnergy`是轮端做功；`dragEnergy`、`rollingEnergy`、`gradeEnergy`分别为空气阻力功、滚阻功和坡度势能变化。能量残差比较这些积分与平动+等效轮转动能变化；没有虚构滑移热、燃油或电池SOC。

默认30s假设案例A约63.6545m/s，B约63.1116m/s，B比A慢约0.54294m/s（1.95458km/h）；默认差异是阻力/质量/抓地耦合计算结果，不是绘图偏移。单元测试另外包含牵引受限条件下翼面提高瞬时加速度的反例，不能把默认方向推广为定律。

工程复算容差：独立轨迹各字段归一差≤1e−8，累计能量归一残差≤2e−5。一般字段按max(1,参考字段绝对值)归一；energyResidual是大能量项相减后的近零量，按max(1,四项累计功的绝对值)定尺度。局部检查使用记录状态，最终Python全轨迹检查使用独立积分的功，不能靠伪造能量项自行扩大最终尺度。120s、dt=.005的舍入误拒回归和1J残差篡改拒绝回归均通过。这些只属于当前软件合同，不修改项目既有科学验收门槛。旧代次消息用generation/runId拒绝；导入历史模型/旧schema明确拒绝。重新签名但中间位置跳变的包可通过快速局部恒等式，却被Python完整积分拒绝，测试保留这个区别。

## 未建模与CFD状态

未建模：轮胎滑移/温度/载荷敏感性、前后轴载转移/俯仰/悬架、侧风/弯道、主动翼/失速/翼车干扰/地效、换挡/燃油/电池SOC与热、道路变化。只支持理想全轮总抓地，不等于原C++后驱或混合传动模型。极端工况若需要负轮端力、超出负向抓地或在步内停止，会明确失败，不默默钳制成合理曲线。

该示例没有接入受控 CFD 求解服务。[2026-10-30 的环境记录](evidence/data-checks/three-workbench-20261030/CFD_CURRENT.md)只验证了 OpenFOAM v2606 的帮助入口，当时资源委派和发布条件仍有缺口。DrivAer 二维平均流与原创车体的几何和许可不同，没有映射到这个实验或用于施力。

[历史审计](evidence/data-checks/three-workbench-20261030/AUDIT.md)检查了旧 C++ 六包共 60,012 行记录的时间、单位、牛顿第二定律和轴功率能量代数。换挡断扭矩和较大滑移要结合当时的模型假设解释。该审计没有建立实车精度、独立留出验证或真实 CFD 耦合结论。
