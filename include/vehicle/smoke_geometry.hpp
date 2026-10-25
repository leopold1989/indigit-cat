#pragma once

#include "vehicle/display_geometry.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <optional>
#include <span>
#include <utility>
#include <vector>

namespace vehicle::display {
enum class SmokeStatus { Ready,
                         EmptyNoFlow,
                         InvalidInput,
                         InvalidObstacles,
                         GeometryRejected };

struct SmokePhaseValue {
    Point along, side;
    double phaseM = 0, wrappedM = 0;
    bool operator==(const SmokePhaseValue&) const = default;
};

struct SmokePhase {
    SmokeStatus status = SmokeStatus::InvalidInput;
    std::optional<SmokePhaseValue> value;
    bool operator==(const SmokePhase&) const = default;
};

enum class SmokeKind : std::uint32_t { Ribbon,
                                       Puff };

inline constexpr std::uint32_t smokeSeed = 0x534D4F4Bu;
inline constexpr double smokeInletM = -5.4, smokeOutletM = 9.6, smokePeriodM = 15;

inline bool validSmokeProfile(BodyProfile profile) {
    switch (profile) {
    case BodyProfile::Coupe:
    case BodyProfile::Fastback:
    case BodyProfile::Track:
        return true;
    }
    return false;
}

inline SmokePhase smokePhase(const FlowInput& f) {
    if (!validSmokeProfile(f.profile) || f.density < 1 || f.density > 3 ||
        !std::isfinite(f.flowX) || !std::isfinite(f.flowY) || !std::isfinite(f.timeS) ||
        !std::isfinite(f.relativeTravelM) || f.timeS < 0)
        return {};
    const double speed = std::hypot(f.flowX, f.flowY), timeTravelM = 2.5 * f.timeS;
    if (!std::isfinite(speed) || !std::isfinite(timeTravelM))
        return {};
    if (speed < 1e-6)
        return {SmokeStatus::EmptyNoFlow, std::nullopt};

    const Point along{f.flowX / speed, f.flowY / speed, 0}, side{-along.y, along.x, 0};
    const double w = along.y * along.y;
    const double longitudinalM = (1 - w) * std::abs(f.relativeTravelM), transverseM = w * timeTravelM;
    const double phaseM = longitudinalM + transverseM;
    if (!std::isfinite(along.x) || !std::isfinite(along.y) || !std::isfinite(w) ||
        !std::isfinite(longitudinalM) || !std::isfinite(transverseM) || !std::isfinite(phaseM))
        return {};
    const double wrappedM = wrap(phaseM, smokePeriodM);
    if (!std::isfinite(wrappedM))
        return {};
    return {SmokeStatus::Ready, SmokePhaseValue{along, side, phaseM, wrappedM}};
}

inline std::optional<double> smokeLifecycle(double uM) {
    if (!std::isfinite(uM) || uM < smokeInletM || uM > smokeOutletM)
        return std::nullopt;
    if (uM == smokeInletM || uM == smokeOutletM)
        return 0;
    const auto smooth = [](double x) {
        const double q = std::clamp(x, 0., 1.);
        return q * q * (3 - 2 * q);
    };
    return smooth((uM - smokeInletM) / .4) * smooth((smokeOutletM - uM) / 1.);
}

inline std::optional<std::uint64_t> smokeStableId(BodyProfile profile, bool internalBody, SmokeKind kind, int nozzle, int slot) {
    if (!validSmokeProfile(profile) || (kind != SmokeKind::Ribbon && kind != SmokeKind::Puff) ||
        nozzle < 0 || nozzle >= 27 || slot < 0 || slot >= (kind == SmokeKind::Puff ? 24 : 57))
        return std::nullopt;
    const std::uint32_t key = (static_cast<std::uint32_t>(profile) << 13) |
                              (static_cast<std::uint32_t>(internalBody) << 12) |
                              (static_cast<std::uint32_t>(kind) << 11) |
                              (static_cast<std::uint32_t>(nozzle) << 6) | static_cast<std::uint32_t>(slot);
    return (std::uint64_t{smokeSeed} << 32) | key;
}

inline double smokeSeedOffsetM(std::uint64_t stableId) {
    std::uint32_t x = static_cast<std::uint32_t>(stableId) ^ smokeSeed;
    x ^= x >> 16;
    x *= 0x85EBCA6Bu;
    x ^= x >> 13;
    x *= 0xC2B2AE35u;
    x ^= x >> 16;
    return static_cast<double>(x) * 0x1p-32 * smokePeriodM;
}

struct SmokeSlotValue {
    std::uint64_t stableId = 0;
    int slot = 0;
    double uM = 0, lifecycle = 0;
    bool operator==(const SmokeSlotValue&) const = default;
};

struct SmokeSlot {
    SmokeStatus status = SmokeStatus::InvalidInput;
    std::optional<SmokeSlotValue> value;
    bool operator==(const SmokeSlot&) const = default;
};

inline SmokeSlot smokeSlot(const FlowInput& f, int nozzle, int slot) {
    const auto phase = smokePhase(f);
    if (!phase.value)
        return {phase.status, std::nullopt};
    if (slot < 0 || slot >= 8 * f.density)
        return {};
    const auto id = smokeStableId(f.profile, f.internalBody, SmokeKind::Puff, nozzle, slot);
    if (!id)
        return {};
    const double distanceM = phase.value->wrappedM + smokePeriodM * slot / (8 * f.density) + smokeSeedOffsetM(*id);
    if (!std::isfinite(distanceM))
        return {};
    const double uM = smokeInletM + wrap(distanceM, smokePeriodM);
    const auto lifecycle = smokeLifecycle(uM);
    if (!lifecycle)
        return {};
    return {SmokeStatus::Ready, SmokeSlotValue{*id, slot, uM, *lifecycle}};
}
struct SmokeTriangle {
    Point a, b, c;
};

struct SmokeBox {
    Point lo, hi;
    bool operator==(const SmokeBox&) const = default;
};

struct SmokeSourceIdentity {
    BodyProfile profile = BodyProfile::Fastback;
    bool internalBody = false, electric = false;
    std::uint64_t geometryVersion = 0, assemblyVersion = 0, contentRevision = 0;
    bool operator==(const SmokeSourceIdentity&) const = default;
};

struct SmokeObstacleValue {
    std::vector<SmokeBox> boxes;
    std::size_t bodySlabCount = 0;
    std::uint64_t identity = 0;
    std::optional<SmokeSourceIdentity> source;
    bool operator==(const SmokeObstacleValue&) const = default;
};

struct SmokeObstacles {
    SmokeStatus status = SmokeStatus::InvalidObstacles;
    std::optional<SmokeObstacleValue> value;
    bool operator==(const SmokeObstacles&) const = default;
};

inline constexpr std::size_t smokeMaxTriangles = 65536, smokeMaxParts = 256, smokeBodySlabs = 64;
inline constexpr double smokeBoxMarginM = 1e-5;
inline const double smokeSupportRadiusM = std::sqrt(2.) * .10;

namespace smoke_detail {
inline bool finite(Point p) {
    return std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z);
}

inline bool validBox(const SmokeBox& box) {
    return finite(box.lo) && finite(box.hi) && box.lo.x <= box.hi.x && box.lo.y <= box.hi.y && box.lo.z <= box.hi.z && finite(box.hi - box.lo);
}

inline std::optional<SmokeBox> expandBox(const SmokeBox& box, double radius) {
    if (!validBox(box) || !std::isfinite(radius) || radius < 0)
        return std::nullopt;
    SmokeBox result{box.lo - Point{radius, radius, radius}, box.hi + Point{radius, radius, radius}};
    if (radius > 0) {
        const double inf = std::numeric_limits<double>::infinity();
        result.lo = {std::nextafter(result.lo.x, -inf), std::nextafter(result.lo.y, -inf), std::nextafter(result.lo.z, -inf)};
        result.hi = {std::nextafter(result.hi.x, inf), std::nextafter(result.hi.y, inf), std::nextafter(result.hi.z, inf)};
    }
    if (!validBox(result))
        return std::nullopt;
    return result;
}

struct Polygon {
    std::array<Point, 8> points{};
    std::size_t size = 0;
};

inline std::optional<Polygon> clipX(const Polygon& source, double plane, bool lower) {
    Polygon result;
    if (source.size == 0)
        return result;
    auto a = source.points[source.size - 1];
    bool aInside = lower ? a.x >= plane : a.x <= plane;
    for (std::size_t i = 0; i < source.size; ++i) {
        const auto b = source.points[i];
        const bool bInside = lower ? b.x >= plane : b.x <= plane;
        if (aInside != bInside) {
            const double denominator = b.x - a.x, numerator = plane - a.x;
            if (!std::isfinite(denominator) || denominator == 0 || !std::isfinite(numerator))
                return std::nullopt;
            const double t = numerator / denominator;
            const Point point{plane, std::lerp(a.y, b.y, t), std::lerp(a.z, b.z, t)};
            if (!std::isfinite(t) || t < 0 || t > 1 || !finite(point) || result.size == result.points.size())
                return std::nullopt;
            result.points[result.size++] = point;
        }
        if (bInside) {
            if (result.size == result.points.size())
                return std::nullopt;
            result.points[result.size++] = b;
        }
        a = b;
        aInside = bInside;
    }
    return result;
}

inline void hashWord(std::uint64_t& hash, std::uint64_t word) {
    for (int byte = 0; byte < 8; ++byte) {
        hash ^= word & 255;
        hash *= 1099511628211ull;
        word >>= 8;
    }
}

inline void hashPoint(std::uint64_t& hash, Point point) {
    for (double coordinate : {point.x, point.y, point.z})
        hashWord(hash, std::bit_cast<std::uint64_t>(coordinate));
}

inline bool validObstacles(const SmokeObstacles& obstacles) {
    if (obstacles.status != SmokeStatus::Ready || !obstacles.value || obstacles.value->boxes.empty() ||
        obstacles.value->boxes.size() > smokeBodySlabs + smokeMaxParts || obstacles.value->bodySlabCount > smokeBodySlabs ||
        obstacles.value->bodySlabCount > obstacles.value->boxes.size())
        return false;
    if (obstacles.value->source && !validSmokeProfile(obstacles.value->source->profile))
        return false;
    for (const auto& box : obstacles.value->boxes)
        if (!validBox(box))
            return false;
    return true;
}
} // namespace smoke_detail

