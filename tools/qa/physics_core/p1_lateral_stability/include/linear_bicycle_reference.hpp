#pragma once

// Independent linear bicycle reference for PHYS-CORE-1218-P1.
// This header does not include any vehicle header and does not call
// lateral::advance. Parameters used by the audit are assumed.
//
// Body X forward, Y left, Z up. State x = [v_y, r]^T.
// Slip angles: alpha_f = delta - (v_y + a r) / v_x
//              alpha_r = (b r - v_y) / v_x
// Axle forces: F_yf = C_f alpha_f, F_yr = C_r alpha_r
// Dynamics: m (v_y_dot + v_x r) = F_yf + F_yr + F_y
//           I_z r_dot = a F_yf - b F_yr + M_z
// With v_x, delta, F_y and M_z constant on a piece,
// x_dot = A x + g.

#include <cmath>
#include <complex>
#include <limits>
#include <stdexcept>

namespace p1ref {

struct Plant {
    long double massKg;
    long double yawInertiaKgM2;
    long double frontAxleToCgM;
    long double rearAxleToCgM;
    long double frontCorneringNPerRad;
    long double rearCorneringNPerRad;
};

struct Affine {
    long double a00, a01, a10, a11;
    long double g0, g1;
};

struct State {
    long double lateralVelocityMps;
    long double yawRateRadS;
};

struct EigenPair {
    std::complex<long double> first;
    std::complex<long double> second;
    long double trace;
    long double determinant;
    long double discriminant;
};

inline Affine affineSystem(const Plant& p, long double speedMps, long double steerRad,
                           long double lateralForceN, long double yawMomentNm) {
    if (!(speedMps > 0)) {
        throw std::invalid_argument("reference speed must be positive");
    }
    const long double vx = speedMps;
    const long double m = p.massKg;
    const long double iz = p.yawInertiaKgM2;
    const long double a = p.frontAxleToCgM;
    const long double b = p.rearAxleToCgM;
    const long double cf = p.frontCorneringNPerRad;
    const long double cr = p.rearCorneringNPerRad;
    const long double yawArm = a * cf - b * cr;
    Affine system;
    system.a00 = -(cf + cr) / (m * vx);
    system.a01 = -yawArm / (m * vx) - vx;
    system.a10 = -yawArm / (iz * vx);
    system.a11 = -(a * a * cf + b * b * cr) / (iz * vx);
    system.g0 = cf * steerRad / m + lateralForceN / m;
    system.g1 = a * cf * steerRad / iz + yawMomentNm / iz;
    return system;
}

inline EigenPair eigenvalues(const Affine& system) {
    const long double trace = system.a00 + system.a11;
    const long double determinant = system.a00 * system.a11 - system.a01 * system.a10;
    const long double discriminant = trace * trace - 4.0L * determinant;
    const std::complex<long double> root = std::sqrt(std::complex<long double>(discriminant, 0));
    const std::complex<long double> halfTrace(trace / 2.0L, 0);
    EigenPair pair;
    pair.first = halfTrace + root / 2.0L;
    pair.second = halfTrace - root / 2.0L;
    pair.trace = trace;
    pair.determinant = determinant;
    pair.discriminant = discriminant;
    return pair;
}

inline bool asymptoticallyStable(const EigenPair& pair) {
    return pair.first.real() < 0.0L && pair.second.real() < 0.0L;
}

inline long double understeerGradient(const Plant& p) {
    const long double wheelbase = p.frontAxleToCgM + p.rearAxleToCgM;
    return (p.massKg / wheelbase) * (p.rearAxleToCgM / p.frontCorneringNPerRad -
                                      p.frontAxleToCgM / p.rearCorneringNPerRad);
}

// Infinite when K >= 0. Finite only for oversteer.
inline long double criticalSpeedMps(const Plant& p) {
    const long double gradient = understeerGradient(p);
    if (!(gradient < 0.0L)) {
        return std::numeric_limits<long double>::infinity();
    }
    const long double wheelbase = p.frontAxleToCgM + p.rearAxleToCgM;
    return std::sqrt(wheelbase / -gradient);
}

// Classical order-4 Runge-Kutta stability function.
inline std::complex<long double> rk4Factor(std::complex<long double> z) {
    const auto z2 = z * z;
    const auto z3 = z2 * z;
    const auto z4 = z3 * z;
    return 1.0L + z + z2 / 2.0L + z3 / 6.0L + z4 / 24.0L;
}

inline long double rk4SpectralRadius(const EigenPair& pair, long double stepS) {
    const long double first = std::abs(rk4Factor(pair.first * stepS));
    const long double second = std::abs(rk4Factor(pair.second * stepS));
    return first > second ? first : second;
}

// Smallest equal-substep count that puts every decaying mode inside |R| <= 1.
// Eigenvalues with a positive real part are physical instability and are not
// asked to satisfy |R| <= 1.
inline int decayingModeSubsteps(const EigenPair& pair, long double stepS) {
    auto inside = [&](int count) {
        const long double dt = stepS / static_cast<long double>(count);
        for (const auto lambda : {pair.first, pair.second}) {
            if (lambda.real() > 0.0L) {
                continue;
            }
            if (std::abs(rk4Factor(lambda * dt)) > 1.0L + 1.0e-9L) {
                return false;
            }
        }
        return true;
    };
    for (int count = 1; count <= 100000; ++count) {
        if (inside(count)) {
            return count;
        }
    }
    return -1;
}

// Negative-real intercept of the classical RK4 absolute-stability region.
// Returns the negative z where |R(z)| crosses 1.
inline long double rk4NegativeRealBoundary() {
    auto magnitude = [](long double z) {
        return std::abs(rk4Factor(std::complex<long double>(z, 0)));
    };
    long double inside = -0.1L;
    long double outside = -4.0L;
    if (!(magnitude(inside) <= 1.0L && magnitude(outside) >= 1.0L)) {
        throw std::runtime_error("RK4 real-axis stability bracket is invalid");
    }
    for (int i = 0; i < 80; ++i) {
        const long double mid = 0.5L * (inside + outside);
        if (magnitude(mid) <= 1.0L) {
            inside = mid;
        } else {
            outside = mid;
        }
    }
    return 0.5L * (inside + outside);
}

struct Mat3 {
    long double m[3][3];
};

inline Mat3 mat3Zero() {
    Mat3 out{};
    return out;
}

inline Mat3 mat3Identity() {
    Mat3 out = mat3Zero();
    out.m[0][0] = out.m[1][1] = out.m[2][2] = 1.0L;
    return out;
}

inline Mat3 mat3Add(const Mat3& left, const Mat3& right) {
    Mat3 out;
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            out.m[i][j] = left.m[i][j] + right.m[i][j];
        }
    }
    return out;
}

