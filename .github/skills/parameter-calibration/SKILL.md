---
name: parameter-calibration
description: |-
  Use when classifying a parameter's provenance, deciding whether a value is official_spec, measured, calibrated, estimated, or assumed, calibrating model parameters, separating calibration from validation data, or recording a missing value as 缺失. Trigger on: parameter calibration, provenance class, official_spec, measured, calibrated, estimated, assumed, calibration-validation split, train/validation, golden test, reproducibility, missing data, frozen gate, parameter governance. Covers the five PRD §5.1.1 provenance classes, the AGENTS.md red line that one dataset cannot both calibrate and validate, the train-fit-freeze-validate workflow, the 1e-6 same-binary reproducibility pattern, and the 缺失 rule.
  中文：用于分类参数的来源等级、判定值是 official_spec、measured、calibrated、estimated 还是 assumed、标定模型参数、把标定数据与验证数据分开，或把缺失值记为 缺失。触发词：参数标定、来源等级、official_spec、measured、calibrated、estimated、assumed、标定-验证划分、训练/验证、黄金测试、可复现性、缺失数据、冻结门槛、参数治理。涵盖 PRD §5.1.1 的五类来源、AGENTS.md 中“同一份数据不能既标定又验证”的红线、训练-拟合-冻结-验证流程、1e-6 同二进制可复现模式，以及 缺失 规则。
compatibility: C++20, CMake, Windows MinGW / Linux GCC (VEHICLE_DESKTOP=OFF); no runtime dependency
metadata:
  unit-system: SI
  frame: right-handed Z-up, body X forward, Y left
  status: active
---

# Parameter Calibration and Provenance

Purpose: tag every parameter with one of five provenance classes, and never let a calibration dataset also serve as its own validation. This is a repo red line, not a preference.

## 1. Five provenance classes (PRD §5.1.1, line 88)

Provenance class is recorded independently of validation status. `official_spec` does not mean the whole-vehicle model is validated, and a validated comparison does not upgrade a parameter's provenance.

| class | meaning | claimable when |
|---|---|---|
| `official_spec` | value from an official manufacturer source for the exact model-year-market-config | the official technical sheet / user manual / press info is available, verified, and the extracted field records source file, page, year, unit/口径, extraction date, and license (BASELINE_PARAMETERS §3) |
| `measured` | direct measurement or authorized traceable test data | a measurement protocol and traceability exist; record who measured, how, and the conditions |
| `calibrated` | value fitted through a documented calibration workflow | a fit was run with a stated objective, error, and a held-out validation set that was not used in the fit |
| `estimated` | traceable estimate from consistent public/third-party sources, not tied to the exact config | multi-source agreement is shown but the source is not the official config sheet |
| `assumed` | explicit assumption, the default when no data exists | always claimable, but the value must carry a stated range and be run through a sensitivity analysis |

Do not invent manufacturer data to fill a gap. PRD §5.1.1: "访问失败...字段保持待核实，不由模型生成数值补齐" and "假设不标为厂家数据".

Concrete anchors in this repo:

- `official_spec`: EPA label fields in `data/baseline/tesla-model3-rwd-2024-us.params` (6 items, e.g. `epa_motor_label_power` 192000 W, combined label energy 569.2376521 J/m) and `data/baseline/bmw-330i-sedan-rwd-2024-us.params` (7 items). Repro with `python3 tools/verify-baseline-epa.py`.
- `measured`: Argonne D3 1847 kg curb mass (BASELINE_PARAMETERS §2, `measured`).
- `estimated`: ZF 8HP51 gear ratios in EVD-003 §10.1, supplier-spec public data, multi-source consistent, but not linked to the BMW 2024 US 330i config sheet (final drive 2.813 unverified at vehicle level).
- `assumed`: EVD-002 §5.2 efficiency chain (eta_pt 0.90 [0.82,0.97], eta_regen 0.60 [0.40,0.80], eta_ac 0.88 [0.80,0.94], E_aux 0 [0,0.25 kWh]); EVD-003 §10.2 B48 torque-curve shape.
- Third-party转载 numbers (e.g. 190 kW / 400 Nm) are NOT `official_spec` and do not unlock official-data blocking items (EVD-003 §8, §10 red line). They stay `estimated`/`assumed`.

