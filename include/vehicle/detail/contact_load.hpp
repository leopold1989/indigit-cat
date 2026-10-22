#pragma once
#include "vehicle/detail/positive_bound.hpp"
#include <array>
#include <cmath>
#include <stdexcept>

namespace vehicle::detail {
struct ContactLoadInput {
    double normalN, frontFraction, heightOverWheelbase, stiffnessN;
    std::array<double, 2> slip, friction;
};
struct ContactLoadRoot {
    double frontN, rearN, normalizedResidual, derivativeLower;
    unsigned evaluations;
};
inline ContactLoadRoot solveContactLoad(const ContactLoadInput& p, double tolerance = 1e-13) {
    const auto reject = [](const char* code) { throw std::domain_error(code); };
    for (double x : {p.normalN, p.frontFraction, p.heightOverWheelbase, p.stiffnessN,
                     p.slip[0], p.slip[1], p.friction[0], p.friction[1], tolerance})
        if (!std::isfinite(x))
            reject("LoadNonFinite");
    if (!(p.normalN > 0 && p.frontFraction > 0 && p.frontFraction < 1 &&
          p.heightOverWheelbase >= 0 && p.stiffnessN > 0 && p.friction[0] > 0 && p.friction[1] > 0))
        reject("NonPositiveAxleLoad");
    if (!(tolerance > 0))
        reject("LoadRootUnresolved: tolerance unrepresentable");
    const double dmin = 1 - bound::mul(bound::up(p.heightOverWheelbase), bound::add(p.friction[0], p.friction[1]));
    if (!(dmin > 0))
        reject("LoadUniquenessNotProven");
    const double lowerDerivative = bound::lower(dmin);
    unsigned evaluations = 0;
    const auto residual = [&](double x) {
        ++evaluations;
        double force = 0;
        for (std::size_t a = 0; a < 2; ++a) {
            const double n = p.normalN * (a == 0 ? x : 1 - x);
            if ((a == 0 && x == 0) || (a == 1 && x == 1))
                continue; // Mathematical one-sided endpoint only.
            if (!(n > 0))
                reject("LoadNonFinite: interior load underflow");
            const double limit = p.friction[a] * n;
            const double numerator = p.stiffnessN * p.slip[a];
            if (!(std::isfinite(limit) && limit > 0 && std::isfinite(numerator)) ||
                (p.slip[a] != 0 && numerator == 0))
                reject("LoadNonFinite");
            const double z = numerator / limit;
            if (!std::isfinite(z) || (numerator != 0 && z == 0))
                reject("LoadNonFinite: tire argument");
            force += limit * std::tanh(z);
        }
        const double value = (x - p.frontFraction) + p.heightOverWheelbase * (force / p.normalN);
        if (!std::isfinite(value))
            reject("LoadNonFinite");
        return value;
    };
    if (!(residual(0) < 0 && residual(1) > 0))
        reject("NoPositiveLoadRoot");
    double lo = 0, hi = 1, x = p.frontFraction;
    while (evaluations < 80) {
        const double r = residual(x);
        if (std::abs(r) <= std::min(1e-10, tolerance) * lowerDerivative) {
            const double nf = p.normalN * x, nr = p.normalN - nf;
            if (!(nf > 0 && nr > 0 && std::isfinite(nf) && std::isfinite(nr)))
                reject("NonPositiveAxleLoad");
            return {nf, nr, r, lowerDerivative, evaluations};
        }
        if (r < 0)
            lo = x;
        else
            hi = x;
        x = lo + (hi - lo) * .5;
        if (x == lo || x == hi)
            reject("LoadRootUnresolved: floating point stagnation");
    }
    reject("LoadRootUnresolved: 80 residual evaluations");
    return {}; // unreachable
}
} // namespace vehicle::detail
