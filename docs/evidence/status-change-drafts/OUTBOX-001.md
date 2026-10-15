# OUTBOX-001：对外数据请求邮件（就绪待发）

| 字段 | 内容 |
|---|---|
| 编号 / 日期 | OUTBOX-001 / 2026-10-15（Asia/Shanghai） |
| 依据 | DATA-REQUEST-001.md；用户 2026-10-15 明确“发请求” |
| 发送状态 | **自动发送不可用**：2026-10-15 已重试（send_email/create_draft/get_profile，多种 link_id），Gmail App 未完成连接/授权，返回 `Unknown tool` 或 `argument_binding`；无论新旧账号都无法由 agent 代发。以下为可直接粘贴的邮件，请用你的**新 Gmail 账号**登录后在新邮件窗口粘贴发出；在 ChatGPT 内重新授权 Gmail 后可由 agent 直接发送 |
| 收件地址核实 | EPA：`complianceinfo@epa.gov`（fuel economy testing & CAFE，来源 epa.gov 官方联系页）；Argonne D3：`d3info@anl.gov`（来源 anl.gov D3 页） |

---

## 邮件 1：EPA（Test Car List 字段与 crosswalk）

**To:** complianceinfo@epa.gov
**Subject:** Question: MY2024 Test Car List field definitions and vehicle/test crosswalk (ids 46656, 47909)

```text
Dear EPA compliance team,

I am requesting clarification about the published file "24-testcar-2025-05.xlsx"
(Data on Cars Used for Testing Fuel Economy, model year 2024).

1. Field definitions for the 2024 workbook columns: Drive System Code (and its
   description values), AT and AU columns, Equivalent Test Weight (ETW) definition
   and derivation, and the Target/Set A/B/C columns (units, and how they relate to
   road-load targets versus dynamometer settings).

2. An official crosswalk from the fueleconomy.gov vehicle IDs to test group / test
   vehicle / configuration / test event:
   - vehicle id 46656 (2024 BMW 330i Sedan, Rear-Wheel Drive), efid RBMXJ02.0B4X;
   - vehicle id 47909 (2024 Tesla Model 3 RWD), efid RTSLV00.0L13, including how
     3R024-649670 and 3R124-649670 relate.

3. The tire specification, and if recorded the tire condition/pressure, for the
   confirmed events of these two vehicles.

4. Whether excerpts of these published files may be used and re-published for an
   internal, non-commercial research project, and the required attribution.

For any item that is not recorded or cannot be confirmed, stating that it is
unavailable is sufficient.

Thank you.
```

---

## 邮件 2：Argonne（D3 全量时序与使用条款）

**To:** d3info@anl.gov
**Subject:** D3 data request: 2020 Tesla Model 3 full raw time-series and use terms

```text
Hello,

I am using the Downloadable Dynamometer Database entry for the 2020 Tesla Model 3
(Dual Motor Long Range). I currently have four Extended test files
(62005011/62005012/62005019/62005021) and the Test Summary workbook.

Could you please clarify:
1. How to obtain the remaining raw time-series for this vehicle (On-Road, DC Fast,
   and any other Extended tests), and
2. The required attribution and any restrictions on using and re-publishing excerpts
   of the data for an internal, non-commercial research project.

Thank you.
```

