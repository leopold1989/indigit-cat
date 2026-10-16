#pragma once
#include "vehicle/display_geometry.hpp"
#include <stdexcept>
#include <string>

// Read-only imported LOCAL pressure loads. Never a solver force or full-body
// downforce. Body display datum: wheelbase midpoint projected on road z=0.
namespace vehicle::pressure {
using display::Point;
inline constexpr std::size_t maximumTriangles = 20000;
struct Triangle {
    Point a, b, c;
    double pressurePa = 0;
};
struct Field {
    std::string bodyId, geometryVersion, provenance, sourceReference;
    double gaugeReferencePa = 0, flowXMps = 0, flowYMps = 0, recordedTimeS = 0;
    Point referencePointM;
    std::vector<Triangle> triangles;
};
struct Result {
    Point forceN, momentNm;
    double minimumPa = 0, maximumPa = 0;
};
inline Point cross(Point a, Point b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline bool finite(Point p) {
    return std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z);
}
inline bool bounded(Point p) {
    return finite(p) && std::max({std::abs(p.x), std::abs(p.y), std::abs(p.z)}) <= 100;
}
inline Result integrate(const Field& f) {
    const auto require = [](bool ok, const char* text) { if (!ok) throw std::invalid_argument(text); };
    require(!f.bodyId.empty() && !f.geometryVersion.empty() && !f.sourceReference.empty(), "missing pressure metadata");
    require(f.provenance == "official_spec" || f.provenance == "measured" || f.provenance == "calibrated" || f.provenance == "estimated" || f.provenance == "assumed", "invalid provenance");
    require(std::isfinite(f.gaugeReferencePa) && f.gaugeReferencePa > 0 && std::isfinite(f.flowXMps) && std::isfinite(f.flowYMps) && std::isfinite(f.recordedTimeS) && f.recordedTimeS >= 0 && bounded(f.referencePointM), "invalid pressure case/reference");
    require(!f.triangles.empty() && f.triangles.size() <= maximumTriangles, "invalid pressure triangle count");
    Result result;
    result.minimumPa = result.maximumPa = f.triangles.front().pressurePa;
    for (const auto& t : f.triangles) {
        require(bounded(t.a) && bounded(t.b) && bounded(t.c) && std::isfinite(t.pressurePa) && std::abs(t.pressurePa) <= 1e8, "invalid pressure triangle values");
        const auto d = cross(t.b - t.a, t.c - t.a);
        const double twiceArea = std::hypot(d.x, d.y, d.z);
        require(std::isfinite(twiceArea) && twiceArea > 2e-12, "degenerate pressure triangle");
        // d/2 is solid-outward unit normal * area [m^2]. Gauge Pa * m^2 = N.
        const auto force = d * (-.5 * t.pressurePa);
        const auto center = (t.a + t.b + t.c) * (1. / 3);
        result.forceN = result.forceN + force;
        result.momentNm = result.momentNm + cross(center - f.referencePointM, force);
        require(finite(result.forceN) && finite(result.momentNm), "nonfinite pressure integral");
        result.minimumPa = std::min(result.minimumPa, t.pressurePa);
        result.maximumPa = std::max(result.maximumPa, t.pressurePa);
    }
    return result;
}
inline bool matches(const Field& f, display::BodyProfile profile, bool internal) {
    const auto& spec = display::bodyProfileSpec(profile);
    return !internal && f.bodyId == spec.id && f.geometryVersion == spec.version;
}
inline double colorFraction(double pa, const Result& r) {
    return r.maximumPa == r.minimumPa ? .5 : std::clamp((pa - r.minimumPa) / (r.maximumPa - r.minimumPa), 0., 1.);
}
} // namespace vehicle::pressure
