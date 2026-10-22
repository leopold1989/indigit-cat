#pragma once
#include "vehicle/common/io.hpp"
#include <cmath>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace vehicle::app {
// Replay admission only, not a solver or scientific validation limit. Check
// before creating temporary outputs or executing any time integration.
inline void checkReplayBudget(double duration, double step, std::size_t rows,
                              std::optional<std::uint64_t> stop = {}) {
    if (!std::isfinite(duration) || duration <= 0 || !std::isfinite(step) || step <= 0)
        throw std::runtime_error("invalid replay duration/step");
    std::uint64_t count;
    if (stop) {
        count = *stop;
    } else {
        const double n = std::ceil(duration / step);
        if (!std::isfinite(n) || n >= common::replayRowLimit)
            throw std::runtime_error("replay exceeds sample budget");
        count = static_cast<std::uint64_t>(n);
        while (count && static_cast<double>(count - 1) * step >= duration)
            --count;
        while (static_cast<double>(count) * step < duration)
            ++count;
    }
    if (count >= common::replayRowLimit || count + 1 != rows)
        throw std::runtime_error("replay sample budget/record count mismatch");
}
} // namespace vehicle::app
