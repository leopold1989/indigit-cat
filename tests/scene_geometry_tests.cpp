#include "vehicle/display_geometry.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>

int main() {
    namespace d = vehicle::display;
    try {
        for (auto profile : {d::BodyProfile::Coupe, d::BodyProfile::Fastback, d::BodyProfile::Track}) {
            const auto checkProfile = [profile](d::Point p) {
                const auto e = d::bodyEnvelope(p.x, false, profile);
                if (std::abs(p.y) > e.halfWidth || p.z > e.top || p.z < e.bottom)
                    throw std::runtime_error("profile roof/glass/trim outside envelope");
            };
            for (int i = 0; i <= 60; ++i)
                for (int j = 0; j <= 40; ++j) {
                    const double u = i / 60., v = j / 40.;
                    checkProfile(d::profileRoofPatch(u, v, profile));
                    checkProfile(d::profilePoint(d::sedanWindshield(u, v), profile));
                    checkProfile(d::profilePoint(d::sedanBacklight(u, v), profile));
                    for (int door : {0, 1})
                        for (double side : {-1., 1.})
                            checkProfile(d::profilePoint(d::sedanSideWindow(u, v, door, side), profile));
                }
            if (profile == d::BodyProfile::Track)
                for (const auto& box : d::trackTrimBoxes())
                    for (double x : {-1., 1.})
                        for (double y : {-1., 1.})
                            for (double z : {-1., 1.})
                                checkProfile(box.center + d::Point{box.halfSize.x * x, box.halfSize.y * y, box.halfSize.z * z});
            for (int i = 0; i <= 120; ++i)
                for (int j = 0; j <= 48; ++j) {
                    const auto p = d::profileBodySurface(-2.35 + 4.7 * i / 120., j / 48., profile);
                    const auto e = d::bodyEnvelope(p.x, false, profile);
                    if (std::abs(p.y) > e.halfWidth || p.z > e.top)
                        throw std::runtime_error("profile mesh outside envelope");
                }
            for (const auto wind : {d::Point{-20, 0, 0}, d::Point{20, 0, 0}, d::Point{0, 20, 0}, d::Point{0, -20, 0}, d::Point{-10, 15, 0}}) {
                d::FlowInput input{wind.x, wind.y, 12, 42, 3, false, profile};
                const auto lines = d::airflowSegments(input);
                const auto particles = d::windTunnelParticles(input);
                if (lines != d::airflowSegments(input) || particles != d::windTunnelParticles(input))
                    throw std::runtime_error("profile flow not deterministic");
                for (const auto& x : lines)
                    if (!d::segmentOutsideBody(x.a, x.b, false, profile))
                        throw std::runtime_error("profile line intersects shell");
                for (const auto& x : particles)
                    if (!d::segmentOutsideBody(x.tail, x.head, false, profile))
                        throw std::runtime_error("profile particle tail intersects shell");
                auto changed = input;
                changed.profile = profile == d::BodyProfile::Coupe ? d::BodyProfile::Track : d::BodyProfile::Coupe;
                if (input == changed || d::profileRoofPatch(.2, .5, input.profile) == d::profileRoofPatch(.2, .5, changed.profile))
                    throw std::runtime_error("profile geometry/cache identity unchanged");
            }
        }
        const auto covered = [](d::Point p, bool internal) {
            const auto e = d::bodyEnvelope(p.x, internal);
            if (std::abs(p.y) > e.halfWidth + 1e-12 || p.z > e.top + 1e-12 || p.z < e.bottom - 1e-12)
                throw std::runtime_error("actual authored surface escapes flow envelope");
        };
        // Sample the actual Qt rear-glass callback, including mesh vertices
        // and edge midpoints, independently of the segment collision predicate.
        for (int i = 0; i <= 52; ++i)
            for (int j = 0; j <= 60; ++j)
                covered(d::internalRearGlass(i / 52., j / 60.), true);
        const auto rearGlass = d::internalRearGlass((-1.5201 + 2.30) / 1.24, .5);
        if (d::segmentOutsideBody(rearGlass + d::Point{0, -.001, 0}, rearGlass + d::Point{0, .001, 0}, true))
            throw std::runtime_error("actual rear-glass short segment accepted");
        // Actual tire profile with wheel spin and front yaw; both display
        // tracks. The sampler does not know steering, so its static envelope
        // must cover the entire allowed sweep, not merely zero steer.
        for (bool internal : {false, true})
            for (double yaw : {-.8, -.4, 0., .4, .8})
                for (double side : {-1., 1.})
                    for (const auto& row : d::wheelProfile)
                        for (int i = 0; i <= 72; ++i) {
                            const double angle = 2 * d::pi * i / 72, x = row[0] * std::cos(angle), y = row[1];
                            const d::Point p{1.4 + std::cos(yaw) * x - std::sin(yaw) * y,
                                             side * (internal ? 1. : d::neutralWheelY) + std::sin(yaw) * x + std::cos(yaw) * y,
                                             .35 + row[0] * std::sin(angle)};
                            covered(p, internal);
                            if (p.z >= .08 && d::segmentOutsideBody(p + d::Point{-.001, 0, 0}, p + d::Point{.001, 0, 0}, internal))
                                throw std::runtime_error("steered actual tire short segment accepted");
                        }
        for (int i = 0; i <= 200; ++i)
            for (int j = 0; j <= 48; ++j)
                covered(d::sedanBodySurface(-2.35 + 4.70 * i / 200., j / 48.), false);
        // A conforming roof must stop before both windscreens; the old 3.24 m
        // trim box extended through them and escaped the downstream envelope.
        for (int i = 0; i <= 60; ++i)
            for (int j = 0; j <= 40; ++j) {
                const auto p = d::sedanRoofPatch(i / 60., j / 40.);
                covered(p, false);
                if (p.x < -.73 - 1e-12 || p.x > .42 + 1e-12)
                    throw std::runtime_error("roof patch spans windshield");
            }
        // Both endpoints outside but the middle crosses the closed cabin.
        if (d::segmentOutsideBody({-4, 0, 1}, {4, 0, 1}, false))
            throw std::runtime_error("segment crossing closed body accepted");
        for (bool internal : {false, true}) {
            for (auto wind : {d::Point{-20, 0, 0}, d::Point{20, 0, 0}, d::Point{-12, 7, 0}, d::Point{0, -10, 0}}) {
                const d::FlowInput input{wind.x, wind.y, 12, 42, 1, internal};
                const auto a = d::airflowSegments(input), b = d::airflowSegments(input);
                if (a != b || a.empty())
                    throw std::runtime_error("flow not deterministic or empty");
                for (const auto& line : a)
                    if (!d::segmentOutsideBody(line.a, line.b, internal) || line.a.z < .08 || line.b.z < .08)
                        throw std::runtime_error("airflow intersects envelope/road");
            }
        }
        if (!d::airflowSegments({0, 0, 0, 0, 1, false}).empty())
            throw std::runtime_error("zero flow draws moving glyphs");
        for (bool internal : {false, true})
            for (auto wind : {d::Point{-20, 0, 0}, d::Point{20, 0, 0}, d::Point{-12, 7, 0}, d::Point{0, -10, 0}})
                for (int density = 1; density <= 3; ++density) {
                    const d::FlowInput input{wind.x, wind.y, 12, 42, density, internal};
                    const auto a = d::windTunnelParticles(input), b = d::windTunnelParticles(input);
                    if (a != b || a.empty())
                        throw std::runtime_error("tunnel particles not deterministic or empty");
                    if (a.size() > static_cast<std::size_t>(density * 84 * 3))
                        throw std::runtime_error("tunnel particle count exceeds seeded budget");
                    for (const auto& q : a) {
                        const double total = q.head.x + q.head.y + q.head.z + q.tail.x + q.tail.y + q.tail.z + q.size + q.opacity + q.warm;
                        if (!std::isfinite(total) || q.opacity <= 0 || q.opacity > .85 + 1e-9 || q.size < 2 - 1e-9 || q.head.z < .09 - 1e-9)
                            throw std::runtime_error("tunnel particle outside authored range");
                        if (!d::segmentOutsideBody(q.tail, q.head, internal) || q.tail.z < .09 - 1e-9)
                            throw std::runtime_error("tunnel particle full streak intersects envelope/road");
                    }
                }
        if (!d::windTunnelParticles({0, 0, 0, 0, 1, false}).empty())
            throw std::runtime_error("zero flow seeds tunnel particles");
        for (const auto wind : {d::Point{20, 0, 0}, d::Point{-20, 0, 0}, d::Point{0, 20, 0}, d::Point{0, -20, 0}, d::Point{-12, 7, 0}}) {
            const d::FlowInput input{wind.x, wind.y, 12, 42, 3, false};
            const auto nozzles = d::flowNozzles(input);
            std::array<bool, 27> seen{};
            const double speed = std::hypot(wind.x, wind.y);
            const d::Point side{-wind.y / speed, wind.x / speed, 0};
            for (const auto& nozzle : nozzles) {
                const int id = nozzle.row * 9 + nozzle.column;
                if (id < 0 || id >= 27 || seen[id])
                    throw std::runtime_error("nozzle grid is not discrete and unique");
                seen[id] = true;
                const auto inlet = d::flowPathPoint(input, nozzle, -5.4);
                if (std::abs(inlet.z - nozzle.heightM) > 1e-12 || std::abs(inlet.x * side.x + inlet.y * side.y - nozzle.lateralM) > 1e-12)
                    throw std::runtime_error("nozzle and inlet path disagree");
                const auto middle = d::flowPathPoint(input, nozzle, 0);
                if (nozzle.row == 2) {
                    if (middle.z < 1.75)
                        throw std::runtime_error("real upper nozzle never clears roof");
                } else if (std::abs(middle.z - nozzle.heightM) > 1e-12 || std::abs(middle.x * side.x + middle.y * side.y) < 1.7) {
                    throw std::runtime_error("low nozzle deflection is not lateral");
                }
                auto previous = inlet;
                for (int i = 1; i <= 320; ++i) {
                    const auto next = d::flowPathPoint(input, nozzle, -5.4 + 15. * i / 320.);
                    if (!d::segmentOutsideBody(previous, next, false))
                        throw std::runtime_error("shared continuous path intersects body");
                    previous = next;
                }
            }
            if (d::airflowSegments(input).size() > 3132 || d::windTunnelParticles(input).size() > 648)
                throw std::runtime_error("display geometry exceeds design budget");
        }
        if (!d::airflowSegments({20, 0, -1, 0, 1, false}).empty() || !d::windTunnelParticles({20, 0, -1, 0, 1, false}).empty())
            throw std::runtime_error("negative snapshot time seeds flow");
        for (double time : {60., 2 * d::pi / 1.6, 2 * d::pi / 1.4}) {
            d::FlowInput before{20, 0, time - 1e-7, 42, 3, false}, after = before;
            after.timeS = time + 1e-7;
            for (const auto& nozzle : d::flowNozzles(before)) {
                const auto a = d::flowPathPoint(before, nozzle, 4.8), b = d::flowPathPoint(after, nozzle, 4.8);
                if (std::abs(a.x - b.x) + std::abs(a.y - b.y) + std::abs(a.z - b.z) > 1e-6)
                    throw std::runtime_error("wake jumps at phase wrap");
            }
        }
        const double nan = std::numeric_limits<double>::quiet_NaN();
        if (d::segmentOutsideBody({nan, 0, 2}, {1, 0, 2}) || d::segmentOutsideBody({0, 0, 2}, {1, nan, 2}))
            throw std::runtime_error("nonfinite segment accepted");
        // Invalid accepted-display inputs must not become plausible tracers.
        for (double invalid : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()})
            for (int field = 0; field < 4; ++field) {
                d::FlowInput input{20, 0, 12, 42, 3, false};
                if (field == 0)
                    input.flowX = invalid;
                if (field == 1)
                    input.flowY = invalid;
                if (field == 2)
                    input.timeS = invalid;
                if (field == 3)
                    input.relativeTravelM = invalid;
                if (!d::airflowSegments(input).empty() || !d::windTunnelParticles(input).empty())
                    throw std::runtime_error("nonfinite flow produces visible output");
            }
        for (int field = 0; field < 4; ++field) {
            d::FlowInput input{20, 0, 12, 42, 3, false};
            const double extreme = std::numeric_limits<double>::max();
            if (field == 0)
                input.flowX = extreme;
            if (field == 1)
                input.flowY = extreme;
            if (field == 2)
                input.timeS = extreme;
            if (field == 3)
                input.relativeTravelM = extreme;
            const auto lines = d::airflowSegments(input);
            const auto particles = d::windTunnelParticles(input);
            if (lines != d::airflowSegments(input) || particles != d::windTunnelParticles(input) || lines.size() > 3132 || particles.size() > 648)
                throw std::runtime_error("extreme finite input is not bounded and deterministic");
            for (const auto& line : lines)
                if (!d::segmentOutsideBody(line.a, line.b))
                    throw std::runtime_error("extreme finite input creates invalid line");
            for (const auto& particle : particles)
                if (!d::segmentOutsideBody(particle.tail, particle.head))
                    throw std::runtime_error("extreme finite input creates invalid particle");
        }
        for (int density : {-5, 0, 4, 1000000}) {
            d::FlowInput input{20, 0, 12, 42, density, false}, bounded = input;
            bounded.density = std::clamp(density, 1, 3);
            if (d::airflowSegments(input) != d::airflowSegments(bounded) || d::windTunnelParticles(input) != d::windTunnelParticles(bounded))
                throw std::runtime_error("density escapes bounded display budget");
        }
        for (double x = -2.3; x <= 2.3; x += .01) {
            const auto p = d::sedanBodySurface(x, .1);
            if (d::sedanArchBottom(x) > p.z + .001)
                throw std::runtime_error("side mesh closes wheel arch");
        }
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