inline SmokeObstacles buildSmokeObstacles(std::span<const SmokeTriangle> triangles, std::span<const SmokeBox> parts,
                                          std::optional<SmokeSourceIdentity> source = std::nullopt) {
    if (triangles.size() > smokeMaxTriangles || parts.size() > smokeMaxParts || (triangles.empty() && parts.empty()) ||
        (source && !validSmokeProfile(source->profile)))
        return {};
    SmokeObstacleValue value;
    value.boxes.reserve(smokeBodySlabs + parts.size());
    value.source = source;
    std::uint64_t identity = 14695981039346656037ull;
    smoke_detail::hashWord(identity, 1);
    smoke_detail::hashWord(identity, triangles.size());
    smoke_detail::hashWord(identity, parts.size());
    smoke_detail::hashWord(identity, source.has_value());
    if (source) {
        smoke_detail::hashWord(identity, static_cast<std::uint64_t>(source->profile));
        smoke_detail::hashWord(identity, source->internalBody);
        smoke_detail::hashWord(identity, source->electric);
        smoke_detail::hashWord(identity, source->geometryVersion);
        smoke_detail::hashWord(identity, source->assemblyVersion);
        smoke_detail::hashWord(identity, source->contentRevision);
    }
    double minX = std::numeric_limits<double>::max(), maxX = std::numeric_limits<double>::lowest();
    for (const auto& triangle : triangles)
        for (auto point : {triangle.a, triangle.b, triangle.c}) {
            if (!smoke_detail::finite(point))
                return {};
            minX = std::min(minX, point.x);
            maxX = std::max(maxX, point.x);
            smoke_detail::hashPoint(identity, point);
        }
    if (!triangles.empty()) {
        if (!std::isfinite(maxX - minX))
            return {};
        const std::size_t count = minX == maxX ? 1 : smokeBodySlabs;
        std::array<std::optional<SmokeBox>, smokeBodySlabs> slabs{};
        for (std::size_t i = 0; i < count; ++i) {
            const double lo = std::lerp(minX, maxX, static_cast<double>(i) / count);
            const double hi = std::lerp(minX, maxX, static_cast<double>(i + 1) / count);
            if (!std::isfinite(lo) || !std::isfinite(hi) || (count > 1 && hi <= lo))
                return {};
            for (const auto& triangle : triangles) {
                if (std::max({triangle.a.x, triangle.b.x, triangle.c.x}) < lo || std::min({triangle.a.x, triangle.b.x, triangle.c.x}) > hi)
                    continue;
                const smoke_detail::Polygon polygon{{triangle.a, triangle.b, triangle.c}, 3};
                const auto clippedLo = smoke_detail::clipX(polygon, lo, true);
                if (!clippedLo)
                    return {};
                const auto clipped = smoke_detail::clipX(*clippedLo, hi, false);
                if (!clipped)
                    return {};
                for (std::size_t vertex = 0; vertex < clipped->size; ++vertex) {
                    const auto point = clipped->points[vertex];
                    if (!slabs[i])
                        slabs[i] = SmokeBox{{lo, point.y, std::min(0., point.z)}, {hi, point.y, std::max(0., point.z)}};
                    auto& box = *slabs[i];
                    box.lo.y = std::min(box.lo.y, point.y);
                    box.hi.y = std::max(box.hi.y, point.y);
                    box.lo.z = std::min(box.lo.z, point.z);
                    box.hi.z = std::max(box.hi.z, point.z);
                }
            }
            if (slabs[i]) {
                const auto expanded = smoke_detail::expandBox(*slabs[i], smokeBoxMarginM);
                if (!expanded)
                    return {};
                value.boxes.push_back(*expanded);
            }
        }
    }
    value.bodySlabCount = value.boxes.size();
    for (const auto& part : parts) {
        const auto expanded = smoke_detail::expandBox(part, smokeBoxMarginM);
        if (!expanded)
            return {};
        value.boxes.push_back(*expanded);
        smoke_detail::hashPoint(identity, part.lo);
        smoke_detail::hashPoint(identity, part.hi);
    }
    if (value.boxes.empty())
        return {};
    value.identity = identity;
    return {SmokeStatus::Ready, std::move(value)};
}

