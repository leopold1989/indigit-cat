# GitHub issue 逐项台账

基线：2026-11-16线上可见状态；主线 `4665a319`。19项、14 OPEN / 5 CLOSED。每个编号链接到本次完整正文/时间线快照，原线上链接位于各快照。OPEN不代表没有成果，CLOSED只代表该issue定义的有界任务已关闭。下列建议未写回GitHub。

## 已关闭的5项

| Issue | 已完成范围与证据 | 不应继承的结论 / 后继 |
|---|---|---|
| [#14](https://github.com/leopold1989/indigit-cat/issues/14) 八文件格式 | PR32已合并；限定八文件整理和25项相关测试有回执 | 不等于所有历史格式问题或科学验收已通过；后续全仓格式在#29/PR38处理 |
| [#25](https://github.com/leopold1989/indigit-cat/issues/25) REQ-038核对 | PR33合并；覆盖清单、陈旧行修正、后继独立QA已记录 | 关闭的是需求核对任务，不是完成所有REQ-038产品能力；旧正文“待审”属历史状态 |
| [#26](https://github.com/leopold1989/indigit-cat/issues/26) DES-062独立oracle | PR34合并；O1–O4/F1–F3有界设计oracle与复审 | 不能继承为整个产品的原子性/科学证明；产品F3场景与设计oracle需明确映射 |
| [#27](https://github.com/leopold1989/indigit-cat/issues/27) A5根因调查 | PR35合并；解释两个命名反例，外倾过零拆步诊断由14/53至30/53干净列 | 全向量收敛仍NOT_ESTABLISHED；后继#41承接产品CLI复验；不重开已完成的调查来代替后继 |
| [#28](https://github.com/leopold1989/indigit-cat/issues/28) 气动M1设计 | PR36合并；DES-036接口、来源约束和质量计划已交付 | S_C/迭代判据仍待批准，真实CFD NOT_RUN，完整Task17未完成；#42承接产品消费 |

## 开放的14项

| Issue | 当前进度 | 真实阻塞 / 建议下一步 |
|---|---|---|
| [#22](https://github.com/leopold1989/indigit-cat/issues/22) Linux Workbench npm检查 | 历史a7e4f38、Python3.12.6回执：478项=471 PASS＋7 SKIP，reference检查20/20，退出0 | 有关闭候选证据；先对齐issue原范围、提交与跳过项，不能把历史全绿转授当前候选 |
| [#23](https://github.com/leopold1989/indigit-cat/issues/23) fast/long分层 | 历史a7e4f38：379项=372 fast＋7 long，全部通过；fast约71秒、最长long约7133秒 | 分层已有实绩；明确当前机器/版本及超时处置。后继Mac 5 PASS/2 TIMEOUT与此前Linux全绿不是同一实验 |
| [#24](https://github.com/leopold1989/indigit-cat/issues/24) 状态入口同步 | 主线CURRENT_STATUS/README已有后继更新，但历史入口、路由、集成回执仍非一个时点 | 链接#25–28关闭、最新集成、4个Draft与真实阻塞；保持历史原件，不批量把旧失败改成成功 |
| [#29](https://github.com/leopold1989/indigit-cat/issues/29) Linux/Mac参考执行与Task34 | PR37/38已合并，环境定义、格式与fast有证据；后继集成记录long为5 PASS/2 TIMEOUT | 尚有长测超时、性能/运行分发等未完成范围；不能只因格式PR合并关闭总任务 |
| [#31](https://github.com/leopold1989/indigit-cat/issues/31) Mac历史CFD资料定位 | 只读盘点评论；找到部分Loughborough资料，未定位完整105文件MeanResults及Ahmed/DrivAerML run1目标原件 | 搜索阴性受当时范围限制；迁移包/index有恢复线索但尚不证明REQ-033同身份原件；不把“未找到”写成永久丢失 |
| [#39](https://github.com/leopold1989/indigit-cat/issues/39) CLI电池/热联合入口 | [PR49](https://github.com/leopold1989/indigit-cat/pull/49) Draft；交付自报四组合39/39测试、64 accepted/1 reject、SOC/T变化、replay退出0 | 待独立审查、批准合并。`ev-assumed`仍机械/ICE图路径，不据名字宣称完整EV；合并后才进入#40 |
| [#40](https://github.com/leopold1989/indigit-cat/issues/40) 独立产品链复验 | 没有执行回执；依赖#39批准合并 | 换独立执行者，固定版本/输入，覆盖CLI、study、replay、拒步、晚发失败原子性；不得用#39作者自测替代 |
| [#41](https://github.com/leopold1989/indigit-cat/issues/41) 产品CLI全向量A5 | 后继数值任务；尚无执行回执 | 等#39/#40；继承#27诊断并记录冻结比较与严格诊断的不同结论；不得改门槛凑收敛 |
| [#42](https://github.com/leopold1989/indigit-cat/issues/42) 阶段气动和CLI消费 | 后继实现任务；尚无执行回执 | 继承#28并等#39/#40；工程fixture与真实CFD准入分开；共享端口写入需与#43串行 |
| [#43](https://github.com/leopold1989/indigit-cat/issues/43) 受限再生 | 尚无执行回执 | 等#39/#40，明确SOC/T/效率/功率边界、无回灌等拒绝条件；与#41/#42协调固定版本和文件写锁 |
| [#44](https://github.com/leopold1989/indigit-cat/issues/44) 能量边界设计 | [PR48](https://github.com/leopold1989/indigit-cat/pull/48) Draft；四类边界、DC重复记账风险、缺失热源和oracle已交付；63项测试为作者回执 | 需独立审查；确认内部交换/外部功和库存所有权。风险不是已经证实的能量重复施加；全化学能闭合不能宣称 |
| [#45](https://github.com/leopold1989/indigit-cat/issues/45) 参数来源矩阵 | [PR47](https://github.com/leopold1989/indigit-cat/pull/47) Draft；10模块来源/缺口矩阵；97项是CTest列举，标注NOT_RUN | 需独立审查，转成数据获取/可识别性决策；不能把矩阵条目数、测试名数视为标定完成 |
| [#46](https://github.com/leopold1989/indigit-cat/issues/46) 七项求解器总跟踪 | 已列依赖和并行限制，跟踪#39–45；并非额外实现量 | 根据子项状态更新；不把父/子issue重复计入完成比例。页面assignedActors为空，评论认领不等于GitHub正式指派 |
| [#50](https://github.com/leopold1989/indigit-cat/issues/50) 实车数据准入 | [PR51](https://github.com/leopold1989/indigit-cat/pull/51) Draft；完成质量/ABC转录与SI换算卡，但G-LONG仍blocked | 背景“工作簿没读过”与EVD-014相反；继承旧研究，补crosswalk/2024字段定义/独立holdout；`regulatory_test`与五枚举合同冲突待裁决 |

## PR交付与集成边界

| PR | 状态 | 固定head | 可以确认的含义 |
|---|---|---|---|
| [#47](https://github.com/leopold1989/indigit-cat/pull/47) / #45 | DRAFT | `8c54e6070a5b5ed6232d0a44cd9716b9fa97bb67` | 参数矩阵已交付，不等于独立复核或参数已补齐 |
| [#48](https://github.com/leopold1989/indigit-cat/pull/48) / #44 | DRAFT | `6f454c53c8aeb72b80c0a4d9a6d5e5e667f8daff` | 能量设计已交付，不等于产品核算闭合 |
| [#49](https://github.com/leopold1989/indigit-cat/pull/49) / #39 | DRAFT | `a9fee066b64118934bfd9abca0d6e6047cba0401` | 联合入口有实现和作者实测，不属于当前main |
| [#51](https://github.com/leopold1989/indigit-cat/pull/51) / #50 | DRAFT | `03f374597077f469c654f57b5a9cd3e0464a712e` | 细化数据卡和换算，不解除实车验收阻塞 |
| [#52](https://github.com/leopold1989/indigit-cat/pull/52) | MERGED | `6e1ecf36138332895ac6a9ab1789a4fd8b888f7e` | 公开气动包严格检索已进main；22条配置记录中本轮完整可直接准入包0套，不是“没有任何可用研究数据” |

4个Draft的共同基线为 `c192e6ec07e956f601236f6691958c90b2a3360a`，#52合并提交为 `4665a319b7f1d568a4cd339297456aab1428f29f`。集成时须按实际差异和依赖处理，不把同基线误认为互不冲突。

## 工作顺序与冲突

优先复核#39，再做独立#40，随后#41/#42/#43。#44/#45/#50的文档交付可独立审查，但其结论不能抢先改变共享来源枚举或产品能量合同。#41测量期间固定源码和输入；#42/#43对公共端口、CMake、schema及夹具按文件串行交接。#24负责将后继状态链接到入口，#46只汇总，不制造第二套验收。

本台账未认领issue、未发布评论、未关闭任务、未合并PR。关闭建议只依据已归档范围；实际关闭与对外科学声明仍按项目现行授权和证据流程处理。
