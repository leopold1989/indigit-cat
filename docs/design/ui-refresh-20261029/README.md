# Qt 原生验证证据

见 [交付记录](../UI-REFRESH-2026-10-29.md) 和 [散列清单](manifest.json)。PNG 是实际运行原件的逐字节副本，没有修图。二进制 SHA 与各自来源在清单中对应。

- `overview-100.png`、`configuration-125.png`：最终二进制的概览与完整配置导航。
- `turbine-forward.png`、`turbine.json`、`turbine-native-start.json`：最终二进制的设备展示、十帧检查和进程身份。
- `paired-760x640.png`、`paired-layout.json`：最终二进制小窗口回归；字号不变，视口比例检查通过。
- `studio-920x650-teaching.png`、`studio-qa.json`：最终二进制教学大字与造型工作台报告。
- `final-focused-ctest.log`：最终 10/10 定向检查原始输出。
- `package-native-process.json`：取消 SDK 搜索路径后包内应用原生检查退出 0；功能摘要和加载轨迹摘录见 manifest。
- `integrated-first-ctest.log`：首次集成 18 通过、2 失败、1 跳过的原始输出。双方案失败随后修复，150% 全尺寸限制仍保留。
- `wind-tunnel-overview-initial-integration.png`：首次集成的实际全窗口截图，较早二进制身份已单列，不冒充最终二进制。

完整卡片报告与插件跟踪日志保留在本机 build 目录；manifest 中的摘要含原件路径和 SHA，明确标记为 excerpt。这里的软件证据不构成科学验收或跨家族独立复核。
