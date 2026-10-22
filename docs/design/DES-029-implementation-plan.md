# UI workbench implementation plan

Goal: REQ-034 十轮源码增量并每轮推送。
Architecture: Qt Widgets presentation layer; immutable session snapshots.
Tech Stack: existing C++20 / Qt 6.8.3 / MinGW; no new dependency.
Spec: docs/design/DES-029.md and docs/requirements/REQ-034.md.

## Global Constraints

单一 cpp-implementer；同家族调查仅辅助。原有对象名/自动 QA 保留。科学状态不变。
Ruling: 用户要求减少本地测试，且本工作树无 Qt SDK — 原生 RED/GREEN 与全套测试交构建机，源码提交不写成通过运行验收 — 代价是构建/运行缺陷可能延迟发现。
每轮先补对应行为测试或原生 QA 场景，再实现，执行 git diff --check（Expected: exit 0），提交并 push 新分支（Expected: 远程 ref 等于 HEAD）。不调用 task-done 伪造原生测试完成；progress 记录 source-pushed / native-pending。

## Review Focus

检查 Ready/Paused/Running/Failed/Completed 与 queued/in-flight 边界；dynamic session 不读演示草稿；恢复信号顺序；隐藏参数值不丢失；QObject 所有权；快捷键不误运行；视图更改不改配置或压力身份；图表去重/上限；小窗/DPI；原 QA 索引耦合；无未运行的通过声明。

### Task 1: 工作区导航

Files: src/desktop.cpp.
Interfaces: 配置/视图/结果/证据四页；保留原 QA 的对象名与详情入口；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: existing desktop.ui_layout / inspection QA on builder，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 01；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 2: 公共控件与可访问主题

Files: src/desktop_workbench.hpp, src/desktop_theme.hpp, tests/desktop_workbench_tests.cpp, CMakeLists.txt.
Interfaces: 共享文字块/表单语义、原生焦点、数值编辑与主题；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: desktop.workbench controls，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 02；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 3: 参数检索

Files: src/desktop_workbench.hpp, src/desktop.cpp, tests/desktop_workbench_tests.cpp.
Interfaces: 按标签/单位搜索，清空恢复，不修改值或模型适用性；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: desktop.workbench search，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 03；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 4: 草稿与已应用配置

Files: src/desktop_workbench.hpp, src/desktop.cpp, tests/desktop_workbench_tests.cpp.
Interfaces: UI 值快照、修改计数、恢复已应用值；动态导入不混用；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: desktop.workbench draft，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 04；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 5: 实验生命周期

Files: src/desktop_workbench.hpp, src/desktop.cpp, tests/desktop_workbench_tests.cpp.
Interfaces: Start/Step Ready 一致应用；稳定边界禁用；可见状态/原因；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: desktop.workbench actions / native lifecycle QA，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 05；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 6: 显示检查快捷入口

Files: src/desktop.cpp.
Interfaces: 表面/结构/功率显示预设与停止环绕，保留求解/压力身份；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: native workbench QA display invariance，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 06；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 7: 曲线阅读

Files: src/desktop.cpp.
Interfaces: 5/10/20 s 显示窗、车速/温度显隐、非纯颜色线型/短图例；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: native workbench QA plot controls，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 07；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 8: 证据与能力说明

Files: src/desktop.cpp.
Interfaces: 明确支持/缺失/只读；复制冻结来源；比较/报告入口分组；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: native workbench QA copy/capabilities，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 08；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 9: 键盘与紧凑操作区

Files: src/desktop_workbench.hpp, src/desktop.cpp, tests/desktop_workbench_tests.cpp.
Interfaces: Ctrl+1..4 切页、Ctrl+F 参数检索、响应式动作区；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: desktop.workbench action layout / native DPI QA，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 09；push 并核对 SHA。Expected: 远程等于本轮 HEAD。

### Task 10: 原生 QA 与构建机交接

Files: src/desktop.cpp, CMakeLists.txt, tests/desktop_workbench_test.cmake, tools/design-review/ui-workbench-20261023.md.
Interfaces: 增加实际交互 QA、CTest 注册、可复现构建/验收清单；遵守 Global Constraints。
1. 在对应 Qt 测试/QA 定义可观察行为；本地原生执行 NOT-RUN。
2. 实现并自查实际调用链，不修改物理接口。
3. 本地 git diff --check；Expected: exit 0。构建机验收: script parse/diff locally; all Qt cases on builder，Expected: 行为断言通过，无旧图/旧二进制替代。
4. Commit: ui(workbench): round 10；push 并核对 SHA。Expected: 远程等于本轮 HEAD。


