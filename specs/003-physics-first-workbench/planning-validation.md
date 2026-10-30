# 任务生成检查记录（2026-10-30）

本记录仅核对本轮需求、方案与任务文档。**产品实施未开始，42项实施任务全部未勾选。** 不继承旧CTest、Qt或科学验证结论。

## 输入与工作区

- 源码基线：`d02a48ed6e78b9b286cb041ec17e1516eaa919c8`；生成前与提交准备时fetch，`HEAD...origin/main`均为`0 0`。
- 本地Spec Kit原指向002数据重建功能，缺少与本需求匹配的plan；创建独立003目录，保留001/002。`.specify/feature.json`是ignored本地上下文，远端接手按 [quickstart](quickstart.md) 显式选择003。
- 原DOCX身份和必要分析已记录到 [research](research.md)，执行任务无需本地Downloads文件。
- `.specify/memory/constitution.md`仍为模板；本轮未修改。契约采用AGENTS、项目指令、环境清单和冻结验收文档。
- 原有未跟踪 `.codex/.gitignore` 与 `car-data/Mean Results/`未编辑、未纳入本次提交。

## 实际文档检查

| 检查 | 结果与范围 |
|---|---|
| setup-tasks | 子进程执行退出0；FEATURE_DIR为003绝对路径；读取实际任务模板，返回research/data-model/contracts/quickstart |
| check-prerequisites | `-Json -RequireSpec -RequireTasks -IncludeTasks`退出0，包含tasks.md |
| 扩展hooks | 生成前与生成后均检查`.specify/extensions.yml`，文件不存在，无hook需要派发 |
| 清单格式 | Python标准库核对T001—T042连续且唯一，均为未勾选格式；故事任务均带US标签并有文件路径 |
| 任务分布 | Setup 3、Foundation 3、US1 14、US2 10、US3 8、集成4；合计42，12项可在满足依赖的同波次并行 |
| 路径与链接 | 本功能Markdown本地链接存在；代码/文档路径核对中，仅明确拟新增文件允许不存在；已修正不存在的架构角色路径 |
| 数据合同 | C-TIME/C-VALUE/C-HISTORY/C-PHASE/C-IMPORT/C-SOURCE六条约束在任务描述中原文出现；额外写明availability、缺测/回退与来源限制 |
| 测试入口 | 按CMake定义核对CLI重算、记录、悬架、桥/卡片、GL/压力/DPI入口；cost_trial为可执行选择器；两个presentation测试和flow.qt_import_lifecycle明确为未来新增 |
| 依赖与证据 | P1→P2→P3，性能修复前采基线；已有仍适用的长测证据可复用，相关源码/输入变化再测；共享文件和重负载输出串行 |

验证脚本为本轮临时标准库检查，没有新增工程依赖。首次约束匹配脚本因PowerShell管道内Unicode正则处理不当失败；改用ASCII源码及Unicode转义后六条全部匹配，未改任务内容迎合错误检查。初次直接运行未签名PowerShell脚本也失败，后续仅对子进程指定ExecutionPolicy Bypass后成功，未改变用户/机器策略。旧002缺plan的失败已通过选择正确的新功能解决，未覆盖旧文档。

## 同家族文档审阅

`review_workbench_task_plan`，requirements-analyst / GPT-6.1 Sol high，只读核对任务可执行性、文件/CTest入口、单位/时间/来源、并行与冻结门。修订上述基线时序、重复长测与角色路径后，未发现新增阻塞问题。

该审阅与设计同属GPT家族，**不是独立科学把关**，不替代T041，也不创建已通过的REV/EVD结论。

## 未执行与交付边界

本次没有修改C++、QML、CMake或测试源码，没有构建、运行CTest、启动Qt或测量性能。三项悬架此前超时仍是待执行的首阶段缺口；G1—G4均未由本次文档检查关闭。

本轮只提交本目录的规划文档及`docs/README.md`导航。软件实现、构建测量、独立代码/物理把关与科学证据环节留给实施流水线，不能因计划已经推送而视为完成。
