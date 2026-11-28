# 后轴悬架单变量 A/B · M40

DES-065 为 prototype CLI 增加可选标量 `wheel.rearDamperNspm`（N·s/m），同时覆盖 RL、RR。FL、FR 继续使用必填的 `wheel.damperNspm`。省略后轴键时，公共阻尼值用于四轮。`wheel.springRateNpm` 仍为四轮共享标量。

M40 原始记录使用基线 `d6bf6223e0b2576592cbde7fd5a5b1133c42241b`。当时两个探针均退出 2，均未生成 CSV 或 manifest。`rear-array` 的诊断为 `expected finite number`，`rear-key` 的诊断为 `unknown field: rearDamperNspm`。[#95 原始证据](https://github.com/leopold1989/indigit-cat/pull/95) · [原探针脚本](https://github.com/leopold1989/indigit-cat/blob/b832094c25461de09395541f26365096a528132a/examples/engineering/prototype-rear-suspension-ab/probe.sh)

## 重现与简报样例

从仓库根目录执行。使用实现 DES-065 的源码构建 headless CLI，为探针指定一个尚不存在的输出目录。

```sh
cmake -S . -B /tmp/rear-ab-build -G Ninja -DVEHICLE_DESKTOP=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/rear-ab-build --target vehicle_cli
sh examples/engineering/prototype-rear-suspension-ab/probe.sh \
  /tmp/rear-ab-build/vehicle_cli /tmp/rear-ab-probe
```

原件 `tests/data/prototype/ev-assumed.json` 引用同目录冻结的 `definition-ev.json`。两个补丁各只改变阻尼的输入表示，生成完整输入并保留在输出目录。数组轮序为 FL、FR、RL、RR。

| 探针 | 相对原件的输入差异 | CLI 退出码 | 观察点 |
| --- | --- | --- | --- |
| 原样 EV fixture | 无 | 0 | 产出 CSV 和 manifest，确认夹具可执行 |
| `rear-array.patch` | `wheel.damperNspm: 2000 → [2000, 2000, 2500, 2500]` | 2 | `expected finite number`，两种产物均缺失 |
| `rear-key.patch` | 新增 `wheel.rearDamperNspm: 2500`，保留公共 2000 | 0 | 产出 CSV 和 manifest，重放退出 0 并报告 `REPRODUCED` |

探针验证输入合同和新 manifest 重放。响应 A/B 尚待执行。CSV 未提供独立四轮载荷和驱动轮滑移列，对应响应为缺失。科学验收为 `EXCLUDED`。

## 后续实验设计

1. 用已验收的解析结果冻结 A/B 输入，顺序为 FL/FR/RL/RR。基线为 `[2000, 2000, 2000, 2000]`，候选为 `[2000, 2000, 2500, 2500]` N·s/m。假设参数来自上述 M40 原件和明确的后轴 +25% 扰动。两轮同改属于同一后轴阻尼变量。保留两例完整输入、解析值和 SHA-256。
2. 保持原件的 assumed EV、四轮弹簧刚度 40,000 N/m、静止平路、相同轮端扭矩输入、无气动、无回充、6.4 m/s 域内初速、0.2 rad/s 初始俯仰角速度及其余状态与求解设置。先使用原件 0–0.003 s 窗口，采样 0、0.001、0.002、0.003 s 的公共输出端点。任一工况超域即记录失败和首个诊断。
3. 逐时刻列出两例及候选减基线的俯仰角（rad）、车速（m/s）和 RL/RR 纵向滑移率（无量纲，按同一接触定义）。记录最大绝对差发生时刻，并用各自 manifest 执行 `vehicle_cli --replay MANIFEST`。保留配置、轨迹、manifest、命令和退出码。无公开取数路径的字段标为缺失。需要轴荷时保留 FL/FR/RL/RR 法向载荷（N）；机械能增量（J）若仍未公开也标为缺失。
4. 这段 3 ms 窗口只做瞬态对照。若后续有域内、俯仰已稳定而且两例实际纵向加速度可匹配的片段，再用 `ΔFz,rear ≈ m · ax · hCG / L` 做后轴增载量级复查。复核记录实际加速度、质量、质心高度、轴距、片段及单位。工程复现与实测验收分别判定。
