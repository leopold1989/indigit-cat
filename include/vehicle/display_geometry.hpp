#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>
#include <vector>

// Original assumed DISPLAY geometry, version concept-envelope-3 / flow-3.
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
    const double rearHaunch = .042 * std::exp(-std::pow((x + 1.92) / .26, 2));
    return .962 - .125 * taper * taper + frontArch + rearArch + rearHaunch;
}
inline double sedanDeck(double x) {
    const double hood = .940 - .160 * std::pow(std::clamp((x - 1.02) / 1.33, 0., 1.), 1.7);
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
// Actual roof patch: parameters [0,1], coordinates m; stops at windscreens.
inline Point sedanRoofPatch(double u, double v) {
    const double x = -.73 + 1.15 * u, lateral = 2 * v - 1;
    return {x, lateral * (.681 + .016 * std::sin(pi * u)), sedanRoof(x) + .026 * (1 - lateral * lateral)};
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
    if (!std::isfinite(a.x) || !std::isfinite(a.y) || !std::isfinite(a.z) ||
        !std::isfinite(b.x) || !std::isfinite(b.y) || !std::isfinite(b.z) || a.z < .08 || b.z < .08)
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
    const double result = std::fmod(x, period);
    return result < 0 ? result + period : result;
}
// Shared by the actual rake, all line samples and both particle endpoints.
struct FlowNozzle {
    int column = 0, row = 0;
    double lateralM = 0, heightM = 0;
};
inline bool validFlowInput(const FlowInput& f) {
    const double speed = std::hypot(f.flowX, f.flowY);
    return std::isfinite(speed) && speed >= 1e-6 && std::isfinite(f.timeS) && f.timeS >= 0 &&
           std::isfinite(f.relativeTravelM) && std::isfinite(f.timeS * 2.5);
}
struct FlowFrame {
    Point along, side;
    double halfU, halfV;
};
inline FlowFrame flowFrame(const FlowInput& f) {
    const double speed = std::hypot(f.flowX, f.flowY);
    if (!validFlowInput(f))
        return {};
    const Point along{f.flowX / speed, f.flowY / speed, 0}, side{-along.y, along.x, 0};
    return {along, side,
            envelopeHalfLength * std::abs(along.x) + (sweptWheelHalfWidth + envelopeMargin) * std::abs(along.y),
            envelopeHalfLength * std::abs(side.x) + (sweptWheelHalfWidth + envelopeMargin) * std::abs(side.y)};
}
inline std::array<FlowNozzle, 27> flowNozzles(const FlowInput& f) {
    std::array<FlowNozzle, 27> nozzles{};
    const auto frame = flowFrame(f);
    constexpr std::array<double, 3> heights{.32, .92, 1.48};
    for (int row = 0; row < 3; ++row)
        for (int column = 0; column < 9; ++column)
            nozzles[row * 9 + column] = {column, row, (column - 4) * (frame.halfV + .55) / 4, heights[row]};
    return nozzles;
}
inline Point flowPathPoint(const FlowInput& f, const FlowNozzle& nozzle, double u) {
    if (!validFlowInput(f) || !std::isfinite(u))
        return {};
    const auto frame = flowFrame(f);
    double v = nozzle.lateralM, z = nozzle.heightM;
    // Flat support across the conservative body projection, smooth ramps
    // outside it. The old exponential bump dropped before reaching the nose.
    const double ramp = std::clamp((frame.halfU + 1.8 - std::abs(u)) / 1.6, 0., 1.);
    const double bump = ramp * ramp * (3 - 2 * ramp);
    if (nozzle.row == 2)
        z += std::max(0., 1.79 - z) * bump;
    else
        v += std::copysign(std::max(0., frame.halfV + .35 - std::abs(v)) * bump,
                           v == 0 ? (nozzle.row % 2 ? 1. : -1.) : v);
    if (u > frame.halfU + .35 && u < frame.halfU + 4.6) {
        const double w = (u - frame.halfU - .35) / 4.25;
        const double amplitude = .065 * std::sin(pi * w) * std::sin(pi * w);
        const double lateralPhase = wrap(1.6 * f.timeS, 2 * pi), verticalPhase = wrap(1.4 * f.timeS, 2 * pi);
        v += amplitude * std::sin(2.8 * u - lateralPhase + nozzle.column * .7);
        z += .35 * amplitude * std::cos(2.1 * u - verticalPhase + nozzle.row);
    }
    return frame.along * u + frame.side * v + Point{0, 0, z};
}
inline double flowPhase(const FlowInput& f, double period) {
    return wrap(std::abs(f.flowY) > 1e-6 ? f.timeS * 2.5 : -std::copysign(1., f.flowX) * f.relativeTravelM, period);
}
inline std::vector<FlowSegment> airflowSegments(const FlowInput& f) {
    std::vector<FlowSegment> lines;
    if (!validFlowInput(f))
        return lines;
    const auto frame = flowFrame(f);
    const double end = frame.halfU + 4.6, period = end + 5.4, phase = flowPhase(f, period);
    const double strength = std::clamp(std::hypot(f.flowX, f.flowY) / 22., .3, 1.);
    const int density = std::clamp(f.density, 1, 3), samples = 16 + density * 12;
    lines.reserve(27 * 2 * static_cast<std::size_t>(samples));
    for (const auto& nozzle : flowNozzles(f))
        for (int packet = 0; packet < 2; ++packet) {
            const double head = -5.4 + wrap(phase + packet * period / 2 + nozzle.column * .19 + nozzle.row * .43, period);
            const double start = std::max(-5.4, head - 4.6);
            auto previous = flowPathPoint(f, nozzle, start);
            for (int i = 1; i <= samples; ++i) {
                const double progress = i / static_cast<double>(samples), u = start + (head - start) * progress;
                const auto next = flowPathPoint(f, nozzle, u);
                const double fade = std::clamp((u + 5.4) / .6, 0., 1.) * std::clamp((end - u) / 1.2, 0., 1.);
                if (fade > 0 && segmentOutsideBody(previous, next, f.internalBody))
                    lines.push_back({previous, next, (.045 + .22 * progress) * strength * fade});
                previous = next;
            }
        }
    return lines;
}
inline std::vector<FlowParticle> windTunnelParticles(const FlowInput& f) {
    std::vector<FlowParticle> particles;
    if (!validFlowInput(f))
        return particles;
    const auto frame = flowFrame(f);
    const double end = frame.halfU + 4.6, period = end + 5.4, phase = flowPhase(f, period);
    const int perNozzle = 8 * std::clamp(f.density, 1, 3);
    const double strength = std::clamp(std::hypot(f.flowX, f.flowY) / 22., .3, 1.);
    particles.reserve(27 * static_cast<std::size_t>(perNozzle));
    for (const auto& nozzle : flowNozzles(f))
        for (int i = 0; i < perNozzle; ++i) {
            const double u = -5.4 + wrap(phase + (i + .5) * period / perNozzle + nozzle.column * .19 + nozzle.row * .43, period);
            const auto head = flowPathPoint(f, nozzle, u);
            const auto tail = flowPathPoint(f, nozzle, std::max(-5.4, u - (.07 + .10 * strength)));
            const double fade = std::clamp((u + 5.4) / .6, 0., 1.) * std::clamp((end - u) / 1.2, 0., 1.);
            if (fade <= 0 || !segmentOutsideBody(tail, head, f.internalBody))
                continue;
            const double wake = std::clamp((u - frame.halfU - .35) / 4.25, 0., 1.);
            particles.push_back({head, tail, 2.2 + strength, (.18 + .20 * strength) * fade, wake});
        }
    return particles;
}
} // namespace vehicle::display
