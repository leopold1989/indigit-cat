> **历史归档，不生效（archived / non-effective）。** 以下是 Google Drive v1.0 原文，保留其当时措辞与未经验证的目标，只供追溯，不作为开发、Agent 执行或验收依据。现行适配稿见 [双轨 AI-RAG 方案](../dual-track-ai-rag.md)。正文仅规范化行尾空白。

# 数字汽车项目：风洞试验与行驶模拟双轨 AI-RAG 系统设计方案

- **文档版本**：v1.0 (架构优化与标准落地稿)
- **文档状态**：系统设计与工程落地规范 / 供开发团队与 Agent 执行
- **适用范围**：数字汽车项目中的风洞试验轨（CFD/WT）、行驶模拟轨（Dynamics/NVH/Energy），以及双轨联合评估（Aero-Dynamics Co-simulation）
- **核心原则**：
  1. **大模型定位**：不让 LLM 直接进行数值求解（CFD/DYN），LLM 仅负责意图识别、结构化参数配置、控制流调度、结果归因与反射迭代。
  2. **知识确定性**：以强类型的结构化 JSON Schema、物理约束图谱和标准化模板（Templates）为锚点，消除幻觉。
  3. **质量闭环**：基于“错误定位-日志解析-自适应反射”的三级容错闭环机制，保证自动求解流的连续性。

---

## 目录

