#pragma once
#include "vehicle/studio_assembly.hpp"
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace vehicle::studio {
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
};
struct DisplayBoundary {
    std::string_view id, owner, status, reason;
};
DisplayMatrix displayIdentity();
DisplayMatrix displayMultiply(const DisplayMatrix&, const DisplayMatrix&);
Vec displayPoint(const DisplayMatrix&, Vec);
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
} // namespace vehicle::studio
