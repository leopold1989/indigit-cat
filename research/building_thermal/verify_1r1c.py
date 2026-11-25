"""Assumed 1R1C benchmark, no third-party dependencies or measured claims."""
import math
import sys

R, C, OUTSIDE, START = 2.0, 0.5, 10.0, 20.0  # K/kW, kWh/K, °C, °C

def analytic(t, start, power):
    equilibrium = OUTSIDE + R * power
    return equilibrium + (start - equilibrium) * math.exp(-t / (R * C))

def evolve(power, dt, duration, start=START):
    if not all(math.isfinite(x) for x in (power, dt, duration, start)):
        raise ValueError("non-finite input")
    if dt <= 0 or duration <= 0:
        raise ValueError("positive step and duration in hours are required")
    steps = round(duration / dt)
    if steps < 1 or abs(steps * dt - duration) > 1e-12:
        raise ValueError("step must land exactly at the segment end")
    t, heat_loss = start, 0.0
    def loss(temp):
        return (temp - OUTSIDE) / R
    for _ in range(steps):
        a = loss(t)
        b = loss(t + dt * (power - a) / (2 * C))
        c = loss(t + dt * (power - b) / (2 * C))
        d = loss(t + dt * (power - c) / C)
        mean_loss = (a + 2 * b + 2 * c + d) / 6
        t += dt * (power - mean_loss) / C
        heat_loss += dt * mean_loss
    return t, heat_loss, C * (t - start) - (power * duration - heat_loss)

def main():
    expected = analytic(1.0, START, 3.0)
    errors = []
    print("step_h,temp_C,error_K,loss_kWh,energy_balance_residual_kWh")
    for h in (0.25, 0.125, 0.0625):
        t, loss, balance = evolve(3.0, h, 1.0)
        error = abs(t - expected)
        errors.append(error)
        print(f"{h:.6f},{t:.10f},{error:.9g},{loss:.10f},{balance:.9g}")
        assert abs(balance) < 1e-12
        exact_loss = 3.0 - C * (expected - START)
        assert abs(loss - exact_loss) < 2.0e-4
    assert all(a / b > 12 for a, b in zip(errors, errors[1:]))
    assert abs(evolve(0.0, 0.0625, 1.0)[0] - analytic(1.0, START, 0.0)) < 1e-6
    middle, _, _ = evolve(3.0, 0.0625, 0.5)
    ending, _, _ = evolve(0.0, 0.0625, 0.5, middle)
    target = analytic(0.5, analytic(0.5, START, 3.0), 0.0)
    assert abs(ending - target) < 1e-6
    for bad in (0, -1, float("nan"), 0.3):
        try:
            evolve(3.0, bad, 1.0)
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid step accepted: {bad}")
    print(f"piecewise switch at 0.5 h: temp_C={ending:.10f}, expected_C={target:.10f}")
    print("PASS: refinement, heat-loss integral, cooling sign, aligned switch, invalid steps")

if __name__ == "__main__":
    sys.exit(main() or 0)
