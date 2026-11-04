# 可移交证据索引

下列链接均在本分支内。证据按内容哈希存放，原始路径通过bundle-manifest.json解析；不执行历史记录中的命令、grant或过期context。

| 内容 | 随包文件 |
|---|---|
| 暂停与任务进度 | [RESUME.md](evidence/bc/bcfae65ab1ea4f8ce9bcad979b83c5b0298aa4c466490820ef16ab0f1b7beb64.md) |
| 核心任务状态 | [state.json](evidence/be/be0f69d88a38345991ba3e891c54a4c72a7e667e8c05e7badadb44fa0ae2b665.json) |
| 最新进度 | [CURRENT_PROGRESS.json](evidence/4a/4ab73d3c884c2767386e4d26f11a0c2f763dc13aaf09a076bbb57f6a4a36c7a9.json) |
| 当前Task15检查点 | [state.json](evidence/a9/a90b8fc4e5991fe15170dd2e63d63a05d0ab1befe58f3f1b4d5e783f4457e4cf.json) |
| UI负责人交接 | [PAUSE_HANDOFF.json](evidence/10/10b10b70b9709c81b37916cb198ee9f0fde1782df9de6a2bb743fbc81b7b9440.json) |
| UI应用回执 | [APPLICATION_RECEIPT.json](evidence/32/322bd76713620900b1fc8029f20d46437ac1d296c65202bfbab8db8d037731a4.json) |
| UI源码复核 | [adversarial-verify.json](evidence/a5/a5dd7234f13d6f8abd2f2646555fe873b39113853a1e985bc79ffe6f1bb3ed0b.json) |
| 90项纯检查 | [COMBINED_PURE_READY.json](evidence/ce/cebfbe55c816314c369fb8a68dfc2d1f0509fee62143b0e78a3d7a0624169381.json) |
| UI首个happy执行提案（不可直接运行） | [EXECUTION_PACKET.first-happy.json](evidence/9d/9dd29eb3818809384b2c31c4eeb68b0abb22f38d5c8aac072fa8fc5f70c7db53.json) |
| UI上下文（旧路径与过期授权） | [execution-context.json](evidence/66/662f8416dd0ab530c9d6ab6714a4c0329eb94984ea1dd1413a4a2695f622db94.json) |
| 后10项HTTP最终原件索引 | [FINAL_RUNTIME_HANDOFF.json](evidence/51/512459dbd6e9fc72f002dc2adb5df049d506e0ef1c943bc9fd055f27e2e837e0.json) |
| HTTP独立运行复核 | [FINAL_RUNTIME_VERDICT.json](evidence/f0/f084e8cc5926963b92f30a587782915506d5058ca960cfc4397bf14de5c4d187.json) |
| HTTP427项原件哈希目录 | [RAW_ARTIFACTS_SHA256.json](evidence/21/2152e4546bc44cbc5d67e9b798a791c025478981f3e2b1af66c736c415f17b32.json) |
| HTTP资源清理 | [LEASE_YIELD_READY.json](evidence/ee/eeb7511e2bd24c4e1595eb4565829b19a7efb38f1831f6fe8b2852cd4ad11eaf.json) |
| 先前legacy_flat运行复核 | [FINAL_RUNTIME_VERDICT.json](evidence/be/bed0593723e035239bf1dc5d44c23c8e7df3f9c224d3400549b0907fd097fdae.json) |
| 原生8条命令回执入口 | [LEASE_YIELD_READY.json](evidence/d0/d0394b262a8f3ec0c1a8e82265d1fe61d472793355cbda6d1d81bdfbebfce743.json) |
| Task8最新失败与退出 | [LEASE_YIELD_READY.json](evidence/cf/cfa08e97b18ed89ca6431b2b5a8c70ad85a1e0104c226c12aeb708ba0a59dd4a.json) |
| Task8失败历史 | [implementation-failures.json](evidence/c1/c1116a3e58271e1fbaab705ef115d334a879c42c6214fae7dfaa892aa2d99f2d.json) |
| Task20源码交接 | [CURRENT_SOURCE_HANDOFF.json](evidence/80/80857c3f8af20277d1e28fdf0166feeb00bcd8b9adfb11b0de695148c14cf74b.json) |
| Task20未完成声明 | [DoneClaim.json](evidence/6b/6b6903378eca8e43823ebfebf356a170762bb3010db318b9af9e25354bba0eca.json) |

更多路径：运行 verify_handoff.py --resolve "<历史绝对路径或.omo相对路径>"，返回已校验的随包文件。
19份旧请求中的Bearer认证值已脱敏。见evidence-selection.json；它们是注明转换的副本，不能冒称与历史请求字节完全一致。
源码哈希、纯检查和历史运行通过仅适用于对应候选。本包校验通过不代表当前新机器的物理、浏览器或CFD验收。

## 同机运行前置原件补充

- [全量两矩阵及Task15两切片身份](runtime-prerequisites-20261104/matrix-identities.json)
- [当前Windows工具链登记](runtime-prerequisites-20261104/toolchain.windows.json)
- [新grant/lease申请与阻塞说明](runtime-prerequisites-20261104/README.md)