namespace smoke_detail {
// Caller owns validated boxes. Public guards below still validate mutable input.
inline bool segmentOutside(std::span<const SmokeBox> boxes, Point a, Point b, double radiusM, std::size_t* collisionBox = nullptr) {
    if (collisionBox)
        *collisionBox = smokeBodySlabs + smokeMaxParts;
    if (!smoke_detail::finite(a) || !smoke_detail::finite(b) ||
        !std::isfinite(radiusM) || radiusM < 0 || !std::isfinite(std::min(a.z, b.z) - radiusM) || std::min(a.z, b.z) - radiusM <= 0)
        return false;
    const Point delta = b - a;
    if (!smoke_detail::finite(delta))
        return false;
    for (std::size_t index = 0; index < boxes.size(); ++index) {
        const auto box = smoke_detail::expandBox(boxes[index], radiusM);
        if (!box)
            return false;
        double first = 0, last = 1;
        const std::array<double, 3> origin{a.x, a.y, a.z}, endpoint{b.x, b.y, b.z}, velocity{delta.x, delta.y, delta.z},
            lo{box->lo.x, box->lo.y, box->lo.z}, hi{box->hi.x, box->hi.y, box->hi.z};
        bool intersects = true;
        for (int axis = 0; axis < 3; ++axis) {
            if (std::max(origin[axis], endpoint[axis]) < lo[axis] || std::min(origin[axis], endpoint[axis]) > hi[axis]) {
                intersects = false;
                break;
            }
            if (velocity[axis] == 0)
                continue;
            const double nearNumerator = lo[axis] - origin[axis], farNumerator = hi[axis] - origin[axis];
            if (!std::isfinite(nearNumerator) || !std::isfinite(farNumerator))
                return false;
            double near = nearNumerator / velocity[axis], far = farNumerator / velocity[axis];
            if (!std::isfinite(near) || !std::isfinite(far))
                return false;
            if (near > far)
                std::swap(near, far);
            near = std::nextafter(near, -std::numeric_limits<double>::infinity());
            far = std::nextafter(far, std::numeric_limits<double>::infinity());
            if (!std::isfinite(near) || !std::isfinite(far))
                return false;
            first = std::max(first, near);
            last = std::min(last, far);
            if (first > last) {
                intersects = false;
                break;
            }
        }
        if (intersects) {
            if (collisionBox)
                *collisionBox = index;
            return false;
        }
    }
    return true;
}
} // namespace smoke_detail

