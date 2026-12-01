# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
# Run: python -B research/industrial_pump/verify_energy.py
"""GH85 assumed forward pump ledger; independent constants and fault witnesses."""
from dataclasses import dataclass, replace
import math
from typing import Final

from verify_operating_point import point

MAP: Final = ((0.01, 0.65), (0.02, 0.75), (0.04, 0.70))  # m3/s, dimensionless


@dataclass(frozen=True, slots=True)
class Port:
    flow_m3_s: float
    pressure_rise_pa: float
    motor_efficiency: float


@dataclass(frozen=True, slots=True)
class Ledger:
    electrical_w: float
    shaft_w: float
    hydraulic_w: float
    pump_loss_w: float
    motor_loss_w: float


def ledger(port: Port) -> Ledger:
    """Evaluate only the assumed positive-flow interpolation domain, in SI."""
    q, dp, eta_m = port.flow_m3_s, port.pressure_rise_pa, port.motor_efficiency
    if not all(math.isfinite(x) for x in (q, dp, eta_m)):
        raise ValueError("non-finite port")
    if not MAP[0][0] <= q <= MAP[-1][0] or dp <= 0 or not 0 < eta_m <= 1:
        raise ValueError("outside assumed forward map")
    for (q0, e0), (q1, e1) in zip(MAP, MAP[1:]):
        if q <= q1:
            eta_p = e0 + (e1 - e0) * (q - q0) / (q1 - q0)
            hydraulic = q * dp
            shaft = hydraulic / eta_p
            electrical = shaft / eta_m
            return Ledger(electrical, shaft, hydraulic, shaft - hydraulic, electrical - shaft)
    raise AssertionError("validated map interval missing")


def residual(value: Ledger) -> float:
    """Whole-boundary residual; aggregate loss must not be added again."""
    return value.electrical_w - value.hydraulic_w - value.pump_loss_w - value.motor_loss_w


def main() -> None:
    expected = (40_000 / 9, 4000, 3000, 1000, 4000 / 9)
    actual = ledger(Port(0.02, 150_000, 0.9))
    for value, reference in zip((actual.electrical_w, actual.shaft_w, actual.hydraulic_w,
                                 actual.pump_loss_w, actual.motor_loss_w), expected):
        assert math.isclose(value, reference, rel_tol=1e-12)
    assert abs(residual(actual)) < 1e-9
    assert actual.pump_loss_w > 0 and actual.motor_loss_w > 0
    # Independent interior point: eta_p=0.725; endpoint and unit conversion witnesses.
    assert math.isclose(ledger(Port(0.03, 100_000, 1)).shaft_w, 120_000 / 29, rel_tol=1e-12)
    for q, eta in (MAP[0], MAP[-1]):
        assert math.isclose(ledger(Port(q, 100_000, 1)).shaft_w, q * 100_000 / eta)
    for q, dp, eta in ((0, 150_000, .9), (-.02, 150_000, .9), (.041, 150_000, .9),
                       (.02, -150_000, .9), (.02, 150_000, 0), (.02, 150_000, 1.1),
                       (.02, math.nan, .9), (math.inf, 150_000, .9)):
        try:
            ledger(Port(q, dp, eta))
        except ValueError:
            continue
        raise AssertionError("invalid port accepted")
    # Closure alone cannot detect wrong units: a 150 Pa ledger also closes.
    wrong_units = ledger(Port(.02, 150, .9))
    assert abs(residual(wrong_units)) < 1e-9
    assert math.isclose(actual.hydraulic_w / wrong_units.hydraulic_w, 1000)
    faults = {
        "omit_motor_loss": replace(actual, motor_loss_w=0),
        "double_count_aggregate_loss": replace(actual, pump_loss_w=2 * actual.pump_loss_w + actual.motor_loss_w),
        "reverse_hydraulic_sign": replace(actual, hydraulic_w=-actual.hydraulic_w),
    }
    for name, faulty in faults.items():
        error = residual(faulty)
        assert abs(error) > 400
        print(f"detected {name}: residual_w={error:.9f}")
    for speed in (1., .8):
        result = point(speed)
        assert result is not None
        q, head, _, hydraulic = result
        solved = ledger(Port(q, 1000 * 9.81 * head, .9))
        assert math.isclose(solved.hydraulic_w, hydraulic, rel_tol=1e-12)
    assert point(.5) is None  # No efficiency evaluation for an absent operating point.
    print(actual)
    print("PASS: SI reference, nonzero losses, map interpolation/bounds, fault witnesses")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O")
    main()
