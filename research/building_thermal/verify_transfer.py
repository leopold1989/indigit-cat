# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# Run: python -B research/building_thermal/verify_transfer.py
"""GH86 SI oracle and off-grid heating switch, using the existing RK4 kernel."""
import math
from typing import Final

from verify_1r1c import evolve

R_K_W: Final = .002
C_J_K: Final = 1_800_000.
OUTSIDE_K: Final = 283.15
START_K: Final = 293.15


def exact(duration_s: float, start_k: float, power_w: float) -> float:
    equilibrium_k = OUTSIDE_K + R_K_W * power_w
    return equilibrium_k + (start_k - equilibrium_k) * math.exp(-duration_s / (R_K_W * C_J_K))


def input_to_si(unit: str) -> tuple[float, float, float, float]:
    """Explicit adapter for the frozen seed's hour/kW/Celsius unit system."""
    if unit != "building-hour-kW-C":
        raise ValueError("missing or unsupported unit system")
    return 2 / 1000, .5 * 3_600_000, 10 + 273.15, 3 * 1000


def switched(step_h: float, align: bool) -> float:
    """Heating turns off at 0.37 h; split crossing steps only when requested."""
    now_h, temp_c = 0., 20.
    while now_h < 1 - 1e-12:
        end_h = min(now_h + step_h, 1.)
        if align and now_h < .37 < end_h:
            end_h = .37
        power_kw = 3. if now_h < .37 else 0.
        width_h = end_h - now_h
        temp_c, _, _ = evolve(power_kw, width_h, width_h, temp_c)
        now_h = end_h
    return temp_c


def main() -> None:
    assert input_to_si("building-hour-kW-C") == (R_K_W, C_J_K, OUTSIDE_K, 3000.)
    for invalid in ("", "SI", "hour-W-C"):
        try:
            input_to_si(invalid)
        except ValueError:
            continue
        raise AssertionError("missing/wrong unit accepted")
    target_k = exact(3600, START_K, 3000)
    assert abs(target_k - 290.6215177646858) < 1e-12
    # Independent SI analytic integral of (T-Tout)/R.
    equilibrium_k = OUTSIDE_K + R_K_W * 3000
    exact_loss_j = ((equilibrium_k - OUTSIDE_K) * 3600 / R_K_W
                    + (START_K - equilibrium_k) * C_J_K * -math.expm1(-1))
    errors = []
    for h in (.25, .125, .0625):
        temp_c, loss_kwh, balance_kwh = evolve(3, h, 1)
        error_k = abs(temp_c + 273.15 - target_k)
        errors.append(error_k)
        assert abs(loss_kwh * 3_600_000 - exact_loss_j) < 110
        assert abs(balance_kwh * 3_600_000) < 1e-7
        print(f"smooth step_h={h} error_k={error_k:.12g}")
    assert errors[0] / errors[1] > 12 and errors[1] / errors[2] > 12
    switch_target_c = exact(.63 * 3600, exact(.37 * 3600, START_K, 3000), 0) - 273.15
    plain, aligned = [], []
    for h in (.25, .125, .0625):
        plain.append(abs(switched(h, False) - switch_target_c))
        aligned.append(abs(switched(h, True) - switch_target_c))
        print(f"switch step_h={h} unaligned_error_k={plain[-1]:.12g} aligned_error_k={aligned[-1]:.12g}")
    assert plain[-1] > .01 and plain[1] / plain[2] < 2
    assert aligned[-1] < 1e-6 and aligned[0] / aligned[1] > 10 and aligned[1] / aligned[2] > 10
    # Two capacitances share equilibrium; a transient separates them.
    equilibrium_c = 10 + 2 * 3
    slow_c = equilibrium_c + (20 - equilibrium_c) * math.exp(-1 / (2 * 2))
    assert abs(slow_c - (target_k - 273.15)) > 1.6
    wrong_absolute_k = 10 + 6 + (START_K - 16) * math.exp(-1)
    assert abs(wrong_absolute_k - target_k) > 170
    print(f"SI storage_j={C_J_K * (target_k - START_K):.9f} loss_j={exact_loss_j:.9f}")
    print("PASS: SI analytic oracle, unit rejection, off-grid switch, capacitance non-identifiability")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O")
    main()
