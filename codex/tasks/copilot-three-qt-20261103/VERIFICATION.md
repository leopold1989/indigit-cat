# GitHub交接包验证

本次只整理、保存并发布未完成工程的独立分支，不升级产品或科学验收。

- 源码按依赖分为42/27/39文件的三个WIP提交，共108文件；另保留Task8的12文件独立overlay。
- 暂存树经git archive导出到全新目录，在没有本机忽略文件的情况下执行verify_handoff.py：2094/2094全部通过，errors=0；验证了108个当前任务源码文件、12个独立候选文件及交接/证据工件。先前2030项为中间清单结果。历史PAUSE_HANDOFF路径解析成功且哈希匹配。
- 校验工具34个场景通过；真实symlink夹具因WinError1314未执行，junction拒绝测试通过。不申请额外管理员权限。
- 后10项HTTP的427份原始产物逐项对照历史哈希一致；19份另附的旧HTTP请求在发布副本中脱敏，转换和原哈希见evidence-selection.json。
- 排除两份运行数据库、SDK/二进制/缓存及大量重复压力填充数据；本机原件不动。三份无归属误重定向碎片未提交。
- Git diff --check针对源码通过；原始证据按原字节保存，不以格式化改变历史哈希。
- 新机器QA仍需核实Python/Qt DLL/Chrome/omowright路径并形成新context与租约。整项Task8/15/20、F1–F4与科学验收没有因发布通过。

原始计划SHA为2803bdf12e816cc175adef41f41030ddd963a5cb6abffcb3dcf90ef87b776b20。manifest及本报告不自我哈希，由Git提交保证内容身份。干净检出核对见verification-result.json。

初审数据库、旧措辞、缺少终验及本机路径问题已分别通过排除/历史标记/干净导出验证/环境说明处理。复核过程中读取的是中间文档；最终直接读回VERIFICATION无sourceCompletePackage=false、gitPublished=false或未提交声明。该处状态核对不授予任何产品/科学通过。

## 2026-11-04 同机运行前置补充

新增两份全量矩阵原件、Task15两份运行切片、身份登记与新grant/lease申请。补充后2108/2108文件完整性校验通过；四份复制与本机原件逐字节相同，777行/12域及157行/376义务核对通过。171项原生源码与5个二进制未变；Chrome身份改变，需新运行绑定。申请未签发，lease未获取，没有真实运行。Task15旧phase/clock门及Task20源契约/guest权限仍需解决，科学状态unvalidated。此前2094项干净Git导出结果保留为历史，本次未冒称重新执行该导出。
