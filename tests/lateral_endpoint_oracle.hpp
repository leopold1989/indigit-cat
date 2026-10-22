#pragma once

#include "vehicle/extended.hpp"
#include <array>

namespace endpoint_test {
using Pair = std::array<double, 2>;
// DES O4 affine matrix polynomial, independent of production derivatives/RK4.
inline Pair matrixStep(const vehicle::ExtendedConfig& c, Pair initial, double vx,
                       double dt, double appliedY = 0, double appliedMz = 0) {
    const auto& p = c.lateralAssumed;
    const double m = c.base.massKg + c.payloadKg, iz = p.yawInertiaKgM2;
    const double a = p.frontAxleToCgM, b = p.rearAxleToCgM;
    const double cf = p.frontCorneringStiffnessNPerRad, cr = p.rearCorneringStiffnessNPerRad;
    const std::array<Pair, 2> matrix{{{-(cf + cr) / (m * vx), (b * cr - a * cf) / (m * vx) - vx},
                                      {(b * cr - a * cf) / (iz * vx), -(a * a * cf + b * b * cr) / (iz * vx)}}};
    const auto multiply = [&](Pair v) -> Pair {
        return {matrix[0][0] * v[0] + matrix[0][1] * v[1],
                matrix[1][0] * v[0] + matrix[1][1] * v[1]};
    };
    auto term = multiply(initial);
    term[0] += (cf * c.steerAngleRad + appliedY) / m;
    term[1] += (a * cf * c.steerAngleRad + appliedMz) / iz;
    Pair result = initial;
    double weight = 1;
    for (int order = 1; order <= 4; ++order) {
        weight *= dt / order;
        for (std::size_t j = 0; j < 2; ++j)
            result[j] += weight * term[j];
        term = multiply(term);
    }
    return result;
}
// Body +Y contact force in N, retaining the historical lateral a/b geometry.
inline double contactY(const vehicle::ExtendedConfig& c, double vx, Pair state) {
    const auto& p = c.lateralAssumed;
    return p.frontCorneringStiffnessNPerRad * (c.steerAngleRad - (state[0] + p.frontAxleToCgM * state[1]) / vx) +
           p.rearCorneringStiffnessNPerRad * (p.rearAxleToCgM * state[1] - state[0]) / vx;
}
} // namespace endpoint_test