## 2. Calibration vs validation separation (AGENTS.md red line)

"同一份数据不能既用于标定又用于验证." The dataset that fits a parameter must not be the dataset that judges the result.

- Split the data into train and held-out validation BEFORE fitting. Record the split.
- Fit on train, freeze the parameters, then evaluate on the held-out set and report the error against the frozen gate.
- Same-source evaluation chains still count as a declaration: EVD-002 §8 notes A/B/C + test mass are model inputs while EPA energy is the comparison target, different quantities and files, but the fact they come from the same EPA test chain must be written into the card as "官方同源对照".
- EVD-003 §10.3 example: if EPA label mpg is used to calibrate the BSFC shape factor, that same mpg cannot also validate the mpg comparison. Either keep all shape parameters as `assumed` priors (no calibration) or promote R2 acceleration measurement to the sole comparison.

## 3. Calibration workflow

```
1. define the fitted parameters and their objective (least squares, cost fn)
2. split dataset -> train set + held-out validation set
3. fit parameters on train set only; document method and error
4. freeze parameters (no post-hoc adjustment)
5. evaluate on held-out validation; report error vs frozen gate
6. record: method, train/validation split, fitted values, error, ranges
```

- Frozen acceptance gates live in `docs/PRD.md` §7.1 and `docs/ACCEPTANCE_CONDITIONS.md` §4. Vehicle-validation main scalar gate is <= 5% (normalized error `|computed - reference| / max(|reference|, physical_scale)`, physical scale frozen before the run, not picked after).
- After a result is produced, non-compliance has exactly one allowed action: publish the non-compliant result. Tuning parameters, the physical scale, or the reference to hit 5% voids the run (EVD-002 §6 pre-registration).

## 4. Regression / golden test (reproducibility <= 1e-6)

A calibrated parameter set is only trustworthy if the same binary reproduces the result. Pattern (`docs/ACCEPTANCE_CONDITIONS.md` §4):

- Freeze config, step size, integrator, seed, thread count (manifest.json).
- Recompute and compare column-wise: normalized difference = `|recompute - record| / column max absolute value`, gate <= 1e-6.
- Entry point: `vehicle_cli --replay <manifest>` validates the CSV SHA-256 first, then recomputes and compares. CTest: `cli.replay_determinism`, `cli.replay-export`; same-binary max difference measured 0.
- This proves same-environment reproducibility only. It is NOT scientific validation (README, copilot-instructions).

## 5. 缺失 rule: write missing, never fabricate

- Missing data is recorded as `缺失` / `missing`, never replaced by a plausible default. BASELINE_PARAMETERS §5: `.params` uses `missing` for absent values, provenance/source as `-`.
- No fuel-consumption map -> fuel economy "显示不可用", no pseudo-precise consumption (PRD §5.2). No torque curve -> acceleration comparison blocked, not filled with a synthesized curve labeled official (EVD-003 §8).
- Missing calibration or failed computation must not become a plausible default value (copilot-instructions).
- `params.*` CTest checks that missing values are not defaulted.

## 6. Parameter-change governance (frozen gates)

- Frozen acceptance thresholds in `docs/PRD.md` §7.1 and `docs/ACCEPTANCE_CONDITIONS.md` cannot be relaxed silently. To change a gate, submit an owner-approved revision draft stating the reason and the replacement threshold (PRD §7.1 last paragraph).
- Same rule for the frozen efficiency-chain centers/intervals in EVD-002 §5.2: any replacement (e.g. a vendor efficiency replacing `assumed`) requires a v0.2 revision with a cross-model re-review.
- Pre-register methods before running: freeze the comparison method, then run, then produce numbers (EVD-002 §0, EVD-003 §0). Post-hoc method changes to fit results are invalid.

## 7. Report format

Each parameter carries: value, unit (SI), provenance class, source citation, model version, applicable工况/validity domain, and calibration status. Keep provenance and validation status as separate fields. Import success is not validation (BASELINE_PARAMETERS: 导入成功 != 验证; README: CTest pass != scientific acceptance).
