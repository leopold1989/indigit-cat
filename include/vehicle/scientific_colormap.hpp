#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <numeric>
#include <optional>

// Pure display API. No pressure integration, physics state, units conversion,
// Qt or external assets. The caller supplies one scalar quantity and its units.
namespace vehicle::display::scientific {
struct Color {
    float red, green, blue;
    bool operator==(const Color&) const = default;
};
// Original assumed blue/neutral/orange display choices, encoded RGB components.
// No perceptual-uniformity, colorimetric calibration or external LUT claim.
inline constexpr std::array<Color, 5> palette{{{.10f, .28f, .52f}, {.38f, .60f, .76f}, {.88f, .89f, .88f}, {.91f, .61f, .31f}, {.66f, .27f, .08f}}};
inline constexpr Color missingColor{.40f, .40f, .40f};
inline constexpr Color invalidColor{.75f, .20f, .60f};
enum class RangePolicy { ZeroWhenSpanning,
                         Linear };
enum class Status { Valid,
                    Missing,
                    Invalid,
                    BelowRange,
                    AboveRange };
struct Scale {
    double minimum = std::numeric_limits<double>::quiet_NaN();
    double maximum = std::numeric_limits<double>::quiet_NaN();
    double midpoint = std::numeric_limits<double>::quiet_NaN();
    bool zeroCentered = false;
    bool valid() const {
        return std::isfinite(minimum) && std::isfinite(maximum) && std::isfinite(midpoint) &&
               minimum <= midpoint && midpoint <= maximum &&
               (!zeroCentered || (minimum < 0 && maximum > 0 && midpoint == 0));
    }
    bool constant() const { return valid() && minimum == maximum; }
};
// Actual min/max are never expanded. Spanning zero uses two linear halves with
// zero at .5. One-sided data use their arithmetic midpoint; constants retain
// their actual value and map to neutral. Callers must label automatic ranges.
inline Scale makeScale(double minimum, double maximum, RangePolicy policy = RangePolicy::ZeroWhenSpanning) {
    if (!std::isfinite(minimum) || !std::isfinite(maximum) || minimum > maximum)
        return {};
    const bool zero = policy == RangePolicy::ZeroWhenSpanning && minimum < 0 && maximum > 0;
    return {minimum, maximum, zero ? 0. : std::midpoint(minimum, maximum), zero};
}
inline Color lookup(double fraction) {
    if (!std::isfinite(fraction))
        return invalidColor;
    const double at = std::clamp(fraction, 0., 1.) * (palette.size() - 1);
    const auto lo = std::min(static_cast<std::size_t>(at), palette.size() - 2);
    const float weight = static_cast<float>(at - lo);
    const auto a = palette[lo], b = palette[lo + 1];
    return {std::lerp(a.red, b.red, weight), std::lerp(a.green, b.green, weight), std::lerp(a.blue, b.blue, weight)};
}
struct Sample {
    Status status;
    // Missing/invalid use NaN, never a plausible zero-pressure fraction.
    double fraction;
    Color color;
};
namespace detail {
inline double fraction(double value, double low, double high) {
    const double span = high - low;
    // Only an opposite-sign, enormous finite span can overflow. Halving first
    // handles +/-DBL_MAX; finite tiny/adjacent spans use the unscaled path.
    return std::isfinite(span) ? (value - low) / span : (value / 2 - low / 2) / (high / 2 - low / 2);
}
} // namespace detail
inline Sample map(std::optional<double> value, const Scale& scale) {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    if (!value)
        return {Status::Missing, nan, missingColor};
    if (!std::isfinite(*value) || !scale.valid())
        return {Status::Invalid, nan, invalidColor};
    if (*value < scale.minimum)
        return {Status::BelowRange, 0., lookup(0)};
    if (*value > scale.maximum)
        return {Status::AboveRange, 1., lookup(1)};
    double u = .5;
    if (!scale.constant()) {
        if (scale.zeroCentered)
            u = *value <= 0 ? .5 * detail::fraction(*value, scale.minimum, 0)
                            : .5 + .5 * detail::fraction(*value, 0, scale.maximum);
        else
            u = detail::fraction(*value, scale.minimum, scale.maximum);
    }
    u = std::clamp(u, 0., 1.);
    return {Status::Valid, u, lookup(u)};
}
// Legend sampling is the inverse of map(). Both use this same Scale and LUT.
// Invalid inputs return NaN so a caller cannot silently label a missing value.
inline double valueAt(const Scale& scale, double fraction) {
    if (!scale.valid() || !std::isfinite(fraction) || fraction < 0 || fraction > 1)
        return std::numeric_limits<double>::quiet_NaN();
    if (scale.constant())
        return scale.minimum;
    if (scale.zeroCentered)
        return fraction <= .5 ? std::lerp(scale.minimum, 0., 2 * fraction)
                              : std::lerp(0., scale.maximum, 2 * fraction - 1);
    return std::lerp(scale.minimum, scale.maximum, fraction);
}
} // namespace vehicle::display::scientific
