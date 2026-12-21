#pragma once
#include "vehicle/studio_assembly.hpp"
#include "vehicle/studio_geometry.hpp"
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace vehicle::studio {
inline constexpr const char* electricBayId = "original-electric-bay-display-v1";
// Display furniture only. Shell, glass, hood and tyre vertices stay on the
// engineering master. materialPart values with this prefix are not measurement,
// section, load or flow authority.
inline constexpr const char* visualSurfaceId = "original-sculpted-fastback-visual-v1";
// Production design skin. Not the engineering mesh and not visual-v1 furniture.
inline constexpr const char* designSurfaceId = "original-sculpted-fastback-design-surface-v1";
// Curve B is a recapture comparison only. It is not the frozen production mount.
inline constexpr const char* designComparisonSurfaceId = "original-sculpted-fastback-design-curve-b-v1";
// Literal Qt draw primitives, independent of Qt/OpenGL. SI, body X forward/Y left/Z up.
enum class DisplayPrimitive : unsigned { Points = 0,
                                         Lines = 1,
                                         LineStrip = 3,
                                         Triangles = 4,
                                         TriangleFan = 6,
                                         Quads = 7,
                                         QuadStrip = 8 };
struct DisplayColor {
    float r, g, b, a = 1;
};
struct DisplayStyle {
    DisplayColor rgba{1, 1, 1, 1};
    std::array<float, 4> specular{.55f, .57f, .60f, 1};
    float shininess = 40, lineWidth = 1, pointSize = 1;
    bool lighting = true, blend = false, bodyPaint = false;
};
using DisplayMatrix = std::array<double, 16>;
struct DisplayVertex {
    Vec position, normal;
};
struct DisplayBatch {
    std::string component, canonicalPart, owner, instance, source;
    DisplayPrimitive primitive = DisplayPrimitive::Triangles;
    DisplayMatrix matrix{};
    DisplayStyle style;
    bool visible = true;
    std::vector<DisplayVertex> vertices;
    std::string assemblyRole; // Native diagnostic role, not an alternate display entity.
    std::string materialPart;
    std::size_t materialSolid = 0; // One closed primitive can emit multiple batches.
    std::string constructionInstance{}, constructionCell{};
};
using DisplayPacket = std::vector<DisplayBatch>;
enum class DisplaySurface { SculptedScene,
                            ModelStudio };
enum class DisplayObject { Body,
                           Engine };
enum class DisplayPresentation { Native,
                                 Design };
enum class DesignCurve { A,
                         B };
enum class DisplayComponent {
    BodyShell,
    Glass,
    Hood,
    Trim,
    Interior,
    Wheel,
    EngineStatic,
    EngineMoving,
    EngineBay,
    ElectricBay,
    HoodInner,
    HoodSupports,
    SceneEngine,
    SceneDrivetrain,
    SceneSuspension
};
struct StudioDisplayRequest {
    DisplaySurface surface = DisplaySurface::SculptedScene;
    DisplayObject object = DisplayObject::Body;
    EngineMode mode = EngineMode::Assembled;
    double crankRadians = 30 * pi / 180, hoodDegrees = 0;
    bool electric = false, awd = false, neutralTrack = true, showStructure = false, effects = true, alternatePaint = false;
    bool mechanismGeometryAvailable = true;
    // Native keeps the engineering shell. Design replaces that visible skin and must say 造型展示.
    DisplayPresentation presentation = DisplayPresentation::Native;
    DesignCurve designCurve = DesignCurve::A;
};
// Longitudinal stations for the two display curves. X knots stay inside the
// engineering length. The last knot is overwritten with centerHeight(1.02) and
// its slope so the hinge station is the engineering hard point.
struct DesignStation {
    double x, z, slope;
};
inline double engineeringCenterSlope(double x) {
    const double left = std::max(-2.35, x - 1e-4), right = std::min(2.35, x + 1e-4);
    return (centerHeight(right) - centerHeight(left)) / (right - left);
}
inline double designCenter(DesignCurve curve, double x) {
    const double hingeZ = centerHeight(1.02), hingeS = engineeringCenterSlope(1.02);
    const DesignStation a[]{{-2.35, 0.74, 0.22}, {-1.55, 1.02, 0.34}, {-0.75, 1.34, 0.18}, {-0.05, 1.45, -0.06}, {0.42, 1.26, -0.46}, {0.74, 1.08, -0.46}, {1.02, hingeZ, hingeS}};
    const DesignStation b[]{{-2.35, 0.86, 0.14}, {-1.70, 1.08, 0.38}, {-1.05, 1.30, 0.20}, {-0.40, 1.44, 0.02}, {0.25, 1.40, -0.30}, {0.62, 1.16, -0.58}, {1.02, hingeZ, hingeS}};
    const DesignStation* stations = curve == DesignCurve::B ? b : a;
    constexpr int last = 6;
    int upper = 0;
    while (upper <= last && !(x < stations[upper].x))
        ++upper;
    const int i = std::clamp(upper - 1, 0, last - 1);
    const auto& s0 = stations[i];
    const auto& s1 = stations[i + 1];
    const double h = s1.x - s0.x, t = std::clamp((x - s0.x) / h, 0., 1.);
    const double t2 = t * t, t3 = t2 * t, t4 = t3 * t, t5 = t4 * t;
    return s0.z * (1 - 10 * t3 + 15 * t4 - 6 * t5) + s1.z * (10 * t3 - 15 * t4 + 6 * t5) +
           s0.slope * h * (t - 6 * t3 + 8 * t4 - 3 * t5) + s1.slope * h * (-4 * t3 + 7 * t4 - 3 * t5);
}
inline double designCenterSlope(DesignCurve curve, double x) {
    const double left = std::max(-2.35, x - 1e-4), right = std::min(1.02, x + 1e-4);
    return (designCenter(curve, right) - designCenter(curve, left)) / (right - left);
}
// Zero at the wheel axles, the hood cut and the nose cut. Plan change cannot move those hard points.
inline double designWidth(DesignCurve curve, double x) {
    const auto fade = [](double v, double knot, double half) {
        const double u = std::abs(v - knot) / half;
        return u >= 1 ? 1. : u * u * (3 - 2 * u);
    };
    const double gate = fade(x, 1.4, 0.22) * fade(x, -1.4, 0.22) * fade(x, 1.02, 0.20) * fade(x, 2.26, 0.16);
    const double door = std::exp(-std::pow((x - 0.25) / 0.38, 2));
    const double rear = std::exp(-std::pow((x + 1.15) / 0.40, 2));
    const double delta = curve == DesignCurve::A ? -0.016 * door + 0.010 * rear : -0.004 * door + 0.022 * rear;
    return width(x) + gate * delta;
}
// Squared sine is zero, with zero derivative, on the hood cut. Peak is 46 mm. C1 to the engineering hood, not a G2 claim.
inline double hoodCrown(double x, double t) {
    if (!hoodAt(x, t))
        return 0;
    const double u = (x - 1.02) / (2.26 - 1.02), v = std::abs(t) / 0.76;
    if (u <= 1e-12 || u >= 1 - 1e-12 || v >= 1 - 1e-12)
        return 0;
    const double edge = std::sin(pi * u) * std::cos(0.5 * pi * v);
    return 0.046 * edge * edge;
}
inline Vec designTop(DesignCurve curve, double x, double t) {
    if (hoodAt(x, t)) {
        auto p = top(x, t);
        p.z += hoodCrown(x, t);
        return p;
    }
    if (x >= 1.02 && x <= 2.26)
        return top(x, t);
    if (x > 2.26) {
        auto p = top(x, t);
        const double u = std::clamp((x - 2.26) / 0.09, 0., 1.), s = u * u * (3 - 2 * u);
        p.z -= 0.040 * s * (1 - std::pow(std::abs(t), 2.2));
        return p;
    }
    const double u = std::clamp((1.02 - x) / 0.18, 0., 1.), s = u * u * (3 - 2 * u);
    const auto engineered = top(x, t);
    const double shoulderZ = shoulder(x) + 0.35 * (designCenter(curve, x) - centerHeight(x));
    const double delta = designCenter(curve, x) - shoulderZ - .02;
    const double crown = .02 + .5 * (delta + std::hypot(delta, .008));
    const double exponent = 2.4 + 3.6 * std::exp(-std::pow(x / .87, 4));
    const double yScale = designWidth(curve, x) / std::max(1e-9, width(x));
    const Vec designed{x - std::copysign(.20, x) * endBlend(x) * std::pow(std::abs(t), 4), width(x) * yScale * t,
                       shoulderZ + crown * (1 - std::pow(std::abs(t), exponent))};
    return engineered + (designed - engineered) * s;
}
inline Vec designSide(DesignCurve curve, double x, double u, double sign) {
    if (x >= 1.02)
        return side(x, u, sign);
    const double blend = std::clamp((1.02 - x) / 0.18, 0., 1.);
    const double s = blend * blend * (3 - 2 * blend);
    const double base = arch(x), sine = std::sin(u * pi / 2);
    const double tuck = .065 * (1 - sine) * std::exp(-std::pow(x / 1.1, 4));
    const double end = endBlend(x);
    double y = designWidth(curve, x) * (1 - .14 * end * (1 - sine)) - tuck + .035 * (1 - end) * std::sin(pi * u);
    if (curve == DesignCurve::A) {
        const auto smooth = [](double v) { v = std::clamp(v, 0., 1.); return v * v * (3 - 2 * v); };
        y -= 0.008 * smooth((x - 0.12) / 0.16) * smooth((0.92 - x) / 0.16) * smooth((u - 0.08) / 0.07) * smooth((0.40 - u) / 0.07);
    }
    const double shoulderZ = shoulder(x) + 0.35 * (designCenter(curve, x) - centerHeight(x));
    const Vec designed{x - std::copysign(end * (.20 + .08 * (1 - u) * (1 - u)), x), sign * y, base + (shoulderZ - base) * u};
    const auto engineered = side(x, u, sign);
    return engineered + (designed - engineered) * s;
}
inline Vec designEnd(DesignCurve curve, double x, double u, double t) {
    const auto p = designTop(curve, x, t);
    return {p.x - std::copysign(.08 * (1 - u) * (1 - u), x), p.y * (.86 + .14 * std::sin(pi * u / 2)), .245 + u * (p.z - .245)};
}
// Radius of the design-skin transition on the exposed nose, tail and shoulder.
// The floor for an exposed solid edge is 0.5 mm; the skin uses 8 mm.
inline constexpr double designExposedEdgeRadius = 0.008;
inline const char* designSurfaceIdentity(DesignCurve curve) {
    return curve == DesignCurve::B ? designComparisonSurfaceId : designSurfaceId;
}
struct DisplayBoundary {
    std::string_view id, owner, status, reason;
};
DisplayMatrix displayIdentity();
DisplayMatrix displayMultiply(const DisplayMatrix&, const DisplayMatrix&);
Vec displayPoint(const DisplayMatrix&, Vec);
Vec hoodSupportAttachment(double side);
// Unknown enums, nonfinite state, and invalid wheel centers are errors, never fallback geometry.
DisplayPacket makeStudioDisplayComponent(DisplayComponent, const StudioDisplayRequest& = {}, Vec wheelCenter = {});
DisplayPacket makeStudioDisplay(const StudioDisplayRequest& = {});
std::array<DisplayBoundary, 8> studioDisplayBoundaries(const StudioDisplayRequest&);
void validateStudioDisplay(const DisplayPacket&);
std::vector<std::uint32_t> studioDisplayIndices(const DisplayBatch&);
struct StudioDisplayPayload {
    std::string manifest, binary;
};
StudioDisplayPayload studioDisplayPayload(const DisplayPacket&, const StudioDisplayRequest&);
const char* studioDisplaySourceFingerprint();
const char* studioDisplayComponentName(DisplayComponent);
struct HoodPackagingAudit {
    bool passed = false;
    std::string status = "UNKNOWN", detail, movingComponent, fixedComponent;
    std::size_t candidates = 0, certifiedCells = 0, subdivisions = 0;
    std::size_t fixedMaterialPairs = 0, fixedTriangleTests = 0, fixedContainmentTests = 0;
    double witnessDegrees = 0, minimumCertifiedGapM = 8;
    std::array<Vec, 3> witnessMoving{}, witnessFixed{}, witnessNominal{};
};
// Full current hood domain, including hidden ICE/EV bay geometry and all-phase
// engine envelopes. Display visibility never removes occupied packaging material.
HoodPackagingAudit auditStudioHoodPackaging(const StudioDisplayRequest&, const DisplayPacket&);
HoodPackagingAudit auditStudioEnginePackaging(EngineMode);
struct StudioEnginePackagingPhase {
    StudioMaterialPhase material;
    std::vector<HoodPackagingAudit> continuous;
};
StudioEnginePackagingPhase auditStudioEnginePackagingPhase(const StudioMaterialCollectionLimits& = {});
// Source-authored finite regions; independent of observed collision witnesses.
std::vector<StudioMaterialContact> studioEngineContacts(EngineMode);
StudioMaterialAudit auditStudioEngineFixedMaterial(EngineMode, const DisplayPacket&);
StudioMaterialAudit auditStudioEngineFixedMaterial(EngineMode, const DisplayPacket&, const std::vector<StudioMaterialContact>& claimedSourceContacts);
StudioMaterialInventory collectStudioEngineFixedMaterial(EngineMode, const DisplayPacket&,
                                                         const StudioMaterialCollectionLimits& = {});
std::string studioHoodPackagingAuditJson(const HoodPackagingAudit&);
std::string studioVerifiedAssemblyManifest(const StudioAssembly&, bool electric = false);
} // namespace vehicle::studio
