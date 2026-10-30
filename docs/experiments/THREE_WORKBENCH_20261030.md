# REQ-059 执行记录：Three.js 统一工作台

最终源码身份、交付入口、工程测试、长程误拒修复、物理因素优先级及浏览器中断范围见 [最终交付记录](THREE_WORKBENCH_FINAL_20261030.md)。以下保留隔离、旧数据审计和CFD探测原记录。

日期以 UTC 2026-10-30 计；本机本地日期可为2026-10-31。本记录只描述实际执行，不关闭历史003、整车标定、CFD或独立科学门。

## 身份与隔离

- 原仓库 `D:/数字汽车`：当前工作分支 `feat/wind-tunnel-cinematic-smoke`、HEAD `72baa10`，存在用户 `.specify` 修改和未跟踪资料/构建；未覆盖、清理或切换它。
- `git ls-remote origin refs/heads/main` 实测：`eed2418d8a396fa729db9eabeb44042a884dc582`。
- 本次独立clone不使用hardlink；任务路径 `vehicle-three-workbench`，分支 `feat/three-workbench-20261030`，源基线 `44861caaf3492e468b76c4cf0a0d36ff7c9af490`（上一未推送NoBrush修复与教学记录）。不推main、不公开部署。
- 原repo的Git读取在普通沙箱报Permission denied；正规只读升级后成功。新clone首次检出旧`.omo`长路径报Filename too long；仅对此clone设 `core.longpaths=true`，恢复该clone缺失的历史`.omo`文件，再核实`git status --short`为空。未改全局Git配置或原仓库。
- 本clone提交身份为 `Codex Agent <codex@openai.com>`，局部配置。需求/环境登记提交 `82c0fb1`。

## 本次模型调用与范围

原生代理调用明确传 `model=gpt-6-astra`、`reasoning_effort=ultra`，工具接受了生产审计、CFD能力核查和主要实现调用。没有暴露独立运行时有效档位遥测，因此这证明的是已接受的请求配置，不冒称独立测量得到实际effort。用户新要求仅覆盖本任务的框架迁移和模型选择；未改长期MODEL_ROUTING，GLM及外部模型服务未调用。

本次同GPT家族开发检查不关闭AGENTS的跨家族把关；始终保留“未经独立复核/未校准”。REQ-059承接用户的新技术/通用车体要求，原003的Qt验收历史保持原状。

## 执行中的证据位置

原始日志和数据放在本任务上级目录（不提交大CSV/构建）：`audit-evidence/` 为旧数据复核，`cfd-evidence/` 为当前工具链及数据探测。后续代码构建、单元/数值检查和实际浏览器QA将按完成结果追加。

已重新读取 Node.js `v24.20.0`、npm `10.9.2`、Python `3.12.6`。Three.js/TypeScript依赖在ENVIRONMENT中先登记，安装与集成结果随后记录。

## 旧双车曲线重新核查

生产审计重新读取六个历史包，各A/B 5001点，共60012行，逐行检查文件/manifest摘要、配置与时间身份、单位、阻力、牛顿第二定律、轴端功率和能量。此次没有发现上述代数关系失败；这不等于车辆模型已校准。

5s末，A/B速度差为0.0666922663m/s（约0.240092km/h）、距离差0.0775756453m。旧NoBrush绘图修复后的CSV与CLI基线逐字一致，因此旧填色错误和物理曲线的拐点是两件事。旧扩展模型2.290s进入二挡断扭，2.469s恢复；2.327–2.469s车速确有下降。后轮滑移峰值约1.2073，约6.48m/s时发动机达到5800RPM而换挡，这暴露默认未标定滑移/动力链行为的局限，不能用“公式通过”宣称符合实车。

再次使用原CLI（未修改C++、未声称新构建，SHA256 `43affb5b4c70b053873aedc29a3c28eeec213154b89a203b07e9c05df0969101`）扩展到30s/1ms。配对报告先因64MiB完整日志预算明确拒绝（exit2，未创建输出），失败日志保留。改用已有单车CLI分别运行相同共同配置的A/B各30001点，未修改物理时长/步长或绕过配对容量限制；这两个文件不是配对原子事务。两次退出0，独立对齐审计通过。

30s末：A=51.385640398m/s、B=46.885296179m/s，差4.500344219m/s（16.201239km/h），距离差42.159135m。CdA影响在高速扩大；换挡时间也会改变，不能要求任意时间的加速度差单调。新工作台采用明确不同的低阶模型身份，不把它与旧扩展结果混为同一条数值基线。

## 本机CFD当前状态

正规升级的只读探测确认：WSL 3.0.1.0，唯一发行版Ubuntu-24.04/WSL2；OpenCFD v2606实际包 `2606.0~rc2-1`，API2606/patch0/build `_481094f-20260618`。五个程序help实跑退出0，版本与二进制SHA留在 `cfd-evidence/`。

现有受控运行器probe退出3/blocked：UID1000对cgroup没有可写CPU/内存委派；配置提案还缺运行、存储、终止及持久化证明。本轮未改系统配置、未绕护栏运行求解，故不能称已接入真实汽车CFD。

现有DrivAer二维实测平均流四原件SHA匹配，既有JS校验/采样/示踪实跑成功；这是另一车体几何的二维参考，不能推成通用车体整车Cd/Cl或三维CFD。现有六分量导入器仅支持窄三维稳态ASCII合同，官方cavity是二维瞬态，二者不能直接拼接为已完成链路。旧v1912三维运行属于另一机器，亦不能作为本机本次验收。

可随干净checkout阅读的轻量证据已选择归档：

- [旧数据审计与物理因素/闭式基准](../evidence/data-checks/three-workbench-20261030/AUDIT.md)，包括可复制命令、公式依据与适用限制。
- [标准库审计脚本](../evidence/data-checks/three-workbench-20261030/audit_historical.py)，输入原件目录，拒绝覆盖输出；历史原件本身不随checkout分发。
- [30秒单车执行方法/身份](../evidence/data-checks/three-workbench-20261030/extended-30s-method.json)；[最新历史审计结果](../evidence/data-checks/three-workbench-20261030/historical-rerunnable-audit-v2.json)与[30秒审计结果](../evidence/data-checks/three-workbench-20261030/extended-30s-audit-v2.json)。
- [本机CFD能力、断点与原始来源](../evidence/data-checks/three-workbench-20261030/CFD_CURRENT.md)。工具存在、帮助执行、离线字段读取、受控求解和科学准入分开记录。
