#include "scene_measured_slice.hpp"

#include <algorithm>
#include <cmath>

namespace vehicle::desktop {
std::optional<MeasuredSlice> prepareMeasuredSlice(const std::shared_ptr<const vehicle::flow_io::MeanFlow>& field,
                                                  const std::function<bool()>& cancelled) {
    MeasuredSlice slice;
    slice.field = field;
    slice.displayScale = std::min(10. / (field->x.back() - field->x.front()), 2.6 / (field->z.back() - field->z.front()));
    if (std::abs(field->yM) > 0)
        slice.displayScale = std::min(slice.displayScale, 2.8 / std::abs(field->yM));
    slice.durationS = field->maxSpeed > 0 ? std::min(2., (field->x.back() - field->x.front()) / field->maxSpeed) : 1.;
    // Bounded display samples and traces are prepared once, never in paint.
    const auto strideX = std::max<std::size_t>(1, (field->x.size() + 95) / 96);
    const auto strideZ = std::max<std::size_t>(1, (field->z.size() + 63) / 64);
    for (std::size_t iz = 0; iz < field->z.size(); iz += strideZ)
        for (std::size_t ix = 0; ix < field->x.size(); ix += strideX) {
            const auto i = iz * field->x.size() + ix;
            if (field->valid[i])
                slice.glyphs.push_back({field->x[ix], field->z[iz], std::hypot(field->u[i], field->w[i])});
            else
                slice.maskedGlyphs.push_back({field->x[ix], field->z[iz]});
        }
    for (int iz = 0; iz < 18; ++iz) {
        const double z = field->z.front() + (field->z.back() - field->z.front()) * (iz + .5) / 18.;
        for (double fraction : {.02, .50, .98}) {
            if (cancelled())
                return std::nullopt;
            slice.traces.push_back(vehicle::flow_io::trace(*field,
                                                           {field->x.front() + (field->x.back() - field->x.front()) * fraction, z}, slice.durationS, 512));
        }
    }
    if (cancelled())
        return std::nullopt;
    return slice;
}
} // namespace vehicle::desktop
