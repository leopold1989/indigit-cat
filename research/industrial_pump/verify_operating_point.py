"""Assumed steady pump-system screen. No equipment rating or operational claim."""
import math

H_STATIC, H_SHUTOFF = 12.0, 42.0
K_PUMP, K_PIPE = 20_000.0, 10_000.0
RHO, G = 1000.0, 9.81

def point(speed_fraction):
    if not math.isfinite(speed_fraction) or not 0.0 < speed_fraction <= 1.0:
        raise ValueError("speed outside assumed domain")
    available = H_SHUTOFF * speed_fraction**2 - H_STATIC
    if available <= 0 or math.isclose(available, 0.0, abs_tol=1e-12):
        return None
    flow = math.sqrt(available / (K_PUMP + K_PIPE))
    pipe_head = H_STATIC + K_PIPE * flow**2
    pump_head = H_SHUTOFF * speed_fraction**2 - K_PUMP * flow**2
    return flow, pipe_head, pump_head - pipe_head, RHO * G * flow * pipe_head

def main():
    print("speed_fraction,flow_m3_s,head_m,hydraulic_W,head_residual_m")
    for s, expected in ((1., .001), (.8, .000496), (.5, None)):
        actual = point(s)
        if expected is None:
            assert actual is None
            print(f"{s:g},NO_FORWARD_OPERATING_POINT")
            continue
        assert actual is not None
        q, h, residual, power = actual
        assert math.isclose(q * q, expected, rel_tol=1e-12)
        assert abs(residual) < 1e-12
        assert math.isclose(power / (RHO * G), q * h, rel_tol=1e-12)
        print(f"{s:g},{q:.9f},{h:.6f},{power:.3f},{residual:.9g}")
    critical = math.sqrt(H_STATIC / H_SHUTOFF)
    assert point(critical) is None and point(critical - .001) is None
    assert point(critical + .001) is not None
    for invalid in (0, -1, 1.1, math.nan):
        try:
            point(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("outside-domain input accepted")
    print(f"boundary speed fraction = {critical:.9f} (assumed model only)")
    print("PASS: intersection residual, threshold, no forward point, domain rejection")

if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without Python -O to enable checks")
    main()
