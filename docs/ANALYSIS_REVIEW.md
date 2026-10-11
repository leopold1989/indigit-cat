# 外部架构分析报告评审归档（ANALYSIS_REVIEW）

- 评审对象：`architecture_analysis_report.md`（外部生成，位于用户 Downloads，
  未入库；本文件为对它的评审结论与采纳记录）。
- 评审日期：2026-10-11。
- 评审方式：逐条与 `docs/ARCHITECTURE.md`、`docs/PRD.md` 原文核对。

## 1. 总体结论

报告引用准确、技术判断基本正确；两处建议有价值并已采纳（见 §4），
三处把"候选技术"表述为"已选技术"，并遗漏若干仓库特有风险。
"完全可行"的结论偏乐观——真正的可行性验证点是 M0 待证伪项（Qt/VTK 快照
显示、Chrono Windows 构建、OpenFOAM WSL2 通路），报告将其表述为风险提示
而非未验证项。

## 2. 与原文核对一致的引用

| 报告论断 | 原文出处 | 核对结果 |
|---|---|---|
| "不承诺 Chrono 默认车辆模型即符合 PRD" | ARCHITECTURE §2.2 表 | 逐字准确 |
| SI 单位制、右手系 Z 向上、四元数 `[w,x,y,z]`、力矩参考点公式 | ARCHITECTURE §4.2 | 准确 |
| 五类参数来源 + 官方规格 ≠ 完成整车验证 | PRD §5.1.1 | 准确 |
| HDF5 单写线程、有界队列、背压/显式失败 | ARCHITECTURE §2.2/§8 | 准确（设计已覆盖） |
| 拒绝步不重复扣燃油/电量、可回滚状态管理 | ARCHITECTURE §5.2 | 准确 |

## 3. 表述问题与遗漏

### 3.1 候选 ≠ 已选（需更正的表述）

1. **vcpkg**：目标路线为"vcpkg manifest + 固定 baseline"，但原文明确
   "尚无 vcpkg baseline"，测试暂用标准库自包含运行器（ARCHITECTURE §2.2）。
2. **Qt 6 + VTK**：是"推荐候选，M0 验证后冻结，失败退回 Qt + 自定义
   OpenGL"；已落地的 M0 原型用的是 Qt 6.8.3 + 自定义 OpenGL（PRD §1.1）。
3. **Project Chrono / OpenFOAM**：均为候选且尚未接入；Eigen、GoogleTest、
   VTK、Chrono、HDF5、OpenFOAM 均未引入（ARCHITECTURE §2.2）。

### 3.2 报告遗漏的高价值事实

- **构建陷阱**：`build.ps1` 以 `V:` ASCII 盘符映射 + `GCC_EXEC_PREFIX`
  规避 MinGW 对中文路径的链接问题（ARCHITECTURE §11.1）——仓库最特殊的
  operational gotcha，任何环境/CI 分析都应包含。
- **OpenFOAM 仅经 WSL2/Linux 执行**，Windows 原生不可用；CFD 只产
  AeroMap，物理步内禁止执行 CFD（ARCHITECTURE §7）。
- **许可审查未完成**：Qt/VTK/Chrono/HDF5 许可证需核查（Chrono BSD-3、
  OpenFOAM GPL 需注意分发）（ARCHITECTURE §2.2）。
- **M0 现状差距**：当前原型为 1-DOF 纯 C++ + CSV 直写；HDF5、后台存储
  队列、回放、哈希与恢复待实现（ARCHITECTURE §11.1）。
- **参数现状**：全部 `assumed`（PRD §1.1）；`car-data/argonne-d3/` 已存档
  Tesla Model 3 D3 `measured` 整备质量 1847 kg，可作首批实测参数。

### 3.3 建议裁定

| 报告建议 | 裁定 | 采纳位置 |
|---|---|---|
| 1. 跨模式（降阶↔高保真）一致性基准 | **采纳**——真增量 | ARCHITECTURE §6.2 新增基准要求；PRD §7.1 新增"跨模式一致性"验收行 |
| 2. 拒绝步状态回滚（SOC/热状态） | **不单独修订**——ARCHITECTURE §5.2:134/137 已覆盖"接受步提交/可回滚状态管理"，属重申 | 无 |
| 3. AeroMap 查表轴维度局限（俯仰/侧倾） | **采纳**——文档此前仅推荐车速/侧偏角/离地高度三轴 | ARCHITECTURE §6.3 新增大姿态工况处理要求；PRD §5.5 新增姿态轴扩展条目 |

## 4. 采纳后的修订记录（本次）

- `ARCHITECTURE.md` §6.2：新增跨模式一致性基准定义（对照场景、趋势一致性
  比对、背离记录为缺陷、结果随实验包存档）。
- `ARCHITECTURE.md` §6.3：新增映射轴最低要求与大姿态工况（制动俯仰/过弯
  侧倾）的有效域处理规则。
- `PRD.md` §5.5：新增姿态轴扩展（俯仰、侧倾）条目。
- `PRD.md` §7.1：验收矩阵新增"跨模式一致性"行。
