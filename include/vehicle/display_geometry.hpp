#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>
#include <vector>

// Original assumed DISPLAY geometry, version sedan-envelope-2 / flow-2.
// Not engineering CAD, collision, displacement volume, CFD or a force model.
namespace vehicle::display {
inline constexpr double pi = std::numbers::pi_v<double>;
inline constexpr double neutralWheelY = .86;        // original sedan display track / 2
inline constexpr double sweptWheelHalfWidth = 1.41; // covers internal track=2m, wheel yaw and rim depth
inline constexpr double envelopeHalfLength = 2.56;
inline constexpr double envelopeMargin = .04;
inline constexpr std::array<std::array<double, 2>, 9> wheelProfile{{{{.238, -.148}}, {{.302, -.150}}, {{.337, -.123}}, {{.350, -.080}}, {{.350, .080}}, {{.337, .123}}, {{.302, .150}}, {{.238, .148}}, {{.238, -.148}}}};
struct Point {
    double x = 0, y = 0, z = 0;
    Point operator+(Point p) const { return {x + p.x, y + p.y, z + p.z}; }
    Point operator-(Point p) const { return {x - p.x, y - p.y, z - p.z}; }
    Point operator*(double a) const { return {x * a, y * a, z * a}; }
    bool operator==(const Point&) const = default;
};
inline double internalFastbackZ(double x) {
    if (x >= .44) {
        const double u = std::clamp((x - .44) / .66, 0., 1.);
        return 1.42 - .375 * u;
    }
    const double u = std::clamp((.44 - x) / 2.74, 0., 1.);
    if (u <= .30)
        return 1.42 + .020 * std::sin(pi * u / .30);
    return 1.44 - .44 * (u - .30) / .70;
}
// This is the actual internal rear-glass patch callback consumed by Qt.
// It remains distinct from the conservative envelope used by the flow guard.
inline Point internalRearGlass(double u, double v) {
    const double lateral = 2 * v - 1, x = -2.30 + 1.24 * u, w = .70 - .10 * u;
    return {x, lateral * w, internalFastbackZ(x) - .01 + (.050 - .045 * u) * (1 - lateral * lateral)};
}
inline double sedanWidth(double x) {
    const double taper = std::clamp((std::abs(x) - 1.92) / .43, 0., 1.);
    const double frontArch = .050 * std::exp(-std::pow((x - 1.42) / .44, 2));
    const double rearArch = .068 * std::exp(-std::pow((x + 1.40) / .48, 2));
    const double rearHaunch = .026 * std::exp(-std::pow((x + 1.92) / .26, 2));
    return .962 - .125 * taper * taper + frontArch + rearArch + rearHaunch;
}
inline double sedanDeck(double x) {
    const double hood = .940 - .135 * std::pow(std::clamp((x - 1.02) / 1.33, 0., 1.), 1.7);
    const double trunk = .940 + .065 * std::pow(std::clamp((-x - 1.02) / 1.33, 0., 1.), 1.25) + .022 * std::exp(-std::pow((x + 2.22) / .13, 2));
    return x > 1.02 ? hood : trunk;
}
inline double sedanArchBottom(double x) {
    double z = .25;
    for (double axle : {-1.4, 1.4}) {
        const double dx = x - axle;
        if (std::abs(dx) < .465)
            z = std::max(z, .35 + std::sqrt(.465 * .465 - dx * dx));
    }
    return z;
}
inline double sedanRoof(double x) {
    return 1.405 + .048 * std::cos((x + .45) * pi / 1.55);
}
inline Point sedanBodySurface(double x, double t) {
    const double w = sedanWidth(x), bottom = sedanArchBottom(x), deck = sedanDeck(x);
    if (t < .25 || t > .75) {
        const double u = t < .25 ? 4 * t : 4 * (1 - t), sign = t < .25 ? -1. : 1.;
        // Stronger lower-door tuck and a continuous broad shoulder. Around an
        // arch the lower edge moves out to the fender lip instead of collapsing
        // inward through the tire opening. These are authored visual surfaces.
        const double archBlend = std::clamp((bottom - .25) / .32, 0., 1.);
        const double lowerWidth = .868 + .132 * archBlend;
        const double shoulder = w * (lowerWidth + (1 - lowerWidth) * std::sin(pi * u / 2));
        const double sculpt = .036 * std::sin(pi * u) * std::exp(-std::pow(x / .96, 4));
        return {x, sign * (shoulder - sculpt), bottom + (deck - .048 - bottom) * u};
    }
    const double a = (t - .25) * 2 * pi, y = -w * std::cos(a);
    const double ridge = x > 1.02 ? .016 * std::exp(-std::pow((std::abs(y) - .40) / .10, 2)) * std::sin(pi * std::clamp((x - 1.02) / 1.33, 0., 1.)) : 0;
    return {x, y, deck - .048 + .105 * std::sin(a) + ridge};
}
struct Envelope {
    double halfWidth, bottom, top;
};
inline Envelope bodyEnvelope(double x, bool internal = false) {
    if (std::abs(x) > envelopeHalfLength)
        return {0, 0, 0};
    // Includes body, glass, tire sidewalls, mirror and trim union conservatively.
    // Wheel openings/underbody internal flows deliberately remain unresolved.
    double width = internal ? 1.09 : sedanWidth(std::clamp(x, -2.35, 2.35)) + .03;
    if (std::abs(std::abs(x) - 1.4) < .48)
        width = std::max(width, sweptWheelHalfWidth);
    if (x > .38 && x < .91)
        width = std::max(width, 1.22);
    const double roof = internal ? 1.56 : 1.52;
    const double top = internal || (x > -1.47 && x < 1.12) ? roof : 1.15;
    return {width, 0, top};
}
// Segment/AABB intersection, including the full interior of a segment.
inline bool intersectsBox(Point a, Point b, Point lo, Point hi) {
    double t0 = 0, t1 = 1;
    const std::array<double, 3> p{a.x, a.y, a.z}, q{b.x, b.y, b.z}, l{lo.x, lo.y, lo.z}, h{hi.x, hi.y, hi.z};
    for (int k = 0; k < 3; ++k) {
        const double v = q[k] - p[k];
        if (std::abs(v) < 1e-15) {
            if (p[k] < l[k] || p[k] > h[k])
                return false;
        } else {
            double x = (l[k] - p[k]) / v, y = (h[k] - p[k]) / v;
            if (x > y)
                std::swap(x, y);
            t0 = std::max(t0, x);
            t1 = std::min(t1, y);
            if (t0 > t1)
                return false;
        }
    }
    return true;
}
inline bool segmentOutsideBody(Point a, Point b, bool internal = false) {
    if (a.z < .08 || b.z < .08)
        return false;
    const double fullWidth = sweptWheelHalfWidth + envelopeMargin;
    if (!intersectsBox(a, b, {-envelopeHalfLength, -fullWidth, .08}, {envelopeHalfLength, fullWidth, 1.60}))
        return true;
    // Slabs use conservative interval maxima, not endpoint-only clipping.
    constexpr int slabs = 64;
    static const auto nonInternal = [] {
        std::array<double, 2 * 64> e{};
        for (int i = 0; i < slabs; ++i) {
            const double x = -envelopeHalfLength + i * (2 * envelopeHalfLength) / slabs, end = x + (2 * envelopeHalfLength) / slabs;
            const auto e0 = bodyEnvelope(x, false), e1 = bodyEnvelope(end, false);
            e[2 * i] = std::max({e0.halfWidth, e1.halfWidth, sweptWheelHalfWidth}) + envelopeMargin;
            e[2 * i + 1] = std::max(e0.top, e1.top) + envelopeMargin;
        }
        return e;
    }();
    if (!internal) {
        for (int i = 0; i < slabs; ++i) {
            const double x = -envelopeHalfLength + i * (2 * envelopeHalfLength) / slabs, end = x + (2 * envelopeHalfLength) / slabs;
            if (intersectsBox(a, b, {x, -nonInternal[2 * i], .08}, {end, nonInternal[2 * i], nonInternal[2 * i + 1]}))
                return false;
        }
        return true;
    }
    for (int i = 0; i < slabs; ++i) {
        const double x = -envelopeHalfLength + i * (2 * envelopeHalfLength) / slabs, end = x + (2 * envelopeHalfLength) / slabs;
        const auto e0 = bodyEnvelope(x, internal), e1 = bodyEnvelope(end, internal);
        const double w = std::max({e0.halfWidth, e1.halfWidth, sweptWheelHalfWidth});
        const double z = std::max(e0.top, e1.top) + envelopeMargin;
        if (intersectsBox(a, b, {x, -w - envelopeMargin, .08}, {end, w + envelopeMargin, z}))
            return false;
    }
    return true;
}
struct FlowInput {
    double flowX = 0, flowY = 0, timeS = 0, relativeTravelM = 0;
    int density = 1;
    bool internalBody = false;
    bool operator==(const FlowInput&) const = default;
};
struct FlowSegment {
    Point a, b;
    double opacity = 1;
    bool operator==(const FlowSegment&) const = default;
};
struct FlowParticle {
    Point head, tail;
    double size = 1, opacity = 1, warm = 0;
    bool operator==(const FlowParticle&) const = default;
};
inline double wrap(double x, double period) {
    return x - period * std::floor(x / period);
}
inline std::vector<FlowSegment> airflowSegments(const FlowInput& f) {
    std::vector<FlowSegment> lines;
    const double speed = std::hypot(f.flowX, f.flowY);
    if (!std::isfinite(speed) || !std::isfinite(f.timeS) || !std::isfinite(f.relativeTravelM) || speed < 1e-6)
        return lines;
    const Point along{f.flowX / speed, f.flowY / speed, 0}, side{-along.y, along.x, 0};
    // Broad projected envelope means lateral/reversed flow has the same safety.
    const double halfU = envelopeHalfLength * std::abs(along.x) + (sweptWheelHalfWidth + envelopeMargin) * std::abs(along.y);
    const double halfV = envelopeHalfLength * std::abs(side.x) + (sweptWheelHalfWidth + envelopeMargin) * std::abs(side.y);
    const int lanes = std::clamp(f.density, 1, 3) * 4 + 5;
    const double phase = wrap(std::abs(f.flowY) > 1e-6 ? f.timeS * 2.5 : -std::copysign(1., f.flowX) * f.relativeTravelM, 18);
    const auto point = [&](double u, double v, double z, int lane) {
        const double bump = std::exp(-std::pow(u / (halfU + .70), 4));
        // Low lanes divide to the sides; higher lanes rise over the greenhouse.
        if (z > 1.12)
            z += std::max(0., 1.79 - z) * bump;
        else
            v += std::copysign(std::max(0., halfV + .35 - std::abs(v)) * bump, v == 0 ? (lane % 2 ? 1. : -1.) : v);
        // Bounded analytic wake, always downstream (u>halfU). No random noise.
        if (u > halfU + .35 && u < halfU + 4.6) {
            const double w = (u - halfU - .35) / 4.25;
            const double amplitude = .07 * std::sin(pi * w) * std::sin(pi * w);
            v += amplitude * std::sin(2.8 * u - 1.6 * f.timeS + lane * .7);
            z += .35 * amplitude * std::cos(2.1 * u - 1.4 * f.timeS + lane);
        }
        return along * u + side * v + Point{0, 0, z};
    };
    // Qt defines emit as a macro in Qt-built translation units, so this cannot keep that name.
    const auto pushSegment = [&](Point a, Point b, double opacity) {
        if (segmentOutsideBody(a, b, f.internalBody))
            lines.push_back({a, b, opacity});
    };
    lines.reserve(static_cast<std::size_t>(lanes) * 3 * 2 * 58);
    for (int level = 0; level < 3; ++level)
        for (int lane = 0; lane < lanes; ++lane)
            for (int packet = 0; packet < 2; ++packet) {
                const double v = (lane - (lanes - 1) * .5) * .48, z = .40 + level * .55;
                const double head = -9 + wrap(phase + packet * 9 + lane * .73 + level * 1.9, 18);
                Point previous = point(head - 4.6, v, z, lane);
                for (int i = 1; i <= 56; ++i) {
                    const double progress = i / 56.;
                    const auto next = point(head - 4.6 * (1 - progress), v, z, lane);
                    pushSegment(previous, next, (.08 + .48 * progress) * std::clamp(speed / 22., .3, 1.));
                    previous = next;
                }
                const auto tail = point(head - .18, v, z, lane), tip = point(head, v, z, lane);
                pushSegment(tip, tail + side * .055, .6);
                pushSegment(tip, tail - side * .055, .6);
            }
    return lines;
}
inline std::vector<FlowParticle> windTunnelParticles(const FlowInput& f) {
    std::vector<FlowParticle> particles;
    const double speed = std::hypot(f.flowX, f.flowY);
    if (!std::isfinite(speed) || !std::isfinite(f.timeS) || !std::isfinite(f.relativeTravelM) || speed < 1e-6)
        return particles;
    const Point along{f.flowX / speed, f.flowY / speed, 0}, side{-along.y, along.x, 0};
    const double halfU = envelopeHalfLength * std::abs(along.x) + (sweptWheelHalfWidth + envelopeMargin) * std::abs(along.y);
    const double halfV = envelopeHalfLength * std::abs(side.x) + (sweptWheelHalfWidth + envelopeMargin) * std::abs(side.y);
    const double wake = 4.6, span = halfU + wake, period = 2 * (span + 4.2);
    const int lanes = std::clamp(f.density, 1, 3), perLevel = 64 * lanes;
    const int columns = 9, rows = 3;
    const double columnSpacing = 2. * (halfV + .55) / columns;
    const double rowBase[3]{.10, .42, .74};
    const double speedK = std::clamp(speed / 22., .3, 1.);
    const double phase = wrap(std::abs(f.flowY) > 1e-6 ? f.timeS * 2.5 : -std::copysign(1., f.flowX) * f.relativeTravelM, period);
    particles.reserve(static_cast<std::size_t>(perLevel) * 3);
    for (int level = 0; level < 3; ++level)
        for (int i = 0; i < perLevel; ++i) {
            const double h1 = wrap(i * .61803398875 + level * .38196601125 + lanes * .137, 1.);
            const double h2 = wrap(h1 * 1.61803398875 + level * .17082039325, 1.);
            const double u = -span - 4.2 + wrap(phase + (i + .5) * period / perLevel + level * period / 3. + h1 * .11 * period / perLevel, period);
            const double column = wrap(i * 1.61803398875 + level * .31, 1.) * columns;
            const double v = (column - (columns - 1) * .5) * columnSpacing + .020 * std::sin(i * 2.4) + (level - 1) * .015;
            double z = rowBase[level] + .05 * h2 + .012 * std::sin(i * 1.7 + level);
            const double bump = std::exp(-std::pow(u / (halfU + .70), 4));
            if (z > 1.12)
                z += std::max(0., 1.79 - z) * bump;
            else
                z += std::copysign(std::max(0., halfV + .35 - std::abs(z)) * bump * .35, h1 - .5);
            if (u > halfU + .35 && u < halfU + wake) {
                const double w = (u - halfU - .35) / (wake - .35);
                const double amplitude = .10 * std::sin(pi * w) * std::sin(pi * w) * speedK;
                z += .35 * amplitude * std::cos(2.1 * u - 1.4 * f.timeS + i);
            }
            z = std::max(z, .09);
            const Point head = along * u + side * v + Point{0, 0, z};
            if (!segmentOutsideBody(head, head, f.internalBody))
                continue;
            const double near = std::clamp(1. - std::abs(u) / (span + 4.2), 0., 1.);
            const double warm = std::clamp((u - halfU - .35) / (wake - .35), 0., 1.);
            double opacity = (.30 + .30 * bump + .30 * near) * (.65 + .35 * speedK) * (level == 0 ? 1. : level == 1 ? .8
                                                                                                                    : .65);
            opacity *= 1. - .45 * std::clamp((u - (halfU + 1.4)) / (wake - 1.4), 0., 1.);
            const double size = 3.2 + 4.4 * (.65 + .35 * speedK) * (.45 + .55 * bump) * (level == 0 ? 1.12 : .85);
            const Point tail = head - (along + side * (.12 * warm)) * (.05 + .13 * speedK);
            particles.push_back({head, tail, size, std::clamp(opacity, 0., .85), warm});
        }
    return particles;
}
} // namespace vehicle::display
