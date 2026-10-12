#include "vehicle/cycle.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace vehicle::cycle {
namespace {

double output(long double value) {
    if (!std::isfinite(value) || std::abs(value) > std::numeric_limits<double>::max())
        throw std::overflow_error("cycle energy: non-finite result");
    return static_cast<double>(value);
}

// Roots of C*v^2+B*v+D, scaled before forming the discriminant.
// The q formulation avoids cancellation for widely separated real roots.
void splitAtRoots(std::vector<long double>& cuts, long double v0, long double dv,
                  long double c, long double b, long double d) {
    if (dv == 0)
        return;
    const auto add = [&](long double v) {
        const long double u = (v - v0) / dv;
        if (u > 0 && u < 1)
            cuts.push_back(u);
    };
    const long double scale = std::max({std::abs(c), std::abs(b), std::abs(d)});
    if (scale == 0)
        return;
    c /= scale;
    b /= scale;
    d /= scale;
    if (c == 0) {
        if (b != 0)
            add(-d / b);
        return;
    }
    const long double discriminant = std::fma(b, b, -4 * c * d);
    if (discriminant < 0)
        return;
    const long double q = -0.5L * (b + std::copysign(std::sqrt(discriminant), b));
    if (q == 0)
        add(-b / (2 * c));
    else {
        add(q / c);
        add(d / q);
    }
}

} // namespace

CycleEnergy tractiveEnergy(const SpeedTrace& trace, const RoadLoad& roadLoad) {
    if (!std::isfinite(roadLoad.aN) || !std::isfinite(roadLoad.bNsPerM) ||
        !std::isfinite(roadLoad.cNs2PerM2) || !std::isfinite(roadLoad.equivalentMassKg) ||
        roadLoad.equivalentMassKg <= 0)
        throw std::invalid_argument("cycle energy: finite A/B/C and positive finite mass required");
    if (trace.timeS.size() < 2 || trace.timeS.size() != trace.speedMps.size())
        throw std::invalid_argument("cycle energy: at least two paired time/speed samples required");
    for (std::size_t i = 0; i < trace.timeS.size(); ++i) {
        if (!std::isfinite(trace.timeS[i]) || !std::isfinite(trace.speedMps[i]) || trace.speedMps[i] < 0 ||
            (i > 0 && trace.timeS[i] <= trace.timeS[i - 1]))
            throw std::invalid_argument("cycle energy: finite increasing times and nonnegative speeds required");
    }

    long double positive = 0, negative = 0, distance = 0;
    const long double a = roadLoad.aN, b = roadLoad.bNsPerM, c = roadLoad.cNs2PerM2;
    for (std::size_t i = 1; i < trace.timeS.size(); ++i) {
        const long double dt = static_cast<long double>(trace.timeS[i]) - trace.timeS[i - 1];
        const long double v0 = trace.speedMps[i - 1], v1 = trace.speedMps[i], dv = v1 - v0;
        const long double inertia = roadLoad.equivalentMassKg * (dv / dt);
        const long double d = a + inertia;
        if (!std::isfinite(dt) || !std::isfinite(inertia) || !std::isfinite(d))
            throw std::overflow_error("cycle energy: non-finite interval");
        distance += (v0 / 2 + v1 / 2) * dt;
        if (v0 == 0 && v1 == 0)
            continue; // Road load is gated at rest, P=0.

        // Normalized local time u in [0,1]. Endpoint v=0 roots need no cut.
        std::vector<long double> cuts{0, 1};
        splitAtRoots(cuts, v0, dv, c, b, d);
        std::sort(cuts.begin(), cuts.end());
        cuts.erase(std::unique(cuts.begin(), cuts.end()), cuts.end());
        for (std::size_t j = 1; j < cuts.size(); ++j) {
            const long double half = (cuts[j] - cuts[j - 1]) / 2;
            const long double mid = cuts[j - 1] + half;
            const long double offset = std::sqrt(3.0L / 5) * half;
            const std::array<long double, 3> nodes{mid - offset, mid, mid + offset};
            constexpr std::array<long double, 3> weights{5.0L / 9, 8.0L / 9, 5.0L / 9};
            long double integral = 0;
            for (std::size_t k = 0; k < nodes.size(); ++k) {
                const long double u = nodes[k], v = (1 - u) * v0 + u * v1;
                const long double power = std::fma(std::fma(c, v, b), v, d) * v;
                integral += weights[k] * power;
            }
            // Three-point Gauss-Legendre is exact for the cubic P(u).
            const long double energy = integral * half * dt;
            if (!std::isfinite(energy))
                throw std::overflow_error("cycle energy: non-finite interval energy");
            if (energy >= 0)
                positive += energy;
            else
                negative += energy;
        }
    }
    const double distanceM = output(distance);
    if (distanceM == 0)
        throw std::invalid_argument("cycle energy: zero distance");
    return {output(positive), output(negative), distanceM,
            output(static_cast<long double>(trace.timeS.back()) - trace.timeS.front()),
            output(positive / distance)};
}

} // namespace vehicle::cycle
