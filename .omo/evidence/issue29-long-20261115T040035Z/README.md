# #29 本轮 macOS long 验证

测试源码：e31c22d8b5375b0972279c73999f667b195ee36f（PR38，未合并）。
本轮只执行现有七项 long；不改源码、断言、容差、超时、标签、Actions 或冻结门槛。

identity.json 记录运行前 SHA、实际二进制哈希和每项超时；registered-tests.json 是本轮 CTest 注册，不代表通过。
preflight-build.log 为本轮增量构建回执。command.txt 是本轮执行命令；started-utc.txt / finished-utc.txt 是开始/结束时间。
long.log 为完整实时 verbose 日志；long.xml 为最终 JUnit；ctest-exit-code.txt 仅在 CTest 结束后生成；LastTest.log 为结束后复制的本轮 CTest 原件。

CTest 根据既有 COST 安排运行顺序，-j1 串行；不重启或自动重试。超时/失败保留原样，不算通过。
Task13 中间轨迹留在 build-format-macos/Testing/Task13/ctest，不提交大体积轨迹。
结果齐全后另开 Grok/High 会话复核本轮日志、退出码和身份。科学验收始终 EXCLUDED；本次不合并。
