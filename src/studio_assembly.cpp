#include "vehicle/studio_assembly.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <cstdint>
#include <iomanip>
#include <sstream>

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
                a.valves.push_back({i, side > 0, r.engineToBody.apply(seat), r.engineToBody.apply(seat + Vec{0, 0, .065})});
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
    addAccessory("exhaust-cam", {1.69, -.065, .80 + layout.headLiftM}, .058, phase / 2);
    addAccessory("intake-cam", {1.69, .065, .80 + layout.headLiftM}, .058, phase / 2);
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
    for (const auto& bound : assemblyClearances(a))
        if (bound.lowerBoundM < .001)
            throw std::invalid_argument("engineering assembly violates a defined diagnostic clearance");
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
    out << "],\"allowedJointRegions\":[\"crankpin-big-end\",\"wristpin-small-end\",\"valve-guide\"],"
           "\"teachingSections\":[\"housing-interior-solids-unavailable\",\"minus-Y-cutaway\"],"
           "\"uncovered\":[\"complete-housing-solids\",\"web-rod-and-bearing-contact-regions\",\"hood-inner-skin-and-all-accessories-continuous-sweep\"]}";
    return out.str();
}
} // namespace vehicle::studio
