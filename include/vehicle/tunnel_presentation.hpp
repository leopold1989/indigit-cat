#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <span>
#include <stdexcept>

namespace vehicle::display {
enum class TunnelMode { RoadSimulation,
                        MeasuredSlice };
// Source and scene frames are right handed. Rz(pi), then a positive uniform
// display scale and translation; source values and units remain unchanged.
inline std::array<double, 3> sourceToTunnelPoint(const std::array<double, 3>& point,
                                                 const std::array<double, 3>& sourceOrigin, double scale, const std::array<double, 3>& displayOrigin) {
    return {displayOrigin[0] - (point[0] - sourceOrigin[0]) * scale,
            displayOrigin[1] - (point[1] - sourceOrigin[1]) * scale,
            displayOrigin[2] + (point[2] - sourceOrigin[2]) * scale};
}
inline bool bodyInspectionAllowed(bool windTunnel, TunnelMode mode, bool smokeOnly) {
    return !windTunnel || (mode != TunnelMode::MeasuredSlice && !smokeOnly);
}
struct TraceCursor {
    std::size_t index;
    double fraction;
};
inline std::optional<TraceCursor> traceCursor(std::span<const double> times, double timeS) {
    if (times.empty())
        return std::nullopt;
    const auto it = std::upper_bound(times.begin(), times.end(), timeS);
    if (it == times.begin())
        return TraceCursor{0, 0};
    if (it == times.end())
        return TraceCursor{times.size() - 1, 0};
    const auto index = static_cast<std::size_t>(it - times.begin() - 1);
    return TraceCursor{index, (timeS - times[index]) / (times[index + 1] - times[index])};
}
// Assumed visual rad/s scale; never a calibrated device RPM.
inline double fanVisualRate(double x, double y) {
    if (!std::isfinite(x) || !std::isfinite(y))
        throw std::invalid_argument("nonfinite fan velocity");
    return std::min(12., .25 * std::hypot(x, y));
}
class FanPhase {
  public:
    double update(double timeS, double x, double y) {
        if (!std::isfinite(timeS) || timeS < 0)
            throw std::invalid_argument("invalid fan time");
        const double rate = fanVisualRate(x, y);
        if (last_ && timeS >= *last_)
            phase_ = std::fmod(phase_ + (timeS - *last_) * rate, 2 * std::acos(-1.));
        else
            phase_ = 0;
        last_ = timeS;
        return phase_;
    }
    void reset() {
        last_.reset();
        phase_ = 0;
    }

  private:
    std::optional<double> last_;
    double phase_ = 0;
};
class SliceClock {
  public:
    bool playing = false;
    double timeS = 0;
    void advance(double dt) {
        if (!std::isfinite(dt) || dt < 0)
            throw std::invalid_argument("invalid display elapsed time");
        if (playing)
            timeS += dt;
    }
    void reset() {
        timeS = 0;
        playing = false;
    }
};
} // namespace vehicle::display