inline bool smokeSegmentOutside(const SmokeObstacles& obstacles, Point a, Point b, double radiusM, std::size_t* collisionBox = nullptr) {
    if (collisionBox)
        *collisionBox = smokeBodySlabs + smokeMaxParts;
    return smoke_detail::validObstacles(obstacles) && smoke_detail::segmentOutside(obstacles.value->boxes, a, b, radiusM, collisionBox);
}

struct SmokePathValue {
    FlowInput input;
    SmokePhaseValue frame;
    SmokeObstacles obstacles;
    std::vector<SmokeBox> flowBoxes;
    std::vector<double> rampsM;
    std::vector<bool> active;
    std::array<FlowNozzle, 27> nozzles;
    double supportUM = 0, supportVM = 0;
};

struct SmokePath {
    SmokeStatus status = SmokeStatus::InvalidInput;
    std::optional<SmokePathValue> value;
    int retries = 0, rejectedNozzle = -1, rejectedSegment = -1, rejectedBox = -1;
};

struct SmokePointValue {
    Point center;
    double uM = 0;
    bool operator==(const SmokePointValue&) const = default;
};

struct SmokePoint {
    SmokeStatus status = SmokeStatus::InvalidInput;
    std::optional<SmokePointValue> value;
    bool operator==(const SmokePoint&) const = default;
};