inline Mat3 mat3Scale(const Mat3& in, long double scale) {
    Mat3 out;
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            out.m[i][j] = in.m[i][j] * scale;
        }
    }
    return out;
}

inline Mat3 mat3Mul(const Mat3& left, const Mat3& right) {
    Mat3 out = mat3Zero();
    for (int i = 0; i < 3; ++i) {
        for (int k = 0; k < 3; ++k) {
            const long double lik = left.m[i][k];
            for (int j = 0; j < 3; ++j) {
                out.m[i][j] += lik * right.m[k][j];
            }
        }
    }
    return out;
}

inline long double mat3Norm(const Mat3& in) {
    long double norm = 0;
    for (int i = 0; i < 3; ++i) {
        long double row = 0;
        for (int j = 0; j < 3; ++j) {
            row += std::abs(in.m[i][j]);
        }
        if (row > norm) {
            norm = row;
        }
    }
    return norm;
}

// Scaling-and-squaring exponential. Used as the piecewise-constant reference.
inline Mat3 mat3Exp(Mat3 in) {
    int squares = 0;
    while (mat3Norm(in) > 0.5L && squares < 64) {
        in = mat3Scale(in, 0.5L);
        ++squares;
    }
    Mat3 sum = mat3Identity();
    Mat3 term = mat3Identity();
    for (int k = 1; k <= 40; ++k) {
        term = mat3Scale(mat3Mul(term, in), 1.0L / static_cast<long double>(k));
        sum = mat3Add(sum, term);
    }
    for (int i = 0; i < squares; ++i) {
        sum = mat3Mul(sum, sum);
    }
    return sum;
}

// Exact state at t for constant (v_x, steer, external load) on the linear model.
inline State exactAt(const Plant& plant, long double speedMps, long double steerRad,
                     long double lateralForceN, long double yawMomentNm, State state,
                     long double timeS) {
    const Affine system = affineSystem(plant, speedMps, steerRad, lateralForceN, yawMomentNm);
    Mat3 augmented = mat3Zero();
    augmented.m[0][0] = system.a00;
    augmented.m[0][1] = system.a01;
    augmented.m[0][2] = system.g0;
    augmented.m[1][0] = system.a10;
    augmented.m[1][1] = system.a11;
    augmented.m[1][2] = system.g1;
    const Mat3 transition = mat3Exp(mat3Scale(augmented, timeS));
    State out;
    out.lateralVelocityMps = transition.m[0][0] * state.lateralVelocityMps +
                             transition.m[0][1] * state.yawRateRadS + transition.m[0][2];
    out.yawRateRadS = transition.m[1][0] * state.lateralVelocityMps +
                      transition.m[1][1] * state.yawRateRadS + transition.m[1][2];
    return out;
}

} // namespace p1ref
