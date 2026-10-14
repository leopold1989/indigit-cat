"""Independent DES-008 section 3 derivation; never imports or calls C++ code.

All forces are N in contact frame C, on vehicle at P. Synthetic, assumed,
UNVALIDATED coefficients match the explicit test fixture, not a real tire.
"""

from dataclasses import dataclass
from math import atan, copysign, cos, exp, sin


@dataclass(frozen=True, slots=True)
class Parameters:
    FNOMIN: float = 3000
    LFZO: float = 1
    PCX1: float = 1.6
    PDX1: float = 1.5
    PDX2: float = -0.04
    PEX1: float = 0.7
    PEX2: float = -0.17
    PEX3: float = 0.023
    PEX4: float = -0.14
    PKX1: float = 30.7
    PKX2: float = 0.27
    PKX3: float = 0.13
    PHX1: float = 0
    PHX2: float = 0
    PVX1: float = 0
    PVX2: float = 0
    RBX1: float = 17.4
    RBX2: float = 12.9
    RBX3: float = 1.2
    RCX1: float = 1.1
    REX1: float = 0
    REX2: float = 0
    RHX1: float = 0.001
    PCY1: float = 1.5
    PDY1: float = 1.2
    PDY2: float = -0.09
    PDY3: float = 0.8
    PEY1: float = 0.1
    PEY2: float = -1.2
    PEY3: float = 0.05
    PEY4: float = -8.1
    PEY5: float = 0.3
    PKY1: float = -75.5
    PKY2: float = 4.65
    PKY3: float = -0.6
    PKY4: float = 2
    PKY5: float = 0.2
    PKY6: float = 0.7
    PKY7: float = -0.1
    PHY1: float = 0.003
    PHY2: float = -0.0006
    PVY1: float = 0.04
    PVY2: float = -0.02
    PVY3: float = -0.97
    PVY4: float = -0.41
    RBY1: float = 20.6
    RBY2: float = -23.5
    RBY3: float = 0.001
    RBY4: float = 2
    RCY1: float = 1
    REY1: float = 0
    REY2: float = 0
    RHY1: float = -0.02
    RHY2: float = 0
    RVY1: float = 0.16
    RVY2: float = 0.03
    RVY3: float = 27.5
    RVY4: float = -29.7
    RVY5: float = 0.03
    RVY6: float = 7.5
    LCX: float = 1
    LMUX: float = 0.97
    LEX: float = 1
    LKX: float = 1
    LHX: float = 1
    LVX: float = 1
    LCY: float = 1
    LMUY: float = 0.97
    LEY: float = 1
    LKY: float = 1
    LKYG: float = 1
    LHY: float = 1
    LVY: float = 1
    LXAL: float = 1
    LYKA: float = 1
    LVYKA: float = 1


@dataclass(frozen=True, slots=True)
class State:
    Fz: float
    kappa: float
    alpha_public: float
    gamma: float


@dataclass(frozen=True, slots=True)
class Reference:
    Fx0: float
    Fy0: float
    Gxa: float
    Gyk: float
    SVyk: float
    Fx: float
    Fy: float


def phase(B: float, C: float, E: float, u: float) -> float:
    """DES-008 H(B,C,E,u), four independent mathematical arguments."""
    return C * atan(B * u - E * (B * u - atan(B * u)))


