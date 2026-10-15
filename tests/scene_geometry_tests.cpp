#include "vehicle/display_geometry.hpp"
#include <iostream>
#include <stdexcept>

int main() {
    namespace d = vehicle::display;
    try {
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
                        if (!d::segmentOutsideBody(q.head, q.head, internal))
                            throw std::runtime_error("tunnel particle inside body envelope");
                    }
                }
        if (!d::windTunnelParticles({0, 0, 0, 0, 1, false}).empty())
            throw std::runtime_error("zero flow seeds tunnel particles");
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
