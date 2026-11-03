#pragma once
#include "vehicle/display_geometry.hpp"

// Existing authored DISPLAY master. SI / B X forward, Y left, Z up.
// Shared patch order and callbacks for Qt and offline engineering inspection.
// Not a closed CFD boundary. No manufacturer data or dynamic mass geometry.
namespace vehicle::display {
inline constexpr const char* neutralBodyContract = "neutral-body-patches-1";
inline constexpr double neutralWheelX = 1.40;
inline constexpr double neutralWheelZ = .35;
template <class Visitor>
void visitNeutralBodyPatches(Visitor visit) {
    constexpr std::array<double, 4> ends{-2.35, -1.35, 1.02, 2.35};
    constexpr std::array<int, 3> counts{40, 96, 48};
    for (int band = 0; band < 3; ++band)
        for (int strip = 0; strip < 48; ++strip) {
            // Real cabin opening: no opaque bonnet sheet through the windows.
            if (band == 1 && strip >= 16 && strip < 32)
                continue;
            visit("body", counts[band], 1, [=](double u, double v) {
                const auto p = sedanBodySurface(ends[band] + (ends[band + 1] - ends[band]) * u, (strip + v) / 48.);
                return Point{p.x, p.y, p.z};
            });
        }
    visit("roof", 44, 28, [](double u, double v) {
        const auto p = sedanRoofPatch(u, v);
        return Point{p.x, p.y, p.z};
    });
    // Shared pure callbacks are also sampled by the envelope regression.
    visit("windshield", 26, 28, [](double u, double v) {
            const auto p=sedanWindshield(u,v); return Point{p.x,p.y,p.z}; }, true);
    visit("backlight", 26, 28, [](double u, double v) {
            const auto p=sedanBacklight(u,v); return Point{p.x,p.y,p.z}; }, true);
    for (double side : {-1., 1.}) {
        // Distinct front/rear panes leave an actual opaque B-pillar gap.
        for (int door = 0; door < 2; ++door)
            visit(side > 0 ? (door == 0 ? "window_FL" : "window_RL") : (door == 0 ? "window_FR" : "window_RR"), 28, 18, [=](double u, double v) {
                    const auto p=sedanSideWindow(u,v,door,side);
                    return Point{p.x,p.y,p.z}; }, true, side > 0);
    }
    for (double x : {-2.35, 2.35})
        visit(x > 0 ? "front_cap" : "rear_cap", 16, 48, [=](double u, double v) {
            const auto p=sedanBodySurface(x,v);
            const double edge=std::clamp(std::abs(p.y)/sedanWidth(x),0.,1.);
            const double bow=std::copysign(.035,x)*std::sin(pi*u)*(1-edge*edge);
            return Point{x+bow,p.y,.25+(p.z-.25)*u}; }, false, x > 0);
}
} // namespace vehicle::display
