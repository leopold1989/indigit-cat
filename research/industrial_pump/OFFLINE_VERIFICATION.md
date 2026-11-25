# Assumed pump-system intersection: offline analytical check

This supplement was evaluated by Dot using local standard-library Python, not a Mac Cursor #85 run. It does not rate, select, or validate a pump. Run `python3 research/industrial_pump/verify_operating_point.py`.

The seed's component ledger checks power bookkeeping at a given point; it does not establish that a pump and a pipe curve can operate at that point. For this assumed model, pump head is `42 s² − 20000 Q²` m and system head is `12 + 10000 Q²` m, with fractional speed s and Q in m³/s. The 12 m term is static head. For an admissible forward operating point the two heads must coincide at Q > 0, then hydraulic power is ρgQH (assume 1000 kg/m³ and 9.81 m/s²).

| Speed fraction | Flow (m³/s) | Head (m) | Hydraulic power (W) |
|---|---:|---:|---:|
| 1.0 | 0.031622777 | 22.000000 | 6824.828 |
| 0.8 | 0.022271057 | 16.960000 | 3705.405 |
| 0.5 | No forward operating point | Not applicable | Not applicable |

The positive-flow threshold is √(12/42) ≈ 0.534522484 in this assumed case only. At half speed the shutoff head is 10.5 m, below static head; no backward-flow or safety conclusion follows. The script independently checks the intersection residual and threshold brackets, and rejects out-of-domain inputs. It exited 0. No efficiency is evaluated for a missing operating point.

**Transferable rule:** Solve the system operating point before evaluating a component map or closing the energy ledger. A normalized component relation is not enough when a system offset is present. Reuse the vehicle project's acceptance pattern (admissible-domain gate, explicit ports, replay identity), not its vehicle parameters or thresholds. Actual verification still needs measured pressure/flow/power and holdout cases. Background: [DOE pumping system sourcebook](https://www.energy.gov/sites/prod/files/2014/05/f16/pump.pdf).
