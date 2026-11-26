# 后轴悬架单变量 A/B · M40

**生产能力缺口。** 在固定基线 `d6bf6223e0b2576592cbde7fd5a5b1133c42241b`，现有 prototype CLI 仅接受公共标量 `wheel.damperNspm` 和 `wheel.springRateNpm`。`src/headless.cpp` 的 `prototypeSession` 对 `wheel` 做严格字段校验，再从同一 JSON 对象取标量写入 FL、FR、RL、RR。`definition-ev.json` 的分轮几何及转子定义没有悬架阻尼字段，study 的 patch 最终仍进入同一个会话解析器。求解器内部的分轮槽位不能通过此入口单独设置。

## 重现与简报样例

从仓库根目录执行。使用固定 M40 源码构建的 headless CLI，为探针指定一个尚不存在的输出目录。

```sh
cmake -S . -B /tmp/rear-ab-m40-build -G Ninja -DVEHICLE_DESKTOP=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build /tmp/rear-ab-m40-build --target vehicle_cli
sh examples/engineering/prototype-rear-suspension-ab/probe.sh \
  /tmp/rear-ab-m40-build/vehicle_cli /tmp/rear-ab-m40-probe
```

原件 `tests/data/prototype/ev-assumed.json` 引用同目录冻结的 `definition-ev.json`。两个补丁各只改变阻尼的输入表示，生成完整输入并保留在输出目录。数组轮序为 FL、FR、RL、RR。

| 探针 | 相对原件的输入差异 | CLI 退出码 | 观察点 |
| --- | --- | --- | --- |
| 原样 EV fixture | 无 | 0 | 产出 CSV 和 manifest，确认夹具可执行 |
| `rear-array.patch` | `wheel.damperNspm: 2000 → [2000, 2000, 2500, 2500]` | 2 | `expected finite number`，两种产物均缺失 |
| `rear-key.patch` | 新增 `wheel.rearDamperNspm: 2500`，保留公共 2000 | 2 | `unknown field: rearDamperNspm`，两种产物均缺失 |

探针退出 0 表示原件可执行且两条预期拒绝、诊断和无产物检查全部通过。对照轨迹与重放未执行。M40 的 CSV 无独立四轮载荷、驱动轮滑移列，表中对应响应均为缺失。科学验收为 `EXCLUDED`。

## 后续实验设计

1. 待 CLI 支持可重放的分轮阻尼后，验证解析后的 FL/FR/RL/RR 顺序与值。基线为 `[2000, 2000, 2000, 2000]`，候选为 `[2000, 2000, 2500, 2500]` N·s/m。假设参数来自上述 M40 原件和明确的后轴 +25% 扰动。两轮同改属于同一后轴阻尼变量。保留两例完整输入、解析值和 SHA-256。
2. 保持原件的 assumed EV、四轮弹簧刚度 40,000 N/m、静止平路、相同轮端扭矩输入、无气动、无回充、6.4 m/s 域内初速、0.2 rad/s 初始俯仰角速度及其余状态与求解设置。先使用原件 0–0.003 s 窗口，采样 0、0.001、0.002、0.003 s 的公共输出端点。任一工况超域即记录失败和首个诊断。
3. 逐时刻列出两例及候选减基线的俯仰角（rad）、车速（m/s）和 RL/RR 纵向滑移率（无量纲，按同一接触定义）。记录最大绝对差发生时刻，并用各自 manifest 执行 `vehicle_cli --replay MANIFEST`。保留配置、轨迹、manifest、命令和退出码。无公开取数路径的字段标为缺失。需要轴荷时保留 FL/FR/RL/RR 法向载荷（N）；机械能增量（J）若仍未公开也标为缺失。
4. 这段 3 ms 窗口只做瞬态对照。若后续有域内、俯仰已稳定而且两例实际纵向加速度可匹配的片段，再用 `ΔFz,rear ≈ m · ax · hCG / L` 做后轴增载量级复查。复核记录实际加速度、质量、质心高度、轴距、片段及单位。工程复现与实测验收分别判定。
