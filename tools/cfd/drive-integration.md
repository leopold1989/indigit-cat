# EVD032-INTEGRATION-01：DrivAer 本地实测基准接入

关联 REQ-031、REQ-032 与证据负责人交接 EVD-032。用户于2026-10-24明确要求接入已核验的Drive资料。
本次串行实现者独占 `src/desktop.cpp`、`tools/cfd/drivaer_review.py`、本说明和新增专项测试；不写已有证据卡、不修改科学门槛。

## 可运行范围与验收

- 通过已有固定原件适配器接收三份Force CSV和FASTBACK Y=0平均流场DAT；任何字节不匹配明确拒绝。
- 生成三份严格来源资料包、一个保留掩码的二维流场包、原有烟流查看器及本地索引。
- Qt证据页提供“DrivAer 实测基准 · 独立查看”；从仓库根目录启动Qt后打开标准位置的已完成资料页，缺失/打开失败明确诊断。
- 科学状态保持unvalidated/map_eligible=false，原参数与求解不变；数据/派生报告仅留ignored的external-cfd，不进入Git/发行包。
- 已有目录不覆盖；失败可能保留本次新建的部分目录（含index.html/COMPLETE.tmp），但根COMPLETE只在完整写入并读回后原子发布。无根COMPLETE不得当作就绪；检查诊断后选择新输出目录。
- 残余限制：Qt 入口只检查 index.html 与根 COMPLETE 是否存在，不校验 COMPLETE 首行是否等于 index.html 的实算哈希，也不认证任意本地篡改。资料目录按本地可信文件管理；伪造/陈旧 COMPLETE 的防护不在本工具范围。生成器自身失败路径不会发布根 COMPLETE。

## 已核验本地输入

Drive镜像不是原始出版者，下载后必须仍通过工程冻结的SHA256。2026-10-24本机通过连接器取得：

| 文件 | bytes | SHA256 |
|---|---:|---|
| ESTATEBACK_Force.csv | 1423 | 1b0fa036f1eaaa242873fbc68ae907654a99c82e0286017999f99da4cfbad8ec |
| FASTBACK_Force.csv | 1417 | 0829a906e1dc3efe5b7b1b806f16d226113e17829954af90c6cc13167a4de87a |
| NOTCHBACK_Force.csv | 1417 | d01becd6ea95e52ff4195358384221e11846ddfcad206cd3d8628fdcee645ff1 |
| FASTBACK_Y=0_FlowField_Mean.dat | 8605768 | 25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc |

将四份文件放在 `external-cfd/drivaer/raw/` 后，从仓库根目录使用已核实Python3.12.6：

```powershell
.\tools\.venv\Scripts\python.exe -m tools.cfd.drivaer_review --input-dir external-cfd/drivaer/raw --output-dir external-cfd/drivaer/review
.\tools\.venv\Scripts\python.exe -m unittest discover -s tools/cfd/tests -p test_drivaer_review.py -v
```

CLI退出0仅表示本地资料生成；错误退出2。它不联网、不安装依赖、不修改原件；既有输出拒绝。
标准Qt入口为 `external-cfd/drivaer/review/index.html`。临时验证用其他输出目录时可直接在浏览器打开，Qt按钮仍只访问标准位置。

## 不能扩大的解释

Varney/Passmore/Wittmeier/Kuthada，Loughborough University，DOI 10.17028/rd.lboro.12881213.v1，原文件24605960，CC-BY-NC-4.0。
仅DrivAer 25%缩比、固定地面、40m/s、零偏航附近Mean资料；不是BMW/Tesla或原创车壳参数。
三份CSV各8行PIV截面，不构成气动地图；保留所有20列，不重算/覆盖出版系数，不转换到车体CG。
中心切面只有u/w二维平均速度；保留-9999掩码，不补v、不合成瞬时湍流。烟丝是平均场数值示踪。
压力Cp测点没有三角拓扑/法向/面积，仍不能进入当前pressure_surface_import。
本机仅接入这4份，其他101份没有被本工具重验；完整ZIP的发布者MD5仍未核验。
FASTSim等被证据卡否决的数据不接入。第三模型禁用；本增量未经独立复核，不关闭科学或发行验收。
