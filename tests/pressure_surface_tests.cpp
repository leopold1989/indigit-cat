#include "vehicle/pressure_surface.hpp"
#include <iostream>
#include <limits>

int main() {
    namespace p = vehicle::pressure;
    try {
        p::Field f;
        f.bodyId = "original-fastback";
        f.geometryVersion = "modular-body-1";
        f.provenance = "assumed";
        f.gaugeReferencePa = 101325;
        f.sourceReference = "synthetic analytic patch, not vehicle data";
        f.referencePointM = {0, 1, 0};
        f.triangles = {{{0, 0, 1}, {1, 0, 1}, {0, 1, 1}, 100}};
        const auto check = [](bool ok) { if (!ok) throw std::runtime_error("pressure regression"); };
        const auto r = p::integrate(f);
        check(std::abs(r.forceN.z + 50) < 1e-12);
        check(std::abs(r.momentNm.x - 100. / 3) < 1e-12);
        check(std::abs(r.momentNm.y - 50. / 3) < 1e-12);
        check(p::colorFraction(100, r) == .5);
        std::swap(f.triangles[0].b, f.triangles[0].c);
        check(p::integrate(f).forceN.z == 50);
        f.triangles[0].pressurePa = -100;
        check(p::integrate(f).forceN.z == -50);
        check(!p::matches(f, vehicle::display::BodyProfile::Coupe, false));
        check(!p::matches(f, vehicle::display::BodyProfile::Fastback, true));
        check(!p::matches(f, vehicle::display::BodyProfile::Fastback, false));
        auto currentGeometry = f; // independent synthetic v2 fixture, not relabelled source data
        currentGeometry.geometryVersion = "modular-body-2";
        check(p::matches(currentGeometry, vehicle::display::BodyProfile::Fastback, false));
        check(!p::matches(currentGeometry, vehicle::display::BodyProfile::Coupe, false));
        check(!p::matches(currentGeometry, vehicle::display::BodyProfile::Fastback, true));
        check(p::integrate(currentGeometry).forceN == p::integrate(f).forceN);
        const auto rejects = [&](auto edit) {
            auto bad = f;
            edit(bad);
            bool failed = false;
            try {
                (void)p::integrate(bad);
            } catch (const std::exception&) {
                failed = true;
            }
            check(failed);
        };
        rejects([](auto& x) { x.triangles.clear(); });
        rejects([](auto& x) { x.triangles[0].b = x.triangles[0].a; });
        rejects([](auto& x) { x.triangles[0].pressurePa = std::numeric_limits<double>::quiet_NaN(); });
        rejects([](auto& x) { x.referencePointM.x = std::numeric_limits<double>::infinity(); });
        rejects([](auto& x) { x.provenance = "invented"; });
        rejects([](auto& x) { x.recordedTimeS = -1; });
        rejects([](auto& x) { x.triangles.resize(20001, x.triangles.front()); });
        f.triangles[0].pressurePa = 0;
        check(p::integrate(f).forceN == vehicle::display::Point{});
        std::cout << "pressure analytic source checks passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