def derive(p: Parameters, state: State) -> Reference:
    """Evaluate frozen algebra independently, including copysign at zero."""
    Fz, kappa, alpha, s = state.Fz, state.kappa, -state.alpha_public, sin(state.gamma)
    F0 = p.LFZO * p.FNOMIN
    dfz = (Fz - F0) / F0
    SHx = (p.PHX1 + p.PHX2 * dfz) * p.LHX
    SVx = Fz * (p.PVX1 + p.PVX2 * dfz) * p.LVX * p.LMUX
    kx = kappa + SHx
    Cx = p.PCX1 * p.LCX
    Dx = (p.PDX1 + p.PDX2 * dfz) * p.LMUX * Fz
    Ex = (p.PEX1 + p.PEX2 * dfz + p.PEX3 * dfz**2) * (1 - p.PEX4 * copysign(1, kx)) * p.LEX
    Kx = Fz * (p.PKX1 + p.PKX2 * dfz) * exp(p.PKX3 * dfz) * p.LKX
    Fx0 = Dx * sin(phase(Kx / (Cx * Dx), Cx, Ex, kx)) + SVx
    Kyg0 = Fz * (p.PKY6 + p.PKY7 * dfz) * p.LKYG
    SVyg = Fz * (p.PVY3 + p.PVY4 * dfz) * s * p.LKYG * p.LMUY
    SVy = Fz * (p.PVY1 + p.PVY2 * dfz) * p.LVY * p.LMUY + SVyg
    Ky = (p.PKY1 * F0 * (1 - p.PKY3 * abs(s))
          * sin(p.PKY4 * atan(Fz / ((p.PKY2 + p.PKY5 * s**2) * F0))) * p.LKY)
    SHy = (p.PHY1 + p.PHY2 * dfz) * p.LHY + (Kyg0 * s - SVyg) / Ky
    Cy = p.PCY1 * p.LCY
    Dy = (p.PDY1 + p.PDY2 * dfz) * (1 - p.PDY3 * s**2) * p.LMUY * Fz
    ay = alpha + SHy
    Ey = ((p.PEY1 + p.PEY2 * dfz)
          * (1 + p.PEY5 * s**2 - (p.PEY3 + p.PEY4 * s) * copysign(1, ay)) * p.LEY)
    Fy0 = Dy * sin(phase(Ky / (Cy * Dy), Cy, Ey, ay)) + SVy
    Bxa = (p.RBX1 + p.RBX3 * s**2) * cos(atan(p.RBX2 * kappa)) * p.LXAL
    Exa = p.REX1 + p.REX2 * dfz
    Gxa = cos(phase(Bxa, p.RCX1, Exa, alpha + p.RHX1)) / cos(phase(Bxa, p.RCX1, Exa, p.RHX1))
    mu_combined = (p.PDY1 + p.PDY2 * dfz) / (1 + p.PDY3 * s**2) * p.LMUY
    DVyk = mu_combined * Fz * (p.RVY1 + p.RVY2 * dfz + p.RVY3 * s) * cos(atan(p.RVY4 * alpha))
    SVyk = DVyk * sin(p.RVY5 * atan(p.RVY6 * kappa)) * p.LVYKA
    SHyk = p.RHY1 + p.RHY2 * dfz
    Eyk = p.REY1 + p.REY2 * dfz
    Byk = (p.RBY1 + p.RBY4 * s**2) * cos(atan(p.RBY2 * (alpha - p.RBY3))) * p.LYKA
    Gyk = cos(phase(Byk, p.RCY1, Eyk, kappa + SHyk)) / cos(phase(Byk, p.RCY1, Eyk, SHyk))
    return Reference(Fx0, Fy0, Gxa, Gyk, SVyk, Gxa * Fx0, Gyk * Fy0 + SVyk)


def main() -> None:
    states = (State(4200, 0, 0.12, 0.21), State(2400, 0.08, 0, 0),
              State(3900, 0.11, 0.09, 0.18), State(2700, -0.07, -0.08, -0.16))
    for state in states:
        ref = derive(Parameters(), state)
        print(f"state Fz={state.Fz}, kappa={state.kappa}, alpha_public={state.alpha_public}, gamma={state.gamma}")
        print(f"Fx0={ref.Fx0:.17g}, Fy0={ref.Fy0:.17g}, Fx={ref.Fx:.17g}, Fy={ref.Fy:.17g}")
        print(f"Gxa={ref.Gxa:.17g}, Gyk={ref.Gyk:.17g}, SVyk={ref.SVyk:.17g}")


if __name__ == "__main__":
    main()
