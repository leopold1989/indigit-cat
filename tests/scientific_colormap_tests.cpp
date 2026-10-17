#include "vehicle/scientific_colormap.hpp"

#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace s = vehicle::display::scientific;
void require(bool value, const char* message) {
    if (!value)
        throw std::runtime_error(message);
}
void close(double actual, double expected) {
    require(std::isfinite(actual) && std::abs(actual - expected) < 1e-12, "normalization mismatch");
}
void roundTrip(s::Scale scale) {
    double previous = -1;
    for (int i = 0; i <= 100; ++i) {
        const double u = i / 100.;
        const double value = s::valueAt(scale, u);
        require(std::isfinite(value), "legend produced nonfinite value");
        const auto mapped = s::map(value, scale);
        require(mapped.status == s::Status::Valid, "legend value out of range");
        close(mapped.fraction, u);
        require(mapped.fraction >= previous, "nonmonotonic normalization");
        require(mapped.color == s::lookup(mapped.fraction), "sample and LUT diverged");
        previous = mapped.fraction;
    }
}
int main(int argc, char** argv) {
    try {
        require(argc == 2, "expected test name");
        const std::string name = argv[1];
        const double max = std::numeric_limits<double>::max();
        const double nan = std::numeric_limits<double>::quiet_NaN();
        const double inf = std::numeric_limits<double>::infinity();
        if (name == "range") {
            for (const auto range : {s::makeScale(-20, 80), s::makeScale(-80, -10), s::makeScale(5, 17),
                                     s::makeScale(-20, 80, s::RangePolicy::Linear)})
                roundTrip(range);
            const auto scale = s::makeScale(-20, 80);
            require(scale.zeroCentered && scale.midpoint == 0, "missing physical zero center");
            close(s::map(0, scale).fraction, .5);
            require(s::map(-20, scale).color != s::map(80, scale).color, "end colors indistinguishable");
            close(s::makeScale(-20, 80, s::RangePolicy::Linear).midpoint, 30);
        } else if (name == "constant") {
            for (double value : {-max, -100., 0., 42., max}) {
                const auto scale = s::makeScale(value, value);
                require(scale.valid() && scale.constant() && scale.midpoint == value, "constant actual value lost");
                const auto mapped = s::map(value, scale);
                require(mapped.status == s::Status::Valid && mapped.color == s::lookup(.5), "constant not neutral");
                close(mapped.fraction, .5);
                require(s::valueAt(scale, 0) == value && s::valueAt(scale, 1) == value, "fabricated constant range");
            }
        } else if (name == "invalid") {
            const auto scale = s::makeScale(-10, 20);
            require(s::map(std::nullopt, scale).status == s::Status::Missing, "missing became zero");
            for (double value : {nan, inf, -inf})
                require(s::map(value, scale).status == s::Status::Invalid, "nonfinite sample accepted");
            for (const auto invalid : {s::makeScale(5, -5), s::makeScale(nan, 1), s::makeScale(0, inf)}) {
                require(!invalid.valid(), "invalid range accepted");
                require(s::map(0, invalid).status == s::Status::Invalid, "invalid range normalized");
                require(!std::isfinite(s::valueAt(invalid, .5)), "invalid range produced plausible legend");
            }
            const auto below = s::map(-11, scale), above = s::map(21, scale);
            require(below.status == s::Status::BelowRange && below.fraction == 0, "below-range not explicit");
            require(above.status == s::Status::AboveRange && above.fraction == 1, "above-range not explicit");
            require(s::map(41, s::makeScale(42, 42)).status == s::Status::BelowRange, "constant underflow hidden");
            require(s::map(43, s::makeScale(42, 42)).status == s::Status::AboveRange, "constant overflow hidden");
        } else if (name == "extreme") {
            roundTrip(s::makeScale(-max, max));
            roundTrip(s::makeScale(-max, max, s::RangePolicy::Linear));
            roundTrip(s::makeScale(-max, max / 3, s::RangePolicy::Linear));
            roundTrip(s::makeScale(max / 2, max));
            const auto adjacent = s::makeScale(std::nextafter(max, 0.), max);
            close(s::map(adjacent.minimum, adjacent).fraction, 0);
            close(s::map(adjacent.maximum, adjacent).fraction, 1);
            const auto tiny = s::makeScale(0, std::numeric_limits<double>::denorm_min());
            close(s::map(tiny.maximum, tiny).fraction, 1);
        } else
            throw std::runtime_error("unknown test");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