namespace smoke_detail {
inline double smooth(double q) {
    q = std::clamp(q, 0., 1.);
    return q * q * (3 - 2 * q);
}

inline double outerMax(double a, double b) {
    const double e = std::min(.01, std::min(a, b));
    if (e == 0)
        return std::max(a, b);
    const double overlap = std::max(0., e - std::abs(a - b));
    return std::max(a, b) + overlap * overlap / (4 * e);
}

inline double gate(const SmokeBox& box, double ramp, double u, double supportUM) {
    const double lo = box.lo.x - supportUM, hi = box.hi.x + supportUM;
    return smooth((u - lo + ramp) / ramp) * smooth((hi + ramp - u) / ramp);
}

inline std::optional<Point> routePoint(const SmokePathValue& path, const FlowNozzle& nozzle, double u) {
    double lateral = nozzle.lateralM, height = nozzle.heightM;
    if (u != smokeInletM && u != smokeOutletM) {
        const bool negative = lateral < 0 || (lateral == 0 && nozzle.row == 0);
        double support = 0;
        for (std::size_t i = 0; i < path.flowBoxes.size(); ++i) {
            if (!path.active[i])
                continue;
            const auto& box = path.flowBoxes[i];
            double need = 0;
            if (nozzle.row == 2)
                need = std::max(0., box.hi.z + smokeSupportRadiusM + .02 + .0105);
            else if (height + smokeSupportRadiusM + .0105 >= box.lo.z && height - smokeSupportRadiusM - .0105 <= box.hi.z)
                need = std::max(0., (negative ? -box.lo.y : box.hi.y) + path.supportVM + .02 + .03);
            support = outerMax(support, need * gate(box, path.rampsM[i], u, path.supportUM));
        }
        if (nozzle.row == 2)
            height = outerMax(height, support);
        else {
            const int first = negative ? (nozzle.row == 0 ? 4 : 3) : (nozzle.row == 0 ? 5 : 4), step = negative ? -1 : 1;
            double distance = 0;
            for (int col = first; col >= 0 && col < 9; col += step) {
                const double base = std::abs(path.nozzles[nozzle.row * 9 + col].lateralM);
                distance = outerMax(base, col == first ? support : distance + .12);
                if (col == nozzle.column)
                    break;
            }
            lateral = negative ? -distance : distance;
        }
    }
    const auto result = path.frame.along * u + path.frame.side * lateral + Point{0, 0, height};
    if (!finite(result))
        return std::nullopt;
    return result;
}
} // namespace smoke_detail

namespace smoke_detail {
inline SmokePoint pathPoint(const SmokePath& path, const FlowNozzle& nozzle, double uM, Point flowDisplacement = {}) {
    if (path.status != SmokeStatus::Ready)
        return {path.status, std::nullopt};
    if (!path.value)
        return {};
    if (!std::isfinite(uM) || uM < smokeInletM || uM > smokeOutletM || nozzle.row < 0 || nozzle.row >= 3 || nozzle.column < 0 || nozzle.column >= 9 ||
        !smoke_detail::finite(flowDisplacement) || flowDisplacement.x != 0 || std::abs(flowDisplacement.y) > .03 || std::abs(flowDisplacement.z) > .0105)
        return {};
    const auto& data = *path.value;
    const auto& original = data.nozzles[nozzle.row * 9 + nozzle.column];
    if (nozzle.lateralM != original.lateralM || nozzle.heightM != original.heightM)
        return {};
    const auto point = smoke_detail::routePoint(data, nozzle, uM);
    if (!point)
        return {SmokeStatus::GeometryRejected, std::nullopt};
    const auto center = *point + data.frame.side * flowDisplacement.y + Point{0, 0, flowDisplacement.z};
    if (!segmentOutside(data.obstacles.value->boxes, center, center, smokeSupportRadiusM))
        return {SmokeStatus::GeometryRejected, std::nullopt};
    return {SmokeStatus::Ready, SmokePointValue{center, uM}};
}
} // namespace smoke_detail

inline SmokePoint smokePathPoint(const SmokePath& path, const FlowNozzle& nozzle, double uM, Point flowDisplacement = {}) {
    if (path.status == SmokeStatus::Ready && path.value && !smoke_detail::validObstacles(path.value->obstacles))
        return {SmokeStatus::GeometryRejected, std::nullopt};
    return smoke_detail::pathPoint(path, nozzle, uM, flowDisplacement);
}

