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
};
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
