#pragma once
#include "vehicle/studio_model.hpp"
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace vehicle::studio {
inline constexpr const char* engineeringBodyId = "original-sculpted-fastback-engineering-v2";
inline constexpr const char* geometryProfile = "DES-056-task7-indexed-1";
inline constexpr double diagnosticClearanceM = .001; // Assumed diagnostic, not a safety specification.
enum class BodyPatch { Paint, Glass, Hood, Side, End, Floor, WheelWell, Tyre };
struct StudioFace {
    std::array<std::uint32_t, 3> vertex;
    std::uint32_t component;
    BodyPatch patch;
};
struct StudioComponent {
    std::string name, role;
    Vec translation; // Local-to-body translation; orientation is identity [w,x,y,z]=[1,0,0,0].
};
struct StudioGeometry {
    std::vector<Vec> vertices; // Float64, SI metres, local component coordinates.
    std::vector<StudioFace> faces;
    std::vector<StudioComponent> components;
    std::vector<double> xEvents, tEvents;
};
enum class GeometryStatus { Pass, Fail, Unknown };
struct GeometryCheck {
    std::string name;
    GeometryStatus status;
    std::string scope, detail;
    std::size_t firstFace = 0, secondFace = 0;
};
struct StudioGeometryAudit {
    std::vector<GeometryCheck> checks;
    std::vector<double> signedVolumesM3;
    std::size_t boundaryEdges = 0, nonmanifoldEdges = 0, reversedEdges = 0;
    std::size_t duplicateFaces = 0, degenerateFaces = 0, intersectionCandidates = 0;
    bool solverReady() const;
};
// These functions never apply display-open/inspection/explosion transforms.
StudioGeometry makeStudioGeometry();
const StudioGeometry& studioGeometry();
Vec studioWorldVertex(const StudioGeometry&, const StudioFace&, std::uint32_t vertex);
double engineeringArch(double x);
StudioGeometryAudit auditStudioGeometry(const StudioGeometry&);
GeometryCheck checkStudioWheelDomain(const StudioGeometry&, double steerRadians, double suspensionM);
std::string studioGeometryCoordinates(const StudioGeometry&);
std::string studioGeometryManifest(const StudioGeometry&, const std::string& appearance = "studio-default");
// Canonical identity payloads include length-prefixed LE Float64/UInt32 buffers.
std::map<std::string, std::string> studioGeometryPayloads(const StudioGeometry&, const std::string& appearance = "studio-default");
std::string studioGeometryAuditJson(const StudioGeometryAudit&);
const char* geometryStatusName(GeometryStatus);
} // namespace vehicle::studio
