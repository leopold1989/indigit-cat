#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>
#include <stdexcept>

// Original presentation assets only. Dimensions, timing and materials are assumed.
// This identity cannot be substituted for a solver or an imported CFD geometry.
namespace vehicle::studio {
inline constexpr const char* bodyId = "original-sculpted-fastback-display-v1";
inline constexpr const char* engineId = "original-i4-turbo-teaching-v2";
inline constexpr double pi = std::numbers::pi_v<double>;
inline constexpr double wheelX = 1.4, wheelY = .86, wheelRadius = .35;
struct Vec {
    double x = 0, y = 0, z = 0;
    Vec operator+(Vec b) const { return {x + b.x, y + b.y, z + b.z}; }
    Vec operator-(Vec b) const { return {x - b.x, y - b.y, z - b.z}; }
    Vec operator*(double a) const { return {x * a, y * a, z * a}; }
};
inline double dot(Vec a, Vec b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
inline Vec cross(Vec a, Vec b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline Vec unit(Vec a) {
    const double n = std::sqrt(dot(a, a));
    return n > 1e-12 ? a * (1 / n) : Vec{0, 0, 1};
}
struct Station {
    double x, z, slope;
};
inline constexpr std::array<Station, 8> roofStations{{{-2.35, .91, .08}, {-1.75, 1.02, .25}, {-1.05, 1.30, .40}, {-.45, 1.45, .05}, {.30, 1.45, -.10}, {.98, .975, -.22}, {1.55, .895, -.15}, {2.35, .79, -.12}}};
// Quintic Hermite spans match height, slope and zero second derivative at knots.
inline double centerHeight(double x) {
    const auto end = std::upper_bound(roofStations.begin(), roofStations.end(), x,
                                      [](double v, const Station& s) { return v < s.x; });
    const auto i = std::clamp(static_cast<int>(end - roofStations.begin()) - 1, 0, 6);
    const auto a = roofStations[i], b = roofStations[i + 1];
    const double h = b.x - a.x, t = std::clamp((x - a.x) / h, 0., 1.);
    const double t2 = t * t, t3 = t2 * t, t4 = t3 * t, t5 = t4 * t;
    return a.z * (1 - 10 * t3 + 15 * t4 - 6 * t5) + b.z * (10 * t3 - 15 * t4 + 6 * t5) +
           a.slope * h * (t - 6 * t3 + 8 * t4 - 3 * t5) + b.slope * h * (-4 * t3 + 7 * t4 - 3 * t5);
}
inline double width(double x) {
    return .91 + .075 * std::exp(-std::pow((x + 1.4) / .65, 2)) +
           .035 * std::exp(-std::pow((x - 1.4) / .55, 2)) - .13 * std::pow(x / 2.5, 6);
}
inline double shoulder(double x) {
    return .84 + .055 * std::exp(-std::pow((x + .4) / 1.6, 2)) - .07 * std::pow(x / 2.5, 6);
}
inline double endBlend(double x) {
    const double t = std::clamp((std::abs(x) - 1.82) / .53, 0., 1.);
    return t * t * (3 - 2 * t);
}
inline Vec top(double x, double t) {
    const double delta = centerHeight(x) - shoulder(x) - .02;
    const double crown = .02 + .5 * (delta + std::hypot(delta, .008));
    const double exponent = 2.4 + 3.6 * std::exp(-std::pow(x / .87, 4));
    return {x - std::copysign(.20, x) * endBlend(x) * std::pow(t, 4), width(x) * t,
            shoulder(x) + crown * (1 - std::pow(std::abs(t), exponent))};
}
inline double arch(double x) {
    double z = .245;
    for (double axle : {-wheelX, wheelX}) {
        const double d = x - axle;
        if (std::abs(d) < .425)
            z = std::max(z, .35 + std::sqrt(.425 * .425 - d * d));
    }
    return z;
}
inline Vec side(double x, double u, double sign) {
    const double base = arch(x), s = std::sin(u * pi / 2);
    const double tuck = .065 * (1 - s) * std::exp(-std::pow(x / 1.1, 4));
    const double end = endBlend(x);
    return {x - std::copysign(end * (.20 + .08 * (1 - u) * (1 - u)), x),
            sign * (width(x) * (1 - .14 * end * (1 - s)) - tuck + .035 * (1 - end) * std::sin(pi * u)),
            base + (shoulder(x) - base) * u};
}
inline Vec endFace(double x, double u, double t) {
    auto p = top(x, t);
    return {p.x - std::copysign(.08 * (1 - u) * (1 - u), x), p.y * (.86 + .14 * std::sin(pi * u / 2)), .245 + u * (p.z - .245)};
}
inline bool glassAt(double x, double t) {
    const double a = std::abs(t);
    return (x > .36 && x < .94 && a < .78) ||
           (x > -1.65 && x < -.82 && a < .73) ||
           (x > -1.18 && x < .48 && a > .78 && a < .96 && std::abs(x + .25) > .035);
}
inline bool hoodAt(double x, double t) {
    return x >= 1.02 && x <= 2.26 && std::abs(t) <= .76;
}
inline Vec openedHood(Vec p, double degrees) {
    const double a = degrees * pi / 180, z = top(1.02, 0).z;
    const Vec d = p - Vec{1.02, 0, z};
    return {1.02 + std::cos(a) * d.x - std::sin(a) * d.z, d.y, z + std::sin(a) * d.x + std::cos(a) * d.z};
}
inline constexpr double crankRadius = .045, rodLength = .16, crankZ = .45;
inline constexpr Vec cabinFloorCenter{-.455, 0, .43}, cabinFloorHalf{.895, .68, .045};
inline constexpr Vec dashboardCenter{.42, 0, .84}, dashboardHalf{.14, .68, .085};
inline constexpr Vec engineBlockCenter{1.155, 0, .59}, engineBlockHalf{.445, .165, .125};
inline constexpr Vec transmissionCenter{.59, 0, .53}, transmissionHalf{.11, .145, .12};
inline constexpr double firewallX = .61;
inline constexpr std::array<double, 4> cylinderX{1.50, 1.27, 1.04, .81};
inline constexpr std::array<double, 4> firingPhase{0, 3 * pi, pi, 2 * pi}; // 1-3-4-2
enum class Stroke { Power,
                    Exhaust,
                    Intake,
                    Compression };
struct CylinderPose {
    Vec crankPin, wristPin;
    double cyclePhase, intakeLift, exhaustLift, camAngle;
    Stroke stroke;
};
inline double wrapCycle(double radians) {
    if (!std::isfinite(radians))
        throw std::invalid_argument("teaching crank angle must be finite");
    const double p = std::fmod(radians, 4 * pi);
    return p < 0 ? p + 4 * pi : p;
}
inline CylinderPose cylinderPose(int cylinder, double radians) {
    if (cylinder < 0 || cylinder >= 4)
        throw std::out_of_range("teaching cylinder index");
    const double p = wrapCycle(radians - firingPhase[cylinder]);
    const double y = crankRadius * std::sin(p), z = crankZ + crankRadius * std::cos(p);
    const auto lift = [p](double start) {
        return p > start && p < start + pi ? .009 * std::pow(std::sin(p - start), 2) : 0.;
    };
    return {{cylinderX[cylinder], y, z}, {cylinderX[cylinder], 0, z + std::sqrt(rodLength * rodLength - y * y)}, p, lift(2 * pi), lift(pi), wrapCycle(radians) / 2, static_cast<Stroke>(static_cast<int>(p / pi))};
}
// Presentation clock only: RPM is converted at this display boundary, never sent
// to the vehicle solver. A single step is 90 crank degrees, independent of RPM.
inline double advanceTeaching(double degrees, double elapsedS, int rpm, bool step = false) {
    if (!std::isfinite(degrees) || !std::isfinite(elapsedS) || elapsedS < 0 ||
        (rpm != 5 && rpm != 15 && rpm != 30))
        throw std::invalid_argument("invalid teaching clock input");
    const double cycleDurationS = 120. / rpm; // Two crank revolutions per teaching cycle.
    const double next = std::fmod(std::fmod(degrees, 720.) + (step ? 90. : std::fmod(elapsedS, cycleDurationS) * rpm * 6.), 720.);
    return next < 0 ? next + 720 : next;
}
struct TeachingCue {
    bool intake, exhaust, ignition;
    double travel;
};
// Assumed event markers, not combustion, flow rate, temperature or CFD results.
inline TeachingCue teachingCue(const CylinderPose& pose) {
    return {pose.intakeLift > 0, pose.exhaustLift > 0,
            pose.stroke == Stroke::Power && pose.cyclePhase < pi / 6,
            std::fmod(pose.cyclePhase, pi) / pi};
}
} // namespace vehicle::studio