// DES-015 section 4: all style values are assumed display choices, not physics.
inline constexpr std::size_t smokeMaxRibbons = 27, smokeMaxSamples = 1539, smokeMaxPuffs = 648;
inline constexpr std::uint32_t smokeAlgorithmVersion = 1;
inline SmokePath prepareSmokePath(const FlowInput& input, const SmokeObstacles& obstacles) {
    const auto phase = smokePhase(input);
    if (!phase.value)
        return {phase.status};
    if (!smoke_detail::validObstacles(obstacles) || (obstacles.value->source &&
                                                     (obstacles.value->source->profile != input.profile || obstacles.value->source->internalBody != input.internalBody)))
        return {SmokeStatus::InvalidObstacles};
    SmokePathValue data;
    data.input = input;
    data.frame = *phase.value;
    data.supportUM = smokeSupportRadiusM * (std::abs(data.frame.along.x) + std::abs(data.frame.along.y));
    data.supportVM = smokeSupportRadiusM * (std::abs(data.frame.side.x) + std::abs(data.frame.side.y));
    data.obstacles = obstacles;
    data.nozzles = flowNozzles(input);
    data.flowBoxes.reserve(obstacles.value->boxes.size());
    data.rampsM.reserve(obstacles.value->boxes.size());
    data.active.reserve(obstacles.value->boxes.size());
    for (int row = 0; row < 3; ++row)
        for (int col = 1; col < 9; ++col)
            if (data.nozzles[row * 9 + col].lateralM - data.nozzles[row * 9 + col - 1].lateralM < .12)
                return {SmokeStatus::GeometryRejected};
    const double inf = std::numeric_limits<double>::infinity();
    for (const auto& box : obstacles.value->boxes) {
        SmokeBox flow{{inf, inf, inf}, {-inf, -inf, -inf}};
        for (int corner = 0; corner < 8; ++corner) {
            const Point p{corner & 1 ? box.hi.x : box.lo.x, corner & 2 ? box.hi.y : box.lo.y, corner & 4 ? box.hi.z : box.lo.z};
            const Point q{p.x * data.frame.along.x + p.y * data.frame.along.y, p.x * data.frame.side.x + p.y * data.frame.side.y, p.z};
            if (!smoke_detail::finite(q))
                return {SmokeStatus::InvalidObstacles};
            flow.lo = {std::min(flow.lo.x, q.x), std::min(flow.lo.y, q.y), std::min(flow.lo.z, q.z)};
            flow.hi = {std::max(flow.hi.x, q.x), std::max(flow.hi.y, q.y), std::max(flow.hi.z, q.z)};
        }
        if (!smoke_detail::validBox(flow))
            return {SmokeStatus::InvalidObstacles};
        data.flowBoxes.push_back(flow);
        data.rampsM.push_back(1.);
        bool active = flow.hi.z + smokeSupportRadiusM + .02 + .0105 > data.nozzles[18].heightM - .01;
        for (int row : {0, 1}) {
            const double height = data.nozzles[row * 9].heightM;
            active = active || (height + smokeSupportRadiusM + .0105 >= flow.lo.z && height - smokeSupportRadiusM - .0105 <= flow.hi.z);
        }
        data.active.push_back(active);
    }
    const int segments = 32 + 12 * (input.density - 1);
    SmokePath failure{SmokeStatus::GeometryRejected};
    for (int attempt = 0; attempt <= 4; ++attempt) {
        failure.retries = attempt;
        for (std::size_t box = 0; box < data.flowBoxes.size(); ++box)
            if (data.active[box] && (data.flowBoxes[box].lo.x - data.supportUM - data.rampsM[box] < smokeInletM ||
                                     data.flowBoxes[box].hi.x + data.supportUM + data.rampsM[box] > smokeOutletM)) {
                failure.rejectedBox = static_cast<int>(box);
                return failure;
            }
        bool safe = true;
        std::size_t collisionBox = smokeBodySlabs + smokeMaxParts;
        for (std::size_t nozzle = 0; nozzle < data.nozzles.size() && safe; ++nozzle) {
            std::optional<Point> previous;
            for (int segment = 0; segment <= segments; ++segment) {
                const double u = smokeInletM + smokePeriodM * segment / segments;
                const auto point = smoke_detail::routePoint(data, data.nozzles[nozzle], u);
                if (!point || !smoke_detail::segmentOutside(obstacles.value->boxes, *point, *point, smokeSupportRadiusM, &collisionBox) ||
                    (previous && !smoke_detail::segmentOutside(obstacles.value->boxes, *previous, *point, .04, &collisionBox))) {
                    safe = false;
                    failure.rejectedNozzle = static_cast<int>(nozzle);
                    failure.rejectedSegment = segment;
                    failure.rejectedBox = collisionBox < data.flowBoxes.size() ? static_cast<int>(collisionBox) : -1;
                    break;
                }
                previous = point;
            }
        }
        if (safe)
            return {SmokeStatus::Ready, std::move(data), attempt};
        if (attempt == 4 || collisionBox >= data.flowBoxes.size())
            return failure;
        data.rampsM[collisionBox] += smokePeriodM / segments;
    }
    return failure;
}

enum class SmokeReason { None,
                         InvalidInput,
                         NoFlow,
                         InvalidObstacles,
                         RouteRejected,
                         UnsafeRibbon,
                         UnsafePuff };

struct SmokeSample {
    Point center;
    double uM = 0, age = 0, lifecycle = 0, halfWidthM = 0, opacity = 0;
    std::uint64_t stableId = 0;
    int nozzle = 0, slot = 0;
    bool operator==(const SmokeSample&) const = default;
};

struct SmokeRibbon {
    int nozzle = 0;
    std::size_t first = 0, count = 0;
    bool operator==(const SmokeRibbon&) const = default;
};

