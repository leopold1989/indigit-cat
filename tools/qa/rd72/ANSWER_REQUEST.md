# RD72 单工况离线断言请求（C13）

从已存在、完整且通过既有读取器校验的研究中，提取一个工况的最小证据。
本入口不调用模型或求解器，不联网、不派生进程，也不写研究。仅使用 Python
3.12.6 标准库；在此源码根目录运行：

```powershell
C:/Python312/python.exe -B -m tools.qa.rd72_answer_request --study STUDY_DIR --scenario-id v60_rr10
```

成功时 stdout 为一行 `rd72-answer-request-1` JSON，stderr 为空。
键排序固定、ASCII 转义、禁 NaN/Inf，包含换行至多 16384 字节；受限输出编码也能读取。
传入的工况 ID 必须是 1–64 个 ASCII 字母、数字、下划线或连字符。
输出不含宿主路径、输入自由注释、其他工况、预填的节省量、胜者或模型评分。
错误正文仅含固定分类，不转述底层输入或异常。

请求绑定 `study_identity`、当前重建索引的 `index_sha256`、执行原件 SHA-256，
以及 `baseline`、`lighter`、`lower_drag` 三角色各自的 case ID、CSV/manifest
原始字节 SHA-256、记录状态、指标可用状态和第零数据行。使用现有
`road_load_brief._checked_inputs` 读取链，保留定义、计划、执行、原生记录、
replay 账本和收据关联校验；这些读取不会重放。若存在 `indexes/`，还通过既有
有界本地读取函数核验每份封存索引与当前记录的字节及文件名哈希一致。
不要求用户封存或新建索引；已保存但损坏或过期的索引会拒绝。

`index_numerical_reproduction` 是静态索引状态。它不会因历史 replay 收据而升级。
`scientific_validation` 始终为 `unvalidated`。成功只表示此请求可用于工程断言核对，
不是实车验证、模型推理成绩或科学验收。

## 只填写三处

复制 `answer_template` 对象，仅替换三个 `value: null`：两项 `saving_W` 和一项
`preferred`。保留 schema、两项身份、断言类型、candidate ID 和 scenario ID。
未填写模板是有意无效的；现有 checker 拒绝 `null`，退出 2，不会将其当成零或未知正确答案。

1. 各角色的阻力功率为 `-(rolling_x_N + aero_x_N) * speed_mps`，单位 W。
   请求的 `power_W` 已是既有读取器按此口径检查的计算结果。
2. 每个候选的 `saving_W = baseline.power_W - candidate.power_W`。
3. 比较两项**未舍入**节省量；较大者填 `lighter` 或 `lower_drag`，完全相等填 `tie`。

请求使用与既有读取器相同的 IEEE-754 binary64，最近偶数舍入及上述运算顺序。
接收端可将 JSON 数值解析为 Python float，直接相减，以 `json.dumps` 输出数字，
保留其可往返十进制表示。不要把每个输入先按十进制定点相加再期望精确模式相同。
checker 精确模式比较 brief 写出的十进制数字；其严格十进制输入校验不被本入口替换。
如要显示舍入，可给瓦数断言显式增加现有 `display_decimals`（整数 0–12），
填入 checker 在证据值上使用 `ROUND_HALF_EVEN` 后的准确显示数字。
选择方案仍须比较未舍入量；不得用显示舍入构造平局。

```powershell
C:/Python312/python.exe -B -m tools.qa.rd72_answer_check --study STUDY_DIR --answer @filled-answer.json
```

原 checker：全部 supported 为 0；contradicted/insufficient 为 1；输入/身份错误为 2。
本入口没有第二套评分器，也不依赖 18 题题库。请求中的 ID/哈希是可核对的内容身份，
不属于密码学签名。checker 可拒绝身份篡改、错瓦数或不符其工况的选择；它不会证明
接收者没有另行获取整份研究、改成另一道有效工况，或提交另一份正确答案。
返回 supported 也不证明运行过任何模型。

## 适用边界与未知项

仅 legacy、正初速、平路、无风、零油门/制动；原生第零行 `time_s = 0`，
`speed_mps` 对应 CSV 的 `speed_x_m_s`，力字段对应同名原生列。
世界坐标 +X 向前，滚阻和气阻为非正 N，阻力功率为非负 W。
候选必须与同工况基准分别只差较低质量或较低阻力面积，并有声明的比较组。
W 是初始机械阻力功率，不是 J、燃油消耗或电池功率。

方案建议由接收者根据上述三角色原始样本计算并填写；生产端不提供建议来源或模型分数。
单个工况的初始样本不能证明实车性能、制造可行性、燃油/SOC/续航或跨工况反转。
这些建议及适用证据目前缺失，必须保持未知。

## 拒绝与输出故障

所有拒绝均 stdout 为空；stderr 为固定 JSON：
`{"schema":"rd72-answer-request-1","status":"rejected","error":{"classification":"..."}}`。
按退出码检查后才消费 stdout；输出 I/O 失败时丢弃任何前缀。

| 退出码 | classification | 含义 |
|---:|---|---|
| 0 | 无 | 单工况请求 ready，模板仍需填写 |
| 1 | `output_io` | stdout/stderr 写入或编码失败；stderr 本身失败可能无诊断 |
| 2 | `invalid_arguments` / `invalid_scenario_id` | 参数或 ID 格式拒绝 |
| 2 | `invalid_evidence` | 输入不可读、损坏、身份/索引/执行/记录/replay 关联校验失败 |
| 2 | `output_budget` | 请求在写入前超过上限 |
| 3 | `unknown_scenario` | 有效格式的 ID 不在研究内 |
| 4 | `missing_role` / `incomplete_execution` / `incomplete_record` / `incomplete_study` | 缺角色或不完整 |
| 5 | `inapplicable_initial_sample` / `incomparable_roles` | 初始样本域外（包括非零坡度）或无可比对照 |

读取器先做研究资格校验；同一输入同时有损坏与缺件时，可能先返回 2。
错误分类不承诺泄露哪一个文件或输入值。`--help` 是 argparse 的帮助文本，退出 0。

## 验证入口

```powershell
C:/Python312/python.exe -B -m unittest tests.design_study.test_rd72_answer_request tests.design_study.test_rd72_answer_check -v
```

合成测试通过 mock 进程创建研究，不调用原生 solver。显式设置
`RD72_REQUEST_REAL_STUDY` 为 #117 只读研究，可执行四个真实 CLI 请求，并仅依靠请求
计算三处填写，交原 checker 核对 12 条断言；不设置时该项明确 skip。
`RD72_REQUEST_EVIDENCE` 可指定测试端独占输出目录保留子进程命令、退出码和双流原件。
这些环境变量仅由测试使用。原件前后 hash/目录清单比较保证测试期间未变；不替代并发
恶意写入隔离。跨家族独立复核、科学证据和实测验证另行记录。
