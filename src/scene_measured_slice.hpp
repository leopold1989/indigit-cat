#pragma once

#include "mean_flow_import.hpp"

#include <array>
#include <functional>
#include <memory>
#include <optional>
#include <vector>

namespace vehicle::desktop {
struct MeasuredSlice {
    std::shared_ptr<const vehicle::flow_io::MeanFlow> field;
    std::vector<vehicle::flow_io::TraceResult> traces;
    std::vector<std::array<double, 3>> glyphs;
    std::vector<std::array<double, 2>> maskedGlyphs;
    double displayScale = 1;
    double durationS = 0;
};

// The import worker supplies an already validated field. No partial trace set
// is published when cancellation interrupts preparation.
std::optional<MeasuredSlice> prepareMeasuredSlice(const std::shared_ptr<const vehicle::flow_io::MeanFlow>& field,
                                                  const std::function<bool()>& cancelled);
} // namespace vehicle::desktop