struct SmokeIdentity {
    FlowInput input;
    std::uint64_t obstacleIdentity = 0;
    std::optional<SmokeSourceIdentity> source;
    // The entire style is frozen in this algorithm version; no runtime settings.
    std::uint32_t algorithmVersion = smokeAlgorithmVersion, seed = smokeSeed;
    bool operator==(const SmokeIdentity&) const = default;
};

struct SmokeGeometry {
    SmokeStatus status = SmokeStatus::InvalidInput;
    SmokeReason reason = SmokeReason::InvalidInput;
    std::optional<SmokeIdentity> identity;
    std::optional<SmokePhaseValue> phase;
    std::vector<SmokeRibbon> ribbons;
    std::vector<SmokeSample> samples, puffs;
    std::size_t ribbonQuads = 0, puffQuads = 0, triangles = 0, rejected = 0;
    int rejectedNozzle = -1, rejectedSegment = -1, rejectedBox = -1;
    bool operator==(const SmokeGeometry&) const = default;

    void clear(SmokeStatus nextStatus, SmokeReason nextReason) {
        status = nextStatus;
        reason = nextReason;
        identity.reset();
        phase.reset();
        ribbons.clear();
        samples.clear();
        puffs.clear();
        ribbonQuads = puffQuads = triangles = rejected = 0;
        rejectedNozzle = rejectedSegment = rejectedBox = -1;
    }
};

namespace smoke_detail {
inline SmokeReason reasonFor(SmokeStatus status) {
    switch (status) {
    case SmokeStatus::Ready:
        return SmokeReason::None;
    case SmokeStatus::EmptyNoFlow:
        return SmokeReason::NoFlow;
    case SmokeStatus::InvalidInput:
        return SmokeReason::InvalidInput;
    case SmokeStatus::InvalidObstacles:
        return SmokeReason::InvalidObstacles;
    case SmokeStatus::GeometryRejected:
        return SmokeReason::RouteRejected;
    }
    return SmokeReason::InvalidInput;
}

inline void rejectGeometry(SmokeGeometry& out, SmokeReason reason, int nozzle, int segment, int box = -1) {
    out.clear(SmokeStatus::GeometryRejected, reason);
    out.rejected = 1;
    out.rejectedNozzle = nozzle;
    out.rejectedSegment = segment;
    out.rejectedBox = box;
}

inline double rowAngle(const FlowInput& input, int row) {
    const auto id = *smokeStableId(input.profile, input.internalBody, SmokeKind::Ribbon, row * 9, 0);
    return 2 * pi * smokeSeedOffsetM(id) / smokePeriodM;
}

inline std::optional<SmokeSample> sample(const FlowInput& input, const SmokePath& path, const SmokePhaseValue& phase,
                                         double exitUM, int nozzle, int slot, double uM, SmokeKind kind) {
    const bool puff = kind == SmokeKind::Puff;
    const double wake = smooth((uM - exitUM) / std::max(.1, smokeOutletM - exitUM));
    const double angle = rowAngle(input, nozzle / 9);
    const double amplitude = .03 * wake * smooth((smokeOutletM - uM) / 1.);
    const double wave = 2 * pi * (uM / 3 - phase.wrappedM / smokePeriodM) + angle;
    const Point displacement{0, amplitude * std::sin(wave), .35 * amplitude * std::cos(wave)};
    const auto point = pathPoint(path, path.value->nozzles[nozzle], uM, displacement);
    const auto life = smokeLifecycle(uM);
    if (!point.value || !life)
        return std::nullopt;
    const double halfWidth = puff ? .04 + .06 * wake : .015 + .025 * wake;
    const double opacity = puff ? .12 * *life * (.72 + .28 * wake)
                                : .18 * *life * (.82 + .18 * std::cos(2 * pi * (uM - phase.wrappedM) / smokePeriodM + angle));
    if (!std::isfinite(halfWidth) || !std::isfinite(opacity) || !finite(displacement))
        return std::nullopt;
    return SmokeSample{point.value->center, uM, (uM - smokeInletM) / smokePeriodM, *life, halfWidth, opacity,
                       *smokeStableId(input.profile, input.internalBody, kind, nozzle, slot), nozzle, slot};
}

// Only prepared, owned paths enter here; the public generation boundary validates
// external input. Every displaced segment and puff support is still checked.
inline void generateGeometry(const FlowInput& input, const SmokePath& path, const SmokePhaseValue& phase, SmokeGeometry& out) {
    out.clear(path.status, reasonFor(path.status));
    if (path.status != SmokeStatus::Ready || !path.value) {
        if (path.status == SmokeStatus::GeometryRejected)
            rejectGeometry(out, SmokeReason::RouteRejected, path.rejectedNozzle, path.rejectedSegment, path.rejectedBox);
        return;
    }
    out.ribbons.reserve(smokeMaxRibbons);
    out.samples.reserve(smokeMaxSamples);
    out.puffs.reserve(smokeMaxPuffs);
    double exitUM = smokeInletM;
    for (const auto& box : path.value->flowBoxes)
        exitUM = std::max(exitUM, box.hi.x + path.value->supportUM);
    const int segments = 32 + 12 * (input.density - 1), slots = 8 * input.density;
    const auto& obstacles = path.value->obstacles;
    std::size_t collision = smokeBodySlabs + smokeMaxParts;
    for (int nozzle = 0; nozzle < 27; ++nozzle) {
        const std::size_t first = out.samples.size();
        for (int i = 0; i <= segments; ++i) {
            const double u = smokeInletM + smokePeriodM * i / segments;
            const auto value = sample(input, path, phase, exitUM, nozzle, i, u, SmokeKind::Ribbon);
            if (!value || (i && !segmentOutside(obstacles.value->boxes, out.samples.back().center, value->center,
                                                std::max(out.samples.back().halfWidthM, value->halfWidthM), &collision))) {
                rejectGeometry(out, SmokeReason::UnsafeRibbon, nozzle, i,
                               collision < obstacles.value->boxes.size() ? static_cast<int>(collision) : -1);
                return;
            }
            out.samples.push_back(*value);
        }
        out.ribbons.push_back({nozzle, first, static_cast<std::size_t>(segments + 1)});
        for (int slot = 0; slot < slots; ++slot) {
            const auto transport = smokeSlot(input, nozzle, slot);
            const auto value = transport.value ? sample(input, path, phase, exitUM, nozzle, slot, transport.value->uM, SmokeKind::Puff) : std::nullopt;
            if (!value || !segmentOutside(obstacles.value->boxes, value->center, value->center, std::sqrt(2.) * value->halfWidthM, &collision)) {
                rejectGeometry(out, SmokeReason::UnsafePuff, nozzle, slot,
                               collision < obstacles.value->boxes.size() ? static_cast<int>(collision) : -1);
                return;
            }
            out.puffs.push_back(*value);
        }
    }
    out.ribbonQuads = 27 * segments;
    out.puffQuads = out.puffs.size();
    out.triangles = 2 * (out.ribbonQuads + out.puffQuads);
    out.identity = SmokeIdentity{input, obstacles.value->identity, obstacles.value->source};
    out.phase = phase;
    out.status = SmokeStatus::Ready;
    out.reason = SmokeReason::None;
}
} // namespace smoke_detail