1. [总体架构](#一总体架构)
2. [数据来源与知识库设计](#二数据来源与知识库设计)
3. [RAG 与 Agent 联合工作流](#三rag-与-agent-联合工作流)
4. [双轨联合评估机制](#四双轨联合评估机制)
5. [错误定位与自适应反射闭环](#五错误定位与自适应反射闭环)
6. [给设计 Agent 的具体任务清单](#六给设计-agent-的具体任务清单)
7. [验收标准](#七验收标准)

---

## 一、总体架构

本系统采用 **“分层解耦、双轨独立、知识共用、智能体分级编排”** 的分层微服务架构。

### 1.1 总体架构图

```text
                               ┌──────────────────────────┐
                               │  用户交互/工程入口 (UI/API) │
                               └────────────┬─────────────┘
                                            │ (自然语言/CAD/试验数据/JSON)
                               ┌────────────▼─────────────┐
                               │   意图解析与全局调度路由   │
                               └──────┬───────┬───────┬───┘
                                      │       │       │
             ┌────────────────────────┘       │       └────────────────────────┐
             │ (气动指令)                     │ (协同指令)                      │ (动力学指令)
   ┌─────────▼─────────┐            ┌─────────▼─────────┐            ┌─────────▼─────────┐
   │    风洞试验轨      │            │   双轨联合评估轨    │            │    行驶模拟轨      │
   │  (CFD / WindTunnel│            │(Aero-Dynamics Sync│            │(Dynamics/NVH/Energy│
   └─────────┬─────────┘            └─────────┬─────────┘            └─────────┬─────────┘
             │                                │                                │
             └────────────────────────┐       │       ┌────────────────────────┘
                                      ▼       ▼       ▼
                               ┌──────────────────────────┐
                               │      多智能体执行层      │
                               │  - Multi-Agent Engine    │
                               │  - LangGraph / AutoGen   │
                               └────────────┬─────────────┘
                                            │
               ┌────────────────────────────┼────────────────────────────┐
               │                            │                            │
     ┌─────────▼──────────┐       ┌─────────▼──────────┐       ┌─────────▼──────────┐
     │ 结构化 RAG 知识库   │       │   工具/求解器执行层 │       │ 动态反射与校验闭环 │
     │ - 向量库 (Milvus)  │       │ - OpenFOAM / Star  │       │ - PyTest / Schema  │
     │ - 图数据库 (Neo4j) │       │ - CarSim / Simulink│       │ - Log-Parser       │
     │ - 模板库 (Git-based)│       │ - ParaView / Custom│       │ - Self-Correction  │
     └────────────────────┘       └────────────────────┘       └────────────────────┘
```

### 1.2 核心模块职责分工

| 模块名称 | 核心职责 | 技术选型推荐 |
| :--- | :--- | :--- |
| **意图解析与路由层** | 识别工程意图（风洞/行驶/联合），判定工况参数完整度，提取 CAD/Mesh/Config 文件 | LLM + Function Calling / Intent Router |
| **风洞试验轨** | 风洞/CFD 自动化网格划分、边界条件配置、流场求解与气动系数（$C_d, C_l$）后处理 | OpenFOAM / Star-CCM+ / ParaView Scripting |
| **行驶模拟轨** | 车辆动力学配置、路面工况/驾驶循环构建、风阻系数耦合与能耗/操稳计算 | CarSim / IPG Carmaker / Simulink |
| **双轨联合评估轨** | 实现“气动-动力学”数据同步，支持风阻/升力对不同车速下续航、高速稳定性（侧风响应）的动态评估 | Custom Python Co-simulation Wrapper |
| **结构化 RAG 库** | 提供物理强约束、标准工程模板、历史案例、错误 Pattern 库 | Neo4j (知识图谱) + Milvus (向量) + Git (模板) |
| **多智能体执行层** | 负责 Task Planning、Code Generation、Tool Calling 和 Loop Refinement | LangGraph / AutoGen / CrewAI |

---

## 二、数据来源与知识库设计

为确保知识召回的确定性与准确度，系统将数据分为 **结构化数据（JSON/Database）**、**半结构化/非结构化数据（文档/日志）** 与 **物理逻辑图谱** 三大类。

```text
 ┌────────────────────────────────────────────────────────────────────────┐
 │                         结构化 RAG 知识库体系                            │
 ├───────────────────┬───────────────────┬────────────────────────────────┤
 │   1. 结构化模板   │   2. 物理约束图谱 │       3. 向量经验库            │
 │   (JSON Schema)   │      (Neo4j)      │      (Milvus / Hybrid)         │
 ├───────────────────┼───────────────────┼────────────────────────────────┤
 │ · OpenFOAM control│ · 气动-动力学关系 │ · 历史仿真/试验案例            │
 │ · CarSim vehicle  │ · 参数逻辑依赖链  │ · CFD 收敛失败 Error Log       │
 │ · 网格生成策略模板│ · 物理合法边界条件│ · 专家总结诊断与修正 Patch      │
 └───────────────────┴───────────────────┴────────────────────────────────┘
```

### 2.1 结构化 JSON Schema 定义示例（OpenFOAM 风洞配置）

严格约束大模型输出格式，禁止产生非法参数：

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "WindTunnelCFDConfig",
  "type": "object",
  "properties": {
    "flow_velocity": {
      "type": "number",
      "minimum": 0.0,
      "maximum": 100.0,
      "description": "入口风速 (m/s)"
    },
    "turbulence_model": {
      "type": "string",
      "enum": ["kEpsilon", "kOmegaSST", "SpalartAllmaras", "LES_WALE"],
      "default": "kOmegaSST"
    },
    "mesh_resolution": {
      "type": "object",
      "properties": {
        "first_layer_height": { "type": "number", "maximum": 0.001 },
        "y_plus_target": { "type": "number", "minimum": 0.1, "maximum": 5.0 }
      },
      "required": ["first_layer_height", "y_plus_target"]
    }
  },
  "required": ["flow_velocity", "turbulence_model", "mesh_resolution"]
}
```

### 2.2 物理约束知识图谱 (Knowledge Graph)

使用 Neo4j 构建物理约束与变量依赖矩阵：
- `(AirResistanceForce:PhysicalQuantity) -[:CALCULATED_BY]-> (Cd:Factor)`
- `(Cd:Factor) -[:AFFECTS]-> (EnergyConsumption:Metric)`
- `(VehicleSpeed:Metric) -[:REQUIRES_UPDATE]-> (DynamicPressure:Metric)`

---

## 三、RAG 与 Agent 联合工作流

借鉴 ChatCFD 的四阶段工作流，扩展至 **“意图解析 - 知识检索 - 执行生成 - 诊断反射”** 的完整环路。

```text
   [User Request]
         │
         ▼
 ┌───────────────┐
 │ 1. Intent &   │
 │   Routing     │
 └───────┬───────┘
         │
         ▼
 ┌───────────────┐      Retrieval       ┌─────────────────────┐
 │ 2. Structured │ ───────────────────> │ Hybrid RAG Store    │
 │    RAG Query  │ <─────────────────── │ (Neo4j / VectorDB)  │
 └───────┬───────┘   JSON/Docs/Rules    └─────────────────────┘
         │
         ▼
 ┌───────────────┐      Execution       ┌─────────────────────┐
 │ 3. Code/Config│ ───────────────────> │ Solver Exec Engine  │
 │   Agent Gen   │ <─────────────────── │ OpenFOAM / CarSim   │
 └───────┬───────┘   Logs/Metric/Plots  └─────────────────────┘
         │
         ▼
 ┌───────────────┐  Success ?
 │ 4. Refactor & │ ───────────► [Final Report Output]
 │    Reflect    │
 └───────┬───────┘
         │ No (Error Detected)
         ▼
 [Self-Correction Loop] ──► Retry (Max 3 Times) ──► Re-generate Config
```

### 3.1 多智能体角色定义

1. **Routing & Manager Agent（路由与主调度智能体）**：
   - 任务：分解用户需求，判断是否需要启动风洞轨、行驶轨或联合求解；调配子 Agent。
2. **Retrieval Agent（检索智能体）**：
   - 任务：基于向量检索 + 图数据库查询，抽取最符合当前工况的模板（Config Template）与边界条件。
3. **Execution Agent（代码与配置生成智能体）**：
   - 任务：填充模板，生成 OpenFOAM `controlDict` / `blockMeshDict` 或 CarSim API 调用脚本。
4. **Validation & Correction Agent（验证与反射智能体）**：
   - 任务：监控 Solver 运行日志（如发散 `FoamFatalError` / 矩阵不收敛 / Courant 数超标），定位错误并匹配 Patch 进行自动修正。

---

## 四、双轨联合评估机制

单轨优化容易产生局部最优（例如：极度追求低风阻系数 $C_d$，但导致高速下负升力不足，行驶稳定性变差）。

```text
 ┌────────────────┐                  ┌────────────────┐
 │  风洞试验轨    │                  │  行驶模拟轨    │
 │ (Aero Domain)  │                  │(Dynamics Domain│
 └───────┬────────┘                  └───────┬────────┘
         │  风阻 Cd / 升力 Cl / 侧向力 Cs    │
         └─────────────────┬─────────────────┘
                           │
                           ▼
             ┌──────────────────────────┐
             │  双轨联合评估与优化引擎  │
             │ (Dynamic Aero-Dynamics)  │
             └─────────────┬────────────┘
                           │
             ┌─────────────┴────────────┐
             │                          │
             ▼                          ▼
 ┌──────────────────────┐    ┌──────────────────────┐
 │  高速能耗/续航评估   │    │  高速/侧风操稳评估   │
 │ (NEDC/WLTP/高速巡航) │    │ (High-Speed Stability│
 └──────────────────────┘    └──────────────────────┘
```

### 关键协同接口策略：
1. **气动-动力学参数传递表**：
   - **输入**：不同车速 $v \in [40, 60, 80, 100, 120, 140] \text{ km/h}$、不同风向角 $\beta \in [-15^\circ, +15^\circ]$ 下的气动数据阵列 ($C_d, C_l, C_m$)。
   - **输出**：行驶模拟轨调取上述气动 lookup table，实时计算车辆在不同路面和风速下的电机功率消耗、轮胎垂直载荷转移与横摆角速度。
2. **联合优化闭环**：
   - 若行驶轨评估发现高速紧急变道时后轴升力过大导致失稳，智能体自动反向调整风洞轨的气动部件参数（如尾翼角度 / 底部扩散器形状），重新触发风洞轨快速 CFD 评估。

---

## 五、错误定位与自适应反射闭环

为解决仿真求解器容易因网格质量或发散而中断的问题，建立**三级错误处理机制**：

```text
[Solver Exception / Run Failure]
               │
               ▼
   ┌──────────────────────┐
   │ 1. Log Parser 提取  │ ──► Regex/LLM 解析 Error Keyword (如 "Courant > 1")
   └───────────┬──────────┘
               │
               ▼
   ┌──────────────────────┐
   │ 2. Fault DB 匹配     │ ──► 查找对应错误模式 (Error Pattern)
   └───────────┬──────────┘
               │
               ▼
   ┌──────────────────────┐
   │ 3. Agent 反射与 Patch│ ──► 自动修改配置 (如 减小时间步长 deltaT / 优化网格)
   └───────────┬──────────┘
               │
               ▼
     [重新提交求解器执行]
```

### 常见错误反射策略示例：

| 错误类型 | 日志特征关键字 | 自动反射策略 (Refinement Patch) |
| :--- | :--- | :--- |
| **库朗数超标发散** | `Courant Number mean: ... max: 15.2` | 自动减小 `deltaT`，将 `maxCo` 设置为 0.8，并开启 `adjustTimeStep` |
| **网格非正交度高** | `CheckMesh: High non-orthogonality` | 切换数值格式为 `relaxed`（如 `LaplacianSchemes` 增加 `limited 0.5`） |
| **动力学求解越界** | `CarSim: Tire force computation overflow` | 检视路面摩擦系数与输入转矩，自动降低仿真时间步长并引入拟真滤波 |

---

## 六、给设计 Agent 的具体任务清单

设计 Agent 应按照以下顺序推进工程实现：

```text
┌──────────────────────────────────────────────────────────┐
│                   Agent 推进任务路线图                    │
├──────────────────────────────────────────────────────────┤
│ Task 1: 制定 YAML / JSON Schema 参数校验规范            │
│ Task 2: 搭建 Neo4j 物理知识图谱与向量库 Scheme           │
│ Task 3: 编写 OpenFOAM / CarSim 自动化 Execution Adapter   │
│ Task 4: 开发 Log Parsing 与 Self-Correction 智能体节点   │
│ Task 5: 编写气动-动力学联合协同 (Co-simulation) 测试脚本 │
└──────────────────────────────────────────────────────────┘
```

1. **Task 1: Schema 强约束层设计**
   - 编写风洞（CFD）与行驶（CarSim）配置文件对应的 JSON Schema 文件。
2. **Task 2: RAG 数据准备与图谱建立**
   - 整理 20+ 标准工程案例，抽取物理变量依赖链，建立 Neo4j 图数据库的 Cypher 导入脚本。
3. **Task 3: 执行器 Adapter 开发**
   - 基于 Python 编写求解器 API 包装器（支持 OpenFOAM Shell 执行、CarSim COM/Python API 驱动）。
4. **Task 4: 反射闭环规则库构建**
   - 整理常见仿真失败日志与对应修正方案，形成结构化的 `error_patterns.json`。

---

## 七、验收标准

1. **参数生成零幻觉**：由 LLM 生成的求解器配置文件通过 JSON Schema 强校验通过率达到 **100%**。
2. **自愈成功率**：对于因网格质量或时间步长导致的非结构性发散，验证/纠错 Agent 的自动修复成功率达到 **> 80%**（3 次重试以内）。
3. **双轨协同能力**：成功运行至少 1 个“风洞气动数据-行驶动力学能耗/操稳”联合仿真案例，自动输出综合评估报告。
