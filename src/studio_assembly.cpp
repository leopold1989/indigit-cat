#include "vehicle/studio_assembly.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <cstdint>
#include <iomanip>
#include <sstream>
#include <string_view>
#include <utility>

namespace vehicle::studio {
namespace {
void validateDimensions(MechanismDimensions d) {
    if (!std::isfinite(d.crankRadiusM) || !std::isfinite(d.rodLengthM) || !std::isfinite(d.crankHeightM) ||
        d.crankRadiusM <= 0 || d.rodLengthM <= d.crankRadiusM || !std::isfinite(d.rodLengthM * d.rodLengthM) ||
        !std::isfinite(d.crankHeightM + d.crankRadiusM + d.rodLengthM))
        throw std::invalid_argument("invalid crank/rod dimensions");
}
void validateTransform(const AssemblyTransform& t) {
    double norm = 0;
    for (double q : t.rotation) {
        if (!std::isfinite(q))
            throw std::invalid_argument("non-finite assembly quaternion");
        norm += q * q;
    }
    if (!std::isfinite(t.translation.x) || !std::isfinite(t.translation.y) || !std::isfinite(t.translation.z) ||
        !std::isfinite(norm) || std::abs(norm - 1) > 1e-12)
        throw std::invalid_argument("assembly transform must be rigid");
}
void appendDouble(std::string& bytes, double value) {
    const auto bits = std::bit_cast<std::uint64_t>(value == 0 ? 0. : value);
    for (unsigned i = 0; i < 8; ++i)
        bytes.push_back(static_cast<char>((bits >> (8 * i)) & 255));
}
} // namespace
double wrapCycle(double radians) {
    if (!std::isfinite(radians))
        throw std::invalid_argument("teaching crank angle must be finite");
    const double p = std::fmod(radians, 4 * pi);
    return p < 0 ? p + 4 * pi : p;
}
CylinderPose cylinderPose(int cylinder, double radians, MechanismDimensions d) {
    if (cylinder < 0 || cylinder >= 4)
        throw std::out_of_range("teaching cylinder index");
    validateDimensions(d);
    const double p = wrapCycle(radians - firingPhase[cylinder]);
    const double y = d.crankRadiusM * std::sin(p), z = d.crankHeightM + d.crankRadiusM * std::cos(p);
    const auto lift = [p](double start) {
        return p > start && p < start + pi ? valveTravelM * std::pow(std::sin(p - start), 2) : 0.;
    };
    return {{cylinderX[cylinder], y, z}, {cylinderX[cylinder], 0, z + std::sqrt(d.rodLengthM * d.rodLengthM - y * y)}, p, lift(2 * pi), lift(pi), wrapCycle(radians) / 2, static_cast<Stroke>(static_cast<int>(p / pi))};
}
double advanceTeaching(double degrees, double elapsedS, int rpm, bool step) {
    if (!std::isfinite(degrees) || !std::isfinite(elapsedS) || elapsedS < 0 || (rpm != 5 && rpm != 15 && rpm != 30))
        throw std::invalid_argument("invalid teaching clock input");
    const double cycleDurationS = 120. / rpm;
    const double next = std::fmod(std::fmod(degrees, 720.) + (step ? 90. : std::fmod(elapsedS, cycleDurationS) * rpm * 6.), 720.);
    return next < 0 ? next + 720 : next;
}
TeachingCue teachingCue(const CylinderPose& pose) {
    return {pose.intakeLift > 0, pose.exhaustLift > 0, pose.stroke == Stroke::Power && pose.cyclePhase < pi / 6,
            std::fmod(pose.cyclePhase, pi) / pi};
}
const char* strokeName(Stroke s) {
    switch (s) {
    case Stroke::Power:
        return "power";
    case Stroke::Exhaust:
        return "exhaust";
    case Stroke::Intake:
        return "intake";
    case Stroke::Compression:
        return "compression";
    }
    throw std::invalid_argument("unknown teaching stroke");
}
Vec AssemblyTransform::apply(Vec p) const {
    validateTransform(*this);
    const Vec q{rotation[1], rotation[2], rotation[3]};
    const auto t = cross(q, p) * 2;
    return p + t * rotation[0] + cross(q, t) + translation;
}
AssemblyTransform hoodTransform(double degrees) {
    if (!std::isfinite(degrees) || degrees < 0 || degrees > 65)
        throw std::invalid_argument("hood angle outside [0,65] degrees");
    const double a = -degrees * pi / 180;
    AssemblyTransform t{{}, {std::cos(a / 2), 0, std::sin(a / 2), 0}};
    const Vec hinge{1.02, 0, top(1.02, 0).z};
    t.translation = hinge - t.apply(hinge);
    return t;
}
Vec openedHood(Vec p, double degrees) {
    return hoodTransform(degrees).apply(p);
}
EngineLayout engineLayout(EngineMode mode) {
    switch (mode) {
    case EngineMode::Assembled:
        return {};
    case EngineMode::Inspection:
        return {0, 0, 0, false, false, true};
    case EngineMode::Cutaway:
        return {0, 0, 0, true, false, false};
    case EngineMode::Exploded:
        return {.28, .52, -.20, true, true, true};
    }
    throw std::invalid_argument("unknown engine inspection mode");
}
StudioAssembly makeStudioAssembly(const AssemblyRequest& r) {
    validateDimensions(r.dimensions);
    validateTransform(r.engineToBody);
    const auto layout = engineLayout(r.mode);
    const auto hood = hoodTransform(r.hoodDegrees);
    const double phase = wrapCycle(r.crankRadians);
    switch (r.kind) {
    case AssemblyKind::Teaching:
        break;
    case AssemblyKind::Engineering:
        if (r.hoodDegrees != 0 || r.mode != EngineMode::Assembled)
            throw std::invalid_argument("engineering assembly requires closed hood and no teaching section/explosion");
        break;
    default:
        throw std::invalid_argument("unknown assembly kind");
    }
    StudioAssembly a{r, layout, hood, {}, {}, {}, {}};
    if (!r.mechanismGeometryAvailable)
        return a;
    std::array<CylinderPose, 4> cylinders;
    for (int i = 0; i < 4; ++i) {
        auto p = cylinderPose(i, phase, r.dimensions);
        p.crankPin = r.engineToBody.apply(p.crankPin);
        p.wristPin = r.engineToBody.apply(p.wristPin);
        cylinders[i] = p;
        for (double side : {-1., 1.})
            for (double dx : {-.027, .027}) {
                const double lift = side > 0 ? p.intakeLift : p.exhaustLift;
                const Vec seat{cylinderX[i] + dx, side * .048, valveSeatM + layout.headLiftM - lift};
                a.valves.push_back({i, side > 0, r.engineToBody.apply(seat), r.engineToBody.apply(seat + Vec{0, 0, valveStemLengthM})});
            }
    }
    a.cylinders = cylinders;
    const auto addAccessory = [&](const char* id, Vec center, double radius, double angle) {
        a.accessories.push_back({id, r.engineToBody.apply(center), radius, angle});
    };
    addAccessory("crank-pulley", {1.69, 0, r.dimensions.crankHeightM}, .040, phase);
    addAccessory("accessory-left", {1.69, .20, .52}, .040, phase);
    addAccessory("accessory-right", {1.69, -.15, .56}, .040, phase);
    addAccessory("flywheel", {.64, 0, r.dimensions.crankHeightM}, .135, phase);
    addAccessory("exhaust-cam", {1.69, -.065, .80 + layout.headLiftM}, camGearRadiusM, phase / 2);
    addAccessory("intake-cam", {1.69, .065, .80 + layout.headLiftM}, camGearRadiusM, phase / 2);
    // The main journals stop before each crank throw; a continuous centre shaft
    // would intersect the connecting rod on the upward branch at BDC.
    double start = .67;
    for (auto it = cylinderX.rbegin(); it != cylinderX.rend(); ++it) {
        a.journals.push_back({r.engineToBody.apply({start, 0, r.dimensions.crankHeightM}),
                              r.engineToBody.apply({*it - journalHalfGapM, 0, r.dimensions.crankHeightM}), .022});
        start = *it + journalHalfGapM;
    }
    a.journals.push_back({r.engineToBody.apply({start, 0, r.dimensions.crankHeightM}),
                          r.engineToBody.apply({1.68, 0, r.dimensions.crankHeightM}), .022});
    return a;
}
void requireEngineeringAssembly(const StudioAssembly& a) {
    if (a.request.kind != AssemblyKind::Engineering || a.request.mode != EngineMode::Assembled || a.request.hoodDegrees != 0 || !a.cylinders)
        throw std::invalid_argument("teaching or missing assembly cannot be used as engineering geometry");
    const auto& t = a.request.engineToBody;
    if (t.translation.x != 0 || t.translation.y != 0 || t.translation.z != 0 ||
        t.rotation != std::array<double, 4>{1, 0, 0, 0})
        throw std::invalid_argument("engineering packaging requires the nominal engine-to-body transform");
    const auto d = a.request.dimensions;
    if (d.crankRadiusM != crankRadius || d.rodLengthM != rodLength || d.crankHeightM != crankZ)
        throw std::invalid_argument("engineering packaging requires nominal mechanism dimensions");
    for (const auto& bound : assemblyClearances(a))
        if (bound.lowerBoundM < .001)
            throw std::invalid_argument("engineering assembly violates a defined diagnostic clearance");
    for (const auto& bound : assemblyMaterialClearances(a))
        if (bound.lowerBoundM < .001)
            throw std::invalid_argument("engineering assembly violates occupied material clearance");
}
std::vector<AssemblyClearance> assemblyClearances(const StudioAssembly& a) {
    if (!a.cylinders)
        return {};
    const auto d = a.request.dimensions;
    return {{"piston-to-valve", valveSeatM - valveTravelM + a.layout.headLiftM - (d.crankHeightM + d.crankRadiusM + d.rodLengthM + pistonTopM)},
            {"piston-to-bore", boreRadiusM - pistonRadiusM - pistonRingTubeM},
            {"rod-to-main-journal", journalHalfGapM - rodRadiusM},
            {"adjacent-piston", .23 - 2 * (pistonRadiusM + pistonRingTubeM)}};
}

static AssemblyCaseConstruction makeCaseConstruction(EngineMode mode) {
    const auto layout = engineLayout(mode);
    AssemblyCaseConstruction out;
    const auto bayConstruction = engineBayConstruction(mode);
    const auto& sourcePorts = bayConstruction.sockets;
    const auto events = [](std::vector<double>& v, double low, double high) {
        for (auto& x : v)
            x = std::clamp(x, low, high);
        std::sort(v.begin(), v.end());
        v.erase(std::unique(v.begin(), v.end()), v.end());
    };
    const auto add = [&](const char* id, const std::string& cell, Vec center, Vec half) {
        if (half.x <= 0 || half.y <= 0 || half.z <= 0)
            return;
        AssemblyWall next{id, center, half, std::string("case/") + id + "/mode-" + std::to_string(static_cast<int>(mode)), cell};
        for (const auto& previous : out.cells) {
            const std::string_view a = previous.component, b = id;
            // Explicit integral casing and mounting-land construction. Membership
            // alone grants nothing: only the exact authored cell intersection is owned.
            const bool flangeJoint = (a == "sump-flange" && (b == "sump" || b == "block" || b == "bell-mount")) ||
                                     (b == "sump-flange" && (a == "sump" || a == "block" || a == "bell-mount"));
            const bool landJoint = (a == "bell-mount" && (b == "sump" || b == "block")) ||
                                   (b == "bell-mount" && (a == "sump" || a == "block"));
            if (previous.instance != next.instance && !flangeJoint && !landJoint)
                continue;
            const Vec aLow = previous.center - previous.half, aHigh = previous.center + previous.half;
            const Vec bLow = center - half, bHigh = center + half;
            const Vec low{std::max(aLow.x, bLow.x), std::max(aLow.y, bLow.y), std::max(aLow.z, bLow.z)};
            const Vec high{std::min(aHigh.x, bHigh.x), std::min(aHigh.y, bHigh.y), std::min(aHigh.z, bHigh.z)};
            // Positive roundoff gaps stay ordinary pairs; never inflate a seam.
            if (low.x <= high.x && low.y <= high.y && low.z <= high.z)
                out.joins.push_back({previous.instance, previous.cell, next.instance, next.cell, low, high});
        }
        out.cells.push_back(std::move(next));
    };
    const auto casing = [&](const char* id, Vec c, Vec h, bool bottom, bool top, int port, bool cut) {
        for (double side : {-1., 1.}) {
            if (!cut || side > 0) {
                std::vector<const EngineBaySocket*> wallPorts;
                std::vector<double> xs{-h.x, h.x}, levels{-h.z, h.z};
                for (const auto& socket : sourcePorts)
                    if (socket.host == std::string("case/") + id && socket.outward.y * side > 0) {
                        wallPorts.push_back(&socket);
                        const double bore = socket.radius - caseWallM / 2;
                        xs.insert(xs.end(), {socket.face.x - c.x - bore, socket.face.x - c.x + bore});
                        levels.insert(levels.end(), {socket.face.z - c.z - bore, socket.face.z - c.z + bore});
                    }
                if (wallPorts.empty()) {
                    add(id, side < 0 ? "y-minus" : "y-plus", c + Vec{0, side * (h.y - caseWallM / 2), 0}, {h.x, caseWallM / 2, h.z});
                } else {
                    events(xs, -h.x, h.x);
                    events(levels, -h.z, h.z);
                    for (std::size_t x = 1; x < xs.size(); ++x)
                        for (std::size_t z = 1; z < levels.size(); ++z) {
                            const double cx = c.x + (xs[x - 1] + xs[x]) / 2, cz = c.z + (levels[z - 1] + levels[z]) / 2;
                            const bool hole = std::any_of(wallPorts.begin(), wallPorts.end(), [&](const auto* socket) { const double bore = socket->radius - caseWallM / 2; return std::abs(cx - socket->face.x) < bore && std::abs(cz - socket->face.z) < bore; });
                            if (!hole)
                                add(id, std::string(side < 0 ? "y-minus/" : "y-plus/") + "x-" + std::to_string(x) + "/z-" + std::to_string(z), {cx, c.y + side * (h.y - caseWallM / 2), cz}, {(xs[x] - xs[x - 1]) / 2, caseWallM / 2, (levels[z] - levels[z - 1]) / 2});
                        }
                }
            }
            std::vector<double> ys{-h.y + caseWallM, h.y - caseWallM}, zs{-h.z, h.z};
            std::vector<const EngineBaySocket*> endPorts;
            for (const auto& socket : sourcePorts)
                if (socket.host == std::string("case/") + id && socket.outward.x * side > 0) {
                    endPorts.push_back(&socket);
                    const double bore = socket.radius - caseWallM / 2;
                    ys.insert(ys.end(), {socket.face.y - c.y - bore, socket.face.y - c.y + bore});
                    zs.insert(zs.end(), {socket.face.z - c.z - bore, socket.face.z - c.z + bore});
                }
            if (port == 1) {
                ys.insert(ys.end(), {-crankPortHalfM, crankPortHalfM});
                zs.insert(zs.end(), {crankZ - crankPortHalfM - c.z, crankZ + crankPortHalfM - c.z});
            }
            if (port == 2) {
                for (double y : {-.065, .065})
                    ys.insert(ys.end(), {y - camPortHalfM, y + camPortHalfM});
                zs.insert(zs.end(), {.80 + layout.headLiftM - camPortHalfM - c.z, .80 + layout.headLiftM + camPortHalfM - c.z});
            }
            events(ys, -h.y + caseWallM, h.y - caseWallM);
            events(zs, -h.z, h.z);
            for (std::size_t y = 1; y < ys.size(); ++y)
                for (std::size_t z = 1; z < zs.size(); ++z) {
                    const double cy = (ys[y - 1] + ys[y]) / 2, cz = c.z + (zs[z - 1] + zs[z]) / 2;
                    bool hole = port == 1 && std::abs(cy) < crankPortHalfM && std::abs(cz - crankZ) < crankPortHalfM;
                    if (port == 2)
                        for (double py : {-.065, .065})
                            hole = hole || (std::abs(cy - py) < camPortHalfM && std::abs(cz - (.80 + layout.headLiftM)) < camPortHalfM);
                    for (const auto* socket : endPorts) {
                        const double bore = socket->radius - caseWallM / 2;
                        hole = hole || (std::abs(c.y + cy - socket->face.y) < bore && std::abs(cz - socket->face.z) < bore);
                    }
                    if (!hole)
                        add(id, std::string(side < 0 ? "x-minus/" : "x-plus/") + "y-" + std::to_string(y) + "/z-" + std::to_string(z), c + Vec{side * (h.x - caseWallM / 2), cy, (zs[z - 1] + zs[z]) / 2}, {caseWallM / 2, (ys[y] - ys[y - 1]) / 2, (zs[z] - zs[z - 1]) / 2});
                }
        }
        if (bottom)
            add(id, "bottom", c + Vec{0, 0, -h.z + caseWallM / 2}, {h.x, h.y, caseWallM / 2});
        if (top)
            add(id, "top", c + Vec{0, 0, h.z - caseWallM / 2}, {h.x, h.y, caseWallM / 2});
    };
    casing("block", engineBlockCenter, engineBlockHalf, false, false, 1, layout.cutaway);
    if (layout.sumpVisible) {
        casing("sump", {1.155, 0, .404 + layout.sumpLiftM}, {.44, .16, .055}, true, false, 1, false);
        // Assumed horizontal annular mating flange, not the former disconnected
        // vertical outline. The inner boundary is the existing sump interior.
        constexpr double rear = .700, front = 1.610, innerRear = .719, innerFront = 1.591;
        constexpr double outerY = .177, innerY = .156, lowZ = .452, highZ = .468;
        const double z = (lowZ + highZ) / 2 + layout.sumpLiftM;
        for (double side : {-1., 1.}) {
            const std::string key = side < 0 ? "minus" : "plus";
            add("sump-flange", "side-" + key, {(rear + front) / 2, side * (outerY + innerY) / 2, z}, {(front - rear) / 2, (outerY - innerY) / 2, (highZ - lowZ) / 2});
            for (int end = 0; end < 2; ++end) {
                const double x0 = end ? innerFront : rear, x1 = end ? front : innerRear;
                add("sump-flange", std::string(end ? "front/" : "rear/") + key, {(x0 + x1) / 2, side * (innerY + crankPortHalfM) / 2, z}, {(x1 - x0) / 2, (innerY - crankPortHalfM) / 2, (highZ - lowZ) / 2});
            }
            // Integral bell mounting ears bridge one bell-wall depth into the
            // bell and one flange end-land into the casing. The inner edge
            // retains 2 mm axis clearance from the .147 m flywheel envelope.
            const double bellEnd = transmissionCenter.x + transmissionHalf.x;
            const double landRear = bellEnd - (bellOuterRadiusM - bellInnerRadiusM);
            const double landInnerY = bellInnerRadiusM - caseWallM / 2;
            add("bell-mount", key, {(landRear + innerRear) / 2, side * (landInnerY + outerY) / 2, z}, {(innerRear - landRear) / 2, (outerY - landInnerY) / 2, (highZ - lowZ) / 2});
        }
    }
    casing("head", {1.155, 0, .755 + layout.headLiftM}, {.45, .175, .04}, false, false, 2, layout.cutaway);
    if (layout.coverVisible)
        casing("cover", {1.155, 0, .835 + layout.coverLiftM}, {.445, .18, .035}, false, true, 2, false);
    for (const auto* id : {"intake-plenum", "exhaust-collector"}) {
        const auto body = std::find_if(bayConstruction.bodies.begin(), bayConstruction.bodies.end(), [&](const auto& b) { return b.id == id; });
        if (body == bayConstruction.bodies.end())
            throw std::logic_error("source manifold casing descriptor missing");
        casing(id, body->center, body->half, true, true, 0, false);
    }
    return out;
}
std::vector<AssemblyWall> assemblyCaseWalls(EngineMode mode) {
    return assemblyCaseConstruction(mode).cells;
}
const AssemblyCaseConstruction& assemblyCaseConstruction(EngineMode mode) {
    engineLayout(mode); // Reject invalid enums before indexing the immutable source recipe.
    static const std::array<AssemblyCaseConstruction, 4> recipe{
        makeCaseConstruction(EngineMode::Assembled), makeCaseConstruction(EngineMode::Inspection),
        makeCaseConstruction(EngineMode::Cutaway), makeCaseConstruction(EngineMode::Exploded)};
    return recipe.at(static_cast<std::size_t>(mode));
}

EngineBayConstruction engineBayConstruction(EngineMode mode) {
    const auto layout = engineLayout(mode);
    const double h = layout.headLiftM;
    EngineBayConstruction out;
    const Vec airboxCenter{1.695, -.48, .76}, airboxHalf{.11, .075, .065}; // Assumed; 10 mm X gap to collector.
    out.bodies = {{"intake-plenum", {1.155, .40, .755 + h}, {.42, .07, .055}},
                  {"exhaust-collector", {1.155, -.38, .83 + h}, {.42, .04, .035}},
                  {"radiator", {1.90, 0, .58}, {.045, .55, .19}, true},
                  {"intercooler", {2.04, 0, .34}, {.045, .50, .065}, true},
                  {"airbox", airboxCenter, airboxHalf, true},
                  {"reservoir", {.90, .65, .65}, {.07, .065, .065}, true}};
    const auto socket = [&](std::string id, std::string host, Vec face, Vec outward, double radius, bool bayOnly = false, bool attached = true, double projection = .040) {
        out.sockets.push_back({std::move(id), std::move(host), face, outward, radius, projection, .008, bayOnly, attached});
        return face + outward * (projection - .016); // Two source 8 mm engagement bands.
    };
    for (double x : cylinderX) {
        const std::string suffix = std::to_string(x) + "/0.000000";
        const auto headIn = socket("head-intake/" + suffix, "case/head", {x, .175, .755 + h}, {0, 1, 0}, .024);
        const auto plenumOut = socket("plenum-runner/" + suffix, "case/intake-plenum", {x, .33, .755 + h}, {0, -1, 0}, .024);
        out.routes.push_back({"intake/" + suffix, "head-intake/" + suffix, "plenum-runner/" + suffix, .024, {headIn, {x, .25, .755 + h}, plenumOut}});
        const auto headOut = socket("head-exhaust/" + suffix, "case/head", {x, -.175, .755 + h}, {0, -1, 0}, .020, false, !layout.cutaway);
        const auto collectorIn = socket("collector-runner/" + suffix, "case/exhaust-collector", {x, -.34, .83 + h}, {0, 1, 0}, .020);
        out.routes.push_back({"exhaust/" + suffix, "head-exhaust/" + suffix, "collector-runner/" + suffix, .020, {headOut, {x, -.265, .755 + h}, {x, -.265, .83 + h}, collectorIn}});
    }
    const auto collectorOut = socket("collector-outlet", "case/exhaust-collector", {.735, -.38, .83 + h}, {-1, 0, 0}, .031);
    const auto exhaustPort = socket("exhaust-volute-entry", "turbo-exhaust/port", {1.33, -.33, .62 + h}, {1, 0, 0}, .031);
    // Descend beside the rear casting before crossing below/outboard of the
    // turbo. The former upper approach re-entered the collector and runner
    // sockets. This corridor also leaves the independent charge circuit clear.
    // Keep the vertical, unconnected approach outside the socket's +X face.
    // Its full pipe/clamp envelopes clear the neck by 9/5.5 mm respectively.
    out.routes.push_back({"collector-neck", "collector-outlet", "exhaust-volute-entry", .031, {collectorOut, {.6615, -.38, .83 + h}, {.6615, -.55, .83 + h}, {.6615, -.55, .48 + h}, {1.410, -.55, .48 + h}, {1.410, -.33, .48 + h}, {1.410, -.33, .62 + h}, exhaustPort}});
    const auto exhaustExit = socket("axial-exhaust-exit", "turbo-outlet", {1.20, -.26, .62 + h}, {0, 1, 0}, .031, false, true, .020);
    // The complete clamp radius (.031+.0035) clears the retained negative-Y
    // rib envelope at -.184 by 1.5 mm along the transverse passage.
    // Leave the outlet along its +Y normal before rising through the gap between
    // the outlet neck and block. A diagonal first cap had re-entered turbo-outlet.
    // Cross above the outlet neck, below the head-exhaust necks, and above the
    // retained engine mounts. At Z=.692, the pipe has 2 mm vertical separation
    // to the outlet neck and >2.5 mm to the head necks. The preceding Z=.52
    // candidate collided with a retained mount and is preserved as failed.
    // The upper outboard approach also travels 100 mm in X; a bare 18 mm Y
    // chord was shorter than the full clamp diameter and crossed the preceding
    // vertical pipe. No second-neighbour contact exemption is introduced.
    out.routes.push_back({"downpipe", "axial-exhaust-exit", "", .031, {exhaustExit, {1.20, -.202, .62 + h}, {1.20, -.202, .692 + h}, {1.10, -.22, .692 + h}, {.68, -.22, .692 + h}, {.68, -.46, .692 + h}, {.68, -.46, .34 + h}, {.47, -.27, .34 + h}}});
    const auto air = socket("airbox-outlet", "airbox", {airboxCenter.x - airboxHalf.x, airboxCenter.y, airboxCenter.z}, {-1, 0, 0}, .036, true);
    const auto inlet = socket("raw-axial-inlet", "turbo-inlet", {1.20, -.56, .62}, {0, -1, 0}, .036, true);
    out.routes.push_back({"intake-hose", "airbox-outlet", "raw-axial-inlet", .036, {air, {1.20, -.48, .76}, {1.20, -.66, .76}, {1.20, -.66, .62}, inlet}, true});
    const auto hotOut = socket("compressor-discharge", "turbo-compressor/port", {1.33, -.44, .62}, {1, 0, 0}, .030, true);
    const auto hotIn = socket("intercooler-hot", "intercooler", {2.04, -.50, .34}, {0, -1, 0}, .030, true);
    out.routes.push_back({"charge-hot", "compressor-discharge", "intercooler-hot", .030, {hotOut, {1.44, -.44, .62}, {1.44, -.60, .62}, {1.80, -.60, .62}, {1.80, -.60, .34}, {2.04, -.60, .34}, hotIn}, true});
    const auto coldOut = socket("intercooler-cold", "intercooler", {2.04, .50, .34}, {0, 1, 0}, .032, true);
    const auto coldIn = socket("plenum-charge-inlet", "case/intake-plenum", {1.575, .40, .755 + h}, {1, 0, 0}, .032, true);
    out.routes.push_back({"charge-cold", "intercooler-cold", "plenum-charge-inlet", .032, {coldOut, {2.04, .60, .34}, {1.80, .60, .34}, {1.80, .60, .755}, {1.80, .40, .755}, coldIn}, true});
    const auto radiatorUpper = socket("radiator-upper", "radiator", {1.855, .45, .67}, {-1, 0, 0}, .023, true);
    const auto headCoolant = socket("head-coolant", "case/head", {1.605, .142, .748 + h}, {1, 0, 0}, .023);
    out.routes.push_back({"coolant-upper", "radiator-upper", "head-coolant", .023, {radiatorUpper, {1.73, .45, .67}, {1.73, .142, .67}, {1.73, .142, .748 + h}, headCoolant}, true});
    const auto radiatorLower = socket("radiator-lower", "radiator", {1.855, -.45, .43}, {-1, 0, 0}, .023, true);
    const auto blockCoolant = socket("block-coolant", "case/block", {1.600, -.10, .64}, {1, 0, 0}, .023);
    out.routes.push_back({"coolant-lower", "radiator-lower", "block-coolant", .023, {radiatorLower, {1.74, -.45, .43}, {1.74, -.10, .43}, {1.74, -.10, .64}, blockCoolant}, true});
    const auto reservoir = socket("reservoir-outlet", "reservoir", {.97, .65, .65}, {1, 0, 0}, .012, true);
    const auto returnPort = socket("case-return", "case/block", {1.600, .10, .65}, {1, 0, 0}, .012);
    out.routes.push_back({"reservoir-hose", "reservoir-outlet", "case-return", .012, {reservoir, {1.12, .65, .65}, {1.12, .65, .60}, {1.12, .55, .60}, {1.71, .55, .60}, {1.71, .10, .60}, {1.71, .10, .65}, returnPort}, true});
    return out;
}

std::vector<AssemblyClearance> assemblyMaterialClearances(const StudioAssembly& a) {
    if (!a.cylinders)
        return {};
    const auto d = a.request.dimensions;
    std::vector<AssemblyClearance> out{
        {"rod-to-crank-web", crankWebOffsetM - crankWebRadiusM - rodRadiusM},
        {"rod-to-crank-hub", crankWebOffsetM - rodRadiusM},
        {"crank-to-piston", d.rodLengthM - 2 * d.crankRadiusM - pistonSkirtDepthM - crankWebRadiusM},
        {"rod-to-bore", boreRadiusM - d.crankRadiusM - rodRadiusM},
        {"rod-to-piston-skirt", pistonCavityRadiusM - (rodRadiusM * d.rodLengthM + pistonSkirtDepthM * d.crankRadiusM) / std::sqrt(d.rodLengthM * d.rodLengthM - d.crankRadiusM * d.crankRadiusM)},
        {"valve-spring-to-cam", .80 - .009 - .020 - (valveSeatM + springStartM + 4 * .0045 + .0015)},
        {"valve-stem-to-cam", .80 - .009 - .020 - (valveSeatM + valveStemLengthM)},
        {"cam-gears", .13 - 2 * (camGearRadiusM + .012)},
        {"flywheel-to-bell", bellInnerRadiusM - (.135 + .012)},
        {"cabin-floor-to-transmission", transmissionCenter.x - transmissionHalf.x - (cabinFloorCenter.x + cabinFloorHalf.x)},
        {"dashboard-to-firewall", firewallX - .015 - (dashboardCenter.x + dashboardHalf.x)},
        {"block-to-firewall", engineBlockCenter.x - engineBlockHalf.x - (firewallX + .015)},
        {"bell-to-firewall-opening", std::min(.18 - bellOuterRadiusM, .68 - (d.crankHeightM + bellOuterRadiusM))},
        {"cam-to-coil", .065 - .009 - .021 - .033},
        {"cam-to-head-post", .13 - .009 - (.065 + .009 + .021)}};
    const auto walls = assemblyCaseWalls(a.request.mode);
    double wallGap = 8;
    for (const auto& envelope : assemblyMovingEnvelopes(a)) {
        const auto low = envelope.center - envelope.half, high = envelope.center + envelope.half;
        for (const auto& wall : walls) {
            const auto lo = wall.center - wall.half, hi = wall.center + wall.half;
            const double gap = std::max({lo.x - high.x, low.x - hi.x, lo.y - high.y, low.y - hi.y, lo.z - high.z, low.z - hi.z});
            wallGap = std::min(wallGap, gap);
        }
    }
    out.push_back({"all-phase-moving-to-case-material", wallGap});
    out.push_back({"crank-to-liner", .54 - (d.crankHeightM + d.crankRadiusM + crankWebRadiusM)});
    return out;
}
std::vector<AssemblyWall> assemblyMovingEnvelopes(const StudioAssembly& a) {
    if (!a.cylinders)
        return {};
    const auto d = a.request.dimensions;
    const double h = a.layout.headLiftM;
    std::vector<AssemblyWall> out;
    const auto add = [&](const char* id, Vec lo, Vec hi) { out.push_back({id, (lo + hi) * .5, (hi - lo) * .5}); };
    for (double x : cylinderX) {
        const double radius = pistonRadiusM + pistonRingTubeM;
        add("piston-ring", {x - radius, -radius, d.crankHeightM + d.rodLengthM - d.crankRadiusM - pistonSkirtDepthM},
            {x + radius, radius, d.crankHeightM + d.rodLengthM + d.crankRadiusM + pistonTopM});
        add("rod", {x - rodRadiusM, -d.crankRadiusM - rodRadiusM, d.crankHeightM - d.crankRadiusM - rodRadiusM},
            {x + rodRadiusM, d.crankRadiusM + rodRadiusM, d.crankHeightM + d.crankRadiusM + d.rodLengthM + rodRadiusM});
        const double r = d.crankRadiusM + crankWebRadiusM;
        add("crank-web", {x - crankWebOffsetM - crankWebRadiusM, -r, d.crankHeightM - r},
            {x + crankWebOffsetM + crankWebRadiusM, r, d.crankHeightM + r});
        for (double side : {-1., 1.}) {
            add("cam", {x - .038, side * .065 - .030, .80 + h - .030}, {x + .038, side * .065 + .030, .80 + h + .030});
            add("valve-head-stem-spring", {x - (.027 + .017), side * .048 - .017, valveSeatM + h - valveTravelM},
                {x + (.027 + .017), side * .048 + .017, valveSeatM + h + springStartM + 4 * .0045 + .0015});
        }
    }
    // Journals and cam shafts may cross case ends only through actual machined
    // ports. The wall subtraction is shared with the renderer, not an exemption.
    add("journal", {.67, -.022, d.crankHeightM - .022}, {1.68, .022, d.crankHeightM + .022});
    for (double side : {-1., 1.})
        add("cam-shaft", {.69, side * .065 - .014, .80 + h - .014}, {1.63, side * .065 + .014, .80 + h + .014});
    for (const auto& accessory : a.accessories) {
        const double r = accessory.radiusM + .012;
        add(accessory.id, accessory.center - Vec{.012, r, r}, accessory.center + Vec{.012, r, r});
    }
    return out;
}
std::string studioAssemblyManifest(const StudioAssembly& a) {
    std::string bytes(assemblyId);
    bytes.push_back('\0');
    bytes += VEHICLE_STUDIO_ASSEMBLY_SHA256;
    bytes.push_back(static_cast<char>(a.request.kind));
    bytes.push_back(static_cast<char>(a.request.mode));
    bytes.push_back(a.cylinders ? 1 : 0);
    for (double value : {wrapCycle(a.request.crankRadians), a.request.hoodDegrees, a.request.dimensions.crankRadiusM,
                         a.request.dimensions.rodLengthM, a.request.dimensions.crankHeightM,
                         a.request.engineToBody.translation.x, a.request.engineToBody.translation.y, a.request.engineToBody.translation.z})
        appendDouble(bytes, value);
    for (double q : a.request.engineToBody.rotation)
        appendDouble(bytes, q);
    const auto hash = vehicle::common::sha256(bytes);
    std::ostringstream out;
    out << std::setprecision(17) << "{\"schema\":\"studio-mechanism-assembly-1\",\"assemblyId\":\"" << assemblyId
        << "\",\"assemblyHash\":\"" << hash << "\",\"sourceInputSha256\":\"" << VEHICLE_STUDIO_ASSEMBLY_SHA256
        << "\",\"state\":\"" << (a.request.kind == AssemblyKind::Teaching ? "display-inspection-v1" : "studio-closed-hood-assembled-v1")
        << "\",\"provenance\":\"assumed\",\"units\":\"m,rad\",\"frame\":\"body:X-forward,Y-left,Z-up\",\"engineMode\":" << static_cast<int>(a.request.mode)
        << ",\"mechanismGeometryAvailable\":" << (a.cylinders ? "true" : "false") << ",\"crankRadians\":" << wrapCycle(a.request.crankRadians)
        << ",\"hoodDegrees\":" << a.request.hoodDegrees << ",\"solverReady\":false,\"mapEligible\":false,\"engine720SolidCollision\":\"UNKNOWN\",\"hoodPowerPackaging\":\"UNKNOWN\",\"scientificValidation\":\"blocked\",\"diagnosticClearances\":[";
    bool first = true;
    for (const auto& c : assemblyClearances(a)) {
        if (!first)
            out << ',';
        first = false;
        out << "{\"pair\":\"" << c.pair << "\",\"lowerBoundM\":" << c.lowerBoundM << '}';
    }
    out << "],\"allowedJointRegions\":[\"crankpin-big-end-local-30mm\",\"wristpin-small-end-local-30mm\",\"explicit-bearing-ports\"],"
           "\"teachingSections\":[\"minus-Y-cutaway\",\"head-cover-sump-explosion\"],"
           "\"uncovered\":[\"non-nominal-vehicle-domains\",\"material-physics-and-scientific-validation\"]}";
    return out.str();
}
} // namespace vehicle::studio