inline void generateSmoke(const FlowInput& input, const SmokeObstacles& obstacles, SmokeGeometry& out) {
    out.clear(SmokeStatus::InvalidInput, SmokeReason::InvalidInput);
    const auto phase = smokePhase(input);
    if (!phase.value) {
        out.clear(phase.status, smoke_detail::reasonFor(phase.status));
        return;
    }
    const auto path = prepareSmokePath(input, obstacles);
    smoke_detail::generateGeometry(input, path, *phase.value, out);
}

class SmokeCache {
  public:
    const SmokeGeometry& current() const { return geometry_; }
    std::size_t pathBuilds() const { return pathBuilds_; }
    std::size_t generations() const { return generations_; }
    std::size_t pathCapacity() const {
        if (!path_.value)
            return 0;
        const auto& p = *path_.value;
        return p.obstacles.value->boxes.capacity() + p.flowBoxes.capacity() + p.rampsM.capacity() + p.active.capacity();
    }

    const SmokeGeometry& generate(const FlowInput& input, const SmokeObstacles& obstacles) {
        const auto phase = smokePhase(input);
        if (!phase.value) {
            geometry_.clear(phase.status, smoke_detail::reasonFor(phase.status));
            path_.status = phase.status;
            return geometry_;
        }
        // Equality includes box contents and source version, not a caller's hash
        // alone. An exact match to our owned validated data needs no box rescan.
        const bool sameObstacles = path_.status == SmokeStatus::Ready && path_.value && path_.value->obstacles == obstacles;
        if (sameObstacles && geometry_.identity && geometry_.identity->input == input)
            return geometry_;
        const bool samePath = sameObstacles && path_.value->frame.along == phase.value->along &&
                              path_.value->input.density == input.density && path_.value->input.profile == input.profile &&
                              path_.value->input.internalBody == input.internalBody;
        geometry_.clear(SmokeStatus::InvalidInput, SmokeReason::InvalidInput);
        if (!samePath) {
            path_ = prepareSmokePath(input, obstacles);
            ++pathBuilds_;
        }
        ++generations_;
        smoke_detail::generateGeometry(input, path_, *phase.value, geometry_);
        if (geometry_.status != SmokeStatus::Ready)
            path_.status = geometry_.status;
        return geometry_;
    }

  private:
    SmokeGeometry geometry_;
    SmokePath path_;
    std::size_t pathBuilds_ = 0, generations_ = 0;
};
} // namespace vehicle::display
