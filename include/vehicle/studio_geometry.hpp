#pragma once
#include "vehicle/studio_model.hpp"
#include "vehicle/studio_assembly.hpp"
#include <cstdint>
#include <chrono>
#include <map>
#include <string>
#include <vector>

namespace vehicle::studio {
inline constexpr const char* engineeringBodyId = "original-sculpted-fastback-engineering-v2";
inline constexpr const char* geometryProfile = "DES-056-task7-indexed-1";
inline constexpr double diagnosticClearanceM = .001; // Assumed diagnostic, not a safety specification.
enum class BodyPatch { Paint,
                       Glass,
                       Hood,
                       Side,
                       End,
                       Floor,
                       WheelWell,
                       Tyre };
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
enum class GeometryStatus { Pass,
                            Fail,
                            Unknown };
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
// Existing exact predicates, exposed for the nominal assembly's represented
// triangles. Equal shared vertices/edges may be allowed; other contact is tested.
bool studioTriangleIntersection(const std::array<Vec, 3>&, const std::array<Vec, 3>&, bool allowSharedBoundary = false);
struct StudioMaterialSolid {
    std::string part;
    std::vector<std::array<Vec, 3>> triangles;
    bool fitting = true;
    std::size_t id = 0; // Canonical drawing primitive ID; direct fixtures may leave zero.
    std::string role{};
    std::string constructionInstance{}, constructionCell{};
};
struct StudioMaterialContact {
    std::string firstPart, secondPart;
    Vec center, half; // Finite authored fastening/socket region, body coordinates.
};
struct StudioMaterialAudit {
    GeometryStatus status = GeometryStatus::Unknown;
    std::string detail, firstPart, secondPart;
    std::size_t pairs = 0, triangleTests = 0, containmentTests = 0;
    std::array<Vec, 3> firstWitness{}, secondWitness{};
    std::size_t firstSolid = 0, secondSolid = 0;
    std::size_t sourceTriangle = 0, targetTriangle = 0;
    int direction = -1; // 0: first -> second; 1: second -> first; -1: no pair witness.
    bool targetTrianglePresent = false;
    std::array<Vec, 3> originalSourceWitness{};
    std::size_t certifiedPairs = 0, unresolvedPairs = 0, contactsChecked = 0;
    bool coverageComplete = false;
};
struct StudioMaterialCollectionLimits {
    std::size_t records = 256, triangleTests = 2000000; // May only tighten the existing ceiling.
    std::chrono::steady_clock::time_point deadline = std::chrono::steady_clock::now() + std::chrono::seconds(300);
};
struct StudioMaterialPrimitive {
    std::size_t id, triangles;
    std::string part, role;
    bool fitting;
    std::string constructionInstance{}, constructionCell{};
};
struct StudioMaterialPairClass {
    std::size_t total = 0, visited = 0, omitted = 0;
    std::string owner;
    std::size_t checked = 0, certified = 0, unresolved = 0;
};
struct StudioMaterialContactProblem {
    std::size_t contactId;
    std::string reason;
    std::vector<std::size_t> firstSolids, secondSolids;
    bool reachEvaluated = false, firstReaches = false, secondReaches = false;
};
struct StudioMaterialInventory {
    StudioMaterialAudit audit;
    bool preflightValid = false, complete = false, coverageComplete = false;
    std::string stopReason, stage = "preflight";
    std::size_t totalPairs = 0, visitedPairs = 0, omittedPairs = 0, unvisitedPairs = 0;
    std::vector<StudioMaterialPrimitive> primitives;
    std::vector<StudioMaterialContact> contacts; // Array index is the authored contact ID.
    std::map<std::string, StudioMaterialPairClass> pairClasses;
    std::vector<StudioMaterialAudit> records; // First decisive witness per unordered primitive pair.
    bool topologyValid = false, constructionValid = false, contactChecksBlocked = true, contactEnumerationComplete = false;
    std::size_t contactsChecked = 0, unvisitedContacts = 0;
    std::vector<StudioMaterialContactProblem> contactProblems;
    std::vector<AssemblyWall> constructionCells;
    std::vector<AssemblyWallJoin> constructionCertificates;
    int mode = -1;
    bool canonicalInventory = false;
    std::string sourceInputSha256, assetManifestSha256, assetBinarySha256;
};
struct StudioMaterialPhase {
    bool passed = true;
    std::vector<StudioMaterialInventory> modes;
    // Complete valid FAIL may continue; unresolved prerequisites/caps may not.
    bool append(StudioMaterialInventory);
};
// Direct geometry path: no canonical packet guard. Every unordered pair is
// checked or owned by a validated, finite source-cell construction certificate.
StudioMaterialAudit auditStudioFixedMaterial(const std::vector<StudioMaterialSolid>&,
                                             const std::vector<StudioMaterialContact>&,
                                             const AssemblyCaseConstruction& = {});
// Diagnostic only: shares all production predicates/preflight, never certifies unowned skips.
StudioMaterialInventory collectStudioFixedMaterial(const std::vector<StudioMaterialSolid>&,
                                                   const std::vector<StudioMaterialContact>&,
                                                   const StudioMaterialCollectionLimits& = {},
                                                   const AssemblyCaseConstruction& = {});
std::string studioMaterialInventoryJson(const StudioMaterialInventory&);
} // namespace vehicle::studio
